"""Where are you? Browser GPS first, then .env defaults, then IP geolocation."""
import time

import requests

from .. import config, store

UA = {"User-Agent": "lyra-assistant/1.0"}


def set_location(lat: float, lon: float, accuracy: float | None = None) -> None:
    store.save("location", {"lat": lat, "lon": lon, "accuracy": accuracy, "ts": time.time(), "source": "device"})
    _reverse.cache_clear()


@store.cached(3600)
def _reverse(lat: float, lon: float) -> dict:
    r = requests.get(
        "https://api.bigdatacloud.net/data/reverse-geocode-client",
        params={"latitude": lat, "longitude": lon, "localityLanguage": "en"},
        headers=UA, timeout=8,
    )
    r.raise_for_status()
    d = r.json()
    return {
        "city": d.get("city") or d.get("locality") or "",
        "region": d.get("principalSubdivision", ""),
        "country": d.get("countryName", ""),
    }


@store.cached(3600)
def _ip_location() -> dict:
    r = requests.get("https://ipapi.co/json/", headers=UA, timeout=8)
    r.raise_for_status()
    d = r.json()
    return {"lat": d["latitude"], "lon": d["longitude"], "city": d.get("city", ""),
            "region": d.get("region", ""), "country": d.get("country_name", ""), "source": "ip"}


def get_location() -> dict:
    saved = store.load("location", None)
    if saved and time.time() - saved.get("ts", 0) < 6 * 3600:
        loc = dict(saved)
    elif config.DEFAULT_LAT and config.DEFAULT_LON:
        loc = {"lat": float(config.DEFAULT_LAT), "lon": float(config.DEFAULT_LON), "source": "config"}
    else:
        return _ip_location()
    try:
        loc.update(_reverse(round(loc["lat"], 3), round(loc["lon"], 3)))
    except requests.RequestException:
        pass
    return loc


def describe_location() -> str:
    loc = get_location()
    place = ", ".join(p for p in (loc.get("city"), loc.get("region"), loc.get("country")) if p)
    return f"{place or 'Unknown place'} (lat {loc['lat']:.4f}, lon {loc['lon']:.4f}; source: {loc['source']})"
