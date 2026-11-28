"""Lyra setup checker: finds what's wrong with your configuration.

Usage: python scripts/check_setup.py   (or double-click scripts\\check_setup.bat)
The API-key test only looks up a model, so it costs nothing.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OK, BAD, WARN = "  [ OK ]", "  [FAIL]", "  [WARN]"
problems = 0


def fail(msg: str, fix: str) -> None:
    global problems
    problems += 1
    print(f"{BAD} {msg}\n         -> {fix}")


print("\n  LYRA setup check\n  ================\n")

# --- 1. The .env file -------------------------------------------------------
env_file = ROOT / ".env"
if not env_file.exists():
    if (ROOT / ".env.txt").exists():
        fail("Found '.env.txt' instead of '.env' (Notepad added .txt).",
             "Rename it: in this folder run   ren .env.txt .env")
    else:
        fail("No .env file in " + str(ROOT), "Copy .env.example to .env and put your key in it.")
    sys.exit(1)
print(f"{OK} .env found at {env_file}")

raw = None
for line in env_file.read_text(encoding="utf-8-sig", errors="replace").splitlines():
    if line.strip().startswith("ANTHROPIC_API_KEY"):
        raw = line.split("=", 1)[1] if "=" in line else ""
if raw is None:
    fail("No ANTHROPIC_API_KEY line in .env.", "Add a line:  ANTHROPIC_API_KEY=sk-ant-...")
    sys.exit(1)

key = raw.strip().strip('"').strip("'").strip()
if raw != raw.strip() or raw.strip() != key:
    print(f"{WARN} The key has spaces or quotes around it (Lyra strips these, so it's fine).")
if not key or key == "sk-ant-...":
    fail("ANTHROPIC_API_KEY is empty / still the placeholder.",
         "Paste your real key from https://platform.claude.com -> API Keys.")
    sys.exit(1)
if not key.startswith("sk-ant-"):
    fail(f"The key doesn't look like an Anthropic API key (starts with '{key[:7]}').",
         "Anthropic API keys start with 'sk-ant-'. A Claude.ai subscription is NOT an API key; "
         "create one at https://platform.claude.com -> API Keys.")
elif any(c.isspace() for c in key) or len(key) < 60:
    fail(f"The key looks cut off or has spaces inside it (length {len(key)}).",
         "Copy the whole key again. It's one long line with no spaces.")
else:
    print(f"{OK} Key format looks right ({key[:12]}...{key[-4:]}, {len(key)} chars)")

# --- 2. A stale key stored in Windows ---------------------------------------
sys_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
if sys_key and sys_key != key:
    print(f"{WARN} Windows also has a different ANTHROPIC_API_KEY stored ({sys_key[:12]}...).\n"
          "         Lyra now uses the one in .env, but you may want to delete the old one:\n"
          "         Start -> 'Edit environment variables for your account' -> remove ANTHROPIC_API_KEY.")

# --- 3. Live test (free: just looks up the model) ---------------------------
os.environ["ANTHROPIC_API_KEY"] = key
sys.path.insert(0, str(ROOT))
from lyra import config  # noqa: E402

try:
    import anthropic
except ImportError:
    fail("The 'anthropic' package isn't installed.", "Run:  pip install -r requirements.txt")
    sys.exit(1)

print("         Testing the key with Anthropic...")
try:
    model = anthropic.Anthropic(api_key=key, max_retries=1, timeout=20).models.retrieve(config.MODEL)
    print(f"{OK} Key accepted. Lyra's brain is {model.display_name} ({model.id}).")
except anthropic.AuthenticationError:
    fail("Anthropic rejected this key (401).",
         "It was deleted, mistyped or copied partly. Create a NEW key at https://platform.claude.com "
         "-> API Keys, paste it into .env, save, and restart Lyra.")
except anthropic.PermissionDeniedError as e:
    fail(f"The key is valid but not allowed to use {config.MODEL} (403): {e.message}",
         "Check the key's workspace permissions in the Claude Console.")
except anthropic.NotFoundError:
    fail(f"Model '{config.MODEL}' not found for this key.", "Remove CLAUDE_MODEL from .env to use the default.")
except anthropic.APIConnectionError:
    fail("Couldn't connect to api.anthropic.com.",
         "Check your internet, VPN, or firewall/antivirus blocking Python.")
except anthropic.APIStatusError as e:
    fail(f"Unexpected error {e.status_code}: {e.message}", "Try again in a minute.")

# --- 4. Billing reminder ------------------------------------------------------
if not problems:
    print(f"{WARN} If Lyra still errors when you talk to her, check you have credit:\n"
          "         https://platform.claude.com -> Billing.")

# --- 5. Is an old copy still running? ---------------------------------------
import socket  # noqa: E402

with socket.socket() as s:
    s.settimeout(0.5)
    running = s.connect_ex(("127.0.0.1", config.PORT)) == 0
if running:
    print(f"{WARN} Lyra is running right now. She only reads .env when she starts, so after\n"
          "         changing it: run scripts\\stop_lyra.bat, then start her again.")

# --- 6. Lyra Studio (TikTok video editor) ---------------------------------
import shutil  # noqa: E402
import subprocess  # noqa: E402

print("\n  Lyra Studio (video editor)")
for tool, exe in (("ffmpeg", config.FFMPEG), ("ffprobe", config.FFPROBE)):
    if shutil.which(exe):
        print(f"{OK} {tool} found")
    else:
        fail(f"{tool} isn't installed (or not on PATH).",
             "Run:  winget install Gyan.FFmpeg   then open a new terminal. (Or set FFMPEG/FFPROBE in .env.)")
if shutil.which(config.FFMPEG):
    try:
        filters = subprocess.run([config.FFMPEG, "-hide_banner", "-filters"], capture_output=True,
                                 text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        filters = ""
    if "vidstabdetect" not in filters:
        print(f"{WARN} This ffmpeg has no 'vidstabdetect' filter, so stabilization will be skipped.")
font = ROOT / "assets" / "fonts" / "Montserrat-Bold.ttf"
if font.exists():
    print(f"{OK} Studio font found")
else:
    fail(f"Studio font missing: {font}", "Re-download Lyra so assets/fonts/Montserrat-Bold.ttf is included.")
if (ROOT / "data" / "google_drive_token.json").exists():
    print(f"{OK} Google Drive is linked")
else:
    print(f"{WARN} Google Drive isn't linked, so Lyra Studio is off.\n"
          "         -> run   python scripts/drive_auth.py")

print("\n  " + ("All good! Restart Lyra and say hi." if not problems
               else f"{problems} problem(s) found. Fix the [FAIL] items above, then run this again.") + "\n")
