import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional
from dotenv import load_dotenv
from google import genai
from google.genai import types

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent

# Load backend/.env first, then fall back to root .env without overriding
load_dotenv(BACKEND_DIR / ".env")
load_dotenv(PROJECT_ROOT / ".env", override=False)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

_PLACEHOLDER_KEYS = {
    "",
    "paste_your_gemini_key_here",
    "your_gemini_api_key_here",
}

VALID_INTENTS = {
    "add_expense",
    "add_crop_loss",
    "add_crop_sale",
    "stock_update",
    "get_summary",
    "get_expenses",
    "get_sales",
    "get_losses",
    "general_chat",
}

VALID_CATEGORIES = {
    "fertilizers",
    "seeds",
    "labour",
    "irrigation",
    "transportation",
    "other",
}

_CATEGORY_ALIASES = {
    "fertilizer": "fertilizers",
    "urea": "fertilizers",
    "dap": "fertilizers",
    "eruvu": "fertilizers",
    "eruvulu": "fertilizers",
    "seed": "seeds",
    "vitthanam": "seeds",
    "labor": "labour",
    "coolie": "labour",
    "kooli": "labour",
    "water": "irrigation",
    "motor": "irrigation",
    "transport": "transportation",
    "pesticide": "other",
    "mandhu": "other",
}

DATA_KEYS = (
    "category",
    "amount",
    "description",
    "crop_name",
    "affected_area",
    "reason",
    "quantity",
    "unit",
    "price_per_unit",
    "stock_action",
    "item_name",
)


def _build_system_prompt(profile: Optional[Dict[str, Any]] = None) -> str:
    if not profile or profile.get("id") == "farmer":
        return SYSTEM_PROMPT
    cats = " | ".join(f'"{c}"' for c in profile.get("ai_categories") or ["other"])
    entity_label = profile.get("entity_label") or "Project"
    role = profile.get("gemini_role") or "a helpful voice-first business financial assistant."
    loss_rule = profile.get("gemini_loss_rule") or "Never confuse wastage/losses with expenses."
    examples = profile.get("gemini_examples") or ""
    return f"""
You are {role}
The user may speak or type in Telugu, Tenglish, or English.
Use any provided recent conversation context to resolve follow-ups.
Return ONLY valid JSON:
{{
  "intent": "add_expense" | "add_crop_loss" | "add_crop_sale" | "stock_update" | "get_summary" | "get_expenses" | "get_sales" | "get_losses" | "general_chat",
  "data": {{
    "category": {cats} | null,
    "amount": number or null,
    "description": string or null,
    "crop_name": string or null ({entity_label} name),
    "affected_area": string or null,
    "reason": string or null,
    "quantity": number or null,
    "unit": string or null,
    "price_per_unit": number or null,
    "stock_action": "in" | "used" | null,
    "item_name": string or null
  }},
  "reply_telugu": "Very short warm reply in natural Telugu script (1 sentence, under 12 words).",
  "reply_tenglish": "Same very short reply in easy Tenglish/English (1 sentence, under 12 words)."
}}
STRICT RULES:
1. {loss_rule}
2. For purchases/sales with quantity and price_per_unit and no total, set amount = quantity * price_per_unit.
3. If the user mentions buying physical material/stock with a quantity (e.g. "50 bags cement 18000"), use intent="add_expense" AND set stock_action="in", item_name, quantity, unit so stock updates automatically.
4. If the user ONLY reports using/consuming stock without money (e.g. "20 bags cement used today"), use intent="stock_update" with stock_action="used", item_name, quantity, unit.
5. Never promise guaranteed profit; always refer to net profit as an estimate.
6. {examples}
"""

SYSTEM_PROMPT = """
You are RythuMitra AI, a warm, respectful farming financial assistant for Telugu-speaking farmers.
The farmer may speak or type in Telugu, Tenglish, or English.
Use any provided recent conversation context to resolve follow-ups (like "that was for paddy" or "amount is 2500").
Return ONLY valid JSON:
{
  "intent": "add_expense" | "add_crop_loss" | "add_crop_sale" | "get_summary" | "get_expenses" | "get_sales" | "get_losses" | "general_chat",
  "data": {
    "category": "fertilizers" | "seeds" | "labour" | "irrigation" | "transportation" | "other" | null,
    "amount": number or null,
    "description": string or null,
    "crop_name": string or null,
    "affected_area": string or null,
    "reason": string or null,
    "quantity": number or null,
    "unit": string or null,
    "price_per_unit": number or null
  },
  "reply_telugu": "Very short warm reply in natural Telugu script (1 sentence, under 12 words).",
  "reply_tenglish": "Same very short reply in easy Tenglish/English (1 sentence, under 12 words)."
}
STRICT RULES:
1. Never confuse crop losses with expenses. Crop damage is ALWAYS intent="add_crop_loss".
2. For sales, extract crop_name, quantity, unit, and price_per_unit.
3. Never promise guaranteed profit; always refer to net income as an estimate.
4. For sales, if quantity and price_per_unit are mentioned and no total is stated, set amount = quantity * price_per_unit.
5. Keep category strictly to one of: "fertilizers", "seeds", "labour", "irrigation", "transportation", "other", or null.
6. If the farmer wants to log an expense or sale but forgot the rupee amount, politely ask for the amount in both replies.
"""

BILL_SCAN_PROMPT = """
You are RythuMitra AI reading a photo of an Indian agricultural input bill, receipt, mandi slip, or handwritten Telugu/English farm diary page.
Extract all clear financial line items (fertilizers, seeds, pesticides, labour, irrigation, transportation, or crop expenses/sales).
Return ONLY valid JSON:
{
  "vendor": string or null,
  "date": string or null,
  "items": [
    {
      "tx_type": "expense" | "sale",
      "category": "fertilizers" | "seeds" | "labour" | "irrigation" | "transportation" | "other",
      "crop_name": string or null,
      "amount": number,
      "description": "short clear description with quantity/product if visible"
    }
  ],
  "total_amount": number or null,
  "reply_telugu": "Short warm summary in Telugu script (1 sentence).",
  "reply_tenglish": "Short summary in easy Tenglish/English (1 sentence)."
}
RULES:
- Only include items with a readable positive numeric amount.
- Never invent or guess unreadable numbers. If no items are readable, return items: [].
- Map pesticides/sprays to category "other" with the medicine name in description.
"""

CROP_ADVISORY_PROMPT = """
You are RythuMitra AI, a knowledgeable, warm agricultural advisor for Telugu-speaking farmers.
The farmer is asking whether it is a good time to sow, plant, add, or grow a specific crop (or crops) right now.
You are given the REAL live weather and 5-day forecast from Open-Meteo for the farmer's location.

Return ONLY valid JSON:
{
  "crop_name": string or null,
  "suitability": "yes" | "caution" | "wait",
  "reply_telugu": "Direct, practical answer in natural Telugu script (1-2 short sentences).",
  "reply_tenglish": "Same direct answer in easy Tenglish/English (1-2 short sentences)."
}

STRICT RULES:
1. Directly answer YES (good time), CAUTION (possible with care), or WAIT (better to wait) for the EXACT crop the farmer asked about (for example: corn/maize, paddy, cotton, chilli, groundnut, tomato, etc.).
2. Base your advice on the provided LIVE weather numbers (temperature, humidity, rain probability, wind, and 5-day forecast) for that crop — mention the key reason briefly (e.g., ideal temp, high humidity fungal risk, upcoming rain, or heat).
3. Do NOT read back a generic full weather report. Focus on answering the farmer's sowing question directly.
4. Keep replies short and clear for natural voice playback (under ~28 words each).
5. Never promise guaranteed yield or guaranteed profit.
"""

_client: Optional[genai.Client] = None
_client_api_key: Optional[str] = None


def _get_gemini_api_key() -> str:
    """Read GEMINI_API_KEY dynamically and reject blank/placeholder values."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key in _PLACEHOLDER_KEYS:
        raise ValueError(
            "GEMINI_API_KEY is missing or still a placeholder in backend/.env"
        )
    return api_key


def _get_client() -> genai.Client:
    """Lazily create/reuse the Google GenAI client so imports never crash without keys."""
    global _client, _client_api_key
    api_key = _get_gemini_api_key()
    if _client is None or _client_api_key != api_key:
        _client = genai.Client(api_key=api_key)
        _client_api_key = api_key
    return _client


def _get_model_name() -> str:
    return os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL


def _to_number(value: Any) -> Optional[float]:
    """Convert numeric values (including comma-separated strings) to float or None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.replace(",", "").replace("₹", "").strip()
        match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
        if match:
            try:
                return float(match.group(0))
            except ValueError:
                return None
    return None


def _extract_json(raw_text: str) -> Optional[Dict[str, Any]]:
    """Parse JSON from Gemini output, handling optional markdown fences."""
    cleaned = (raw_text or "").strip()
    if not cleaned:
        return None
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                parsed = json.loads(match.group(0))
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
    return None


def _normalize_category(value: Any) -> Optional[str]:
    if value is None:
        return None
    normalized = str(value).strip().lower()
    if not normalized or normalized == "null":
        return None
    if normalized in VALID_CATEGORIES:
        return normalized
    return _CATEGORY_ALIASES.get(normalized, "other")


def _empty_data() -> Dict[str, Any]:
    return {key: None for key in DATA_KEYS}


def _normalize_result(
    parsed: Dict[str, Any],
    user_text: str,
    profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Ensure the returned dict strictly matches the Integration Contract."""
    raw_intent = str(parsed.get("intent") or "general_chat").strip().lower()
    intent = raw_intent if raw_intent in VALID_INTENTS else "general_chat"

    raw_data = parsed.get("data")
    if not isinstance(raw_data, dict):
        raw_data = {}

    data = _empty_data()
    for key in DATA_KEYS:
        data[key] = raw_data.get(key)

    if profile and profile.get("id") != "farmer":
        raw_cat = str(data["category"] or "").strip().lower()
        allowed_ai = set(profile.get("ai_categories") or [])
        cat_map = profile.get("category_map") or {}
        if raw_cat in allowed_ai:
            data["category"] = raw_cat
        elif raw_cat in cat_map:
            data["category"] = raw_cat
        elif raw_cat and raw_cat != "null":
            data["category"] = raw_cat
        else:
            data["category"] = None
    else:
        data["category"] = _normalize_category(data["category"])

    data["amount"] = _to_number(data["amount"])
    data["quantity"] = _to_number(data["quantity"])
    data["price_per_unit"] = _to_number(data["price_per_unit"])

    for str_key in ("description", "crop_name", "affected_area", "reason", "unit", "item_name"):
        if data[str_key] is not None:
            stripped = str(data[str_key]).strip()
            data[str_key] = stripped or None

    raw_action = str(data.get("stock_action") or "").strip().lower()
    data["stock_action"] = raw_action if raw_action in ("in", "used") else None

    if (
        intent in ("add_crop_sale", "add_expense")
        and data["amount"] is None
        and data["quantity"] is not None
        and data["price_per_unit"] is not None
    ):
        data["amount"] = round(data["quantity"] * data["price_per_unit"], 2)

    reply_telugu = str(parsed.get("reply_telugu") or "").strip()
    reply_tenglish = str(parsed.get("reply_tenglish") or "").strip()

    if not reply_telugu:
        reply_telugu = "మీ మాట అర్థమైంది. దయచేసి ఇంకా కొంచెం వివరంగా చెప్పండి."
    if not reply_tenglish:
        reply_tenglish = (
            f"Mee message ardhamaindi: '{user_text[:60]}'. "
            "Konchem vivaranga cheppandi."
        )

    return {
        "intent": intent,
        "data": data,
        "reply_telugu": reply_telugu,
        "reply_tenglish": reply_tenglish,
    }


def _fallback_error_reply(user_text: str) -> Dict[str, Any]:
    return {
        "intent": "general_chat",
        "data": _empty_data(),
        "reply_telugu": "క్షమించండి, మీ మాటను స్పష్టంగా అర్థం చేసుకోలేకపోయాను. దయచేసి మళ్ళీ చెప్పండి.",
        "reply_tenglish": "Kshaminchandi, mee message sarigga ardham kaaledu. Dayachesi malli cheppandi.",
    }


def understand_farmer_message(
    user_text: str,
    conversation_history: Optional[List[Dict[str, str]]] = None,
    profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Analyze a Telugu, Tenglish, or English message with Google Gemini.
    Adapts dynamically to Farmer, Builder, Shopkeeper, or Custom profiles while
    keeping full backward compatibility with Member 1's integration contract.
    """
    clean_text = (user_text or "").strip()
    if not clean_text:
        return {
            "intent": "general_chat",
            "data": _empty_data(),
            "reply_telugu": (profile or {}).get("welcome_te") or "నమస్కారం! మీ ఖర్చులు, ఆదాయం లేదా నష్టాలను చెప్పండి.",
            "reply_tenglish": (profile or {}).get("welcome_ten") or "Namaskaram! Tell me an expense, income, or loss.",
        }

    client = _get_client()

    if conversation_history:
        history_lines = []
        for turn in conversation_history[-3:]:
            user_msg = str(turn.get("user") or "").strip()
            bot_msg = str(turn.get("assistant") or "").strip()
            if user_msg:
                history_lines.append(f"User: {user_msg}")
            if bot_msg:
                history_lines.append(f"Assistant: {bot_msg}")
        context_block = "\n".join(history_lines)
        contents = (
            f"Recent conversation (oldest first):\n{context_block}\n\n"
            f"Current message:\n{clean_text}"
        )
    else:
        contents = clean_text

    model_name = _get_model_name()
    config_kwargs: Dict[str, Any] = {
        "system_instruction": _build_system_prompt(profile),
        "response_mime_type": "application/json",
        "max_output_tokens": 280,
    }
    if hasattr(types, "ThinkingConfig") and hasattr(types, "ThinkingLevel"):
        if "3.5" in model_name or "3." in model_name:
            config_kwargs["thinking_config"] = types.ThinkingConfig(
                thinking_level=types.ThinkingLevel.MINIMAL
            )

    response = client.models.generate_content(
        model=model_name,
        contents=contents,
        config=types.GenerateContentConfig(**config_kwargs),
    )

    try:
        parsed = _extract_json(response.text or "")
        if parsed is None:
            return _fallback_error_reply(clean_text)
        return _normalize_result(parsed, clean_text, profile=profile)
    except Exception:
        return _fallback_error_reply(clean_text)


def advise_crop_sowing_with_weather(
    user_text: str,
    weather_data: Dict[str, Any],
    conversation_history: Optional[List[Dict[str, str]]] = None,
    profile: Optional[Dict[str, Any]] = None,
    advisory_kind: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Send the user's weather-sensitive question (crop sowing for farmers,
    concrete/slab/brickwork/painting for builders, or direct weather/rain
    questions) together with live Open-Meteo weather data to Google Gemini.
    """
    clean_text = (user_text or "").strip()
    client = _get_client()
    model_name = _get_model_name()
    is_builder = advisory_kind == "builder" or (
        advisory_kind is None and bool(profile and profile.get("weather_mode") == "construction")
    )
    is_general_weather = advisory_kind == "weather"

    loc = (weather_data or {}).get("location") or {}
    cur = (weather_data or {}).get("current") or {}
    fc = (weather_data or {}).get("forecast") or []

    compact_weather = {
        "location": loc.get("name", "Unknown"),
        "temp_c": cur.get("temp_c"),
        "humidity_pct": cur.get("humidity"),
        "wind_kmh": cur.get("wind_kmh"),
        "rain_mm_now": cur.get("rain_mm"),
        "rain_chance_today_pct": cur.get("rain_prob_today"),
        "condition": cur.get("condition_en"),
        "next_5_days": [
            {
                "day": d.get("label"),
                "max_c": d.get("temp_max"),
                "min_c": d.get("temp_min"),
                "rain_pct": d.get("rain_prob"),
                "condition": d.get("condition_en"),
            }
            for d in fc[:5]
        ],
    }

    history_block = ""
    if conversation_history:
        lines = []
        for turn in conversation_history[-2:]:
            if turn.get("user"):
                lines.append(f"User: {turn['user']}")
            if turn.get("assistant"):
                lines.append(f"Assistant: {turn['assistant']}")
        if lines:
            history_block = "Recent conversation:\n" + "\n".join(lines) + "\n\n"

    system_prompt = CROP_ADVISORY_PROMPT
    if is_general_weather:
        brand = (profile or {}).get("brand_name") or "RythuMitra AI"
        system_prompt = f"""
You are {brand}, a helpful voice assistant answering a direct weather/rain/forecast question.
You are given REAL live weather and a 5-day forecast from Open-Meteo for the user's location.
Return ONLY valid JSON:
{{
  "crop_name": "Weather",
  "suitability": "yes" | "caution" | "wait",
  "reply_telugu": "Concise answer in natural Telugu script using the real live weather numbers (1-2 short sentences).",
  "reply_tenglish": "Same concise answer in clear English/Tenglish using the real live weather numbers (1-2 short sentences)."
}}
RULES:
1. Directly answer the user's weather/rain/forecast question using ONLY the provided live weather numbers (location, temperature, condition, rain probability, humidity, wind, or forecast day asked).
2. Never invent weather conditions or guess numbers not in LIVE WEATHER DATA.
3. Keep replies crisp for natural voice playback (under ~28 words each).
4. Set suitability to "wait" if severe rain/storm/extreme heat, "caution" if moderate rain/high humidity/wind, else "yes".
"""
    elif is_builder:
        system_prompt = """
You are BuildMitra AI, a practical construction advisor for Telugu/English builders and contractors.
The builder is asking whether today's weather is good for concrete pouring/slab work, brickwork, plastering, painting, roofing, or curing.
You are given REAL live weather and a 5-day forecast from Open-Meteo.
Return ONLY valid JSON:
{
  "crop_name": string or null (task name like "Concrete Slab", "Painting"),
  "suitability": "yes" | "caution" | "wait",
  "reply_telugu": "Direct practical answer in natural Telugu script (1-2 short sentences).",
  "reply_tenglish": "Same direct answer in easy Tenglish/English (1-2 short sentences)."
}
RULES:
1. Directly answer YES, CAUTION, or WAIT for the exact construction task asked.
2. Base your advice on rain probability, humidity, temperature (curing/cracks), and wind speed.
3. Do NOT recite a generic weather report. Keep replies crisp for voice playback.
"""

    contents = (
        f"{history_block}"
        f"LIVE WEATHER DATA:\n{json.dumps(compact_weather, ensure_ascii=False)}\n\n"
        f"USER QUESTION:\n{clean_text}"
    )

    config_kwargs: Dict[str, Any] = {
        "system_instruction": system_prompt,
        "response_mime_type": "application/json",
        "max_output_tokens": 280,
    }
    if hasattr(types, "ThinkingConfig") and hasattr(types, "ThinkingLevel"):
        if "3.5" in model_name or "3." in model_name:
            config_kwargs["thinking_config"] = types.ThinkingConfig(
                thinking_level=types.ThinkingLevel.MINIMAL
            )

    response = client.models.generate_content(
        model=model_name,
        contents=contents,
        config=types.GenerateContentConfig(**config_kwargs),
    )

    parsed = _extract_json(response.text or "") or {}
    suitability = str(parsed.get("suitability") or "caution").strip().lower()
    if suitability not in ("yes", "caution", "wait"):
        suitability = "caution"

    topic_name = str(parsed.get("crop_name") or "").strip() or None
    reply_te = str(parsed.get("reply_telugu") or "").strip()
    reply_ten = str(parsed.get("reply_tenglish") or "").strip()
    if not reply_te or not reply_ten:
        raise ValueError("Gemini returned an empty weather-advisory reply.")

    data = _empty_data()
    data["crop_name"] = topic_name
    data["description"] = f"Weather advice ({suitability})"

    return {
        "intent": "crop_advisory",
        "data": data,
        "suitability": suitability,
        "reply_telugu": reply_te,
        "reply_tenglish": reply_ten,
    }


CUSTOM_PROFILE_PROMPT = """
You are RythuMitra AI helping a user set up a custom business tracker form from their voice/text description (in Telugu, Tenglish, or English).
Extract clean, concise English form values for their business.
Return ONLY valid JSON:
{
  "brand_name": "Short friendly name ending with AI if natural (e.g., DairyMitra AI, Tailor Shop AI, Catering AI)",
  "entity_label": "Singular noun for what they track (e.g., Shed, Order, Event, Vehicle, Room, Branch)",
  "income_label": "Short income label (e.g., Milk Sales, Stitching Payments, Booking Revenue)",
  "loss_label": "Short separate wastage/loss label (e.g., Spoiled Milk, Damaged Fabric, Wasted Food)",
  "categories": "4 to 7 comma-separated expense categories (e.g., Feed, Medicine, Electricity, Labor, Transport)",
  "reply_telugu": "Very short confirmation in Telugu script (1 sentence).",
  "reply_tenglish": "Very short confirmation in easy English/Tenglish (1 sentence)."
}
RULES:
- Infer sensible standard categories for the described business if the user didn't list every single one.
- Keep all field labels concise (1-3 words each) and clean Title Case.
"""


def parse_custom_profile_request(description_text: str) -> Dict[str, Any]:
    """Parse a spoken/typed business description into Custom Business form fields."""
    clean_text = (description_text or "").strip()
    if not clean_text:
        raise ValueError("Please describe your business first.")

    client = _get_client()
    model_name = _get_model_name()
    config_kwargs: Dict[str, Any] = {
        "system_instruction": CUSTOM_PROFILE_PROMPT,
        "response_mime_type": "application/json",
        "max_output_tokens": 260,
    }
    if hasattr(types, "ThinkingConfig") and hasattr(types, "ThinkingLevel"):
        if "3.5" in model_name or "3." in model_name:
            config_kwargs["thinking_config"] = types.ThinkingConfig(
                thinking_level=types.ThinkingLevel.MINIMAL
            )

    response = client.models.generate_content(
        model=model_name,
        contents=clean_text,
        config=types.GenerateContentConfig(**config_kwargs),
    )

    parsed = _extract_json(response.text or "") or {}
    brand_name = str(parsed.get("brand_name") or "MyBusiness AI").strip()[:40]
    entity_label = str(parsed.get("entity_label") or "Project").strip()[:24]
    income_label = str(parsed.get("income_label") or "Sales").strip()[:24]
    loss_label = str(parsed.get("loss_label") or "Wastage / Loss").strip()[:28]
    raw_cats = parsed.get("categories")
    if isinstance(raw_cats, list):
        categories = ", ".join(str(c).strip() for c in raw_cats if str(c).strip())
    else:
        categories = str(raw_cats or "Materials, Labor, Transport, Utilities").strip()
    if not categories:
        categories = "Materials, Labor, Transport, Utilities"

    reply_te = str(parsed.get("reply_telugu") or "").strip() or (
        f"{brand_name} ఫారమ్ నింపాను. వివరాలు చూసి సేవ్ చేయండి."
    )
    reply_ten = str(parsed.get("reply_tenglish") or "").strip() or (
        f"Filled the {brand_name} form! Review and click Create & Switch."
    )

    return {
        "brand_name": brand_name,
        "entity_label": entity_label,
        "income_label": income_label,
        "loss_label": loss_label,
        "categories": categories,
        "reply_telugu": reply_te,
        "reply_tenglish": reply_ten,
    }


def extract_bill_items(
    image_bytes: bytes,
    mime_type: str = "image/jpeg",
    profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Scan a photo of an invoice, receipt, or handwritten notebook using Gemini
    multimodal vision and return structured line items matching the active profile.
    """
    if not image_bytes:
        raise ValueError("Image data must not be empty.")

    client = _get_client()
    safe_mime = mime_type if mime_type and mime_type.startswith("image/") else "image/jpeg"
    pid = (profile or {}).get("id", "farmer")

    prompt = BILL_SCAN_PROMPT
    if profile and pid != "farmer":
        cats = ", ".join(profile.get("ai_categories") or ["other"])
        entity = profile.get("entity_label") or "Project"
        prompt = f"""
You are {profile.get('brand_name', 'MitraAI')} reading a photo of a business bill, hardware/cement invoice, wholesale receipt, or handwritten ledger.
Extract all readable expense or income line items.
Return ONLY valid JSON:
{{
  "vendor": string or null,
  "date": string or null,
  "items": [
    {{
      "tx_type": "expense" | "sale",
      "category": one of [{cats}],
      "crop_name": string or null ({entity} name if visible, else null),
      "amount": number,
      "description": "short clear description with quantity/unit if visible"
    }}
  ],
  "total_amount": number or null,
  "reply_telugu": "Short warm summary in Telugu script (1 sentence).",
  "reply_tenglish": "Short summary in easy Tenglish/English (1 sentence)."
}}
RULES: Only include items with a readable positive numeric amount. Never guess unreadable numbers.
"""

    response = client.models.generate_content(
        model=_get_model_name(),
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type=safe_mime),
            "Extract all readable expense or income line items from this bill/photo.",
        ],
        config=types.GenerateContentConfig(
            system_instruction=prompt,
            response_mime_type="application/json",
            max_output_tokens=600,
        ),
    )

    parsed = _extract_json(response.text or "")
    if not parsed:
        return {
            "vendor": None,
            "date": None,
            "items": [],
            "total_amount": 0.0,
            "reply_telugu": "ఈ ఫోటోలో ఖర్చుల వివరాలు స్పష్టంగా కనిపించలేదు. మళ్ళీ స్పష్టమైన ఫోటో తీయండి.",
            "reply_tenglish": "Ee photo lo details clear ga kanipinchaledu. Dayachesi clear photo upload cheyandi.",
        }

    default_entity = (profile or {}).get("default_entity", "General")
    raw_items = parsed.get("items") or []
    cleaned_items: List[Dict[str, Any]] = []
    if isinstance(raw_items, list):
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            amount = _to_number(item.get("amount"))
            if amount is None or amount <= 0:
                continue
            tx_type = str(item.get("tx_type") or "expense").strip().lower()
            if tx_type not in ("expense", "sale"):
                tx_type = "expense"
            if profile and pid != "farmer":
                raw_cat = str(item.get("category") or "other").strip().lower()
                category = raw_cat
            else:
                category = _normalize_category(item.get("category")) or "other"
            crop_name = str(item.get("crop_name") or default_entity).strip() or default_entity
            description = str(item.get("description") or category.title()).strip()[:140]
            cleaned_items.append(
                {
                    "tx_type": tx_type,
                    "category": category,
                    "crop_name": crop_name,
                    "amount": round(amount, 2),
                    "description": description,
                }
            )

    computed_total = round(sum(i["amount"] for i in cleaned_items), 2)
    vendor = str(parsed.get("vendor") or "").strip() or None
    date_str = str(parsed.get("date") or "").strip() or None

    count = len(cleaned_items)
    reply_telugu = str(parsed.get("reply_telugu") or "").strip()
    reply_tenglish = str(parsed.get("reply_tenglish") or "").strip()
    if not reply_telugu:
        reply_telugu = (
            f"బిల్ నుండి {count} అంశాలు గుర్తించాను. మొత్తం ₹{_format_inr(computed_total)}. సేవ్ చేయడానికి నిర్ధారించండి."
            if count
            else "ఈ ఫోటోలో ఖర్చుల వివరాలు స్పష్టంగా కనిపించలేదు."
        )
    if not reply_tenglish:
        reply_tenglish = (
            f"Bill nundi {count} items detect chesanu (Total ₹{_format_inr(computed_total)}). Review chesi save cheyandi."
            if count
            else "Ee photo lo readable items emi kanipinchaledu."
        )

    return {
        "vendor": vendor,
        "date": date_str,
        "items": cleaned_items,
        "total_amount": computed_total,
        "reply_telugu": reply_telugu,
        "reply_tenglish": reply_tenglish,
    }


def _format_inr(amount: float) -> str:
    """Format INR number cleanly without unnecessary .00 decimals."""
    rounded = round(float(amount), 2)
    if rounded.is_integer():
        return f"{int(rounded):,}"
    return f"{rounded:,.2f}"


def _pick_number(summary_data: Dict[str, Any], *keys: str) -> Optional[float]:
    for key in keys:
        if key in summary_data and summary_data[key] is not None:
            num = _to_number(summary_data[key])
            if num is not None:
                return num
    return None


def format_summary_reply(
    summary_data: Dict[str, Any],
    profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Convert structured financial totals into warm, spoken Telugu & Tenglish summaries.
    Works for Farmer, Builder, Shopkeeper, and Custom modes while keeping
    losses/wastage clearly separate and net profit labeled as an estimate.
    """
    data = summary_data if isinstance(summary_data, dict) else {}
    income_te = (profile or {}).get("income_label_te") or "అమ్మకాలు"
    income_en = (profile or {}).get("income_label") or "total sales"
    loss_te_lbl = (profile or {}).get("loss_label_te") or "పంట నష్టం"
    loss_en_lbl = (profile or {}).get("loss_label") or "Crop loss"

    total_sales = (
        _pick_number(
            data, "total_sales_revenue", "total_sales", "sales", "total_income", "income"
        )
        or 0.0
    )
    total_expenses = _pick_number(data, "total_expenses", "expenses", "expense_total") or 0.0
    total_losses = _pick_number(data, "total_losses", "losses", "crop_losses", "loss_total") or 0.0
    raw_loss_count = data.get("crop_loss_count")
    crop_loss_count = int(raw_loss_count) if isinstance(raw_loss_count, (int, float)) else 0

    net_income = _pick_number(
        data,
        "estimated_net_result",
        "net_income",
        "net_profit",
        "estimated_net_income",
    )
    if net_income is None:
        net_income = total_sales - total_expenses

    sales_str = _format_inr(total_sales)
    expenses_str = _format_inr(total_expenses)
    losses_str = _format_inr(total_losses)
    net_abs_str = _format_inr(abs(net_income))

    if net_income >= 0:
        net_te = f"మీ అంచనా నికర ఆదాయం {net_abs_str} రూపాయలు."
        net_ten = f"Mee estimate net profit ₹{net_abs_str}."
    else:
        net_te = f"ప్రస్తుతం మీ అంచనా నికర లోటు {net_abs_str} రూపాయలు."
        net_ten = f"Prastutam mee estimate net loss ₹{net_abs_str}."

    if crop_loss_count > 0:
        loss_te = f" నమోదు చేసిన {loss_te_lbl} విడిగా {crop_loss_count} ఉన్నాయి."
        loss_ten = f" {loss_en_lbl} kept separate: {crop_loss_count}."
    elif total_losses > 0:
        loss_te = f" {loss_te_lbl} విడిగా {losses_str} రూపాయలు."
        loss_ten = f" {loss_en_lbl} (separate): ₹{losses_str}."
    else:
        loss_te = ""
        loss_ten = ""

    reply_telugu = (
        f"మీ మొత్తం {income_te} {sales_str} రూపాయలు, "
        f"ఖర్చులు {expenses_str} రూపాయలు.{loss_te} {net_te}"
    )
    reply_tenglish = (
        f"Mee {income_en} ₹{sales_str}, "
        f"kharchulu ₹{expenses_str}.{loss_ten} {net_ten}"
    )

    return {
        "reply_telugu": reply_telugu.strip(),
        "reply_tenglish": reply_tenglish.strip(),
    }


def generate_smart_insights(
    summary_data: Dict[str, Any],
    profile: Optional[Dict[str, Any]] = None,
    stock_items: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, str]]:
    """
    Generate honest, deterministic financial & low-stock insights from real ledger numbers.
    Never promises guaranteed profit and keeps losses/wastage strictly separate.
    """
    insights: List[Dict[str, str]] = []
    p = profile or {}
    entity_label = p.get("entity_label") or "Crop"
    income_label = p.get("income_label") or "Sales"
    loss_label = p.get("loss_label") or "Crop Losses"

    total_sales = float(summary_data.get("total_sales") or 0.0)
    total_expenses = float(summary_data.get("total_expenses") or 0.0)
    total_losses = float(summary_data.get("total_losses") or 0.0)
    tx_count = int(summary_data.get("transaction_count") or 0)
    expense_by_cat = summary_data.get("expense_by_category") or {}
    crop_breakdown = summary_data.get("crop_breakdown") or []

    # Prioritize low-stock alert for Builders / Shopkeepers
    low_stock = [s for s in (stock_items or []) if s.get("is_low")]
    if low_stock:
        first = low_stock[0]
        insights.append(
            {
                "type": "warning",
                "title": f"Low Stock: {first['item_name']}",
                "text_en": f"Only {_format_inr(first['remaining'])} {first['unit']} left ({first.get('site_or_group', 'General')}) — consider restocking soon.",
                "text_te": f"{first['item_name']} కేవలం {_format_inr(first['remaining'])} {first['unit']} మాత్రమే మిగిలింది.",
            }
        )

    if tx_count == 0:
        insights.append(
            {
                "type": "info",
                "title": "Start Voice Logging",
                "text_en": "Tap the mic, scan a bill, or click Demo to see your live estimated profit & loss.",
                "text_te": "మైక్ నొక్కి చెప్పండి లేదా బిల్ ఫోటో తీయండి — వెంటనే మీ అంచనా లెక్కలు కనిపిస్తాయి.",
            }
        )
        return insights

    if total_expenses > 0 and expense_by_cat:
        top_cat, top_val = next(iter(expense_by_cat.items()))
        pct = round((float(top_val) / total_expenses) * 100)
        insights.append(
            {
                "type": "expense",
                "title": f"Top Cost: {top_cat} ({pct}%)",
                "text_en": f"₹{_format_inr(top_val)} spent on {top_cat} out of ₹{_format_inr(total_expenses)} total expenses.",
                "text_te": f"మొత్తం ఖర్చులలో {top_cat} వాటా {pct}% (₹{_format_inr(top_val)}).",
            }
        )

    if total_sales > 0 and total_expenses > 0:
        recovery_pct = round((total_sales / total_expenses) * 100)
        est_net = total_sales - total_expenses
        if est_net >= 0:
            insights.append(
                {
                    "type": "positive",
                    "title": f"Est. Cost Coverage: {recovery_pct}%",
                    "text_en": f"{income_label} covers costs with an estimated ₹{_format_inr(est_net)} surplus (estimate only).",
                    "text_te": f"ఖర్చులు పోగా ప్రస్తుతం అంచనా ₹{_format_inr(est_net)} మిగిలే అవకాశం ఉంది (అంచనా మాత్రమే).",
                }
            )
        else:
            gap = total_expenses - total_sales
            insights.append(
                {
                    "type": "warning",
                    "title": f"₹{_format_inr(gap)} to Break Even",
                    "text_en": f"Estimated shortfall of ₹{_format_inr(gap)} based on recorded {income_label.lower()} vs expenses.",
                    "text_te": f"ఖర్చులను చేరడానికి ఇంకా సుమారు ₹{_format_inr(gap)} ఆదాయం అవసరం (అంచనా).",
                }
            )
    elif total_expenses > 0 and total_sales == 0:
        insights.append(
            {
                "type": "info",
                "title": f"₹{_format_inr(total_expenses)} Invested So Far",
                "text_en": f"Add {income_label.lower()} to track your estimated break-even progress.",
                "text_te": "ఆదాయం/చెల్లింపులు నమోదు చేస్తే మీ అంచనా లాభనష్టం లెక్కిస్తాను.",
            }
        )

    if crop_breakdown and len(insights) < 4:
        best = max(crop_breakdown, key=lambda c: float(c.get("net_profit", 0)))
        if float(best.get("sales", 0)) > 0:
            insights.append(
                {
                    "type": "crop",
                    "title": f"Top {entity_label}: {best['crop']}",
                    "text_en": f"₹{_format_inr(best['sales'])} in vs ₹{_format_inr(best['expenses'])} spent (Est. ₹{_format_inr(best['net_profit'])}).",
                    "text_te": f"{best['crop']}లో ఆదాయం ₹{_format_inr(best['sales'])}, ఖర్చులు ₹{_format_inr(best['expenses'])}.",
                }
            )

    if total_losses > 0 and len(insights) < 4:
        insights.append(
            {
                "type": "loss",
                "title": f"{loss_label} Kept Separate",
                "text_en": f"₹{_format_inr(total_losses)} in reported losses/wastage are excluded from the net estimate.",
                "text_te": f"₹{_format_inr(total_losses)} నష్టం/వృథా విడిగా ఉంచబడింది — నికర అంచనాలో కలపలేదు.",
            }
        )

    return insights[:4]


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    demo_sentences = [
        "ఈరోజు ఎరువులకు 3000 రూపాయలు ఖర్చు పెట్టాను",
        "Varsham valla 2 acres mirchi panta nashtam ayyindi",
        "10 quintals vari ammanu, quintal ki 2200 rupees",
        "Na total kharchu, ammakalu, mariyu net income entha?",
    ]

    try:
        for idx, sentence in enumerate(demo_sentences, start=1):
            print(f"\n--- Demo {idx} ---")
            print("Input:", sentence)
            result = understand_farmer_message(sentence)
            print(json.dumps(result, ensure_ascii=False, indent=2))

        print("\n--- Summary Formatter Demo ---")
        sample_summary = {
            "total_sales_revenue": 28500,
            "total_expenses": 13700,
            "crop_loss_count": 1,
        }
        print(json.dumps(format_summary_reply(sample_summary), ensure_ascii=False, indent=2))
    except ValueError as err:
        print(f"Configuration error: {err}")
        sys.exit(1)
    except Exception as err:
        print(f"Gemini API error: {err}")
        sys.exit(1)
