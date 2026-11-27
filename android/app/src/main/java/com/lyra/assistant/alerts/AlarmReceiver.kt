package com.lyra.assistant.alerts

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import com.lyra.assistant.core.Assistant
import com.lyra.assistant.core.Mode

class AlarmReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        val name = Assistant.settings.assistantName
        when (intent.action) {
            Scheduler.ACTION_TASK -> {
                val t = Assistant.tasks.get(intent.getLongExtra("id", 0)) ?: return
                if (t.done) return
                if (t.callMe) {
                    Scheduler.ring(ctx, "Reminder: ${t.title}", "Hey, it's $name. Just reminding you: ${t.title}." +
                        if (t.notes.isNotBlank()) " ${t.notes}." else "")
                } else {
                    Scheduler.notifyReminder(ctx, t.id.toInt(), "Reminder from $name", t.title)
                    // If she's active (HUD open, listening or driving), say it out loud too.
                    if (Assistant.mode.value == Mode.IDLE && (Assistant.wakeListening.value || Assistant.driveMode.value)) {
                        Assistant.say("Quick reminder: ${t.title}.")
                    }
                }
            }
            Scheduler.ACTION_CALL -> {
                val msg = intent.getStringExtra("message").orEmpty()
                Scheduler.ring(ctx, msg.take(80), "Hey, it's $name. $msg")
            }
            Scheduler.ACTION_BRIEFING -> {
                Scheduler.ring(ctx, "Your morning briefing", "", briefing = true)
                Scheduler.scheduleBriefing(ctx)
            }
        }
    }
}

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        Assistant.tasks.rescheduleAll()
        Scheduler.ensureBackgroundJobs(ctx)
    }
}
