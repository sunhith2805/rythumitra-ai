from collections import defaultdict
import csv
import io
from typing import Dict, List
from sqlmodel import Session, select

try:
    from backend.models import Transaction
    from backend.schemas import CropSummary, DashboardSummary
except ImportError:
    from models import Transaction
    from schemas import CropSummary, DashboardSummary


def compute_dashboard_summary(
    session: Session,
    profile_id: str = "farmer",
) -> DashboardSummary:
    pid = (profile_id or "farmer").strip().lower()
    transactions = session.exec(
        select(Transaction).where(Transaction.profile_id == pid)
    ).all()

    total_sales = 0.0
    total_expenses = 0.0
    total_losses = 0.0
    expense_by_category: Dict[str, float] = defaultdict(float)
    entity_stats: Dict[str, Dict[str, float]] = defaultdict(
        lambda: {"sales": 0.0, "expenses": 0.0, "losses": 0.0}
    )

    for tx in transactions:
        if tx.tx_type == "sale":
            total_sales += tx.amount
            entity_stats[tx.crop]["sales"] += tx.amount
        elif tx.tx_type == "expense":
            total_expenses += tx.amount
            expense_by_category[tx.category] += tx.amount
            entity_stats[tx.crop]["expenses"] += tx.amount
        elif tx.tx_type == "loss":
            total_losses += tx.amount
            entity_stats[tx.crop]["losses"] += tx.amount

    crop_breakdown: List[CropSummary] = []
    for entity_name, stats in sorted(entity_stats.items()):
        # Strict rule across all modes: wastage/losses are tracked separately, not subtracted from net result
        net = stats["sales"] - stats["expenses"]
        crop_breakdown.append(
            CropSummary(
                crop=entity_name,
                sales=round(stats["sales"], 2),
                expenses=round(stats["expenses"], 2),
                losses=round(stats["losses"], 2),
                net_profit=round(net, 2),
            )
        )

    net_profit = total_sales - total_expenses

    return DashboardSummary(
        total_sales=round(total_sales, 2),
        total_expenses=round(total_expenses, 2),
        total_losses=round(total_losses, 2),
        net_profit=round(net_profit, 2),
        transaction_count=len(transactions),
        expense_by_category={
            k: round(v, 2)
            for k, v in sorted(expense_by_category.items(), key=lambda x: -x[1])
        },
        crop_breakdown=crop_breakdown,
    )


def format_summary_for_ai(summary: DashboardSummary) -> str:
    return (
        f"Sales/Income: ₹{summary.total_sales:,.0f}, "
        f"Expenses: ₹{summary.total_expenses:,.0f}, "
        f"Reported Losses/Wastage (separate): ₹{summary.total_losses:,.0f}, "
        f"Estimated Net Result: ₹{summary.net_profit:,.0f} "
        f"across {summary.transaction_count} records."
    )


def export_transactions_csv(
    session: Session,
    profile_id: str = "farmer",
    entity_label: str = "Crop",
) -> str:
    pid = (profile_id or "farmer").strip().lower()
    transactions = session.exec(
        select(Transaction)
        .where(Transaction.profile_id == pid)
        .order_by(Transaction.created_at.desc())
    ).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        ["ID", "Date (UTC)", "Mode", "Type", entity_label, "Category", "Amount (INR)", "Description"]
    )
    for tx in transactions:
        writer.writerow(
            [
                tx.id,
                tx.created_at.strftime("%Y-%m-%d %H:%M"),
                tx.profile_id,
                tx.tx_type,
                tx.crop,
                tx.category,
                tx.amount,
                tx.description,
            ]
        )
    return output.getvalue()
