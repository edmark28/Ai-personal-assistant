import pytest

from lyra import store
from lyra.studio import drive as drive_mod, status
from lyra.studio.drive import Drive
from tests.studio.fakes import FakeDownloader, FakeService

FOLDER = "application/vnd.google-apps.folder"


@pytest.fixture
def env(tmp_data, monkeypatch):
    monkeypatch.setattr(drive_mod, "TOKEN_FILE", tmp_data / "token.json")
    (tmp_data / "token.json").write_text("{}")
    svc = FakeService()
    d = Drive(svc, FakeDownloader)
    monkeypatch.setattr(drive_mod, "Drive", lambda: d)
    inbox = d.ensure_layout()["inbox"]
    ids = {n: svc.add(n, [inbox], mime=FOLDER) for n in ("Air Fryer", "Lamp", "Mug", "Desk Fan", "New Thing")}
    return svc, d, ids


def test_summary_groups_by_state(env):
    svc, d, ids = env
    store.save("studio_state", {
        ids["Air Fryer"]: {"status": "done", "processed_at": 1, "attempts": 0},
        ids["Lamp"]: {"status": "failed", "processed_at": 1, "attempts": 2},
        ids["Mug"]: {"status": "retry", "processed_at": 1, "attempts": 1},
        "gone": {"status": "done", "processed_at": 1, "attempts": 0},
    })
    s = status.summary()
    assert s["configured"] is True
    assert s["done"] == ["Air Fryer"]
    assert s["failed"] == ["Lamp"]
    assert s["waiting"] == ["Desk Fan", "Mug", "New Thing"]


def test_summary_not_configured(tmp_data, monkeypatch):
    monkeypatch.setattr(drive_mod, "TOKEN_FILE", tmp_data / "missing.json")
    assert status.summary()["configured"] is False


def test_summary_drive_error_is_friendly(env, monkeypatch):
    monkeypatch.setattr(drive_mod, "Drive", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    s = status.summary()
    assert s["configured"] is False and "boom" not in str(s)


def test_request_redo_matches_case_insensitively_and_uploads_note(env):
    svc, d, ids = env
    msg = status.request_redo("air fryer", "shorter")
    assert "Air Fryer" in msg
    redo = [f for f in d.list_files(ids["Air Fryer"]) if f["name"] == "redo.txt"]
    assert len(redo) == 1
    assert svc.items[redo[0]["id"]]["content"] == b"shorter"


def test_request_redo_unknown_product_lists_options(env):
    msg = status.request_redo("Air Fryers Deluxe", "")
    assert "couldn't find a product called Air Fryers Deluxe" in msg
    assert "Air Fryer" in msg


def test_request_redo_drive_error_is_spoken(env, monkeypatch):
    monkeypatch.setattr(drive_mod, "Drive", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    msg = status.request_redo("x")
    assert "boom" not in msg and "couldn't" in msg


def test_tools_registered():
    from lyra.tools import BY_NAME

    assert "studio_status" in BY_NAME and "studio_redo" in BY_NAME
