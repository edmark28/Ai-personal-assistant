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


def line(text="Looks great", start=0.0, end=2.0, source="visual"):
    return TextLine(text, start, end, source)


def variant(hook="Hook A", segs=None, **kw):
    segs = segs or [Segment("a.mp4", 0, 15, text=[line()])]
    return Variant(kw.get("angle", "angle"), hook, segs, "cap", ["#a", "#b", "#c"], kw.get("transitions", []))


def three(**over):
    vs = [
        variant("Hook A", [Segment("a.mp4", 0, 15, text=[line()])]),
        variant("Hook B", [Segment("b.mp4", 0, 15, text=[line()])]),
        variant("Hook C", [Segment("a.mp4", 2, 17, text=[line()])]),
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
    assert [t.text for t in v.segments[0].text] == ["Looks great"]


def test_validate_rejects_unsourced_claim():
    pl = three()
    pl.variants[0].segments[0].text = [line("Lasts 10 years", source="Lasts 10 years")]
    _, errs = validate(pl, CLIPS, "Sealed box")
    assert any("Lasts 10 years" in e for e in errs)


def test_validate_accepts_sourced_claim_case_insensitive():
    pl = three()
    pl.variants[0].segments[0].text = [line("Sealed box", source="sealed BOX")]
    _, errs = validate(pl, CLIPS, "Sealed  box, 50 pesos")
    assert errs == []


def test_validate_rejects_claim_when_no_notes():
    pl = three()
    pl.variants[0].segments[0].text = [line("Waterproof", source="Waterproof")]
    _, errs = validate(pl, CLIPS, "")
    assert any("Waterproof" in e for e in errs)


def test_validate_rejects_length_out_of_range():
    pl = three()
    pl.variants[0].segments = [Segment("a.mp4", 0, 15), Segment("b.mp4", 0, 15)]  # 30 s
    pl.variants[1].segments = [Segment("a.mp4", 0, 10)]  # 10 s
    _, errs = validate(pl, CLIPS, "")
    assert sum("duration" in e for e in errs) == 2


def test_validate_rejects_duplicate_hooks_and_orders():
    pl = three()
    pl.variants[1].hook = "hook a"
    pl.variants[2].segments = [Segment("a.mp4", 0, 15)]
    _, errs = validate(pl, CLIPS, "")
    assert any("hook" in e.lower() for e in errs)
    assert any("order" in e.lower() for e in errs)


def test_validate_rejects_long_or_brief_text():
    pl = three()
    pl.variants[0].segments[0].text = [line("one two three four five six seven eight"),
                                       line("Short", 3, 4.0)]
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
    bad.variants[0].segments[0].text = [line("Lasts 10 years", source="Lasts 10 years")]
    c = FakeClient([json.dumps(bad.to_dict()), json.dumps(three().to_dict())])
    out = make_plan("Thing", "Sealed box", _clips(), {}, client=c)
    assert isinstance(out, EditPlan) and len(c.calls) == 2
    assert "Lasts 10 years" in json.dumps(c.calls[1]["messages"][-1])
    assert c.calls[1]["messages"][-2]["role"] == "assistant"
    assert c.calls[0]["output_config"]["format"]["schema"] == plan_mod.PLAN_SCHEMA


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
