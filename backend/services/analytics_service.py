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


def compute_dashboard_summary(session: Session) -> DashboardSummary:
    transactions = session.exec(select(Transaction)).all()

    total_sales = 0.0
    total_expenses = 0.0
    total_losses = 0.0
    expense_by_category: Dict[str, float] = defaultdict(float)
    crop_stats: Dict[str, Dict[str, float]] = defaultdict(
        lambda: {"sales": 0.0, "expenses": 0.0, "losses": 0.0}
    )

    for tx in transactions:
        if tx.tx_type == "sale":
            total_sales += tx.amount
            crop_stats[tx.crop]["sales"] += tx.amount
        elif tx.tx_type == "expense":
            total_expenses += tx.amount
            expense_by_category[tx.category] += tx.amount
            crop_stats[tx.crop]["expenses"] += tx.amount
        elif tx.tx_type == "loss":
            total_losses += tx.amount
            crop_stats[tx.crop]["losses"] += tx.amount

    crop_breakdown: List[CropSummary] = []
    for crop_name, stats in sorted(crop_stats.items()):
        # Strict financial rule: crop losses are tracked separately, not subtracted from net result
        net = stats["sales"] - stats["expenses"]
        crop_breakdown.append(
            CropSummary(
                crop=crop_name,
                sales=round(stats["sales"], 2),
                expenses=round(stats["expenses"], 2),
                losses=round(stats["losses"], 2),
                net_profit=round(net, 2),
            )
        )

    # Strict financial rule: estimated net result = total_sales - total_expenses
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
        f"Sales: ₹{summary.total_sales:,.0f}, "
        f"Expenses: ₹{summary.total_expenses:,.0f}, "
        f"Reported Losses (separate): ₹{summary.total_losses:,.0f}, "
        f"Estimated Net Result: ₹{summary.net_profit:,.0f} "
        f"across {summary.transaction_count} records."
    )


def export_transactions_csv(session: Session) -> str:
    transactions = session.exec(
        select(Transaction).order_by(Transaction.created_at.desc())
    ).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        ["ID", "Date (UTC)", "Type", "Crop", "Category", "Amount (INR)", "Description"]
    )
    for tx in transactions:
        writer.writerow(
            [
                tx.id,
                tx.created_at.strftime("%Y-%m-%d %H:%M"),
                tx.tx_type,
                tx.crop,
                tx.category,
                tx.amount,
                tx.description,
            ]
        )
    return output.getvalue()
