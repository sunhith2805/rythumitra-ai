from collections import defaultdict
import csv
import io
from typing import Any, Dict, List, Optional
from sqlmodel import Session, select
from backend.models import Transaction
from backend.schemas import CropSummary, DashboardSummary

# Non-essential / low-priority spending keywords -> useful farming alternative
UNNECESSARY_KEYWORDS = {
    "alcohol": "quality certified seeds or organic compost",
    "beer": "quality certified seeds or organic compost",
    "wine": "quality certified seeds or organic compost",
    "liquor": "quality certified seeds or organic compost",
    "party": "drip irrigation pipes or soil testing",
    "cigarette": "neem oil or bio-pesticide",
    "tobacco": "neem oil or bio-pesticide",
    "gutka": "neem oil or bio-pesticide",
    "beedi": "neem oil or bio-pesticide",
    "lottery": "vermicompost or crop insurance",
    "betting": "vermicompost or crop insurance",
    "snacks": "micronutrient spray or organic manure",
    "junk": "micronutrient spray or organic manure",
    "soft drink": "drip irrigation connectors or mulch sheet",
    "cold drink": "drip irrigation connectors or mulch sheet",
    "movie": "soil testing kit or quality seeds",
    "cinema": "soil testing kit or quality seeds",
    "recharge": "soil moisture meter or sprayer nozzle",
    "decoration": "protective fencing or shade net",
    "luxury": "solar insect trap or drip irrigation kit",
    "fancy": "solar insect trap or drip irrigation kit",
    "shopping": "bio-fertilizer or high-yield seeds",
    "clothes": "safety gloves and sprayer mask",
    "extra spray": "neem oil or yellow sticky traps",
    "duplicate": "soil testing kit or organic compost",
    "unnecessary": "soil testing kit or organic compost",
    "tea": "organic bio-fertilizer or seed treatment",
    "coffee": "organic bio-fertilizer or seed treatment",
}

CATEGORY_ALTERNATIVES = {
    "Fertilizer": "soil testing kit or vermicompost (to avoid overusing chemical fertilizer)",
    "Pesticide": "neem oil, pheromone traps, or yellow sticky traps (safer & cheaper)",
    "Seeds": "seed treatment kit or organic manure to boost germination",
    "Labor": "time-saving hand tools, weeders, or sprayer nozzle upgrades",
    "Machinery": "drip irrigation connectors or mulch sheets to reduce repeat costs",
    "General": "certified seeds, organic compost, or a soil testing kit",
}


def analyze_expense_habits(
    transactions: List[Transaction],
    new_text: Optional[str] = None,
    new_category: Optional[str] = None,
    new_crop: Optional[str] = None,
    new_amount: Optional[float] = None,
) -> Dict[str, Any]:
    """Summarize total expenses, total item quantity, duplicate buys, unnecessary buys, and overspend warnings."""
    expenses = [tx for tx in transactions if tx.tx_type == "expense"]
    total_expenses = sum(tx.amount for tx in expenses)
    expense_count = len(expenses)

    by_category: Dict[str, List[Transaction]] = defaultdict(list)
    by_category_crop: Dict[tuple, List[Transaction]] = defaultdict(list)
    for tx in expenses:
        by_category[tx.category].append(tx)
        by_category_crop[(tx.category, tx.crop)].append(tx)

    category_totals = {
        cat: round(sum(t.amount for t in items), 2)
        for cat, items in sorted(by_category.items(), key=lambda x: -sum(t.amount for t in x[1]))
    }

    unnecessary_items: List[Dict[str, Any]] = []
    for tx in expenses:
        haystack = f"{tx.description} {tx.raw_input} {tx.category}".lower()
        for kw, alt in UNNECESSARY_KEYWORDS.items():
            if kw in haystack:
                unnecessary_items.append({
                    "keyword": kw,
                    "amount": tx.amount,
                    "category": tx.category,
                    "description": tx.description or kw,
                    "alternative": alt,
                })
                break

    duplicate_groups: List[Dict[str, Any]] = []
    for (cat, crop), items in by_category_crop.items():
        if len(items) > 1:
            total_amt = sum(t.amount for t in items)
            duplicate_groups.append({
                "category": cat,
                "crop": crop,
                "count": len(items),
                "total": round(total_amt, 2),
                "alternative": CATEGORY_ALTERNATIVES.get(cat, "organic compost or soil testing kit"),
            })

    overspent_category = None
    if expense_count >= 2 and total_expenses > 0:
        top_cat, top_amt = max(category_totals.items(), key=lambda x: x[1])
        share = (top_amt / total_expenses) * 100
        if share >= 40:
            overspent_category = {
                "category": top_cat,
                "amount": top_amt,
                "share": round(share, 1),
                "alternative": CATEGORY_ALTERNATIVES.get(top_cat, "soil testing kit or organic manure"),
            }

    # Immediate check for a newly spoken/typed item
    new_item_warning = None
    if new_text:
        lower = new_text.lower()
        for kw, alt in UNNECESSARY_KEYWORDS.items():
            if kw in lower:
                new_item_warning = {
                    "type": "unnecessary",
                    "item": kw,
                    "amount": new_amount,
                    "alternative": alt,
                }
                break
        if not new_item_warning and new_category and new_category != "General":
            existing_same = by_category_crop.get((new_category, new_crop or "General"), [])
            if existing_same:
                prev_total = sum(t.amount for t in existing_same)
                new_item_warning = {
                    "type": "duplicate",
                    "category": new_category,
                    "crop": new_crop or "General",
                    "prev_count": len(existing_same),
                    "prev_total": round(prev_total, 2),
                    "alternative": CATEGORY_ALTERNATIVES.get(new_category, "organic compost or soil testing kit"),
                }

    return {
        "total_expenses": round(total_expenses, 2),
        "expense_count": expense_count,
        "category_totals": category_totals,
        "unnecessary_items": unnecessary_items,
        "duplicate_groups": duplicate_groups,
        "overspent_category": overspent_category,
        "new_item_warning": new_item_warning,
    }


def format_expense_audit_text(audit: Dict[str, Any], language: str = "english") -> str:
    """Build a clear, spoken-friendly summary of total expenses, item count, and smart advice."""
    total_exp = audit["total_expenses"]
    count = audit["expense_count"]
    cat_totals = audit["category_totals"]
    unnecessary = audit["unnecessary_items"]
    duplicates = audit["duplicate_groups"]
    overspent = audit["overspent_category"]

    if language == "telugu":
        parts = [f"మీ మొత్తం ఖర్చు ₹{total_exp:,.0f}, మొత్తం {count} వస్తువులు/ఖర్చులు నమోదయ్యాయి."]
        if unnecessary:
            item = unnecessary[0]
            parts.append(
                f"హెచ్చరిక: '{item['description']}' (₹{item['amount']:,.0f}) వ్యవసాయానికి అవసరం లేని ఖర్చు. "
                f"బదులుగా {item['alternative']} కొనడం మంచిది."
            )
        elif duplicates:
            dup = duplicates[0]
            parts.append(
                f"గమనిక: {dup['crop']} కోసం {dup['category']} ఇప్పటికే {dup['count']} సార్లు (₹{dup['total']:,.0f}) కొన్నారు. "
                f"బదులుగా {dup['alternative']} పై ఖర్చు చేయండి."
            )
        elif overspent:
            parts.append(
                f"మీరు {overspent['category']} పై ఎక్కువగా ₹{overspent['amount']:,.0f} ({overspent['share']}%) ఖర్చు చేశారు. "
                f"బదులుగా {overspent['alternative']} వాడటం ఉపయోగకరం."
            )
        return " ".join(parts)

    if language == "tenglish":
        parts = [f"Mee total expenses ₹{total_exp:,.0f}, total {count} items/entries konnaru."]
        if cat_totals:
            top_list = ", ".join(f"{k}: ₹{v:,.0f}" for k, v in list(cat_totals.items())[:3])
            parts.append(f"Top categories: {top_list}.")
        if unnecessary:
            item = unnecessary[0]
            parts.append(
                f"Alert: '{item['description']}' (₹{item['amount']:,.0f}) mee farm ki unnecessary expense. "
                f"Deeni badulu {item['alternative']} konadam useful."
            )
        elif duplicates:
            dup = duplicates[0]
            parts.append(
                f"Alert: Meeru {dup['crop']} kosam already {dup['category']} ni {dup['count']} times (₹{dup['total']:,.0f}) konnaru. "
                f"Deeni badulu {dup['alternative']} konandi."
            )
        elif overspent:
            parts.append(
                f"Meeru {overspent['category']} paina ekkuva ₹{overspent['amount']:,.0f} ({overspent['share']}%) kharchu chesaru. "
                f"Deeni badulu {overspent['alternative']} tisukovadam better."
            )
        return " ".join(parts)

    parts = [f"Your total expenses are ₹{total_exp:,.0f} across {count} recorded items."]
    if cat_totals:
        top_list = ", ".join(f"{k}: ₹{v:,.0f}" for k, v in list(cat_totals.items())[:3])
        parts.append(f"Top spending: {top_list}.")
    if unnecessary:
        item = unnecessary[0]
        parts.append(
            f"Warning: '{item['description']}' (₹{item['amount']:,.0f}) is unnecessary for farming. "
            f"Instead of this, buy {item['alternative']}."
        )
    elif duplicates:
        dup = duplicates[0]
        parts.append(
            f"Warning: You spent more on {dup['category']} for {dup['crop']}, which you already bought ({dup['count']} times, ₹{dup['total']:,.0f}). "
            f"Instead, buy {dup['alternative']}."
        )
    elif overspent:
        parts.append(
            f"You spent the most on {overspent['category']} (₹{overspent['amount']:,.0f}, {overspent['share']}% of total). "
            f"Instead, consider buying {overspent['alternative']}."
        )
    return " ".join(parts)


def format_new_item_warning(warning: Optional[Dict[str, Any]], language: str = "english") -> str:
    if not warning:
        return ""
    alt = warning["alternative"]
    if warning["type"] == "unnecessary":
        item = warning["item"]
        if language == "telugu":
            return f" హెచ్చరిక: '{item}' వ్యవసాయానికి అవసరం లేని ఖర్చు. దీనికి బదులు {alt} కొనండి."
        if language == "tenglish":
            return f" Alert: '{item}' mee farm ki unnecessary expense. Deeni badulu {alt} konandi."
        return f" Warning: '{item}' is unnecessary for farming. Instead of this, buy {alt}."
    if warning["type"] == "duplicate":
        cat = warning["category"]
        crop = warning["crop"]
        cnt = warning["prev_count"]
        prev_total = warning["prev_total"]
        if language == "telugu":
            return (
                f" గమనిక: {crop} కోసం {cat} మీరు ఇప్పటికే {cnt} సార్లు (₹{prev_total:,.0f}) కొన్నారు. "
                f"మళ్ళీ ఎక్కువ ఖర్చు చేయకుండా {alt} కొనడం మంచిది."
            )
        if language == "tenglish":
            return (
                f" Alert: {crop} kosam {cat} meeru already {cnt} times (₹{prev_total:,.0f}) konnaru. "
                f"Ekkuva kharchu cheyakunda {alt} konadam useful."
            )
        return (
            f" Warning: You already bought {cat} for {crop} ({cnt} time(s), ₹{prev_total:,.0f}). "
            f"Instead of spending more on what you already have, buy {alt}."
        )
    return ""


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
        net = stats["sales"] - stats["expenses"] - stats["losses"]
        crop_breakdown.append(
            CropSummary(
                crop=crop_name,
                sales=round(stats["sales"], 2),
                expenses=round(stats["expenses"], 2),
                losses=round(stats["losses"], 2),
                net_profit=round(net, 2),
            )
        )

    net_profit = total_sales - total_expenses - total_losses

    return DashboardSummary(
        total_sales=round(total_sales, 2),
        total_expenses=round(total_expenses, 2),
        total_losses=round(total_losses, 2),
        net_profit=round(net_profit, 2),
        transaction_count=len(transactions),
        expense_by_category={k: round(v, 2) for k, v in sorted(expense_by_category.items(), key=lambda x: -x[1])},
        crop_breakdown=crop_breakdown,
    )


def format_summary_for_ai(summary: DashboardSummary) -> str:
    return (
        f"Sales: ₹{summary.total_sales:,.0f}, "
        f"Expenses: ₹{summary.total_expenses:,.0f}, "
        f"Losses: ₹{summary.total_losses:,.0f}, "
        f"Net Profit/Loss: ₹{summary.net_profit:,.0f} "
        f"across {summary.transaction_count} records."
    )


def export_transactions_csv(session: Session) -> str:
    transactions = session.exec(select(Transaction).order_by(Transaction.created_at.desc())).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Date (UTC)", "Type", "Crop", "Category", "Amount (INR)", "Description"])
    for tx in transactions:
        writer.writerow([
            tx.id,
            tx.created_at.strftime("%Y-%m-%d %H:%M"),
            tx.tx_type,
            tx.crop,
            tx.category,
            tx.amount,
            tx.description,
        ])
    return output.getvalue()
