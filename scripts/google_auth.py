"""One-time Google Calendar link. Usage: python scripts/google_auth.py

1. In https://console.cloud.google.com create a project and enable the "Google Calendar API".
2. Configure the OAuth consent screen (External, add yourself as a test user).
3. Create credentials -> OAuth client ID -> "Desktop app", download the JSON and save it as
   data/google_credentials.json
4. Run this script and approve access in the browser.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lyra.tools import gcal  # noqa: E402

if not gcal.CLIENT_FILE.exists():
    sys.exit(f"Save your OAuth client JSON as {gcal.CLIENT_FILE} first (see the steps at the top of this file).")
gcal.authorize()
events = gcal.list_events(days=7)
print(f"Google Calendar linked! Lyra can see {len(events)} event(s) in the next 7 days.")
