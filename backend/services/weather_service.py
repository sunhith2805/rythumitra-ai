from datetime import datetime, timezone
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
import httpx

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
_NOMINATIM_HEADERS = {"User-Agent": "RythuMitraAI/3.0 (hackathon-demo)"}

DEFAULT_LAT = 17.3850
DEFAULT_LON = 78.4867
DEFAULT_LOCATION_NAME = "Hyderabad, Telangana"

_CACHE_TTL_SECONDS = 600  # 10 minutes
_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_cache_lock = threading.Lock()

# WMO weather interpretation codes -> (English, Telugu, icon key)
_WMO_MAP: Dict[int, Tuple[str, str, str]] = {
    0: ("Clear Sky", "స్పష్టమైన ఆకాశం", "sun"),
    1: ("Mainly Clear", "ఎక్కువగా ఎండ", "sun"),
    2: ("Partly Cloudy", "పాక్షిక మేఘావృతం", "partly"),
    3: ("Overcast", "మేఘావృతం", "cloud"),
    45: ("Foggy", "పొగమంచు", "fog"),
    48: ("Dense Fog", "దట్టమైన పొగమంచు", "fog"),
    51: ("Light Drizzle", "తేలికపాటి జల్లు", "rain"),
    53: ("Drizzle", "జల్లు", "rain"),
    55: ("Heavy Drizzle", "భారీ జల్లు", "rain"),
    61: ("Light Rain", "తేలికపాటి వర్షం", "rain"),
    63: ("Moderate Rain", "మోస్తరు వర్షం", "rain"),
    65: ("Heavy Rain", "భారీ వర్షం", "rain"),
    71: ("Light Snow", "తేలికపాటి మంచు", "cloud"),
    80: ("Rain Showers", "వర్షపు జల్లులు", "rain"),
    81: ("Moderate Showers", "మోస్తరు జల్లులు", "rain"),
    82: ("Heavy Showers", "భారీ జల్లులు", "storm"),
    95: ("Thunderstorm", "ఉరుములతో కూడిన వర్షం", "storm"),
    96: ("Thunderstorm & Hail", "వడగళ్ల వాన", "storm"),
    99: ("Severe Thunderstorm", "తీవ్ర తుఫాను వర్షం", "storm"),
}

# Optimal temperature ranges (°C) and rain/humidity sensitivity for Telugu-region crops
_CROP_PROFILES = [
    ("Paddy", "వరి", 20, 35, 92, 85),
    ("Cotton", "పత్తి", 21, 36, 75, 65),
    ("Chilli", "మిర్చి", 18, 33, 78, 60),
    ("Maize", "మొక్కజొన్న", 18, 34, 80, 70),
    ("Turmeric", "పసుపు", 20, 34, 88, 80),
    ("Vegetables", "కూరగాయలు", 16, 32, 82, 60),
]


def _describe_wmo(code: Optional[int]) -> Tuple[str, str, str]:
    if code is None:
        return ("Unknown", "తెలియదు", "partly")
    return _WMO_MAP.get(int(code), ("Variable Weather", "మారుతున్న వాతావరణం", "partly"))


def _get_cache(key: str) -> Optional[Dict[str, Any]]:
    now = time.time()
    with _cache_lock:
        entry = _cache.get(key)
        if entry and (now - entry[0]) < _CACHE_TTL_SECONDS:
            return entry[1]
    return None


def _set_cache(key: str, data: Dict[str, Any]) -> None:
    now = time.time()
    with _cache_lock:
        if len(_cache) > 64:
            expired = [k for k, (ts, _) in _cache.items() if (now - ts) >= _CACHE_TTL_SECONDS]
            for k in expired:
                _cache.pop(k, None)
        _cache[key] = (now, data)


def _format_nominatim_label(addr: Dict[str, Any], fallback: str) -> str:
    local = (
        addr.get("suburb")
        or addr.get("neighbourhood")
        or addr.get("town")
        or addr.get("village")
        or addr.get("city")
        or addr.get("county")
    )
    district = addr.get("city") or addr.get("state_district") or addr.get("state")
    if local and district and local.lower() != district.lower():
        return f"{local}, {district}"
    if local:
        return str(local)
    if district:
        return str(district)
    return fallback


def _open_meteo_lookup(client: httpx.Client, q: str) -> Optional[Tuple[float, float, str]]:
    try:
        resp = client.get(
            OPEN_METEO_GEOCODE_URL,
            params={"name": q, "count": 5, "language": "en", "format": "json"},
        )
        resp.raise_for_status()
        results = resp.json().get("results") or []
    except Exception:
        return None
    if not results:
        return None
    chosen = next(
        (r for r in results if str(r.get("country_code") or "").upper() == "IN"),
        results[0],
    )
    name = chosen.get("name") or q
    admin = chosen.get("admin1") or ""
    label = f"{name}, {admin}" if admin else name
    return float(chosen["latitude"]), float(chosen["longitude"]), label


def _nominatim_lookup(client: httpx.Client, q: str) -> Optional[Tuple[float, float, str]]:
    try:
        resp = client.get(
            NOMINATIM_SEARCH_URL,
            params={"q": q, "format": "json", "limit": 3, "countrycodes": "in", "addressdetails": 1},
            headers=_NOMINATIM_HEADERS,
        )
        resp.raise_for_status()
        results = resp.json() or []
    except Exception:
        return None
    if not results:
        return None
    top = results[0]
    addr = top.get("address") or {}
    label = _format_nominatim_label(addr, top.get("name") or q)
    return float(top["lat"]), float(top["lon"]), label


def _reverse_geocode_label(lat: float, lon: float) -> str:
    try:
        with httpx.Client(timeout=6.0) as client:
            resp = client.get(
                NOMINATIM_REVERSE_URL,
                params={"lat": lat, "lon": lon, "format": "json", "addressdetails": 1},
                headers=_NOMINATIM_HEADERS,
            )
            resp.raise_for_status()
            addr = resp.json().get("address") or {}
            return _format_nominatim_label(addr, "Your Location")
    except Exception:
        return "Your Location"


def _candidate_queries(query: str) -> List[str]:
    """Generate progressive fallback queries for colonies/multi-word Indian addresses."""
    clean = " ".join((query or "").strip().split())
    if not clean:
        return []
    candidates: List[str] = [clean]

    # Comma-separated segments (e.g. "MMTC Colony, Seethammadhara, Visakhapatnam")
    if "," in clean:
        parts = [p.strip() for p in clean.split(",") if p.strip()]
        for part in reversed(parts):
            if part not in candidates and len(part) >= 3:
                candidates.append(part)

    # Trailing/leading words (e.g. "mmtc colony seethammadhara" -> "seethammadhara"; "guntur ap" -> "guntur")
    words = [w.strip(",.") for w in clean.split() if len(w.strip(",.")) >= 3]
    if len(words) >= 2:
        for seg in (" ".join(words[-2:]), words[-1], words[0]):
            if seg.lower() not in {"india", "andhra", "pradesh", "telangana", "colony", "road", "street", "nagar"}:
                if seg not in candidates:
                    candidates.append(seg)
    return candidates[:6]


def _geocode_city(city: str) -> Optional[Tuple[float, float, str]]:
    candidates = _candidate_queries(city)
    if not candidates:
        return None
    with httpx.Client(timeout=8.0) as client:
        for q in candidates:
            hit = _open_meteo_lookup(client, q)
            if hit:
                return hit
            hit = _nominatim_lookup(client, q)
            if hit:
                return hit
    return None


def _status_from_score(score: int, mode: str = "farming") -> Tuple[str, str, str]:
    if mode == "construction":
        if score >= 75:
            return ("best", "Great Day for Site Work", "నిర్మాణ పనులకు అనుకూలమైన రోజు")
        if score >= 50:
            return ("caution", "Proceed with Care", "జాగ్రత్తగా సైట్ పనులు చేయండి")
        return ("avoid", "Delay Concrete / Painting", "స్లాబ్ / పెయింటింగ్ వాయిదా వేయండి")
    if score >= 75:
        return ("best", "Best Day for Farming", "పంట పనులకు అనుకూలమైన రోజు")
    if score >= 50:
        return ("caution", "Proceed with Caution", "జాగ్రత్తగా పనులు చేయండి")
    return ("avoid", "Avoid Heavy Field Work", "ఈరోజు పంట పనులు వాయిదా వేయండి")


def _evaluate_day(
    temp_c: float,
    humidity: float,
    wind_kmh: float,
    rain_prob: float,
    rain_mm: float,
    weather_code: int,
    mode: str = "farming",
) -> Dict[str, Any]:
    """Compute an honest 0-100 suitability score for farming or construction site work."""
    score = 92
    alerts: List[Dict[str, str]] = []
    is_storm = weather_code in (82, 95, 96, 99)

    if mode == "construction":
        if is_storm or rain_mm >= 8 or rain_prob >= 70:
            score -= 45
            alerts.append({
                "level": "avoid",
                "en": f"High rain risk ({rain_prob:.0f}%) — cover cement bags & postpone slab/painting.",
                "te": f"వర్షం అవకాశం ఎక్కువ ({rain_prob:.0f}%) — సిమెంట్ బస్తాలను కప్పి ఉంచి, స్లాబ్/పెయింటింగ్ ఆపండి.",
            })
        elif rain_mm >= 1 or rain_prob >= 45:
            score -= 22
            alerts.append({
                "level": "caution",
                "en": f"Possible showers ({rain_prob:.0f}%) — keep plastic sheets ready over fresh masonry.",
                "te": f"జల్లులు పడే అవకాశం ({rain_prob:.0f}%) — కొత్త గోడలు/సిమెంట్‌పై టార్పాలిన్ సిద్ధంగా ఉంచండి.",
            })
        if temp_c >= 38:
            score -= 22
            alerts.append({
                "level": "caution",
                "en": f"High heat ({temp_c:.0f}°C) — increase concrete curing frequency to avoid cracks.",
                "te": f"ఎండ ఎక్కువ ({temp_c:.0f}°C) — పగుళ్లు రాకుండా కాంక్రీట్‌కు ఎక్కువసార్లు నీరు పట్టండి.",
            })
        if wind_kmh >= 28:
            score -= 20
            alerts.append({
                "level": "avoid",
                "en": f"Strong wind ({wind_kmh:.0f} km/h) — pause high scaffolding & roof work.",
                "te": f"గాలి వేగం ఎక్కువ ({wind_kmh:.0f} km/h) — ఎత్తైన స్కాఫోల్డింగ్ పనులు ఆపండి.",
            })
        score = max(10, min(98, score))
        verdict, badge_en, badge_te = _status_from_score(score, mode="construction")

        conc_status = "avoid" if (is_storm or rain_prob >= 60 or rain_mm >= 4) else ("caution" if (rain_prob >= 35 or temp_c >= 37) else "best")
        brick_status = "avoid" if (is_storm or rain_prob >= 75 or rain_mm >= 8) else ("caution" if rain_prob >= 45 else "best")
        paint_status = "avoid" if (is_storm or rain_prob >= 45 or humidity >= 85) else ("caution" if (humidity >= 75 or wind_kmh >= 20) else "best")
        cure_status = "caution" if temp_c >= 36 else ("avoid" if rain_prob >= 70 else "best")

        activities = [
            {"key": "concrete", "label_en": "Concrete / Slab", "label_te": "స్లాబ్ / కాంక్రీట్", "status": conc_status, "note_en": "Dry & ideal for pouring" if conc_status == "best" else ("Keep tarps / cure extra" if conc_status == "caution" else "Rain may weaken fresh concrete"), "note_te": "స్లాబ్ వేయడానికి అనుకూలం" if conc_status == "best" else ("టార్పాలిన్/క్యూరింగ్ జాగ్రత్త" if conc_status == "caution" else "వర్షం వల్ల కాంక్రీట్ దెబ్బతినవచ్చు")},
            {"key": "brickwork", "label_en": "Brickwork", "label_te": "ఇటుక పని", "status": brick_status, "note_en": "Good mortar setting weather" if brick_status == "best" else ("Cover fresh wall if showers" if brick_status == "caution" else "Hold outdoor masonry"), "note_te": "ఇటుక కట్టడానికి అనుకూలం" if brick_status == "best" else ("జల్లుల నుండి గోడను రక్షించండి" if brick_status == "caution" else "బయట ఇటుక పని వాయిదా వేయండి")},
            {"key": "painting", "label_en": "Exterior Paint", "label_te": "పెయింటింగ్", "status": paint_status, "note_en": "Clean drying conditions" if paint_status == "best" else ("Drying may take longer" if paint_status == "caution" else "Too damp/rainy to paint"), "note_te": "పెయింట్ ఆరడానికి అనుకూలం" if paint_status == "best" else ("ఆరడానికి సమయం పట్టవచ్చు" if paint_status == "caution" else "తేమ/వర్షం — పెయింటింగ్ వద్దు")},
            {"key": "curing", "label_en": "Curing", "label_te": "క్యూరింగ్", "status": cure_status, "note_en": "Standard 2–3x watering" if cure_status == "best" else ("Extra water needed in heat" if cure_status == "caution" else "Rain keeps slab wet naturally"), "note_te": "సాధారణ క్యూరింగ్ సరిపోతుంది" if cure_status == "best" else ("ఎండ వల్ల అదనపు నీరు పెట్టండి" if cure_status == "caution" else "వర్షం పడే అవకాశం ఉంది")},
        ]

        crop_tips = [
            {"crop": "Cement Storage", "crop_te": "సిమెంట్ నిల్వ", "status": "avoid" if (humidity >= 85 or rain_prob >= 60) else ("caution" if humidity >= 72 else "best")},
            {"crop": "Steel Welding", "crop_te": "స్టీల్ పని", "status": "avoid" if is_storm or rain_mm >= 5 else "best"},
            {"crop": "Plastering", "crop_te": "ప్లాస్టరింగ్", "status": brick_status},
            {"crop": "Roofing", "crop_te": "రూఫింగ్", "status": "avoid" if wind_kmh >= 25 or is_storm else "best"},
        ]

        if verdict == "best":
            summary_en = "Great dry weather for slab pouring, brickwork, plastering, and exterior painting."
            summary_te = "ఈరోజు స్లాబ్, ఇటుక పని, ప్లాస్టరింగ్ మరియు పెయింటింగ్ పనులకు మంచి వాతావరణం ఉంది."
        elif verdict == "caution":
            summary_en = "Manageable site weather — protect cement bags and watch rain, humidity, or heat alerts."
            summary_te = "సైట్ పనులకు పరవాలేదు — సిమెంట్ నిల్వ, వర్షం లేదా ఎండ సూచనలను గమనించండి."
        else:
            summary_en = "Poor site conditions — delay outdoor concrete, painting, and roof work today."
            summary_te = "ఈరోజు బయటి నిర్మాణ పనులకు అనుకూలంగా లేదు — స్లాబ్/పెయింటింగ్ వాయిదా వేయండి."

        return {
            "score": score,
            "verdict": verdict,
            "badge_en": badge_en,
            "badge_te": badge_te,
            "summary_en": summary_en,
            "summary_te": summary_te,
            "activities": activities,
            "crop_tips": crop_tips,
            "alerts": alerts[:3],
        }

    # Temperature impact
    if temp_c >= 40:
        score -= 35
        alerts.append({
            "level": "avoid",
            "en": f"Extreme heat ({temp_c:.0f}°C) — avoid afternoon sowing & keep soil moist.",
            "te": f"తీవ్ర ఎండ ({temp_c:.0f}°C) — మధ్యాహ్నం విత్తడం మానుకోండి.",
        })
    elif temp_c >= 36:
        score -= 18
        alerts.append({
            "level": "caution",
            "en": f"Hot day ({temp_c:.0f}°C) — work early morning or evening.",
            "te": f"ఎండ ఎక్కువ ({temp_c:.0f}°C) — ఉదయం లేదా సాయంత్రం పనిచేయండి.",
        })
    elif temp_c <= 10:
        score -= 25
        alerts.append({
            "level": "caution",
            "en": f"Cold weather ({temp_c:.0f}°C) — germination may slow down.",
            "te": f"చలి ఎక్కువ ({temp_c:.0f}°C) — విత్తనాల మొలక ఆలస్యం కావచ్చు.",
        })

    # Rain & storm impact
    if is_storm or rain_mm >= 12 or rain_prob >= 80:
        score -= 42
        alerts.append({
            "level": "avoid",
            "en": f"High rain/storm risk ({rain_prob:.0f}% chance) — skip spraying & harvesting.",
            "te": f"వర్షం/తుఫాను అవకాశం ఎక్కువ ({rain_prob:.0f}%) — పిచికారీ మరియు కోత వాయిదా వేయండి.",
        })
    elif rain_mm >= 2 or rain_prob >= 50:
        score -= 20
        alerts.append({
            "level": "caution",
            "en": f"Possible rain ({rain_prob:.0f}% chance) — plan fertilizer & spraying carefully.",
            "te": f"వర్షం వచ్చే అవకాశం ({rain_prob:.0f}%) — ఎరువులు, పిచికారీ జాగ్రత్తగా ప్లాన్ చేయండి.",
        })

    # Wind impact
    if wind_kmh >= 28:
        score -= 20
        alerts.append({
            "level": "avoid",
            "en": f"Strong wind ({wind_kmh:.0f} km/h) — unsafe for pesticide spraying.",
            "te": f"గాలి వేగం ఎక్కువ ({wind_kmh:.0f} km/h) — మందుల పిచికారీ చేయవద్దు.",
        })
    elif wind_kmh >= 18:
        score -= 8
        alerts.append({
            "level": "caution",
            "en": f"Breezy ({wind_kmh:.0f} km/h) — watch for spray drift.",
            "te": f"గాలి కొద్దిగా ఎక్కువ ({wind_kmh:.0f} km/h) — పిచికారీలో జాగ్రత్త.",
        })

    # Humidity fungal risk
    if humidity >= 88:
        score -= 10
        alerts.append({
            "level": "caution",
            "en": f"Very high humidity ({humidity:.0f}%) — check Chilli/Cotton for fungal spots.",
            "te": f"తేమ చాలా ఎక్కువ ({humidity:.0f}%) — మిర్చి, పత్తిలో తెగుళ్లు గమనించండి.",
        })

    score = max(10, min(98, score))
    verdict, badge_en, badge_te = _status_from_score(score)

    # Activity-level recommendations
    sowing_status = "best"
    sowing_en, sowing_te = "Good soil-air conditions", "విత్తడానికి అనుకూలం"
    if is_storm or rain_mm >= 10 or temp_c >= 40:
        sowing_status = "avoid"
        sowing_en, sowing_te = "Hold off until weather settles", "వాతావరణం సర్దుబాటు అయ్యే వరకు ఆగండి"
    elif rain_prob >= 55 or temp_c >= 36 or temp_c <= 11:
        sowing_status = "caution"
        sowing_en, sowing_te = "Prefer morning/evening window", "ఉదయం/సాయంత్రం అనుకూలం"

    spray_status = "best"
    spray_en, spray_te = "Low wind & dry — ideal window", "గాలి తక్కువ — పిచికారీకి అనుకూలం"
    if is_storm or rain_prob >= 50 or wind_kmh >= 22 or rain_mm >= 1:
        spray_status = "avoid"
        spray_en, spray_te = "Rain/wind may wash or drift spray", "వర్షం/గాలి వల్ల మందు వృథా కావచ్చు"
    elif wind_kmh >= 15 or rain_prob >= 30:
        spray_status = "caution"
        spray_en, spray_te = "Spray early morning only", "తెల్లవారుజామున మాత్రమే పిచికారీ చేయండి"

    irr_status = "best"
    irr_en, irr_te = "Normal watering recommended", "సాధారణ నీటిపారుదల సరిపోతుంది"
    if rain_prob >= 65 or rain_mm >= 4:
        irr_status = "avoid"
        irr_en, irr_te = "Skip today — rain expected", "వర్షం అవకాశం ఉంది — నీరు ఆపండి"
    elif temp_c >= 35:
        irr_status = "caution"
        irr_en, irr_te = "Water lightly in morning/evening", "ఉదయం/సాయంత్రం తేలికపాటి నీరు పెట్టండి"

    harv_status = "best"
    harv_en, harv_te = "Dry conditions — good for harvest", "పొడి వాతావరణం — కోతకు అనుకూలం"
    if is_storm or rain_mm >= 3 or rain_prob >= 65:
        harv_status = "avoid"
        harv_en, harv_te = "Moisture risk — delay harvest", "తేమ/వర్షం వల్ల కోత ఆపండి"
    elif rain_prob >= 40 or humidity >= 88:
        harv_status = "caution"
        harv_en, harv_te = "Dry harvested grain promptly", "కోసిన పంటను వెంటనే ఆరబెట్టండి"

    activities = [
        {"key": "sowing", "label_en": "Sowing", "label_te": "విత్తడం", "status": sowing_status, "note_en": sowing_en, "note_te": sowing_te},
        {"key": "spraying", "label_en": "Spraying", "label_te": "పిచికారీ", "status": spray_status, "note_en": spray_en, "note_te": spray_te},
        {"key": "irrigation", "label_en": "Irrigation", "label_te": "నీటిపారుదల", "status": irr_status, "note_en": irr_en, "note_te": irr_te},
        {"key": "harvesting", "label_en": "Harvesting", "label_te": "కోత పనులు", "status": harv_status, "note_en": harv_en, "note_te": harv_te},
    ]

    # Per-crop suitability tags
    crop_tips = []
    for crop_en, crop_te, t_min, t_max, max_hum, max_rain_prob in _CROP_PROFILES:
        c_status = "best"
        if is_storm or temp_c < t_min - 4 or temp_c > t_max + 4 or rain_prob > max_rain_prob + 15:
            c_status = "avoid"
        elif temp_c < t_min or temp_c > t_max or humidity > max_hum or rain_prob > max_rain_prob:
            c_status = "caution"
        crop_tips.append({"crop": crop_en, "crop_te": crop_te, "status": c_status})

    if verdict == "best":
        summary_en = "Great conditions today for growing, sowing, and routine field operations."
        summary_te = "ఈరోజు వాతావరణం పంట పెరుగుదల, విత్తడం మరియు పొలం పనులకు చాలా అనుకూలంగా ఉంది."
    elif verdict == "caution":
        summary_en = "Fair day for farming — check rain, wind, or heat alerts before key tasks."
        summary_te = "ఈరోజు సాధారణ పనులకు పరవాలేదు — వర్షం, గాలి లేదా ఎండ సూచనలను గమనించండి."
    else:
        summary_en = "Challenging weather today — wait for a clearer window before sowing or spraying."
        summary_te = "ఈరోజు వాతావరణం అనుకూలంగా లేదు — విత్తడం లేదా పిచికారీ కోసం మంచి రోజు వరకు ఆగండి."

    return {
        "score": score,
        "verdict": verdict,
        "badge_en": badge_en,
        "badge_te": badge_te,
        "summary_en": summary_en,
        "summary_te": summary_te,
        "activities": activities,
        "crop_tips": crop_tips,
        "alerts": alerts[:3],
    }


def fetch_weather_advisory(
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    city: Optional[str] = None,
    mode: str = "farming",
) -> Dict[str, Any]:
    """
    Fetch live weather + 5-day forecast from Open-Meteo (free, no API key)
    and compute farming or construction suitability in English & Telugu.
    """
    location_name = DEFAULT_LOCATION_NAME
    resolved_lat, resolved_lon = DEFAULT_LAT, DEFAULT_LON
    eval_mode = "construction" if mode == "construction" else "farming"

    if city and city.strip():
        found = _geocode_city(city.strip())
        if found:
            resolved_lat, resolved_lon, location_name = found
        else:
            raise ValueError(f"Could not find location '{city.strip()}'. Try a nearby town or district.")
    elif lat is not None and lon is not None:
        resolved_lat = float(lat)
        resolved_lon = float(lon)
        coord_key = f"{eval_mode},{resolved_lat:.2f},{resolved_lon:.2f},gps"
        cached_gps = _get_cache(coord_key)
        if cached_gps is not None:
            return cached_gps
        location_name = _reverse_geocode_label(resolved_lat, resolved_lon)

    cache_key = (
        f"{eval_mode},{resolved_lat:.2f},{resolved_lon:.2f},gps"
        if (not (city and city.strip()) and lat is not None and lon is not None)
        else f"{eval_mode},{resolved_lat:.2f},{resolved_lon:.2f},{location_name}"
    )
    cached = _get_cache(cache_key)
    if cached is not None:
        return cached

    params = {
        "latitude": round(resolved_lat, 4),
        "longitude": round(resolved_lon, 4),
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max",
        "forecast_days": 5,
        "timezone": "auto",
    }

    with httpx.Client(timeout=12.0) as client:
        resp = client.get(OPEN_METEO_FORECAST_URL, params=params)
        resp.raise_for_status()
        payload = resp.json()

    current = payload.get("current") or {}
    daily = payload.get("daily") or {}

    temp_c = float(current.get("temperature_2m") or 0.0)
    feels_like_c = float(current.get("apparent_temperature") or temp_c)
    humidity = float(current.get("relative_humidity_2m") or 0.0)
    wind_kmh = float(current.get("wind_speed_10m") or 0.0)
    rain_mm = float(current.get("precipitation") or 0.0)
    w_code = int(current.get("weather_code") or 0)
    cond_en, cond_te, icon = _describe_wmo(w_code)

    d_times = daily.get("time") or []
    d_codes = daily.get("weather_code") or []
    d_tmax = daily.get("temperature_2m_max") or []
    d_tmin = daily.get("temperature_2m_min") or []
    d_rain_sum = daily.get("precipitation_sum") or []
    d_rain_prob = daily.get("precipitation_probability_max") or []
    d_wind_max = daily.get("wind_speed_10m_max") or []

    today_rain_prob = float(d_rain_prob[0]) if d_rain_prob else 0.0
    today_rain_sum = max(rain_mm, float(d_rain_sum[0]) if d_rain_sum else 0.0)
    suitability = _evaluate_day(
        temp_c=temp_c,
        humidity=humidity,
        wind_kmh=wind_kmh,
        rain_prob=today_rain_prob,
        rain_mm=today_rain_sum,
        weather_code=w_code,
        mode=eval_mode,
    )

    forecast: List[Dict[str, Any]] = []
    best_day_label = None
    best_day_score = -1

    for idx, day_str in enumerate(d_times[:5]):
        fc_code = int(d_codes[idx]) if idx < len(d_codes) and d_codes[idx] is not None else 0
        fc_tmax = float(d_tmax[idx]) if idx < len(d_tmax) and d_tmax[idx] is not None else temp_c
        fc_tmin = float(d_tmin[idx]) if idx < len(d_tmin) and d_tmin[idx] is not None else temp_c
        fc_prob = float(d_rain_prob[idx]) if idx < len(d_rain_prob) and d_rain_prob[idx] is not None else 0.0
        fc_rain = float(d_rain_sum[idx]) if idx < len(d_rain_sum) and d_rain_sum[idx] is not None else 0.0
        fc_wind = float(d_wind_max[idx]) if idx < len(d_wind_max) and d_wind_max[idx] is not None else wind_kmh
        fc_en, fc_te, fc_icon = _describe_wmo(fc_code)
        fc_eval = _evaluate_day(
            temp_c=(fc_tmax + fc_tmin) / 2.0,
            humidity=humidity,
            wind_kmh=fc_wind,
            rain_prob=fc_prob,
            rain_mm=fc_rain,
            weather_code=fc_code,
            mode=eval_mode,
        )

        try:
            dt = datetime.strptime(day_str, "%Y-%m-%d")
            day_label = "Today" if idx == 0 else ("Tomorrow" if idx == 1 else dt.strftime("%a %d"))
        except ValueError:
            day_label = day_str

        if fc_eval["score"] > best_day_score:
            best_day_score = fc_eval["score"]
            best_day_label = day_label

        forecast.append(
            {
                "date": day_str,
                "label": day_label,
                "temp_max": round(fc_tmax),
                "temp_min": round(fc_tmin),
                "rain_prob": round(fc_prob),
                "condition_en": fc_en,
                "condition_te": fc_te,
                "icon": fc_icon,
                "score": fc_eval["score"],
                "verdict": fc_eval["verdict"],
            }
        )

    # Pick one short, actionable tip to speak aloud
    act_map = {a["key"]: a for a in suitability["activities"]}
    if suitability["alerts"]:
        tip_te = suitability["alerts"][0]["te"]
        tip_en = suitability["alerts"][0]["en"]
    elif eval_mode == "construction":
        if act_map.get("concrete", {}).get("status") == "avoid":
            tip_te = "ఈరోజు స్లాబ్ కాంక్రీట్ పని వాయిదా వేయండి."
            tip_en = "Postpone concrete slab work today."
        else:
            tip_te = "స్లాబ్ మరియు ఇటుక పనులకు అనుకూలం."
            tip_en = "Good window for concrete and brickwork."
    elif act_map.get("spraying", {}).get("status") == "avoid":
        tip_te = "ఈరోజు మందుల పిచికారీ వాయిదా వేయండి."
        tip_en = "Avoid spraying today."
    elif act_map.get("irrigation", {}).get("status") == "avoid":
        tip_te = "వర్షం అవకాశం ఉన్నందున ఈరోజు నీరు ఆపండి."
        tip_en = "Skip irrigation today due to rain chance."
    else:
        tip_te = "విత్తడానికి మరియు పిచికారీకి అనుకూలం."
        tip_en = "Good window for sowing and spraying."

    short_loc = location_name.split(",")[0].strip()
    voice_summary_te = (
        f"{short_loc} లో ప్రస్తుతం ఉష్ణోగ్రత {round(temp_c)} డిగ్రీలు, {cond_te}, "
        f"తేమ {round(humidity)} శాతం, వర్షం అవకాశం {round(today_rain_prob)} శాతం. "
        f"{suitability['badge_te']}. {tip_te}"
    )
    voice_summary_en = (
        f"{short_loc}: {round(temp_c)}°C, {cond_en}, humidity {round(humidity)}%, "
        f"{round(today_rain_prob)}% rain chance. "
        f"{suitability['badge_en']} ({suitability['score']}/100). {tip_en}"
    )

    result = {
        "location": {
            "name": location_name,
            "lat": round(resolved_lat, 4),
            "lon": round(resolved_lon, 4),
        },
        "current": {
            "temp_c": round(temp_c, 1),
            "feels_like_c": round(feels_like_c, 1),
            "humidity": round(humidity),
            "wind_kmh": round(wind_kmh, 1),
            "rain_mm": round(rain_mm, 1),
            "rain_prob_today": round(today_rain_prob),
            "condition_en": cond_en,
            "condition_te": cond_te,
            "icon": icon,
        },
        "suitability": suitability,
        "best_upcoming_day": best_day_label,
        "forecast": forecast,
        "voice_summary_telugu": voice_summary_te,
        "voice_summary_tenglish": voice_summary_en,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    _set_cache(cache_key, result)
    return result
