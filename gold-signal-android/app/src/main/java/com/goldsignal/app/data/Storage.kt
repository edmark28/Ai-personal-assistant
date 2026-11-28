package com.goldsignal.app.data

import android.content.Context
import com.goldsignal.app.core.Action
import com.goldsignal.app.core.Trade
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** Saves trades as a JSON file in the app's private storage. */
class TradeStore(context: Context) {
    private val file = File(context.filesDir, "trades.json")

    fun load(): List<Trade> {
        if (!file.exists()) return emptyList()
        return try {
            val arr = JSONArray(file.readText())
            (0 until arr.length()).map { i ->
                val o = arr.getJSONObject(i)
                Trade(
                    id = o.getLong("id"),
                    time = o.getLong("time"),
                    direction = Action.valueOf(o.getString("direction")),
                    lots = o.getDouble("lots"),
                    entry = if (o.isNull("entry")) null else o.getDouble("entry"),
                    exit = if (o.isNull("exit")) null else o.getDouble("exit"),
                    pnl = o.getDouble("pnl"),
                    note = o.optString("note", ""),
                )
            }
        } catch (e: Exception) {
            emptyList()
        }
    }

    fun save(trades: List<Trade>) {
        val arr = JSONArray()
        trades.forEach { t ->
            arr.put(JSONObject().apply {
                put("id", t.id)
                put("time", t.time)
                put("direction", t.direction.name)
                put("lots", t.lots)
                put("entry", t.entry ?: JSONObject.NULL)
                put("exit", t.exit ?: JSONObject.NULL)
                put("pnl", t.pnl)
                put("note", t.note)
            })
        }
        val tmp = File(file.parentFile, "trades.json.tmp")
        tmp.writeText(arr.toString())
        tmp.renameTo(file)
    }
}

data class Settings(
    val balance: Double = 0.0,
    val riskPercent: Double = 1.0,
    val contractSize: Double = 100.0,
    val dailyLossLimit: Double = 0.0,
    val dailyTarget: Double = 0.0,
    val twelveDataKey: String = "",
    val alertsEnabled: Boolean = true,
    val alertMinConfidence: Int = 60,
    val sessionOnly: Boolean = true,
)

class SettingsStore(context: Context) {
    private val prefs = context.getSharedPreferences("settings", Context.MODE_PRIVATE)

    fun load() = Settings(
        balance = prefs.getFloat("balance", 0f).toDouble(),
        riskPercent = prefs.getFloat("riskPercent", 1f).toDouble(),
        contractSize = prefs.getFloat("contractSize", 100f).toDouble(),
        dailyLossLimit = prefs.getFloat("dailyLossLimit", 0f).toDouble(),
        dailyTarget = prefs.getFloat("dailyTarget", 0f).toDouble(),
        twelveDataKey = prefs.getString("twelveDataKey", "") ?: "",
        alertsEnabled = prefs.getBoolean("alertsEnabled", true),
        alertMinConfidence = prefs.getInt("alertMinConfidence", 60),
        sessionOnly = prefs.getBoolean("sessionOnly", true),
    )

    fun save(s: Settings) {
        prefs.edit()
            .putFloat("balance", s.balance.toFloat())
            .putFloat("riskPercent", s.riskPercent.toFloat())
            .putFloat("contractSize", s.contractSize.toFloat())
            .putFloat("dailyLossLimit", s.dailyLossLimit.toFloat())
            .putFloat("dailyTarget", s.dailyTarget.toFloat())
            .putString("twelveDataKey", s.twelveDataKey)
            .putBoolean("alertsEnabled", s.alertsEnabled)
            .putInt("alertMinConfidence", s.alertMinConfidence)
            .putBoolean("sessionOnly", s.sessionOnly)
            .apply()
    }
}
