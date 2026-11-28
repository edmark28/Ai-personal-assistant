from datetime import datetime

from lyra import store
from lyra.studio import drive as drive_mod
from lyra.studio.drive import Drive
from tests.studio.fakes import GDOC, FOLDER, FakeDownloader, FakeService


def make(page_size=100):
    svc = FakeService(page_size)
    return svc, Drive(svc, downloader=FakeDownloader)


def test_ensure_layout_creates_once(tmp_data):
    svc, d = make()
    first = d.ensure_layout()
    second = Drive(svc, downloader=FakeDownloader).ensure_layout()
    assert set(first) == {"root", "inbox", "ready"} and first == second
    assert len(svc.created) == 3
    assert store.load("studio_drive_ids", {}) == first


def test_ensure_layout_reuses_existing_folders_without_cache(tmp_data):
    svc, d = make()
    root = svc.add("Lyra Studio", ["root"], FOLDER)
    inbox = svc.add("Inbox", [root], FOLDER)
    ids = d.ensure_layout()
    assert ids["root"] == root and ids["inbox"] == inbox
    assert len(svc.created) == 1  # only Ready


def test_product_folders_reports_newest_child_time(tmp_data):
    svc, d = make()
    inbox = d.ensure_layout()["inbox"]
    p = svc.add("Mug", [inbox], FOLDER)
    svc.add("a.mp4", [p], "video/mp4", modified="2026-03-01T10:00:00Z")
    svc.add("b.mp4", [p], "video/mp4", modified="2026-03-02T10:00:00Z")
    svc.add("stray.mp4", [inbox], "video/mp4")  # not a folder: ignored
    out = d.product_folders()
    assert [f["name"] for f in out] == ["Mug"]
    assert out[0]["newest_modified"] == datetime.fromisoformat("2026-03-02T10:00:00+00:00").timestamp()


def test_list_files_paginates(tmp_data):
    svc, d = make(page_size=2)
    folder = svc.add("P", ["x"], FOLDER)
    for i in range(5):
        svc.add(f"c{i}.mp4", [folder], "video/mp4")
    assert len(d.list_files(folder)) == 5


def test_read_notes_merges_txt_and_google_doc_skips_redo(tmp_data):
    svc, d = make()
    f = svc.add("P", ["x"], FOLDER)
    svc.add("notes.txt", [f], "text/plain", b"Sealed box")
    svc.add("Condition", [f], GDOC, b"Used 2 weeks")
    svc.add(drive_mod.REDO_NAME, [f], "text/plain", b"x")
    notes = d.read_notes(f)
    assert "Sealed box" in notes and "Used 2 weeks" in notes
    assert "x" not in notes.replace("Sealed box", "").replace("Used 2 weeks", "")


def test_read_notes_empty_when_only_videos(tmp_data):
    svc, d = make()
    f = svc.add("P", ["x"], FOLDER)
    svc.add("a.mp4", [f], "video/mp4", b"vid")
    assert d.read_notes(f) == ""


def test_download_ready_folder_upload_delete(tmp_data, tmp_path):
    svc, d = make()
    ready = d.ensure_layout()["ready"]
    fid = svc.add("a.mp4", [ready], "video/mp4", b"hello")
    assert d.download(fid, tmp_path / "out" / "a.mp4").read_bytes() == b"hello"
    pf = d.ready_folder("Mug")
    assert d.ready_folder("Mug") == pf
    src = tmp_path / "v.mp4"
    src.write_bytes(b"data")
    up = d.upload(src, pf, "video/mp4")
    assert svc.items[up]["parents"] == [pf] and svc.items[up]["content"] == b"data"
    d.delete(up)
    assert up not in svc.items


def test_read_text_exports_google_doc_and_reads_plain(tmp_data):
    svc = FakeService()
    d = Drive(svc, FakeDownloader)
    f = d.ensure_layout()["inbox"]
    doc = svc.add("a", [f], mime=GDOC, content=b"\xef\xbb\xbfdoc text ")
    txt = svc.add("b.txt", [f], mime="text/plain", content=b" plain ")
    assert d.read_text({"id": doc, "mimeType": GDOC}) == "doc text"
    assert d.read_text({"id": txt, "mimeType": "text/plain"}) == "plain"


def test_upload_name_override(tmp_data, tmp_path):
    svc = FakeService()
    d = Drive(svc, FakeDownloader)
    f = d.ensure_layout()["inbox"]
    src = tmp_path / "1.mp4"
    src.write_bytes(b"v")
    fid = d.upload(src, f, "video/mp4", name="Raw: Name - 1.mp4")
    assert svc.items[fid]["name"] == "Raw: Name - 1.mp4"
