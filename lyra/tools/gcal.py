"""Google Calendar: see, add, move and delete events.

One-time setup: put your OAuth client file at data/google_credentials.json and run
`python scripts/google_auth.py`. See README → Google Calendar.
"""
from datetime import datetime, timedelta

from .. import store
from ..config import DATA_DIR

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
CLIENT_FILE = DATA_DIR / "google_credentials.json"
TOKEN_FILE = DATA_DIR / "google_token.json"


def configured() -> bool:
    return TOKEN_FILE.exists()


def authorize() -> None:
    """Interactive browser login (run once from scripts/google_auth.py)."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_FILE), SCOPES)
    creds = flow.run_local_server(port=0)
    TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")


def _service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    if not configured():
        raise RuntimeError("Google Calendar isn't linked yet. Run scripts/google_auth.py.")
    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def _local(dt: datetime) -> datetime:
    return dt.astimezone() if dt.tzinfo else dt.replace(tzinfo=datetime.now().astimezone().tzinfo)


def _parse(value: str) -> datetime:
    return _local(datetime.fromisoformat(value.strip().replace("Z", "+00:00")))


def _slim(e: dict) -> dict:
    start, end = e.get("start", {}), e.get("end", {})
    return {
        "id": e["id"],
        "title": e.get("summary", "(no title)"),
        "start": start.get("dateTime") or start.get("date"),
        "end": end.get("dateTime") or end.get("date"),
        "all_day": "date" in start,
        "location": e.get("location", ""),
        "meet": e.get("hangoutLink", ""),
    }


@store.cached(120)
def _list(start_iso: str, end_iso: str, query: str, limit: int) -> list[dict]:
    kwargs = dict(calendarId="primary", timeMin=start_iso, timeMax=end_iso, singleEvents=True,
                  orderBy="startTime", maxResults=limit)
    if query:
        kwargs["q"] = query
    items = _service().events().list(**kwargs).execute().get("items", [])
    return [_slim(e) for e in items if e.get("status") != "cancelled"]


def list_events(days: int = 1, start: str = "", query: str = "", limit: int = 25) -> list[dict]:
    """Events from `start` (default: now) over the next `days` days."""
    begin = _parse(start) if start else datetime.now().astimezone()
    if not start and days >= 1:
        begin = begin.replace(hour=0, minute=0, second=0, microsecond=0)  # include earlier events today
    end = begin + timedelta(days=max(days, 1))
    return _list(begin.isoformat(), end.isoformat(), query, limit)


def upcoming(hours: int = 48, limit: int = 8) -> dict:
    if not configured():
        return {"configured": False, "events": []}
    now = datetime.now().astimezone()
    return {"configured": True,
            "events": _list(now.isoformat(), (now + timedelta(hours=hours)).isoformat(), "", limit)}


def create_event(title: str, start: str, end: str = "", duration_min: int = 60,
                 location: str = "", description: str = "", all_day: bool = False) -> dict:
    if all_day:
        day = start[:10]
        nxt = (datetime.fromisoformat(day) + timedelta(days=1)).date().isoformat()
        body_time = {"start": {"date": day}, "end": {"date": end[:10] if end else nxt}}
    else:
        s = _parse(start)
        e = _parse(end) if end else s + timedelta(minutes=duration_min)
        body_time = {"start": {"dateTime": s.isoformat()}, "end": {"dateTime": e.isoformat()}}
    body = {"summary": title, "location": location, "description": description, **body_time}
    event = _service().events().insert(calendarId="primary", body=body).execute()
    _list.cache_clear()
    return _slim(event)


def update_event(event_id: str, title: str = "", start: str = "", end: str = "", location: str = "") -> dict:
    svc = _service()
    ev = svc.events().get(calendarId="primary", eventId=event_id).execute()
    if title:
        ev["summary"] = title
    if location:
        ev["location"] = location
    if start:
        old_s, old_e = ev["start"].get("dateTime"), ev["end"].get("dateTime")
        length = (_parse(old_e) - _parse(old_s)) if old_s and old_e else timedelta(hours=1)
        s = _parse(start)
        ev["start"] = {"dateTime": s.isoformat()}
        ev["end"] = {"dateTime": (_parse(end) if end else s + length).isoformat()}
    elif end:
        ev["end"] = {"dateTime": _parse(end).isoformat()}
    updated = svc.events().update(calendarId="primary", eventId=event_id, body=ev).execute()
    _list.cache_clear()
    return _slim(updated)


def delete_event(event_id: str) -> str:
    _service().events().delete(calendarId="primary", eventId=event_id).execute()
    _list.cache_clear()
    return "Event deleted."


def starting_soon(minutes: int = 15) -> list[dict]:
    """Timed events that start within the next `minutes` (for reminders)."""
    if not configured():
        return []
    now = datetime.now().astimezone()
    _list.cache_clear()
    until = now + timedelta(minutes=minutes)
    events = _list(now.isoformat(), until.isoformat(), "", 10)
    return [e for e in events if not e["all_day"] and now <= _parse(e["start"]) <= until]
