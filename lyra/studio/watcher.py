"""Lyra Studio pipeline: watch the Drive inbox, edit each settled product folder, deliver to Ready."""
import json
import logging
import shutil
import time
from pathlib import Path

from .. import config, store
from ..tools import phone
from . import analyze, deliver
from . import drive as drive_mod
from .models import slugify
from .plan import make_plan
from .render import render_variant

log = logging.getLogger("lyra.studio")

STATE_KEY = "studio_state"
TIPS_KEY = "studio_tips_sent"
MAX_ATTEMPTS = 2

FIRST_RUN_TIPS = (
    "Lyra Studio tips for better clips: film at 60 fps if you can (it unlocks slow motion), use soft light "
    "and a plain background, and hold each shot steady for 3-5 seconds. For every product film a close-up, "
    "the product in use and an unboxing. Add a notes .txt file to the product folder with its features and "
    "why it's legit."
)


def _first_run_tips() -> None:
    if store.load(TIPS_KEY, False):
        return
    store.save(TIPS_KEY, True)
    from ..scheduler import push_alert  # lazy: scheduler imports this module

    push_alert(FIRST_RUN_TIPS, "info")
    if phone.configured():
        try:
            phone.text_me(FIRST_RUN_TIPS)
        except Exception as e:
            log.warning("studio tips SMS failed: %s", e)


def _download_clips(drive, folder_id: str, clips_dir: Path) -> list[Path]:
    videos = [f for f in drive.list_files(folder_id) if f["mimeType"].startswith(drive_mod.VIDEO_MIMES)]
    videos.sort(key=lambda f: (f["name"], f["id"]))
    seen: set[str] = set()
    paths = []
    for i, f in enumerate(videos, 1):
        name = f["name"].replace("/", "_").replace("\\", "_")
        if name in seen:
            name = f"{i}-{name}"
        seen.add(name)
        paths.append(drive.download(f["id"], clips_dir / name))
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
        raise RuntimeError("no usable video clips in the folder")

    notes = drive.read_notes(folder["id"])
    plan = make_plan(name, notes, clips, frames, client=client, redo_note=redo_note)
    (work / "plan.json").write_text(json.dumps(plan.to_dict(), indent=2), encoding="utf-8")

    by_name = {c.name: c for c in clips}
    safe = name.replace("/", "_").replace("\\", "_")
    videos = []
    for i, variant in enumerate(plan.variants[:config.STUDIO_VARIANTS], 1):
        out = work / "out" / f"{safe} - {i}.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        videos.append(render_variant(variant, by_name, out, work / f"render{i}"))
    deliver.publish(drive, name, videos, plan)
    deliver.notify_ready(name, len(videos))
    _first_run_tips()
    return videos


def _redo_file(drive, folder_id: str) -> dict | None:
    return next((f for f in drive.list_files(folder_id) if f["name"].lower() == drive_mod.REDO_NAME), None)


def _read_text(drive, file_id: str) -> str:
    raw = drive.svc.files().get_media(fileId=file_id).execute()
    return (raw.decode("utf-8-sig", "replace") if isinstance(raw, bytes) else str(raw)).strip()


def run_once(drive=None, now: float | None = None) -> dict:
    summary = {"processed": [], "failed": [], "skipped": []}
    if drive is None:
        if not drive_mod.configured():
            return summary
        drive = drive_mod.Drive()
    now = time.time() if now is None else now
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
        if st and st["status"] in ("done", "failed") and not redo:
            summary["skipped"].append(name)
            continue
        attempts = st["attempts"] if st and st["status"] == "retry" else 0
        try:
            note = _read_text(drive, redo["id"]) if redo else ""
            process_product(drive, folder, redo_note=note)
            if redo:
                drive.delete(redo["id"])
            state[fid] = {"status": "done", "processed_at": now, "attempts": 0}
            summary["processed"].append(name)
        except Exception as e:
            log.exception("studio: processing %s failed", name)
            attempts += 1
            final = attempts >= MAX_ATTEMPTS
            state[fid] = {"status": "failed" if final else "retry", "processed_at": now, "attempts": attempts}
            summary["failed"].append(name)
            deliver.notify_failed(name, str(e) or type(e).__name__, final)
        store.save(STATE_KEY, state)

    deliver.cleanup(config.STUDIO_DIR / "work")
    return summary
