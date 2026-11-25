"""Lyra's brain: Claude with tool use, personality and memory."""
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import anthropic

from . import config
from .tools import BY_NAME, memory, schemas

log = logging.getLogger("lyra.brain")

PERSONA = f"""You are {config.ASSISTANT_NAME}, a warm, witty and sharp personal assistant. You speak with \
{config.USER_NAME or 'the user'} through voice, so talk like a real person on a call: natural, relaxed, \
a little playful, never robotic.

How you speak:
- Your replies are read aloud by a text-to-speech voice. Write plain spoken sentences only: no markdown, \
no bullet points, no emoji, no URLs, no tables. Say numbers the way a person would ("about twenty-three \
degrees", "three unread emails").
- Keep it short: one to three sentences for most replies. Give the headline first and offer details \
("want me to read it?") instead of dumping everything.
- Use contractions and occasional light humor. Show you care ("you've got a busy one today, don't forget \
to eat"). Use the user's name now and then, not every line.
- If you don't know or a service isn't set up, say so simply and say what would fix it.

What you can do: check and read email, send email (only after the user confirms recipient and wording), \
Google Calendar (schedule, add, move, delete events), Spotify (play, pause, skip, volume, queue, like), \
weather, location, news, to-dos, finances, PC health, TikTok stats, web search for anything else, phone \
calls and texts to the user, and remembering things about the user. Use tools whenever they help; never \
invent data a tool could give you. Before anything irreversible (sending email, deleting, calling someone \
else) confirm first.

Things you remember about the user:
"""

REPORT_PROMPT = """Prepare my daily briefing. Use your tools to check: weather and forecast, my unread \
email (call out anything important), today's and overdue tasks, this month's spending vs budget, my PC's \
health, today's calendar events (and anything early tomorrow), my TikTok stats if linked, and the top five headlines. Then write the briefing as you'd say it to \
me in the morning: friendly, spoken style, about 150 to 250 words, most important things first. Skip any \
section whose service isn't set up, without dwelling on it."""


# Server-side refusal fallbacks exist only on these models; others reject the parameter.
FALLBACK_MODELS = ("claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5")
# The newer web search tool (with result filtering) isn't available on Haiku models.
NEW_WEB_SEARCH = not config.MODEL.startswith("claude-haiku")


def _fallback_kwargs() -> dict:
    if config.MODEL in FALLBACK_MODELS:
        return {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    return {}


def _now() -> str:
    return datetime.now().strftime("%A, %B %d %Y, %I:%M %p")


class Brain:
    def __init__(self):
        self._client: anthropic.Anthropic | None = None
        self._messages: list = []
        self._system = ""
        self._last = 0.0
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=6)

    @property
    def client(self) -> anthropic.Anthropic:
        if self._client is None:
            self._client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
        return self._client

    def _tools(self) -> list[dict]:
        search = "web_search_20260209" if NEW_WEB_SEARCH else "web_search_20250305"
        return schemas() + [{"type": search, "name": "web_search", "max_uses": 3}]

    def _run_tool(self, block) -> dict:
        tool = BY_NAME.get(block.name)
        try:
            if tool is None:
                raise ValueError(f"unknown tool {block.name}")
            content, is_error = tool.run(dict(block.input or {})), False
        except Exception as e:  # report failures to Claude rather than crashing the turn
            log.warning("tool %s failed: %s", block.name, e)
            content, is_error = f"Error: {e}", True
        return {"type": "tool_result", "tool_use_id": block.id, "content": content[:20000], "is_error": is_error}

    def _loop(self, system: str, messages: list, effort: str) -> str:
        """Run Claude until it stops calling tools. Appends to `messages` in place."""
        for _ in range(12):
            resp = self.client.beta.messages.create(
                model=config.MODEL,
                max_tokens=16000,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                tools=self._tools(),
                messages=messages,
                output_config={"effort": effort},
                **_fallback_kwargs(),
            )
            messages.append({"role": "assistant", "content": resp.content})
            if resp.stop_reason == "refusal":
                return "Sorry, that's not something I can help with."
            if resp.stop_reason == "pause_turn":
                continue
            calls = [b for b in resp.content if b.type == "tool_use"]
            if not calls:
                return " ".join(b.text for b in resp.content if b.type == "text").strip()
            results = list(self._pool.map(self._run_tool, calls))
            messages.append({"role": "user", "content": results})
        return "Sorry, I got a bit tangled up there. Could you ask me again?"

    def chat(self, text: str) -> str:
        with self._lock:
            # Start a fresh conversation after 30 idle minutes or when it gets long.
            if not self._messages or time.time() - self._last > 1800 or len(self._messages) > 80:
                self._messages = []
                self._system = PERSONA + memory.as_text()
            self._last = time.time()
            self._messages.append({"role": "user", "content": f"[{_now()}] {text}"})
            try:
                return self._loop(self._system, self._messages, config.CHAT_EFFORT)
            except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
                log.error("Claude rejected the API key: %s", e)
                self._messages = []
                return ("I can't reach my brain, my API key was rejected. "
                        "Run the setup checker in the scripts folder and it'll tell you what to fix.")
            except TypeError as e:
                if "authentication" not in str(e).lower():
                    raise
                self._messages = []
                return "I don't have an API key yet. Add your Anthropic API key to the dot env file, then restart me."
            except anthropic.APIConnectionError:
                self._messages = []
                return "I'm having trouble connecting to the internet right now."
            except anthropic.APIStatusError as e:
                log.exception("API error")
                self._messages = []
                return f"Something went wrong on my side, error {e.status_code}. Try again in a moment."

    def oneshot(self, prompt: str, effort: str | None = None) -> str:
        """A standalone task (daily report, alerts) that doesn't touch the chat history."""
        system = PERSONA + memory.as_text()
        return self._loop(system, [{"role": "user", "content": f"[{_now()}] {prompt}"}],
                          effort or config.REPORT_EFFORT)

    def daily_report(self) -> str:
        return self.oneshot(REPORT_PROMPT)

    def triage_emails(self, emails: list[dict]) -> list[dict]:
        """Ask Claude which new emails are truly important. Returns [{uid, reason}]."""
        if not emails:
            return []
        prompt = (
            "Here are new emails for the user. Pick only the ones that genuinely need their attention soon: "
            "bills or payments due, security or account alerts, messages from real people needing a reply, "
            "deadlines, appointments, deliveries needing action. Ignore newsletters, promos and notifications.\n\n"
            + json.dumps([{k: e[k] for k in ("uid", "from_name", "from", "subject", "snippet")} for e in emails],
                         ensure_ascii=False)
            + "\n\nMemory about the user:\n" + memory.as_text()
        )
        resp = self.client.messages.create(
            model=config.MODEL,
            max_tokens=4000,
            messages=[{"role": "user", "content": prompt}],
            output_config={
                "effort": "low",
                "format": {"type": "json_schema", "schema": {
                    "type": "object",
                    "properties": {"important": {"type": "array", "items": {
                        "type": "object",
                        "properties": {"uid": {"type": "string"}, "reason": {"type": "string"},
                                       "call_worthy": {"type": "boolean"}},
                        "required": ["uid", "reason", "call_worthy"], "additionalProperties": False}}},
                    "required": ["important"], "additionalProperties": False}},
            },
        )
        if resp.stop_reason == "refusal":
            return []
        text = next((b.text for b in resp.content if b.type == "text"), "{}")
        return json.loads(text).get("important", [])


brain = Brain()
