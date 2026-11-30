"""Web server: serves the HUD and the API it talks to."""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config, scheduler, store, voice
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
def get_config():
    return {"name": config.ASSISTANT_NAME, "user": config.USER_NAME, "wake_words": config.WAKE_WORDS,
            "tts": config.TTS_ENGINE}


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
