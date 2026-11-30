"""Start Lyra.

    python run.py               start and open the HUD
    python run.py --startup     used by the Windows startup shortcut: waits for the
                                network, runs in the background, logs to data/lyra.log
    python run.py --no-browser  start without opening the HUD
"""
import argparse
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG_FILE = ROOT / "data" / "lyra.log"


def _windowless_logging() -> None:
    """pythonw.exe has no console; send all output to data/lyra.log instead."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    LOG_FILE.parent.mkdir(exist_ok=True)
    if LOG_FILE.exists() and LOG_FILE.stat().st_size > 5_000_000:
        LOG_FILE.replace(LOG_FILE.with_suffix(".old.log"))
    log = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log
    print(f"\n===== Lyra starting {time.strftime('%Y-%m-%d %H:%M:%S')} =====")


_windowless_logging()  # must run before uvicorn/logging grab sys.stderr

import uvicorn  # noqa: E402

from lyra import config  # noqa: E402


def port_open(host: str, port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def wait_for(predicate, timeout: float) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return True
        time.sleep(1)
    return False


def internet_up() -> bool:
    try:
        socket.create_connection(("api.anthropic.com", 443), timeout=3).close()
        return True
    except OSError:
        return False


def open_hud(url: str) -> None:
    """Open the HUD as a clean app window (Edge/Chrome) on Windows, or a normal tab elsewhere."""
    if os.name == "nt" and config.env("HUD_APP_WINDOW", "true").lower() == "true":
        candidates = [
            r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
            r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
            r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
            r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
            r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
        ]
        for path in map(os.path.expandvars, candidates):
            if os.path.exists(path):
                subprocess.Popen([path, f"--app={url}", "--start-maximized"])
                return
    webbrowser.open(url)


def main() -> None:
    ap = argparse.ArgumentParser(description=f"Start {config.ASSISTANT_NAME}")
    ap.add_argument("--startup", action="store_true", help="launched at Windows login")
    ap.add_argument("--no-browser", action="store_true", help="don't open the HUD")
    args = ap.parse_args()

    host = "127.0.0.1" if config.HOST in ("0.0.0.0", "") else config.HOST
    url = f"http://{host}:{config.PORT}"
    show_hud = not args.no_browser and (
        not args.startup or config.env("OPEN_HUD_ON_START", "true").lower() == "true")

    # Already running (e.g. desktop shortcut clicked twice): just bring up the HUD.
    if port_open(host, config.PORT):
        print(f"{config.ASSISTANT_NAME} is already running at {url}")
        if not args.no_browser:
            open_hud(url)
        return

    if args.startup:
        wait_for(internet_up, timeout=120)  # Wi-Fi often isn't ready right at login

    if show_hud:
        def open_when_ready():
            if wait_for(lambda: port_open(host, config.PORT), timeout=60):
                open_hud(url)
        threading.Thread(target=open_when_ready, daemon=True).start()

    print(f"\n  {config.ASSISTANT_NAME} is waking up at {url}")
    if config.PHONE_ACCESS:
        from lyra import access
        enabled, reason = access.phone_status()
        phone = access.phone_urls()
        print(f"  On your phone (same Wi-Fi): {phone[0]}" if enabled and phone else f"  Phone access: {reason}")
    print()
    uvicorn.run("lyra.server:app", host=config.HOST, port=config.PORT, log_level="warning")


if __name__ == "__main__":
    main()
