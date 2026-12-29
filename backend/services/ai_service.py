import asyncio
import json
import os
import re
from typing import Any, Dict, Optional

try:
    from backend.ai_agent import format_summary_reply, understand_farmer_message
except ImportError:
    try:
        from ai_agent import format_summary_reply, understand_farmer_message
    except ImportError:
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

SYSTEM_PROMPT = """
You are RythuMitra AI, a warm, practical farm budget and financial assistant for Indian farmers.
You understand Telugu, Tenglish (Telugu written in English letters), and English.

Your job is to classify the farmer's message and extract financial details if they are logging a farm transaction.
Return ONLY valid JSON with this exact schema:
{
  "intent": "log_expense" | "log_sale" | "log_loss" | "get_summary" | "advice",
  "amount": number or null,
  "category": "Seeds" | "Fertilizer" | "Pesticide" | "Labor" | "Irrigation" | "Machinery" | "Transport" | "Crop Sale" | "Weather Loss" | "Pest Loss" | "General",
  "crop": "Paddy" | "Cotton" | "Chilli" | "Turmeric" | "Maize" | "Vegetables" | "General" | string,
  "description": "short clean description",
  "reply_text": "short, friendly response in the requested language (1-2 sentences)"
}

Rules:
1. If the user mentions spending money (e.g., 'urea ki 1500 pettanu', 'spent 2000 on seeds', 'కూలీలకు 1200 ఇచ్చాను'), set intent = "log_expense".
2. If the user mentions selling crops or earning money (e.g., 'paddy ammanu 25000 vachindi', 'sold cotton for 18000'), set intent = "log_sale".
3. If the user mentions crop damage or financial loss (e.g., 'varsham valla 5000 nashtam', 'pest loss 3000'), set intent = "log_loss".
4. If the user asks for total profit, expenses, summary, or balance (e.g., 'na total kharchu entha?', 'show summary'), set intent = "get_summary".
5. Otherwise set intent = "advice" and give concise, helpful farm finance guidance.
6. Match the user's preferred language:
   - "telugu": reply in natural Telugu script (తెలుగు).
   - "tenglish": reply in friendly Tenglish (Telugu in English letters).
   - "english": reply in simple, clear English.
"""


def _extract_json_block(raw_text: str) -> Optional[Dict[str, Any]]:
    raw_text = raw_text.strip()
    if raw_text.startswith("```"):
        raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
        raw_text = re.sub(r"\s*```$", "", raw_text)
    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
    return None


def _fallback_parse(text: str, language: str, summary_context: str = "") -> Dict[str, Any]:
    """Rule-based parser so RythuMitra AI works reliably even offline or without API keys."""
    lower = text.lower()

    # Extract amount
    num_match = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)", lower)
    amount = float(num_match.group(1).replace(",", "")) if num_match else None

    # Detect crop
    crop_map = {
        "paddy": "Paddy", "rice": "Paddy", "vari": "Paddy", "వరి": "Paddy",
        "cotton": "Cotton", "patti": "Cotton", "పత్తి": "Cotton",
        "chilli": "Chilli", "mirchi": "Chilli", "మిర్చి": "Chilli",
        "maize": "Maize", "mokka": "Maize",
        "turmeric": "Turmeric", "pasupu": "Turmeric",
        "tomato": "Vegetables", "veg": "Vegetables", "kooragayalu": "Vegetables",
    }
    crop = "General"
    for key, val in crop_map.items():
        if key in lower or key in text:
            crop = val
            break

    # Detect category
    category = "General"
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

    # Detect intent
    summary_words = ["summary", "total", "balance", "profit", "entha", "lekka", "మొత్తం", "లాభం", "ఖర్చు ఎంత"]
    loss_words = ["loss", "nashtam", "damage", "flood", "rain", "varsham", "నష్టం", "దెబ్బతింది"]
    sale_words = ["sold", "sale", "ammanu", "ammina", "vachindi", "income", "mandi", "అమ్మాను", "ఆదాయం"]
    expense_words = ["spent", "expense", "bought", "paid", "pettanu", "kharchu", "konna", "ichanu", "ఖర్చు", "కొన్నాను", "ఇచ్చాను"]

    if any(w in lower or w in text for w in summary_words) and amount is None:
        intent = "get_summary"
    elif any(w in lower or w in text for w in loss_words) and amount:
        intent = "log_loss"
        if category == "General":
            category = "Weather Loss"
    elif any(w in lower or w in text for w in sale_words) and amount:
        intent = "log_sale"
        category = "Crop Sale"
    elif (any(w in lower or w in text for w in expense_words) or category != "General") and amount:
        intent = "log_expense"
    elif amount:
        intent = "log_expense"
    else:
        intent = "advice"

    # Build localized reply
    if intent == "log_expense":
        replies = {
            "telugu": f"{crop} పంట కోసం ₹{amount:,.0f} ({category}) ఖర్చు నమోదు చేయబడింది.",
            "tenglish": f"{crop} kosam ₹{amount:,.0f} ({category}) kharchu save chesanu.",
            "english": f"Saved ₹{amount:,.0f} expense for {crop} under {category}."
        }
    elif intent == "log_sale":
        replies = {
            "telugu": f"{crop} అమ్మకం ద్వారా ₹{amount:,.0f} ఆదాయం నమోదు చేయబడింది.",
            "tenglish": f"{crop} ammakam nundi ₹{amount:,.0f} income save chesanu.",
            "english": f"Recorded ₹{amount:,.0f} crop sale for {crop}."
        }
    elif intent == "log_loss":
        replies = {
            "telugu": f"{crop} పంటకు ₹{amount:,.0f} నష్టం నమోదు చేయబడింది.",
            "tenglish": f"{crop} ki ₹{amount:,.0f} nashtam record chesanu.",
            "english": f"Recorded ₹{amount:,.0f} crop loss for {crop}."
        }
    elif intent == "get_summary":
        replies = {
            "telugu": f"మీ వ్యవసాయ లెక్కల సారాంశం: {summary_context}",
            "tenglish": f"Mee farm budget summary idigo: {summary_context}",
            "english": f"Here is your farm financial summary: {summary_context}"
        }
    else:
        replies = {
            "telugu": "నమస్కారం! మీ ఖర్చులు, అమ్మకాలు లేదా నష్టాలను చెప్పండి. ఉదా: 'వరి ఎరువుకు 1500 ఖర్చు'.",
            "tenglish": "Namaskaram! Mee kharchulu, ammakalu leda nashtalu cheppandi. Example: 'Paddy urea ki 1500 pettanu'.",
            "english": "Hello! Tell me a farm expense, crop sale, or loss. Example: 'Spent 1500 on paddy fertilizer'."
        }

    return {
        "intent": intent,
        "amount": amount,
        "category": category,
        "crop": crop,
        "description": text.strip()[:120],
        "reply_text": replies.get(language, replies["tenglish"]),
    }


def _parse_summary_context(summary_context: str) -> Optional[Dict[str, float]]:
    """Extract numeric totals from analytics_service.format_summary_for_ai() output."""
    if not summary_context:
        return None
    patterns = {
        "total_sales": r"Sales:\s*₹?(-?[\d,]+(?:\.\d+)?)",
        "total_expenses": r"Expenses:\s*₹?(-?[\d,]+(?:\.\d+)?)",
        "total_losses": r"Losses:\s*₹?(-?[\d,]+(?:\.\d+)?)",
        "net_income": r"Net Profit/Loss:\s*₹?(-?[\d,]+(?:\.\d+)?)",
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
) -> Dict[str, Any]:
    """Map Member 1's ai_agent schema to the schema expected by backend/main.py."""
    raw_intent = str(agent_result.get("intent") or "general_chat")
    mapped_intent = _INTENT_MAP.get(raw_intent, "advice")
    data = agent_result.get("data") or {}

    if mapped_intent == "log_sale":
        category = "Crop Sale"
    elif mapped_intent == "log_loss":
        category = "Weather Loss" if not data.get("reason") else "Crop Loss"
    else:
        raw_cat = str(data.get("category") or "other").lower()
        category = _CATEGORY_MAP.get(raw_cat, "General")

    crop = str(data.get("crop_name") or "General").strip() or "General"

    desc_parts = []
    if data.get("description"):
        desc_parts.append(str(data["description"]).strip())
    if mapped_intent == "log_sale" and data.get("quantity") is not None:
        unit = f" {data['unit']}" if data.get("unit") else ""
        price = (
            f" @ ₹{data['price_per_unit']}"
            if data.get("price_per_unit") is not None
            else ""
        )
        desc_parts.append(f"{data['quantity']}{unit}{price}")
    if mapped_intent == "log_loss":
        if data.get("affected_area"):
            desc_parts.append(f"Area: {data['affected_area']}")
        if data.get("reason"):
            desc_parts.append(f"Reason: {data['reason']}")
    description = " | ".join(desc_parts) if desc_parts else text.strip()[:120]

    lang_norm = (language or "tenglish").strip().lower()
    if mapped_intent == "get_summary":
        parsed_summary = _parse_summary_context(summary_context)
        if parsed_summary:
            summary_replies = format_summary_reply(parsed_summary)
            reply_text = (
                summary_replies["reply_telugu"]
                if lang_norm in ("telugu", "te")
                else summary_replies["reply_tenglish"]
            )
        else:
            reply_text = (
                agent_result.get("reply_telugu")
                if lang_norm in ("telugu", "te")
                else agent_result.get("reply_tenglish")
            )
    else:
        reply_text = (
            agent_result.get("reply_telugu")
            if lang_norm in ("telugu", "te")
            else agent_result.get("reply_tenglish")
        )

    return {
        "intent": mapped_intent,
        "amount": data.get("amount"),
        "category": category,
        "crop": crop,
        "description": description[:150],
        "reply_text": str(reply_text or "").strip() or "Saved successfully.",
    }


async def analyze_farmer_message(text: str, language: str, summary_context: str = "") -> Dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if (
        api_key in _GEMINI_PLACEHOLDERS
        or understand_farmer_message is None
        or format_summary_reply is None
    ):
        return _fallback_parse(text, language, summary_context)

    try:
        agent_result = await asyncio.to_thread(understand_farmer_message, text)
        return _adapt_agent_result(agent_result, text, language, summary_context)
    except Exception:
        return _fallback_parse(text, language, summary_context)
