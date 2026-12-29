import asyncio
import base64
import inspect
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlmodel import Session, delete, select

try:
    from backend.database import create_db_and_tables, get_session
    from backend.models import BudgetLimit, ChatLog, CustomProfile, StockItem, Transaction
    from backend.profiles import (
        BUILTIN_PROFILES,
        build_custom_profile,
        resolve_profile,
        serialize_profile_public,
    )
    from backend.schemas import (
        AssistantRequest,
        AssistantResponse,
        BudgetLimitRead,
        BudgetLimitUpdate,
        ChatLogRead,
        CustomProfileCreate,
        DashboardSummary,
        StockItemAdjust,
        StockItemCreate,
        StockItemRead,
        TTSRequest,
        TransactionBatchCreate,
        TransactionCreate,
        TransactionRead,
        TransactionUpdate,
    )
    from backend.services.ai_service import analyze_farmer_message, answer_sowing_question
    from backend.services.analytics_service import (
        compute_dashboard_summary,
        export_transactions_csv,
        format_summary_for_ai,
    )
    from backend.services.voice_service import synthesize_speech, transcribe_audio
    from backend.services.weather_service import fetch_weather_advisory
    from backend.tools import (
        add_crop_loss,
        add_crop_sale,
        add_expense,
        get_financial_summary,
    )
except ImportError:
    from database import create_db_and_tables, get_session
    from models import BudgetLimit, ChatLog, CustomProfile, StockItem, Transaction
    from profiles import (
        BUILTIN_PROFILES,
        build_custom_profile,
        resolve_profile,
        serialize_profile_public,
    )
    from schemas import (
        AssistantRequest,
        AssistantResponse,
        BudgetLimitRead,
        BudgetLimitUpdate,
        ChatLogRead,
        CustomProfileCreate,
        DashboardSummary,
        StockItemAdjust,
        StockItemCreate,
        StockItemRead,
        TTSRequest,
        TransactionBatchCreate,
        TransactionCreate,
        TransactionRead,
        TransactionUpdate,
    )
    from services.ai_service import analyze_farmer_message, answer_sowing_question
    from services.analytics_service import (
        compute_dashboard_summary,
        export_transactions_csv,
        format_summary_for_ai,
    )
    from services.voice_service import synthesize_speech, transcribe_audio
    from services.weather_service import fetch_weather_advisory
    from tools import (
        add_crop_loss,
        add_crop_sale,
        add_expense,
        get_financial_summary,
    )

# Optional drop-in imports for Member 1's ai_agent.py and voice.py
try:
    from ai_agent import (  # type: ignore
        extract_bill_items,
        format_summary_reply,
        generate_smart_insights,
        parse_custom_profile_request,
        understand_farmer_message,
    )
    HAS_MEMBER1_AI = True
except ImportError:
    try:
        from backend.ai_agent import (  # type: ignore
            extract_bill_items,
            format_summary_reply,
            generate_smart_insights,
            parse_custom_profile_request,
            understand_farmer_message,
        )
        HAS_MEMBER1_AI = True
    except ImportError:
        extract_bill_items = None
        format_summary_reply = None
        generate_smart_insights = None
        parse_custom_profile_request = None
        understand_farmer_message = None
        HAS_MEMBER1_AI = False

try:
    from voice import AVAILABLE_TELUGU_VOICES, speech_to_text, text_to_speech  # type: ignore
    HAS_MEMBER1_VOICE = True
except ImportError:
    try:
        from backend.voice import (  # type: ignore
            AVAILABLE_TELUGU_VOICES,
            speech_to_text,
            text_to_speech,
        )
        HAS_MEMBER1_VOICE = True
    except ImportError:
        AVAILABLE_TELUGU_VOICES = [
            {"id": "flux-pavan-te", "label": "Pavan (Telugu • Male)", "gender": "male", "description": "Clear & patient"}
        ]
        HAS_MEMBER1_VOICE = False

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
MAX_BILL_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB
BIG_AMOUNT_THRESHOLD = 50000.0


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(
    title="RythuMitra AI — Multi-Profession Suite",
    description="Voice-First AI Financial, Stock & Weather Assistant for Farmers, Builders, Shopkeepers & Custom Businesses",
    version="3.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Helpers ---

def _get_active_profile(session: Session, profile_id: Optional[str]) -> dict:
    custom_rows = session.exec(select(CustomProfile)).all()
    return resolve_profile(profile_id, custom_records=custom_rows)


def _serialize_stock(item: StockItem) -> StockItemRead:
    remaining = round(max(0.0, float(item.quantity_in) - float(item.quantity_used)), 2)
    return StockItemRead(
        id=item.id,
        profile_id=item.profile_id,
        site_or_group=item.site_or_group,
        item_name=item.item_name,
        unit=item.unit,
        quantity_in=round(float(item.quantity_in), 2),
        quantity_used=round(float(item.quantity_used), 2),
        remaining=remaining,
        low_threshold=round(float(item.low_threshold), 2),
        is_low=remaining <= float(item.low_threshold),
        updated_at=item.updated_at,
    )


def _upsert_stock_movement(
    session: Session,
    profile_id: str,
    site_or_group: str,
    item_name: str,
    unit: str,
    action: str,
    quantity: float,
) -> StockItemRead:
    clean_name = (item_name or "Item").strip()
    clean_site = (site_or_group or "General").strip() or "General"
    clean_unit = (unit or "units").strip() or "units"
    qty = float(quantity)

    existing_items = session.exec(
        select(StockItem).where(StockItem.profile_id == profile_id)
    ).all()
    match = next(
        (
            it
            for it in existing_items
            if it.item_name.strip().lower() == clean_name.lower()
            and it.site_or_group.strip().lower() == clean_site.lower()
        ),
        None,
    )

    if match is None:
        default_low = 500.0 if clean_unit.lower() in ("pcs", "bricks") else (100.0 if clean_unit.lower() == "kg" else 10.0)
        match = StockItem(
            profile_id=profile_id,
            site_or_group=clean_site,
            item_name=clean_name,
            unit=clean_unit,
            quantity_in=qty if action == "in" else 0.0,
            quantity_used=qty if action == "used" else 0.0,
            low_threshold=default_low,
            updated_at=datetime.now(timezone.utc),
        )
    else:
        if action == "in":
            match.quantity_in = round(float(match.quantity_in) + qty, 2)
        else:
            match.quantity_used = round(float(match.quantity_used) + qty, 2)
        match.updated_at = datetime.now(timezone.utc)

    session.add(match)
    session.commit()
    session.refresh(match)
    return _serialize_stock(match)


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").strip().lower()).strip("-")
    if not slug or slug in BUILTIN_PROFILES:
        slug = f"custom-{slug or 'biz'}"
    return slug[:30]


# --- Member 2 PDF Models ---

class TextRequest(BaseModel):
    message: str


class ExpenseCreate(BaseModel):
    category: str = "other"
    amount: float
    description: str = ""


class CropLossCreate(BaseModel):
    crop_name: str = "Unknown crop"
    affected_area: str = "Not specified"
    reason: str = "Not specified"


class CropSaleCreate(BaseModel):
    crop_name: str = "Unknown crop"
    quantity: float
    unit: str = "quintals"
    price_per_unit: float


async def _fallback_understand(user_text: str, session: Session) -> dict:
    summary = get_financial_summary(session)
    summary_context = (
        f"Expenses: ₹{summary['total_expenses']:,.0f}, "
        f"Sales Revenue: ₹{summary['total_sales_revenue']:,.0f}, "
        f"Estimated Net Result: ₹{summary['estimated_net_result']:,.0f}, "
        f"Reported Crop Losses (separate): {summary['crop_loss_count']}."
    )
    res = await analyze_farmer_message(text=user_text, language="tenglish", summary_context=summary_context)
    intent_map = {
        "log_expense": "add_expense",
        "log_sale": "add_crop_sale",
        "log_loss": "add_crop_loss",
        "get_summary": "get_summary",
        "advice": "general_chat",
    }
    return {
        "intent": intent_map.get(res.get("intent", "advice"), "general_chat"),
        "data": res.get("extracted_data") or {},
        "reply_telugu": res.get("reply_telugu", res.get("reply_text", "")),
        "reply_tenglish": res.get("reply_tenglish", res.get("reply_text", "")),
    }


def _default_format_summary_reply(summary: dict) -> dict:
    te = (
        f"మీ మొత్తం ఖర్చులు ₹{summary['total_expenses']:,.0f}, "
        f"అమ్మకాల ఆదాయం ₹{summary['total_sales_revenue']:,.0f}, "
        f"అంచనా నికర ఫలితం ₹{summary['estimated_net_result']:,.0f}. "
        f"(నమోదు చేసిన పంట నష్టాలు విడిగా: {summary['crop_loss_count']})"
    )
    en = (
        f"Total expenses: ₹{summary['total_expenses']:,.0f}, "
        f"sales revenue: ₹{summary['total_sales_revenue']:,.0f}, "
        f"estimated net result: ₹{summary['estimated_net_result']:,.0f}. "
        f"(Reported crop losses kept separate: {summary['crop_loss_count']})"
    )
    return {"reply_telugu": te, "reply_tenglish": en}


async def process_farmer_intent(user_text: str, session: Session) -> dict:
    if HAS_MEMBER1_AI and understand_farmer_message is not None:
        ai_result = await asyncio.to_thread(understand_farmer_message, user_text)
        if inspect.isawaitable(ai_result):
            ai_result = await ai_result
    else:
        ai_result = await _fallback_understand(user_text, session)

    intent = ai_result.get("intent", "general_chat")
    data = ai_result.get("data", {}) or {}
    reply_te = ai_result.get("reply_telugu", "")
    reply_en = ai_result.get("reply_tenglish", "")

    if intent == "add_expense" and data.get("amount"):
        add_expense(session, data.get("category") or "other", float(data["amount"]), data.get("description") or user_text)
    elif intent == "add_crop_loss":
        add_crop_loss(session, data.get("crop_name") or "Crop", data.get("affected_area") or "Not specified", data.get("reason") or user_text)
    elif intent == "add_crop_sale" and data.get("quantity") and data.get("price_per_unit"):
        add_crop_sale(session, data.get("crop_name") or "Crop", float(data["quantity"]), data.get("unit") or "quintals", float(data["price_per_unit"]))

    summary = get_financial_summary(session)
    if intent in ("get_summary", "get_expenses", "get_sales", "get_losses"):
        formatted = (
            format_summary_reply(summary)
            if HAS_MEMBER1_AI and format_summary_reply is not None
            else _default_format_summary_reply(summary)
        )
        reply_te = formatted.get("reply_telugu", reply_te)
        reply_en = formatted.get("reply_tenglish", reply_en)

    audio_b64 = ""
    if reply_te:
        try:
            if HAS_MEMBER1_VOICE:
                audio_bytes = await asyncio.to_thread(text_to_speech, reply_te)
                if audio_bytes:
                    audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
            else:
                audio_b64 = (await synthesize_speech(reply_te, language="telugu")) or ""
        except Exception:
            audio_b64 = ""

    return {
        "user_message": user_text,
        "intent": intent,
        "data": data,
        "reply_telugu": reply_te,
        "reply_tenglish": reply_en,
        "audio_base64": audio_b64,
        "summary": summary,
        "total_expenses": summary["total_expenses"],
        "total_sales_revenue": summary["total_sales_revenue"],
        "estimated_net_result": summary["estimated_net_result"],
        "is_estimate": summary["is_estimate"],
        "crop_loss_count": summary["crop_loss_count"],
    }


def _get_recent_history(session: Session, profile_id: str, limit: int = 4) -> list:
    logs = session.exec(
        select(ChatLog)
        .where(ChatLog.profile_id == profile_id)
        .order_by(ChatLog.created_at.desc())
        .limit(limit)
    ).all()
    logs.reverse()
    return [{"user": log.user_message, "assistant": log.assistant_reply} for log in logs]


# --- Health & Meta ---

@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "app": "RythuMitra AI Multi-Profession Suite",
        "version": "3.0.0",
        "member1_ai_loaded": HAS_MEMBER1_AI,
        "member1_voice_loaded": HAS_MEMBER1_VOICE,
    }


@app.get("/api/voices")
def list_voices():
    return {"voices": AVAILABLE_TELUGU_VOICES}


# --- Profession / Workspace Profiles ---

@app.get("/api/profiles")
def list_profiles(session: Session = Depends(get_session)):
    builtins = [serialize_profile_public(p) for p in BUILTIN_PROFILES.values()]
    custom_rows = session.exec(select(CustomProfile).order_by(CustomProfile.created_at.asc())).all()
    customs = [serialize_profile_public(build_custom_profile(row)) for row in custom_rows]
    return {"profiles": [*builtins, *customs]}


@app.post("/api/profiles/custom")
def create_custom_profile(
    payload: CustomProfileCreate,
    session: Session = Depends(get_session),
):
    slug = _slugify(payload.brand_name)
    existing = session.exec(select(CustomProfile).where(CustomProfile.slug == slug)).first()
    if existing:
        existing.brand_name = payload.brand_name.strip()
        existing.entity_label = payload.entity_label.strip()
        existing.income_label = payload.income_label.strip()
        existing.loss_label = payload.loss_label.strip()
        existing.categories_csv = payload.categories.strip()
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return serialize_profile_public(build_custom_profile(existing))

    row = CustomProfile(
        slug=slug,
        brand_name=payload.brand_name.strip(),
        entity_label=payload.entity_label.strip(),
        income_label=payload.income_label.strip(),
        loss_label=payload.loss_label.strip(),
        categories_csv=payload.categories.strip(),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return serialize_profile_public(build_custom_profile(row))


@app.delete("/api/profiles/custom/{slug}")
def delete_custom_profile(slug: str, session: Session = Depends(get_session)):
    row = session.exec(select(CustomProfile).where(CustomProfile.slug == slug)).first()
    if not row:
        raise HTTPException(status_code=404, detail="Custom profile not found")
    session.delete(row)
    session.commit()
    return {"deleted": slug}


class CustomProfileParseText(BaseModel):
    text: str
    language: str = "tenglish"


@app.post("/api/profiles/custom/parse-text")
async def parse_custom_profile_text(payload: CustomProfileParseText):
    if not HAS_MEMBER1_AI or parse_custom_profile_request is None:
        raise HTTPException(status_code=503, detail="AI form filler requires Gemini configuration.")
    try:
        fields = await asyncio.to_thread(parse_custom_profile_request, payload.text)
        return {"transcript": payload.text, "fields": fields}
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))
    except Exception as err:
        raise HTTPException(status_code=502, detail=f"Could not fill form: {err}")


@app.post("/api/profiles/custom/parse-voice")
async def parse_custom_profile_voice(
    audio: UploadFile = File(...),
    language: str = Form("tenglish"),
):
    if not HAS_MEMBER1_AI or parse_custom_profile_request is None:
        raise HTTPException(status_code=503, detail="AI form filler requires Gemini configuration.")
    audio_bytes = await audio.read()
    transcript = await transcribe_audio(
        audio_bytes=audio_bytes,
        content_type=audio.content_type or "audio/webm",
        language=language,
    )
    if not transcript:
        raise HTTPException(
            status_code=400,
            detail="Could not hear your business description clearly. Please speak again or type below.",
        )
    try:
        fields = await asyncio.to_thread(parse_custom_profile_request, transcript)
        return {"transcript": transcript, "fields": fields}
    except Exception as err:
        raise HTTPException(status_code=502, detail=f"Could not fill form: {err}")


# --- Stock / Materials Inventory Endpoints ---

@app.get("/api/stock", response_model=List[StockItemRead])
def list_stock(profile: str = "builder", session: Session = Depends(get_session)):
    active = _get_active_profile(session, profile)
    items = session.exec(
        select(StockItem)
        .where(StockItem.profile_id == active["id"])
        .order_by(StockItem.updated_at.desc())
    ).all()
    return [_serialize_stock(it) for it in items]


@app.post("/api/stock", response_model=StockItemRead)
def create_stock(payload: StockItemCreate, session: Session = Depends(get_session)):
    active = _get_active_profile(session, payload.profile_id)
    item = StockItem(
        profile_id=active["id"],
        site_or_group=payload.site_or_group.strip() or active["default_entity"],
        item_name=payload.item_name.strip(),
        unit=payload.unit.strip() or "bags",
        quantity_in=payload.quantity_in,
        quantity_used=payload.quantity_used,
        low_threshold=payload.low_threshold,
        updated_at=datetime.now(timezone.utc),
    )
    session.add(item)
    session.commit()
    session.refresh(item)
    return _serialize_stock(item)


@app.post("/api/stock/{item_id}/adjust", response_model=StockItemRead)
def adjust_stock(
    item_id: int,
    payload: StockItemAdjust,
    session: Session = Depends(get_session),
):
    item = session.get(StockItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Stock item not found")
    if payload.action == "in":
        item.quantity_in = round(float(item.quantity_in) + float(payload.amount), 2)
    else:
        item.quantity_used = round(float(item.quantity_used) + float(payload.amount), 2)
    item.updated_at = datetime.now(timezone.utc)
    session.add(item)
    session.commit()
    session.refresh(item)
    return _serialize_stock(item)


@app.delete("/api/stock/{item_id}")
def delete_stock(item_id: int, session: Session = Depends(get_session)):
    item = session.get(StockItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Stock item not found")
    session.delete(item)
    session.commit()
    return {"deleted": item_id}


# --- Insights & Live Weather ---

def _compute_budget_status(session: Session, profile_id: str) -> BudgetLimitRead:
    row = session.exec(select(BudgetLimit).where(BudgetLimit.profile_id == profile_id)).first()
    limit_amt = float(row.limit_amount) if row else 0.0
    summary = compute_dashboard_summary(session, profile_id=profile_id)
    spent = float(summary.total_expenses)
    if limit_amt <= 0:
        return BudgetLimitRead(
            profile_id=profile_id,
            limit_amount=0.0,
            spent_amount=round(spent, 2),
            remaining_amount=0.0,
            percent_used=0.0,
            status="none",
        )
    pct = round((spent / limit_amt) * 100.0, 1)
    remaining = round(limit_amt - spent, 2)
    status = "exceeded" if pct >= 100 else ("warning" if pct >= 75 else "ok")
    return BudgetLimitRead(
        profile_id=profile_id,
        limit_amount=round(limit_amt, 2),
        spent_amount=round(spent, 2),
        remaining_amount=remaining,
        percent_used=pct,
        status=status,
    )


@app.get("/api/budgets", response_model=BudgetLimitRead)
def get_budget(profile: str = "farmer", session: Session = Depends(get_session)):
    active = _get_active_profile(session, profile)
    return _compute_budget_status(session, active["id"])


@app.put("/api/budgets", response_model=BudgetLimitRead)
def set_budget(payload: BudgetLimitUpdate, session: Session = Depends(get_session)):
    active = _get_active_profile(session, payload.profile_id)
    pid = active["id"]
    row = session.exec(select(BudgetLimit).where(BudgetLimit.profile_id == pid)).first()
    if row is None:
        row = BudgetLimit(
            profile_id=pid,
            limit_amount=float(payload.limit_amount),
            updated_at=datetime.now(timezone.utc),
        )
    else:
        row.limit_amount = float(payload.limit_amount)
        row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    return _compute_budget_status(session, pid)


@app.post("/api/workspace/reset")
def reset_workspace(profile: str = "farmer", session: Session = Depends(get_session)):
    """Clear transactions, stock, and chat history for ONLY the active workspace mode."""
    active = _get_active_profile(session, profile)
    pid = active["id"]
    session.exec(delete(Transaction).where(Transaction.profile_id == pid))
    session.exec(delete(StockItem).where(StockItem.profile_id == pid))
    session.exec(delete(ChatLog).where(ChatLog.profile_id == pid))
    session.commit()
    return {"reset": True, "profile_id": pid}


@app.get("/api/insights")
def get_insights(profile: str = "farmer", session: Session = Depends(get_session)):
    active = _get_active_profile(session, profile)
    summary = compute_dashboard_summary(session, profile_id=active["id"])
    stock_rows = session.exec(
        select(StockItem).where(StockItem.profile_id == active["id"])
    ).all()
    stock_dicts = [_serialize_stock(s).model_dump() for s in stock_rows]
    if generate_smart_insights is not None:
        items = generate_smart_insights(
            summary.model_dump(),
            profile=active,
            stock_items=stock_dicts,
        )
    else:
        items = []
    return {"insights": items}


@app.get("/api/weather")
async def get_weather(
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    city: Optional[str] = None,
    profile: str = "farmer",
    session: Session = Depends(get_session),
):
    """Live weather & suitability advisory (farming or construction mode)."""
    active = _get_active_profile(session, profile)
    mode = active.get("weather_mode", "farming")
    if mode == "compact":
        mode = "farming"
    try:
        return await asyncio.to_thread(fetch_weather_advisory, lat, lon, city, mode)
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err))
    except Exception as err:
        raise HTTPException(status_code=502, detail=f"Weather service unavailable: {err}")


_SOWING_KEYWORDS = (
    "sow", "sowing", "plant", "planting", "grow", "growing", "cultivate",
    "cultivation", "adding", "add crop", "add corn", "add paddy", "add maize",
    "add cotton", "add chilli", "seed now", "seeds now", "good time to",
    "good for", "best for", "best time", "suitable", "favorable", "weather for",
    "ok to", "ok for", "okay to", "okay for", "can i grow", "can i sow",
    "can i plant", "can i add", "should i grow", "should i sow", "should i plant",
    "veyocha", "veyavacha", "veyyala", "veyadam", "veyadaniki", "naatavacha",
    "natavacha", "naatala", "naatadaniki", "natadaniki", "vittadaniki",
    "vesukovacha", "veskovadaniki", "sagu", "panta vey", "pandinch",
    "విత్తొచ్చా", "విత్తవచ్చా", "విత్తడం", "విత్తడానికి", "విత్తాలి",
    "నాటొచ్చా", "నాటవచ్చా", "నాటడానికి", "వేయొచ్చా", "వేయవచ్చా",
    "వేయడానికి", "వేసుకోవచ్చా", "వేసుకోవడానికి", "వేయాలని", "నాటాలని",
    "సాగు", "పండించొచ్చా", "పండించవచ్చా", "పండించడానికి",
    "అనుకూల", "మంచిదేనా", "బాగుంటుందా",
)

_CROP_NAMES = (
    "crop", "crops", "corn", "maize", "paddy", "rice", "cotton", "chilli",
    "mirchi", "turmeric", "tomato", "groundnut", "peanut", "sunflower",
    "sugarcane", "soybean", "onion", "pulse", "dal", "red gram", "black gram",
    "green gram", "wheat", "millet", "jowar", "ragi", "banana", "vegetable",
    "vegetables", "vari", "patti", "mokka", "mokkjonna", "pasupu",
    "పంట", "పంటలు", "మొక్కజొన్న", "వరి", "పత్తి", "మిర్చి", "పసుపు",
    "టమాటా", "వేరుశెనగ", "చెరకు", "కూరగాయలు", "పెసలు", "మినుములు", "కందులు",
)

_BUILDER_WEATHER_WORDS = (
    "slab", "concrete", "pour", "pouring", "brickwork", "masonry",
    "plaster", "plastering", "paint", "painting", "roof", "roofing",
    "curing", "స్లాబ్", "కాంక్రీట్", "పెయింటింగ్", "ఇటుక పని", "ప్లాస్టరింగ్",
)

_DIRECT_WEATHER_WORDS = (
    "weather", "rain", "rainfall", "forecast", "temperature", "humidity",
    "storm", "thunderstorm", "cyclone", "cloudy", "sunny", "wind speed",
    "windy", "heatwave", "climate", "vathavaranam", "vaathavaranam",
    "varsham", "enda", "gaali", "వాతావరణం", "వాతావరణ", "వర్షం", "వర్షాలు",
    "ఉష్ణోగ్రత", "తుఫాను", "ఎండ", "తేమ", "గాలి",
)

_LOSS_EXCLUSION_WORDS = (
    "loss", "damage", "damaged", "spoil", "spoiled", "ruin", "destroyed",
    "nashtam", "నష్టం", "దెబ్బ", "పాడై",
)

_CITY_STOPWORDS = {
    "the", "this", "that", "these", "those", "today", "tomorrow", "now", "tonight",
    "my", "our", "your", "a", "an", "any", "all", "telugu", "english", "tenglish",
    "hindi", "general", "stock", "detail", "advance", "fact", "case", "future",
    "morning", "evening", "afternoon", "night", "winter", "summer", "monsoon",
    "rain", "heat", "sun", "india", "corn", "maize", "paddy", "rice", "cotton",
    "chilli", "mirchi", "crop", "crops", "farm", "field", "fields", "soil",
    "site", "slab", "concrete", "painting", "brickwork", "adding", "add",
    "sowing", "sow", "planting", "plant", "growing", "grow", "pouring", "pour",
    "making", "doing", "starting", "working", "buying", "selling", "using",
    "keeping", "putting", "good", "bad", "ok", "okay", "hot", "cold", "wet",
    "dry", "wind", "weather", "forecast", "temperature", "humidity", "season",
}


def _extract_city_from_question(text: str) -> Optional[str]:
    match = re.search(
        r"\bin\s+([A-Za-z][A-Za-z\s]{1,35}?)(?:\s+(?:today|tomorrow|now|tonight|right now|this week|next week|for|to|weather|rain|forecast)|[?.!,]|$)",
        text or "",
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    candidate = " ".join(match.group(1).strip().split())
    words = [w.lower() for w in candidate.split()]
    if not words or len(words) > 3:
        return None
    if any(w in _CITY_STOPWORDS for w in words):
        return None
    return candidate


def _classify_weather_advisory(text: str, intent: str, amount, profile: dict) -> Optional[str]:
    """Return 'sowing', 'builder', 'weather', or None."""
    if intent in ("log_expense", "log_sale", "log_loss") and amount is not None and float(amount) > 0:
        return None
    lower = (text or "").lower()
    raw = text or ""

    if profile.get("weather_mode") == "construction":
        has_task = any(w in lower or w in raw for w in _BUILDER_WEATHER_WORDS)
        has_ask = any(
            k in lower or k in raw
            for k in (
                "can i", "can we", "good", "ok", "okay", "should", "today", "tomorrow",
                "suitable", "favorable", "best", "safe", "possible", "will it", "rain",
                "veyocha", "veyavacha", "veyadaniki", "cheyadaniki", "cheyyocha", "cheyavacha",
                "వేయొచ్చా", "వేయవచ్చా", "వేయడానికి", "చేయడానికి", "చెయ్యొచ్చా",
                "వచ్చా", "అనుకూల", "మంచిదేనా", "బాగుంటుందా",
            )
        )
        if has_task and has_ask:
            return "builder"

    if profile.get("weather_mode") == "farming":
        has_sowing_verb = any(k in lower or k in raw for k in _SOWING_KEYWORDS)
        has_crop_name = any(c in lower or c in raw for c in _CROP_NAMES)
        if has_sowing_verb and has_crop_name:
            return "sowing"
        explicit_sow = (
            "can i sow", "can i plant", "good for sowing", "good for growing",
            "ok to sow", "ok to plant", "sow today", "plant today",
            "panta veyocha", "veyocha", "veyavacha", "naatavacha",
            "విత్తొచ్చా", "విత్తవచ్చా", "నాటవచ్చా", "వేయొచ్చా", "వేయవచ్చా",
        )
        if any(p in lower or p in raw for p in explicit_sow):
            return "sowing"

    if not any(w in lower or w in raw for w in _LOSS_EXCLUSION_WORDS):
        if any(w in lower or w in raw for w in _DIRECT_WEATHER_WORDS):
            return "weather"

    return None


# --- Member 2 PDF Endpoints (3-Table Strict Financial Rules) ---

@app.post("/api/chat")
async def chat_endpoint(payload: TextRequest, session: Session = Depends(get_session)):
    return await process_farmer_intent(payload.message, session)


@app.get("/api/financial-summary")
def financial_summary_endpoint(session: Session = Depends(get_session)):
    return get_financial_summary(session)


@app.post("/api/expenses")
def create_expense(payload: ExpenseCreate, session: Session = Depends(get_session)):
    return add_expense(session, payload.category, payload.amount, payload.description)


@app.post("/api/crop-losses")
def create_crop_loss(payload: CropLossCreate, session: Session = Depends(get_session)):
    return add_crop_loss(session, payload.crop_name, payload.affected_area, payload.reason)


@app.post("/api/crop-sales")
def create_crop_sale(payload: CropSaleCreate, session: Session = Depends(get_session)):
    return add_crop_sale(session, payload.crop_name, payload.quantity, payload.unit, payload.price_per_unit)


# --- Multi-Workspace Dashboard & Ledger Endpoints ---

@app.get("/api/summary", response_model=DashboardSummary)
def get_summary(profile: str = "farmer", session: Session = Depends(get_session)):
    active = _get_active_profile(session, profile)
    return compute_dashboard_summary(session, profile_id=active["id"])


@app.get("/api/transactions", response_model=List[TransactionRead])
def list_transactions(
    profile: str = "farmer",
    tx_type: Optional[str] = None,
    search: Optional[str] = None,
    days: Optional[int] = None,
    sort: Optional[str] = "newest",
    session: Session = Depends(get_session),
):
    active = _get_active_profile(session, profile)
    query = select(Transaction).where(Transaction.profile_id == active["id"])
    if tx_type in ("expense", "sale", "loss"):
        query = query.where(Transaction.tx_type == tx_type)
    items = session.exec(query).all()

    if days is not None and days > 0:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        filtered = []
        for tx in items:
            dt = tx.created_at
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt >= cutoff:
                filtered.append(tx)
        items = filtered

    if search:
        q = search.strip().lower()
        items = [
            tx
            for tx in items
            if q in tx.crop.lower()
            or q in tx.category.lower()
            or q in tx.description.lower()
            or q in tx.tx_type.lower()
        ]

    if sort == "highest":
        items.sort(key=lambda t: t.amount, reverse=True)
    elif sort == "lowest":
        items.sort(key=lambda t: t.amount)
    else:
        items.sort(key=lambda t: t.created_at, reverse=True)
    return items


@app.post("/api/transactions", response_model=TransactionRead)
def create_transaction(payload: TransactionCreate, session: Session = Depends(get_session)):
    active = _get_active_profile(session, payload.profile_id)
    data = payload.model_dump()
    data["profile_id"] = active["id"]
    tx = Transaction(**data)
    session.add(tx)
    session.commit()
    session.refresh(tx)
    return tx


@app.post("/api/transactions/batch", response_model=List[TransactionRead])
def create_transactions_batch(
    payload: TransactionBatchCreate,
    session: Session = Depends(get_session),
):
    created: List[Transaction] = []
    for item in payload.items:
        active = _get_active_profile(session, item.profile_id)
        data = item.model_dump()
        data["profile_id"] = active["id"]
        tx = Transaction(**data)
        session.add(tx)
        created.append(tx)
    session.commit()
    for tx in created:
        session.refresh(tx)
    return created


@app.put("/api/transactions/{tx_id}", response_model=TransactionRead)
def update_transaction(
    tx_id: int,
    payload: TransactionUpdate,
    session: Session = Depends(get_session),
):
    tx = session.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        if value is not None:
            setattr(tx, field, value)
    session.add(tx)
    session.commit()
    session.refresh(tx)
    return tx


@app.delete("/api/transactions/{tx_id}")
def delete_transaction(tx_id: int, session: Session = Depends(get_session)):
    tx = session.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    session.delete(tx)
    session.commit()
    return {"deleted": tx_id}


@app.post("/api/seed-demo")
def seed_demo_data(profile: str = "farmer", session: Session = Depends(get_session)):
    active = _get_active_profile(session, profile)
    pid = active["id"]
    existing = session.exec(select(Transaction).where(Transaction.profile_id == pid)).first()
    if existing:
        return {"message": f"Demo data already present for {active['short_label']} mode"}

    records = active.get("demo_records") or []
    for item in records:
        session.add(Transaction(profile_id=pid, **item))

    stock_records = active.get("demo_stock") or []
    if stock_records:
        existing_stock = session.exec(select(StockItem).where(StockItem.profile_id == pid)).first()
        if not existing_stock:
            for s_item in stock_records:
                session.add(StockItem(profile_id=pid, **s_item))

    session.commit()
    return {"message": f"Loaded {len(records)} demo records for {active['short_label']} mode!"}


@app.get("/api/export/csv", response_class=PlainTextResponse)
def export_csv(profile: str = "farmer", session: Session = Depends(get_session)):
    active = _get_active_profile(session, profile)
    csv_data = export_transactions_csv(
        session,
        profile_id=active["id"],
        entity_label=active["entity_label"],
    )
    filename = f"{active['id']}_ledger.csv"
    return PlainTextResponse(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# --- Multimodal Bill / Receipt / Diary Scanner ---

@app.post("/api/scan-bill")
async def scan_bill_endpoint(
    image: UploadFile = File(...),
    profile: str = Form("farmer"),
    session: Session = Depends(get_session),
):
    if not HAS_MEMBER1_AI or extract_bill_items is None:
        raise HTTPException(
            status_code=503,
            detail="Bill scanner requires google-genai and backend/ai_agent.py.",
        )

    content_type = image.content_type or "image/jpeg"
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Please upload a valid image file (JPG, PNG, or WebP).")

    image_bytes = await image.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Uploaded image is empty.")
    if len(image_bytes) > MAX_BILL_IMAGE_BYTES:
        raise HTTPException(status_code=400, detail="Image is too large. Please keep it under 10 MB.")

    active = _get_active_profile(session, profile)
    try:
        result = await asyncio.to_thread(extract_bill_items, image_bytes, content_type, active)
        return result
    except ValueError as err:
        raise HTTPException(status_code=503, detail=str(err))
    except Exception as err:
        raise HTTPException(status_code=502, detail=f"Could not scan bill: {err}")


# --- Chat History (Per Profile) ---

@app.get("/api/chat-history", response_model=List[ChatLogRead])
def get_chat_history(
    profile: str = "farmer",
    limit: int = 20,
    session: Session = Depends(get_session),
):
    active = _get_active_profile(session, profile)
    safe_limit = max(1, min(limit, 50))
    logs = session.exec(
        select(ChatLog)
        .where(ChatLog.profile_id == active["id"])
        .order_by(ChatLog.created_at.desc())
        .limit(safe_limit)
    ).all()
    logs.reverse()
    return logs


@app.post("/api/chat-history/clear")
def clear_chat_history(profile: str = "farmer", session: Session = Depends(get_session)):
    active = _get_active_profile(session, profile)
    session.exec(delete(ChatLog).where(ChatLog.profile_id == active["id"]))
    session.commit()
    return {"cleared": True}


# --- AI Voice & Text Assistant ---

@app.post("/api/assistant", response_model=AssistantResponse)
async def assistant_chat(payload: AssistantRequest, session: Session = Depends(get_session)):
    active = _get_active_profile(session, payload.profile_id)
    pid = active["id"]
    summary = compute_dashboard_summary(session, profile_id=pid)
    summary_text = format_summary_for_ai(summary)
    history = _get_recent_history(session, profile_id=pid, limit=4)

    ai_result = await analyze_farmer_message(
        text=payload.text,
        language=payload.language,
        summary_context=summary_text,
        conversation_history=history,
        profile=active,
    )

    intent = ai_result.get("intent", "advice")
    amount = ai_result.get("amount")
    extracted = ai_result.get("extracted_data") or {}
    saved_tx = None
    updated_stock = None
    needs_confirmation = False
    pending_tx = None

    intent_to_type = {
        "log_expense": "expense",
        "log_sale": "sale",
        "log_loss": "loss",
    }

    reply_text = str(ai_result.get("reply_text") or "Saved successfully.")
    reply_telugu = str(ai_result.get("reply_telugu") or reply_text)
    reply_tenglish = str(ai_result.get("reply_tenglish") or reply_text)

    # Weather-grounded Gemini advisory for crop sowing (Farmer), site work (Builder),
    # or direct live weather/rain/forecast questions (all modes — never hallucinates).
    advisory_kind = _classify_weather_advisory(payload.text, intent, amount, active)
    if advisory_kind:
        try:
            w_mode = "construction" if active.get("weather_mode") == "construction" else "farming"
            mentioned_city = _extract_city_from_question(payload.text)
            weather = None
            if mentioned_city:
                try:
                    weather = await asyncio.to_thread(
                        fetch_weather_advisory,
                        None,
                        None,
                        mentioned_city,
                        w_mode,
                    )
                except ValueError:
                    weather = None
            if weather is None:
                try:
                    weather = await asyncio.to_thread(
                        fetch_weather_advisory,
                        payload.weather_lat,
                        payload.weather_lon,
                        payload.weather_city,
                        w_mode,
                    )
                except ValueError:
                    weather = await asyncio.to_thread(
                        fetch_weather_advisory,
                        None,
                        None,
                        None,
                        w_mode,
                    )
            advisory = await answer_sowing_question(
                text=payload.text,
                language=payload.language,
                weather_data=weather,
                conversation_history=history,
                profile=active,
                advisory_kind=advisory_kind,
            )
            if advisory:
                ai_result = advisory
                intent = advisory["intent"]
                amount = None
                extracted = advisory.get("extracted_data") or {}
                reply_text = advisory["reply_text"]
                reply_telugu = advisory["reply_telugu"]
                reply_tenglish = advisory["reply_tenglish"]
        except Exception as err:
            print(f"[Weather Advisory] Gemini error: {err}")

    # Log financial transaction
    if intent in intent_to_type and amount is not None and float(amount) > 0:
        tx_data = {
            "profile_id": pid,
            "tx_type": intent_to_type[intent],
            "amount": float(amount),
            "category": str(ai_result.get("category") or "General"),
            "crop": str(ai_result.get("crop") or active["default_entity"]),
            "description": str(ai_result.get("description") or payload.text)[:150],
            "language": payload.language,
            "raw_input": payload.text,
        }
        if float(amount) >= BIG_AMOUNT_THRESHOLD and not payload.confirmed:
            needs_confirmation = True
            pending_tx = tx_data
            amt_fmt = f"{float(amount):,.0f}"
            reply_telugu = f"ఇది పెద్ద మొత్తం (₹{amt_fmt}). సేవ్ చేసే ముందు దయచేసి నిర్ధారించండి."
            reply_tenglish = f"Idi pedda amount (₹{amt_fmt}). Save chese mundu confirm cheyandi."
            reply_text = reply_telugu if payload.language == "telugu" else reply_tenglish
        else:
            tx = Transaction(**tx_data)
            session.add(tx)
            session.commit()
            session.refresh(tx)
            saved_tx = TransactionRead.model_validate(tx, from_attributes=True)

    # Automatic Stock Quantity Tracking (e.g., "+50 bags cement" or "-15 bags used")
    stock_action = extracted.get("stock_action")
    stock_qty = extracted.get("quantity")
    stock_item_name = extracted.get("item_name") or (
        ai_result.get("category") if stock_action else None
    )
    if (
        not needs_confirmation
        and stock_action in ("in", "used")
        and stock_qty is not None
        and float(stock_qty) > 0
        and stock_item_name
    ):
        updated_stock = _upsert_stock_movement(
            session=session,
            profile_id=pid,
            site_or_group=str(ai_result.get("crop") or active["default_entity"]),
            item_name=str(stock_item_name),
            unit=str(extracted.get("unit") or "bags"),
            action=stock_action,
            quantity=float(stock_qty),
        )
        if intent == "stock_update":
            rem = updated_stock.remaining
            rem_fmt = int(rem) if rem.is_integer() else rem
            reply_telugu = f"{updated_stock.item_name} స్టాక్ అప్డేట్ అయింది. మిగిలినవి {rem_fmt} {updated_stock.unit}."
            reply_tenglish = f"{updated_stock.item_name} stock updated: {rem_fmt} {updated_stock.unit} remaining."
            reply_text = reply_telugu if payload.language == "telugu" else reply_tenglish

    session.add(
        ChatLog(
            profile_id=pid,
            user_message=payload.text,
            assistant_reply=reply_text,
            language=payload.language,
            detected_intent=intent,
        )
    )
    session.commit()

    audio_b64 = None
    if payload.include_audio:
        tts_text = (
            reply_telugu
            if (payload.speak_telugu or payload.language == "telugu")
            else reply_text
        )
        tts_lang = (
            "telugu"
            if (payload.speak_telugu or payload.language == "telugu")
            else payload.language
        )
        audio_b64 = await synthesize_speech(
            tts_text,
            language=tts_lang,
            voice=payload.voice,
            speed=payload.speed,
        )

    return AssistantResponse(
        intent=intent,
        reply_text=reply_text,
        reply_telugu=reply_telugu,
        reply_tenglish=reply_tenglish,
        language=payload.language,
        saved_transaction=saved_tx,
        updated_stock=updated_stock,
        audio_base64=audio_b64,
        extracted_data=extracted,
        needs_confirmation=needs_confirmation,
        pending_transaction=pending_tx,
    )


@app.post("/api/tts")
async def tts_endpoint(payload: TTSRequest):
    audio_b64 = await synthesize_speech(
        payload.text,
        language=payload.language,
        voice=payload.voice,
        speed=payload.speed,
    )
    return {"audio_base64": audio_b64}


@app.post("/api/voice")
async def voice_upload(
    audio: UploadFile = File(...),
    language: str = Form("tenglish"),
    profile_id: str = Form("farmer"),
    voice: str = Form("flux-pavan-te"),
    speed: float = Form(1.0),
    speak_telugu: bool = Form(True),
    include_audio: bool = Form(True),
    weather_city: Optional[str] = Form(None),
    weather_lat: Optional[float] = Form(None),
    weather_lon: Optional[float] = Form(None),
    session: Session = Depends(get_session),
):
    active = _get_active_profile(session, profile_id)
    audio_bytes = await audio.read()
    transcript = await transcribe_audio(
        audio_bytes=audio_bytes,
        content_type=audio.content_type or "audio/webm",
        language=language,
        keyterms=active.get("keyterms"),
    )
    if not transcript:
        raise HTTPException(
            status_code=400,
            detail="Could not transcribe audio. Check DEEPGRAM_API_KEY or speak clearly and try again.",
        )

    req = AssistantRequest(
        text=transcript,
        language=language,
        profile_id=active["id"],
        voice=voice,
        speed=speed,
        speak_telugu=speak_telugu,
        include_audio=include_audio,
        weather_city=weather_city or None,
        weather_lat=weather_lat,
        weather_lon=weather_lon,
    )
    response = await assistant_chat(req, session=session)
    return {
        "transcript": transcript,
        "provider": "deepgram-nova-3",
        "assistant": response,
    }


# --- Static Frontend & PWA Assets ---

@app.get("/favicon.ico", include_in_schema=False)
def serve_favicon():
    svg_path = FRONTEND_DIR / "favicon.svg"
    if svg_path.exists():
        return FileResponse(str(svg_path), media_type="image/svg+xml")
    return Response(status_code=204)


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index():
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"message": "RythuMitra AI Backend is running. Open frontend/index.html."}
