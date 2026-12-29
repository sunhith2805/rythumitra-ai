from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, select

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
    analyze_expense_habits,
    compute_dashboard_summary,
    export_transactions_csv,
    format_expense_audit_text,
    format_new_item_warning,
    format_summary_for_ai,
)
from backend.services.voice_service import synthesize_speech, transcribe_audio

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(
    title="RythuMitra AI API",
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


@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": "RythuMitra AI"}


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
    transactions = session.exec(select(Transaction)).all()
    summary = compute_dashboard_summary(session)
    pre_audit = analyze_expense_habits(transactions)
    summary_text = format_summary_for_ai(summary)

    ai_result = await analyze_farmer_message(
        text=payload.text,
        language=payload.language,
        summary_context=summary_text,
    )

    intent = ai_result.get("intent", "advice")
    amount = ai_result.get("amount")
    saved_tx = None
    reply_text = str(ai_result.get("reply_text") or "Saved successfully.")

    intent_to_type = {
        "log_expense": "expense",
        "log_sale": "sale",
        "log_loss": "loss",
    }

    if intent in intent_to_type and amount is not None and float(amount) > 0:
        tx_type = intent_to_type[intent]
        category = str(ai_result.get("category") or "General")
        crop = str(ai_result.get("crop") or "General")
        new_warning_text = ""

        # Before saving a new expense, check if it's unnecessary or already bought
        if tx_type == "expense":
            item_check = analyze_expense_habits(
                transactions,
                new_text=payload.text,
                new_category=category,
                new_crop=crop,
                new_amount=float(amount),
            )
            new_warning_text = format_new_item_warning(
                item_check.get("new_item_warning"),
                language=payload.language,
            )

        tx = Transaction(
            tx_type=tx_type,
            amount=float(amount),
            category=category,
            crop=crop,
            description=str(ai_result.get("description") or payload.text)[:150],
            language=payload.language,
            raw_input=payload.text,
        )
        session.add(tx)
        session.commit()
        session.refresh(tx)
        saved_tx = TransactionRead.model_validate(tx, from_attributes=True)

        if new_warning_text:
            reply_text = f"{reply_text}{new_warning_text}"
    elif intent == "get_summary":
        # Give total expenses, total item quantity, and unnecessary/duplicate advice
        lower_q = payload.text.lower()
        asks_expense_audit = any(
            kw in lower_q or kw in payload.text
            for kw in [
                "expense", "kharchu", "quantity", "item", "enni", "how many",
                "unnecessary", "wasteful", "instead", "overspent", "spent more",
                "ఖర్చు", "వస్తువులు", "మొత్తం",
            ]
        )
        if asks_expense_audit:
            reply_text = format_expense_audit_text(pre_audit, language=payload.language)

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
