package com.lyra.assistant.alerts

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.lyra.assistant.core.Assistant
import java.util.Calendar

/**
 * Runs about every 15 minutes in the background. Checks for new email and, when something is truly
 * important (a VIP sender, an urgent keyword, or Claude judges it urgent), Lyra calls you.
 * Respects quiet hours and won't call more than once every 30 minutes.
 */
class WatchWorker(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {
    override suspend fun doWork(): Result {
        val a = Assistant
        val s = a.settings
        if (!a.mail.configured || !s.callOnImportantEmail) return Result.success()
        return try {
            val fresh = a.mail.since(s.lastMailUid)
            if (fresh.isEmpty()) return Result.success()
            val first = s.lastMailUid == 0L
            s.lastMailUid = fresh.maxOf { it.uid }
            if (first) return Result.success() // first run: just learn where the inbox is
            val unread = fresh.filter { it.unread }
            if (unread.isEmpty()) return Result.success()

            val hour = Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
            val cooled = System.currentTimeMillis() - s.lastCallAt > 30 * 60_000
            if (s.isQuietNow(hour) || !cooled) return Result.success()

            val vips = s.importantSenders.split(",").map { it.trim().lowercase() }.filter { it.isNotBlank() }
            val words = s.importantKeywords.split(",").map { it.trim().lowercase() }.filter { it.isNotBlank() }
            val flagged = unread.filter { m ->
                vips.any { m.from.lowercase().contains(it) || m.fromName.lowercase().contains(it) } ||
                    words.any { m.subject.lowercase().contains(it) || m.snippet.lowercase().contains(it) }
            }
            val text = unread.take(15).joinToString("\n---\n") { "From: ${it.fromName} <${it.from}>\nSubject: ${it.subject}\n${it.snippet}" }
            val verdict = if (s.apiKey.isNotBlank()) a.brain.triage(text).trim() else ""
            when {
                verdict.startsWith("URGENT", ignoreCase = true) -> {
                    val msg = verdict.removePrefix("URGENT").removePrefix("urgent").trimStart(':', ' ', ',', '.')
                    Scheduler.ring(applicationContext, "Important email", "Hey, it's ${s.assistantName}. $msg")
                }
                flagged.isNotEmpty() -> {
                    val m = flagged.first()
                    Scheduler.ring(applicationContext, "Email from ${m.fromName}",
                        "Hey, it's ${s.assistantName}. You've got an email from ${m.fromName} about ${m.subject}. Want me to read it?")
                }
            }
            Result.success()
        } catch (e: Exception) {
            Result.retry()
        }
    }
}
