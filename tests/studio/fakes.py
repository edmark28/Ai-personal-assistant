"""In-memory stand-in for the Google Drive v3 service, shared by studio tests.

Files are dicts: id, name, mimeType, parents, modifiedTime (RFC3339 string), content (bytes).
Only the query forms the studio code emits are parsed:
  '<id>' in parents and trashed = false [and mimeType = '<m>'] [and name = '<n>']
"""
import itertools
import re
from types import SimpleNamespace

FOLDER = "application/vnd.google-apps.folder"
GDOC = "application/vnd.google-apps.document"


class FakeHttpError(Exception):
    """Looks like googleapiclient.errors.HttpError to the studio code: has .resp.status."""

    def __init__(self, status: int):
        super().__init__(f"HTTP {status}")
        self.resp = SimpleNamespace(status=status)


class _Req:
    def __init__(self, fn):
        self._fn = fn

    def execute(self):
        return self._fn()


class FakeDownloader:
    """Drop-in for MediaIoBaseDownload: Drive(service, downloader=FakeDownloader)."""

    def __init__(self, fh, request):
        self._fh, self._request = fh, request

    def next_chunk(self):
        self._fh.write(self._request.execute())
        return None, True


class _Files:
    def __init__(self, svc):
        self._s = svc

    def list(self, q="", fields=None, pageToken=None, pageSize=None, **_):
        def run():
            s = self._s
            parent = re.search(r"'([^']+)' in parents", q).group(1)
            if s.fail_with:
                raise s.fail_with
            if parent != "root" and parent not in s.items:
                raise FakeHttpError(404)  # what Drive does for a deleted parent id
            mime = re.search(r"mimeType = '([^']+)'", q)
            name = re.search(r"name = '((?:[^'\\]|\\.)*)'", q)
            rows = [f for f in s.items.values()
                    if parent in f["parents"] and not f.get("trashed")
                    and (not mime or f["mimeType"] == mime.group(1))
                    and (not name or f["name"] == name.group(1).replace("\\'", "'"))]
            rows.sort(key=lambda f: f["id"])
            start = int(pageToken or 0)
            page = rows[start:start + s.page_size]
            out = {"files": [{k: f[k] for k in ("id", "name", "mimeType", "modifiedTime")} for f in page]}
            if start + s.page_size < len(rows):
                out["nextPageToken"] = str(start + s.page_size)
            return out
        return _Req(run)

    def create(self, body=None, media_body=None, fields=None, **_):
        def run():
            s = self._s
            if any(p != "root" and p not in s.items for p in body.get("parents", [])):
                raise FakeHttpError(404)
            fid = f"id{next(s._ids)}"
            content = b""
            if media_body is not None:
                content = media_body.getbytes(0, media_body.size())
            rec = {"id": fid, "name": body["name"], "mimeType": body.get("mimeType", "application/octet-stream"),
                   "parents": list(body.get("parents", [])), "modifiedTime": s.now(), "content": content}
            s.items[fid] = rec
            s.created.append(fid)
            return {k: rec[k] for k in ("id", "name", "mimeType", "modifiedTime")}
        return _Req(run)

    def get_media(self, fileId, **_):
        return _Req(lambda: self._s.items[fileId]["content"])

    def export_media(self, fileId, mimeType, **_):
        def run():
            f = self._s.items[fileId]
            if f["mimeType"] != GDOC:
                raise ValueError("only Google Docs can be exported")
            return f["content"]
        return _Req(run)

    def delete(self, fileId, **_):
        def run():
            self._s.items.pop(fileId)
            return ""
        return _Req(run)


class FakeService:
    def __init__(self, page_size=100):
        self.items: dict[str, dict] = {}
        self.created: list[str] = []
        self.page_size = page_size
        self.fail_with: Exception | None = None  # raised by every list() call when set
        self._ids = itertools.count(1)
        self._clock = itertools.count(1)

    def now(self) -> str:
        return f"2026-01-01T00:00:{next(self._clock):02d}Z"

    def files(self):
        return _Files(self)

    def add(self, name, parents, mime="application/octet-stream", content=b"", modified=None) -> str:
        fid = f"id{next(self._ids)}"
        self.items[fid] = {"id": fid, "name": name, "mimeType": mime, "parents": list(parents),
                           "modifiedTime": modified or self.now(), "content": content}
        return fid
