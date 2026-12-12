"""Profile Finder core: look up which public social media profiles exist for a username, or get search links for a name.

Username mode visits each site's public profile address (or its public API) and decides from the reply whether
the profile exists. Facebook, Instagram, TikTok, X, LinkedIn, Threads and Snapchat block automated checks, so for
those you get the profile link to open yourself. Name mode can't check anything (a name isn't an address), so it
gives people-search links per platform plus likely usernames you can check next.

Only public pages are visited, nothing is logged in to, and nothing about the profiles is saved.
"""
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, quote_plus

import requests

TIMEOUT = 8
WORKERS = 12
USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,40}$")
UA = ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Mobile Safari/537.36")

# kind: how to decide from the reply.
#   status       200 = exists, 404/410 = doesn't
#   json_list    JSON list (or list under `key`) is non-empty = exists
#   json_null    JSON body null = doesn't exist
#   present      `text` in the page = exists
#   absent       `text` in the page = doesn't exist
#   manual       the site blocks automated checks: link only
SITES = [
    # --- the big social networks (block automated checks) ---
    {"name": "Facebook", "cat": "social", "url": "https://www.facebook.com/{u}", "kind": "manual"},
    {"name": "Instagram", "cat": "social", "url": "https://www.instagram.com/{u}/", "kind": "manual",
     "valid": r"^[A-Za-z0-9._]{1,30}$"},
    {"name": "TikTok", "cat": "social", "url": "https://www.tiktok.com/@{u}", "kind": "manual",
     "valid": r"^[A-Za-z0-9._]{2,24}$"},
    {"name": "X (Twitter)", "cat": "social", "url": "https://x.com/{u}", "kind": "manual",
     "valid": r"^[A-Za-z0-9_]{1,15}$"},
    {"name": "LinkedIn", "cat": "social", "url": "https://www.linkedin.com/in/{u}", "kind": "manual"},
    {"name": "Threads", "cat": "social", "url": "https://www.threads.net/@{u}", "kind": "manual",
     "valid": r"^[A-Za-z0-9._]{1,30}$"},
    {"name": "Snapchat", "cat": "social", "url": "https://www.snapchat.com/add/{u}", "kind": "manual",
     "valid": r"^[A-Za-z][A-Za-z0-9._-]{2,14}$"},
    {"name": "Pinterest", "cat": "social", "url": "https://www.pinterest.com/{u}/", "kind": "manual"},
    {"name": "Twitch", "cat": "video", "url": "https://www.twitch.tv/{u}", "kind": "manual",
     "valid": r"^[A-Za-z0-9_]{4,25}$"},
    # --- checked automatically ---
    {"name": "YouTube", "cat": "video", "url": "https://www.youtube.com/@{u}", "kind": "status"},
    {"name": "Reddit", "cat": "social", "url": "https://www.reddit.com/user/{u}",
     "check": "https://www.reddit.com/user/{u}/about.json", "kind": "status", "valid": r"^[A-Za-z0-9_-]{3,20}$"},
    {"name": "Telegram", "cat": "social", "url": "https://t.me/{u}", "kind": "present",
     "text": 'class="tgme_page_title"', "valid": r"^[A-Za-z][A-Za-z0-9_]{4,31}$"},
    {"name": "Bluesky", "cat": "social", "url": "https://bsky.app/profile/{u}.bsky.social",
     "check": "https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor={u}.bsky.social",
     "kind": "status", "missing": (400,), "valid": r"^[A-Za-z0-9-]{3,18}$"},
    {"name": "Mastodon", "cat": "social", "url": "https://mastodon.social/@{u}",
     "check": "https://mastodon.social/api/v1/accounts/lookup?acct={u}", "kind": "status",
     "valid": r"^[A-Za-z0-9_]{1,30}$"},
    {"name": "SoundCloud", "cat": "music", "url": "https://soundcloud.com/{u}", "kind": "status"},
    {"name": "Vimeo", "cat": "video", "url": "https://vimeo.com/{u}", "kind": "status"},
    {"name": "Linktree", "cat": "links", "url": "https://linktr.ee/{u}", "kind": "status"},
    {"name": "Patreon", "cat": "creator", "url": "https://www.patreon.com/{u}", "kind": "status"},
    {"name": "Medium", "cat": "writing", "url": "https://medium.com/@{u}", "kind": "status"},
    {"name": "Behance", "cat": "creative", "url": "https://www.behance.net/{u}", "kind": "status"},
    {"name": "Dribbble", "cat": "creative", "url": "https://dribbble.com/{u}", "kind": "status"},
    {"name": "GitHub", "cat": "tech", "url": "https://github.com/{u}",
     "check": "https://api.github.com/users/{u}", "kind": "status"},
    {"name": "GitLab", "cat": "tech", "url": "https://gitlab.com/{u}",
     "check": "https://gitlab.com/api/v4/users?username={u}", "kind": "json_list"},
    {"name": "DEV", "cat": "tech", "url": "https://dev.to/{u}",
     "check": "https://dev.to/api/users/by_username?url={u}", "kind": "status"},
    {"name": "Hacker News", "cat": "tech", "url": "https://news.ycombinator.com/user?id={u}",
     "check": "https://hacker-news.firebaseio.com/v0/user/{u}.json", "kind": "json_null"},
    {"name": "Steam", "cat": "gaming", "url": "https://steamcommunity.com/id/{u}", "kind": "absent",
     "text": "The specified profile could not be found"},
    {"name": "Chess.com", "cat": "gaming", "url": "https://www.chess.com/member/{u}",
     "check": "https://api.chess.com/pub/player/{lower}", "kind": "status"},
    {"name": "Lichess", "cat": "gaming", "url": "https://lichess.org/@/{u}",
     "check": "https://lichess.org/api/user/{u}", "kind": "status"},
    {"name": "Duolingo", "cat": "other", "url": "https://www.duolingo.com/profile/{u}",
     "check": "https://www.duolingo.com/2017-06-30/users?username={u}", "kind": "json_list", "key": "users"},
]


def clean_username(raw: str) -> str:
    """'@Juan.Dela_Cruz ' -> 'Juan.Dela_Cruz'. Also accepts a pasted profile link and keeps its last part."""
    u = (raw or "").strip()
    if re.match(r"^https?://", u, re.I):
        u = u.split("?")[0].split("#")[0].rstrip("/").rsplit("/", 1)[-1]
    return u.lstrip("@").strip()


def _fill(template: str, u: str) -> str:
    return template.replace("{u}", quote(u, safe="._-")).replace("{lower}", quote(u.lower(), safe="._-"))


def _decide(site: dict, r: requests.Response) -> str:
    code, kind = r.status_code, site["kind"]
    if code in (404, 410) or code in site.get("missing", ()):
        return "not_found"
    if code in (401, 403, 429) or code >= 500:
        return "unknown"  # blocked or rate-limited: can't tell
    if code != 200:
        return "unknown"
    if kind == "status":
        return "found"
    if kind == "present":
        return "found" if site["text"] in r.text else "not_found"
    if kind == "absent":
        return "not_found" if site["text"] in r.text else "found"
    try:
        data = r.json()
    except ValueError:
        return "unknown"
    if kind == "json_null":
        return "not_found" if data is None else "found"
    if kind == "json_list":
        items = data.get(site["key"]) if isinstance(data, dict) and site.get("key") else data
        return "found" if isinstance(items, list) and items else "not_found"
    return "unknown"


def check_site(site: dict, username: str, session: requests.Session | None = None) -> dict:
    out = {"site": site["name"], "category": site["cat"], "url": _fill(site["url"], username)}
    if site.get("valid") and not re.match(site["valid"], username):
        return {**out, "status": "invalid", "note": f"Not a valid {site['name']} username."}
    if site["kind"] == "manual":
        return {**out, "status": "manual", "note": f"{site['name']} blocks automatic checks. Tap to look."}
    started = time.time()
    try:
        r = (session or requests).get(_fill(site.get("check", site["url"]), username), timeout=TIMEOUT,
                                      headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.8"})
        status = _decide(site, r)
    except requests.RequestException:
        status = "unknown"
    note = {"found": "Profile exists.", "not_found": "No profile with this username.",
            "unknown": "Couldn't tell (the site didn't answer or blocked the check)."}[status]
    return {**out, "status": status, "note": note, "ms": int((time.time() - started) * 1000)}


def check_username(username: str) -> dict:
    u = clean_username(username)
    if not USERNAME_RE.match(u):
        return {"error": "A username can only have letters, numbers, dots, dashes and underscores (max 40)."}
    with requests.Session() as session, ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(lambda s: check_site(s, u, session), SITES))
    order = {"found": 0, "manual": 1, "unknown": 2, "not_found": 3, "invalid": 4}
    results.sort(key=lambda x: (order[x["status"]], x["site"].lower()))
    counts = {k: sum(1 for x in results if x["status"] == k) for k in order}
    return {"mode": "username", "query": u, "results": results, "counts": counts}


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def username_guesses(name: str) -> list[str]:
    """Usernames people with this name commonly pick: 'Juan Dela Cruz' -> juandelacruz, juan.delacruz, ..."""
    parts = [p for p in re.split(r"[^a-z0-9]+", _ascii(name).lower()) if p]
    if not parts:
        return []
    if len(parts) == 1:
        return [parts[0]]
    first, last = parts[0], "".join(parts[1:])
    guesses = [first + last, f"{first}.{last}", f"{first}_{last}", f"{first}-{last}", last + first,
               first[0] + last, f"{first[0]}.{last}", first + last[0], f"{last}.{first}", f"{last}_{first}"]
    seen = []
    for g in guesses:
        if g not in seen and USERNAME_RE.match(g):
            seen.append(g)
    return seen


def name_search(name: str) -> dict:
    name = " ".join((name or "").split())[:80]
    if len(name) < 2:
        return {"error": "Type a name to search for."}
    q, qq = quote_plus(name), quote_plus(f'"{name}"')

    def google(site: str) -> str:
        return f"https://www.google.com/search?q={qq}+site%3A{quote_plus(site)}"

    links = [
        {"site": "Facebook", "url": f"https://www.facebook.com/search/people/?q={q}", "alt": google("facebook.com")},
        {"site": "Instagram", "url": google("instagram.com"), "alt": ""},
        {"site": "TikTok", "url": f"https://www.tiktok.com/search/user?q={q}", "alt": google("tiktok.com")},
        {"site": "X (Twitter)", "url": f"https://x.com/search?q={q}&f=user", "alt": google("x.com")},
        {"site": "LinkedIn", "url": f"https://www.linkedin.com/search/results/people/?keywords={q}",
         "alt": google("linkedin.com/in")},
        {"site": "YouTube", "url": f"https://www.youtube.com/results?search_query={q}&sp=EgIQAg%253D%253D",
         "alt": ""},
        {"site": "Threads", "url": google("threads.net"), "alt": ""},
        {"site": "Reddit", "url": f"https://www.reddit.com/search/?q={q}&type=people", "alt": ""},
        {"site": "Pinterest", "url": f"https://www.pinterest.com/search/users/?q={q}", "alt": ""},
        {"site": "GitHub", "url": f"https://github.com/search?q={q}&type=users", "alt": ""},
        {"site": "All of Google", "url": f"https://www.google.com/search?q={qq}", "alt": ""},
    ]
    return {"mode": "name", "query": name, "links": links, "guesses": username_guesses(name)}


def find(query: str, mode: str = "auto") -> dict:
    """mode: 'username', 'name', or 'auto' (a space in the query means it's a name)."""
    query = (query or "").strip()
    if mode == "auto":
        mode = "name" if " " in query else "username"
    return name_search(query) if mode == "name" else check_username(query)
