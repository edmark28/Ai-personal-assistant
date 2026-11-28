import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from lyra.studio import plan as plan_mod
from lyra.studio.models import ClipInfo, EditPlan, Segment, TextLine, Variant
from lyra.studio.plan import PlanError, build_messages, make_plan, validate


def clip(name="a.mp4", duration=5.0, fps=30.0):
    return ClipInfo(Path(name), name, duration, fps, 1080, 1920, 0, True)


CLIPS = {"a.mp4": clip("a.mp4", 20.0), "b.mp4": clip("b.mp4", 20.0, 60.0)}


def line(text="Looks great in person", start=0.0, end=2.0, source="visual"):
    return TextLine(text, start, end, source)


def variant(hook="Hook A here", segs=None, **kw):
    segs = segs or [Segment("a.mp4", 0, 15, text=[line()])]
    return Variant(kw.get("angle", "angle"), hook, segs, "cap", ["#a", "#b", "#c"], kw.get("transitions", []))


def three(**over):
    vs = [
        variant("Hook A here", [Segment("a.mp4", 0, 15, text=[line()])]),
        variant("Hook B here", [Segment("b.mp4", 0, 15, text=[line()])]),
        variant("Hook C here", [Segment("a.mp4", 2, 17, text=[line()])]),
    ]
    return EditPlan("Thing", vs)


@pytest.fixture(autouse=True)
def cfg(monkeypatch):
    monkeypatch.setattr(plan_mod.config, "STUDIO_VARIANTS", 3)
    monkeypatch.setattr(plan_mod.config, "STUDIO_LANGUAGE", "English")


def test_validate_clean_plan_has_no_errors():
    p, errs = validate(three(), CLIPS, "")
    assert errs == []


def test_validate_clamps_times_past_clip_end():
    clips = {"a.mp4": clip("a.mp4", 5.0), "b.mp4": CLIPS["b.mp4"]}
    pl = three()
    pl.variants[0].segments = [Segment("a.mp4", 0, 9), Segment("b.mp4", 0, 10)]
    p, _ = validate(pl, clips, "")
    assert p.variants[0].segments[0].t_out == 5.0


def test_validate_downgrades_slow_mo_on_30fps():
    pl = three()
    pl.variants[0].segments[0].effect = "slow_mo"
    pl.variants[1].segments[0].effect = "slow_mo"  # b.mp4 is 60 fps
    p, _ = validate(pl, CLIPS, "")
    assert p.variants[0].segments[0].effect == "push_in"
    assert p.variants[1].segments[0].effect == "slow_mo"


def test_validate_drops_short_segments_extra_transitions_and_outside_text():
    pl = three()
    pl.variants[0].segments = [
        Segment("a.mp4", 0, 6, text=[line(), line("Late", 7, 9)]),
        Segment("a.mp4", 6, 6.2),
        Segment("a.mp4", 7, 13), Segment("a.mp4", 14, 16),
    ]
    pl.variants[0].transitions = [0, 1, 2]
    p, _ = validate(pl, CLIPS, "")
    v = p.variants[0]
    assert len(v.segments) == 3
    assert v.transitions == [0, 1]
    assert [t.text for t in v.segments[0].text] == ["Looks great in person"]


def test_validate_rejects_unsourced_claim():
    pl = three()
    pl.variants[0].segments[0].text = [line("Lasts 10 years always", source="Lasts 10 years always")]
    _, errs = validate(pl, CLIPS, "Sealed box")
    assert any("Lasts 10 years always" in e for e in errs)


def test_validate_accepts_sourced_claim_case_insensitive():
    pl = three()
    pl.variants[0].segments[0].text = [line("Sealed box, 50 pesos", source="sealed BOX, 50 PESOS")]
    _, errs = validate(pl, CLIPS, "Sealed  box, 50 pesos")
    assert errs == []


def test_validate_rejects_claim_when_no_notes():
    pl = three()
    pl.variants[0].segments[0].text = [line("Totally waterproof design", source="Totally waterproof")]
    _, errs = validate(pl, CLIPS, "")
    assert any("Totally waterproof design" in e for e in errs)


def test_validate_rejects_length_out_of_range():
    pl = three()
    pl.variants[0].segments = [Segment("a.mp4", 0, 15), Segment("b.mp4", 0, 15)]  # 30 s
    pl.variants[1].segments = [Segment("a.mp4", 0, 10)]  # 10 s
    _, errs = validate(pl, CLIPS, "")
    assert sum("duration" in e for e in errs) == 2


def test_validate_rejects_duplicate_hooks_and_orders():
    pl = three()
    pl.variants[1].hook = "hook a HERE"
    pl.variants[2].segments = [Segment("a.mp4", 0, 15)]
    _, errs = validate(pl, CLIPS, "")
    assert any("hook" in e.lower() for e in errs)
    assert any("order" in e.lower() for e in errs)


def test_validate_rejects_long_or_brief_text():
    pl = three()
    pl.variants[0].segments[0].text = [line("one two three four five six seven eight"),
                                       line("Short but sweet line", 3, 4.0)]
    _, errs = validate(pl, CLIPS, "")
    assert any("words" in e for e in errs)
    assert any("1.5" in e for e in errs)


def test_validate_rejects_variant_count_and_unknown_clip():
    pl = three()
    pl.variants.pop()
    pl.variants[0].segments.append(Segment("zzz.mp4", 0, 3))
    _, errs = validate(pl, CLIPS, "")
    assert any("variants" in e for e in errs)
    assert any("zzz.mp4" in e for e in errs)


class FakeClient:
    def __init__(self, texts, stop="end_turn"):
        self.texts, self.calls, self.stop = list(texts), [], stop
        self.messages = SimpleNamespace(create=self.create)

    def create(self, **kw):
        self.calls.append(json.loads(json.dumps(kw, default=str)))
        text = self.texts.pop(0)
        return SimpleNamespace(stop_reason=self.stop,
                               content=[SimpleNamespace(type="text", text=text)])


def _clips():
    return list(CLIPS.values())


def test_make_plan_retries_once_then_succeeds():
    bad = three()
    bad.variants[0].segments[0].text = [line("Lasts 10 years always", source="Lasts 10 years always")]
    c = FakeClient([json.dumps(bad.to_dict()), json.dumps(three().to_dict())])
    out = make_plan("Thing", "Sealed box", _clips(), {}, client=c)
    assert isinstance(out, EditPlan) and len(c.calls) == 2
    assert "Lasts 10 years always" in json.dumps(c.calls[1]["messages"][-1])
    assert c.calls[1]["messages"][-2]["role"] == "assistant"
    assert c.calls[0]["output_config"]["format"]["schema"] == plan_mod.PLAN_SCHEMA


def test_make_plan_includes_owner_feedback():
    c = FakeClient([json.dumps(three().to_dict())])
    make_plan("Thing", "Sealed box", _clips(), {}, client=c, redo_note="make it punchier")
    assert "OWNER FEEDBACK: make it punchier" in json.dumps(c.calls[0]["messages"])
    c2 = FakeClient([json.dumps(three().to_dict())])
    make_plan("Thing", "Sealed box", _clips(), {}, client=c2)
    assert "OWNER FEEDBACK" not in json.dumps(c2.calls[0]["messages"])


def test_make_plan_raises_after_second_failure():
    bad = json.dumps(three().to_dict() | {"variants": []})
    c = FakeClient([bad, bad])
    with pytest.raises(PlanError) as e:
        make_plan("Thing", "", _clips(), {}, client=c)
    assert e.value.errors and len(c.calls) == 2


def test_make_plan_raises_on_refusal():
    c = FakeClient(["{}"], stop="refusal")
    with pytest.raises(PlanError):
        make_plan("Thing", "", _clips(), {}, client=c)
    assert len(c.calls) == 1


def test_build_messages_marks_no_notes_and_embeds_frames(tmp_path):
    jpg = tmp_path / "f.jpg"
    jpg.write_bytes(b"\xff\xd8abc")
    msgs = build_messages("Thing", "", _clips(), {"a.mp4": [(1.5, jpg)]})
    assert len(msgs) == 1 and msgs[0]["role"] == "user"
    blocks = msgs[0]["content"]
    assert any(b["type"] == "text" and "NO NOTES" in b["text"] for b in blocks)
    assert any(b["type"] == "image" and b["source"]["media_type"] == "image/jpeg" for b in blocks)
    assert any(b["type"] == "text" and "a.mp4 @ 1.5s" in b["text"] for b in blocks)


def _one_line(text, source="visual", notes=""):
    pl = three()
    pl.variants[0].segments[0].text = [line(text, source=source)]
    return validate(pl, CLIPS, notes)[1]


def test_validate_rejects_numeric_claim_tagged_visual():
    assert _one_line("Rated by 10,000 buyers")
    assert _one_line("Only 3 left now")
    assert _one_line("Just ₱199 today")
    assert _one_line("Huge % savings here")


def test_validate_rejects_claim_word_tagged_visual():
    assert _one_line("Waterproof and durable")
    assert _one_line("The best one ever")
    assert _one_line("Is it legit?")


def test_validate_allows_basket_cta_visual():
    assert _one_line("Tap the yellow basket") == []
    assert _one_line("Tap the basket 3 times")  # digits still rejected


def test_validate_rejects_number_not_in_notes():
    errs = _one_line("Lasts 10 years", source="Sealed box", notes="Sealed box")
    assert any("10" in e for e in errs)


def test_validate_accepts_number_in_notes():
    assert _one_line("Just 50 pesos today", source="Price: 50 pesos", notes="Price: 50 pesos") == []


def test_validate_rejects_too_few_words():
    assert any("words" in e for e in _one_line("Nice"))


def test_validate_visual_source_case_insensitive():
    assert _one_line("Looks great in person", source="  Visual ") == []


# --- Honesty across every piece of text (final review C1/I1) -------------------------------------
BOTTLE = "Stainless steel bottle\nKeeps drinks cold\n5 colors"


def _errs(hook=None, caption=None, hashtags=None, text=None, notes=BOTTLE):
    pl = three()
    v = pl.variants[0]
    if hook is not None:
        v.hook = hook
    if caption is not None:
        v.caption = caption
    if hashtags is not None:
        v.hashtags = hashtags
    if text is not None:
        v.segments[0].text = [line(text[0], source=text[1])]
    return validate(pl, CLIPS, notes)[1]


INVENTED_CLAIMS = [  # the final review's probe plans; every one was accepted before the fix
    dict(hook="Sold 10,000 this week!"),
    dict(caption="Rated #1, only 3 left, 50% off"),
    dict(hashtags=["#bestseller", "#bottle", "#tiktokshop"]),
    dict(text=("Best waterproof bottle, guaranteed", "Stainless steel")),
    dict(text=("Rated 5 stars by buyers", "steel")),
    dict(text=("Doctors recommend this bottle daily", "e")),
    dict(text=("Best deal ever, tap basket", "visual")),
]


@pytest.mark.parametrize("bad", INVENTED_CLAIMS, ids=lambda d: next(iter(d.values())).__str__()[:30])
def test_validate_rejects_invented_claims_everywhere(bad):
    assert _errs(**bad)


def test_clean_hook_caption_hashtags_pass():
    assert _errs(hook="Keeps drinks cold all day", caption="Comes in 5 colors, pick yours",
                 hashtags=["#steelbottle", "#tiktokshop", "#fyp"]) == []


def test_hook_claim_allowed_when_in_notes():
    notes = BOTTLE + "\nSold 10,000 units last year"
    assert _errs(hook="Sold 10000 this year", notes=notes) == []
    assert _errs(hook="Sold 20,000 this year", notes=notes)


def test_hook_needs_3_to_7_words():
    assert any("words" in e for e in _errs(hook="Wow"))


def test_caption_percent_needs_percent_in_notes():
    assert _errs(caption="Now 50% off for you", notes="Price: 50 pesos")
    assert _errs(caption="Now 50% off for you", notes="50% off this week") == []


def test_hashtags_reject_claim_words_and_numbers():
    assert _errs(hashtags=["#1", "#bottle", "#fyp"])
    assert _errs(hashtags=["#legitcheck", "#bottle", "#fyp"])
    assert _errs(hashtags=["#2024finds", "#bottle", "#fyp"])
    assert _errs(hashtags=["#original", "#bottle", "#fyp"], notes="Original brand\nSealed box") == []


def test_sourced_line_claim_word_must_be_in_cited_line():
    assert _errs(text=("Best waterproof bottle, guaranteed", "Stainless steel bottle"))
    notes = "Waterproof up to 1 meter\nBlue color"
    assert _errs(text=("Waterproof up to 1 meter", "Waterproof up to 1 meter"), notes=notes) == []
    assert _errs(text=("Waterproof and blue color", "Blue color"), notes=notes)


def test_sourced_line_numbers_must_be_in_cited_line():
    assert _errs(text=("Rated 5 stars by buyers", "Stainless steel bottle"))
    assert _errs(text=("Steel bottle in 5 colors", "Stainless steel bottle"))
    assert _errs(text=("Comes in 5 colors", "5 colors")) == []


def test_source_must_be_whole_line_or_long_phrase():
    assert _errs(text=("Doctors recommend this bottle", "e"))
    assert _errs(text=("A sturdy steel build", "steel"))
    assert _errs(text=("A sturdy steel build", "less steel bot"))  # not on word boundaries
    assert _errs(text=("Keeps your drinks cold", "Keeps drinks cold")) == []
    assert _errs(text=("A sturdy stainless steel build", "Stainless steel")) == []


def test_basket_line_still_checked_for_claim_words():
    assert _errs(text=("Best deal ever, tap basket", "visual"))
    assert _errs(text=("Tap the yellow basket now", "visual")) == []
