"""Phone access: lets your phone (or another device on your home Wi-Fi) use Lyra, behind a password.

Requests from this PC itself never need a password. Every other device must log in with LYRA_PASSWORD, and
only when PHONE_ACCESS=true. Sessions are signed cookies that last 30 days; changing the password logs every
device out. Five wrong passwords from one address lock it out for 15 minutes.
"""
import hashlib
import hmac
import ipaddress
import secrets
import socket
import time
from collections import defaultdict, deque

from . import config, store

COOKIE = "lyra_session"
SESSION_DAYS = 30
MIN_PASSWORD = 8
MAX_FAILS, FAIL_WINDOW = 5, 15 * 60
LOOPBACK_IPS = {"127.0.0.1", "::1"}
LOCAL_NAMES = {"127.0.0.1", "::1", "localhost"}
_fails: dict = defaultdict(deque)


def _hostname(host_header: str) -> str:
    h = (host_header or "").strip().lower()
    if h.startswith("["):  # [::1]:8765
        return h[1:h.find("]")] if "]" in h else h
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


def is_local(client_ip: str, host_header: str) -> bool:
    """True only for this PC talking to itself by a loopback name.

    Checking the Host header as well stops a web page from reaching Lyra through a hostname it controls
    (DNS rebinding)."""
    return client_ip in LOOPBACK_IPS and _hostname(host_header) in LOCAL_NAMES


def phone_status() -> tuple[bool, str]:
    """(enabled, reason if not)."""
    if not config.PHONE_ACCESS:
        return False, "Phone access is off. Set PHONE_ACCESS=true in .env and restart Lyra."
    if len(config.LYRA_PASSWORD) < MIN_PASSWORD:
        return False, f"Set LYRA_PASSWORD in .env (at least {MIN_PASSWORD} characters) and restart Lyra."
    return True, ""


def phone_enabled() -> bool:
    return phone_status()[0]


def _secret() -> bytes:
    path = store.DATA_DIR / "session_secret"
    if not path.exists():
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip().encode()


def _sign(payload: str) -> str:
    # The password is part of the key, so changing it invalidates every existing session.
    key = _secret() + b"|" + hashlib.sha256(config.LYRA_PASSWORD.encode()).digest()
    return hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()


def make_token(now: float | None = None) -> str:
    expiry = int((now or time.time()) + SESSION_DAYS * 86400)
    payload = f"{expiry}.{secrets.token_hex(8)}"
    return f"{payload}.{_sign(payload)}"


def valid_token(token: str | None, now: float | None = None) -> bool:
    if not token or not phone_enabled():
        return False
    try:
        expiry, nonce, sig = token.split(".")
        if int(expiry) < (now or time.time()):
            return False
    except ValueError:
        return False
    return hmac.compare_digest(sig, _sign(f"{expiry}.{nonce}"))


def check_password(ip: str, password: str, now: float | None = None) -> str:
    """'ok', 'bad' or 'locked'."""
    now = now or time.time()
    fails = _fails[ip]
    while fails and now - fails[0] > FAIL_WINDOW:
        fails.popleft()
    if len(fails) >= MAX_FAILS:
        return "locked"
    if phone_enabled() and hmac.compare_digest(password.encode(), config.LYRA_PASSWORD.encode()):
        fails.clear()
        return "ok"
    fails.append(now)
    return "bad"


def lan_addresses() -> list[str]:
    """This PC's private (home network) IPv4 addresses, best guess first."""
    found = []
    try:  # the address the OS would use to reach the internet; no packet is actually sent
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.254.254.254", 1))
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    out = []
    for ip in found:
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if addr.is_private and not addr.is_loopback and not addr.is_link_local and ip not in out:
            out.append(ip)
    return out


def phone_urls() -> list[str]:
    return [f"http://{ip}:{config.PORT}" for ip in lan_addresses()]


def qr_svg(text: str) -> str:
    import qrcode
    import qrcode.image.svg

    img = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    return img.to_string(encoding="unicode")
