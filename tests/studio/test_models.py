from pathlib import Path

from lyra.studio.models import ClipInfo, EditPlan, Segment, TextLine, Variant, slugify


def test_slugify_handles_unicode_and_emoji():
    assert slugify("Señorita's Air Fryer 🔥") == "senoritas-air-fryer"
    assert slugify("🔥🔥") == "product"


def test_slow_mo_doubles_duration():
    assert Segment("a.mp4", 1.0, 2.5, "slow_mo", []).out_duration == 3.0


def test_variant_duration_sums_segments():
    segs = [Segment("a.mp4", 0, 1.5, "none", []), Segment("b.mp4", 0, 2.0, "none", [])]
    assert Variant("a", "h", segs, "cap", [], []).duration == 3.5


def test_plan_round_trip():
    seg = Segment("a.mp4", 0, 2, "push_in", [TextLine("Soft glow", 0.0, 1.8, "visual")])
    plan = EditPlan("Lamp", [Variant("cozy", "hook", [seg], "cap", ["#lamp"], [0])])
    assert EditPlan.from_dict(plan.to_dict()) == plan


def test_clipinfo_rotation_vertical():
    c = ClipInfo(Path("a.mov"), "a.mov", 5.0, 30.0, 1920, 1080, 90, True)
    assert c.is_vertical is True
    c2 = ClipInfo(Path("a.mov"), "a.mov", 5.0, 30.0, 1920, 1080, 0, True)
    assert c2.is_vertical is False
