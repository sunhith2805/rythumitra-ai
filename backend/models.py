from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Field, SQLModel


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# --- Member 2 Guide Tables (Strict Separation) ---

class Expense(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    category: str = Field(default="other", index=True)
    amount: float
    description: str = Field(default="")
    created_at: datetime = Field(default_factory=_utc_now)


class CropLoss(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    crop_name: str = Field(default="Unknown crop")
    affected_area: str = Field(default="Not specified")
    reason: str = Field(default="Not specified")
    verification_status: str = Field(default="farmer_reported")
    created_at: datetime = Field(default_factory=_utc_now)


class CropSale(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    crop_name: str = Field(default="Unknown crop")
    quantity: float
    unit: str = Field(default="quintals")
    price_per_unit: float
    total_revenue: float
    created_at: datetime = Field(default_factory=_utc_now)


# --- Unified Dashboard Ledger & Conversation History ---

class Transaction(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    tx_type: str = Field(index=True)  # "expense", "sale", or "loss"
    amount: float
    category: str = Field(default="General", index=True)
    crop: str = Field(default="General", index=True)
    description: str = Field(default="")
    language: str = Field(default="tenglish")  # "telugu", "tenglish", "english"
    raw_input: str = Field(default="")
    created_at: datetime = Field(default_factory=_utc_now)


class ChatLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_message: str
    assistant_reply: str
    language: str = Field(default="tenglish")
    detected_intent: str = Field(default="chat")
    created_at: datetime = Field(default_factory=_utc_now)
