"""Run: python -m pytest tests   (no internet needed: every site reply is faked)"""
import sys
from pathlib import Path

import pytest
import requests
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import finder  # noqa: E402
from app import app  # noqa: E402


class FakeResp:
    def __init__(self, code=200, text="", json_data=...):
        self.status_code, self.text, self._json = code, text, json_data

    def json(self):
        if self._json is ...:
            raise ValueError("not json")
        return self._json


SITE = {s["name"]: s for s in finder.SITES}


@pytest.mark.parametrize("name,resp,want", [
    ("GitHub", FakeResp(200), "found"),
    ("GitHub", FakeResp(404), "not_found"),
    ("GitHub", FakeResp(429), "unknown"),
    ("GitHub", FakeResp(503), "unknown"),
    ("Bluesky", FakeResp(400), "not_found"),
    ("GitLab", FakeResp(200, json_data=[{"id": 1}]), "found"),
    ("GitLab", FakeResp(200, json_data=[]), "not_found"),
    ("Duolingo", FakeResp(200, json_data={"users": [{"id": 1}]}), "found"),
    ("Duolingo", FakeResp(200, json_data={"users": []}), "not_found"),
    ("Hacker News", FakeResp(200, json_data=None), "not_found"),
    ("Hacker News", FakeResp(200, json_data={"id": "pg"}), "found"),
    ("Steam", FakeResp(200, "The specified profile could not be found."), "not_found"),
    ("Steam", FakeResp(200, "<div class=profile_header>"), "found"),
    ("Telegram", FakeResp(200, '<div class="tgme_page_title">Juan</div>'), "found"),
    ("Telegram", FakeResp(200, "If you have Telegram, you can contact"), "not_found"),
    ("GitLab", FakeResp(200, "<html>"), "unknown"),
])
def test_decide(name, resp, want):
    assert finder._decide(SITE[name], resp) == want


def test_clean_username():
    assert finder.clean_username(" @juan.dc ") == "juan.dc"
    assert finder.clean_username("https://www.instagram.com/juan.dc/?hl=en") == "juan.dc"
    assert finder.clean_username("https://www.tiktok.com/@juan_dc") == "juan_dc"


def test_bad_usernames_rejected_before_any_request(monkeypatch):
    monkeypatch.setattr(requests.Session, "get", lambda *a, **k: pytest.fail("no request expected"))
    for bad in ["", "a b", "x/../y", "a" * 41, "evil.com#", "ju@n"]:
        assert "error" in finder.check_username(bad)


def test_manual_and_invalid_sites_make_no_request():
    class NoNet:
        def get(self, *a, **k):
            pytest.fail("no request expected")
    assert finder.check_site(SITE["Instagram"], "juan", NoNet())["status"] == "manual"
    assert finder.check_site(SITE["X (Twitter)"], "a_very_long_username_here", NoNet())["status"] == "invalid"


def test_check_username_full_run(monkeypatch):
    seen = []

    def fake_get(self, url, **kw):
        seen.append(url)
        if "github" in url:
            return FakeResp(200)
        if "reddit" in url:
            raise requests.ConnectionError()
        return FakeResp(404)
    monkeypatch.setattr(requests.Session, "get", fake_get)
    r = finder.check_username("juandc")
    by = {x["site"]: x["status"] for x in r["results"]}
    assert by["GitHub"] == "found" and by["Reddit"] == "unknown" and by["Facebook"] == "manual"
    assert r["results"][0]["site"] == "GitHub"  # found first
    assert r["counts"]["manual"] == sum(s["kind"] == "manual" for s in finder.SITES)
    assert all(u.startswith("https://") and "juandc" in u.lower() for u in seen)


def test_name_mode_links_and_guesses():
    r = finder.find("Juan Dela Cruz")
    assert r["mode"] == "name"
    assert "juandelacruz" in r["guesses"] and "juan.delacruz" in r["guesses"] and "jdelacruz" in r["guesses"]
    fb = next(l for l in r["links"] if l["site"] == "Facebook")
    assert fb["url"] == "https://www.facebook.com/search/people/?q=Juan+Dela+Cruz"
    assert finder.username_guesses("José Rizal")[0] == "joserizal"


def test_api(monkeypatch):
    monkeypatch.setattr(requests.Session, "get", lambda self, url, **kw: FakeResp(404))
    c = TestClient(app)
    assert c.get("/").status_code == 200
    assert c.get("/manifest.webmanifest").status_code == 200
    r = c.get("/api/search", params={"q": "juandc"})
    assert r.status_code == 200 and r.json()["mode"] == "username"
    assert c.get("/api/search", params={"q": "Juan Dela Cruz"}).json()["mode"] == "name"
    assert c.get("/api/search", params={"q": "bad/name"}).status_code == 400
