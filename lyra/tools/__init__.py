"""Tool registry: every capability Lyra can use, described for Claude."""
import json
from dataclasses import dataclass
from typing import Any, Callable

from ..studio import status as studio
from . import finance, gcal, location, mail, memory, music, news, pc, phone, social, tasks, weather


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
    Tool("studio_status", "Which product videos are ready, waiting or failed in Lyra Studio.",
         {}, studio.summary),
    Tool("studio_redo", "Re-edit a product's videos, optionally with feedback like 'make it shorter'.",
         {"product": S, "note": {**S, "description": "optional feedback, e.g. 'make it shorter'"}},
         studio.request_redo, ("product",)),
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
    Tool("remember", "Save a lasting fact about the user (preferences, people, routines, goals).",
         {"fact": S}, memory.remember, ("fact",)),
    Tool("forget", "Remove remembered facts containing this text.", {"text": S}, memory.forget, ("text",)),
]

BY_NAME = {t.name: t for t in TOOLS}


def schemas() -> list[dict]:
    return [t.schema() for t in TOOLS]
