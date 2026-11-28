import os
import time
from pathlib import Path

import pytest

from lyra import config, store
from lyra.tools import phone
from lyra.studio import analyze, deliver, drive as drive_mod, watcher
from lyra.studio.drive import Drive, _ts
from lyra.studio.models import ClipInfo, EditPlan, Segment, TextLine, Variant
from tests.studio.fakes import FakeDownloader, FakeService
from tests.studio.media import make_clip

SETTLED = _ts("2026-01-01T01:00:00Z")


def plan(product="Widget"):
    vs = [Variant(f"angle{i}", f"Hook {i}", [Segment("a.mp4", 0, 15, text=[TextLine("Looks great in person", 0, 2, "visual")])],
                  f"Caption {i}", ["#a", "#b", "#c"]) for i in range(3)]
    return EditPlan(product, vs)


class Env:
    def __init__(self):
        self.svc = FakeService()
        self.drive = Drive(self.svc, FakeDownloader)
        self.inbox = self.drive.ensure_layout()["inbox"]
        self.plan_calls, self.render_calls, self.texts, self.alerts = [], [], [], []
        self.plan_error = None

    def product(self, name="Widget", files=(("a.mp4", "video/mp4"),), modified="2026-01-01T00:00:10Z"):
        fid = self.svc.add(name, [self.inbox], mime="application/vnd.google-apps.folder", modified=modified)
        for fname, mime in files:
            self.svc.add(fname, [fid], mime=mime, content=b"x", modified=modified)
        return fid

    def ready_names(self, product="Widget"):
        ready = self.drive.ready_folder(product)
        return sorted(f["name"] for f in self.drive.list_files(ready))


@pytest.fixture
def env(tmp_data, monkeypatch):
    e = Env()

    def fake_probe(path):
        return ClipInfo(Path(path), Path(path).name, 20.0, 30.0, 1080, 1920, 0, True)

    def fake_frames(clip, out_dir, **kw):
        return []

    def fake_plan(product, notes, clips, frames, client=None, redo_note=""):
        e.plan_calls.append({"names": [c.name for c in clips], "notes": notes, "redo_note": redo_note})
        if e.plan_error:
            raise e.plan_error
        return plan(product)

    def fake_render(variant, clips, out, work):
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(b"mp4")
        e.render_calls.append(out)
        return Path(out)

    monkeypatch.setattr(analyze, "probe", fake_probe)
    monkeypatch.setattr(analyze, "keyframes", fake_frames)
    monkeypatch.setattr(watcher, "make_plan", fake_plan)
    monkeypatch.setattr(watcher, "render_variant", fake_render)
    monkeypatch.setattr(phone, "configured", lambda: True)
    monkeypatch.setattr(phone, "text_me", lambda m: e.texts.append(m) or "ok")
    import lyra.scheduler as sched
    monkeypatch.setattr(sched, "push_alert", lambda text, level="info", speak=True: e.alerts.append((text, level)))
    return e


def test_run_once_skips_unsettled_folder(env):
    env.product()
    out = watcher.run_once(env.drive, now=_ts("2026-01-01T00:00:10Z") + 120)
    assert out["skipped"] == ["Widget"] and out["processed"] == []
    assert env.render_calls == [] and env.plan_calls == []


def test_run_once_processes_settled_folder_once(env):
    env.product()
    first = watcher.run_once(env.drive, now=SETTLED)
    second = watcher.run_once(env.drive, now=SETTLED + 600)
    assert first["processed"] == ["Widget"] and second["processed"] == []
    assert len(env.plan_calls) == 1 and len(env.render_calls) == 3
    names = env.ready_names()
    assert [n for n in names if n.endswith(".mp4")] == [f"Widget - {i}.mp4" for i in (1, 2, 3)]
    assert [n for n in names if n.endswith(".txt")] == [f"Widget - {i} caption.txt" for i in (1, 2, 3)]
    assert (config.STUDIO_DIR / "work").exists()
    plan_json = list((config.STUDIO_DIR / "work").glob("widget-*/plan.json"))
    assert len(plan_json) == 1


def test_caption_file_has_caption_blank_line_hashtags(env):
    env.product()
    watcher.run_once(env.drive, now=SETTLED)
    ready = env.drive.ready_folder("Widget")
    cap = next(f for f in env.drive.list_files(ready) if f["name"] == "Widget - 1 caption.txt")
    assert env.svc.items[cap["id"]]["content"].decode() == "Caption 0\n\n#a #b #c"


def test_run_once_ignores_photos_and_txt_as_clips(env):
    env.product(files=(("img.jpg", "image/jpeg"), ("notes.txt", "text/plain"), ("a.mp4", "video/mp4")))
    watcher.run_once(env.drive, now=SETTLED)
    assert env.plan_calls[0]["names"] == ["1-a.mp4"]
    assert env.plan_calls[0]["notes"] == "x"


def test_duplicate_clip_names_get_index_prefix(env):
    env.product(files=(("a.mp4", "video/mp4"), ("a.mp4", "video/mp4")))
    watcher.run_once(env.drive, now=SETTLED)
    names = env.plan_calls[0]["names"]
    assert names == ["1-a.mp4", "2-a.mp4"]


def test_unreadable_clip_is_skipped_and_none_left_fails(env, monkeypatch):
    def bad_probe(path):
        raise ValueError("unreadable")
    monkeypatch.setattr(analyze, "probe", bad_probe)
    env.product()
    out = watcher.run_once(env.drive, now=SETTLED)
    assert out["failed"] == ["Widget"] and env.plan_calls == []


def test_redo_txt_triggers_rerun_and_is_deleted(env):
    fid = env.product()
    watcher.run_once(env.drive, now=SETTLED)
    redo = env.svc.add("redo.txt", [fid], mime="text/plain", content=b"more energy please",
                       modified="2026-01-01T02:00:00Z")
    out = watcher.run_once(env.drive, now=_ts("2026-01-01T03:00:00Z"))
    assert out["processed"] == ["Widget"]
    assert env.plan_calls[1]["redo_note"] == "more energy please"
    assert env.plan_calls[1]["notes"] == ""
    assert redo not in env.svc.items
    assert len(env.plan_calls) == 2
    watcher.run_once(env.drive, now=_ts("2026-01-01T04:00:00Z"))
    assert len(env.plan_calls) == 2


def test_failure_retries_once_then_marks_failed(env):
    fid = env.product()
    env.plan_error = RuntimeError("boom")
    out1 = watcher.run_once(env.drive, now=SETTLED)
    assert out1["failed"] == ["Widget"]
    assert store.load("studio_state", {})[fid]["status"] == "retry"
    assert "try again" in env.texts[-1]
    watcher.run_once(env.drive, now=SETTLED + 600)
    st = store.load("studio_state", {})[fid]
    assert st["status"] == "failed" and st["attempts"] == 2
    assert "I'll try again" not in env.texts[-1]
    assert env.texts[-1].endswith("Add more clips or say 'redo Widget' to try again.")
    watcher.run_once(env.drive, now=SETTLED + 1200)
    assert len(env.plan_calls) == 2


def test_run_once_without_drive_noop_when_unconfigured(env, monkeypatch, tmp_path):
    monkeypatch.setattr(drive_mod, "TOKEN_FILE", tmp_path / "missing.json")
    assert watcher.run_once(None, now=SETTLED) == {"processed": [], "failed": [], "skipped": []}


def test_first_run_tips_sent_once(env):
    env.product("One")
    env.product("Two")
    watcher.run_once(env.drive, now=SETTLED)
    tips = [t for t in env.texts if "60 fps" in t]
    assert len(tips) == 1
    assert sum(1 for a in env.alerts if "60 fps" in a[0]) == 1
    assert store.load("studio_tips_sent", False)
    env.product("Three")
    watcher.run_once(env.drive, now=SETTLED + 600)
    assert len([t for t in env.texts if "60 fps" in t]) == 1


def test_ready_notification_texts_owner(env):
    env.product()
    watcher.run_once(env.drive, now=SETTLED)
    assert any("3 videos ready for Widget in Drive > Lyra Studio > Ready." in t for t in env.texts)
    assert ("3 videos ready for Widget", "info") in env.alerts


def test_publish_replaces_same_named_files(env, tmp_path):
    p = plan()
    vid = tmp_path / "Widget - 1.mp4"
    vid.write_bytes(b"new")
    ready = env.drive.ready_folder("Widget")
    old = env.svc.add("Widget - 1.mp4", [ready], mime="video/mp4", content=b"old")
    keep = env.svc.add("other.mp4", [ready], mime="video/mp4")
    fid = deliver.publish(env.drive, "Widget", [vid], p)
    assert fid == ready and old not in env.svc.items and keep in env.svc.items
    assert env.ready_names().count("Widget - 1.mp4") == 1


def test_notify_failed_messages(env):
    deliver.notify_failed("Widget", "boom", final=False)
    deliver.notify_failed("Widget", "boom", final=True)
    assert "I'll try again" in env.texts[0] and "I'll try again" not in env.texts[1]
    assert env.texts[1].endswith("Add more clips or say 'redo Widget' to try again.")
    assert all(level == "warn" for _, level in env.alerts)


def test_cleanup_removes_old_work_dirs(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir(), new.mkdir()
    (old / "f.txt").write_text("x")
    t = time.time()
    os.utime(old, (t - 8 * 86400,) * 2)
    os.utime(new, (t - 86400,) * 2)
    deliver.cleanup(tmp_path)
    assert not old.exists() and new.exists()


def test_process_product_with_real_probe(tmp_data, monkeypatch, ffmpeg_available, tmp_path):
    clip = make_clip(tmp_path / "c.mp4", 3, 360, 640, 30)
    svc = FakeService()
    d = Drive(svc, FakeDownloader)
    inbox = d.ensure_layout()["inbox"]
    fid = svc.add("Real", [inbox], mime="application/vnd.google-apps.folder")
    svc.add("c.mp4", [fid], mime="video/mp4", content=clip.read_bytes())
    seen = {}

    def fake_plan(product, notes, clips, frames, client=None, redo_note=""):
        seen["clips"], seen["frames"] = clips, frames
        return plan(product)

    monkeypatch.setattr(watcher, "make_plan", fake_plan)
    monkeypatch.setattr(watcher, "render_variant", lambda v, c, out, work: (Path(out).write_bytes(b"m"), Path(out))[1])
    monkeypatch.setattr(deliver, "notify_ready", lambda *a: None)
    monkeypatch.setattr(watcher, "_first_run_tips", lambda: None)
    videos = watcher.process_product(d, {"id": fid, "name": "Real", "newest_modified": 0})
    assert len(videos) == 3
    assert seen["clips"][0].width == 360 and seen["frames"]["1-c.mp4"]


def test_unsafe_names_stay_off_disk_but_kept_in_drive(env):
    product = 'Ñaña\'s "Pro": ⭐?'
    env.product(product, files=(("my:clip?.MOV", "video/quicktime"),))
    out = watcher.run_once(env.drive, now=SETTLED)
    assert out["processed"] == [product]
    assert env.plan_calls[0]["names"] == ["1-my-clip.mov"]
    assert env.ready_names(product) == sorted(
        [f"{product} - {i}.mp4" for i in (1, 2, 3)] + [f"{product} - {i} caption.txt" for i in (1, 2, 3)])
    work = config.STUDIO_DIR / "work"
    for p in work.rglob("*"):
        rel = str(p.relative_to(work))
        assert rel.isascii() and not any(c in rel for c in ':?*"<>|'), rel


def test_post_publish_failures_do_not_flip_done(env, monkeypatch):
    import lyra.scheduler as sched

    def boom(*a, **k):
        raise RuntimeError("alert down")

    monkeypatch.setattr(sched, "push_alert", boom)
    fid = env.product()
    out = watcher.run_once(env.drive, now=SETTLED)
    assert out["processed"] == ["Widget"] and out["failed"] == []
    assert store.load("studio_state", {})[fid]["status"] == "done"
    assert not any("couldn't finish" in t for t in env.texts)
    assert len(env.render_calls) == 3


def test_failure_reasons_are_short(env):
    from lyra.studio.plan import PlanError
    env.product()
    env.plan_error = PlanError(["secret detail"])
    watcher.run_once(env.drive, now=SETTLED)
    assert "the edit plan didn't pass its checks" in env.texts[-1] and "secret" not in env.texts[-1]
    env.plan_error = RuntimeError("secret detail")
    watcher.run_once(env.drive, now=SETTLED + 600)
    assert "something went wrong while editing" in env.texts[-1] and "secret" not in env.texts[-1]


def test_redo_note_read_from_google_doc(env):
    fid = env.product()
    watcher.run_once(env.drive, now=SETTLED)
    env.svc.add("redo.txt", [fid], mime="application/vnd.google-apps.document", content=b"doc feedback",
                modified="2026-01-01T02:00:00Z")
    watcher.run_once(env.drive, now=_ts("2026-01-01T03:00:00Z"))
    assert env.plan_calls[1]["redo_note"] == "doc feedback"


# --- Drive auth loss reaches the owner once a day (final review I2) ------------------------------
AUTH_MSG = "Lyra Studio lost access to Google Drive. On your PC run: python scripts/drive_auth.py"


def test_auth_failure_alerts_and_texts_once_per_day(env, monkeypatch):
    def lost():
        raise drive_mod.DriveAuthError("token expired")

    monkeypatch.setattr(env.drive, "product_folders", lost)
    day1 = _ts("2026-01-05T10:00:00Z")
    for t in (day1, day1 + 600, day1 + 3600):
        out = watcher.run_once(env.drive, now=t)
        assert out["processed"] == [] and out["failed"] == []
    assert env.texts.count(AUTH_MSG) == 1
    assert env.alerts.count((AUTH_MSG, "warn")) == 1
    watcher.run_once(env.drive, now=day1 + 86400)
    assert env.texts.count(AUTH_MSG) == 2


def test_auth_failure_mid_product_does_not_mark_it_failed(env, monkeypatch):
    fid = env.product()

    def lost(file_id, dest):
        raise drive_mod.DriveAuthError("token expired")

    monkeypatch.setattr(env.drive, "download", lost)
    out = watcher.run_once(env.drive, now=SETTLED)
    assert out["failed"] == [] and fid not in store.load("studio_state", {})
    assert env.texts == [AUTH_MSG]
    assert not any("couldn't finish" in t for t in env.texts)


# --- A hung ffmpeg goes through the normal retry path (final review I3) --------------------------
def test_ffmpeg_timeout_retries_product(env, monkeypatch):
    from lyra.studio.proc import ProcTimeout

    def hang(path):
        raise ProcTimeout("ffprobe timed out after 60 s")

    monkeypatch.setattr(analyze, "probe", hang)
    fid = env.product()
    out = watcher.run_once(env.drive, now=SETTLED)
    assert out["failed"] == ["Widget"]
    assert store.load("studio_state", {})[fid]["status"] == "retry"


# --- Self-service recovery: new files re-run a finished product (final review I5 / R19) ----------
def test_failed_product_reruns_when_clips_are_added(env):
    fid = env.product(files=(("notes.txt", "text/plain"),))  # clips still uploading on the phone
    watcher.run_once(env.drive, now=SETTLED)
    watcher.run_once(env.drive, now=SETTLED + 600)
    assert store.load("studio_state", {})[fid]["status"] == "failed"
    assert "I didn't find any videos in the folder yet" in env.texts[-1]
    env.svc.add("a.mp4", [fid], mime="video/mp4", content=b"x", modified="2026-01-01T02:00:00Z")
    out = watcher.run_once(env.drive, now=_ts("2026-01-01T02:05:00Z"))
    assert out["skipped"] == ["Widget"]  # not settled yet
    out = watcher.run_once(env.drive, now=_ts("2026-01-01T03:00:00Z"))
    assert out["processed"] == ["Widget"]
    assert store.load("studio_state", {})[fid] == {
        "status": "done", "processed_at": _ts("2026-01-01T03:00:00Z"), "attempts": 0}
    watcher.run_once(env.drive, now=_ts("2026-01-01T04:00:00Z"))
    assert len(env.plan_calls) == 1


def test_done_product_reruns_when_clips_are_added(env):
    fid = env.product()
    watcher.run_once(env.drive, now=SETTLED)
    env.svc.add("b.mp4", [fid], mime="video/mp4", content=b"x", modified="2026-01-01T02:00:00Z")
    out = watcher.run_once(env.drive, now=_ts("2026-01-01T03:00:00Z"))
    assert out["processed"] == ["Widget"]
    assert env.plan_calls[1]["names"] == ["1-a.mp4", "2-b.mp4"] and env.plan_calls[1]["redo_note"] == ""
