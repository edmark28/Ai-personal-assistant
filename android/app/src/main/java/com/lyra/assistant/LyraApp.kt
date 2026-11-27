package com.lyra.assistant

import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import android.media.AudioAttributes
import android.media.RingtoneManager
import com.lyra.assistant.alerts.Scheduler
import com.lyra.assistant.core.Assistant

class LyraApp : Application() {
    override fun onCreate() {
        super.onCreate()
        createChannels()
        Assistant.init(this)
        Scheduler.ensureBackgroundJobs(this)
    }

    private fun createChannels() {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(
            NotificationChannel(CH_LISTEN, "Listening for her name", NotificationManager.IMPORTANCE_LOW).apply {
                description = "Shown while Lyra listens for her name"
            }
        )
        nm.createNotificationChannel(
            NotificationChannel(CH_REMINDER, "Reminders", NotificationManager.IMPORTANCE_HIGH).apply {
                description = "Task reminders"
            }
        )
        nm.createNotificationChannel(
            NotificationChannel(CH_CALL, "Lyra is calling", NotificationManager.IMPORTANCE_HIGH).apply {
                description = "Full-screen call when something important comes up"
                setSound(
                    RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE),
                    AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE).build()
                )
                enableVibration(true)
            }
        )
    }

    companion object {
        const val CH_LISTEN = "lyra_listen"
        const val CH_REMINDER = "lyra_reminders"
        const val CH_CALL = "lyra_call"
    }
}
