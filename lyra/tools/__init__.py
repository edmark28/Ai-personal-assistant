"""Tool registry: every capability Lyra can use, described for Claude."""
import json
from dataclasses import dataclass
from typing import Any, Callable

from . import affiliate, content, finance, report, gcal, location, mail, memory, music, news, pc, phone, social, tasks, weather


@dataclass
class Tool:
    name: str
    description: str
    params: dict
    fn: Callable[..., Any]
    required: tuple = ()

    def schema(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": {"type": "object", "properties": self.params, "required": list(self.required)},
        }

    def run(self, args: dict) -> str:
        result = self.fn(**args)
        return result if isinstance(result, str) else json.dumps(result, default=str, ensure_ascii=False)


S = {"type": "string"}
I = {"type": "integer"}
B = {"type": "boolean"}
N = {"type": "number"}

TOOLS: list[Tool] = [
    Tool("get_location", "The user's current location (city, region, country, coordinates).",
         {}, location.describe_location),
    Tool("get_weather", "Current weather and 3-day forecast at the user's location.", {}, weather.get_weather),
    Tool("check_email", "List emails in the user's inbox. Returns uid, sender, subject, date and a snippet.",
         {"limit": {**I, "description": "max messages, default 10"},
          "unread_only": {**B, "description": "only unread (default true)"}},
         lambda limit=10, unread_only=True: mail.fetch_inbox(limit, unread_only)),
    Tool("read_email", "Read the full body of one email by uid (from check_email).",
         {"uid": S}, mail.read_email, ("uid",)),
    Tool("send_email", "Send an email from the user's account. ONLY call after the user explicitly "
         "confirmed the recipient and the exact wording.",
         {"to": S, "subject": S, "body": S}, mail.send_email, ("to", "subject", "body")),
    Tool("get_news", "Latest news headlines. Optionally on a specific topic.",
         {"topic": {**S, "description": "optional topic, e.g. 'technology' or 'Philippines'"},
          "limit": I},
         lambda topic="", limit=8: news.get_headlines(limit, topic)),
    Tool("list_tasks", "The user's to-do list.", {"include_done": B},
         lambda include_done=False: tasks.list_tasks(include_done)),
    Tool("add_task", "Add a to-do. due is YYYY-MM-DD or YYYY-MM-DD HH:MM.",
         {"title": S, "due": S, "priority": {"type": "string", "enum": ["low", "normal", "high"]}},
         tasks.add_task, ("title",)),
    Tool("complete_task", "Mark a to-do as done, by id or part of its title.",
         {"task": S}, lambda task: tasks.complete_task(task), ("task",)),
    Tool("delete_task", "Delete a to-do by id.", {"task_id": S}, tasks.delete_task, ("task_id",)),
    Tool("finance_summary", "Spending, income, budget use and categories for a month (YYYY-MM, default this month).",
         {"month": S}, lambda month="": finance.summary(month)),
    Tool("log_transaction", "Record an expense (negative amount) or income (positive amount).",
         {"description": S, "amount": {"type": "number"}, "category": S, "on": {**S, "description": "YYYY-MM-DD"}},
         finance.add_transaction, ("description", "amount")),
    Tool("pc_status", "Live status of the user's PC: CPU, RAM, disk, battery, temperatures, GPU, network.",
         {"include_processes": B}, lambda include_processes=False: pc.status(include_processes)),
    Tool("tiktok_stats", "The user's TikTok profile stats and recent videos' views, likes, comments, shares.",
         {}, social.tiktok_overview),
    Tool("calendar_events", "Events on the user's Google Calendar. Use for 'what's my schedule', "
         "'am I free at 3', 'when is my dentist appointment'.",
         {"days": {**I, "description": "how many days to cover (default 1 = today)"},
          "start": {**S, "description": "ISO date/time to start from, default today"},
          "query": {**S, "description": "optional text to search for"}},
         lambda days=1, start="", query="": gcal.list_events(days, start, query)),
    Tool("calendar_add", "Create a calendar event. Times are ISO 8601 local time, e.g. 2026-11-26T15:00. "
         "Check for conflicts with calendar_events first and mention them.",
         {"title": S, "start": S, "end": S, "duration_min": I, "location": S, "description": S,
          "all_day": B}, gcal.create_event, ("title", "start")),
    Tool("calendar_update", "Rename, move or relocate an event by id (from calendar_events). Moving keeps its length.",
         {"event_id": S, "title": S, "start": S, "end": S, "location": S}, gcal.update_event, ("event_id",)),
    Tool("calendar_delete", "Delete an event by id. Confirm with the user first.",
         {"event_id": S}, gcal.delete_event, ("event_id",)),
    Tool("spotify_now_playing", "What's playing on the user's Spotify right now.", {}, music.now_playing),
    Tool("spotify_play", "Play music on Spotify. Empty query resumes. kind: track, artist, album, playlist, "
         "or my_playlist (the user's own playlists by name).",
         {"query": S, "kind": {"type": "string", "enum": ["track", "artist", "album", "playlist", "my_playlist"]}},
         lambda query="", kind="track": music.play(query, kind)),
    Tool("spotify_control", "Pause, resume, skip, go back, set volume (0-100), shuffle on/off, or like the "
         "current song.",
         {"action": {"type": "string", "enum": ["pause", "resume", "next", "previous", "volume",
                                                "shuffle_on", "shuffle_off", "like"]},
          "value": {**I, "description": "volume percent, for action=volume"}},
         lambda action, value=None: music.control(action, value), ("action",)),
    Tool("spotify_queue", "Add a song to the Spotify queue.", {"query": S}, music.queue, ("query",)),
    Tool("call_me", "Phone the user and speak a message. Use for genuinely important or time-critical "
         "matters, or when the user asks to be called.",
         {"message": S, "urgent": {**B, "description": "true bypasses quiet hours; only for real emergencies"}},
         phone.call_me, ("message",)),
    Tool("text_me", "Send the user an SMS.", {"message": S}, phone.text_me, ("message",)),
    # --- Creator: TikTok Shop affiliate catalog ---
    Tool("affiliate_products", "The user's TikTok Shop affiliate products: link, niche, price, commission rate, "
         "link health and total commission earned per product.",
         {"niche": {**S, "description": "gadgets, car accessories or men's skincare (optional)"},
          "include_inactive": B},
         lambda niche="", include_inactive=False: affiliate.list_products(niche, include_inactive)),
    Tool("affiliate_add_product", "Add a product the user promotes. commission_rate is a percent (e.g. 12).",
         {"name": S, "link": {**S, "description": "TikTok Shop affiliate / product link"},
          "niche": {**S, "description": "gadgets, car accessories or men's skincare"},
          "price": N, "commission_rate": N, "notes": {**S, "description": "selling points, specs, variants"}},
         affiliate.add_product, ("name",)),
    Tool("affiliate_update_product", "Change a product (found by id or name). Set active=false to stop "
         "promoting it.",
         {"product": S, "name": S, "link": S, "niche": S, "price": N, "commission_rate": N, "notes": S,
          "active": B},
         affiliate.update_product, ("product",)),
    Tool("affiliate_log_earning", "Record affiliate commission the user earned. Also counts as income in finances.",
         {"commission": {**N, "description": "commission amount earned"},
          "product": {**S, "description": "product name or id, if known"},
          "orders": I, "gmv": {**N, "description": "sales value of the orders, if known"},
          "on": {**S, "description": "YYYY-MM-DD, default today"}},
         affiliate.log_earning, ("commission",)),
    Tool("affiliate_summary", "Affiliate commission for a month (YYYY-MM, default this month): total, orders, "
         "sales, change vs last month, top products, earnings by niche, link problems.",
         {"month": S}, lambda month="": affiliate.summary(month)),
    Tool("affiliate_import", "Import TikTok Shop affiliate CSV exports saved in data/tiktok_affiliate/. "
         "Duplicates are skipped automatically.", {}, affiliate.import_folder),
    Tool("affiliate_check_links", "Visit affiliate links to find dead or unavailable products. Slow: one "
         "product or all active ones.", {"product": {**S, "description": "optional: just this product"}},
         lambda product="": affiliate.check_links(product)),
    # --- Creator: content pipeline ---
    Tool("content_new_idea", "Save a TikTok video idea to the pipeline, optionally tied to an affiliate product.",
         {"idea": S, "product": {**S, "description": "product name or id from the catalog"},
          "niche": S, "angle": {**S, "description": "optional angle, e.g. 'unboxing', 'vs expensive brand'"}},
         content.new_idea, ("idea",)),
    Tool("content_write_script", "Write the hooks, script, shot list, caption, hashtags and disclosure for a "
         "pipeline item. Takes 20-60 seconds.",
         {"item": {**S, "description": "content id or words from the idea"},
          "length_sec": {**I, "description": "video length, default 30"},
          "style": {**S, "description": "optional style notes, e.g. 'funny', 'POV', 'comparison'"}},
         content.write_script, ("item",)),
    Tool("content_schedule", "Book filming and/or posting time for a video (calendar events, or to-dos if "
         "the calendar isn't linked). Times are ISO local, e.g. 2026-12-02T14:00.",
         {"item": S, "film_at": S, "post_at": S, "film_minutes": I}, content.schedule, ("item",)),
    Tool("content_set_stage", "Move a video to a stage: idea, scripted, filmed, edited, posted. When posted, "
         "ask for the TikTok link and which hook they used, so the weekly report can track them.",
         {"item": S, "stage": {"type": "string", "enum": list(content.STAGES)},
          "video_url": {**S, "description": "TikTok link once posted"},
          "hook": {**S, "description": "hook actually used: 1, 2 or 3 (Lyra's hooks) or the exact words"}},
         content.set_stage, ("item", "stage")),
    Tool("content_pipeline", "All videos in the pipeline, grouped by stage (no full scripts).",
         {"stage": S, "include_posted": B},
         lambda stage="", include_posted=False: content.pipeline(stage, include_posted)),
    Tool("content_get", "Full details of one video: hooks, script, shots, caption, hashtags, schedule.",
         {"item": S}, content.get_item, ("item",)),
    Tool("content_delete", "Delete a video from the pipeline by id. Confirm first.",
         {"item_id": S}, content.delete_item, ("item_id",)),
    Tool("weekly_report", "Weekly TikTok performance report: which hooks, products and niches worked over the "
         "last 7 days, vs the week before, with takeaways and next week's ideas. Uses the saved report unless "
         "refresh=true or it's over a week old. Fresh reports take up to a minute.",
         {"refresh": B, "days": {**I, "description": "window length in days, default 7"}},
         lambda refresh=False, days=7: report.weekly_report(refresh, days)),
    Tool("remember", "Save a lasting fact about the user (preferences, people, routines, goals).",
         {"fact": S}, memory.remember, ("fact",)),
    Tool("forget", "Remove remembered facts containing this text.", {"text": S}, memory.forget, ("text",)),
]

BY_NAME = {t.name: t for t in TOOLS}


def schemas() -> list[dict]:
    return [t.schema() for t in TOOLS]
