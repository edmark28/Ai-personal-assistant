"""Chat-facing Lyra Studio helpers: what's ready/waiting/failed, and asking for a re-edit."""
import difflib
import logging
import tempfile
from pathlib import Path

from .. import config, store
from . import drive as drive_mod

log = logging.getLogger("lyra.studio")
STATE_KEY = "studio_state"
NOT_LINKED = "Lyra Studio isn't linked to Google Drive yet. Run scripts/drive_auth.py on the PC first."


def summary() -> dict:
    """Product names grouped by pipeline state. Never raises: these results are spoken."""
    if not drive_mod.configured():
        return {"configured": False, "message": NOT_LINKED}
    try:
        folders = drive_mod.Drive().product_folders()
    except Exception:
        log.exception("studio: status lookup failed")
        return {"configured": False, "message": "I couldn't reach Google Drive just now."}
    state = store.load(STATE_KEY, {})
    out = {"configured": True, "done": [], "waiting": [], "failed": []}
    for f in sorted(folders, key=lambda f: f["name"]):
        st = state.get(f["id"], {}).get("status")
        out["done" if st == "done" else "failed" if st == "failed" else "waiting"].append(f["name"])
    return out


def request_redo(product: str, note: str = "") -> str:
    """Drop a redo.txt into the product's Inbox folder; the watcher re-edits it on its next pass."""
    if not drive_mod.configured():
        return NOT_LINKED
    try:
        drive = drive_mod.Drive()
        folders = drive.product_folders()
        match = next((f for f in folders if f["name"].lower() == product.strip().lower()), None)
        if match is None:
            names = [f["name"] for f in folders]
            close = difflib.get_close_matches(product, names, n=3, cutoff=0.4) or names[:5]
            hint = f" Did you mean {', '.join(close)}?" if close else " The Inbox has no products right now."
            return f"I couldn't find a product called {product}.{hint}"
        for old in drive.list_files(match["id"]):
            if old["name"].lower() == drive_mod.REDO_NAME:
                drive.delete(old["id"])
        config.STUDIO_DIR.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=config.STUDIO_DIR) as tmp:
            path = Path(tmp) / drive_mod.REDO_NAME
            path.write_text(note.strip() or "\n", encoding="utf-8")
            drive.upload(path, match["id"], "text/plain", name=drive_mod.REDO_NAME)
    except Exception:
        log.exception("studio: redo request failed")
        return "I couldn't send that redo request to Google Drive just now. Please try again in a bit."
    extra = f" with your note: {note.strip()}" if note.strip() else ""
    return f"Okay, I'll re-edit the {match['name']} videos{extra}. They'll be in Ready within about 15 minutes."
