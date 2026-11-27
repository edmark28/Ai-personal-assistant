package com.lyra.assistant.services

import org.json.JSONObject

/** Weather from Open-Meteo (free, no key needed). */
object Weather {
    private val codes = mapOf(
        0 to "clear sky", 1 to "mainly clear", 2 to "partly cloudy", 3 to "overcast", 45 to "fog", 48 to "freezing fog",
        51 to "light drizzle", 53 to "drizzle", 55 to "heavy drizzle", 61 to "light rain", 63 to "rain",
        65 to "heavy rain", 66 to "freezing rain", 67 to "heavy freezing rain", 71 to "light snow", 73 to "snow",
        75 to "heavy snow", 80 to "light showers", 81 to "showers", 82 to "violent showers",
        95 to "thunderstorm", 96 to "thunderstorm with hail", 99 to "severe thunderstorm with hail",
    )

    fun describe(code: Int) = codes[code] ?: "mixed conditions"

    fun icon(code: Int) = when (code) {
        0, 1 -> "☀"
        2 -> "⛅"
        3, 45, 48 -> "☁"
        in 51..67, in 80..82 -> "☂"
        in 71..77 -> "❄"
        in 95..99 -> "⚡"
        else -> "☁"
    }

    fun fetch(lat: Double, lon: Double, imperial: Boolean, days: Int = 3): JSONObject {
        val units = if (imperial) "&temperature_unit=fahrenheit&wind_speed_unit=mph&precipitation_unit=inch" else ""
        return Http.getJson(
            "https://api.open-meteo.com/v1/forecast?latitude=$lat&longitude=$lon" +
                "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,precipitation" +
                "&hourly=precipitation_probability,weather_code,temperature_2m" +
                "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,uv_index_max,sunrise,sunset" +
                "&timezone=auto&forecast_days=${days.coerceIn(1, 7)}$units"
        )
    }

    /** Compact text for Claude. */
    fun summary(lat: Double, lon: Double, imperial: Boolean, days: Int = 3): String {
        val j = fetch(lat, lon, imperial, days)
        val c = j.getJSONObject("current")
        val u = if (imperial) "°F" else "°C"
        val sb = StringBuilder()
        sb.append("Now: ${c.optDouble("temperature_2m")}$u (feels ${c.optDouble("apparent_temperature")}$u), ")
            .append(describe(c.optInt("weather_code"))).append(", humidity ${c.optInt("relative_humidity_2m")}%, ")
            .append("wind ${c.optDouble("wind_speed_10m")} ${if (imperial) "mph" else "km/h"}.\n")
        val h = j.getJSONObject("hourly")
        val times = h.getJSONArray("time")
        val probs = h.getJSONArray("precipitation_probability")
        val now = c.optString("time").take(13)
        var start = (0 until times.length()).firstOrNull { times.getString(it).take(13) >= now } ?: 0
        sb.append("Next 12h rain chance: ")
        for (i in start until minOf(start + 12, times.length()) step 3) {
            sb.append("${times.getString(i).substring(11, 16)} ${probs.optInt(i)}%; ")
        }
        sb.append("\n")
        val d = j.getJSONObject("daily")
        for (i in 0 until d.getJSONArray("time").length()) {
            sb.append("${d.getJSONArray("time").getString(i)}: ${describe(d.getJSONArray("weather_code").optInt(i))}, ")
                .append("${d.getJSONArray("temperature_2m_min").optDouble(i)}-${d.getJSONArray("temperature_2m_max").optDouble(i)}$u, ")
                .append("rain ${d.getJSONArray("precipitation_probability_max").optInt(i)}%, UV ${d.getJSONArray("uv_index_max").optDouble(i)}\n")
        }
        start += 0
        return sb.toString()
    }
}
