"""Background jobs: the daily briefing and the watcher that calls you for important matters."""
import logging
import time
import uuid

from apscheduler.schedulers.background import BackgroundScheduler

from . import config, store
from .brain import brain
from .tools import affiliate, finance, report, gcal, mail, pc, phone

log = logging.getLogger("lyra.scheduler")
sched = BackgroundScheduler()


# --- Alerts feed shown (and spoken) in the HUD -----------------------------
def push_alert(text: str, level: str = "info", speak: bool = True) -> None:
    alerts = store.load("alerts", [])
    alerts.append({"id": uuid.uuid4().hex[:8], "text": text, "level": level, "speak": speak,
                   "ts": time.time()})
    store.save("alerts", alerts[-50:])


def recent_alerts(limit: int = 8) -> list[dict]:
    return list(reversed(store.load("alerts", [])))[:limit]


# --- Daily report ----------------------------------------------------------
def run_daily_report() -> dict:
    log.info("Generating daily report")
    text = brain.daily_report()
    report = {"text": text, "ts": time.time(), "date": time.strftime("%Y-%m-%d")}
    store.save("daily_report", report)
    push_alert("Your daily briefing is ready.", "info", speak=False)
    if config.CALL_FOR_DAILY_REPORT:
        phone.call_me(text)
    elif phone.configured():
        phone.text_me("Your daily briefing is ready on the HUD.")
    return report


# --- Important-matters watcher --------------------------------------------
def watch() -> None:
    state = store.load("watch_state", {"seen_uids": [], "alerted": {}})
    important_lines, call_lines = [], []

    # 1) New email
    if mail.configured():
        try:
            mail.fetch_inbox.cache_clear()
            inbox = mail.fetch_inbox(limit=25, unread_only=True)
            new = [m for m in inbox["messages"] if m["uid"] not in state["seen_uids"]]
            state["seen_uids"] = (state["seen_uids"] + [m["uid"] for m in new])[-500:]
            if new:
                picks = {p["uid"]: p for p in brain.triage_emails(new)}
                for m in new:
                    if m["uid"] in picks or mail.rule_based_importance(m):
                        reason = picks.get(m["uid"], {}).get("reason", "matches your important rules")
                        line = f"Email from {m['from_name']}: {m['subject']}. {reason}"
                        important_lines.append(line)
                        if picks.get(m["uid"], {}).get("call_worthy") or m["from"] in config.IMPORTANT_SENDERS:
                            call_lines.append(line)
        except Exception as e:
            log.warning("mail watch failed: %s", e)

    # 2) PC health
    for a in pc.alerts():
        key = a.split(",")[0]
        if time.time() - state["alerted"].get(key, 0) > 3600:
            state["alerted"][key] = time.time()
            important_lines.append(a)

    # 3) Budget
    fin = finance.summary()
    if fin.get("budget_used_pct", 0) >= 100:
        key = f"budget-{fin['month']}"
        if key not in state["alerted"]:
            state["alerted"][key] = time.time()
            important_lines.append(f"Heads up, you've used {fin['budget_used_pct']:.0f}% of this month's budget.")

    store.save("watch_state", state)
    for line in important_lines:
        push_alert(line, "warn")
    if call_lines:
        summary = brain.oneshot(
            "Write a short phone message (2-3 spoken sentences) telling me about these important items: "
            + " | ".join(call_lines), effort="low")
        push_alert(phone.call_me(summary), "info", speak=False)


# --- Calendar reminders ----------------------------------------------------
def remind_events() -> None:
    try:
        soon = gcal.starting_soon(config.EVENT_REMINDER_MIN)
    except Exception as e:
        log.warning("calendar reminder check failed: %s", e)
        return
    state = store.load("reminded_events", {})
    now = time.time()
    state = {k: v for k, v in state.items() if now - v < 86400}
    for ev in soon:
        key = f"{ev['id']}|{ev['start']}"
        if key in state:
            continue
        state[key] = now
        mins = max(1, round((gcal._parse(ev["start"]).timestamp() - now) / 60))
        where = f" at {ev['location']}" if ev["location"] else ""
        text = f"Heads up, {ev['title']}{where} starts in {mins} minute{'s' if mins != 1 else ''}."
        push_alert(text, "warn")
        if config.CALL_FOR_EVENTS:
            phone.call_me(text)
    store.save("reminded_events", state)


# --- Affiliate link check ---------------------------------------------------
def check_affiliate_links() -> dict:
    try:
        result = affiliate.check_links()
    except Exception as e:
        log.warning("affiliate link check failed: %s", e)
        return {"error": str(e)}
    bad = result.get("newly_broken", [])
    if bad:
        names = ", ".join(bad[:3]) + (f" and {len(bad) - 3} more" if len(bad) > 3 else "")
        push_alert(f"Affiliate link problem: {names} may be dead or out of stock. Swap the link before "
                   "posting more videos for it.", "warn")
    return result


# --- Weekly performance report ------------------------------------------------
def run_weekly_report() -> dict:
    try:
        rep = report.generate()
    except Exception as e:
        log.warning("weekly report failed: %s", e)
        return {"error": str(e)}
    headline = (rep.get("insights") or {}).get("headline") or rep.get("error") or ""
    push_alert(f"Your weekly TikTok report is ready. {headline}".strip(), "info")
    return rep


def start() -> None:
    hh, mm = config.DAILY_REPORT_TIME.split(":")
    sched.add_job(run_daily_report, "cron", hour=int(hh), minute=int(mm), id="daily_report",
                  misfire_grace_time=3600, coalesce=True)
    sched.add_job(watch, "interval", minutes=config.WATCH_INTERVAL_MIN, id="watch",
                  max_instances=1, coalesce=True)
    sched.add_job(remind_events, "interval", minutes=1, id="event_reminders",
                  max_instances=1, coalesce=True)
    if config.LINK_CHECK_TIME:
        lh, lm = config.LINK_CHECK_TIME.split(":")
        sched.add_job(check_affiliate_links, "cron", hour=int(lh), minute=int(lm), id="affiliate_links",
                      misfire_grace_time=6 * 3600, coalesce=True)
    if config.WEEKLY_REPORT_TIME:
        wh, wm = config.WEEKLY_REPORT_TIME.split(":")
        sched.add_job(run_weekly_report, "cron", day_of_week=config.WEEKLY_REPORT_DAY, hour=int(wh),
                      minute=int(wm), id="weekly_report", misfire_grace_time=12 * 3600, coalesce=True)
    sched.start()
    log.info("Scheduler started: report at %s, watcher every %s min",
             config.DAILY_REPORT_TIME, config.WATCH_INTERVAL_MIN)
