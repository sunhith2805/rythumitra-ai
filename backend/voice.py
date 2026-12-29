import os
import re
import sys
import threading
from collections import OrderedDict
from pathlib import Path
from typing import List, Optional
import httpx
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent

# Load backend/.env first, then fall back to root .env without overriding
load_dotenv(BACKEND_DIR / ".env")
load_dotenv(PROJECT_ROOT / ".env", override=False)

STT_URL = "https://api.deepgram.com/v1/listen"
TTS_URL = "https://api.deepgram.com/v2/speak"

DEFAULT_STT_MODEL = "nova-3"
DEFAULT_TTS_VOICE = "flux-pavan-te"

AVAILABLE_TELUGU_VOICES = [
    {
        "id": "flux-pavan-te",
        "label": "Pavan (Telugu • Male)",
        "gender": "male",
        "description": "Clear, patient, respectful tone",
    },
    {
        "id": "flux-ravi-te",
        "label": "Ravi (Telugu • Male)",
        "gender": "male",
        "description": "Warm, conversational tone",
    },
    {
        "id": "flux-sravani-te",
        "label": "Sravani (Telugu • Female)",
        "gender": "female",
        "description": "Friendly, natural tone",
    },
]

_VALID_VOICE_IDS = {v["id"] for v in AVAILABLE_TELUGU_VOICES}

# Concise domain terms to boost Deepgram Nova-3 accuracy on Indian farm speech
DEFAULT_FARM_KEYTERMS = [
    "urea",
    "DAP",
    "paddy",
    "cotton",
    "chilli",
    "mirchi",
    "turmeric",
    "maize",
    "vari",
    "quintal",
    "acre",
    "fertilizer",
    "pesticide",
    "mandi",
]

_PLACEHOLDER_KEYS = {
    "",
    "paste_your_deepgram_key_here",
    "your_deepgram_api_key_here",
}

# Reuse persistent keep-alive connections across STT/TTS calls (saves TCP+TLS handshake time)
_http_client: Optional[httpx.Client] = None
_http_lock = threading.Lock()

# In-memory LRU cache for repeated TTS clips (instant playback on repeated phrases/chips)
_TTS_CACHE_MAX = 64
_tts_cache: "OrderedDict[tuple, bytes]" = OrderedDict()
_tts_cache_lock = threading.Lock()


def _get_http_client() -> httpx.Client:
    global _http_client
    if _http_client is None or _http_client.is_closed:
        with _http_lock:
            if _http_client is None or _http_client.is_closed:
                _http_client = httpx.Client(
                    timeout=25.0,
                    limits=httpx.Limits(max_keepalive_connections=10, max_connections=20),
                )
    return _http_client


def _get_deepgram_api_key() -> str:
    """Read DEEPGRAM_API_KEY dynamically and reject blank/placeholder values."""
    api_key = os.getenv("DEEPGRAM_API_KEY", "").strip()
    if api_key in _PLACEHOLDER_KEYS:
        raise ValueError(
            "DEEPGRAM_API_KEY is missing or still a placeholder in backend/.env"
        )
    return api_key


def _normalize_speed(voice: str, speed: float) -> float:
    """Clamp and snap speech speed to Deepgram Flux TTS valid 0.05 increments."""
    try:
        numeric_speed = float(speed)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid speed value: {speed!r}") from exc

    is_english = voice.strip().lower().endswith("-en")
    min_speed, max_speed = (0.5, 1.5) if is_english else (0.85, 1.15)
    clamped = max(min_speed, min(max_speed, numeric_speed))
    snapped = round(round(clamped / 0.05) * 0.05, 2)
    return max(min_speed, min(max_speed, snapped))


def _normalize_voice(voice: Optional[str]) -> str:
    cleaned = (voice or DEFAULT_TTS_VOICE).strip()
    if cleaned in _VALID_VOICE_IDS:
        return cleaned
    if cleaned.startswith("flux-"):
        return cleaned
    return DEFAULT_TTS_VOICE


_TE_ONES = [
    "",
    "ఒకటి",
    "రెండు",
    "మూడు",
    "నాలుగు",
    "ఐదు",
    "ఆరు",
    "ఏడు",
    "ఎనిమిది",
    "తొమ్మిది",
    "పది",
    "పదకొండు",
    "పన్నెండు",
    "పదమూడు",
    "పద్నాలుగు",
    "పదిహేను",
    "పదహారు",
    "పదిహేడు",
    "పద్దెనిమిది",
    "పందొమ్మిది",
]

_TE_TENS = [
    "",
    "",
    "ఇరవై",
    "ముప్పై",
    "నలభై",
    "యాభై",
    "అరవై",
    "డెబ్బై",
    "ఎనభై",
    "తొంభై",
]


def _te_under_100(n: int, modifier: bool = False) -> str:
    """Convert 0..99 to Telugu words (uses 'ఒక' for trailing 1 when modifying a noun/unit)."""
    if n == 0:
        return ""
    if n < 20:
        if n == 1 and modifier:
            return "ఒక"
        return _TE_ONES[n]
    tens, rem = divmod(n, 10)
    if rem == 0:
        return _TE_TENS[tens]
    one_word = "ఒక" if (rem == 1 and modifier) else _TE_ONES[rem]
    return f"{_TE_TENS[tens]} {one_word}"


def _te_under_1000(n: int, modifier: bool = False) -> str:
    """Convert 0..999 to natural Telugu words."""
    if n < 100:
        return _te_under_100(n, modifier=modifier)
    hundreds, rem = divmod(n, 100)
    if hundreds == 1:
        if rem == 0:
            return "వంద"
        return f"నూట {_te_under_100(rem, modifier=modifier)}"
    base = f"{_TE_ONES[hundreds]} "
    if rem == 0:
        return base + ("వందల" if modifier else "వందలు")
    return base + f"వందల {_te_under_100(rem, modifier=modifier)}"


def number_to_telugu_words(value: str, before_noun: bool = False) -> str:
    """
    Convert an ASCII numeric string (Indian numbering: crore/lakh/thousand/hundred)
    into natural spoken Telugu words so Deepgram Flux reads numbers in Telugu.
    """
    raw = str(value).replace(",", "").strip()
    if not raw:
        return ""

    negative = raw.startswith("-")
    if negative:
        raw = raw[1:]

    if "." in raw:
        int_part_str, frac_part_str = raw.split(".", 1)
    else:
        int_part_str, frac_part_str = raw, ""

    if not int_part_str.isdigit():
        return value

    n = int(int_part_str)
    has_frac = bool(frac_part_str) and any(ch != "0" for ch in frac_part_str)

    if n == 0:
        result = "సున్నా"
    else:
        # When followed by a decimal part or a noun (e.g. రూపాయలు), use oblique modifier forms
        use_mod = before_noun or has_frac
        parts: List[str] = []

        crores, n = divmod(n, 10000000)
        lakhs, n = divmod(n, 100000)
        thousands, rem = divmod(n, 1000)

        if crores:
            has_after = bool(lakhs or thousands or rem or use_mod)
            if crores == 1:
                parts.append("ఒక కోటి")
            else:
                parts.append(
                    f"{number_to_telugu_words(str(crores), before_noun=True)} "
                    + ("కోట్ల" if has_after else "కోట్లు")
                )

        if lakhs:
            has_after = bool(thousands or rem or use_mod)
            if lakhs == 1:
                parts.append("ఒక లక్ష")
            else:
                parts.append(
                    f"{_te_under_100(lakhs, modifier=True)} "
                    + ("లక్షల" if has_after else "లక్షలు")
                )

        if thousands:
            has_after = bool(rem or use_mod)
            if thousands == 1:
                parts.append("వెయ్యి")
            else:
                parts.append(
                    f"{_te_under_100(thousands, modifier=True)} "
                    + ("వేల" if has_after else "వేలు")
                )

        if rem:
            parts.append(_te_under_1000(rem, modifier=use_mod))

        result = " ".join(p for p in parts if p).strip()

    if has_frac:
        digits = []
        for ch in frac_part_str.rstrip("0"):
            if ch == "0":
                digits.append("సున్నా")
            elif ch.isdigit():
                digits.append(_TE_ONES[int(ch)])
        if digits:
            result = f"{result} పాయింట్ {' '.join(digits)}"

    if negative:
        result = f"మైనస్ {result}"
    return result


def clean_text_for_tts(text: str, convert_numbers_to_telugu: bool = True) -> str:
    """
    Normalize currency symbols, percentages, stray markdown, and convert digits into
    spoken Telugu words so Deepgram Flux Telugu TTS never reads numbers in English.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return ""

    # Remove markdown formatting characters and extra whitespace
    cleaned = re.sub(r"[*_`#>]+", " ", cleaned)

    # Normalize Unicode minus signs before numbers
    cleaned = re.sub(r"[−–](?=\s*\d)", "-", cleaned)

    if convert_numbers_to_telugu:
        # Strict number token (does not swallow trailing sentence commas)
        num_tok = r"-?\d+(?:,\d+)*(?:\.\d+)?"
        rupee_suffixes = r"రూపాయ(?:లయ్యింది|లయింది|లుగా|లకు|లతో|లకే|లు|ల|ి)|rupees?"

        # 1. Currency symbol/prefix: "₹3,000", "-₹500", "Rs. 3,000", "రూ. 3,000", "₹3,000 రూపాయలుగా"
        def _replace_currency(match: re.Match) -> str:
            outer_sign = match.group(1) or ""
            num_str = match.group(2)
            if outer_sign and not num_str.startswith("-"):
                num_str = "-" + num_str
            existing_unit = (match.group(3) or "").strip()
            num_val = num_str.replace(",", "").lstrip("-")
            if existing_unit and existing_unit.lower() in ("rupee", "rupees"):
                unit = "రూపాయి" if num_val == "1" else "రూపాయలు"
            elif existing_unit:
                unit = existing_unit
            else:
                unit = "రూపాయి" if num_val == "1" else "రూపాయలు"
            words = number_to_telugu_words(num_str, before_noun=True)
            return f" {words} {unit} "

        cleaned = re.sub(
            rf"(-?)\s*(?:₹|Rs\.?|INR|రూ\.?)\s*({num_tok})(?:\s*({rupee_suffixes}))?",
            _replace_currency,
            cleaned,
            flags=re.IGNORECASE,
        )

        # 2. Percentages: "42%" -> "నలభై రెండు శాతం"
        cleaned = re.sub(
            rf"({num_tok})\s*%",
            lambda m: f" {number_to_telugu_words(m.group(1), before_noun=True)} శాతం ",
            cleaned,
        )

        # 3. Numbers directly before common Telugu/farm units (use modifier form)
        unit_pattern = (
            rf"({num_tok})\s*"
            rf"({rupee_suffixes}|"
            r"క్వింటాళ్ళు|క్వింటాల్|క్వింటాలు|ఎకరాలు|ఎకరాల|ఎకరం|"
            r"బస్తాలు|బస్తా|కిలోలు|కిలో|రోజులు|రోజు|అంశాలు|"
            r"quintals?|acres?|bags?|kg|days?|items?)"
        )
        cleaned = re.sub(
            unit_pattern,
            lambda m: f" {number_to_telugu_words(m.group(1), before_noun=True)} {m.group(2)} ",
            cleaned,
            flags=re.IGNORECASE,
        )

        # 4. Any remaining standalone numbers: "2026", "2", "1500"
        cleaned = re.sub(
            num_tok,
            lambda m: f" {number_to_telugu_words(m.group(0), before_noun=False)} ",
            cleaned,
        )
    else:
        # Non-Telugu voice fallback: keep digits, strip ₹/commas cleanly
        cleaned = re.sub(
            r"(?:₹|Rs\.?|INR)\s*(\d+(?:,\d+)*(?:\.\d+)?)",
            lambda m: f" {m.group(1).replace(',', '')} rupees ",
            cleaned,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(r"(?<=\d),(?=\d)", "", cleaned)

    # Collapse repeated spaces and clean space before punctuation
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = re.sub(r"\s+([.,!?;:])", r"\1", cleaned)
    return cleaned.strip()


def _extract_transcript(result: dict) -> str:
    channels = result.get("results", {}).get("channels") or []
    if not channels:
        return ""
    alternatives = channels[0].get("alternatives") or []
    if not alternatives:
        return ""
    return str(alternatives[0].get("transcript", "")).strip()


def speech_to_text(
    audio_bytes: bytes,
    content_type: str = "audio/webm",
    language: str = "te",
    keyterms: Optional[List[str]] = None,
) -> str:
    """Transcribe farmer speech bytes to text using Deepgram Nova-3."""
    if not audio_bytes:
        return ""

    api_key = _get_deepgram_api_key()
    headers = {
        "Authorization": f"Token {api_key}",
        "Content-Type": content_type or "audio/webm",
    }

    base_params = [
        ("model", DEFAULT_STT_MODEL),
        ("language", language),
        ("smart_format", "true"),
    ]

    boost_terms = DEFAULT_FARM_KEYTERMS if keyterms is None else keyterms
    # Only attach English/Tenglish farm keyterms in multilingual or English modes
    params_with_terms = list(base_params)
    if boost_terms and language in ("multi", "en-IN", "en"):
        for term in boost_terms:
            clean_term = str(term).strip()
            if clean_term:
                params_with_terms.append(("keyterm", clean_term))

    client = _get_http_client()
    response = client.post(
        STT_URL,
        headers=headers,
        params=params_with_terms,
        content=audio_bytes,
    )
    # If Deepgram rejects optional keyterms for a language, retry once without them
    if response.status_code == 400 and len(params_with_terms) > len(base_params):
        response = client.post(
            STT_URL,
            headers=headers,
            params=base_params,
            content=audio_bytes,
        )
    response.raise_for_status()
    result = response.json()

    return _extract_transcript(result)


def text_to_speech(
    text: str,
    voice: str = DEFAULT_TTS_VOICE,
    speed: float = 1.0,
) -> bytes:
    """Synthesize Telugu speech to MP3 bytes using Deepgram Flux TTS."""
    api_key = _get_deepgram_api_key()
    selected_voice = _normalize_voice(voice)
    clean_text = clean_text_for_tts(
        text,
        convert_numbers_to_telugu=selected_voice.endswith("-te"),
    )
    if not clean_text:
        raise ValueError("text must not be empty for text_to_speech")
    normalized_speed = _normalize_speed(selected_voice, speed)
    cache_key = (clean_text, selected_voice, normalized_speed)

    with _tts_cache_lock:
        cached = _tts_cache.get(cache_key)
        if cached is not None:
            _tts_cache.move_to_end(cache_key)
            return cached

    headers = {
        "Authorization": f"Token {api_key}",
        "Content-Type": "application/json",
    }
    params = {
        "model": selected_voice,
        "encoding": "mp3",
        "speed": str(normalized_speed),
    }

    client = _get_http_client()
    response = client.post(
        TTS_URL,
        headers=headers,
        params=params,
        json={"text": clean_text},
    )
    response.raise_for_status()
    audio_bytes = response.content

    if audio_bytes:
        with _tts_cache_lock:
            _tts_cache[cache_key] = audio_bytes
            _tts_cache.move_to_end(cache_key)
            while len(_tts_cache) > _TTS_CACHE_MAX:
                _tts_cache.popitem(last=False)

    return audio_bytes


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    sample = "నమస్కారం! మీ ఎరువుల ఖర్చు ₹3,000 రూపాయలుగా రికార్డ్ చేశాను."
    output_path = BACKEND_DIR / "test_telugu_reply.mp3"

    try:
        audio_data = text_to_speech(sample)
        with open(output_path, "wb") as f:
            f.write(audio_data)
        print(f"Saved {output_path} — play it to hear Telugu voice!")
        heard = speech_to_text(audio_data, content_type="audio/mpeg", language="te")
        print("Deepgram heard:", heard)
    except ValueError as err:
        print(f"Configuration error: {err}")
        sys.exit(1)
    except httpx.HTTPStatusError as err:
        print(f"Deepgram API error ({err.response.status_code}): {err.response.text}")
        sys.exit(1)
