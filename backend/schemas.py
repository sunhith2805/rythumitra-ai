from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class TransactionCreate(BaseModel):
    tx_type: str = Field(..., pattern="^(expense|sale|loss)$")
    amount: float = Field(..., gt=0)
    category: str = "General"
    crop: str = "General"
    description: str = ""
    language: str = "tenglish"
    raw_input: str = ""


class TransactionRead(BaseModel):
    id: int
    tx_type: str
    amount: float
    category: str
    crop: str
    description: str
    language: str
    raw_input: str
    created_at: datetime


class AssistantRequest(BaseModel):
    text: str = Field(..., min_length=1)
    language: str = "tenglish"  # "telugu", "tenglish", "english"


class AssistantResponse(BaseModel):
    intent: str
    reply_text: str
    language: str
    saved_transaction: Optional[TransactionRead] = None
    audio_base64: Optional[str] = None


class CropSummary(BaseModel):
    crop: str
    sales: float
    expenses: float
    losses: float
    net_profit: float


class DashboardSummary(BaseModel):
    total_sales: float
    total_expenses: float
    total_losses: float
    net_profit: float
    transaction_count: int
    expense_by_category: Dict[str, float]
    crop_breakdown: List[CropSummary]
