package com.lyra.assistant

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.core.content.ContextCompat
import com.lyra.assistant.core.Assistant
import com.lyra.assistant.ui.HudScreen
import com.lyra.assistant.ui.LyraTheme
import com.lyra.assistant.ui.SettingsScreen
import com.lyra.assistant.voice.WakeWordService

class MainActivity : ComponentActivity() {
    private val askPermissions = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        Assistant.refreshHud()
        if (Assistant.settings.wakeWordEnabled && hasMic()) WakeWordService.start(this)
    }

    private fun hasMic() = ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val perms = mutableListOf(
            Manifest.permission.RECORD_AUDIO, Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION,
            Manifest.permission.READ_CALENDAR, Manifest.permission.WRITE_CALENDAR, Manifest.permission.READ_CONTACTS,
            Manifest.permission.CALL_PHONE,
        )
        if (Build.VERSION.SDK_INT >= 33) perms += Manifest.permission.POST_NOTIFICATIONS
        val missing = perms.filter { ContextCompat.checkSelfPermission(this, it) != PackageManager.PERMISSION_GRANTED }
        if (missing.isNotEmpty()) askPermissions.launch(missing.toTypedArray())

        setContent {
            LyraTheme {
                var showSettings by remember { mutableStateOf(false) }
                BackHandler(showSettings) { showSettings = false }
                if (showSettings) SettingsScreen { showSettings = false }
                else HudScreen(onSettings = { showSettings = true }, onToggleWake = { toggleWake() })
            }
        }
        handleAssist(intent)
        if (savedInstanceState == null && !greeted) {
            greeted = true
            val s = Assistant.settings
            if (s.apiKey.isBlank()) {
                Assistant.say("Hi, I'm ${s.assistantName}, your new assistant. Tap setup at the bottom right and add my API key, then hold the mic button and talk to me.")
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleAssist(intent)
    }

    private fun handleAssist(i: Intent?) {
        if (i?.action == Intent.ACTION_ASSIST && hasMic()) Assistant.startListening(chime = true)
    }

    override fun onResume() {
        super.onResume()
        Assistant.refreshHud()
        // A microphone service can only be started while the app is on screen.
        if (Assistant.settings.wakeWordEnabled && hasMic() && !Assistant.wakeListening.value) WakeWordService.start(this)
    }

    private fun toggleWake() {
        val s = Assistant.settings
        if (Assistant.wakeListening.value) {
            s.wakeWordEnabled = false
            WakeWordService.stop(this)
        } else {
            if (!hasMic()) { askPermissions.launch(arrayOf(Manifest.permission.RECORD_AUDIO)); return }
            s.wakeWordEnabled = true
            WakeWordService.start(this)
            Assistant.say("I'm listening. Just say ${s.assistantName} whenever you need me.")
        }
    }

    companion object { private var greeted = false }
}
