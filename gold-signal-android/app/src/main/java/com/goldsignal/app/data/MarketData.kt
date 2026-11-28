package com.goldsignal.app.data

import com.goldsignal.app.core.Candle
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.time.LocalDateTime
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter

data class MarketSnapshot(val m15: List<Candle>, val h1: List<Candle>, val source: String)

/**
 * Loads gold candles.
 *  - With a free Twelve Data API key: real spot XAU/USD (matches your broker closely).
 *  - Without a key: Yahoo Finance gold futures (GC=F). Direction is the same as spot, but the
 *    price is usually a few dollars higher, so the app shows SL/TP as distances too.
 */
class MarketData {

    suspend fun load(twelveDataKey: String): MarketSnapshot = coroutineScope {
        if (twelveDataKey.isNotBlank()) {
            val m15 = async { twelveData("15min", twelveDataKey) }
            val h1 = async { twelveData("1h", twelveDataKey) }
            MarketSnapshot(m15.await(), h1.await(), "XAU/USD spot · Twelve Data")
        } else {
            val m15 = async { yahoo("15m", "5d") }
            val h1 = async { yahoo("60m", "1mo") }
            MarketSnapshot(m15.await(), h1.await(), "Gold futures (GC=F) · Yahoo Finance")
        }
    }

    /** Longer history for the backtest: about 60 days of 15M (Yahoo's limit) and 1 year of 1H. */
    suspend fun loadHistory(twelveDataKey: String): MarketSnapshot = coroutineScope {
        if (twelveDataKey.isNotBlank()) {
            val m15 = async { twelveData("15min", twelveDataKey, 5000) }
            val h1 = async { twelveData("1h", twelveDataKey, 5000) }
            MarketSnapshot(m15.await(), h1.await(), "XAU/USD spot · Twelve Data")
        } else {
            // Yahoo serves at most ~60 days of 15M; fall back to 1 month if it refuses.
            val m15 = async { runCatching { yahoo("15m", "60d") }.getOrElse { yahoo("15m", "1mo") } }
            val h1 = async { yahoo("60m", "1y") }
            MarketSnapshot(m15.await(), h1.await(), "Gold futures (GC=F) · Yahoo Finance")
        }
    }

    private suspend fun yahoo(interval: String, range: String): List<Candle> {
        val json = get("https://query1.finance.yahoo.com/v8/finance/chart/GC%3DF?interval=$interval&range=$range")
        val result = JSONObject(json).getJSONObject("chart").getJSONArray("result").getJSONObject(0)
        val ts = result.getJSONArray("timestamp")
        val q = result.getJSONObject("indicators").getJSONArray("quote").getJSONObject(0)
        val o = q.getJSONArray("open")
        val h = q.getJSONArray("high")
        val l = q.getJSONArray("low")
        val c = q.getJSONArray("close")
        val out = ArrayList<Candle>(ts.length())
        for (i in 0 until ts.length()) {
            if (o.isNull(i) || h.isNull(i) || l.isNull(i) || c.isNull(i)) continue
            out += Candle(ts.getLong(i) * 1000, o.getDouble(i), h.getDouble(i), l.getDouble(i), c.getDouble(i))
        }
        return out
    }

    private suspend fun twelveData(interval: String, key: String, size: Int = 400): List<Candle> {
        val k = URLEncoder.encode(key.trim(), "UTF-8")
        val json = JSONObject(
            get("https://api.twelvedata.com/time_series?symbol=XAU/USD&interval=$interval&outputsize=$size&timezone=UTC&apikey=$k")
        )
        if (json.optString("status") == "error") {
            throw IllegalStateException("Twelve Data: ${json.optString("message", "request failed")}")
        }
        val values = json.getJSONArray("values")
        val fmt = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss")
        val out = ArrayList<Candle>(values.length())
        for (i in values.length() - 1 downTo 0) { // API returns newest first
            val v = values.getJSONObject(i)
            val time = LocalDateTime.parse(v.getString("datetime"), fmt).toInstant(ZoneOffset.UTC).toEpochMilli()
            out += Candle(time, v.getString("open").toDouble(), v.getString("high").toDouble(),
                v.getString("low").toDouble(), v.getString("close").toDouble())
        }
        return out
    }

    private suspend fun get(url: String): String = withContext(Dispatchers.IO) {
        val conn = URL(url).openConnection() as HttpURLConnection
        try {
            conn.connectTimeout = 15_000
            conn.readTimeout = 15_000
            conn.setRequestProperty("User-Agent", "Mozilla/5.0 (Android) GoldSignal/1.0")
            val code = conn.responseCode
            if (code !in 200..299) throw IllegalStateException("Price server returned HTTP $code")
            conn.inputStream.bufferedReader().use { it.readText() }
        } finally {
            conn.disconnect()
        }
    }
}
