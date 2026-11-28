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
"does it hold up? let's test it", "quick unboxing reveal". Hooks must differ.

ON-SCREEN TEXT
- Each text line is 3-7 words and stays on screen at least 1.5 s; start/end are seconds relative to its segment \
and must lie inside the segment's output duration.
- Honesty: every factual line (features, price, materials, performance, claims) must come from the owner's notes. \
Set its "source" to one whole line copied from the notes, or a phrase of at least 3 words copied from one line. \
Every number and every claim word in the text must appear in that same notes line. \
Lines that only describe what is visible, or the call to action, use source "visual"; a "visual" line must \
never contain a digit, %, a currency symbol (₱ $ € £ ¥) or a claim word (review, rated, rating, stars, sold, left, \
only, guarantee, best, bestseller, #1, waterproof, lasts, proven, certified, original, authentic, legit, recommend, \
limited) - such lines are claims and need a source from the notes. Never invent reviews, statistics, guarantees, \
or scarcity. If the notes say NO NOTES, use only "visual" lines and make no feature, price or performance claims.

HOOK, CAPTION AND HASHTAGS
- The hook is on screen too: 3-7 words.
- The hook and the caption may use a number or a claim word only if it appears in the owner's notes.
- Hashtags must not contain a claim word (for example #bestseller, #legit, #1, #original) or a number unless \
that word or number appears in the owner's notes. Prefer product, category and use hashtags.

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


_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_NUMBER = re.compile(r"\d+(?:\.\d+)?%?")
_CLAIM_STEMS = ("review", "rated", "rating", "stars", "sold", "left", "only", "guarantee", "best", "waterproof",
                "lasts", "proven", "certified", "original", "authentic", "legit", "recommend", "limited")
_CLAIM_WORDS = re.compile(
    r"\b(?:reviews?|rated|rating|stars?|sold|left|only|guarantee|guaranteed|best|bestsellers?|waterproof|lasts|"
    r"proven|certified|original|authentic|legit|recommends?|recommended|limited)\b|#1(?!\d)", re.I)
_CURRENCY = "₱$€£¥%"
MIN_SOURCE_WORDS, MIN_SOURCE_CHARS = 3, 12


def _numbers(text: str) -> set[str]:
    """Number tokens, with thousands separators dropped ("1,299" == "1299"); "50%" stays distinct from "50"."""
    return set(_NUMBER.findall(_THOUSANDS.sub("", text)))


def _words(text: str) -> str:
    """Lowercase words separated by single spaces and padded, for whole-word containment checks."""
    return " " + " ".join(re.findall(r"[^\W_]+", _THOUSANDS.sub("", text.lower()))) + " "


def _has_claim(word: str, backing: str) -> bool:
    word = word.lower()
    return word in backing.lower() if word == "#1" else f" {word} " in _words(backing)


def _claim_errors(text: str, backing: str) -> list[str]:
    """Why `text` makes a claim that `backing` (notes, a cited notes line, or "" for visual) doesn't support."""
    why = []
    missing = sorted(_numbers(text) - _numbers(backing))
    if missing:
        why.append(f"uses number {', '.join(missing)}")
    if not backing and any(ch in text for ch in _CURRENCY):
        why.append("contains a price or percent")
    words = sorted({m.group(0).lower() for m in _CLAIM_WORDS.finditer(text) if not _has_claim(m.group(0), backing)})
    if words:
        why.append(f"uses the claim word {', '.join(repr(w) for w in words)}")
    return why


def _hashtag_errors(tag: str, notes: str) -> list[str]:
    """Hashtags have no word breaks, so claim stems are matched anywhere inside the tag (#bestseller, #legitcheck)."""
    body = tag.lower()
    why = []
    missing = sorted(_numbers(body) - _numbers(notes))
    if missing:
        why.append(f"uses number {', '.join(missing)}")
    stems = [s for s in _CLAIM_STEMS if s in body and s not in notes.lower()]
    if stems:
        why.append(f"uses the claim word {', '.join(repr(s) for s in stems)}")
    return why


def _cited_lines(source: str, notes: str) -> str:
    """The notes lines a source quotes: a whole line, or a phrase of >= 3 words or >= 12 chars on word boundaries."""
    src = _words(source)
    if not src.strip():
        return ""
    long_enough = len(src.split()) >= MIN_SOURCE_WORDS or len(src.strip()) >= MIN_SOURCE_CHARS
    hits = [ln for ln in notes.splitlines()
            if src == _words(ln) or (long_enough and src in _words(ln))]
    return "\n".join(hits)


def validate(plan: EditPlan, clips: dict[str, ClipInfo], notes: str) -> tuple[EditPlan, list[str]]:
    """Repair what can be repaired in place; return (plan, errors that need a re-request)."""
    errors: list[str] = []
    wanted = config.STUDIO_VARIANTS
    if len(plan.variants) != wanted:
        errors.append(f"expected {wanted} variants, got {len(plan.variants)}")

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
                    why = _claim_errors(t.text, "")
                    if why:
                        errors.append(f"{tag}: text line '{t.text}' is tagged visual but {'; '.join(why)}; "
                                      "claims must cite the owner's notes")
                    continue
                cited = _cited_lines(t.source, notes)
                if not cited:
                    errors.append(f"{tag}: text line '{t.text}' cites source '{t.source}' which is not in the "
                                  "owner's notes (quote a whole notes line, or at least 3 words of one)")
                    continue
                why = _claim_errors(t.text, cited)
                if why:
                    errors.append(f"{tag}: text line '{t.text}' {'; '.join(why)} that its source line "
                                  f"'{cited}' does not say")

        n_words = len(v.hook.split())
        if not MIN_WORDS <= n_words <= MAX_WORDS:
            errors.append(f"{tag}: hook '{v.hook}' must have {MIN_WORDS}-{MAX_WORDS} words (has {n_words})")
        why = _claim_errors(v.hook, notes)
        if why:
            errors.append(f"{tag}: hook '{v.hook}' {'; '.join(why)} that the owner's notes do not say")
        why = _claim_errors(v.caption, notes)
        if why:
            errors.append(f"{tag}: caption {'; '.join(why)} that the owner's notes do not say")
        for h in v.hashtags:
            why = _hashtag_errors(h, notes)
            if why:
                errors.append(f"{tag}: hashtag '{h}' {'; '.join(why)} that the owner's notes do not say")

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
