package com.lyra.assistant.voice

import android.app.Notification
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.speech.SpeechRecognizer
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.lyra.assistant.LyraApp
import com.lyra.assistant.MainActivity
import com.lyra.assistant.R
import com.lyra.assistant.core.Assistant
import com.lyra.assistant.core.Mode

/**
 * Keeps listening for her name ("Lyra, what's the weather?") even when the app is in the background.
 * It restarts the speech recognizer in a loop and pauses whenever Lyra is busy talking or listening.
 * Uses on-device recognition when the phone supports it (Android 13+), so it's quiet and private.
 */
class WakeWordService : Service() {
    private val main = Handler(Looper.getMainLooper())
    private lateinit var listener: Listener
    private var running = false
    private var failures = 0

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        listener = Listener(this, preferOnDevice = true)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) { stopSelf(); return START_NOT_STICKY }
        val type = if (Build.VERSION.SDK_INT >= 30) ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else 0
        try {
            ServiceCompat.startForeground(this, 7, notification(), type)
        } catch (e: Exception) {
            // Android won't let a mic service start from the background; the HUD will restart it.
            stopSelf(); return START_NOT_STICKY
        }
        running = true
        Assistant.wakeListening.value = true
        Assistant.pauseWake = { if (Looper.myLooper() == Looper.getMainLooper()) listener.cancel() else main.post { listener.cancel() } }
        Assistant.resumeWake = { main.postDelayed({ loop() }, 400) }
        main.post { loop() }
        return START_STICKY
    }

    private fun notification(): Notification {
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val stop = PendingIntent.getService(this, 1, Intent(this, WakeWordService::class.java).setAction(ACTION_STOP), PendingIntent.FLAG_IMMUTABLE)
        val name = Assistant.settings.assistantName
        return NotificationCompat.Builder(this, LyraApp.CH_LISTEN)
            .setSmallIcon(R.drawable.ic_stat_lyra)
            .setContentTitle("$name is listening for her name")
            .setContentText("Say \"$name\" and then what you need")
            .setOngoing(true)
            .setContentIntent(open)
            .addAction(0, "Stop", stop)
            .build()
    }

    private fun loop() {
        if (!running) return
        if (Assistant.mode.value != Mode.IDLE) return // resumeWake() restarts us when she's done
        listener.start(object : Listener.Callbacks {
            override fun onResult(alternatives: List<String>) {
                failures = 0
                val cmd = alternatives.firstNotNullOfOrNull { Assistant.extractCommand(it) }
                if (cmd == null) { main.postDelayed({ loop() }, 150); return }
                listener.cancel()
                if (cmd.isBlank()) Assistant.wakeAndListen() else Assistant.handle(cmd)
            }

            override fun onError(code: Int) {
                val delay = when (code) {
                    SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> 100L
                    SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> 800L
                    SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> { stopSelf(); return }
                    else -> { failures++; minOf(30_000L, 1000L * failures) }
                }
                main.postDelayed({ loop() }, delay)
            }
        })
    }

    override fun onDestroy() {
        running = false
        main.removeCallbacksAndMessages(null)
        listener.cancel()
        Assistant.wakeListening.value = false
        Assistant.pauseWake = {}
        Assistant.resumeWake = {}
        super.onDestroy()
    }

    companion object {
        const val ACTION_STOP = "stop"
        fun start(ctx: Context) = ContextCompat.startForegroundService(ctx, Intent(ctx, WakeWordService::class.java))
        fun stop(ctx: Context) = ctx.stopService(Intent(ctx, WakeWordService::class.java))
    }
}
