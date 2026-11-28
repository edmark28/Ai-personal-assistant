"""Lyra Studio pipeline: watch the Drive inbox, edit each settled product folder, deliver to Ready."""
import json
import logging
import re
import shutil
import time
from pathlib import Path

from .. import config, store
from ..tools import phone
from . import analyze, deliver
from . import drive as drive_mod
from .models import slugify
from .plan import PlanError, make_plan
from .render import render_variant

log = logging.getLogger("lyra.studio")

STATE_KEY = "studio_state"
TIPS_KEY = "studio_tips_sent"
AUTH_ALERT_KEY = "studio_auth_alert_day"
AUTH_LOST = f"Lyra Studio lost access to Google Drive. {drive_mod.RELINK}"
MAX_ATTEMPTS = 2

FIRST_RUN_TIPS = (
    "Lyra Studio tips for better clips: film at 60 fps if you can (it unlocks slow motion), use soft light "
    "and a plain background, and hold each shot steady for 3-5 seconds. For every product film a close-up, "
    "the product in use and an unboxing. Add a notes .txt file to the product folder with its features and "
    "why it's legit."
)


class NoClipsError(RuntimeError):
    """The folder has no readable video yet (often: clips are still uploading from the phone)."""


def _first_run_tips() -> None:
    if store.load(TIPS_KEY, False):
        return
    store.save(TIPS_KEY, True)
    deliver._alert(FIRST_RUN_TIPS, "info")
    deliver._sms(FIRST_RUN_TIPS)


def _download_clips(drive, folder_id: str, clips_dir: Path) -> list[Path]:
    videos = [f for f in drive.list_files(folder_id) if f["mimeType"].startswith(drive_mod.VIDEO_MIMES)]
    videos.sort(key=lambda f: (f["name"], f["id"]))
    paths = []
    for i, f in enumerate(videos, 1):
        stem, suffix = Path(f["name"]).stem, Path(f["name"]).suffix.lower()
        suffix = re.sub(r"[^a-z0-9.]", "", suffix)
        paths.append(drive.download(f["id"], clips_dir / f"{i}-{slugify(stem)}{suffix}"))
    return paths


def process_product(drive, folder: dict, client=None, redo_note: str = "") -> list[Path]:
    name = folder["name"]
    work = config.STUDIO_DIR / "work" / f"{slugify(name)}-{folder['id'][:6]}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)

    clips, frames = [], {}
    for path in _download_clips(drive, folder["id"], work / "clips"):
        try:
            clip = analyze.probe(path)
        except ValueError as e:
            log.warning("studio: skipping unreadable clip %s: %s", path.name, e)
            continue
        clips.append(clip)
        frames[clip.name] = analyze.keyframes(clip, work / "frames" / path.stem)
    if not clips:
        raise NoClipsError("no usable video clips in the folder")

    notes = drive.read_notes(folder["id"])
    plan = make_plan(name, notes, clips, frames, client=client, redo_note=redo_note)
    (work / "plan.json").write_text(json.dumps(plan.to_dict(), indent=2), encoding="utf-8")

    by_name = {c.name: c for c in clips}
    videos = []
    for i, variant in enumerate(plan.variants[:config.STUDIO_VARIANTS], 1):
        out = work / "out" / f"{i}.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        videos.append(render_variant(variant, by_name, out, work / f"render{i}"))
    deliver.publish(drive, name, videos, plan)
    return videos


def _redo_file(drive, folder_id: str) -> dict | None:
    return next((f for f in drive.list_files(folder_id) if f["name"].lower() == drive_mod.REDO_NAME), None)


def _after_publish(drive, name: str, n: int, redo: dict | None) -> None:
    """Best-effort follow-ups once videos are safely in Ready: log failures, never retry the product."""
    for step in (lambda: deliver.notify_ready(name, n),
                 lambda: redo and drive.delete(redo["id"]),
                 _first_run_tips):
        try:
            step()
        except Exception:
            log.exception("studio: post-publish step failed for %s", name)


def _reason(e: Exception) -> str:
    if isinstance(e, NoClipsError):
        return "I didn't find any videos in the folder yet"
    if isinstance(e, PlanError):
        return "the edit plan didn't pass its checks"
    return "something went wrong while editing"


def _notify_auth_lost(now: float) -> None:
    """Alert + SMS at most once a calendar day: the owner must re-link Drive on the PC."""
    day = time.strftime("%Y-%m-%d", time.localtime(now))
    if store.load(AUTH_ALERT_KEY, "") == day:
        return
    store.save(AUTH_ALERT_KEY, day)
    deliver._alert(AUTH_LOST, "warn")
    deliver._sms(AUTH_LOST)


def run_once(drive=None, now: float | None = None) -> dict:
    summary = {"processed": [], "failed": [], "skipped": []}
    if drive is None:
        if not drive_mod.configured():
            return summary
        drive = drive_mod.Drive()
    now = time.time() if now is None else now
    try:
        _run_folders(drive, now, summary)
    except drive_mod.DriveAuthError:
        log.exception("studio: Google Drive access lost")
        _notify_auth_lost(now)
        return summary
    deliver.cleanup(config.STUDIO_DIR / "work")
    return summary


def _run_folders(drive, now: float, summary: dict) -> None:
    state = store.load(STATE_KEY, {})
    for folder in drive.product_folders():
        fid, name = folder["id"], folder["name"]
        if folder["newest_modified"] > now - config.STUDIO_SETTLE_MIN * 60:
            summary["skipped"].append(name)
            continue
        st = state.get(fid)
        redo = _redo_file(drive, fid) if st else None
        if redo and st["status"] != "retry" and drive_mod._ts(redo["modifiedTime"]) <= st["processed_at"]:
            redo = None
        newer_files = st and folder["newest_modified"] > st["processed_at"]  # owner added or replaced files
        if st and st["status"] in ("done", "failed") and not redo and not newer_files:
            summary["skipped"].append(name)
            continue
        attempts = st["attempts"] if st and st["status"] == "retry" else 0
        try:
            note = drive.read_text(redo) if redo else ""
            videos = process_product(drive, folder, redo_note=note)
            state[fid] = {"status": "done", "processed_at": now, "attempts": 0}
            summary["processed"].append(name)
            _after_publish(drive, name, len(videos), redo)
        except drive_mod.DriveAuthError:
            raise  # not this product's fault: leave its state alone and tell the owner to re-link
        except Exception as e:
            log.exception("studio: processing %s failed", name)
            attempts += 1
            final = attempts >= MAX_ATTEMPTS
            state[fid] = {"status": "failed" if final else "retry", "processed_at": now, "attempts": attempts}
            summary["failed"].append(name)
            deliver.notify_failed(name, _reason(e), final)
        store.save(STATE_KEY, state)
