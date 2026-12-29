from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class TransactionCreate(BaseModel):
    profile_id: str = "farmer"
    tx_type: str = Field(..., pattern="^(expense|sale|loss)$")
    amount: float = Field(..., gt=0)
    category: str = "General"
    crop: str = "General"
    description: str = ""
    language: str = "tenglish"
    raw_input: str = ""


class TransactionUpdate(BaseModel):
    tx_type: Optional[str] = Field(default=None, pattern="^(expense|sale|loss)$")
    amount: Optional[float] = Field(default=None, gt=0)
    category: Optional[str] = None
    crop: Optional[str] = None
    description: Optional[str] = None


class TransactionBatchCreate(BaseModel):
    items: List[TransactionCreate] = Field(..., min_length=1)


class TransactionRead(BaseModel):
    id: int
    profile_id: str = "farmer"
    tx_type: str
    amount: float
    category: str
    crop: str
    description: str
    language: str
    raw_input: str
    created_at: datetime


class StockItemCreate(BaseModel):
    profile_id: str = "builder"
    site_or_group: str = "General"
    item_name: str = Field(..., min_length=1)
    unit: str = "bags"
    quantity_in: float = Field(default=0.0, ge=0)
    quantity_used: float = Field(default=0.0, ge=0)
    low_threshold: float = Field(default=10.0, ge=0)


class StockItemAdjust(BaseModel):
    action: str = Field(..., pattern="^(in|used)$")
    amount: float = Field(..., gt=0)


class StockItemRead(BaseModel):
    id: int
    profile_id: str
    site_or_group: str
    item_name: str
    unit: str
    quantity_in: float
    quantity_used: float
    remaining: float
    low_threshold: float
    is_low: bool
    updated_at: datetime


class CustomProfileCreate(BaseModel):
    brand_name: str = Field(..., min_length=2, max_length=40)
    entity_label: str = Field(default="Project", min_length=2, max_length=24)
    income_label: str = Field(default="Income", min_length=2, max_length=24)
    loss_label: str = Field(default="Wastage / Loss", min_length=2, max_length=28)
    categories: str = Field(default="Materials, Labor, Transport, General", min_length=2)


class AssistantRequest(BaseModel):
    text: str = Field(..., min_length=1)
    language: str = "tenglish"
    profile_id: str = "farmer"
    voice: str = "flux-pavan-te"
    speed: float = Field(default=1.0, ge=0.5, le=1.5)
    speak_telugu: bool = True
    confirmed: bool = False
    include_audio: bool = True
    weather_city: Optional[str] = None
    weather_lat: Optional[float] = None
    weather_lon: Optional[float] = None


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1)
    language: str = "telugu"
    voice: str = "flux-pavan-te"
    speed: float = Field(default=1.0, ge=0.5, le=1.5)


class AssistantResponse(BaseModel):
    intent: str
    reply_text: str
    reply_telugu: str = ""
    reply_tenglish: str = ""
    language: str
    saved_transaction: Optional[TransactionRead] = None
    updated_stock: Optional[StockItemRead] = None
    audio_base64: Optional[str] = None
    extracted_data: Optional[Dict[str, Any]] = None
    needs_confirmation: bool = False
    pending_transaction: Optional[Dict[str, Any]] = None


class ChatLogRead(BaseModel):
    id: int
    profile_id: str = "farmer"
    user_message: str
    assistant_reply: str
    language: str
    detected_intent: str
    created_at: datetime


class BudgetLimitUpdate(BaseModel):
    profile_id: str = "farmer"
    limit_amount: float = Field(..., ge=0)


class BudgetLimitRead(BaseModel):
    profile_id: str
    limit_amount: float
    spent_amount: float
    remaining_amount: float
    percent_used: float
    status: str  # "none" | "ok" | "warning" | "exceeded"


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
