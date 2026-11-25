"""Mail over IMAP/SMTP. Works with Gmail, Outlook, Yahoo, iCloud (use an app password)."""
import email
import imaplib
import smtplib
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime

from .. import config, store


def configured() -> bool:
    return bool(config.MAIL_USER and config.MAIL_PASSWORD)


def _decode(value: str | None) -> str:
    return str(make_header(decode_header(value))) if value else ""


def _body_text(msg: email.message.Message) -> str:
    parts = msg.walk() if msg.is_multipart() else [msg]
    for part in parts:
        if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition")):
            payload = part.get_payload(decode=True) or b""
            return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    return ""


def _connect() -> imaplib.IMAP4_SSL:
    conn = imaplib.IMAP4_SSL(config.IMAP_HOST)
    conn.login(config.MAIL_USER, config.MAIL_PASSWORD)
    conn.select("INBOX", readonly=True)  # read-only: checking mail never marks it as read
    return conn


@store.cached(90)
def fetch_inbox(limit: int = 10, unread_only: bool = True) -> dict:
    if not configured():
        return {"configured": False, "unread": 0, "messages": []}
    conn = _connect()
    try:
        _, unseen = conn.uid("search", None, "UNSEEN")
        unseen_uids = unseen[0].split()
        if unread_only:
            uids = unseen_uids
        else:
            _, all_ = conn.uid("search", None, "ALL")
            uids = all_[0].split()
        messages = []
        for uid in reversed(uids[-limit:]):
            _, data = conn.uid("fetch", uid, "(BODY.PEEK[])")
            msg = email.message_from_bytes(data[0][1])
            name, addr = parseaddr(_decode(msg.get("From")))
            try:
                date = parsedate_to_datetime(msg.get("Date")).isoformat()
            except (TypeError, ValueError):
                date = ""
            messages.append({
                "uid": uid.decode(),
                "from_name": name or addr,
                "from": addr.lower(),
                "subject": _decode(msg.get("Subject")) or "(no subject)",
                "date": date,
                "snippet": " ".join(_body_text(msg).split())[:400],
                "unread": uid in unseen_uids,
            })
        return {"configured": True, "unread": len(unseen_uids), "messages": messages}
    finally:
        conn.logout()


def read_email(uid: str) -> dict:
    conn = _connect()
    try:
        _, data = conn.uid("fetch", uid.encode(), "(BODY.PEEK[])")
        msg = email.message_from_bytes(data[0][1])
        return {
            "from": _decode(msg.get("From")),
            "subject": _decode(msg.get("Subject")),
            "date": msg.get("Date", ""),
            "body": _body_text(msg)[:6000],
        }
    finally:
        conn.logout()


def send_email(to: str, subject: str, body: str) -> str:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = config.MAIL_USER, to, subject
    msg.set_content(body)
    with smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT) as s:
        s.login(config.MAIL_USER, config.MAIL_PASSWORD)
        s.send_message(msg)
    return f"Sent to {to}."


def rule_based_importance(m: dict) -> bool:
    text = f"{m['subject']} {m['snippet']}".lower()
    return m["from"] in config.IMPORTANT_SENDERS or any(k in text for k in config.IMPORTANT_KEYWORDS)
