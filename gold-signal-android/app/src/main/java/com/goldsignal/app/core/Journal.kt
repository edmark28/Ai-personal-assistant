package com.goldsignal.app.core

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.temporal.TemporalAdjusters
import java.time.DayOfWeek

data class Trade(
    val id: Long,
    /** When the trade was closed (epoch ms). Decides which day it counts toward. */
    val time: Long,
    val direction: Action,
    val lots: Double,
    val entry: Double?,
    val exit: Double?,
    /** Realized profit (+) or loss (-) in account currency. */
    val pnl: Double,
    val note: String = "",
)

object TradeMath {
    /** P/L for XAU/USD: price move × lots × contract size (100 oz per standard lot). */
    fun pnl(direction: Action, lots: Double, entry: Double, exit: Double, contractSize: Double = 100.0): Double {
        val sign = when (direction) {
            Action.BUY -> 1.0
            Action.SELL -> -1.0
            Action.WAIT -> 0.0
        }
        return (exit - entry) * sign * lots * contractSize
    }
}

data class DaySummary(val date: LocalDate, val pnl: Double, val trades: Int, val wins: Int)

data class Overview(
    val today: Double,
    val week: Double,
    val month: Double,
    val total: Double,
    val trades: Int,
    val wins: Int,
    val losses: Int,
    val avgWin: Double,
    val avgLoss: Double,
    val bestDay: DaySummary?,
    val worstDay: DaySummary?,
    val greenDays: Int,
    val redDays: Int,
) {
    val winRate: Double get() = if (wins + losses == 0) 0.0 else wins * 100.0 / (wins + losses)
    /** Gross profit ÷ gross loss. Above 1 means the strategy makes money. */
    val profitFactor: Double?
        get() = if (losses == 0 || avgLoss == 0.0) null else (avgWin * wins) / (-avgLoss * losses)
}

object Stats {

    fun dateOf(trade: Trade, zone: ZoneId): LocalDate = Instant.ofEpochMilli(trade.time).atZone(zone).toLocalDate()

    /** Per-day totals, newest day first. */
    fun daily(trades: List<Trade>, zone: ZoneId): List<DaySummary> =
        trades.groupBy { dateOf(it, zone) }
            .map { (date, list) -> DaySummary(date, list.sumOf { it.pnl }, list.size, list.count { it.pnl > 0 }) }
            .sortedByDescending { it.date }

    fun overview(trades: List<Trade>, today: LocalDate, zone: ZoneId): Overview {
        val weekStart = today.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY))
        val monthStart = today.withDayOfMonth(1)
        fun sumSince(from: LocalDate) = trades.filter { val d = dateOf(it, zone); !d.isBefore(from) && !d.isAfter(today) }
            .sumOf { it.pnl }
        val winners = trades.filter { it.pnl > 0 }
        val losers = trades.filter { it.pnl < 0 }
        val days = daily(trades, zone)
        return Overview(
            today = trades.filter { dateOf(it, zone) == today }.sumOf { it.pnl },
            week = sumSince(weekStart),
            month = sumSince(monthStart),
            total = trades.sumOf { it.pnl },
            trades = trades.size,
            wins = winners.size,
            losses = losers.size,
            avgWin = if (winners.isEmpty()) 0.0 else winners.sumOf { it.pnl } / winners.size,
            avgLoss = if (losers.isEmpty()) 0.0 else losers.sumOf { it.pnl } / losers.size,
            bestDay = days.maxByOrNull { it.pnl }?.takeIf { it.pnl > 0 },
            worstDay = days.minByOrNull { it.pnl }?.takeIf { it.pnl < 0 },
            greenDays = days.count { it.pnl > 0 },
            redDays = days.count { it.pnl < 0 },
        )
    }

    /** Running account P/L after each day, oldest first. For the equity curve. */
    fun equityCurve(trades: List<Trade>, zone: ZoneId): List<Pair<LocalDate, Double>> {
        var running = 0.0
        return daily(trades, zone).reversed().map { running += it.pnl; it.date to running }
    }
}
