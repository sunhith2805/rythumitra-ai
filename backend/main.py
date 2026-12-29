import asyncio
import base64
import inspect
from contextlib import asynccontextmanager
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
    from backend.models import ChatLog, Transaction
    from backend.schemas import (
        AssistantRequest,
        AssistantResponse,
        ChatLogRead,
        DashboardSummary,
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
    from models import ChatLog, Transaction
    from schemas import (
        AssistantRequest,
        AssistantResponse,
        ChatLogRead,
        DashboardSummary,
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
        understand_farmer_message,
    )
    HAS_MEMBER1_AI = True
except ImportError:
    try:
        from backend.ai_agent import (  # type: ignore
            extract_bill_items,
            format_summary_reply,
            generate_smart_insights,
            understand_farmer_message,
        )
        HAS_MEMBER1_AI = True
    except ImportError:
        extract_bill_items = None
        format_summary_reply = None
        generate_smart_insights = None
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
    title="RythuMitra AI Backend",
    description="Telugu, Tenglish & English Voice-Based Farm Budget Assistant",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Request Models for Member 2 PDF Endpoints ---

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
    """Adapt services/ai_service.py to Member 1's ai_agent contract."""
    summary = get_financial_summary(session)
    summary_context = (
        f"Expenses: ₹{summary['total_expenses']:,.0f}, "
        f"Sales Revenue: ₹{summary['total_sales_revenue']:,.0f}, "
        f"Estimated Net Result: ₹{summary['estimated_net_result']:,.0f}, "
        f"Reported Crop Losses (separate): {summary['crop_loss_count']}."
    )
    res = await analyze_farmer_message(
        text=user_text,
        language="tenglish",
        summary_context=summary_context,
    )
    intent_map = {
        "log_expense": "add_expense",
        "log_sale": "add_crop_sale",
        "log_loss": "add_crop_loss",
        "get_summary": "get_summary",
        "advice": "general_chat",
    }
    raw_intent = res.get("intent", "advice")
    mapped_intent = intent_map.get(raw_intent, "general_chat")
    return {
        "intent": mapped_intent,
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
        add_expense(
            session,
            data.get("category") or "other",
            float(data["amount"]),
            data.get("description") or user_text,
        )
    elif intent == "add_crop_loss":
        add_crop_loss(
            session,
            data.get("crop_name") or "Crop",
            data.get("affected_area") or "Not specified",
            data.get("reason") or user_text,
        )
    elif intent == "add_crop_sale" and data.get("quantity") and data.get("price_per_unit"):
        add_crop_sale(
            session,
            data.get("crop_name") or "Crop",
            float(data["quantity"]),
            data.get("unit") or "quintals",
            float(data["price_per_unit"]),
        )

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


def _get_recent_history(session: Session, limit: int = 4) -> list:
    logs = session.exec(
        select(ChatLog).order_by(ChatLog.created_at.desc()).limit(limit)
    ).all()
    logs.reverse()
    return [
        {"user": log.user_message, "assistant": log.assistant_reply}
        for log in logs
    ]


# --- Health & Meta ---

@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "app": "RythuMitra AI",
        "version": "2.0.0",
        "member1_ai_loaded": HAS_MEMBER1_AI,
        "member1_voice_loaded": HAS_MEMBER1_VOICE,
    }


@app.get("/api/voices")
def list_voices():
    return {"voices": AVAILABLE_TELUGU_VOICES}


@app.get("/api/insights")
def get_insights(session: Session = Depends(get_session)):
    summary = compute_dashboard_summary(session)
    if generate_smart_insights is not None:
        items = generate_smart_insights(summary.model_dump())
    else:
        items = []
    return {"insights": items}


@app.get("/api/weather")
async def get_weather(
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    city: Optional[str] = None,
):
    """Live weather & crop-growing suitability advisory (Open-Meteo, no API key needed)."""
    try:
        return await asyncio.to_thread(fetch_weather_advisory, lat, lon, city)
    except ValueError as err:
        raise HTTPException(status_code=404, detail=str(err))
    except Exception as err:
        raise HTTPException(status_code=502, detail=f"Weather service unavailable: {err}")


_SOWING_KEYWORDS = (
    "sow", "sowing", "plant", "planting", "grow", "growing", "cultivate",
    "cultivation", "adding", "add crop", "add corn", "add paddy", "add maize",
    "add cotton", "add chilli", "seed now", "seeds now", "good time to",
    "ok to", "ok for", "okay to", "okay for", "can i grow", "can i sow",
    "can i plant", "can i add", "should i grow", "should i sow", "should i plant",
    "veyocha", "veyavacha", "veyyala", "veyadam", "naatavacha", "natavacha",
    "naatala", "vesukovacha", "sagu", "panta vey",
    "విత్తొచ్చా", "విత్తవచ్చా", "విత్తడం", "విత్తాలి", "నాటొచ్చా", "నాటవచ్చా",
    "వేయొచ్చా", "వేయవచ్చా", "వేసుకోవచ్చా", "సాగు", "పండించొచ్చా", "పండించవచ్చా",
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


def _is_sowing_question(text: str, intent: str, amount) -> bool:
    """Trigger live-weather -> Gemini crop advice ONLY for sowing/planting/growing questions."""
    if intent in ("log_expense", "log_sale", "log_loss") and amount is not None and float(amount) > 0:
        return False
    lower = (text or "").lower()
    raw = text or ""
    has_sowing_verb = any(k in lower or k in raw for k in _SOWING_KEYWORDS)
    has_crop_name = any(c in lower or c in raw for c in _CROP_NAMES)
    if has_sowing_verb and has_crop_name:
        return True
    # Direct questions like "can I sow today?" or "పంట వేయొచ్చా?" even without naming a crop
    explicit_sow = (
        "can i sow", "can i plant", "good for sowing", "good for growing",
        "ok to sow", "ok to plant", "sow today", "plant today",
        "panta veyocha", "veyocha", "veyavacha", "naatavacha",
        "విత్తొచ్చా", "విత్తవచ్చా", "నాటవచ్చా", "వేయొచ్చా", "వేయవచ్చా",
    )
    return any(p in lower or p in raw for p in explicit_sow)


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
    return add_crop_sale(
        session,
        payload.crop_name,
        payload.quantity,
        payload.unit,
        payload.price_per_unit,
    )


# --- Dashboard & Ledger Endpoints ---

@app.get("/api/summary", response_model=DashboardSummary)
def get_summary(session: Session = Depends(get_session)):
    return compute_dashboard_summary(session)


@app.get("/api/transactions", response_model=List[TransactionRead])
def list_transactions(
    tx_type: Optional[str] = None,
    search: Optional[str] = None,
    session: Session = Depends(get_session),
):
    query = select(Transaction).order_by(Transaction.created_at.desc())
    if tx_type in ("expense", "sale", "loss"):
        query = query.where(Transaction.tx_type == tx_type)
    items = session.exec(query).all()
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
    return items


@app.post("/api/transactions", response_model=TransactionRead)
def create_transaction(payload: TransactionCreate, session: Session = Depends(get_session)):
    tx = Transaction(**payload.model_dump())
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
        tx = Transaction(**item.model_dump())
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
def seed_demo_data(session: Session = Depends(get_session)):
    """Populate sample farm records for quick hackathon demos."""
    existing = session.exec(select(Transaction)).first()
    if existing:
        return {"message": "Demo data already present"}

    samples = [
        Transaction(tx_type="expense", amount=4500, category="Seeds", crop="Paddy", description="BPT-5204 Paddy seeds"),
        Transaction(tx_type="expense", amount=3200, category="Fertilizer", crop="Paddy", description="Urea and DAP bags"),
        Transaction(tx_type="expense", amount=6000, category="Labor", crop="Paddy", description="Transplanting labor"),
        Transaction(tx_type="expense", amount=1800, category="Irrigation", crop="Chilli", description="Motor diesel & drip line"),
        Transaction(tx_type="loss", amount=2500, category="Weather Loss", crop="Chilli", description="Unseasonal rain damage (2 acres • farmer reported)"),
        Transaction(tx_type="sale", amount=28500, category="Crop Sale", crop="Paddy", description="12 quintals @ ₹2,375 mandi sale"),
    ]
    for item in samples:
        session.add(item)
    session.commit()
    return {"message": "Added 6 demo farm records"}


@app.get("/api/export/csv", response_class=PlainTextResponse)
def export_csv(session: Session = Depends(get_session)):
    csv_data = export_transactions_csv(session)
    return PlainTextResponse(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=rythumitra_records.csv"},
    )


# --- Multimodal Bill / Handwritten Diary Scanner ---

@app.post("/api/scan-bill")
async def scan_bill_endpoint(image: UploadFile = File(...)):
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

    try:
        result = await asyncio.to_thread(extract_bill_items, image_bytes, content_type)
        return result
    except ValueError as err:
        raise HTTPException(status_code=503, detail=str(err))
    except Exception as err:
        raise HTTPException(status_code=502, detail=f"Could not scan bill: {err}")


# --- Chat History ---

@app.get("/api/chat-history", response_model=List[ChatLogRead])
def get_chat_history(limit: int = 20, session: Session = Depends(get_session)):
    safe_limit = max(1, min(limit, 50))
    logs = session.exec(
        select(ChatLog).order_by(ChatLog.created_at.desc()).limit(safe_limit)
    ).all()
    logs.reverse()
    return logs


@app.post("/api/chat-history/clear")
def clear_chat_history(session: Session = Depends(get_session)):
    session.exec(delete(ChatLog))
    session.commit()
    return {"cleared": True}


# --- AI Voice & Text Assistant ---

@app.post("/api/assistant", response_model=AssistantResponse)
async def assistant_chat(payload: AssistantRequest, session: Session = Depends(get_session)):
    summary = compute_dashboard_summary(session)
    summary_text = format_summary_for_ai(summary)
    history = _get_recent_history(session, limit=4)

    ai_result = await analyze_farmer_message(
        text=payload.text,
        language=payload.language,
        summary_context=summary_text,
        conversation_history=history,
    )

    intent = ai_result.get("intent", "advice")
    amount = ai_result.get("amount")
    saved_tx = None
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

    # ONLY when the farmer asks about sowing/planting/adding/growing a crop:
    # fetch live weather and send BOTH the question + weather straight to Gemini.
    if _is_sowing_question(payload.text, intent, amount):
        try:
            weather = await asyncio.to_thread(
                fetch_weather_advisory,
                payload.weather_lat,
                payload.weather_lon,
                payload.weather_city,
            )
            advisory = await answer_sowing_question(
                text=payload.text,
                language=payload.language,
                weather_data=weather,
                conversation_history=history,
            )
            if advisory:
                ai_result = advisory
                intent = advisory["intent"]
                amount = None
                reply_text = advisory["reply_text"]
                reply_telugu = advisory["reply_telugu"]
                reply_tenglish = advisory["reply_tenglish"]
        except Exception as err:
            print(f"[Crop Advisory] Gemini+Weather fallback error: {err}")

    if intent in intent_to_type and amount is not None and float(amount) > 0:
        tx_data = {
            "tx_type": intent_to_type[intent],
            "amount": float(amount),
            "category": str(ai_result.get("category") or "General"),
            "crop": str(ai_result.get("crop") or "General"),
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

    session.add(
        ChatLog(
            user_message=payload.text,
            assistant_reply=reply_text,
            language=payload.language,
            detected_intent=intent,
        )
    )
    session.commit()

    # Optional deferred TTS: clients can pass include_audio=False for instant text response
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
        audio_base64=audio_b64,
        extracted_data=ai_result.get("extracted_data"),
        needs_confirmation=needs_confirmation,
        pending_transaction=pending_tx,
    )


@app.post("/api/tts")
async def tts_endpoint(payload: TTSRequest):
    """Synthesize speech separately so assistant text replies return immediately."""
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
    voice: str = Form("flux-pavan-te"),
    speed: float = Form(1.0),
    speak_telugu: bool = Form(True),
    include_audio: bool = Form(True),
    weather_city: Optional[str] = Form(None),
    weather_lat: Optional[float] = Form(None),
    weather_lon: Optional[float] = Form(None),
    session: Session = Depends(get_session),
):
    audio_bytes = await audio.read()
    transcript = await transcribe_audio(
        audio_bytes=audio_bytes,
        content_type=audio.content_type or "audio/webm",
        language=language,
    )
    if not transcript:
        raise HTTPException(
            status_code=400,
            detail="Could not transcribe audio. Check DEEPGRAM_API_KEY or speak clearly and try again.",
        )

    req = AssistantRequest(
        text=transcript,
        language=language,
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
