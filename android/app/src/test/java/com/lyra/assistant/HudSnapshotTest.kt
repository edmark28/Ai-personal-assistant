package com.lyra.assistant

import app.cash.paparazzi.DeviceConfig
import app.cash.paparazzi.Paparazzi
import com.lyra.assistant.core.Assistant
import com.lyra.assistant.core.HudInfo
import com.lyra.assistant.core.Line
import com.lyra.assistant.core.Mode
import com.lyra.assistant.core.Settings
import com.lyra.assistant.ui.HudScreen
import com.lyra.assistant.ui.LyraTheme
import org.junit.Rule
import org.junit.Test

/** Renders the HUD without a phone, so the design can be checked: ./gradlew :app:recordPaparazziDebug */
class HudSnapshotTest {
    @get:Rule
    val paparazzi = Paparazzi(deviceConfig = DeviceConfig.PIXEL_6, showSystemUi = false)

    private fun setup(mode: Mode, drive: Boolean = false) {
        Assistant.settings = Settings(paparazzi.context)
        Assistant.mode.value = mode
        Assistant.level.value = 0.6f
        Assistant.wakeListening.value = true
        Assistant.driveMode.value = drive
        Assistant.speedKmh.value = if (drive) 62f else null
        Assistant.hud.value = HudInfo("Makati, Metro Manila", "31°", "partly cloudy", "⛅", 3, "Pay electric bill", "2:30 PM Dentist")
        Assistant.transcript.value = listOf(
            Line(true, "Lyra, how's traffic going home?"),
            Line(false, "EDSA's pretty jammed, about fifty minutes. Taking Kalayaan via C5 saves you twelve. Want me to start navigation?"),
        )
        Assistant.partial.value = if (mode == Mode.LISTENING) "play some lofi" else ""
    }

    @Test fun idle() { setup(Mode.IDLE); paparazzi.snapshot { LyraTheme { HudScreen({}, {}) } } }
    @Test fun listening() { setup(Mode.LISTENING); paparazzi.snapshot { LyraTheme { HudScreen({}, {}) } } }
    @Test fun speaking() { setup(Mode.SPEAKING); paparazzi.snapshot { LyraTheme { HudScreen({}, {}) } } }
    @Test fun driving() { setup(Mode.THINKING, drive = true); paparazzi.snapshot { LyraTheme { HudScreen({}, {}) } } }
}
