package com.lyra.assistant.alerts

import android.app.KeyguardManager
import android.app.NotificationManager
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Call
import androidx.compose.material.icons.filled.CallEnd
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.anthropic.models.beta.messages.BetaOutputConfig
import com.lyra.assistant.MainActivity
import com.lyra.assistant.core.Assistant
import com.lyra.assistant.core.Mode
import com.lyra.assistant.ui.Hud
import com.lyra.assistant.ui.LyraTheme
import com.lyra.assistant.ui.Orb
import kotlinx.coroutines.launch

/** "Lyra is calling": shows over the lock screen; answer and she tells you what's up. */
class IncomingCallActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= 27) {
            setShowWhenLocked(true); setTurnScreenOn(true)
            getSystemService(KeyguardManager::class.java).requestDismissKeyguard(this, null)
        } else {
            @Suppress("DEPRECATION")
            window.addFlags(WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED or WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON or
                WindowManager.LayoutParams.FLAG_DISMISS_KEYGUARD)
        }
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val reason = intent.getStringExtra("reason").orEmpty()
        val message = intent.getStringExtra("message").orEmpty()
        val briefing = intent.getBooleanExtra("briefing", false)
        setContent { LyraTheme { CallScreen(reason, { answer(message, briefing) }, { decline() }) } }
    }

    private fun stopRinging() = getSystemService(NotificationManager::class.java).cancel(Scheduler.CALL_NOTIFICATION_ID)

    private fun answer(message: String, briefing: Boolean) {
        stopRinging()
        startActivity(Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        if (briefing) {
            Assistant.mode.value = Mode.THINKING
            Assistant.scope.launch {
                val text = try {
                    Assistant.brain.oneshot(
                        "Good morning! Give me my morning briefing as if on a phone call. Use your tools to check the weather " +
                            "and forecast, unread email (call out anything important), today's calendar, my tasks (overdue first), " +
                            "and traffic to work if my work address is set. Spoken style, about 120 to 200 words, most important first. " +
                            "Skip anything that isn't set up without dwelling on it.", BetaOutputConfig.Effort.MEDIUM)
                } catch (e: Exception) { "Good morning! I couldn't put your briefing together just now: ${e.message}" }
                Assistant.say(text.ifBlank { "Good morning! Add my API key in settings and I'll brief you every morning." })
            }
        } else {
            Assistant.say(message)
        }
        finish()
    }

    private fun decline() { stopRinging(); finish() }
}

@Composable
private fun CallScreen(reason: String, onAnswer: () -> Unit, onDecline: () -> Unit) {
    Column(Modifier.fillMaxSize().background(Hud.bg).systemBarsPadding().padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally) {
        Spacer(Modifier.height(40.dp))
        Text("INCOMING", style = Hud.label)
        Text(Assistant.settings.assistantName.uppercase(), style = Hud.title.copy(fontSize = 34.sp))
        Text(reason, color = Hud.cyanSoft, fontSize = 16.sp, textAlign = TextAlign.Center, modifier = Modifier.padding(top = 10.dp))
        Box(Modifier.fillMaxWidth().weight(1f), contentAlignment = Alignment.Center) {
            Orb(Mode.SPEAKING, 0.5f, Modifier.fillMaxWidth(0.8f).aspectRatio(1f))
        }
        Row(Modifier.fillMaxWidth().padding(bottom = 30.dp), horizontalArrangement = Arrangement.SpaceEvenly) {
            CallButton(Icons.Filled.CallEnd, Hud.red, "DECLINE", onDecline)
            CallButton(Icons.Filled.Call, Hud.green, "ANSWER", onAnswer)
        }
    }
}

@Composable
private fun CallButton(icon: ImageVector, c: Color, label: String, onClick: () -> Unit) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.size(76.dp).background(c.copy(alpha = 0.18f), CircleShape).border(2.dp, c, CircleShape).clickable(onClick = onClick),
            contentAlignment = Alignment.Center) {
            Icon(icon, label, tint = c, modifier = Modifier.size(34.dp))
        }
        Text(label, style = Hud.label, modifier = Modifier.padding(top = 8.dp))
    }
}
