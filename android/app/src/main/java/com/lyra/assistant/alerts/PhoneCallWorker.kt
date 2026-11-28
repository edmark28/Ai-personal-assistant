package com.lyra.assistant.alerts

import android.content.Context
import android.content.pm.ServiceInfo
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.ForegroundInfo
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.OutOfQuotaPolicy
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import com.anthropic.models.beta.messages.BetaOutputConfig
import com.lyra.assistant.LyraApp
import com.lyra.assistant.R
import com.lyra.assistant.core.Assistant
import kotlinx.coroutines.delay

/**
 * Calls your real phone number through Twilio. If you don't pick up she texts you the message instead,
 * and if Twilio fails she falls back to ringing inside the app.
 */
class PhoneCallWorker(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {

    override suspend fun doWork(): Result {
        val a = Assistant
        val reason = inputData.getString("reason").orEmpty()
        var message = inputData.getString("message").orEmpty()
        val briefing = inputData.getBoolean("briefing", false)
        if (briefing) {
            message = try { a.brain.oneshot(Scheduler.BRIEFING_PROMPT, BetaOutputConfig.Effort.MEDIUM) } catch (e: Exception) { "" }
                .ifBlank { "I couldn't put your briefing together this morning. Open me and ask again." }
        }
        val greeting = Scheduler.greeting()
        val sid = try {
            a.twilio.call(greeting, message)
        } catch (e: Exception) {
            Scheduler.lastPhoneError = e.message
            Scheduler.ringInApp(applicationContext, reason, message, briefing = false)
            Scheduler.notifyReminder(applicationContext, 4243, "Couldn't place a phone call", e.message ?: "Twilio error")
            return Result.success()
        }
        Scheduler.lastPhoneError = null
        if (a.settings.smsCopy) runCatching { a.twilio.text("${a.settings.assistantName}: $message") }

        // Watch the call; if it isn't answered, send the message as a text so it's not lost.
        if (a.settings.textIfMissed && !a.settings.smsCopy) {
            repeat(18) {
                delay(10_000)
                when (runCatching { a.twilio.callStatus(sid) }.getOrNull()) {
                    "completed", "in-progress", "canceled" -> return Result.success()
                    "busy", "no-answer", "failed" -> {
                        runCatching { a.twilio.text("${a.settings.assistantName} (missed call): $message") }
                        return Result.success()
                    }
                }
            }
        }
        return Result.success()
    }

    // Needed for expedited work on Android 11 and older, where it runs as a short foreground service.
    override suspend fun getForegroundInfo(): ForegroundInfo {
        val n = NotificationCompat.Builder(applicationContext, LyraApp.CH_LISTEN)
            .setSmallIcon(R.drawable.ic_stat_lyra)
            .setContentTitle("${Assistant.settings.assistantName} is calling your phone")
            .setOngoing(true).build()
        return if (Build.VERSION.SDK_INT >= 29) ForegroundInfo(4244, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        else ForegroundInfo(4244, n)
    }

    companion object {
        fun enqueue(ctx: Context, reason: String, message: String, briefing: Boolean) {
            val req = OneTimeWorkRequestBuilder<PhoneCallWorker>()
                .setExpedited(OutOfQuotaPolicy.RUN_AS_NON_EXPEDITED_WORK_REQUEST)
                .setInputData(workDataOf("reason" to reason, "message" to message, "briefing" to briefing))
                .build()
            WorkManager.getInstance(ctx).enqueueUniqueWork("lyra_phone_${System.currentTimeMillis()}", ExistingWorkPolicy.KEEP, req)
        }
    }
}
