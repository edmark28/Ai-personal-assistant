"""Spotify control through the Spotify Web API.

Reading what's playing works on any account; controlling playback (play, pause,
skip, volume) needs Spotify Premium — that's Spotify's rule, not ours.
One-time setup: `python scripts/spotify_auth.py`. See README → Spotify.
"""
from .. import config
from ..config import DATA_DIR

SCOPES = " ".join([
    "user-read-playback-state", "user-modify-playback-state", "user-read-currently-playing",
    "user-library-modify", "playlist-read-private", "user-top-read",
])
TOKEN_FILE = DATA_DIR / "spotify_token.json"
_sp = None


def configured() -> bool:
    return bool(config.SPOTIFY_CLIENT_ID and TOKEN_FILE.exists())


def _auth_manager(open_browser: bool = False):
    from spotipy.cache_handler import CacheFileHandler
    from spotipy.oauth2 import SpotifyOAuth

    return SpotifyOAuth(
        client_id=config.SPOTIFY_CLIENT_ID, client_secret=config.SPOTIFY_CLIENT_SECRET,
        redirect_uri=config.SPOTIFY_REDIRECT_URI, scope=SCOPES, open_browser=open_browser,
        cache_handler=CacheFileHandler(cache_path=str(TOKEN_FILE)),
    )


def authorize() -> str:
    """Interactive login (run once from scripts/spotify_auth.py)."""
    import spotipy

    sp = spotipy.Spotify(auth_manager=_auth_manager(open_browser=True))
    return sp.current_user()["display_name"]


def _client():
    global _sp
    if not configured():
        raise RuntimeError("Spotify isn't linked yet. Run scripts/spotify_auth.py.")
    if _sp is None:
        import spotipy
        _sp = spotipy.Spotify(auth_manager=_auth_manager(), requests_timeout=10)
    return _sp


def _device_id() -> str | None:
    """The active device, or the best available one (this PC first) so 'play' just works."""
    devices = _client().devices().get("devices", [])
    if not devices:
        return None
    for d in devices:
        if d["is_active"]:
            return d["id"]
    pick = next((d for d in devices if d["type"] == "Computer"), devices[0])
    _client().transfer_playback(pick["id"], force_play=False)
    return pick["id"]


def _need_device() -> str:
    dev = _device_id()
    if not dev:
        raise RuntimeError("No Spotify device is open. Open Spotify on your PC or phone first.")
    return dev


def now_playing() -> dict:
    if not configured():
        return {"configured": False}
    pb = _client().current_playback()
    if not pb or not pb.get("item"):
        return {"configured": True, "playing": False, "track": None}
    item = pb["item"]
    images = (item.get("album") or {}).get("images") or [{}]
    return {
        "configured": True,
        "playing": pb["is_playing"],
        "track": item["name"],
        "artist": ", ".join(a["name"] for a in item.get("artists", [])),
        "album": (item.get("album") or {}).get("name", ""),
        "art": images[0].get("url", ""),
        "progress_ms": pb.get("progress_ms") or 0,
        "duration_ms": item.get("duration_ms") or 0,
        "device": (pb.get("device") or {}).get("name", ""),
        "volume": (pb.get("device") or {}).get("volume_percent"),
        "shuffle": pb.get("shuffle_state"),
        "uri": item.get("uri"),
    }


def play(query: str = "", kind: str = "track") -> str:
    """Play something by search ('lofi beats', 'Taylor Swift', 'my Chill playlist'), or resume if empty."""
    sp, dev = _client(), _need_device()
    if not query:
        sp.start_playback(device_id=dev)
        return "Resumed."
    if kind == "my_playlist":
        for pl in sp.current_user_playlists(limit=50)["items"]:
            if query.lower() in pl["name"].lower():
                sp.start_playback(device_id=dev, context_uri=pl["uri"])
                return f"Playing your playlist {pl['name']}."
        kind = "playlist"
    res = sp.search(q=query, limit=1, type=kind)
    items = [i for i in res.get(f"{kind}s", {}).get("items", []) if i]
    if not items:
        return f"I couldn't find a {kind} called {query} on Spotify."
    hit = items[0]
    if kind == "track":
        sp.start_playback(device_id=dev, uris=[hit["uri"]])
        return f"Playing {hit['name']} by {hit['artists'][0]['name']}."
    sp.start_playback(device_id=dev, context_uri=hit["uri"])
    return f"Playing the {kind} {hit['name']}."


def control(action: str, value: int | None = None) -> str:
    sp = _client()
    dev = _need_device()
    if action == "pause":
        sp.pause_playback(device_id=dev); return "Paused."
    if action == "resume":
        sp.start_playback(device_id=dev); return "Resumed."
    if action == "next":
        sp.next_track(device_id=dev); return "Skipped."
    if action == "previous":
        sp.previous_track(device_id=dev); return "Going back."
    if action == "volume":
        v = max(0, min(100, int(value if value is not None else 50)))
        sp.volume(v, device_id=dev); return f"Volume {v}%."
    if action in ("shuffle_on", "shuffle_off"):
        sp.shuffle(action == "shuffle_on", device_id=dev); return f"Shuffle {action.split('_')[1]}."
    if action == "like":
        cur = sp.current_playback()
        if not cur or not cur.get("item"):
            return "Nothing is playing."
        sp.current_user_saved_tracks_add([cur["item"]["uri"]])
        return f"Saved {cur['item']['name']} to your Liked Songs."
    raise ValueError(f"unknown action {action}")


def queue(query: str) -> str:
    sp = _client()
    items = sp.search(q=query, limit=1, type="track")["tracks"]["items"]
    if not items:
        return f"Couldn't find {query}."
    sp.add_to_queue(items[0]["uri"], device_id=_need_device())
    return f"Queued {items[0]['name']} by {items[0]['artists'][0]['name']}."
