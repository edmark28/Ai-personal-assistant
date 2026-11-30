"""TikTok Shop affiliate tracker: your product catalog, commission earnings and link health.

Products live in data/affiliate_products.json, earnings in data/affiliate_earnings.json.
Earnings come from two places:
  - by voice: "Lyra, I earned 340 commission from the dash cam"
  - from TikTok's export: in TikTok Shop's affiliate centre, export your orders/commission report as CSV
    and drop it in data/tiktok_affiliate/ (or upload it in the HUD's Creator Studio). Re-importing the
    same file never double-counts.
TikTok doesn't offer creators a public affiliate-earnings API, so the CSV export is the reliable route.
"""
import csv
import hashlib
import io
import re
import time
import uuid
from collections import defaultdict
from datetime import date, datetime

import requests

from .. import config, store

NICHES = ("gadgets", "car accessories", "men's skincare")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")
# Text on a product page that usually means the product is gone. Kept conservative to avoid false alarms.
GONE_MARKERS = ("product is unavailable", "product not available", "no longer available", "product not found",
                "this product has been removed", "item is no longer available", "page not found",
                "currently unavailable")


# --- Products -------------------------------------------------------------------
def _products() -> list[dict]:
    return store.load("affiliate_products", [])


def _save_products(items: list[dict]) -> None:
    store.save("affiliate_products", items)


def normalize_niche(niche: str) -> str:
    n = (niche or "").strip().lower()
    if not n:
        return ""
    words = set(re.findall(r"[a-z]+", n))
    starts = lambda *prefixes: any(w.startswith(prefixes) for w in words)  # noqa: E731
    # Skincare first: "skincare" contains "car", so check it before car accessories.
    if starts("skin", "groom", "face", "beard", "serum", "cosmetic", "moistur"):
        return "men's skincare"
    if words & {"car", "cars"} or starts("auto", "vehicle", "moto", "dashcam"):
        return "car accessories"
    if starts("gadget", "tech", "phone", "electronic", "audio", "earbud"):
        return "gadgets"
    return n


def find_product(ref: str) -> dict | None:
    """Look a product up by id, exact name, or part of its name."""
    ref = (ref or "").strip().lower()
    if not ref:
        return None
    items = _products()
    for p in items:
        if p["id"] == ref or p["name"].lower() == ref:
            return p
    hits = [p for p in items if ref in p["name"].lower()]
    if not hits:  # every word of the reference appears in the name ("dash cam" vs "Dashcam 4K Pro")
        words = [w for w in re.split(r"\W+", ref) if w]
        hits = [p for p in items if words and all(w in p["name"].lower().replace(" ", "") for w in words)]
    hits.sort(key=lambda p: (not p.get("active", True), len(p["name"])))
    return hits[0] if hits else None


def add_product(name: str, link: str = "", niche: str = "", price: float = 0, commission_rate: float = 0,
                notes: str = "") -> dict:
    items = _products()
    product = {
        "id": uuid.uuid4().hex[:6], "name": name.strip(), "link": link.strip(),
        "niche": normalize_niche(niche), "price": float(price or 0),
        "commission_rate": float(commission_rate or 0), "notes": notes.strip(), "active": True,
        "added": date.today().isoformat(), "link_status": "unchecked" if link else "no link", "link_checked": "",
    }
    _save_products(items + [product])
    return product


def update_product(product: str, name: str = "", link: str = "", niche: str = "", price: float | None = None,
                   commission_rate: float | None = None, notes: str = "", active: bool | None = None) -> dict | str:
    items = _products()
    target = find_product(product)
    if not target:
        return f"No product matching '{product}'."
    for p in items:
        if p["id"] != target["id"]:
            continue
        if name:
            p["name"] = name.strip()
        if link:
            p["link"], p["link_status"], p["link_checked"] = link.strip(), "unchecked", ""
        if niche:
            p["niche"] = normalize_niche(niche)
        if price is not None:
            p["price"] = float(price)
        if commission_rate is not None:
            p["commission_rate"] = float(commission_rate)
        if notes:
            p["notes"] = notes.strip()
        if active is not None:
            p["active"] = bool(active)
        _save_products(items)
        return p
    return f"No product matching '{product}'."


def list_products(niche: str = "", include_inactive: bool = False) -> list[dict]:
    totals = _earnings_by_product()
    niche = normalize_niche(niche)
    out = []
    for p in _products():
        if (not include_inactive and not p.get("active", True)) or (niche and p.get("niche") != niche):
            continue
        t = totals.get(p["id"], {})
        out.append({**p, "earned_total": round(t.get("commission", 0), 2), "orders_total": t.get("orders", 0)})
    return sorted(out, key=lambda p: (-p["earned_total"], p["name"].lower()))


# --- Earnings ---------------------------------------------------------------------
def _earnings() -> list[dict]:
    return store.load("affiliate_earnings", [])


def _earnings_by_product() -> dict:
    totals: dict = defaultdict(lambda: {"commission": 0.0, "orders": 0})
    for e in _earnings():
        if e.get("product_id"):
            totals[e["product_id"]]["commission"] += e["commission"]
            totals[e["product_id"]]["orders"] += e.get("orders", 0)
    return totals


def _sync_finance(on: str, amount: float, description: str) -> None:
    if config.AFFILIATE_TO_FINANCE and amount:
        from . import finance
        finance.add_transaction(description, round(amount, 2), "affiliate", on)


def log_earning(commission: float, product: str = "", orders: int = 1, gmv: float = 0, on: str = "",
                source: str = "") -> str:
    """Record commission earned (from a sale, a payout, a live...)."""
    p = find_product(product) if product else None
    entry = {
        "id": uuid.uuid4().hex[:8], "date": on or date.today().isoformat(),
        "product_id": p["id"] if p else "", "product": p["name"] if p else product.strip(),
        "orders": int(orders or 0), "gmv": float(gmv or 0), "commission": float(commission),
        "source": source or "manual", "key": "",
    }
    store.save("affiliate_earnings", _earnings() + [entry])
    _sync_finance(entry["date"], entry["commission"],
                  f"TikTok affiliate: {entry['product'] or 'commission'}")
    what = f" for {entry['product']}" if entry["product"] else ""
    unmatched = " (I don't have that product in your catalog yet, want me to add it?)" if product and not p else ""
    return f"Logged {config.CURRENCY}{commission:,.2f} commission{what}.{unmatched}"


def _num(value) -> float:
    s = str(value or "").strip()
    neg = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = re.sub(r"[^\d.,]", "", s)
    if "," in s and "." in s:
        s = s.replace(",", "")
    elif "," in s:  # "1,234" (thousands) vs "12,50" (decimal comma)
        s = s.replace(",", "." if re.search(r",\d{1,2}$", s) else "")
    try:
        return -float(s) if neg else float(s)
    except ValueError:
        return 0.0


def _date(value) -> str:
    s = str(value or "").strip()
    if not s:
        return ""
    day_part = s.replace("T", " ").split(" ")[0]
    for candidate, fmts in ((s, ("%b %d, %Y", "%d %b %Y", "%B %d, %Y")),
                            (day_part, ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y"))):
        for fmt in fmts:
            try:
                return datetime.strptime(candidate, fmt).date().isoformat()
            except ValueError:
                continue
    if s.isdigit() and len(s) >= 10:  # unix timestamp (seconds or ms)
        return date.fromtimestamp(int(s[:10])).isoformat()
    m = re.search(r"\d{4}-\d{2}-\d{2}", s)
    return m.group(0) if m else ""


# Column names seen in TikTok Shop affiliate exports, most preferred first.
COLUMNS = {
    "commission": ("actual commission", "settled commission", "commission paid", "total commission",
                   "estimated commission", "est. commission", "commission amount", "commission", "earnings"),
    "product": ("product name", "product title", "item name", "product", "sku name"),
    "product_id": ("product id", "item id"),
    "order_id": ("order id", "sub order id", "order number"),
    "date": ("order created time", "order create time", "created time", "time created", "order date",
             "order time", "settlement time", "paid time", "date"),
    "gmv": ("gmv", "payment amount", "order amount", "price", "sales amount", "amount"),
    "orders": ("quantity", "items sold", "orders", "qty"),
    "video_id": ("content id", "video id", "content source id"),
}


def _pick(header: list[str], field: str) -> str | None:
    norm = {h: re.sub(r"\s+", " ", re.sub(r"[_\-()]", " ", h.lower())).strip() for h in header}
    for want in COLUMNS[field]:
        for h, n in norm.items():
            if n == want:
                return h
    for want in COLUMNS[field]:
        for h, n in norm.items():
            if want in n and not (field == "commission" and "rate" in n) and not (field == "gmv" and "commission" in n):
                return h
    return None


def import_csv_text(text: str, filename: str = "upload.csv") -> dict:
    """Import a TikTok Shop affiliate CSV export. Safe to run on the same file again."""
    text = text.lstrip("﻿")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    header = reader.fieldnames or []
    cols = {f: _pick(header, f) for f in COLUMNS}
    if not cols["commission"]:
        return {"ok": False, "file": filename,
                "error": f"Couldn't find a commission column. Columns in the file: {', '.join(header)}"}

    existing = _earnings()
    seen = {e["key"] for e in existing if e.get("key")}
    new, skipped, unmatched = [], 0, set()
    for row in reader:
        commission = _num(row.get(cols["commission"]))
        name = (row.get(cols["product"]) or "").strip() if cols["product"] else ""
        if not commission and not name:
            continue
        order_id = (row.get(cols["order_id"]) or "").strip() if cols["order_id"] else ""
        raw_key = f"{order_id}|{name}" if order_id else "|".join(f"{k}={v}" for k, v in sorted(row.items()))
        key = hashlib.sha1(raw_key.encode("utf-8")).hexdigest()[:16]
        if key in seen:
            skipped += 1
            continue
        seen.add(key)
        p = find_product(name) if name else None
        if name and not p:
            unmatched.add(name)
        video_id = re.sub(r"\D", "", row.get(cols["video_id"]) or "") if cols["video_id"] else ""
        new.append({
            "id": uuid.uuid4().hex[:8], "date": _date(row.get(cols["date"])) if cols["date"] else "",
            "video_id": video_id,
            "product_id": p["id"] if p else "", "product": p["name"] if p else name,
            "orders": int(_num(row.get(cols["orders"]))) if cols["orders"] else 1,
            "gmv": _num(row.get(cols["gmv"])) if cols["gmv"] else 0.0, "commission": commission,
            "source": f"import:{filename}", "key": key,
        })
    for e in new:
        e["date"] = e["date"] or date.today().isoformat()
    store.save("affiliate_earnings", existing + new)

    # One finance income line per day keeps transactions.csv readable.
    per_day: dict = defaultdict(lambda: [0.0, 0])
    for e in new:
        per_day[e["date"]][0] += e["commission"]
        per_day[e["date"]][1] += max(e["orders"], 1)
    for day, (amount, n) in sorted(per_day.items()):
        _sync_finance(day, amount, f"TikTok affiliate commission ({n} order{'s' if n != 1 else ''})")

    return {"ok": True, "file": filename, "imported": len(new), "skipped_duplicates": skipped,
            "commission": round(sum(e["commission"] for e in new), 2), "currency": config.CURRENCY,
            "unmatched_products": sorted(unmatched)[:15],
            "columns_used": {k: v for k, v in cols.items() if v}}


def import_folder() -> dict:
    """Import every CSV in data/tiktok_affiliate/ (already-imported rows are skipped)."""
    folder = store.DATA_DIR / "tiktok_affiliate"
    folder.mkdir(exist_ok=True)
    files = sorted(folder.glob("*.csv"))
    if not files:
        return {"ok": False, "error": f"No CSV files in {folder}. Export your affiliate orders from "
                                      "TikTok Shop and save the CSV there."}
    results = [import_csv_text(f.read_text(encoding="utf-8-sig", errors="replace"), f.name) for f in files]
    return {"ok": all(r["ok"] for r in results), "files": results,
            "imported": sum(r.get("imported", 0) for r in results),
            "commission": round(sum(r.get("commission", 0) for r in results), 2)}


def earnings_between(start: str, end: str) -> list[dict]:
    """Earnings rows dated start <= date < end (YYYY-MM-DD)."""
    return [e for e in _earnings() if start <= e["date"] < end]


def summary(month: str = "") -> dict:
    month = month or date.today().strftime("%Y-%m")
    y, m = map(int, month.split("-"))
    prev = f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
    rows = [e for e in _earnings() if e["date"].startswith(month)]
    prev_total = sum(e["commission"] for e in _earnings() if e["date"].startswith(prev))
    total = sum(e["commission"] for e in rows)
    products = {p["id"]: p for p in _products()}

    by_product: dict = defaultdict(lambda: {"commission": 0.0, "orders": 0, "gmv": 0.0})
    by_niche: dict = defaultdict(float)
    by_day: dict = defaultdict(float)
    for e in rows:
        name = e["product"] or "(unassigned)"
        by_product[name]["commission"] += e["commission"]
        by_product[name]["orders"] += e.get("orders", 0)
        by_product[name]["gmv"] += e.get("gmv", 0)
        niche = products.get(e.get("product_id"), {}).get("niche") or "other"
        by_niche[niche] += e["commission"]
        by_day[e["date"]] += e["commission"]

    top = sorted(by_product.items(), key=lambda kv: -kv[1]["commission"])
    link_issues = [{"name": p["name"], "status": p["link_status"]} for p in products.values()
                   if p.get("active", True) and p.get("link_status") in ("broken", "maybe unavailable")]
    return {
        "configured": bool(products) or bool(rows),
        "month": month, "currency": config.CURRENCY,
        "commission": round(total, 2),
        "orders": sum(e.get("orders", 0) for e in rows),
        "gmv": round(sum(e.get("gmv", 0) for e in rows), 2),
        "previous_month_commission": round(prev_total, 2),
        "change_pct": round(100 * (total - prev_total) / prev_total, 1) if prev_total else None,
        "top_products": [{"product": k, **{kk: round(vv, 2) for kk, vv in v.items()}} for k, v in top[:6]],
        "by_niche": {k: round(v, 2) for k, v in sorted(by_niche.items(), key=lambda kv: -kv[1])},
        "best_day": max(by_day.items(), key=lambda kv: kv[1])[0] if by_day else None,
        "active_products": sum(1 for p in products.values() if p.get("active", True)),
        "link_issues": link_issues,
    }


# --- Link health ------------------------------------------------------------------
def _check_one(url: str) -> tuple[str, str]:
    """Returns (status, detail). status: ok | broken | maybe unavailable | unknown."""
    try:
        r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"},
                         timeout=15, allow_redirects=True)
    except requests.RequestException as e:
        return "unknown", f"couldn't connect ({type(e).__name__})"
    if r.status_code in (404, 410):
        return "broken", f"page returns {r.status_code}"
    if r.status_code >= 400:
        # TikTok often blocks automated visitors (403/429); that says nothing about the product.
        return "unknown", f"site answered {r.status_code}"
    body = r.text[:400_000].lower()
    for marker in GONE_MARKERS:
        if marker in body:
            return "maybe unavailable", f'page says "{marker}"'
    return "ok", f"page loads ({r.status_code})"


def check_links(product: str = "") -> dict:
    """Visit each active product's affiliate link and record whether it still works."""
    items = _products()
    target = find_product(product) if product else None
    if product and not target:
        return {"error": f"No product matching '{product}'."}
    results, newly_bad = [], []
    for p in items:
        if not p.get("link") or not p.get("active", True) or (target and p["id"] != target["id"]):
            continue
        status, detail = _check_one(p["link"])
        if status in ("broken", "maybe unavailable") and p.get("link_status") not in ("broken", "maybe unavailable"):
            newly_bad.append(p["name"])
        p["link_status"], p["link_detail"], p["link_checked"] = status, detail, time.strftime("%Y-%m-%d %H:%M")
        results.append({"name": p["name"], "status": status, "detail": detail})
    _save_products(items)
    counts: dict = defaultdict(int)
    for r in results:
        counts[r["status"]] += 1
    return {"checked": len(results), "counts": dict(counts), "newly_broken": newly_bad, "results": results}
