from collections import defaultdict
from typing import Dict
from sqlmodel import Session, select

try:
    from backend.models import Expense, CropLoss, CropSale
except ImportError:
    from models import Expense, CropLoss, CropSale


def add_expense(
    session: Session,
    category: str,
    amount: float,
    description: str = "",
) -> Expense:
    record = Expense(
        category=(category or "other").strip().lower(),
        amount=float(amount),
        description=description or "",
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return record


def add_crop_loss(
    session: Session,
    crop_name: str,
    affected_area: str,
    reason: str,
) -> CropLoss:
    """Store crop losses in a dedicated table. Never added to expenses."""
    record = CropLoss(
        crop_name=crop_name or "Crop",
        affected_area=affected_area or "Not specified",
        reason=reason or "Not specified",
        verification_status="farmer_reported",
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return record


def add_crop_sale(
    session: Session,
    crop_name: str,
    quantity: float,
    unit: str,
    price_per_unit: float,
) -> CropSale:
    """Revenue is always computed strictly as quantity * price_per_unit."""
    qty = float(quantity)
    price = float(price_per_unit)
    record = CropSale(
        crop_name=crop_name or "Crop",
        quantity=qty,
        unit=unit or "quintals",
        price_per_unit=price,
        total_revenue=round(qty * price, 2),
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return record


def get_financial_summary(session: Session) -> dict:
    """
    Compute farm financial summary enforcing strict RythuMitra AI rules:
    - Crop losses are kept completely separate from expenses and net result.
    - Sales revenue is always summed from quantity * price_per_unit records.
    - estimated_net_result = total_sales_revenue - total_expenses (marked as estimate).
    """
    expenses = session.exec(select(Expense).order_by(Expense.created_at.desc())).all()
    sales = session.exec(select(CropSale).order_by(CropSale.created_at.desc())).all()
    losses = session.exec(select(CropLoss).order_by(CropLoss.created_at.desc())).all()

    total_expenses = round(sum(e.amount for e in expenses), 2)
    total_sales_revenue = round(sum(s.total_revenue for s in sales), 2)
    estimated_net_result = round(total_sales_revenue - total_expenses, 2)

    breakdown: Dict[str, float] = defaultdict(float)
    for e in expenses:
        breakdown[e.category] += e.amount

    expense_breakdown = {
        k: round(v, 2)
        for k, v in sorted(breakdown.items(), key=lambda x: -x[1])
    }

    return {
        "total_expenses": total_expenses,
        "total_sales_revenue": total_sales_revenue,
        "estimated_net_result": estimated_net_result,
        "is_estimate": True,
        "crop_loss_count": len(losses),
        "expense_breakdown": expense_breakdown,
        "note": "Estimated net result excludes farmer-reported crop losses.",
        "expenses": [e.model_dump() for e in expenses],
        "sales": [s.model_dump() for s in sales],
        "crop_losses": [l.model_dump() for l in losses],
    }
