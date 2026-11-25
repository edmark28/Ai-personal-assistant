"""One-time Spotify link. Usage: python scripts/spotify_auth.py

1. Create an app at https://developer.spotify.com/dashboard (pick "Web API").
2. Add the redirect URI http://127.0.0.1:8888/callback to the app's settings.
3. Put SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET in .env.
4. Run this script and approve access in the browser.
Playback control (play/pause/skip/volume) requires Spotify Premium.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lyra import config  # noqa: E402
from lyra.tools import music  # noqa: E402

if not (config.SPOTIFY_CLIENT_ID and config.SPOTIFY_CLIENT_SECRET):
    sys.exit("Set SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET in .env first.")
name = music.authorize()
print(f"Spotify linked as {name}! Try: 'Lyra, play some lofi.'")
