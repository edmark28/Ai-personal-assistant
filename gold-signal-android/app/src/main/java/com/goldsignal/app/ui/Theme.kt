package com.goldsignal.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.text.NumberFormat
import java.util.Locale
import kotlin.math.abs

val Gold = Color(0xFFE2B33C)
val Bg = Color(0xFF0E1014)
val Surface = Color(0xFF171A20)
val SurfaceHi = Color(0xFF20242C)
val Green = Color(0xFF22C55E)
val Red = Color(0xFFEF4444)
val Amber = Color(0xFFF59E0B)
val Muted = Color(0xFF8B93A1)
val TextMain = Color(0xFFF2F4F7)

private val colors = darkColorScheme(
    primary = Gold,
    onPrimary = Color(0xFF1A1405),
    background = Bg,
    onBackground = TextMain,
    surface = Surface,
    onSurface = TextMain,
    surfaceVariant = SurfaceHi,
    onSurfaceVariant = Muted,
    surfaceContainer = Surface,
    error = Red,
)

@Composable
fun GoldTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = colors, content = content)
}

@Composable
fun Panel(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Card(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = Surface),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp), content = content)
    }
}

@Composable
fun SectionTitle(text: String) {
    Text(text.uppercase(), color = Muted, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 1.sp)
}

@Composable
fun KeyValue(label: String, value: String, valueColor: Color = TextMain) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label, color = Muted)
        Text(value, color = valueColor, fontWeight = FontWeight.Medium)
    }
}

private val money = NumberFormat.getCurrencyInstance(Locale.US)

/** "+$120.50" / "-$40.00" / "$0.00". */
fun signedMoney(v: Double): String = when {
    v > 0.005 -> "+" + money.format(v)
    v < -0.005 -> "-" + money.format(abs(v))
    else -> money.format(0)
}

fun money(v: Double): String = money.format(v)

fun pnlColor(v: Double): Color = when {
    v > 0.005 -> Green
    v < -0.005 -> Red
    else -> Muted
}

fun price(v: Double): String = String.format(Locale.US, "%,.2f", v)
