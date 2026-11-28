"""Edit planning: ask Claude for an EditPlan, then repair/validate it (honesty first)."""
import base64
import json
import re
from pathlib import Path

from .. import config
from .models import ClipInfo, EditPlan, Variant

MIN_SEGMENT = 0.4
MIN_LEN, MAX_LEN = 12.0, 25.0
MIN_WORDS, MAX_WORDS = 3, 7
MIN_TEXT_SECONDS = 1.5
MAX_TRANSITIONS = 2
EFFECTS = ["none", "push_in", "slow_mo"]


class PlanError(Exception):
    def __init__(self, errors: list[str]):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors) or "planning failed")


def _obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


_STR, _NUM = {"type": "string"}, {"type": "number"}
PLAN_SCHEMA: dict = _obj({
    "product": _STR,
    "variants": {"type": "array", "items": _obj({
        "angle": _STR,
        "hook": _STR,
        "caption": _STR,
        "hashtags": {"type": "array", "items": _STR},
        "transitions": {"type": "array", "items": {"type": "integer"}},
        "segments": {"type": "array", "items": _obj({
            "clip": _STR,
            "t_in": _NUM,
            "t_out": _NUM,
            "effect": {"type": "string", "enum": EFFECTS},
            "text": {"type": "array", "items": _obj({
                "text": _STR, "start": _NUM, "end": _NUM, "source": _STR})},
        })},
    })},
})

SYSTEM_PROMPT = """You are the video editor for a TikTok Shop seller. You receive the owner's raw phone clips \
(with sample frames) and their notes about the product, and you plan complete short vertical videos. \
The videos have NO speech: the on-screen text carries the message.

Output one JSON edit plan with exactly the requested number of variants. Rules:

LENGTH AND CUTS
- Each variant totals 12-25 seconds (a slow_mo segment counts double its source length).
- Use only the clip names given; keep t_in/t_out inside each clip's duration.
- Shots are about 1-2 s each; hero shots may run longer. Every segment is at least 0.4 s.
- Use "slow_mo" (0.5x) ONLY for clips with fps >= 50. Use "push_in" (slow 3-6% zoom) for static shots; otherwise "none".
- At most 2 soft transitions per video; "transitions" lists segment boundary indexes (0 = between segment 0 and 1).
- No stickers, emojis, glitch effects, spins or multi-color text.

STRUCTURE
- The hook text appears in the first 1-2 seconds.
- Show the product early.
- Include at least one "legit" proof shot: unboxing, a close-up, or the product in use.
- The final shot carries a line pointing to the yellow basket (for example "Tap the yellow basket").
- Each variant takes a distinct angle and a different segment order, for example "problem -> solution", \
"is it legit? let's test it", "quick unboxing reveal". Hooks must differ.

ON-SCREEN TEXT
- Each text line is 3-7 words and stays on screen at least 1.5 s; start/end are seconds relative to its segment \
and must lie inside the segment's output duration.
- Honesty: every factual line (features, price, materials, performance, claims) must come from the owner's notes. \
Set its "source" to an exact line or phrase copied from the notes. Every number in a line must also appear in the notes. \
Lines that only describe what is visible, or the call to action, use source "visual"; a "visual" line must \
never contain a digit, %, a currency symbol (₱ $ € £ ¥) or a claim word (review, rated, stars, sold, left, only, \
guarantee, best, #1, waterproof, lasts, proven, certified, original, authentic, legit) - such lines are claims and \
need a source from the notes. Never invent reviews, statistics, guarantees, or scarcity. \
If the notes say NO NOTES, use only "visual" lines and make no feature, price or performance claims.

LANGUAGE
- Write all text, the caption and the hashtags in the target language given in the request, unless the notes are \
written in another language, in which case use the notes' language.
- Each variant has a caption and 3-6 hashtags (each starting with #).
"""


def _clip_label(c: ClipInfo) -> str:
    orient = "vertical" if c.is_vertical else "landscape"
    return f"Clip {c.name}: {c.duration:.1f}s, {c.fps:g} fps, {orient}"


def build_messages(product: str, notes: str, clips: list[ClipInfo],
                   frames: dict[str, list[tuple[float, Path]]], redo_note: str = "") -> list[dict]:
    feedback = f"OWNER FEEDBACK: {redo_note.strip()}\n" if redo_note.strip() else ""
    content: list[dict] = [{"type": "text", "text": (
        f"Product: {product}\n"
        f"Variants to produce: {config.STUDIO_VARIANTS}\n"
        f"Target language: {config.STUDIO_LANGUAGE}\n"
        f"Owner's notes:\n{notes.strip() or 'NO NOTES'}\n{feedback}\nClips follow, each with sample frames.")}]
    for c in clips:
        content.append({"type": "text", "text": _clip_label(c)})
        for t, path in frames.get(c.name, []):
            data = base64.standard_b64encode(Path(path).read_bytes()).decode()
            content.append({"type": "text", "text": f"{c.name} @ {t:g}s"})
            content.append({"type": "image",
                            "source": {"type": "base64", "media_type": "image/jpeg", "data": data}})
    return [{"role": "user", "content": content}]


def _norm(s: str) -> str:
    return "".join(s.lower().split())


_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_CLAIM_WORDS = re.compile(
    r"\b(?:reviews?|rated|rating|stars?|sold|left|only|guarantee|guaranteed|best|waterproof|lasts|"
    r"proven|certified|original|authentic|legit)\b|#1", re.I)
_CURRENCY = "₱$€£¥%"


def _visual_claim(text: str) -> str | None:
    """Why a line tagged 'visual' is really a claim, or None if it is purely descriptive."""
    if _NUMBER.search(text) or any(ch in text for ch in _CURRENCY):
        return "contains a number, percent or price"
    if "basket" in text.lower():
        return None  # call-to-action
    m = _CLAIM_WORDS.search(text)
    return f"contains the claim word '{m.group(0)}'" if m else None


def validate(plan: EditPlan, clips: dict[str, ClipInfo], notes: str) -> tuple[EditPlan, list[str]]:
    """Repair what can be repaired in place; return (plan, errors that need a re-request)."""
    errors: list[str] = []
    wanted = config.STUDIO_VARIANTS
    if len(plan.variants) != wanted:
        errors.append(f"expected {wanted} variants, got {len(plan.variants)}")
    notes_n = _norm(notes)
    notes_numbers = set(_NUMBER.findall(notes))

    for vi, v in enumerate(plan.variants, 1):
        tag = f"variant {vi}"
        kept = []
        for s in v.segments:
            clip = clips.get(s.clip)
            if clip is None:
                errors.append(f"{tag}: unknown clip '{s.clip}'")
                continue
            s.t_in = min(max(s.t_in, 0.0), clip.duration)
            s.t_out = min(max(s.t_out, 0.0), clip.duration)
            if s.t_out - s.t_in < MIN_SEGMENT:
                continue
            if s.effect == "slow_mo" and clip.fps < 50:
                s.effect = "push_in"
            dur = s.out_duration
            s.text = [t for t in s.text if t.start >= 0 and t.end <= dur + 1e-6]
            kept.append(s)
        v.segments = kept
        v.transitions = [i for i in v.transitions if 0 <= i < len(kept) - 1][:MAX_TRANSITIONS]

        if not MIN_LEN <= v.duration <= MAX_LEN:
            errors.append(f"{tag}: duration {v.duration:.1f}s is outside {MIN_LEN:g}-{MAX_LEN:g}s")
        for s in kept:
            for t in s.text:
                n_words = len(t.text.split())
                if not MIN_WORDS <= n_words <= MAX_WORDS:
                    errors.append(f"{tag}: text line '{t.text}' must have {MIN_WORDS}-{MAX_WORDS} words "
                                  f"(has {n_words}; words)")
                if t.end - t.start < MIN_TEXT_SECONDS:
                    errors.append(f"{tag}: text line '{t.text}' is on screen less than {MIN_TEXT_SECONDS}s")
                if t.source.strip().lower() == "visual":
                    why = _visual_claim(t.text)
                    if why:
                        errors.append(f"{tag}: text line '{t.text}' is tagged visual but {why}; "
                                      "claims must cite the owner's notes")
                    continue
                if not _norm(t.source) or _norm(t.source) not in notes_n:
                    errors.append(f"{tag}: text line '{t.text}' cites source '{t.source}' "
                                  "which is not in the owner's notes")
                missing = [n for n in _NUMBER.findall(t.text) if n not in notes_numbers]
                if missing:
                    errors.append(f"{tag}: text line '{t.text}' uses number {', '.join(missing)} "
                                  "that is not in the owner's notes")

    hooks = [_norm(v.hook) for v in plan.variants]
    if len(set(hooks)) != len(hooks):
        errors.append("variants have duplicate hooks; each needs a different hook")
    orders = [tuple((s.clip, round(s.t_in, 1), round(s.t_out, 1)) for s in v.segments)
              for v in plan.variants]
    if len(set(orders)) != len(orders):
        errors.append("variants have an identical segment order; each needs a different order")
    return plan, errors


def _parse(resp) -> tuple[str, EditPlan | None, list[str]]:
    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        return text, EditPlan.from_dict(json.loads(text)), []
    except (ValueError, KeyError, TypeError) as e:
        return text, None, [f"response was not a valid edit plan JSON ({type(e).__name__}: {e})"]


def make_plan(product: str, notes: str, clips: list[ClipInfo],
              frames: dict[str, list[tuple[float, Path]]], client=None, redo_note: str = "") -> EditPlan:
    if client is None:
        from lyra.brain import brain
        client = brain.client
    by_name = {c.name: c for c in clips}
    messages = build_messages(product, notes, clips, frames, redo_note)
    errors: list[str] = []
    for attempt in range(2):
        resp = client.messages.create(
            model=config.MODEL, max_tokens=16000, system=SYSTEM_PROMPT, messages=messages,
            output_config={"effort": "medium",
                           "format": {"type": "json_schema", "schema": PLAN_SCHEMA}})
        if resp.stop_reason == "refusal":
            raise PlanError(["Claude declined to plan this edit"])
        text, plan, errors = _parse(resp)
        if plan is not None:
            plan, errors = validate(plan, by_name, notes)
            if not errors:
                return plan
        if attempt == 0:
            messages = messages + [
                {"role": "assistant", "content": text or "{}"},
                {"role": "user", "content": "That plan has problems. Fix every one and return the "
                 "complete corrected plan:\n- " + "\n- ".join(errors)}]
    raise PlanError(errors)
