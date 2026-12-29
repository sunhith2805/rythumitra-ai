import json
import os
import re
from typing import Any, Dict, Optional
import httpx

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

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
    summary_words = [
        "summary", "total", "balance", "profit", "entha", "lekka", "quantity",
        "how many", "items", "enni items", "enni", "unnecessary", "wasteful",
        "instead", "overspent", "spent more", "మొత్తం", "లాభం", "ఖర్చు ఎంత", "వస్తువులు"
    ]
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


async def analyze_farmer_message(text: str, language: str, summary_context: str = "") -> Dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        return _fallback_parse(text, language, summary_context)

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={api_key}"
    )

    user_prompt = (
        f"Preferred Reply Language: {language}\n"
        f"Current Farm Financial Context: {summary_context}\n"
        f"Farmer Message: {text}"
    )

    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            candidate_text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
            )
            parsed = _extract_json_block(candidate_text)
            if parsed and "intent" in parsed and "reply_text" in parsed:
                return parsed
    except Exception:
        pass

    return _fallback_parse(text, language, summary_context)
