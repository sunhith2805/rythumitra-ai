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


# --- Multi-Workspace Unified Ledger, Stock & Custom Profiles ---

class Transaction(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    profile_id: str = Field(default="farmer", index=True)
    tx_type: str = Field(index=True)  # "expense", "sale", or "loss"
    amount: float
    category: str = Field(default="General", index=True)
    crop: str = Field(default="General", index=True)  # entity: Crop / Site / Department
    description: str = Field(default="")
    language: str = Field(default="tenglish")
    raw_input: str = Field(default="")
    created_at: datetime = Field(default_factory=_utc_now)


class ChatLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    profile_id: str = Field(default="farmer", index=True)
    user_message: str
    assistant_reply: str
    language: str = Field(default="tenglish")
    detected_intent: str = Field(default="chat")
    created_at: datetime = Field(default_factory=_utc_now)


class StockItem(SQLModel, table=True):
    """Tracks physical material quantities (e.g., cement bags, bricks, rice bags)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    profile_id: str = Field(default="builder", index=True)
    site_or_group: str = Field(default="General", index=True)
    item_name: str = Field(index=True)
    unit: str = Field(default="bags")
    quantity_in: float = Field(default=0.0)
    quantity_used: float = Field(default=0.0)
    low_threshold: float = Field(default=10.0)
    updated_at: datetime = Field(default_factory=_utc_now)


class CustomProfile(SQLModel, table=True):
    """User-defined business/profession profile."""
    id: Optional[int] = Field(default=None, primary_key=True)
    slug: str = Field(index=True, unique=True)
    brand_name: str
    entity_label: str = Field(default="Project")
    income_label: str = Field(default="Income")
    loss_label: str = Field(default="Wastage / Loss")
    categories_csv: str = Field(default="Materials,Labor,Transport,General")
    created_at: datetime = Field(default_factory=_utc_now)


class BudgetLimit(SQLModel, table=True):
    """Per-workspace spending budget cap for progress bars and alerts."""
    id: Optional[int] = Field(default=None, primary_key=True)
    profile_id: str = Field(index=True, unique=True)
    limit_amount: float = Field(default=0.0)
    updated_at: datetime = Field(default_factory=_utc_now)
