"""Social media. TikTok via the official TikTok Display API (Login Kit).

TikTok's API gives your profile stats (followers, likes, video count) and your
recent videos with views/likes/comments/shares. It does NOT expose DMs,
notifications or the For You feed. Run `python scripts/tiktok_auth.py` once to link
your account; tokens are refreshed automatically after that.
"""
import time

import requests

from .. import config, store

API = "https://open.tiktokapis.com/v2"


def configured() -> bool:
    return bool(store.load("tiktok_token", None))


def exchange_code(code: str) -> None:
    _save_token(requests.post(f"{API}/oauth/token/", data={
        "client_key": config.TIKTOK_CLIENT_KEY, "client_secret": config.TIKTOK_CLIENT_SECRET,
        "code": code, "grant_type": "authorization_code", "redirect_uri": config.TIKTOK_REDIRECT_URI,
    }, timeout=15))


def _save_token(resp: requests.Response) -> dict:
    resp.raise_for_status()
    d = resp.json()
    if "access_token" not in d:
        raise RuntimeError(f"TikTok token error: {d}")
    d["expires_at"] = time.time() + d.get("expires_in", 86400) - 120
    store.save("tiktok_token", d)
    return d


def _token() -> str:
    tok = store.load("tiktok_token", None)
    if not tok:
        raise RuntimeError("TikTok is not linked yet. Run scripts/tiktok_auth.py.")
    if time.time() > tok["expires_at"]:
        tok = _save_token(requests.post(f"{API}/oauth/token/", data={
            "client_key": config.TIKTOK_CLIENT_KEY, "client_secret": config.TIKTOK_CLIENT_SECRET,
            "grant_type": "refresh_token", "refresh_token": tok["refresh_token"],
        }, timeout=15))
    return tok["access_token"]


@store.cached(1800)
def tiktok_overview(video_count: int = 6) -> dict:
    if not configured():
        return {"configured": False}
    h = {"Authorization": f"Bearer {_token()}"}
    user = requests.get(f"{API}/user/info/", headers=h, timeout=15, params={
        "fields": "display_name,username,follower_count,following_count,likes_count,video_count",
    })
    user.raise_for_status()
    vids = requests.post(f"{API}/video/list/", headers=h, timeout=15,
                         params={"fields": "id,title,create_time,view_count,like_count,comment_count,share_count"},
                         json={"max_count": video_count})
    vids.raise_for_status()
    profile = user.json()["data"]["user"]
    videos = vids.json().get("data", {}).get("videos", [])

    # Track follower growth day-over-day
    history = store.load("tiktok_history", {})
    today = time.strftime("%Y-%m-%d")
    history[today] = profile.get("follower_count", 0)
    history = dict(sorted(history.items())[-30:])
    store.save("tiktok_history", history)
    days = list(history.values())
    change = days[-1] - days[-2] if len(days) > 1 else 0

    return {"configured": True, "profile": profile, "follower_change": change, "videos": [
        {"id": str(v.get("id", "")), "title": (v.get("title") or "untitled")[:80], "views": v.get("view_count", 0),
         "likes": v.get("like_count", 0), "comments": v.get("comment_count", 0),
         "shares": v.get("share_count", 0), "created": time.strftime("%Y-%m-%d", time.localtime(v.get("create_time", 0)))}
        for v in videos
    ]}


VIDEO_FIELDS = "id,title,video_description,create_time,share_url,duration,view_count,like_count,comment_count,share_count"


def _slim_video(v: dict) -> dict:
    return {"id": str(v.get("id", "")), "title": (v.get("title") or v.get("video_description") or "untitled")[:150],
            "created_ts": v.get("create_time", 0),
            "created": time.strftime("%Y-%m-%d", time.localtime(v.get("create_time", 0))),
            "url": v.get("share_url", ""), "duration": v.get("duration", 0),
            "views": v.get("view_count", 0), "likes": v.get("like_count", 0),
            "comments": v.get("comment_count", 0), "shares": v.get("share_count", 0)}


@store.cached(900)
def videos_since(since_ts: int, max_pages: int = 8) -> list[dict]:
    """Every video posted since `since_ts` with current stats, newest first (pages through the API).

    Each result also refreshes data/tiktok_videos.json, a local snapshot of your videos' latest numbers.
    """
    if not configured():
        return []
    h = {"Authorization": f"Bearer {_token()}"}
    out, cursor = [], None
    for _ in range(max_pages):
        body = {"max_count": 20, **({"cursor": cursor} if cursor else {})}
        r = requests.post(f"{API}/video/list/", headers=h, timeout=15, params={"fields": VIDEO_FIELDS}, json=body)
        r.raise_for_status()
        data = r.json().get("data", {})
        page = [_slim_video(v) for v in data.get("videos", [])]
        out += [v for v in page if v["created_ts"] >= since_ts]
        if not data.get("has_more") or not page or page[-1]["created_ts"] < since_ts:
            break
        cursor = data.get("cursor")
    snap = store.load("tiktok_videos", {})
    for v in out:
        snap[v["id"]] = {**v, "updated": time.strftime("%Y-%m-%d %H:%M")}
    store.save("tiktok_videos", dict(sorted(snap.items(), key=lambda kv: -kv[1]["created_ts"])[:300]))
    return out
