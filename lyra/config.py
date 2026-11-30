"""Central configuration, loaded from the .env file in the project root."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
# override=True: the .env file wins over any old key stored in Windows environment variables
load_dotenv(ROOT / ".env", override=True)

DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
WEB_DIR = ROOT / "web"


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def env_list(name: str, default: str = "") -> list[str]:
    return [x.strip() for x in env(name, default).split(",") if x.strip()]


# --- Identity -------------------------------------------------------------
ASSISTANT_NAME = env("ASSISTANT_NAME", "Lyra")
WAKE_WORDS = env_list("WAKE_WORDS", f"{ASSISTANT_NAME.lower()},hey {ASSISTANT_NAME.lower()},lira,lyrah")
USER_NAME = env("USER_NAME", "")
TIMEZONE = env("TIMEZONE", "")  # e.g. Asia/Manila; empty = system local time

# --- Brain (Claude) -------------------------------------------------------
MODEL = env("CLAUDE_MODEL", "claude-opus-5-5")
CHAT_EFFORT = env("CHAT_EFFORT", "low")      # low keeps voice replies snappy
REPORT_EFFORT = env("REPORT_EFFORT", "medium")

# --- Server ---------------------------------------------------------------
# Phone access: other devices on your Wi-Fi can use Lyra after logging in with LYRA_PASSWORD.
PHONE_ACCESS = env("PHONE_ACCESS", "false").lower() == "true"
LYRA_PASSWORD = env("LYRA_PASSWORD")
HOST = env("HOST", "127.0.0.1")
if PHONE_ACCESS and HOST in ("127.0.0.1", "localhost", ""):
    HOST = "0.0.0.0"  # listen on the home network too
PORT = int(env("PORT", "8765"))

# --- Voice ----------------------------------------------------------------
TTS_ENGINE = env("TTS_ENGINE", "edge")  # edge | elevenlabs | browser
EDGE_VOICE = env("EDGE_VOICE", "en-US-AvaMultilingualNeural")
EDGE_RATE = env("EDGE_RATE", "+0%")
EDGE_PITCH = env("EDGE_PITCH", "+0Hz")
ELEVENLABS_API_KEY = env("ELEVENLABS_API_KEY")
ELEVENLABS_VOICE_ID = env("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8EAMAV")  # "Rachel"

# --- Location / weather ---------------------------------------------------
DEFAULT_LAT = env("DEFAULT_LAT")
DEFAULT_LON = env("DEFAULT_LON")
UNITS = env("UNITS", "metric")  # metric | imperial

# --- Mail (IMAP / SMTP) ---------------------------------------------------
IMAP_HOST = env("IMAP_HOST", "imap.gmail.com")
SMTP_HOST = env("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(env("SMTP_PORT", "465"))
MAIL_USER = env("MAIL_USER")
MAIL_PASSWORD = env("MAIL_PASSWORD")  # use an app password, never your real one
IMPORTANT_SENDERS = [s.lower() for s in env_list("IMPORTANT_SENDERS")]
IMPORTANT_KEYWORDS = [s.lower() for s in env_list("IMPORTANT_KEYWORDS", "urgent,asap,overdue,final notice,security alert")]

# --- News -----------------------------------------------------------------
NEWS_FEEDS = env_list("NEWS_FEEDS", "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en")

# --- Finance --------------------------------------------------------------
CURRENCY = env("CURRENCY", "$")
MONTHLY_BUDGET = float(env("MONTHLY_BUDGET", "0") or 0)

# --- TikTok ---------------------------------------------------------------
TIKTOK_CLIENT_KEY = env("TIKTOK_CLIENT_KEY")
TIKTOK_CLIENT_SECRET = env("TIKTOK_CLIENT_SECRET")
TIKTOK_REDIRECT_URI = env("TIKTOK_REDIRECT_URI")

# --- Creator: TikTok Shop affiliate + content pipeline ----------------------
CONTENT_LANGUAGE = env("CONTENT_LANGUAGE", "English")  # e.g. Taglish, Filipino, English
AFFILIATE_TO_FINANCE = env("AFFILIATE_TO_FINANCE", "true").lower() == "true"  # commission counts as income
LINK_CHECK_TIME = env("LINK_CHECK_TIME", "09:00")  # daily affiliate link check; empty to turn off
WEEKLY_REPORT_DAY = env("WEEKLY_REPORT_DAY", "mon")  # mon..sun
WEEKLY_REPORT_TIME = env("WEEKLY_REPORT_TIME", "08:00")  # weekly hooks & products report; empty to turn off

# --- Spotify --------------------------------------------------------------
SPOTIFY_CLIENT_ID = env("SPOTIFY_CLIENT_ID")
SPOTIFY_CLIENT_SECRET = env("SPOTIFY_CLIENT_SECRET")
SPOTIFY_REDIRECT_URI = env("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8888/callback")

# --- Google Calendar --------------------------------------------------------
EVENT_REMINDER_MIN = int(env("EVENT_REMINDER_MIN", "10"))  # spoken heads-up before events
CALL_FOR_EVENTS = env("CALL_FOR_EVENTS", "false").lower() == "true"

# --- Phone calls (Twilio) -------------------------------------------------
TWILIO_ACCOUNT_SID = env("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = env("TWILIO_AUTH_TOKEN")
TWILIO_FROM_NUMBER = env("TWILIO_FROM_NUMBER")
MY_PHONE_NUMBER = env("MY_PHONE_NUMBER")
CALL_VOICE = env("CALL_VOICE", "Polly.Joanna-Neural")
QUIET_HOURS = env("QUIET_HOURS", "23-7")  # no calls between 23:00 and 07:00
CALL_COOLDOWN_MIN = int(env("CALL_COOLDOWN_MIN", "60"))

# --- Schedules ------------------------------------------------------------
DAILY_REPORT_TIME = env("DAILY_REPORT_TIME", "07:30")
WATCH_INTERVAL_MIN = int(env("WATCH_INTERVAL_MIN", "10"))
CALL_FOR_DAILY_REPORT = env("CALL_FOR_DAILY_REPORT", "false").lower() == "true"
