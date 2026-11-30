"""Tests for phone access: who gets in, who doesn't. Run: python -m pytest tests"""
import time

import pytest
from fastapi.testclient import TestClient

from lyra import access, config, store
from lyra.server import app

PC = {"client": ("127.0.0.1", 50000), "base_url": "http://127.0.0.1:8765"}
PHONE = {"client": ("192.168.1.50", 50000), "base_url": "http://192.168.1.10:8765"}
GOOD = "correct horse battery"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "PHONE_ACCESS", True)
    monkeypatch.setattr(config, "LYRA_PASSWORD", GOOD)
    monkeypatch.setattr(config, "HOST", "0.0.0.0")
    access._fails.clear()


def client(who: dict) -> TestClient:
    return TestClient(app, follow_redirects=False, **who)


def login(c: TestClient, password: str = GOOD):
    return c.post("/login", json={"password": password})


def test_pc_needs_no_password_even_when_phone_access_is_off(monkeypatch):
    monkeypatch.setattr(config, "PHONE_ACCESS", False)
    r = client(PC).get("/api/config")
    assert r.status_code == 200 and r.json()["remote"] is False


def test_phone_refused_when_phone_access_off_or_password_weak(monkeypatch):
    monkeypatch.setattr(config, "PHONE_ACCESS", False)
    r = client(PHONE).get("/")
    assert r.status_code == 403 and "PHONE_ACCESS" in r.text
    monkeypatch.setattr(config, "PHONE_ACCESS", True)
    monkeypatch.setattr(config, "LYRA_PASSWORD", "short")
    r = client(PHONE).get("/login")
    assert r.status_code == 403 and "LYRA_PASSWORD" in r.text


def test_rebinding_style_request_from_pc_is_not_trusted(monkeypatch):
    """A page on evil.example resolving to 127.0.0.1 must not get the PC's free pass."""
    monkeypatch.setattr(config, "PHONE_ACCESS", False)
    c = TestClient(app, client=("127.0.0.1", 50000), base_url="http://evil.example:8765")
    assert c.get("/api/creator").status_code == 403


def test_phone_must_log_in():
    c = client(PHONE)
    r = c.get("/")
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert c.get("/api/creator").status_code == 401
    assert c.get("/login").status_code == 200
    assert c.get("/static/hud.css").status_code == 200  # app code is public, data is not
    assert c.get("/manifest.webmanifest").json()["display"] == "standalone"


def test_login_gives_a_working_session():
    c = client(PHONE)
    r = login(c)
    assert r.status_code == 200 and access.COOKIE in r.cookies
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    me = c.get("/api/config")
    assert me.status_code == 200 and me.json()["remote"] is True
    assert c.get("/").status_code == 200
    c.post("/logout")
    assert c.get("/api/config").status_code == 401


def test_wrong_password_and_lockout():
    c = client(PHONE)
    for _ in range(access.MAX_FAILS):
        assert login(c, "nope").status_code == 401
    assert login(c).status_code == 429  # even the right password, while locked
    later = time.time() + access.FAIL_WINDOW + 1
    assert access.check_password("192.168.1.50", GOOD, now=later) == "ok"


def test_forged_expired_and_stale_sessions_are_rejected(monkeypatch):
    c = client(PHONE)
    c.cookies.set(access.COOKIE, "9999999999.abcd.deadbeef")
    assert c.get("/api/config").status_code == 401
    old = access.make_token(now=time.time() - (access.SESSION_DAYS + 1) * 86400)
    assert not access.valid_token(old)
    token = access.make_token()
    assert access.valid_token(token)
    monkeypatch.setattr(config, "LYRA_PASSWORD", "a brand new password")
    assert not access.valid_token(token)  # changing the password logs everyone out


def test_phone_setup_info_only_on_pc(monkeypatch):
    monkeypatch.setattr(access, "lan_addresses", lambda: ["192.168.1.10"])
    c = client(PHONE)
    login(c)
    assert c.get("/api/phone").status_code == 403
    info = client(PC).get("/api/phone").json()
    assert info["enabled"] and info["urls"] == ["http://192.168.1.10:8765"]
    assert info["qr"].startswith("<svg") or "<svg" in info["qr"][:200]


def test_phone_setup_explains_what_is_missing(monkeypatch):
    monkeypatch.setattr(config, "PHONE_ACCESS", False)
    info = client(PC).get("/api/phone").json()
    assert not info["enabled"] and "PHONE_ACCESS" in info["reason"] and info["qr"] == ""


@pytest.mark.parametrize("host,local", [("127.0.0.1:8765", True), ("localhost:8765", True), ("[::1]:8765", True),
                                        ("192.168.1.10:8765", False), ("evil.example", False)])
def test_is_local_host_header(host, local):
    assert access.is_local("127.0.0.1", host) is local
    assert access.is_local("192.168.1.50", host) is False
