import asyncio
import os
import re
from typing import Any, Dict, List, Optional

try:
    from backend.ai_agent import (
        advise_crop_sowing_with_weather,
        format_summary_reply,
        understand_farmer_message,
    )
except ImportError:
    try:
        from ai_agent import (
            advise_crop_sowing_with_weather,
            format_summary_reply,
            understand_farmer_message,
        )
    except ImportError:
        advise_crop_sowing_with_weather = None
        format_summary_reply = None
        understand_farmer_message = None

_GEMINI_PLACEHOLDERS = {
    "",
    "paste_your_gemini_key_here",
    "your_gemini_api_key_here",
}

_INTENT_MAP = {
    "add_expense": "log_expense",
    "add_crop_sale": "log_sale",
    "add_crop_loss": "log_loss",
    "stock_update": "stock_update",
    "get_summary": "get_summary",
    "get_expenses": "get_summary",
    "get_sales": "get_summary",
    "get_losses": "get_summary",
    "general_chat": "advice",
}

_CATEGORY_MAP = {
    "fertilizers": "Fertilizer",
    "seeds": "Seeds",
    "labour": "Labor",
    "irrigation": "Irrigation",
    "transportation": "Transport",
    "other": "General",
}


def _fallback_parse(
    text: str,
    language: str,
    summary_context: str = "",
    profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Rule-based parser so RythuMitra AI works reliably even offline or without API keys."""
    lower = text.lower()
    p = profile or {}
    is_farmer = p.get("id", "farmer") == "farmer"
    default_entity = p.get("default_entity") or "General"
    sale_cat = p.get("sale_category") or "Crop Sale"
    loss_cat = p.get("loss_category") or "Weather Loss"

    # Prefer numbers not followed by a physical quantity unit (e.g. skip "50 bags" and pick "18000")
    stripped_units = re.sub(
        r"\b\d+(?:,\d+)*(?:\.\d+)?\s*(?:bags?|pcs|pieces?|kg|kgs|quintals?|acres?|tins?|loads?|units?|litres?|liters?|months?|days?|బస్తాలు|బస్తా|కిలోలు|ఎకరాలు|క్వింటాళ్ళు)\b",
        " ",
        lower,
    )
    money_nums = [float(m.replace(",", "")) for m in re.findall(r"\d+(?:,\d+)*(?:\.\d+)?", stripped_units)]
    if money_nums:
        amount = max(money_nums)
    else:
        num_match = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)", lower)
        amount = float(num_match.group(1).replace(",", "")) if num_match else None

    crop = default_entity if not is_farmer else "General"
    if is_farmer:
        crop_map = {
            "paddy": "Paddy", "rice": "Paddy", "vari": "Paddy", "వరి": "Paddy",
            "cotton": "Cotton", "patti": "Cotton", "పత్తి": "Cotton",
            "chilli": "Chilli", "mirchi": "Chilli", "మిర్చి": "Chilli",
            "maize": "Maize", "mokka": "Maize",
            "turmeric": "Turmeric", "pasupu": "Turmeric",
            "tomato": "Vegetables", "veg": "Vegetables", "kooragayalu": "Vegetables",
        }
        for key, val in crop_map.items():
            if key in lower or key in text:
                crop = val
                break

    category = "General"
    if not is_farmer:
        for key, val in (p.get("category_map") or {}).items():
            if key != "other" and (key in lower or key in text):
                category = val
                break
    else:
        cat_map = {
            "urea": "Fertilizer", "dap": "Fertilizer", "fertilizer": "Fertilizer", "eruvu": "Fertilizer", "ఎరువు": "Fertilizer",
            "seed": "Seeds", "vitthanam": "Seeds", "vithanalu": "Seeds", "విత్తనాలు": "Seeds",
            "pesticide": "Pesticide", "mandhu": "Pesticide", "మందు": "Pesticide",
            "labor": "Labor", "labour": "Labor", "kooli": "Labor", "coolie": "Labor", "కూలీ": "Labor",
            "tractor": "Machinery", "machine": "Machinery", "ట్రాక్టర్": "Machinery",
            "water": "Irrigation", "motor": "Irrigation", "current": "Irrigation",
            "transport": "Transport", "auto": "Transport", "lorry": "Transport",
        }
        for key, val in cat_map.items():
            if key in lower or key in text:
                category = val
                break

    summary_words = ["summary", "total", "balance", "profit", "entha", "lekka", "మొత్తం", "లాభం", "ఖర్చు ఎంత"]
    loss_words = ["loss", "nashtam", "damage", "flood", "rain", "varsham", "wastage", "spoil", "expired", "నష్టం", "వృథా", "దెబ్బతింది"]
    sale_words = ["sold", "sale", "sales", "ammanu", "ammina", "vachindi", "income", "payment", "received", "mandi", "అమ్మాను", "ఆదాయం", "చెల్లింపు"]
    expense_words = ["spent", "expense", "bought", "paid", "pettanu", "kharchu", "konna", "ichanu", "ఖర్చు", "కొన్నాను", "ఇచ్చాను"]

    if any(w in lower or w in text for w in summary_words) and amount is None:
        intent = "get_summary"
    elif any(w in lower or w in text for w in loss_words) and amount:
        intent = "log_loss"
        category = loss_cat
    elif any(w in lower or w in text for w in sale_words) and amount:
        intent = "log_sale"
        category = sale_cat
    elif (any(w in lower or w in text for w in expense_words) or category != "General") and amount:
        intent = "log_expense"
    elif amount:
        intent = "log_expense"
    else:
        intent = "advice"

    if intent == "log_expense":
        reply_te = f"{crop} కోసం ₹{amount:,.0f} ({category}) ఖర్చు నమోదు చేయబడింది."
        reply_ten = f"{crop} kosam ₹{amount:,.0f} ({category}) kharchu save chesanu."
        reply_en = f"Saved ₹{amount:,.0f} expense for {crop} under {category}."
    elif intent == "log_sale":
        reply_te = f"{crop} — ₹{amount:,.0f} ({sale_cat}) ఆదాయం నమోదు చేయబడింది."
        reply_ten = f"{crop} — ₹{amount:,.0f} ({sale_cat}) income save chesanu."
        reply_en = f"Recorded ₹{amount:,.0f} {sale_cat.lower()} for {crop}."
    elif intent == "log_loss":
        reply_te = f"{crop} — ₹{amount:,.0f} ({loss_cat}) విడిగా నమోదు చేయబడింది."
        reply_ten = f"{crop} — ₹{amount:,.0f} ({loss_cat}) vidiga record chesanu."
        reply_en = f"Recorded ₹{amount:,.0f} {loss_cat.lower()} separately for {crop}."
    elif intent == "get_summary":
        parsed_sum = _parse_summary_context(summary_context)
        if parsed_sum and format_summary_reply is not None:
            sr = format_summary_reply(parsed_sum, profile=profile)
            reply_te = sr["reply_telugu"]
            reply_ten = sr["reply_tenglish"]
            reply_en = sr["reply_tenglish"]
        else:
            reply_te = f"మీ అంచనా లెక్కల సారాంశం: {summary_context}"
            reply_ten = f"Mee estimate summary idigo: {summary_context}"
            reply_en = f"Here is your estimated summary: {summary_context}"
    else:
        reply_te = p.get("welcome_te") or "నమస్కారం! మీ ఖర్చులు, అమ్మకాలు లేదా నష్టాలను చెప్పండి."
        reply_ten = p.get("welcome_ten") or "Namaskaram! Tell me an expense, income, or loss."
        reply_en = p.get("welcome_ten") or "Hello! Tell me an expense, income, or loss."

    replies = {"telugu": reply_te, "tenglish": reply_ten, "english": reply_en}
    return {
        "intent": intent,
        "amount": amount,
        "category": category,
        "crop": crop,
        "description": text.strip()[:120],
        "reply_text": replies.get(language, reply_ten),
        "reply_telugu": reply_te,
        "reply_tenglish": reply_en if language == "english" else reply_ten,
        "extracted_data": {
            "crop_name": crop,
            "category": category,
            "amount": amount,
            "description": text.strip()[:120],
            "quantity": None,
            "unit": None,
            "price_per_unit": None,
            "affected_area": None,
            "reason": None,
        },
    }


def _parse_summary_context(summary_context: str) -> Optional[Dict[str, float]]:
    """Extract numeric totals from analytics_service.format_summary_for_ai() output."""
    if not summary_context:
        return None
    patterns = {
        "total_sales": r"Sales(?:/Income|\s+Revenue)?:\s*₹?(-?[\d,]+(?:\.\d+)?)",
        "total_expenses": r"Expenses:\s*₹?(-?[\d,]+(?:\.\d+)?)",
        "total_losses": r"(?:Reported Losses(?:/Wastage)? \(separate\)|Losses):\s*₹(-?[\d,]+(?:\.\d+)?)",
        "net_income": r"(?:Estimated Net Result|Net Profit/Loss):\s*₹?(-?[\d,]+(?:\.\d+)?)",
    }
    extracted: Dict[str, float] = {}
    for key, pattern in patterns.items():
        match = re.search(pattern, summary_context)
        if match:
            try:
                extracted[key] = float(match.group(1).replace(",", ""))
            except ValueError:
                pass
    return extracted or None


def _adapt_agent_result(
    agent_result: Dict[str, Any],
    text: str,
    language: str,
    summary_context: str = "",
    profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Map ai_agent schema to the schema expected by backend/main.py for any profession mode."""
    raw_intent = str(agent_result.get("intent") or "general_chat")
    mapped_intent = _INTENT_MAP.get(raw_intent, "advice")
    data = agent_result.get("data") or {}
    p = profile or {}
    is_farmer = p.get("id", "farmer") == "farmer"

    if mapped_intent == "log_sale":
        category = p.get("sale_category") or "Crop Sale"
    elif mapped_intent == "log_loss":
        if not is_farmer:
            category = p.get("loss_category") or "Material Wastage"
        else:
            reason_lower = str(data.get("reason") or "").lower()
            if any(w in reason_lower for w in ("pest", "bug", "worm", "disease", "పురుగు")):
                category = "Pest Loss"
            elif any(w in reason_lower for w in ("rain", "flood", "storm", "wind", "drought", "వర్షం")):
                category = "Weather Loss"
            else:
                category = "Weather Loss" if not reason_lower else "Crop Loss"
    else:
        raw_cat = str(data.get("category") or "other").lower()
        cat_map = p.get("category_map") or _CATEGORY_MAP
        category = cat_map.get(raw_cat, raw_cat.title() if not is_farmer and raw_cat not in ("", "other") else "General")

    default_entity = p.get("default_entity") or "General"
    crop = str(data.get("crop_name") or default_entity).strip() or default_entity

    desc_parts = []
    if data.get("description"):
        desc_parts.append(str(data["description"]).strip())
    if mapped_intent in ("log_sale", "log_expense") and data.get("quantity") is not None:
        unit = f" {data['unit']}" if data.get("unit") else ""
        price = (
            f" @ ₹{data['price_per_unit']:,.0f}"
            if isinstance(data.get("price_per_unit"), (int, float))
            else ""
        )
        qty_val = data["quantity"]
        qty_fmt = int(qty_val) if isinstance(qty_val, float) and qty_val.is_integer() else qty_val
        qty_label = f"{qty_fmt}{unit}{price}"
        if qty_label not in " ".join(desc_parts):
            desc_parts.append(qty_label)
    if mapped_intent == "log_loss":
        if data.get("affected_area"):
            desc_parts.append(f"Area: {data['affected_area']}")
        if data.get("reason"):
            desc_parts.append(f"Reason: {data['reason']}")
    description = " | ".join(desc_parts) if desc_parts else text.strip()[:120]

    lang_norm = (language or "tenglish").strip().lower()
    reply_te = str(agent_result.get("reply_telugu") or "").strip()
    reply_ten = str(agent_result.get("reply_tenglish") or "").strip()

    if mapped_intent == "get_summary" and format_summary_reply is not None:
        parsed_summary = _parse_summary_context(summary_context)
        if parsed_summary:
            summary_replies = format_summary_reply(parsed_summary, profile=profile)
            reply_te = summary_replies["reply_telugu"]
            reply_ten = summary_replies["reply_tenglish"]

    reply_text = reply_te if lang_norm in ("telugu", "te") else reply_ten

    return {
        "intent": mapped_intent,
        "amount": data.get("amount"),
        "category": category,
        "crop": crop,
        "description": description[:150],
        "reply_text": reply_text or "Saved successfully.",
        "reply_telugu": reply_te or reply_text,
        "reply_tenglish": reply_ten or reply_text,
        "extracted_data": data,
    }


async def analyze_farmer_message(
    text: str,
    language: str,
    summary_context: str = "",
    conversation_history: Optional[List[Dict[str, str]]] = None,
    profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if (
        api_key in _GEMINI_PLACEHOLDERS
        or understand_farmer_message is None
        or format_summary_reply is None
    ):
        return _fallback_parse(text, language, summary_context, profile=profile)

    try:
        agent_result = await asyncio.to_thread(
            understand_farmer_message,
            text,
            conversation_history,
            profile,
        )
        return _adapt_agent_result(agent_result, text, language, summary_context, profile=profile)
    except Exception:
        return _fallback_parse(text, language, summary_context, profile=profile)


async def answer_sowing_question(
    text: str,
    language: str,
    weather_data: Dict[str, Any],
    conversation_history: Optional[List[Dict[str, str]]] = None,
    profile: Optional[Dict[str, Any]] = None,
    advisory_kind: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Ask Gemini to answer a sowing, construction-weather, or live weather question."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key in _GEMINI_PLACEHOLDERS or advise_crop_sowing_with_weather is None:
        return None

    result = await asyncio.to_thread(
        advise_crop_sowing_with_weather,
        text,
        weather_data,
        conversation_history,
        profile,
        advisory_kind,
    )
    lang_norm = (language or "tenglish").strip().lower()
    reply_te = str(result.get("reply_telugu") or "").strip()
    reply_ten = str(result.get("reply_tenglish") or "").strip()
    reply_text = reply_te if lang_norm in ("telugu", "te") else reply_ten

    intent_name = "weather_report" if advisory_kind == "weather" else "crop_advisory"
    default_topic = "Weather" if advisory_kind == "weather" else "Crop"
    default_desc = "Live weather answer" if advisory_kind == "weather" else "Sowing advice"

    return {
        "intent": intent_name,
        "amount": None,
        "category": "Advisory",
        "crop": (result.get("data") or {}).get("crop_name") or default_topic,
        "description": (result.get("data") or {}).get("description") or default_desc,
        "reply_text": reply_text,
        "reply_telugu": reply_te,
        "reply_tenglish": reply_ten,
        "extracted_data": {
            **(result.get("data") or {}),
            "suitability": result.get("suitability"),
            "location": (weather_data.get("location") or {}).get("name"),
        },
    }
