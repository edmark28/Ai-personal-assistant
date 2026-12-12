"""Profile Finder: a phone app that finds someone's social media accounts.

    python app.py              start on port 8790 and print the address to open on your phone
    python app.py --port 9000  use another port

The checks run here on the computer, because a phone browser isn't allowed to ask other websites whether a
profile exists. Open the printed address on a phone on the same Wi-Fi and "Add to Home screen" to install it.
"""
import argparse
import asyncio
import socket
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import finder

STATIC = Path(__file__).resolve().parent / "static"
app = FastAPI(title="Profile Finder")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js")
def service_worker():
    return FileResponse(STATIC / "sw.js", media_type="text/javascript")


@app.get("/api/search")
async def search(q: str = "", mode: str = "auto"):
    if mode not in ("auto", "username", "name"):
        mode = "auto"
    result = await asyncio.to_thread(finder.find, q[:120], mode)
    return JSONResponse(result, status_code=400 if "error" in result else 200)


@app.get("/api/sites")
def sites():
    return [{"name": s["name"], "category": s["cat"], "checked": s["kind"] != "manual"} for s in finder.SITES]


def lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.254.254.254", 1))  # no packet is sent; picks the Wi-Fi address
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Profile Finder")
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--host", default="0.0.0.0", help="0.0.0.0 = reachable from your phone on the same Wi-Fi")
    args = ap.parse_args()
    print(f"\n  Profile Finder is running.\n  On this computer: http://127.0.0.1:{args.port}")
    if args.host == "0.0.0.0":
        print(f"  On your phone (same Wi-Fi): http://{lan_ip()}:{args.port}\n")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
