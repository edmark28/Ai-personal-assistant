"""One-time TikTok link. Usage: python scripts/tiktok_auth.py

1. Create an app at https://developers.tiktok.com, add Login Kit, request the scopes
   user.info.basic, user.info.stats and video.list, and register a redirect URI.
2. Put TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET and TIKTOK_REDIRECT_URI in .env.
3. Run this script, approve in the browser, then paste the URL you were sent to.
"""
import secrets
import sys
import webbrowser
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lyra import config  # noqa: E402
from lyra.tools import social  # noqa: E402

if not (config.TIKTOK_CLIENT_KEY and config.TIKTOK_CLIENT_SECRET and config.TIKTOK_REDIRECT_URI):
    sys.exit("Set TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET and TIKTOK_REDIRECT_URI in .env first.")

state = secrets.token_urlsafe(16)
url = "https://www.tiktok.com/v2/auth/authorize/?" + urlencode({
    "client_key": config.TIKTOK_CLIENT_KEY,
    "scope": "user.info.basic,user.info.stats,video.list",
    "response_type": "code",
    "redirect_uri": config.TIKTOK_REDIRECT_URI,
    "state": state,
})
print("Opening TikTok to approve access…\n", url)
webbrowser.open(url)
back = input("\nPaste the full URL you were redirected to: ").strip()
q = parse_qs(urlparse(back).query)
if q.get("state", [""])[0] != state:
    sys.exit("State mismatch, please try again.")
social.exchange_code(q["code"][0])
print("TikTok linked! Lyra can now see your stats.")
