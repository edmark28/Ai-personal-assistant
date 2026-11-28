"""Delivery for Lyra Studio: upload finished videos to Drive Ready, notify the owner, tidy old work."""
import logging
import shutil
import time
from pathlib import Path

from ..tools import phone
from .models import EditPlan

log = logging.getLogger("lyra.studio")


def _alert(text: str, level: str) -> None:
    from ..scheduler import push_alert  # lazy: scheduler imports the watcher

    try:
        push_alert(text, level)
    except Exception as e:
        log.warning("studio alert failed: %s", e)


def _sms(message: str) -> None:
    if not phone.configured():
        return
    try:
        phone.text_me(message)
    except Exception as e:
        log.warning("studio SMS failed: %s", e)


def publish(drive, product: str, videos: list[Path], plan: EditPlan) -> str:
    """Upload each video plus its caption file to Ready/<product>, replacing same-named files."""
    folder = drive.ready_folder(product)
    uploads = []  # (local path, Drive name, mime); Drive names carry the product name, local files stay ASCII-safe
    for i, (video, variant) in enumerate(zip(videos, plan.variants), 1):
        video = Path(video)
        caption = video.with_name(f"{video.stem}-caption.txt")
        caption.write_text(f"{variant.caption}\n\n{' '.join(variant.hashtags)}", encoding="utf-8")
        uploads += [(video, f"{product} - {i}.mp4", "video/mp4"),
                    (caption, f"{product} - {i} caption.txt", "text/plain")]
    names = {n for _, n, _ in uploads}
    for f in drive.list_files(folder):
        if f["name"] in names:
            drive.delete(f["id"])
    for path, name, mime in uploads:
        drive.upload(path, folder, mime, name=name)
    return folder


def notify_ready(product: str, n: int) -> None:
    _alert(f"{n} videos ready for {product}", "info")
    _sms(f"{n} videos ready for {product} in Drive > Lyra Studio > Ready.")


def notify_failed(product: str, reason: str, final: bool) -> None:
    again = f" Add more clips or say 'redo {product}' to try again." if final else " I'll try again."
    _alert(f"Couldn't finish the videos for {product}: {reason}.{again}", "warn")
    _sms(f"I couldn't finish the videos for {product} ({reason}).{again}")


def cleanup(work_root: Path, days: int = 7) -> None:
    work_root = Path(work_root)
    if not work_root.exists():
        return
    cutoff = time.time() - days * 86400
    for d in work_root.iterdir():
        try:
            if d.is_dir() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
        except OSError as e:
            log.warning("studio cleanup of %s failed: %s", d, e)
