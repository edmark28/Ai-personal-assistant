package com.goldsignal.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.goldsignal.app.BacktestState
import com.goldsignal.app.SignalState
import com.goldsignal.app.core.Action
import com.goldsignal.app.core.Signal
import com.goldsignal.app.core.SignalEngine
import com.goldsignal.app.core.Sessions
import com.goldsignal.app.core.Stats
import com.goldsignal.app.core.Trade
import com.goldsignal.app.data.Settings
import java.text.DateFormat
import java.time.LocalDate
import java.time.ZoneId
import java.util.Date
import kotlin.math.abs

@Composable
fun SignalScreen(
    state: SignalState,
    trades: List<Trade>,
    settings: Settings,
    modifier: Modifier,
    onRefresh: () -> Unit,
    onLog: (Signal) -> Unit,
    backtest: BacktestState,
    onOpenBacktest: () -> Unit,
) {
    val zone = ZoneId.systemDefault()
    val today = Stats.overview(trades, LocalDate.now(zone), zone).today
    Column(
        modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        // Header
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("XAU/USD", color = Gold, fontWeight = FontWeight.Bold, fontSize = 14.sp, letterSpacing = 2.sp)
                Text(
                    state.signal?.let { price(it.price) } ?: "—",
                    fontSize = 34.sp, fontWeight = FontWeight.Bold,
                )
                if (state.updatedAt > 0) {
                    Text(
                        "Updated ${DateFormat.getTimeInstance(DateFormat.SHORT).format(Date(state.updatedAt))} · ${state.source}",
                        color = Muted, fontSize = 12.sp,
                    )
                }
            }
            if (state.loading) CircularProgressIndicator(Modifier.size(24.dp), color = Gold, strokeWidth = 2.dp)
            else IconButton(onClick = onRefresh) { Icon(Icons.Filled.Refresh, "Refresh", tint = Gold) }
        }

        SessionStatus(settings.sessionOnly)

        // Today's P/L strip + discipline guard
        Panel {
            KeyValue("Today's P/L", signedMoney(today), pnlColor(today))
            if (settings.dailyLossLimit > 0 && today <= -settings.dailyLossLimit) {
                Banner("Daily loss limit hit. Stop trading for today. Protecting your account comes first.", Red)
            } else if (settings.dailyTarget > 0 && today >= settings.dailyTarget) {
                Banner("Daily target reached 🎯 Consider locking in your gains and stepping away.", Green)
            }
        }

        state.error?.let { Banner(it, Red) }

        val s = state.signal
        if (s == null) {
            if (!state.loading && state.error == null) Text("Loading signal…", color = Muted)
        } else {
            SignalCard(s)
            PriceChartCard(state.m15, state.h1, s)
            if (s.action != Action.WAIT) LevelsCard(s, settings)
            WhyCard(s)
            BacktestTeaser(backtest, onOpenBacktest)
            if (s.action != Action.WAIT) {
                Button(
                    onClick = { onLog(s) },
                    modifier = Modifier.fillMaxWidth().height(52.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = Gold),
                    shape = RoundedCornerShape(14.dp),
                ) { Text("I took this trade. Log it", fontWeight = FontWeight.SemiBold) }
            }
        }

        Text(
            "Signals come from technical indicators and are not financial advice. No system wins every " +
                "trade. Always use a stop loss and risk only what you can afford to lose.",
            color = Muted, fontSize = 11.sp, lineHeight = 15.sp,
        )
    }
}

private fun actionColor(a: Action) = when (a) {
    Action.BUY -> Green
    Action.SELL -> Red
    Action.WAIT -> Amber
}

@Composable
private fun SignalCard(s: Signal) {
    val color = actionColor(s.action)
    Box(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp))
            .background(color.copy(alpha = 0.12f)).padding(20.dp),
    ) {
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    when (s.action) {
                        Action.BUY -> "BUY"
                        Action.SELL -> "SELL"
                        Action.WAIT -> "WAIT"
                    },
                    color = color, fontSize = 44.sp, fontWeight = FontWeight.Black,
                )
                Spacer(Modifier.weight(1f))
                Column(horizontalAlignment = Alignment.End) {
                    Text(if (s.action == Action.WAIT) "Bias strength" else "Confidence", color = Muted, fontSize = 12.sp)
                    Text("${s.confidence}%", color = color, fontSize = 24.sp, fontWeight = FontWeight.Bold)
                }
            }
            LinearProgressIndicator(
                progress = { s.confidence / 100f },
                modifier = Modifier.fillMaxWidth().height(6.dp).clip(CircleShape),
                color = color,
                trackColor = color.copy(alpha = 0.2f),
            )
            Text(
                when (s.action) {
                    Action.BUY -> "Trend and momentum line up to the upside."
                    Action.SELL -> "Trend and momentum line up to the downside."
                    Action.WAIT -> "No clean setup. Sitting out is a position too."
                },
                color = TextMain,
            )
            s.warnings.forEach { Text("• $it", color = Amber, fontSize = 13.sp) }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Chip("1H trend: " + when (s.h1Trend) { Action.BUY -> "Up"; Action.SELL -> "Down"; Action.WAIT -> "Flat" })
                Chip("RSI ${s.rsi.toInt()}")
                Chip("ATR $${price(s.atr)}")
            }
        }
    }
}

@Composable
private fun LevelsCard(s: Signal, settings: Settings) {
    Panel {
        SectionTitle("Trade plan")
        KeyValue("Entry (market)", price(s.price))
        KeyValue("Stop loss", "${price(s.stopLoss!!)}  (${dist(s.stopLoss, s.price)})", Red)
        KeyValue("Take profit 1 · 1:1", "${price(s.takeProfit1!!)}  (${dist(s.takeProfit1, s.price)})", Green)
        KeyValue("Take profit 2 · 1:2", "${price(s.takeProfit2!!)}  (${dist(s.takeProfit2, s.price)})", Green)
        val stop = abs(s.price - s.stopLoss)
        if (settings.balance > 0) {
            val lots = SignalEngine.lotSize(settings.balance, settings.riskPercent, stop, settings.contractSize)
            val risk = lots * stop * settings.contractSize
            KeyValue(
                "Suggested lot (${trim(settings.riskPercent)}% risk)",
                if (lots > 0) "${"%.2f".format(lots)} lots ≈ ${money(risk)} risk" else "Balance too small",
                Gold,
            )
        } else {
            Text("Set your balance in Settings to get a lot-size suggestion.", color = Muted, fontSize = 12.sp)
        }
        Text("Tip: take half off at TP1 and move your stop to breakeven.", color = Muted, fontSize = 12.sp)
    }
}

@Composable
private fun WhyCard(s: Signal) {
    Panel {
        SectionTitle("Why · score ${if (s.score > 0) "+" else ""}${s.score} of ±${s.maxScore}")
        s.reasons.forEach { r ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(8.dp).clip(CircleShape).background(
                    when (r.bullish) { true -> Green; false -> Red; null -> Muted }
                ))
                Spacer(Modifier.width(10.dp))
                Text(r.text, fontSize = 14.sp)
            }
        }
    }
}

@Composable
private fun Chip(text: String) {
    Text(
        text,
        Modifier.clip(RoundedCornerShape(8.dp)).background(Color.Black.copy(alpha = 0.25f))
            .padding(horizontal = 8.dp, vertical = 4.dp),
        color = TextMain, fontSize = 12.sp,
    )
}

@Composable
fun Banner(text: String, color: Color) {
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(color.copy(alpha = 0.15f)).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Icons.Filled.Warning, null, tint = color, modifier = Modifier.size(18.dp))
        Spacer(Modifier.width(8.dp))
        Text(text, color = color, fontSize = 13.sp)
    }
}

private fun dist(level: Double, from: Double): String {
    val d = level - from
    return (if (d >= 0) "+" else "−") + "$" + price(abs(d))
}

fun trim(v: Double): String = if (v == Math.floor(v)) v.toLong().toString() else v.toString()

@Composable
private fun SessionStatus(filterOn: Boolean) {
    val now = System.currentTimeMillis()
    val open = Sessions.active(now)
    val text: String
    val color: Color
    if (open.isNotEmpty()) {
        text = open.joinToString(" + ") + " session open"
        color = Green
    } else {
        val mins = ((Sessions.nextOpen(now) - now) / 60_000).toInt()
        val wait = if (mins >= 60) "${mins / 60}h ${mins % 60}m" else "${mins}m"
        text = "Outside London/New York hours · opens in $wait" + if (filterOn) " · signals paused" else ""
        color = if (filterOn) Amber else Muted
    }
    Row(
        Modifier.clip(RoundedCornerShape(10.dp)).background(color.copy(alpha = 0.12f))
            .padding(horizontal = 10.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(8.dp).clip(CircleShape).background(color))
        Spacer(Modifier.width(8.dp))
        Text(text, color = TextMain, fontSize = 12.sp)
    }
}
