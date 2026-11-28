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
    @Volatile var lastPhoneError: String? = null

    const val BRIEFING_PROMPT = "Good morning! Give me my morning briefing as if on a phone call. Use your tools to check the " +
        "weather and forecast, unread email (call out anything important), today's calendar, my tasks (overdue first), and " +
        "traffic to work if my work address is set. Spoken style, about 120 to 200 words, most important first. Skip anything " +
        "that isn't set up without dwelling on it. Don't greet me by name or say who you are, that's said before your words."

    /** "Hey Edmark, it's Lyra." Said before every call message. */
    fun greeting(): String {
        val s = Assistant.settings
        return "Hey${if (s.userName.isNotBlank()) " " + s.userName.split(" ").first() else ""}, it's ${s.assistantName}."
    }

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

    /**
     * Lyra calls you. Depending on settings she phones your real number through Twilio, rings inside the app,
     * or both. `message` is what she says after her greeting; for briefings she writes it when the call happens.
     */
    fun ring(ctx: Context, reason: String, message: String, briefing: Boolean = false) {
        val s = Assistant.settings
        val phone = Assistant.twilio.configured && s.callMode != "app"
        if (phone) PhoneCallWorker.enqueue(ctx, reason, message, briefing)
        if (!phone || s.callMode == "both") ringInApp(ctx, reason, message, briefing)
        s.lastCallAt = System.currentTimeMillis()
    }

    /** Full-screen "Lyra is calling" screen that keeps ringing until answered. */
    fun ringInApp(ctx: Context, reason: String, message: String, briefing: Boolean = false) {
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
