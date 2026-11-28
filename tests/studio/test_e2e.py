"""End-to-end checks of the whole Lyra Studio pipeline (Drive fake, real ffmpeg).

test_e2e_offline_pipeline always runs (needs ffmpeg): Claude is a canned FakeClient, but plan.make_plan,
validate, probe, keyframes and render are all real. test_e2e_real_claude hits the real API and only runs
with LYRA_E2E=1 and ANTHROPIC_API_KEY set.
"""
import json
import os
from types import SimpleNamespace

import pytest

from lyra import config, store
from lyra.brain import brain as brain_instance
from lyra.studio import analyze, watcher
from lyra.studio.drive import FOLDER_MIME, Drive, _ts
from lyra.studio.models import EditPlan, Segment, TextLine, Variant, slugify
from lyra.studio.plan import validate
from lyra.tools import phone
from tests.studio.fakes import FakeDownloader, FakeService
from tests.studio.media import make_clip

PRODUCT = "Air Fryer"
NOTES = "Air fryer, 4L basket\nSealed original box\nUsed it for 2 weeks"
NOW = _ts("2026-01-01T01:00:00Z")
OLD = "2026-01-01T00:00:10Z"  # well outside the settle window relative to NOW

# Drive names -> local names the watcher assigns: "<i>-<slug><suffix>", sorted by Drive name.
DRIVE_CLIPS = [("a-portrait.mp4", 6, 720, 1280, 60, True),
               ("b-landscape.mp4", 5, 1280, 720, 30, True),
               ("c-silent.mp4", 4, 720, 1280, 30, False)]
LOCAL = {i: f"{i}-{slugify(n[:-4])}.mp4" for i, (n, *_) in enumerate(DRIVE_CLIPS, 1)}
A, B, C = LOCAL[1], LOCAL[2], LOCAL[3]


def _seed_drive(tmp_path):
    svc = FakeService()
    drive = Drive(svc, FakeDownloader)
    inbox = drive.ensure_layout()["inbox"]
    folder = svc.add(PRODUCT, [inbox], mime=FOLDER_MIME, modified=OLD)
    src = tmp_path / "src"
    src.mkdir()
    for name, secs, w, h, fps, audio in DRIVE_CLIPS:
        path = make_clip(src / name, secs, w, h, fps, audio=audio)
        svc.add(name, [folder], mime="video/mp4", content=path.read_bytes(), modified=OLD)
    svc.add("notes.txt", [folder], mime="text/plain", content=NOTES.encode(), modified=OLD)
    return svc, drive, folder


def _canned_plan() -> EditPlan:
    def seg(clip, a, b, effect="none", text=()):
        return Segment(clip, a, b, effect, [TextLine(*t) for t in text])

    v1 = Variant("close-up first", "Wait until you see this", [
        seg(A, 0, 4, "slow_mo", [("Roomy 4L basket inside", 0.5, 2.5, "Air fryer, 4L basket")]),
        seg(B, 0, 5, text=[("Looks tidy on the counter", 0.5, 2.5, "visual")]),
        seg(C, 0, 4, text=[("Tap the basket below", 1.0, 3.0, "visual")]),
    ], "Meet my new air fryer.", ["#airfryer", "#kitchen", "#tiktokshop"], [0])
    v2 = Variant("proof first", "I tested this for weeks", [
        seg(C, 0, 4, text=[("Tested myself for 2 weeks", 0.5, 2.5, "Used it for 2 weeks")]),
        seg(A, 0, 6, text=[("Comes in a sealed original box", 1.0, 3.0, "Sealed original box")]),
        seg(B, 0, 5, "push_in", [("Tap the basket below", 1.0, 3.0, "visual")]),
    ], "Two weeks in and still using it.", ["#airfryer", "#kitchenfinds", "#tiktokshop"], [1])
    v3 = Variant("unboxing first", "Is this the one", [
        seg(B, 1, 5, text=[("Sealed original box arrived", 0.5, 2.5, "Sealed original box")]),
        seg(A, 2, 6, "slow_mo", [("Fits the whole family", 0.5, 2.5, "visual")]),
        seg(C, 0, 4, text=[("Tap the basket below", 1.0, 3.0, "visual")]),
    ], "Unboxing my air fryer.", ["#unboxing", "#airfryer", "#tiktokshop"], [0, 1])
    return EditPlan(PRODUCT, [v1, v2, v3])


class FakeClient:
    def __init__(self, text):
        self.calls = []
        self.messages = SimpleNamespace(create=self._create)
        self._text = text

    def _create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=self._text)])


def _check_outputs(drive, svc, tmp_path):
    ready = drive.ready_folder(PRODUCT)
    files = {f["name"]: f for f in drive.list_files(ready)}
    want = {f"{PRODUCT} - {i}.mp4" for i in (1, 2, 3)} | {f"{PRODUCT} - {i} caption.txt" for i in (1, 2, 3)}
    assert set(files) == want
    for i in (1, 2, 3):
        out = tmp_path / f"ready{i}.mp4"
        out.write_bytes(svc.items[files[f"{PRODUCT} - {i}.mp4"]["id"]]["content"])
        info = analyze.probe(out)
        assert (info.width, info.height) == (1080, 1920)
        assert info.fps == pytest.approx(30, abs=0.5)
        assert info.has_audio
        assert 11.5 <= info.duration <= 25.5
        caption = svc.items[files[f"{PRODUCT} - {i} caption.txt"]["id"]]["content"].decode()
        assert caption.strip()

    work = next((config.STUDIO_DIR / "work").iterdir())
    plan = EditPlan.from_dict(json.loads((work / "plan.json").read_text()))
    clips = {c.name: c for c in (analyze.probe(p) for p in sorted((work / "clips").iterdir()))}
    _, errors = validate(plan, clips, NOTES)
    assert errors == []
    notes_lines = {line.strip() for line in NOTES.splitlines()}
    for v in plan.variants:
        for s in v.segments:
            for t in s.text:
                assert t.source == "visual" or t.source in notes_lines
    assert len({v.hook for v in plan.variants}) == 3


@pytest.fixture
def pipeline(tmp_data, ffmpeg_available, monkeypatch):
    alerts = []
    import lyra.scheduler as sched
    monkeypatch.setattr(sched, "push_alert", lambda text, level="info", speak=True: alerts.append((text, level)))
    monkeypatch.setattr(phone, "configured", lambda: True)
    texts = []
    monkeypatch.setattr(phone, "text_me", lambda m: texts.append(m) or "ok")
    svc, drive, folder = _seed_drive(tmp_data)
    return svc, drive, folder, alerts, texts


def test_e2e_offline_pipeline(pipeline, tmp_data, monkeypatch):
    svc, drive, folder, alerts, texts = pipeline
    client = FakeClient(json.dumps(_canned_plan().to_dict()))
    monkeypatch.setattr(brain_instance, "_client", client)  # plan.make_plan's default client lookup

    summary = watcher.run_once(drive, now=NOW)

    assert summary == {"processed": [PRODUCT], "failed": [], "skipped": []}
    assert len(client.calls) == 1  # valid first time, no repair round
    _check_outputs(drive, svc, tmp_data)
    assert store.load(watcher.STATE_KEY, {})[folder]["status"] == "done"
    assert [a for a in alerts if "3 videos ready" in a[0]] == [(f"3 videos ready for {PRODUCT}", "info")]
    assert any("3 videos ready" in t for t in texts)


@pytest.mark.e2e
@pytest.mark.skipif(os.environ.get("LYRA_E2E") != "1" or not os.environ.get("ANTHROPIC_API_KEY"),
                    reason="needs LYRA_E2E=1 and ANTHROPIC_API_KEY (real Claude call)")
def test_e2e_real_claude(pipeline, tmp_data):
    svc, drive, folder, alerts, texts = pipeline

    summary = watcher.run_once(drive, now=NOW)

    assert summary["processed"] == [PRODUCT], summary
    _check_outputs(drive, svc, tmp_data)
    assert store.load(watcher.STATE_KEY, {})[folder]["status"] == "done"
