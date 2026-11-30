"""Weekly TikTok performance report: which hooks, products and niches actually worked.

The numbers are computed here, from three sources:
  - TikTok's API: views, likes, comments and shares for each video posted in the window
  - the content pipeline: which product and which hook each posted video used (matched by the TikTok link)
  - the affiliate tracker: commission and orders in the window. When TikTok's affiliate CSV has a content/video
    ID column, sales are credited to the exact video; otherwise they are counted per product.
Claude then reads the numbers and writes the takeaways and next week's ideas. It never changes the numbers.
"""
import time
from collections import defaultdict
from datetime import date, datetime, timedelta

from .. import config, store
from . import affiliate, content, social

STUCK_DAYS = 5


def _ts(day: date) -> int:
    return int(datetime.combine(day, datetime.min.time()).timestamp())


def _rate(part: float, whole: float) -> float:
    return round(100 * part / whole, 2) if whole else 0.0


def _pct_change(now: float, before: float) -> float | None:
    return round(100 * (now - before) / before, 1) if before else None


def _follower_change(start: date, end: date) -> int | None:
    hist = store.load("tiktok_history", {})
    if not hist:
        return None
    before = [v for d, v in sorted(hist.items()) if d < start.isoformat()]
    upto = [v for d, v in sorted(hist.items()) if d < end.isoformat()]
    if not upto:
        return None
    return upto[-1] - (before[-1] if before else list(sorted(hist.items()))[0][1])


def _video_rows(videos: list[dict], posted: list[dict], earnings: list[dict]) -> list[dict]:
    by_vid = {it["video_id"]: it for it in posted if it.get("video_id")}
    sales: dict = defaultdict(lambda: {"commission": 0.0, "orders": 0})
    for e in earnings:
        if e.get("video_id"):
            sales[e["video_id"]]["commission"] += e["commission"]
            sales[e["video_id"]]["orders"] += e.get("orders", 0)
    rows = []
    for v in videos:
        it = by_vid.get(v["id"], {})
        interactions = v["likes"] + v["comments"] + v["shares"]
        hook = it.get("hook_used") or (it.get("hooks") or [""])[0]
        rows.append({
            "video_id": v["id"], "title": v["title"], "url": v.get("url") or it.get("video_url", ""),
            "posted": v["created"], "views": v["views"], "likes": v["likes"], "comments": v["comments"],
            "shares": v["shares"], "engagement_rate": _rate(interactions, v["views"]),
            "share_rate": _rate(v["shares"], v["views"]),
            "hook": hook or v["title"], "hook_source": "script" if hook else "caption",
            "content_id": it.get("id", ""), "product": it.get("product", ""), "niche": it.get("niche", ""),
            "commission": round(sales[v["id"]]["commission"], 2) if v["id"] in sales else None,
            "orders": sales[v["id"]]["orders"] if v["id"] in sales else None,
        })
    return sorted(rows, key=lambda r: -r["views"])


def _totals(rows: list[dict], earnings: list[dict]) -> dict:
    views = sum(r["views"] for r in rows)
    inter = sum(r["likes"] + r["comments"] + r["shares"] for r in rows)
    return {"videos": len(rows), "views": views, "avg_views": round(views / len(rows)) if rows else 0,
            "engagement_rate": _rate(inter, views), "shares": sum(r["shares"] for r in rows),
            "commission": round(sum(e["commission"] for e in earnings), 2),
            "orders": sum(e.get("orders", 0) for e in earnings),
            "gmv": round(sum(e.get("gmv", 0) for e in earnings), 2)}


def build(days: int = 7, end: date | None = None) -> dict:
    """All the numbers for the window [end - days, end). end defaults to today, so the window is the last
    `days` full days."""
    end = end or date.today()
    start, prev_start = end - timedelta(days=days), end - timedelta(days=2 * days)
    S, E, P = start.isoformat(), end.isoformat(), prev_start.isoformat()

    tiktok_on = social.configured()
    tiktok_error = ""
    videos: list[dict] = []
    if tiktok_on:
        try:
            videos = social.videos_since(_ts(prev_start))
        except Exception as e:  # report what we can without TikTok
            tiktok_error = str(e)[:200]
    posted = content.posted_items()
    earn_now, earn_prev = affiliate.earnings_between(S, E), affiliate.earnings_between(P, S)
    # Sales credited to a video count from the day it went up, even if they came later than this week.
    earn_since = affiliate.earnings_between(P, (end + timedelta(days=1)).isoformat())

    rows = _video_rows([v for v in videos if S <= v["created"] < E], posted, earn_since)
    prev_rows = _video_rows([v for v in videos if P <= v["created"] < S], posted, earn_since)
    if not videos:  # no TikTok stats: still list what was posted, from the pipeline
        rows = [{"video_id": it.get("video_id", ""), "title": it["idea"], "url": it.get("video_url", ""),
                 "posted": it.get("posted", ""), "views": 0, "likes": 0, "comments": 0, "shares": 0,
                 "engagement_rate": 0.0, "share_rate": 0.0, "hook": it.get("hook_used", ""),
                 "hook_source": "script", "content_id": it["id"], "product": it.get("product", ""),
                 "niche": it.get("niche", ""), "commission": None, "orders": None}
                for it in posted if S <= (it.get("posted") or "") < E]

    now, prev = _totals(rows, earn_now), _totals(prev_rows, earn_prev)
    for k in ("views", "avg_views", "commission", "orders", "videos"):
        now[f"{k}_change_pct"] = _pct_change(now[k], prev[k])

    # Products: sales in the window plus the views their videos got.
    products = {p["id"]: p for p in affiliate.list_products(include_inactive=True)}
    by_name = {p["name"]: p for p in products.values()}
    prod: dict = defaultdict(lambda: {"commission": 0.0, "orders": 0, "gmv": 0.0, "videos": 0, "views": 0})
    for e in earn_now:
        name = e["product"] or "(unassigned)"
        prod[name]["commission"] += e["commission"]
        prod[name]["orders"] += e.get("orders", 0)
        prod[name]["gmv"] += e.get("gmv", 0)
    for r in rows:
        if r["product"]:
            prod[r["product"]]["videos"] += 1
            prod[r["product"]]["views"] += r["views"]
    product_rows = []
    for name, d in prod.items():
        p = by_name.get(name, {})
        product_rows.append({
            "product": name, "niche": p.get("niche", ""), "commission_rate": p.get("commission_rate", 0),
            "commission": round(d["commission"], 2), "orders": d["orders"], "gmv": round(d["gmv"], 2),
            "videos": d["videos"], "views": d["views"],
            "commission_per_1k_views": round(1000 * d["commission"] / d["views"], 2) if d["views"] else None,
        })
    product_rows.sort(key=lambda r: (-r["commission"], -r["views"]))
    featured = {r["product"] for r in product_rows}
    idle = [p["name"] for p in products.values() if p.get("active", True) and p["name"] not in featured]

    niches: dict = defaultdict(lambda: {"videos": 0, "views": 0, "commission": 0.0})
    for r in rows:
        n = r["niche"] or "unlinked"
        niches[n]["videos"] += 1
        niches[n]["views"] += r["views"]
    for e in earn_now:
        n = products.get(e.get("product_id"), {}).get("niche") or "other"
        niches[n]["commission"] += e["commission"]
    niche_rows = sorted(({"niche": k, **{kk: round(vv, 2) if isinstance(vv, float) else vv for kk, vv in v.items()},
                          "avg_views": round(v["views"] / v["videos"]) if v["videos"] else 0}
                         for k, v in niches.items()), key=lambda r: (-r["commission"], -r["views"]))

    hook_rows = [{"hook": r["hook"], "source": r["hook_source"], "views": r["views"],
                  "engagement_rate": r["engagement_rate"], "share_rate": r["share_rate"],
                  "product": r["product"], "commission": r["commission"]} for r in rows if r["hook"]]

    cutoff = (datetime.now() - timedelta(days=STUCK_DAYS)).strftime("%Y-%m-%d %H:%M")
    pipe = content.pipeline()
    stuck = [{"id": it["id"], "idea": it["idea"], "stage": it["stage"]} for it in content._items()
             if it["stage"] in ("scripted", "filmed", "edited") and (it.get("updated") or it["created"]) < cutoff]
    unlinked_posts = [it["idea"] for it in posted if S <= (it.get("posted") or "") < E and not it.get("video_id")]

    notes = []
    if not tiktok_on:
        notes.append("TikTok isn't linked, so there are no view or engagement numbers. Run scripts/tiktok_auth.py.")
    if tiktok_error:
        notes.append(f"Couldn't reach TikTok: {tiktok_error}")
    if unlinked_posts:
        notes.append(f"{len(unlinked_posts)} posted video(s) have no TikTok link in the pipeline, so their hook and "
                     "product couldn't be matched to stats.")
    if earn_now and not any(e.get("video_id") for e in earn_now):
        notes.append("Sales aren't credited to individual videos because the imported affiliate CSV has no content "
                     "ID column; they're counted per product.")
    if 0 < len(rows) < 3:
        notes.append("Only a few videos this week, so treat hook comparisons as hints, not proof.")

    return {
        "period": {"start": S, "end": (end - timedelta(days=1)).isoformat(), "days": days},
        "currency": config.CURRENCY, "tiktok_linked": tiktok_on,
        "totals": now, "previous": prev, "follower_change": _follower_change(start, end),
        "videos": rows[:25], "hooks": hook_rows[:25], "products": product_rows[:15], "idle_products": idle[:10],
        "niches": niche_rows,
        "pipeline": {"counts": pipe["counts"], "stuck": stuck[:10]},
        "notes": notes,
    }


def generate(days: int = 7) -> dict:
    """Build the numbers, ask Claude for the takeaways, and save the report."""
    data = build(days)
    insights, error = None, ""
    has_data = data["videos"] or data["totals"]["commission"] or data["products"]
    if has_data:
        try:
            from ..brain import brain  # imported here: brain imports the tool registry
            insights = brain.weekly_insights(data)
        except Exception as e:
            error = f"Couldn't write the takeaways: {str(e)[:200]}"
    else:
        error = "No videos or sales in this period yet, so there's nothing to analyse."
    report = {"data": data, "insights": insights, "error": error, "ts": time.time(),
              "generated": time.strftime("%Y-%m-%d %H:%M")}
    store.save("weekly_report", report)
    return report


def latest() -> dict | None:
    return store.load("weekly_report", None)


def weekly_report(refresh: bool = False, days: int = 7) -> dict:
    """The saved weekly report, or a fresh one when asked or when the saved one is over a week old."""
    rep = latest()
    if refresh or not rep or time.time() - rep.get("ts", 0) > 7 * 86400 or rep["data"]["period"]["days"] != days:
        rep = generate(days)
    return rep
