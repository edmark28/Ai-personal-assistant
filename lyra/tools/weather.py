"""Weather from Open-Meteo (free, no API key)."""
import requests

from .. import config, store
from .location import get_location

CODES = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "freezing fog",
    51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain",
    66: "freezing rain", 67: "heavy freezing rain", 71: "light snow", 73: "snow", 75: "heavy snow",
    80: "rain showers", 81: "heavy showers", 82: "violent showers", 95: "thunderstorm",
    96: "thunderstorm with hail", 99: "severe thunderstorm",
}


@store.cached(600)
def _fetch(lat: float, lon: float) -> dict:
    imperial = config.UNITS == "imperial"
    r = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 3,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "temperature_unit": "fahrenheit" if imperial else "celsius",
            "wind_speed_unit": "mph" if imperial else "kmh",
        },
        timeout=10,
    )
    r.raise_for_status()
    return r.json()


def get_weather() -> dict:
    loc = get_location()
    d = _fetch(round(loc["lat"], 2), round(loc["lon"], 2))
    c, daily = d["current"], d["daily"]
    unit = "°F" if config.UNITS == "imperial" else "°C"
    return {
        "place": loc.get("city", ""),
        "unit": unit,
        "temp": round(c["temperature_2m"]),
        "feels_like": round(c["apparent_temperature"]),
        "humidity": c["relative_humidity_2m"],
        "wind": f"{round(c['wind_speed_10m'])} {'mph' if config.UNITS == 'imperial' else 'km/h'}",
        "condition": CODES.get(c["weather_code"], "unknown"),
        "code": c["weather_code"],
        "forecast": [
            {
                "date": daily["time"][i],
                "condition": CODES.get(daily["weather_code"][i], "unknown"),
                "high": round(daily["temperature_2m_max"][i]),
                "low": round(daily["temperature_2m_min"][i]),
                "rain_chance": daily["precipitation_probability_max"][i],
            }
            for i in range(len(daily["time"]))
        ],
    }
