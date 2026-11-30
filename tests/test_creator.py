"""Tests for the affiliate tracker and content pipeline. Run: python -m pytest tests"""
from datetime import date, datetime, timedelta

import pytest
import requests

from lyra import config, store
from lyra.tools import affiliate, content, finance, gcal, tasks


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    monkeypatch.setattr(finance, "CSV_PATH", tmp_path / "transactions.csv")
    monkeypatch.setattr(config, "CURRENCY", "₱")
    monkeypatch.setattr(config, "AFFILIATE_TO_FINANCE", True)
    monkeypatch.setattr(gcal, "configured", lambda: False)
    return tmp_path


# --- Products --------------------------------------------------------------------
def test_niche_normalization():
    assert affiliate.normalize_niche("Car stuff") == "car accessories"
    assert affiliate.normalize_niche("men skincare") == "men's skincare"
    assert affiliate.normalize_niche("Tech gadgets") == "gadgets"
    assert affiliate.normalize_niche("") == ""
    assert affiliate.normalize_niche("skincare") == "men's skincare"
    assert affiliate.normalize_niche("memory card gadget") == "gadgets"


def test_find_product_by_id_name_and_loose_words():
    dash = affiliate.add_product("Dashcam 4K Pro", "https://vt.tiktok.com/abc", "car", 1899, 12)
    affiliate.add_product("Charcoal Face Wash for Men", niche="skincare")
    assert affiliate.find_product(dash["id"])["name"] == "Dashcam 4K Pro"
    assert affiliate.find_product("dashcam")["id"] == dash["id"]
    assert affiliate.find_product("dash cam")["id"] == dash["id"]
    assert affiliate.find_product("face wash")["niche"] == "men's skincare"
    assert affiliate.find_product("earbuds") is None


def test_update_and_deactivate_product():
    affiliate.add_product("TWS Earbuds", niche="gadgets", commission_rate=10)
    p = affiliate.update_product("earbuds", commission_rate=15, active=False)
    assert p["commission_rate"] == 15 and p["active"] is False
    assert affiliate.list_products() == []
    assert len(affiliate.list_products(include_inactive=True)) == 1
    assert "No product" in affiliate.update_product("nothing here")


# --- Earnings ---------------------------------------------------------------------
def test_log_earning_counts_as_finance_income():
    affiliate.add_product("Dashcam 4K Pro", niche="car")
    msg = affiliate.log_earning(340, "dash cam", orders=2)
    assert "₱340.00" in msg and "Dashcam 4K Pro" in msg
    fin = finance.summary()
    assert fin["income"] == 340 and fin["by_category"] == {}
    assert affiliate.list_products()[0]["earned_total"] == 340


def test_log_earning_unknown_product_offers_to_add():
    assert "catalog" in affiliate.log_earning(50, "mystery gadget")


TIKTOK_CSV = """﻿Order ID,Product Name,Order Created Time,Payment Amount,Quantity,Commission Rate,Estimated Commission
5761,Dashcam 4K Pro,2026/11/03 10:12:33,"₱1,899.00",1,12%,₱227.88
5762,Charcoal Face Wash for Men,2026/11/03 18:01:00,₱299.00,2,15%,₱89.70
5763,Unknown Car Vacuum,2026/11/05 09:00:00,₱999.00,1,10%,₱99.90
"""


def test_import_tiktok_csv_and_skip_duplicates():
    affiliate.add_product("Dashcam 4K Pro", niche="car")
    affiliate.add_product("Charcoal Face Wash for Men", niche="skincare")
    r = affiliate.import_csv_text(TIKTOK_CSV, "nov.csv")
    assert r["ok"] and r["imported"] == 3
    assert r["commission"] == pytest.approx(417.48)
    assert r["unmatched_products"] == ["Unknown Car Vacuum"]
    assert r["columns_used"]["commission"] == "Estimated Commission"  # not "Commission Rate"
    assert r["columns_used"]["gmv"] == "Payment Amount"

    again = affiliate.import_csv_text(TIKTOK_CSV, "nov.csv")
    assert again["imported"] == 0 and again["skipped_duplicates"] == 3

    s = affiliate.summary("2026-11")
    assert s["commission"] == pytest.approx(417.48)
    assert s["orders"] == 4
    assert s["top_products"][0]["product"] == "Dashcam 4K Pro"
    assert s["by_niche"]["car accessories"] == pytest.approx(227.88)
    assert s["by_niche"]["other"] == pytest.approx(99.90)
    # finance got one income line per day, not one per order
    assert finance.summary("2026-11")["income"] == pytest.approx(417.48)
    assert len(finance._rows()) == 2


def test_import_rejects_file_without_commission():
    r = affiliate.import_csv_text("Name,Views\nVideo,100\n")
    assert not r["ok"] and "commission" in r["error"]


def test_import_folder(isolated):
    folder = isolated / "tiktok_affiliate"
    assert not affiliate.import_folder()["ok"]
    (folder / "export.csv").write_text(TIKTOK_CSV, encoding="utf-8")
    assert affiliate.import_folder()["imported"] == 3


@pytest.mark.parametrize("raw,expected", [
    ("₱1,899.00", 1899.0), ("12,50", 12.5), ("1,234", 1234.0), ("(5.00)", -5.0), ("", 0.0), ("$7", 7.0)])
def test_number_parsing(raw, expected):
    assert affiliate._num(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("2026/11/03 10:12:33", "2026-11-03"), ("2026-11-03T08:00:00Z", "2026-11-03"),
    ("28/11/2026", "2026-11-28"), ("Nov 28, 2026", "2026-11-28"), ("", "")])
def test_date_parsing(raw, expected):
    assert affiliate._date(raw) == expected


def test_summary_month_over_month_change():
    affiliate.log_earning(100, on="2026-10-10")
    affiliate.log_earning(150, on="2026-11-10")
    s = affiliate.summary("2026-11")
    assert s["previous_month_commission"] == 100 and s["change_pct"] == 50.0


# --- Link checks ------------------------------------------------------------------
class FakeResp:
    def __init__(self, status, text=""):
        self.status_code, self.text = status, text


def test_check_links(monkeypatch):
    pages = {
        "https://shop/ok": FakeResp(200, "<html>Dashcam - add to cart</html>"),
        "https://shop/gone": FakeResp(404),
        "https://shop/blocked": FakeResp(403),
        "https://shop/removed": FakeResp(200, "<div>This product is no longer available</div>"),
    }

    def fake_get(url, **_):
        if url == "https://shop/down":
            raise requests.ConnectionError()
        return pages[url]

    monkeypatch.setattr(affiliate.requests, "get", fake_get)
    for name in ("ok", "gone", "blocked", "removed", "down"):
        affiliate.add_product(f"Item {name}", f"https://shop/{name}")
    affiliate.add_product("No link item")
    r = affiliate.check_links()
    status = {x["name"]: x["status"] for x in r["results"]}
    assert status == {"Item ok": "ok", "Item gone": "broken", "Item blocked": "unknown",
                      "Item removed": "maybe unavailable", "Item down": "unknown"}
    assert sorted(r["newly_broken"]) == ["Item gone", "Item removed"]
    assert len(affiliate.summary()["link_issues"]) == 2
    # already-known problems aren't reported as new again
    assert affiliate.check_links()["newly_broken"] == []


# --- Content pipeline -------------------------------------------------------------
FAKE_PACKAGE = {"hooks": ["Your car is missing this", "₱1,899 vs ₱8,000", "POV: someone hit your car"],
                "script": "[0-3s] Your car is missing this...", "shots": ["Close-up of dash cam"],
                "onscreen_text": ["4K for under 2k?"], "caption": "Best budget dash cam? #ad",
                "hashtags": ["#dashcam", "#caraccessories"], "disclosure": "#ad",
                "checklist": ["Link the product"]}


def test_idea_links_product_and_niche():
    affiliate.add_product("Dashcam 4K Pro", niche="car")
    it = content.new_idea("Budget dash cam review", product="dash cam")
    assert it["product"] == "Dashcam 4K Pro" and it["niche"] == "car accessories" and it["stage"] == "idea"
    assert "note" in content.new_idea("Random idea", product="nonexistent thing")


def test_write_script_uses_product_and_niche_guidance(monkeypatch):
    from lyra.brain import brain
    seen = {}

    def fake_write(brief, guidance):
        seen.update(brief=brief, guidance=guidance)
        return FAKE_PACKAGE

    monkeypatch.setattr(brain, "write_content", fake_write)
    monkeypatch.setattr(config, "CONTENT_LANGUAGE", "Taglish")
    affiliate.add_product("Dashcam 4K Pro", niche="car", price=1899, commission_rate=12)
    it = content.new_idea("Budget dash cam review", product="dashcam")
    out = content.write_script(it["id"], 45)
    assert out["stage"] == "scripted" and out["hooks"][0] == "Your car is missing this"
    assert seen["brief"]["product"]["price"] == 1899 and seen["brief"]["language"] == "Taglish"
    assert seen["brief"]["length_seconds"] == 45
    assert "while driving" in seen["guidance"] and "disclosure" in seen["guidance"]
    assert content.get_item(it["id"])["caption"] == FAKE_PACKAGE["caption"]


def test_schedule_without_calendar_adds_tasks_and_posting_closes_them():
    it = content.new_idea("Beard oil routine", niche="skincare")
    film = (datetime.now() + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
    post = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
    r = content.schedule(it["id"], film_at=film, post_at=post)
    assert len(r["booked"]) == 2 and "Calendar" in r["note"]
    titles = [t["title"] for t in tasks.list_tasks()]
    assert any(t.startswith("Film TikTok") for t in titles) and any(t.startswith("Post TikTok") for t in titles)
    assert [d["what"] for d in content.due_today()] == ["film"] or film[:10] != date.today().isoformat()

    content.set_stage(it["id"], "filmed")
    assert [t["title"][:4] for t in tasks.list_tasks()] == ["Post"]
    content.set_stage("beard oil", "posted", "https://www.tiktok.com/@me/video/1")
    assert tasks.list_tasks() == []
    item = content.get_item(it["id"])
    assert item["stage"] == "posted" and item["posted"] == date.today().isoformat()


def test_schedule_with_calendar(monkeypatch):
    monkeypatch.setattr(gcal, "configured", lambda: True)
    made = []
    monkeypatch.setattr(gcal, "create_event", lambda title, start, **kw: made.append((title, start)) or
                        {"id": f"ev{len(made)}"})
    it = content.new_idea("Car vacuum test")
    r = content.schedule(it["id"], film_at="2026-12-02T14:00")
    assert made[0][0].startswith("🎬 Film: Car vacuum test") and made[0][1].startswith("2026-12-02T14:00")
    assert r["note"] == "" and content.get_item(it["id"])["calendar_ids"] == ["ev1"]
    assert tasks.list_tasks() == []


def test_pipeline_and_validation():
    a = content.new_idea("Idea A")
    content.new_idea("Idea B")
    content.set_stage(a["id"], "edited")
    p = content.pipeline()
    assert p["counts"]["idea"] == 1 and p["counts"]["edited"] == 1
    assert "Stage must be" in content.set_stage(a["id"], "viral")
    assert "No content item" in content.schedule("zzz", film_at="2026-12-02T10:00")
    assert content.delete_item(a["id"]) == "Deleted."
