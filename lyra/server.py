"""Web server: serves the HUD and the API it talks to."""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import access, config, scheduler, store, voice
from .brain import brain
from .tools import affiliate, content, finance, report, gcal, location, mail, music, news, pc, social, tasks, weather

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("lyra")


@asynccontextmanager
async def lifespan(_: FastAPI):
    scheduler.start()
    yield
    scheduler.sched.shutdown(wait=False)


app = FastAPI(title=config.ASSISTANT_NAME, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=config.WEB_DIR), name="static")

# Paths a phone may load before logging in: the login page itself and the app's code/icons (no personal data).
PUBLIC_PATHS = ("/login", "/static/", "/manifest.webmanifest", "/favicon.ico")


def _is_local(request: Request) -> bool:
    return access.is_local(request.client.host if request.client else "", request.headers.get("host", ""))


@app.middleware("http")
async def guard(request: Request, call_next):
    """This PC gets straight in. Other devices need phone access turned on and a valid login."""
    path = request.url.path
    if _is_local(request):
        return await call_next(request)
    enabled, reason = access.phone_status()
    if not enabled:
        return Response(f"{config.ASSISTANT_NAME} only answers on the PC she runs on. {reason}",
                        status_code=403, media_type="text/plain")
    if path.startswith(PUBLIC_PATHS) or access.valid_token(request.cookies.get(access.COOKIE)):
        return await call_next(request)
    if path.startswith("/api/"):
        return JSONResponse({"error": "Please log in."}, status_code=401)
    return RedirectResponse("/login", status_code=303)


class ChatIn(BaseModel):
    text: str


class SpeakIn(BaseModel):
    text: str


class LocIn(BaseModel):
    lat: float
    lon: float
    accuracy: float | None = None


@app.get("/")
def index():
    return FileResponse(config.WEB_DIR / "index.html")


@app.get("/api/config")
def get_config(request: Request):
    return {"name": config.ASSISTANT_NAME, "user": config.USER_NAME, "wake_words": config.WAKE_WORDS,
            "tts": config.TTS_ENGINE, "remote": not _is_local(request)}


# --- Phone access ------------------------------------------------------------------
LOGIN_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#03070d"><meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<link rel="manifest" href="/manifest.webmanifest"><link rel="apple-touch-icon" href="/static/icon-192.png">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Orbitron:wght@600;900&family=Rajdhani:wght@500;600&display=swap">
<link rel="stylesheet" href="/static/hud.css"><title>{NAME} · Log in</title></head>
<body><div class="grid-bg"></div>
<form id="f" class="boot login">
  <div class="boot-ring"><div class="boot-core"></div></div>
  <h1 class="boot-name">{NAME_UP}</h1><p class="boot-sub">Phone access</p>
  <input id="pw" type="password" autocomplete="current-password" placeholder="Password" required autofocus>
  <button class="btn-glow">Log in</button><p id="msg" class="login-msg"></p>
</form>
<script>
document.getElementById("f").onsubmit = async (e) => {
  e.preventDefault();
  const msg = document.getElementById("msg"); msg.textContent = "";
  const r = await fetch("/login", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password: document.getElementById("pw").value }) });
  if (r.ok) { location.replace("/"); return; }
  msg.textContent = (await r.json().catch(() => ({}))).error || "Couldn't log in.";
};
</script></body></html>"""


class LoginIn(BaseModel):
    password: str


@app.get("/login")
def login_page():
    page = LOGIN_PAGE.replace("{NAME_UP}", config.ASSISTANT_NAME.upper()).replace("{NAME}", config.ASSISTANT_NAME)
    return HTMLResponse(page)


@app.post("/login")
def login(body: LoginIn, request: Request):
    ip = request.client.host if request.client else "?"
    result = access.check_password(ip, body.password)
    if result == "locked":
        return JSONResponse({"error": "Too many wrong tries. Wait 15 minutes."}, status_code=429)
    if result == "bad":
        log.warning("Failed phone login from %s", ip)
        return JSONResponse({"error": "Wrong password."}, status_code=401)
    resp = JSONResponse({"ok": True})
    resp.set_cookie(access.COOKIE, access.make_token(), max_age=access.SESSION_DAYS * 86400,
                    httponly=True, samesite="lax", path="/")
    log.info("Phone logged in from %s", ip)
    return resp


@app.post("/logout")
def logout():
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(access.COOKIE, path="/")
    return resp


@app.get("/manifest.webmanifest")
def manifest():
    return JSONResponse({
        "name": config.ASSISTANT_NAME, "short_name": config.ASSISTANT_NAME, "start_url": "/", "scope": "/",
        "display": "standalone", "background_color": "#03070d", "theme_color": "#03070d",
        "icons": [{"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png"},
                  {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}],
    }, media_type="application/manifest+json")


@app.get("/api/phone")
def phone_setup(request: Request):
    """Phone setup info for the PC's HUD: the address to open and a QR code for it."""
    if not _is_local(request):
        return JSONResponse({"error": "Only available on the PC."}, status_code=403)
    enabled, reason = access.phone_status()
    urls = access.phone_urls() if enabled else []
    listening = config.HOST not in ("127.0.0.1", "localhost")
    if enabled and not listening:
        enabled, reason = False, "HOST in .env is set to this PC only. Remove the HOST line and restart Lyra."
    return {"enabled": enabled, "reason": reason, "urls": urls,
            "qr": access.qr_svg(urls[0]) if enabled and urls else ""}


@app.post("/api/chat")
async def chat(body: ChatIn):
    reply = await asyncio.to_thread(brain.chat, body.text)
    return {"reply": reply}


@app.post("/api/tts")
async def tts(body: SpeakIn):
    try:
        audio = await voice.synthesize(body.text)
    except Exception as e:
        log.warning("TTS failed, browser voice fallback: %s", e)
        audio = None
    if not audio:
        return Response(status_code=204)
    return Response(content=audio, media_type="audio/mpeg")


@app.post("/api/location")
def set_location(body: LocIn):
    location.set_location(body.lat, body.lon, body.accuracy)
    return {"ok": True}


@app.get("/api/pc")
def pc_status():
    return pc.status()


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception as e:
        return {"error": str(e)[:200]}


@app.get("/api/hud")
async def hud():
    jobs = {
        "location": location.get_location,
        "weather": weather.get_weather,
        "mail": lambda: mail.fetch_inbox(8, True),
        "news": lambda: news.get_headlines(10),
        "tasks": tasks.list_tasks,
        "finance": finance.summary,
        "tiktok": social.tiktok_overview,
        "calendar": gcal.upcoming,
        "affiliate": affiliate.summary,
    }
    results = await asyncio.gather(*(asyncio.to_thread(_safe, f) for f in jobs.values()))
    data = dict(zip(jobs, results))
    data["alerts"] = scheduler.recent_alerts()
    data["report"] = store.load("daily_report", None)
    return JSONResponse(data)


@app.post("/api/report")
async def make_report():
    return await asyncio.to_thread(scheduler.run_daily_report)


@app.post("/api/alerts/{alert_id}/spoken")
def alert_spoken(alert_id: str):
    alerts = store.load("alerts", [])
    for a in alerts:
        if a["id"] == alert_id:
            a["speak"] = False
    store.save("alerts", alerts)
    return {"ok": True}


@app.get("/api/spotify")
async def spotify_now():
    return await asyncio.to_thread(_safe, music.now_playing)


class SpotifyIn(BaseModel):
    action: str
    value: int | None = None


@app.post("/api/spotify")
async def spotify_control(body: SpotifyIn):
    try:
        msg = await asyncio.to_thread(music.control, body.action, body.value)
        return {"ok": True, "message": msg}
    except Exception as e:
        return JSONResponse({"ok": False, "message": str(e)[:200]}, status_code=400)


@app.post("/api/tasks/{task_id}/done")
def task_done(task_id: str):
    return {"result": tasks.complete_task(task_id)}


# --- Creator Studio: affiliate catalog + content pipeline -------------------------
class ProductIn(BaseModel):
    name: str
    link: str = ""
    niche: str = ""
    price: float = 0
    commission_rate: float = 0
    notes: str = ""


class IdeaIn(BaseModel):
    idea: str
    product: str = ""
    niche: str = ""
    angle: str = ""


class StageIn(BaseModel):
    stage: str
    video_url: str = ""
    hook: str = ""


class ScriptIn(BaseModel):
    length_sec: int = 30
    style: str = ""


class CsvIn(BaseModel):
    filename: str = "upload.csv"
    text: str


def _err(result, status: int = 404):
    return JSONResponse({"error": result}, status_code=status) if isinstance(result, str) else result


@app.get("/api/creator")
def creator():
    return {"summary": affiliate.summary(), "products": affiliate.list_products(include_inactive=True),
            "pipeline": content.pipeline(include_posted=True), "currency": config.CURRENCY,
            "language": config.CONTENT_LANGUAGE}


@app.post("/api/products")
def product_add(body: ProductIn):
    return affiliate.add_product(**body.model_dump())


@app.post("/api/products/{product_id}/active")
def product_toggle(product_id: str):
    p = affiliate.find_product(product_id)
    if not p:
        return _err("No such product.")
    return affiliate.update_product(product_id, active=not p.get("active", True))


@app.post("/api/products/check")
async def products_check():
    return await asyncio.to_thread(scheduler.check_affiliate_links)


@app.post("/api/affiliate/import")
def affiliate_import(body: CsvIn):
    return affiliate.import_csv_text(body.text, body.filename)


@app.post("/api/content")
def content_add(body: IdeaIn):
    return content.new_idea(**body.model_dump())


@app.get("/api/content/{item_id}")
def content_get(item_id: str):
    return _err(content.get_item(item_id))


@app.post("/api/content/{item_id}/script")
async def content_script(item_id: str, body: ScriptIn):
    try:
        return _err(await asyncio.to_thread(content.write_script, item_id, body.length_sec, body.style))
    except Exception as e:
        log.exception("script writing failed")
        return JSONResponse({"error": f"Couldn't write the script: {str(e)[:200]}"}, status_code=500)


@app.post("/api/content/{item_id}/stage")
def content_stage(item_id: str, body: StageIn):
    return _err(content.set_stage(item_id, body.stage, body.video_url, body.hook), 400)


@app.delete("/api/content/{item_id}")
def content_delete(item_id: str):
    return {"result": content.delete_item(item_id)}


@app.get("/api/weekly")
def weekly_get():
    return report.latest() or {}


@app.post("/api/weekly")
async def weekly_new():
    return await asyncio.to_thread(scheduler.run_weekly_report)
