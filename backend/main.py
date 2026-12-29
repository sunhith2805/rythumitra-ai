import base64
import inspect
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlmodel import Session, select

try:
    from backend.database import create_db_and_tables, get_session
    from backend.models import ChatLog, Transaction
    from backend.schemas import (
        AssistantRequest,
        AssistantResponse,
        DashboardSummary,
        TransactionCreate,
        TransactionRead,
    )
    from backend.services.ai_service import analyze_farmer_message
    from backend.services.analytics_service import (
        compute_dashboard_summary,
        export_transactions_csv,
        format_summary_for_ai,
    )
    from backend.services.voice_service import synthesize_speech, transcribe_audio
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
        DashboardSummary,
        TransactionCreate,
        TransactionRead,
    )
    from services.ai_service import analyze_farmer_message
    from services.analytics_service import (
        compute_dashboard_summary,
        export_transactions_csv,
        format_summary_for_ai,
    )
    from services.voice_service import synthesize_speech, transcribe_audio
    from tools import (
        add_crop_loss,
        add_crop_sale,
        add_expense,
        get_financial_summary,
    )

# Optional drop-in imports for Member 1's ai_agent.py and voice.py
try:
    from ai_agent import format_summary_reply, understand_farmer_message  # type: ignore
    HAS_MEMBER1_AI = True
except ImportError:
    try:
        from backend.ai_agent import format_summary_reply, understand_farmer_message  # type: ignore
        HAS_MEMBER1_AI = True
    except ImportError:
        HAS_MEMBER1_AI = False

try:
    from voice import speech_to_text, text_to_speech  # type: ignore
    HAS_MEMBER1_VOICE = True
except ImportError:
    try:
        from backend.voice import speech_to_text, text_to_speech  # type: ignore
        HAS_MEMBER1_VOICE = True
    except ImportError:
        HAS_MEMBER1_VOICE = False

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(
    title="RythuMitra AI Backend",
    description="Telugu, Tenglish & English Voice-Based Farm Budget Assistant",
    version="1.0.0",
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
    """Adapt existing services/ai_service.py to Member 1's ai_agent contract."""
    summary = get_financial_summary(session)
    summary_context = (
        f"Expenses: ₹{summary['total_expenses']:,.0f}, "
        f"Sales Revenue: ₹{summary['total_sales_revenue']:,.0f}, "
        f"Estimated Net Result: ₹{summary['estimated_net_result']:,.0f}, "
        f"Reported Crop Losses (separate): {summary['crop_loss_count']}."
    )
    te_res = await analyze_farmer_message(text=user_text, language="telugu", summary_context=summary_context)
    en_res = await analyze_farmer_message(text=user_text, language="tenglish", summary_context=summary_context)

    intent_map = {
        "log_expense": "add_expense",
        "log_sale": "add_crop_sale",
        "log_loss": "add_crop_loss",
        "get_summary": "get_summary",
        "advice": "general_chat",
    }
    raw_intent = te_res.get("intent", "advice")
    mapped_intent = intent_map.get(raw_intent, "general_chat")

    data = {
        "category": te_res.get("category") or "other",
        "amount": te_res.get("amount"),
        "description": te_res.get("description") or user_text,
        "crop_name": te_res.get("crop") or "Unknown crop",
        "affected_area": "Not specified",
        "reason": te_res.get("description") or user_text,
        "quantity": None,
        "unit": "quintals",
        "price_per_unit": None,
    }
    return {
        "intent": mapped_intent,
        "data": data,
        "reply_telugu": te_res.get("reply_text", ""),
        "reply_tenglish": en_res.get("reply_text", ""),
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
    if HAS_MEMBER1_AI:
        try:
            ai_result = understand_farmer_message(user_text)
            if inspect.isawaitable(ai_result):
                ai_result = await ai_result
        except Exception:
            # Gracefully fall back if GEMINI_API_KEY is missing/placeholder or API fails
            ai_result = await _fallback_understand(user_text, session)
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
        formatted = format_summary_reply(summary) if HAS_MEMBER1_AI else _default_format_summary_reply(summary)
        reply_te = formatted.get("reply_telugu", reply_te)
        reply_en = formatted.get("reply_tenglish", reply_en)

    audio_b64 = ""
    if reply_te:
        try:
            if HAS_MEMBER1_VOICE:
                audio_bytes = text_to_speech(reply_te)
                if inspect.isawaitable(audio_bytes):
                    audio_bytes = await audio_bytes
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


# --- Health ---

@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "app": "RythuMitra AI",
        "member1_ai_loaded": HAS_MEMBER1_AI,
        "member1_voice_loaded": HAS_MEMBER1_VOICE,
    }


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


# --- Existing Frontend-Compatible Endpoints ---

@app.get("/api/summary", response_model=DashboardSummary)
def get_summary(session: Session = Depends(get_session)):
    return compute_dashboard_summary(session)


@app.get("/api/transactions", response_model=List[TransactionRead])
def list_transactions(
    tx_type: Optional[str] = None,
    session: Session = Depends(get_session),
):
    query = select(Transaction).order_by(Transaction.created_at.desc())
    if tx_type in ("expense", "sale", "loss"):
        query = query.where(Transaction.tx_type == tx_type)
    return session.exec(query).all()


@app.post("/api/transactions", response_model=TransactionRead)
def create_transaction(payload: TransactionCreate, session: Session = Depends(get_session)):
    tx = Transaction(**payload.model_dump())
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
        Transaction(tx_type="loss", amount=2500, category="Weather Loss", crop="Chilli", description="Unseasonal rain damage"),
        Transaction(tx_type="sale", amount=28500, category="Crop Sale", crop="Paddy", description="Sold 12 quintals at mandi"),
    ]
    for item in samples:
        session.add(item)
    session.commit()
    return {"message": "Added 5 demo farm records"}


@app.get("/api/export/csv", response_class=PlainTextResponse)
def export_csv(session: Session = Depends(get_session)):
    csv_data = export_transactions_csv(session)
    return PlainTextResponse(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=rythumitra_records.csv"},
    )


@app.post("/api/assistant", response_model=AssistantResponse)
async def assistant_chat(payload: AssistantRequest, session: Session = Depends(get_session)):
    summary = compute_dashboard_summary(session)
    summary_text = format_summary_for_ai(summary)

    ai_result = await analyze_farmer_message(
        text=payload.text,
        language=payload.language,
        summary_context=summary_text,
    )

    intent = ai_result.get("intent", "advice")
    amount = ai_result.get("amount")
    saved_tx = None

    intent_to_type = {
        "log_expense": "expense",
        "log_sale": "sale",
        "log_loss": "loss",
    }

    if intent in intent_to_type and amount is not None and float(amount) > 0:
        tx = Transaction(
            tx_type=intent_to_type[intent],
            amount=float(amount),
            category=str(ai_result.get("category") or "General"),
            crop=str(ai_result.get("crop") or "General"),
            description=str(ai_result.get("description") or payload.text)[:150],
            language=payload.language,
            raw_input=payload.text,
        )
        session.add(tx)
        session.commit()
        session.refresh(tx)
        saved_tx = TransactionRead.model_validate(tx, from_attributes=True)

    reply_text = str(ai_result.get("reply_text") or "Saved successfully.")
    session.add(
        ChatLog(
            user_message=payload.text,
            assistant_reply=reply_text,
            language=payload.language,
            detected_intent=intent,
        )
    )
    session.commit()

    audio_b64 = await synthesize_speech(reply_text, language=payload.language)

    return AssistantResponse(
        intent=intent,
        reply_text=reply_text,
        language=payload.language,
        saved_transaction=saved_tx,
        audio_base64=audio_b64,
    )


@app.post("/api/voice")
async def voice_upload(
    audio: UploadFile = File(...),
    language: str = Form("tenglish"),
    session: Session = Depends(get_session),
):
    audio_bytes = await audio.read()
    if HAS_MEMBER1_VOICE:
        try:
            dg_lang = "te" if language in ("telugu", "te") else "en"
            transcript = speech_to_text(
                audio_bytes,
                content_type=audio.content_type or "audio/webm",
                language=dg_lang,
            )
            if inspect.isawaitable(transcript):
                transcript = await transcript
        except Exception:
            transcript = await transcribe_audio(
                audio_bytes=audio_bytes,
                content_type=audio.content_type or "audio/webm",
                language=language,
            )
    else:
        transcript = await transcribe_audio(
            audio_bytes=audio_bytes,
            content_type=audio.content_type or "audio/webm",
            language=language,
        )
    if not transcript:
        raise HTTPException(
            status_code=400,
            detail="Could not transcribe audio. Configure DEEPGRAM_API_KEY or SARVAM_API_KEY, or use the browser mic button.",
        )

    req = AssistantRequest(text=transcript, language=language)
    response = await assistant_chat(req, session=session)
    return {
        "transcript": transcript,
        "assistant": response,
    }


# Serve Frontend Static Files
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index():
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"message": "RythuMitra AI Backend is running. Open frontend/index.html."}
