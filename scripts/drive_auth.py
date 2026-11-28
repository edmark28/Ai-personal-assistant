"""One-time Google Drive link for Lyra Studio. Usage: python scripts/drive_auth.py

1. In the same Google Cloud project used for Calendar (https://console.cloud.google.com),
   enable the "Google Drive API" (APIs & Services -> Library).
2. Make sure data/google_credentials.json (the OAuth Desktop client) exists.
3. Run this script and approve Drive access in the browser.
4. Publish the OAuth consent screen ("In production"): in Testing mode Google expires this link
   after 7 days. Run this script again whenever Lyra texts that she lost access to Google Drive.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lyra.studio import drive  # noqa: E402

if not drive.CLIENT_FILE.exists():
    sys.exit(f"Save your OAuth client JSON as {drive.CLIENT_FILE} first (see the steps at the top of this file).")
drive.authorize()
drive.Drive().ensure_layout()
print("Drive linked. Upload clips to Lyra Studio/Inbox/<product name>/ from your phone.")
