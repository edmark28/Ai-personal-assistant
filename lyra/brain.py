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
calls and texts to the user, and remembering things about the user.

The user is a TikTok creator and TikTok Shop affiliate in gadgets, car accessories and men's skincare. \
You run their creator business with them:
- Affiliate catalog: add products (name, affiliate link, niche, price, commission rate), log commission \
("I earned 340 from the dash cam"), import TikTok's affiliate CSV export, check for dead links, and say \
which products and niches earn the most.
- Content pipeline: capture a video idea (linked to a product when there is one), write the hooks, script, \
caption and hashtags, book filming and posting time, and move videos through idea, scripted, filmed, \
edited, posted. Scripts are long, so after writing one just read out the best hook and say the full \
script is in Creator Studio on the HUD. When brainstorming ideas, look at their products and what's \
already in the pipeline first.
- Weekly report: which hooks, products and niches performed, with takeaways and next week's ideas. Give the \
headline and a short summary out loud; the full report is in Creator Studio under Insights. Use tools whenever they help; never \
invent data a tool could give you. Before anything irreversible (sending email, deleting, calling someone \
else) confirm first.

Things you remember about the user:
"""

REPORT_PROMPT = """Prepare my daily briefing. Use your tools to check: weather and forecast, my unread \
email (call out anything important), today's and overdue tasks, this month's spending vs budget, my PC's \
health, today's calendar events (and anything early tomorrow), my TikTok stats if linked, my affiliate commission \
this month and any dead product links, videos I'm due to film or post today and anything stuck in the \
content pipeline, and the top five headlines. Then write the briefing as you'd say it to \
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

    def write_content(self, brief: dict, guidance: str) -> dict:
        """Write a TikTok video package (hooks, script, caption...) as structured data."""
        prompt = (
            "You are an expert TikTok Shop affiliate scriptwriter. Write a complete package for one short "
            "TikTok video from this brief. Write in the brief's language (Taglish means natural Filipino-English "
            "mix the way Filipino creators talk). Spoken lines must sound like a real person talking to a "
            "friend, not an ad.\n\n"
            "Return:\n- hooks: three different scroll-stopping opening lines (under 12 words each), each a "
            "different angle (problem, surprise, result/POV).\n- script: the full spoken script using the first "
            "hook, with rough timestamps like [0-3s], fitting length_seconds, ending with the call to action.\n"
            "- shots: the shot list in order, one line each, phone-friendly.\n- onscreen_text: short text "
            "overlays in order.\n- caption: the post caption (under 150 characters before hashtags), including "
            "the disclosure.\n- hashtags: 4 to 6 relevant hashtags, mixing niche and broad, each starting with "
            "#.\n- disclosure: the exact disclosure line used.\n- checklist: short reminders before posting "
            "(link the product, disclosure toggle, safety or claims checks for this niche).\n\n"
            f"Guidance for this niche and platform:\n{guidance}\n\n"
            f"Brief:\n{json.dumps(brief, ensure_ascii=False)}\n\n"
            f"What you know about the creator:\n{memory.as_text()}"
        )
        strings = {"type": "array", "items": {"type": "string"}}
        resp = self.client.messages.create(
            model=config.MODEL,
            max_tokens=8000,
            messages=[{"role": "user", "content": prompt}],
            output_config={
                "effort": config.REPORT_EFFORT,
                "format": {"type": "json_schema", "schema": {
                    "type": "object",
                    "properties": {"hooks": strings, "script": {"type": "string"}, "shots": strings,
                                   "onscreen_text": strings, "caption": {"type": "string"}, "hashtags": strings,
                                   "disclosure": {"type": "string"}, "checklist": strings},
                    "required": ["hooks", "script", "shots", "onscreen_text", "caption", "hashtags",
                                 "disclosure", "checklist"],
                    "additionalProperties": False}},
            },
        )
        if resp.stop_reason == "refusal":
            raise RuntimeError("Claude declined to write this script.")
        text = next((b.text for b in resp.content if b.type == "text"), "{}")
        return json.loads(text)

    def weekly_insights(self, data: dict) -> dict:
        """Turn the weekly numbers into takeaways and next week's plan, as structured data."""
        prompt = (
            "You are a sharp TikTok Shop growth coach reviewing a creator's week. The creator is in gadgets, car "
            "accessories and men's skincare. Below are their real numbers. Use only these numbers: never invent "
            "or estimate a figure, and if the sample is small or data is missing, say so plainly instead of "
            "overclaiming. Compare hooks by views, engagement rate and share rate, and look for the pattern "
            "behind the winners (question, price shock, POV, problem, comparison, result...). Judge products by "
            "commission, commission per 1,000 views and how much content they got. Write in "
            f"{config.CONTENT_LANGUAGE}. Use the currency symbol {config.CURRENCY}.\n\n"
            "Return:\n- headline: one sentence, the single most important takeaway.\n- spoken_summary: 3 to 5 "
            "sentences to be read aloud: plain speech, no lists, no symbols or URLs, numbers said naturally.\n"
            "- wins: up to 3 things that worked, each tied to a number.\n- flops: up to 3 things that didn't.\n"
            "- hook_lessons: up to 3 patterns about hooks, each tied to a specific hook from the data.\n"
            "- product_moves: up to 4 calls like 'Push X: ...', 'Test Y with a new angle: ...', 'Drop Z: ...'.\n"
            "- next_week: exactly 3 video ideas, each with the idea, the product name from their catalog (or empty), "
            "and a hook modelled on what worked.\n\n"
            f"Data:\n{json.dumps(data, ensure_ascii=False)}\n\nWhat you know about the creator:\n{memory.as_text()}"
        )
        strings = {"type": "array", "items": {"type": "string"}}
        idea = {"type": "object", "properties": {"idea": {"type": "string"}, "product": {"type": "string"},
                                                 "hook": {"type": "string"}},
                "required": ["idea", "product", "hook"], "additionalProperties": False}
        resp = self.client.messages.create(
            model=config.MODEL,
            max_tokens=8000,
            messages=[{"role": "user", "content": prompt}],
            output_config={
                "effort": config.REPORT_EFFORT,
                "format": {"type": "json_schema", "schema": {
                    "type": "object",
                    "properties": {"headline": {"type": "string"}, "spoken_summary": {"type": "string"},
                                   "wins": strings, "flops": strings, "hook_lessons": strings,
                                   "product_moves": strings, "next_week": {"type": "array", "items": idea}},
                    "required": ["headline", "spoken_summary", "wins", "flops", "hook_lessons", "product_moves",
                                 "next_week"],
                    "additionalProperties": False}},
            },
        )
        if resp.stop_reason == "refusal":
            raise RuntimeError("Claude declined to analyse this report.")
        text = next((b.text for b in resp.content if b.type == "text"), "{}")
        return json.loads(text)


brain = Brain()
