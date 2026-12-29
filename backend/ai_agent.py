import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, Optional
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
    "labor": "labour",
    "coolie": "labour",
    "kooli": "labour",
    "water": "irrigation",
    "transport": "transportation",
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
)

SYSTEM_PROMPT = """
You are RythuMitra AI, a warm, respectful farming financial assistant for Telugu-speaking farmers.
The farmer may speak or type in Telugu, Tenglish, or English.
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
  "reply_telugu": "Short friendly reply in natural Telugu script (1-2 sentences).",
  "reply_tenglish": "Same short reply in easy Tenglish/English."
}
STRICT RULES:
1. Never confuse crop losses with expenses. Crop damage is ALWAYS intent="add_crop_loss".
2. For sales, extract crop_name, quantity, unit, and price_per_unit.
3. Never promise guaranteed profit; always refer to net income as an estimate.
4. For sales, if quantity and price_per_unit are mentioned and no total is stated, set amount = quantity * price_per_unit.
5. Keep category strictly to one of: "fertilizers", "seeds", "labour", "irrigation", "transportation", "other", or null.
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


def _to_number(value: Any) -> Optional[float]:
    """Convert numeric values (including comma-separated strings) to float/int or None."""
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


def _normalize_result(parsed: Dict[str, Any], user_text: str) -> Dict[str, Any]:
    """Ensure the returned dict strictly matches Member 1's Integration Contract."""
    raw_intent = str(parsed.get("intent") or "general_chat").strip().lower()
    intent = raw_intent if raw_intent in VALID_INTENTS else "general_chat"

    raw_data = parsed.get("data")
    if not isinstance(raw_data, dict):
        raw_data = {}

    data = _empty_data()
    for key in DATA_KEYS:
        data[key] = raw_data.get(key)

    data["category"] = _normalize_category(data["category"])
    data["amount"] = _to_number(data["amount"])
    data["quantity"] = _to_number(data["quantity"])
    data["price_per_unit"] = _to_number(data["price_per_unit"])

    # Clean empty strings to None
    for str_key in ("description", "crop_name", "affected_area", "reason", "unit"):
        if data[str_key] is not None:
            stripped = str(data[str_key]).strip()
            data[str_key] = stripped or None

    # Compute total sale amount if missing and quantity + unit price exist
    if (
        intent == "add_crop_sale"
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


def understand_farmer_message(user_text: str) -> Dict[str, Any]:
    """
    Analyze a Telugu, Tenglish, or English farmer message with Google Gemini.
    Returns dict with keys: intent, data, reply_telugu, reply_tenglish.
    """
    clean_text = (user_text or "").strip()
    if not clean_text:
        return {
            "intent": "general_chat",
            "data": _empty_data(),
            "reply_telugu": "నమస్కారం! మీ పంట ఖర్చులు, అమ్మకాలు లేదా నష్టాలను చెప్పండి.",
            "reply_tenglish": "Namaskaram! Mee panta kharchulu, ammakalu leda nashtalu cheppandi.",
        }

    client = _get_client()
    model_name = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL

    response = client.models.generate_content(
        model=model_name,
        contents=clean_text,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            temperature=0.2,
        ),
    )

    try:
        parsed = _extract_json(response.text or "")
        if parsed is None:
            return _fallback_error_reply(clean_text)
        return _normalize_result(parsed, clean_text)
    except Exception:
        return _fallback_error_reply(clean_text)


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


def format_summary_reply(summary_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Convert structured farm financial totals into warm, spoken Telugu & Tenglish summaries.
    Supports both Member 2's tools.get_financial_summary() schema
    (total_sales_revenue, total_expenses, estimated_net_result, crop_loss_count)
    and legacy summary dicts (total_sales, total_expenses, total_losses, net_income).
    Always frames net income as an estimate (never guaranteed profit) and keeps
    crop losses clearly separate from expenses.
    """
    data = summary_data if isinstance(summary_data, dict) else {}

    total_sales = (
        _pick_number(data, "total_sales_revenue", "total_sales", "sales", "total_income", "income")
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
        net_income = total_sales - total_expenses - total_losses

    sales_str = _format_inr(total_sales)
    expenses_str = _format_inr(total_expenses)
    losses_str = _format_inr(total_losses)
    net_abs_str = _format_inr(abs(net_income))

    if net_income >= 0:
        net_te = f"మీ అంచనా నికర ఆదాయం {net_abs_str} రూపాయలు."
        net_ten = f"Mee estimate net income ₹{net_abs_str}."
    else:
        net_te = f"ప్రస్తుతం మీ అంచనా నికర లోటు {net_abs_str} రూపాయలు."
        net_ten = f"Prastutam mee estimate net loss ₹{net_abs_str}."

    if crop_loss_count > 0:
        loss_te = f" నమోదు చేసిన పంట నష్టాలు విడిగా {crop_loss_count} ఉన్నాయి."
        loss_ten = f" Reported crop losses kept separate: {crop_loss_count}."
    elif total_losses > 0:
        loss_te = f" పంట నష్టం విడిగా {losses_str} రూపాయలు."
        loss_ten = f" Crop loss (separate): ₹{losses_str}."
    else:
        loss_te = ""
        loss_ten = ""

    reply_telugu = (
        f"మీ మొత్తం అమ్మకాలు {sales_str} రూపాయలు, "
        f"ఖర్చులు {expenses_str} రూపాయలు.{loss_te} {net_te}"
    )
    reply_tenglish = (
        f"Mee total sales ₹{sales_str}, "
        f"kharchulu ₹{expenses_str}.{loss_ten} {net_ten}"
    )

    return {
        "reply_telugu": reply_telugu.strip(),
        "reply_tenglish": reply_tenglish.strip(),
    }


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
            "total_sales": 28500,
            "total_expenses": 13700,
            "total_losses": 2500,
        }
        print(json.dumps(format_summary_reply(sample_summary), ensure_ascii=False, indent=2))
    except ValueError as err:
        print(f"Configuration error: {err}")
        sys.exit(1)
    except Exception as err:
        print(f"Gemini API error: {err}")
        sys.exit(1)
