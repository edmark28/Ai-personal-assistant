package com.goldsignal.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.goldsignal.app.BacktestState
import com.goldsignal.app.core.Action
import com.goldsignal.app.core.BacktestResult
import com.goldsignal.app.core.Outcome
import com.goldsignal.app.data.Settings
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

private fun r(v: Double) = (if (v > 0) "+" else "") + String.format(Locale.US, "%.2fR", v)
private fun pct(v: Double) = String.format(Locale.US, "%.0f%%", v)
private val dayFmt = DateTimeFormatter.ofPattern("MMM d")
private fun day(ms: Long) = Instant.ofEpochMilli(ms).atZone(ZoneId.systemDefault()).format(dayFmt)

/** Small card on the Signal screen that leads to the full backtest. */
@Composable
fun BacktestTeaser(state: BacktestState, onOpen: () -> Unit) {
    Panel {
        SectionTitle("Track record")
        val res = state.result
        if (res != null && res.count > 0) {
            Text(
                "${pct(res.winRate)} win rate over ${res.count} past signals · ${r(res.totalR)} total",
                fontWeight = FontWeight.SemiBold,
            )
        } else {
            Text("How would this signal have done over the last 2 months?", color = Muted)
        }
        Button(
            onClick = onOpen,
            modifier = Modifier.fillMaxWidth(),
            colors = ButtonDefaults.buttonColors(containerColor = SurfaceHi, contentColor = Gold),
            shape = RoundedCornerShape(12.dp),
        ) { Text(if (res == null) "Run backtest" else "View backtest") }
    }
}

@Composable
fun BacktestScreen(state: BacktestState, settings: Settings, modifier: Modifier, onRun: () -> Unit, onBack: () -> Unit) {
    Column(
        modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = onBack) { Icon(Icons.Filled.ArrowBack, "Back", tint = TextMain) }
            Text("Signal backtest", fontSize = 24.sp, fontWeight = FontWeight.Bold)
        }

        val res = state.result
        when {
            state.loading -> Panel {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    CircularProgressIndicator(Modifier.size(20.dp), color = Gold, strokeWidth = 2.dp)
                    Text("   Replaying ~2 months of 15-minute candles…", color = Muted)
                }
            }
            state.error != null -> Banner(state.error, Red)
            res == null -> Panel {
                Text("Replays the exact signal rules over past prices, candle by candle, and trades each " +
                    "BUY/SELL the way the app tells you to.", color = Muted)
            }
        }

        if (res != null && res.count == 0) {
            Panel { Text("No signals fired in this period. The rules sat it out.", color = Muted) }
        } else if (res != null) {
            Results(res, state.source, settings)
            state.comparison?.let { SessionComparison(res, it) }
        }

        Button(
            onClick = onRun,
            enabled = !state.loading,
            modifier = Modifier.fillMaxWidth().height(52.dp),
            colors = ButtonDefaults.buttonColors(containerColor = Gold),
            shape = RoundedCornerShape(14.dp),
        ) { Text(if (res == null) "Run backtest" else "Run again with latest data", fontWeight = FontWeight.SemiBold) }

        Text(
            "How it's tested: each signal enters at the candle close where it appeared, using only the data " +
                "available at that moment. Stop loss first → -1R. TP1 first → half closed at +1R and stop moved " +
                "to breakeven; the rest runs to TP2 (+2R) or breakeven. Trades still open after 12 hours close " +
                "at market. If the stop and a target are touched in the same candle, the loss is assumed. " +
                "A $${res?.spread?.let { price(it) } ?: "0.30"} spread is charged on every trade.\n\n" +
                "R = the amount you risk per trade. +1R means you made what you risked.\n\n" +
                "Past results don't guarantee future results. Two months is a small sample, and gold changes " +
                "character between trending and ranging periods.",
            color = Muted, fontSize = 11.sp, lineHeight = 15.sp,
        )
    }
}

@Composable
private fun Results(res: BacktestResult, source: String, settings: Settings) {
    // Headline
    Panel {
        SectionTitle("${day(res.from)} – ${day(res.to)} · $source")
        Row(verticalAlignment = Alignment.Bottom) {
            Text(pct(res.winRate), fontSize = 48.sp, fontWeight = FontWeight.Black,
                color = if (res.winRate >= 50) Green else Amber)
            Text("  win rate", color = Muted, modifier = Modifier.padding(bottom = 10.dp))
        }
        Text("${res.wins} of ${res.count} trades made money (reached TP1 before the stop).", color = TextMain)
        val verdict = when {
            res.totalR > 0 && (res.profitFactor ?: 2.0) >= 1.2 -> "Profitable over this period." to Green
            res.totalR > 0 -> "Slightly profitable. The edge is thin." to Amber
            else -> "Lost money over this period. Be extra selective, or wait for trending conditions." to Red
        }
        Text(verdict.first, color = verdict.second, fontWeight = FontWeight.Medium)
    }

    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Tile("Total", r(res.totalR), pnlColor(res.totalR), Modifier.weight(1f))
        Tile("Per trade", r(res.avgR), pnlColor(res.avgR), Modifier.weight(1f))
        Tile("Profit factor", res.profitFactor?.let { String.format(Locale.US, "%.2f", it) } ?: "∞",
            if ((res.profitFactor ?: 2.0) >= 1) Green else Red, Modifier.weight(1f))
    }

    if (settings.balance > 0) {
        val riskPerTrade = settings.balance * settings.riskPercent / 100
        val dollars = res.totalR * riskPerTrade
        Panel {
            SectionTitle("In your money")
            Text(
                "Risking ${trim(settings.riskPercent)}% (${money(riskPerTrade)}) per trade, this period would " +
                    "have made about ${signedMoney(dollars)}.",
            )
            Text("Before commissions and swap.", color = Muted, fontSize = 12.sp)
        }
    }

    if (res.count >= 2) {
        Panel {
            SectionTitle("Equity curve (R)")
            EquityChart(res.equity)
        }
    }

    Panel {
        SectionTitle("Breakdown")
        val (bw, bn) = res.winRateOf(Action.BUY)
        val (sw, sn) = res.winRateOf(Action.SELL)
        if (bn > 0) KeyValue("BUY signals", "${pct(bw)} of $bn", if (bw >= 50) Green else Amber)
        if (sn > 0) KeyValue("SELL signals", "${pct(sw)} of $sn", if (sw >= 50) Green else Amber)
        KeyValue("Stopped out (−1R)", "${res.countOf(Outcome.STOP)}", Red)
        KeyValue("TP1 then breakeven (+0.5R)", "${res.countOf(Outcome.BREAKEVEN)}", Green)
        KeyValue("Full target TP2 (+1.5R)", "${res.countOf(Outcome.TARGET)}", Green)
        KeyValue("Closed after 12h", "${res.countOf(Outcome.TIMEOUT)}")
        KeyValue("Worst losing streak", "${res.maxLosingStreak} in a row")
        KeyValue("Max drawdown", String.format(Locale.US, "%.1fR", res.maxDrawdownR), Red)
        if (settings.balance > 0) {
            val dd = res.maxDrawdownR * settings.balance * settings.riskPercent / 100
            Text("At your risk size that drawdown is about ${money(dd)}. Make sure you could sit through it.",
                color = Muted, fontSize = 12.sp)
        }
    }

    Panel {
        SectionTitle("Recent signals")
        val fmt = DateTimeFormatter.ofPattern("MMM d HH:mm")
        res.trades.takeLast(15).reversed().forEach { t ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    Instant.ofEpochMilli(t.entryTime).atZone(ZoneId.systemDefault()).format(fmt),
                    color = Muted, fontSize = 12.sp, modifier = Modifier.width(92.dp),
                )
                Text(t.direction.name, color = if (t.direction == Action.BUY) Green else Red,
                    fontWeight = FontWeight.Bold, fontSize = 12.sp, modifier = Modifier.width(40.dp))
                Text(
                    when (t.outcome) {
                        Outcome.STOP -> "Stopped"
                        Outcome.BREAKEVEN -> "TP1 → BE"
                        Outcome.TARGET -> "TP2 hit"
                        Outcome.TIMEOUT -> "Timed out"
                    },
                    fontSize = 13.sp, modifier = Modifier.weight(1f),
                )
                Text(r(t.r), color = pnlColor(t.r), fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
            }
        }
    }
}

@Composable
private fun Tile(label: String, value: String, color: androidx.compose.ui.graphics.Color, modifier: Modifier) {
    Column(
        modifier.clip(RoundedCornerShape(14.dp)).background(Surface).padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Text(label, color = Muted, fontSize = 11.sp)
        Text(value, color = color, fontWeight = FontWeight.Bold, fontSize = 16.sp, maxLines = 1)
    }
}

@Composable
private fun SessionComparison(current: BacktestResult, other: BacktestResult) {
    val on = if (current.sessionOnly) current else other
    val off = if (current.sessionOnly) other else current
    Panel {
        SectionTitle("Session filter: does it help?")
        CompareLine("London & New York only", on, current.sessionOnly)
        CompareLine("All hours", off, !current.sessionOnly)
        val better = when {
            on.count == 0 && off.count == 0 -> null
            on.totalR > off.totalR && on.winRate >= off.winRate -> "The filter improved both win rate and profit in this period."
            on.totalR > off.totalR -> "The filter made more profit in this period, with fewer trades."
            on.totalR < off.totalR && on.winRate < off.winRate -> "In this period, trading all hours did better. Re-check every few weeks."
            else -> "Mixed result. The filter traded less, with a similar outcome."
        }
        better?.let { Text(it, color = Muted, fontSize = 12.sp) }
    }
}

@Composable
private fun CompareLine(label: String, b: BacktestResult, active: Boolean) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(label + if (active) "  (current)" else "", modifier = Modifier.weight(1f),
            fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal, fontSize = 13.sp)
        Text("${b.count} trades · ${pct(b.winRate)} · ${r(b.totalR)}", color = pnlColor(b.totalR), fontSize = 13.sp)
    }
}
