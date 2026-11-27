package com.lyra.assistant.alerts

import android.app.AlarmManager
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import com.lyra.assistant.LyraApp
import com.lyra.assistant.MainActivity
import com.lyra.assistant.R
import com.lyra.assistant.core.Assistant
import com.lyra.assistant.services.Task
import java.util.Calendar
import java.util.concurrent.TimeUnit

/** Exact alarms for reminders and calls, plus the background email watcher. */
object Scheduler {
    const val ACTION_TASK = "com.lyra.assistant.TASK"
    const val ACTION_CALL = "com.lyra.assistant.CALL"
    const val ACTION_BRIEFING = "com.lyra.assistant.BRIEFING"
    const val CALL_NOTIFICATION_ID = 4242

    fun ensureBackgroundJobs(ctx: Context) {
        val req = PeriodicWorkRequestBuilder<WatchWorker>(15, TimeUnit.MINUTES)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .build()
        WorkManager.getInstance(ctx).enqueueUniquePeriodicWork("lyra_watch", ExistingPeriodicWorkPolicy.KEEP, req)
        scheduleBriefing(ctx)
    }

    private fun alarmManager(ctx: Context) = ctx.getSystemService(AlarmManager::class.java)

    private fun setExact(ctx: Context, at: Long, pi: PendingIntent) {
        val am = alarmManager(ctx)
        if (Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms()) {
            am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi)
        } else {
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi)
        }
    }

    private fun pending(ctx: Context, action: String, code: Int, extras: Intent.() -> Unit = {}): PendingIntent =
        PendingIntent.getBroadcast(
            ctx, code, Intent(ctx, AlarmReceiver::class.java).setAction(action).apply(extras),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

    fun scheduleTask(ctx: Context, t: Task) {
        val due = t.due ?: return
        setExact(ctx, due, pending(ctx, ACTION_TASK, t.id.toInt()) { putExtra("id", t.id) })
    }

    fun cancelTask(ctx: Context, id: Long) = alarmManager(ctx).cancel(pending(ctx, ACTION_TASK, id.toInt()) { putExtra("id", id) })

    fun scheduleCall(ctx: Context, at: Long, message: String) =
        setExact(ctx, at, pending(ctx, ACTION_CALL, (at / 1000).toInt()) { putExtra("message", message) })

    fun scheduleBriefing(ctx: Context) {
        val pi = pending(ctx, ACTION_BRIEFING, 777)
        val hhmm = Assistant.settings.morningBriefing.split(":").mapNotNull { it.trim().toIntOrNull() }
        if (hhmm.size != 2) { alarmManager(ctx).cancel(pi); return }
        val c = Calendar.getInstance().apply {
            set(Calendar.HOUR_OF_DAY, hhmm[0]); set(Calendar.MINUTE, hhmm[1]); set(Calendar.SECOND, 0)
            if (timeInMillis <= System.currentTimeMillis()) add(Calendar.DAY_OF_YEAR, 1)
        }
        setExact(ctx, c.timeInMillis, pi)
    }

    /** Ring the phone: a full-screen "Lyra is calling" screen that keeps ringing until answered. */
    fun ring(ctx: Context, reason: String, message: String, briefing: Boolean = false) {
        val call = Intent(ctx, IncomingCallActivity::class.java)
            .putExtra("reason", reason).putExtra("message", message).putExtra("briefing", briefing)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
        val full = PendingIntent.getActivity(ctx, 9, call, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val name = Assistant.settings.assistantName
        val n = NotificationCompat.Builder(ctx, LyraApp.CH_CALL)
            .setSmallIcon(R.drawable.ic_stat_lyra)
            .setContentTitle("$name is calling")
            .setContentText(reason)
            .setPriority(NotificationCompat.PRIORITY_MAX)
            .setCategory(NotificationCompat.CATEGORY_CALL)
            .setFullScreenIntent(full, true)
            .setContentIntent(full)
            .setOngoing(true)
            .setAutoCancel(true)
            .setTimeoutAfter(60_000)
            .build()
        n.flags = n.flags or android.app.Notification.FLAG_INSISTENT
        ctx.getSystemService(NotificationManager::class.java).notify(CALL_NOTIFICATION_ID, n)
        Assistant.settings.lastCallAt = System.currentTimeMillis()
    }

    fun notifyReminder(ctx: Context, id: Int, title: String, text: String) {
        val open = PendingIntent.getActivity(ctx, 0, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val n = NotificationCompat.Builder(ctx, LyraApp.CH_REMINDER)
            .setSmallIcon(R.drawable.ic_stat_lyra)
            .setContentTitle(title).setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setContentIntent(open).setAutoCancel(true).build()
        ctx.getSystemService(NotificationManager::class.java).notify(id, n)
    }
}
