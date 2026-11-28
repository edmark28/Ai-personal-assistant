"""Google Drive client for Lyra Studio: Inbox/Ready layout, notes, downloads, uploads.

One-time setup: enable the Google Drive API on the same Cloud project as Calendar and run
`python scripts/drive_auth.py`.
"""
import logging
from datetime import datetime
from pathlib import Path

from .. import config, store
from ..tools import gcal

SCOPES = ["https://www.googleapis.com/auth/drive"]
CLIENT_FILE = gcal.CLIENT_FILE
TOKEN_FILE = config.DATA_DIR / "google_drive_token.json"

FOLDER_MIME = "application/vnd.google-apps.folder"
GDOC_MIME = "application/vnd.google-apps.document"
VIDEO_PREFIX = "video/"
VIDEO_MIMES = VIDEO_PREFIX  # match with mime.startswith(VIDEO_MIMES)
REDO_NAME = "redo.txt"
ROOT_NAME, INBOX_NAME, READY_NAME = "Lyra Studio", "Inbox", "Ready"
IDS_KEY = "studio_drive_ids"
_FIELDS = "files(id,name,mimeType,modifiedTime),nextPageToken"
RELINK = "On your PC run: python scripts/drive_auth.py"

log = logging.getLogger("lyra.studio")


class DriveAuthError(RuntimeError):
    """Drive access is gone (expired/revoked token, no refresh token, 401); only re-linking on the PC fixes it."""


def _status(e: Exception) -> int | None:
    return getattr(getattr(e, "resp", None), "status", None)


def _auth_error(e: Exception) -> DriveAuthError | None:
    """A DriveAuthError for exceptions that mean the token no longer works, else None."""
    if type(e).__name__ == "RefreshError" or _status(e) == 401 or "invalid_grant" in str(e):
        return DriveAuthError(f"Google Drive access was lost ({type(e).__name__}: {e}). {RELINK}")
    return None


def configured() -> bool:
    return TOKEN_FILE.exists()


def authorize() -> None:
    """Interactive browser login (run once from scripts/drive_auth.py)."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_FILE), SCOPES)
    creds = flow.run_local_server(port=0)
    TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")


def _service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    if not configured():
        raise RuntimeError("Google Drive isn't linked yet. Run scripts/drive_auth.py.")
    try:
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    except ValueError as e:  # e.g. the saved token has no refresh_token
        raise DriveAuthError(f"The saved Google Drive token is unusable ({e}). {RELINK}") from e
    if not creds.valid:
        if not creds.refresh_token:
            raise DriveAuthError(f"The saved Google Drive token has expired and cannot be refreshed. {RELINK}")
        try:
            creds.refresh(Request())
        except Exception as e:
            raise (_auth_error(e) or e) from e
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _real_downloader(fh, request):
    from googleapiclient.http import MediaIoBaseDownload

    return MediaIoBaseDownload(fh, request)


def _ts(rfc3339: str) -> float:
    return datetime.fromisoformat(rfc3339.replace("Z", "+00:00")).timestamp()


def _quote(name: str) -> str:
    return name.replace("\\", "\\\\").replace("'", "\\'")


class _Chunk:
    """Adapts a downloader's next_chunk() to the execute() interface so _exec can guard it."""

    def __init__(self, dl):
        self.execute = dl.next_chunk


class Drive:
    def __init__(self, service=None, downloader=None):
        self._svc = service
        self._downloader = downloader or _real_downloader

    @property
    def svc(self):
        if self._svc is None:
            self._svc = _service()
        return self._svc

    def _exec(self, request):
        """request.execute(), turning token failures (which can surface on any call) into DriveAuthError."""
        try:
            return request.execute()
        except Exception as e:
            auth = _auth_error(e)
            if auth:
                raise auth from e
            raise

    def _list(self, q: str) -> list[dict]:
        out, token = [], None
        while True:
            resp = self._exec(self.svc.files().list(q=q, fields=_FIELDS, pageToken=token))
            out += resp.get("files", [])
            token = resp.get("nextPageToken")
            if not token:
                return out

    def _find_folder(self, parent: str, name: str) -> str | None:
        q = f"'{parent}' in parents and trashed = false and mimeType = '{FOLDER_MIME}' and name = '{_quote(name)}'"
        hits = self._list(q)
        return hits[0]["id"] if hits else None

    def _folder(self, parent: str, name: str) -> str:
        found = self._find_folder(parent, name)
        if found:
            return found
        body = {"name": name, "mimeType": FOLDER_MIME, "parents": [parent]}
        return self._exec(self.svc.files().create(body=body, fields="id"))["id"]

    def ensure_layout(self) -> dict[str, str]:
        cached = store.load(IDS_KEY, {})
        if all(k in cached for k in ("root", "inbox", "ready")):
            return cached
        root = self._folder("root", ROOT_NAME)
        ids = {"root": root, "inbox": self._folder(root, INBOX_NAME), "ready": self._folder(root, READY_NAME)}
        store.save(IDS_KEY, ids)
        return ids

    def _in_layout(self, key: str, fn):
        """fn(cached folder id); on a 404 (folder deleted or recreated) forget the cache and rebuild it once."""
        try:
            return fn(self.ensure_layout()[key])
        except Exception as e:
            if _status(e) != 404:
                raise
            log.warning("studio: cached Drive folder ids are stale; looking them up again")
            store.save(IDS_KEY, {})
            return fn(self.ensure_layout()[key])

    def list_files(self, folder_id: str) -> list[dict]:
        return self._list(f"'{folder_id}' in parents and trashed = false")

    def product_folders(self) -> list[dict]:
        out = []
        for f in self._in_layout("inbox", self.list_files):
            if f["mimeType"] != FOLDER_MIME:
                continue
            times = [_ts(c["modifiedTime"]) for c in self.list_files(f["id"])]
            out.append({"id": f["id"], "name": f["name"], "newest_modified": max(times, default=_ts(f["modifiedTime"]))})
        return out

    def download(self, file_id: str, dest: Path) -> Path:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        request = self.svc.files().get_media(fileId=file_id)
        with dest.open("wb") as fh:
            dl = self._downloader(fh, request)
            done = False
            while not done:
                _, done = self._exec(_Chunk(dl))
        return dest

    def read_text(self, f: dict) -> str:
        """Text of a .txt file, or of a Google Doc exported as plain text."""
        if f["mimeType"] == GDOC_MIME:
            raw = self._exec(self.svc.files().export_media(fileId=f["id"], mimeType="text/plain"))
        else:
            raw = self._exec(self.svc.files().get_media(fileId=f["id"]))
        return (raw.decode("utf-8-sig", "replace") if isinstance(raw, bytes) else str(raw)).strip()

    def read_notes(self, folder_id: str) -> str:
        parts = []
        for f in sorted(self.list_files(folder_id), key=lambda f: f["name"]):
            if f["name"].lower() == REDO_NAME:
                continue
            if f["mimeType"] != GDOC_MIME and not f["name"].lower().endswith(".txt"):
                continue
            text = self.read_text(f)
            if text:
                parts.append(text)
        return "\n\n".join(parts)

    def ready_folder(self, product: str) -> str:
        return self._in_layout("ready", lambda ready: self._folder(ready, product))

    def upload(self, path: Path, folder_id: str, mime: str, name: str | None = None) -> str:
        from googleapiclient.http import MediaFileUpload

        path = Path(path)
        media = MediaFileUpload(str(path), mimetype=mime, resumable=True)
        body = {"name": name or path.name, "parents": [folder_id]}
        return self._exec(self.svc.files().create(body=body, media_body=media, fields="id"))["id"]

    def delete(self, file_id: str) -> None:
        self._exec(self.svc.files().delete(fileId=file_id))
