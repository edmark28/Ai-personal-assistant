package com.lyra.assistant.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

object Hud {
    val bg = Color(0xFF03070D)
    val panel = Color(0xCC08161F)
    val line = Color(0x3340DCFF)
    val lineStrong = Color(0x8C40DCFF)
    val cyan = Color(0xFF3FE0FF)
    val cyanSoft = Color(0xFF8EEEFF)
    val violet = Color(0xFFA87BFF)
    val pink = Color(0xFFFF5FA8)
    val amber = Color(0xFFFFC65C)
    val green = Color(0xFF4DFFB4)
    val red = Color(0xFFFF5A6A)
    val text = Color(0xFFD9F6FF)
    val muted = Color(0xFF6F93A6)

    val mono = FontFamily.Monospace
    val label = TextStyle(fontFamily = mono, fontSize = 11.sp, letterSpacing = 2.sp, color = muted)
    val title = TextStyle(fontFamily = FontFamily.SansSerif, fontWeight = FontWeight.Light, fontSize = 22.sp, letterSpacing = 8.sp, color = text)
}

@Composable
fun LyraTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = darkColorScheme(
            primary = Hud.cyan, onPrimary = Hud.bg, secondary = Hud.violet, background = Hud.bg,
            surface = Color(0xFF07111C), onSurface = Hud.text, onBackground = Hud.text, surfaceVariant = Color(0xFF0B1B29),
            outline = Hud.lineStrong,
        ),
        content = content,
    )
}
