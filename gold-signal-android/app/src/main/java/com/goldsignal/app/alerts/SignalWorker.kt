package com.goldsignal.app.alerts

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.goldsignal.app.core.SignalEngine
import com.goldsignal.app.data.MarketData
import com.goldsignal.app.data.SettingsStore

/** Background check: fetch prices, run the signal engine, notify if a new signal appeared. */
class SignalWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        val settings = SettingsStore(applicationContext).load()
        if (!settings.alertsEnabled) return Result.success()
        return try {
            val snap = MarketData().load(settings.twelveDataKey)
            val signal = SignalEngine.analyze(snap.m15, snap.h1, System.currentTimeMillis(), settings.sessionOnly)
            SignalAlerts.process(applicationContext, signal)
            Result.success()
        } catch (e: Exception) {
            // Network hiccup or market closed: just try again at the next 15-minute slot.
            Result.success()
        }
    }
}
