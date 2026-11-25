"""Tool registry: every capability Lyra can use, described for Claude."""
import json
from dataclasses import dataclass
from typing import Any, Callable

from . import finance, location, mail, memory, news, pc, phone, social, tasks, weather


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
    Tool("tiktok_stats", "The user's TikTok profile stats and recent videos' views, likes, comments, shares.",
         {}, social.tiktok_overview),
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
