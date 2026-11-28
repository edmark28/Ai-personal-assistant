package com.goldsignal.app.alerts

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import com.goldsignal.app.MainActivity
import com.goldsignal.app.R
import com.goldsignal.app.core.Action
import com.goldsignal.app.core.AlertPolicy
import com.goldsignal.app.core.AlertState
import com.goldsignal.app.core.Signal
import com.goldsignal.app.data.SettingsStore
import java.util.Locale
import java.util.concurrent.TimeUnit

/** Push notifications for new BUY / SELL signals. Shared by the background worker and the open app. */
object SignalAlerts {
    private const val CHANNEL_ID = "signals"
    private const val WORK_NAME = "signal-check"
    private const val NOTIFICATION_ID = 1001

    /** Runs a fresh signal through the alert rules and notifies if it's new. Thread-safe. */
    @Synchronized
    fun process(context: Context, signal: Signal) {
        val settings = SettingsStore(context).load()
        if (!settings.alertsEnabled) return
        val prefs = context.getSharedPreferences("alerts", Context.MODE_PRIVATE)
        val state = AlertState(
            lastSeen = Action.valueOf(prefs.getString("lastSeen", "WAIT")!!),
            lastAlertAction = Action.valueOf(prefs.getString("lastAlertAction", "WAIT")!!),
            lastAlertTime = prefs.getLong("lastAlertTime", 0),
        )
        val decision = AlertPolicy.evaluate(state, signal, settings.alertMinConfidence, System.currentTimeMillis())
        if (decision.notify) show(context, signal)
        prefs.edit()
            .putString("lastSeen", decision.newState.lastSeen.name)
            .putString("lastAlertAction", decision.newState.lastAlertAction.name)
            .putLong("lastAlertTime", decision.newState.lastAlertTime)
            .apply()
    }

    fun canNotify(context: Context): Boolean =
        Build.VERSION.SDK_INT < 33 ||
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) ==
            PackageManager.PERMISSION_GRANTED

    private fun show(context: Context, s: Signal) {
        if (!canNotify(context)) return
        ensureChannel(context)
        fun p(v: Double?) = v?.let { String.format(Locale.US, "%,.2f", it) } ?: "—"
        val title = "${s.action} XAU/USD · ${s.confidence}% confidence"
        val body = "Entry ${p(s.price)} · SL ${p(s.stopLoss)} · TP1 ${p(s.takeProfit1)} · TP2 ${p(s.takeProfit2)}"
        val open = PendingIntent.getActivity(
            context, 0,
            Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val n = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_stat_signal)
            .setColor(if (s.action == Action.BUY) 0xFF22C55E.toInt() else 0xFFEF4444.toInt())
            .setContentTitle(title)
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText("$body\n${s.reasons.firstOrNull()?.text ?: ""}"))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setCategory(NotificationCompat.CATEGORY_RECOMMENDATION)
            .setContentIntent(open)
            .setAutoCancel(true)
            .build()
        try {
            NotificationManagerCompat.from(context).notify(NOTIFICATION_ID, n)
        } catch (_: SecurityException) {
            // Permission revoked between the check and the call.
        }
    }

    private fun ensureChannel(context: Context) {
        val nm = context.getSystemService(NotificationManager::class.java)
        if (nm.getNotificationChannel(CHANNEL_ID) == null) {
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "Trade signals", NotificationManager.IMPORTANCE_HIGH).apply {
                    description = "Alerts when a new BUY or SELL signal appears on XAU/USD"
                }
            )
        }
    }

    /** Starts (or stops) the background check that runs every 15 minutes, even with the app closed. */
    fun schedule(context: Context, enabled: Boolean) {
        val wm = WorkManager.getInstance(context)
        if (!enabled) {
            wm.cancelUniqueWork(WORK_NAME)
            return
        }
        val request = PeriodicWorkRequestBuilder<SignalWorker>(15, TimeUnit.MINUTES)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .build()
        wm.enqueueUniquePeriodicWork(WORK_NAME, ExistingPeriodicWorkPolicy.KEEP, request)
    }
}
