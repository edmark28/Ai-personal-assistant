"""Tests for the weekly hooks & products report. Run: python -m pytest tests"""
from datetime import date, datetime, timedelta

import pytest

from lyra import config, store
from lyra.tools import affiliate, content, finance, gcal, report, social

TODAY = date(2026, 11, 30)  # a Monday: the window is Nov 23-29, the previous week Nov 16-22


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    monkeypatch.setattr(finance, "CSV_PATH", tmp_path / "transactions.csv")
    monkeypatch.setattr(config, "CURRENCY", "₱")
    monkeypatch.setattr(gcal, "configured", lambda: False)
    monkeypatch.setattr(social, "configured", lambda: True)
    return tmp_path


def video(vid, day, views, likes=0, comments=0, shares=0, title="caption"):
    ts = int(datetime.fromisoformat(day).timestamp()) + 3600 * 12
    return {"id": vid, "title": title, "created_ts": ts, "created": day, "url": f"https://tiktok.com/v/{vid}",
            "duration": 30, "views": views, "likes": likes, "comments": comments, "shares": shares}


def posted(idea, product, url, hooks, hook=""):
    it = content.new_idea(idea, product=product)
    items = store.load("content", [])
    for x in items:
        if x["id"] == it["id"]:
            x["hooks"], x["hook_used"] = hooks, hooks[0] if hooks else ""
    store.save("content", items)
    content.set_stage(it["id"], "posted", url, hook)
    items = store.load("content", [])
    for x in items:  # pretend it went up during the report week
        if x["id"] == it["id"]:
            x["posted"] = "2026-11-25"
    store.save("content", items)
    return it["id"]


CSV = """Order ID,Product Name,Order Created Time,Payment Amount,Quantity,Estimated Commission,Content ID
1,Dashcam 4K Pro,2026/11/25 10:00:00,1899,1,227.88,7300000000000000001
2,Dashcam 4K Pro,2026/11/26 10:00:00,1899,1,227.88,7300000000000000001
3,Charcoal Face Wash for Men,2026/11/27 10:00:00,299,2,89.70,7300000000000000002
4,Dashcam 4K Pro,2026/11/18 10:00:00,1899,1,227.88,
"""


@pytest.fixture
def week(monkeypatch):
    affiliate.add_product("Dashcam 4K Pro", "https://x/1", "car", 1899, 12)
    affiliate.add_product("Charcoal Face Wash for Men", "https://x/2", "skincare", 299, 15)
    affiliate.add_product("TWS Earbuds ANC", "https://x/3", "gadgets", 899, 10)
    posted("Dash cam vs expensive", "dashcam", "https://www.tiktok.com/@me/video/7300000000000000001",
           ["₱1,899 vs ₱8,000: can you tell?", "Your car is missing this", "POV: scraped"], hook="2")
    posted("Lazy skincare", "face wash", "https://www.tiktok.com/@me/video/7300000000000000002",
           ["3 steps, 2 minutes", "Guys, stop using bar soap"])
    affiliate.import_csv_text(CSV, "nov.csv")
    vids = [video("7300000000000000001", "2026-11-25", 42000, 3000, 200, 400),
            video("7300000000000000002", "2026-11-27", 8000, 500, 40, 20),
            video("7300000000000000003", "2026-11-28", 1000, 50, 5, 1, title="random vlog #fyp"),
            video("7299999999999999999", "2026-11-18", 20000, 1000, 100, 100)]
    monkeypatch.setattr(social, "videos_since", lambda since_ts, max_pages=8: vids)


def test_video_id_from_url_and_hook_choice():
    assert content.video_id_from_url("https://www.tiktok.com/@me/video/7300000000000000001?is_from=1") \
        == "7300000000000000001"
    assert content.video_id_from_url("https://vt.tiktok.com/ZSabc/") == ""
    it = content.new_idea("x")
    tip = content.set_stage(it["id"], "posted")
    assert "link" in tip["tip"]


def test_csv_content_id_is_kept():
    r = affiliate.import_csv_text(CSV, "nov.csv")
    assert r["columns_used"]["video_id"] == "Content ID"
    vids = {e["video_id"] for e in affiliate._earnings()}
    assert vids == {"7300000000000000001", "7300000000000000002", ""}


def test_build_matches_videos_hooks_products_and_sales(week):
    d = report.build(7, TODAY)
    assert d["period"] == {"start": "2026-11-23", "end": "2026-11-29", "days": 7}
    rows = {r["video_id"]: r for r in d["videos"]}
    assert set(rows) == {"7300000000000000001", "7300000000000000002", "7300000000000000003"}

    dash = rows["7300000000000000001"]
    assert dash["hook"] == "Your car is missing this" and dash["hook_source"] == "script"  # hook "2" chosen
    assert dash["product"] == "Dashcam 4K Pro" and dash["niche"] == "car accessories"
    assert dash["commission"] == pytest.approx(455.76) and dash["orders"] == 2
    assert dash["engagement_rate"] == pytest.approx(100 * 3600 / 42000, abs=0.01)
    vlog = rows["7300000000000000003"]
    assert vlog["hook"] == "random vlog #fyp" and vlog["hook_source"] == "caption" and vlog["commission"] is None

    t = d["totals"]
    assert t["videos"] == 3 and t["views"] == 51000 and t["commission"] == pytest.approx(545.46)
    assert d["previous"]["commission"] == pytest.approx(227.88) and d["previous"]["views"] == 20000
    assert t["views_change_pct"] == 155.0

    prods = {p["product"]: p for p in d["products"]}
    assert prods["Dashcam 4K Pro"]["commission_per_1k_views"] == pytest.approx(round(1000 * 455.76 / 42000, 2))
    assert d["idle_products"] == ["TWS Earbuds ANC"]
    niches = {n["niche"]: n for n in d["niches"]}
    assert niches["car accessories"]["commission"] == pytest.approx(455.76)
    assert niches["unlinked"]["views"] == 1000
    assert d["videos"][0]["views"] == 42000  # sorted best first


def test_build_without_tiktok_falls_back_to_pipeline(monkeypatch):
    monkeypatch.setattr(social, "configured", lambda: False)
    posted("Dash cam vs expensive", "", "", ["Hook A"])
    d = report.build(7, TODAY)
    assert d["tiktok_linked"] is False and len(d["videos"]) == 1
    assert d["videos"][0]["hook"] == "Hook A"
    assert any("TikTok isn't linked" in n for n in d["notes"])
    assert any("no TikTok link" in n for n in d["notes"])


def test_tiktok_error_is_reported_not_raised(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("token expired")
    monkeypatch.setattr(social, "videos_since", boom)
    d = report.build(7, TODAY)
    assert any("token expired" in n for n in d["notes"])


def test_stuck_pipeline_items(week):
    it = content.new_idea("Old scripted idea")
    items = store.load("content", [])
    for x in items:
        if x["id"] == it["id"]:
            x["stage"], x["updated"] = "scripted", "2020-01-01 10:00"
    store.save("content", items)
    d = report.build(7, TODAY)
    assert [s["idea"] for s in d["pipeline"]["stuck"]] == ["Old scripted idea"]


def test_generate_saves_report_with_insights(week, monkeypatch):
    from lyra.brain import brain
    seen = {}

    def fake(data):
        seen["data"] = data
        return {"headline": "Price-shock hooks won.", "spoken_summary": "Good week.", "wins": [], "flops": [],
                "hook_lessons": [], "product_moves": [], "next_week": []}
    monkeypatch.setattr(brain, "weekly_insights", fake)
    rep = report.generate()
    assert rep["insights"]["headline"] == "Price-shock hooks won." and rep["error"] == ""
    assert report.latest()["generated"] == rep["generated"]
    # a fresh saved report is reused, not regenerated
    monkeypatch.setattr(brain, "weekly_insights", lambda d: pytest.fail("should reuse the saved report"))
    assert report.weekly_report()["generated"] == rep["generated"]


def test_generate_with_no_data_skips_claude(monkeypatch):
    from lyra.brain import brain
    monkeypatch.setattr(social, "configured", lambda: False)
    monkeypatch.setattr(brain, "weekly_insights", lambda d: pytest.fail("nothing to analyse"))
    rep = report.generate()
    assert rep["insights"] is None and "nothing to analyse" in rep["error"]


def test_insight_failure_still_saves_numbers(week, monkeypatch):
    from lyra.brain import brain

    def boom(data):
        raise RuntimeError("overloaded")
    monkeypatch.setattr(brain, "weekly_insights", boom)
    rep = report.generate()
    assert rep["insights"] is None and "overloaded" in rep["error"] and rep["data"]["totals"]["videos"] >= 0
