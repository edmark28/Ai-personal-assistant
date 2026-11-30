"""TikTok content pipeline: idea -> script -> filmed -> edited -> posted.

Each video lives in data/content.json. Lyra writes the hooks, script, shot list, caption, hashtags and
disclosure for a video (with the affiliate product's details), books filming and posting time on your
Google Calendar (or adds to-dos if the calendar isn't linked), and tracks where every video stands.
"""
import re
import time
import uuid
from datetime import datetime, timedelta

from .. import config, store
from . import affiliate, gcal, tasks

STAGES = ("idea", "scripted", "filmed", "edited", "posted")

NICHE_GUIDE = {
    "gadgets": (
        "Show the gadget doing its job in the first two seconds. Lead with the problem it solves or a "
        "surprising feature, then show real-world use, not a spec sheet. Compare with what it replaces or a "
        "pricier alternative. Mention honest limits (battery life, compatibility) since that builds trust."),
    "car accessories": (
        "Show the before and after, or the install in a few quick cuts, and say which cars it fits. "
        "Safety: never script filming or using a phone while driving. Shots of the product in use while "
        "driving must be filmed by a passenger or with a fixed mount, and the product must not block the "
        "driver's view, airbags or controls. Don't promise it is legal everywhere (dash cams, tints, lights "
        "differ by place)."),
    "men's skincare": (
        "Speak to guys who think skincare is complicated: simple routine, how it feels, texture close-ups, "
        "how you use it. No medical claims: never say it cures, treats or heals acne, eczema or any "
        "condition, and never promise results. Say results vary, suggest a patch test, and only show "
        "before/after that is real, unfiltered and under the same lighting. Don't claim FDA or other "
        "approvals unless the user said the product has them."),
}

GENERAL_RULES = """TikTok affiliate rules to follow:
- The viewer must know this is affiliate content. Put a short, plain disclosure in the caption (for \
example "#ad" or "I earn a commission from this link") and remind the creator to tick TikTok's content \
disclosure / commercial content toggle when posting.
- Never invent prices, discounts, stock levels, ratings, sales numbers or reviews. If a price is given use \
it; otherwise say "check the price in the basket". No fake urgency ("only 2 left!") unless the user said so.
- Don't claim the creator bought it, has used it for weeks, or got results unless the user said so.
- The call to action points to the product link / yellow basket on the video.
- No copyrighted music suggestions; suggest "a trending sound from TikTok's commercial music library"."""


def _items() -> list[dict]:
    return store.load("content", [])


def _save(items: list[dict]) -> None:
    store.save("content", items)


def find_item(ref: str) -> dict | None:
    ref = (ref or "").strip().lower()
    items = _items()
    for it in items:
        if it["id"] == ref:
            return it
    hits = [it for it in items if ref and ref in it["idea"].lower()]
    if not hits:
        hits = [it for it in items if ref and ref in (it.get("product") or "").lower()]
    hits.sort(key=lambda it: (it["stage"] == "posted", -it["created_ts"]))
    return hits[0] if hits else None


def _update(item_id: str, **fields) -> dict:
    items = _items()
    for it in items:
        if it["id"] == item_id:
            it.update(fields, updated=time.strftime("%Y-%m-%d %H:%M"))
            _save(items)
            return it
    raise KeyError(item_id)


def new_idea(idea: str, product: str = "", niche: str = "", angle: str = "") -> dict:
    p = affiliate.find_product(product) if product else None
    item = {
        "id": uuid.uuid4().hex[:6], "idea": idea.strip(), "angle": angle.strip(),
        "product_id": p["id"] if p else "", "product": p["name"] if p else product.strip(),
        "niche": affiliate.normalize_niche(niche) or (p or {}).get("niche", ""),
        "stage": "idea", "created": time.strftime("%Y-%m-%d %H:%M"), "created_ts": time.time(),
        "updated": "", "film_at": "", "post_at": "", "video_url": "", "posted": "",
        "hooks": [], "hook_used": "", "video_id": "", "script": "", "shots": [], "onscreen_text": [], "caption": "", "hashtags": [],
        "disclosure": "", "checklist": [], "calendar_ids": [], "task_ids": [],
    }
    _save(_items() + [item])
    out = {k: item[k] for k in ("id", "idea", "product", "niche", "stage")}
    if product and not p:
        out["note"] = f"'{product}' isn't in the affiliate catalog yet, so no link or commission is attached."
    return out


def write_script(item: str, length_sec: int = 30, style: str = "") -> dict | str:
    """Have Claude write hooks, script, shot list, caption, hashtags and disclosure for a video."""
    it = find_item(item)
    if not it:
        return f"No content item matching '{item}'."
    product = affiliate.find_product(it["product_id"]) if it["product_id"] else None
    niche = it["niche"] or (product or {}).get("niche", "")
    brief = {
        "idea": it["idea"], "angle": it.get("angle") or style, "length_seconds": length_sec,
        "niche": niche or "general", "language": config.CONTENT_LANGUAGE,
        "product": {k: product[k] for k in ("name", "price", "commission_rate", "notes")} if product
        else ({"name": it["product"]} if it["product"] else None),
        "currency": config.CURRENCY,
    }
    guide = NICHE_GUIDE.get(niche, "")
    from ..brain import brain  # imported here: brain imports the tool registry
    result = brain.write_content(brief, guide + "\n\n" + GENERAL_RULES)
    hooks = result.get("hooks") or []
    updated = _update(it["id"], **result, stage="scripted" if it["stage"] == "idea" else it["stage"],
                      length_sec=length_sec, hook_used=hooks[0] if hooks else "")
    return {k: updated[k] for k in ("id", "idea", "stage", "hooks", "script", "caption", "hashtags",
                                    "disclosure", "checklist")}


def _when(value: str) -> datetime:
    return gcal._parse(value)


def schedule(item: str, film_at: str = "", post_at: str = "", film_minutes: int = 60) -> dict | str:
    """Book filming / posting time. Uses Google Calendar when linked, otherwise adds to-dos."""
    it = find_item(item)
    if not it:
        return f"No content item matching '{item}'."
    if not film_at and not post_at:
        return "Tell me when to film and/or when to post."
    title = it["idea"] if len(it["idea"]) <= 60 else it["idea"][:57] + "..."
    product = f"\nProduct: {it['product']}" if it["product"] else ""
    details = f"Lyra content #{it['id']}{product}\n\nHooks:\n" + "\n".join(f"- {h}" for h in it["hooks"])
    if it["script"]:
        details += f"\n\nScript:\n{it['script']}"
    use_cal = gcal.configured()
    booked, cal_ids, task_ids, times = [], list(it["calendar_ids"]), list(it["task_ids"]), {}
    for kind, when, minutes in (("Film", film_at, film_minutes), ("Post", post_at, 15)):
        if not when:
            continue
        start = _when(when)
        times[kind] = start.strftime("%Y-%m-%dT%H:%M")
        if use_cal:
            ev = gcal.create_event(f"🎬 {kind}: {title}", start.isoformat(timespec="minutes"),
                                   duration_min=minutes, description=details)
            cal_ids.append(ev["id"])
            booked.append(f"{kind} on calendar {start:%a %b %d, %I:%M %p}")
        else:
            t = tasks.add_task(f"{kind} TikTok: {title}", start.strftime("%Y-%m-%d %H:%M"), "high")
            task_ids.append(t["id"])
            booked.append(f"{kind} to-do due {start:%a %b %d, %I:%M %p}")
    _update(it["id"], film_at=times.get("Film", it["film_at"]), post_at=times.get("Post", it["post_at"]),
            calendar_ids=cal_ids, task_ids=task_ids)
    return {"id": it["id"], "booked": booked,
            "note": "" if use_cal else "Google Calendar isn't linked, so I added to-dos instead."}


def video_id_from_url(url: str) -> str:
    """The numeric TikTok video id in a link like tiktok.com/@me/video/7312345678901234567."""
    m = re.search(r"/(?:video|photo)/(\d{8,})", url or "")
    return m.group(1) if m else ""


def _pick_hook(it: dict, hook: str) -> str:
    """hook may be 1, 2, 3 (which of Lyra's hooks) or the exact words used."""
    hook = (hook or "").strip()
    if hook.isdigit() and 1 <= int(hook) <= len(it.get("hooks") or []):
        return it["hooks"][int(hook) - 1]
    return hook


def set_stage(item: str, stage: str, video_url: str = "", hook: str = "") -> dict | str:
    it = find_item(item)
    if not it:
        return f"No content item matching '{item}'."
    stage = stage.strip().lower()
    if stage not in STAGES:
        return f"Stage must be one of: {', '.join(STAGES)}."
    extra = {"video_url": video_url, "video_id": video_id_from_url(video_url)} if video_url else {}
    if hook:
        extra["hook_used"] = _pick_hook(it, hook)
    if stage == "posted":
        extra["posted"] = time.strftime("%Y-%m-%d")
        for tid in it["task_ids"]:  # close the matching to-dos
            tasks.complete_task(tid)
    if stage == "filmed":
        for t in tasks.list_tasks():
            if t["id"] in it["task_ids"] and t["title"].startswith("Film"):
                tasks.complete_task(t["id"])
    updated = _update(it["id"], stage=stage, **extra)
    out = {"id": updated["id"], "idea": updated["idea"], "stage": stage}
    if stage == "posted" and not updated.get("video_id"):
        out["tip"] = "Give me the TikTok link so the weekly report can match this video's views and sales."
    return out


def get_item(item: str) -> dict | str:
    it = find_item(item)
    return it or f"No content item matching '{item}'."


def delete_item(item_id: str) -> str:
    items = _items()
    kept = [it for it in items if it["id"] != item_id]
    _save(kept)
    return "Deleted." if len(kept) < len(items) else "No content item with that id."


def pipeline(stage: str = "", include_posted: bool = False) -> dict:
    """Every video by stage, without the long script text."""
    items = sorted(_items(), key=lambda it: it.get("film_at") or it.get("post_at") or "9999")
    out = {s: [] for s in STAGES}
    recent = (datetime.now() - timedelta(days=14)).strftime("%Y-%m-%d")
    for it in items:
        if stage and it["stage"] != stage:
            continue
        if it["stage"] == "posted" and not include_posted and (it.get("posted") or "") < recent:
            continue
        out[it["stage"]].append({k: it.get(k) for k in ("id", "idea", "product", "niche", "film_at", "post_at",
                                                        "posted", "video_url")}
                                | {"has_script": bool(it.get("script"))})
    return {"counts": {s: len(v) for s, v in out.items()}, "stages": out}


def posted_items() -> list[dict]:
    return [it for it in _items() if it["stage"] == "posted"]


def due_today() -> list[dict]:
    """Videos to film or post today (for the daily briefing)."""
    today = datetime.now().strftime("%Y-%m-%d")
    out = []
    for it in _items():
        if it["stage"] == "posted":
            continue
        for kind in ("film_at", "post_at"):
            if (it.get(kind) or "").startswith(today):
                out.append({"id": it["id"], "idea": it["idea"], "what": kind[:-3], "at": it[kind]})
    return out
