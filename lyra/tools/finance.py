"""Personal finances from data/transactions.csv (date,description,category,amount).

Negative amounts are spending, positive amounts are income. Export from your bank
app as CSV and drop it in, or let Lyra log expenses for you by voice.
"""
import csv
from collections import defaultdict
from datetime import date

from .. import config
from ..config import DATA_DIR

CSV_PATH = DATA_DIR / "transactions.csv"
FIELDS = ["date", "description", "category", "amount"]


def _rows() -> list[dict]:
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open(newline="", encoding="utf-8") as f:
        rows = []
        for r in csv.DictReader(f):
            try:
                r["amount"] = float(r["amount"])
                rows.append(r)
            except (KeyError, ValueError):
                continue
        return rows


def add_transaction(description: str, amount: float, category: str = "other", on: str = "") -> str:
    new = not CSV_PATH.exists()
    with CSV_PATH.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow({"date": on or date.today().isoformat(), "description": description,
                    "category": category, "amount": amount})
    return f"Logged {config.CURRENCY}{abs(amount):,.2f} ({'income' if amount > 0 else 'expense'}) for {description}."


def summary(month: str = "") -> dict:
    month = month or date.today().strftime("%Y-%m")
    rows = [r for r in _rows() if r["date"].startswith(month)]
    spent = -sum(r["amount"] for r in rows if r["amount"] < 0)
    income = sum(r["amount"] for r in rows if r["amount"] > 0)
    by_cat: dict[str, float] = defaultdict(float)
    for r in rows:
        if r["amount"] < 0:
            by_cat[r["category"] or "other"] += -r["amount"]
    out = {
        "configured": CSV_PATH.exists(),
        "month": month,
        "currency": config.CURRENCY,
        "spent": round(spent, 2),
        "income": round(income, 2),
        "net": round(income - spent, 2),
        "by_category": dict(sorted(((k, round(v, 2)) for k, v in by_cat.items()), key=lambda kv: -kv[1])),
        "recent": sorted(rows, key=lambda r: r["date"], reverse=True)[:6],
    }
    if config.MONTHLY_BUDGET:
        out["budget"] = config.MONTHLY_BUDGET
        out["budget_used_pct"] = round(100 * spent / config.MONTHLY_BUDGET, 1)
    return out
