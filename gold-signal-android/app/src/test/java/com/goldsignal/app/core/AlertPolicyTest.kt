package com.goldsignal.app.core

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AlertPolicyTest {
    private val min = 60_000L

    private fun sig(action: Action, confidence: Int = 80) = Signal(
        action = action, confidence = confidence, score = 0, maxScore = 7, price = 2650.0,
        stopLoss = null, takeProfit1 = null, takeProfit2 = null, atr = 5.0, rsi = 50.0,
        h1Trend = action, reasons = emptyList(), warnings = emptyList(), candleTime = 0,
    )

    @Test fun newBuyNotifiesOnceWhileItLasts() {
        val a = AlertPolicy.evaluate(AlertState(), sig(Action.BUY), 60, 0)
        assertTrue(a.notify)
        val b = AlertPolicy.evaluate(a.newState, sig(Action.BUY), 60, 15 * min)
        assertFalse(b.notify)
    }

    @Test fun waitAndLowConfidenceNeverNotify() {
        assertFalse(AlertPolicy.evaluate(AlertState(), sig(Action.WAIT), 60, 0).notify)
        assertFalse(AlertPolicy.evaluate(AlertState(), sig(Action.SELL, 55), 60, 0).notify)
    }

    @Test fun flipFlopWithinCooldownIsSilentButAfterCooldownNotifies() {
        val a = AlertPolicy.evaluate(AlertState(), sig(Action.BUY), 60, 0)
        val b = AlertPolicy.evaluate(a.newState, sig(Action.WAIT), 60, 15 * min)
        val c = AlertPolicy.evaluate(b.newState, sig(Action.BUY), 60, 30 * min)
        assertFalse(c.notify)
        val d = AlertPolicy.evaluate(c.newState.copy(lastSeen = Action.WAIT), sig(Action.BUY), 60, 90 * min)
        assertTrue(d.notify)
    }

    @Test fun reversalNotifiesImmediately() {
        val a = AlertPolicy.evaluate(AlertState(), sig(Action.BUY), 60, 0)
        val b = AlertPolicy.evaluate(a.newState, sig(Action.SELL), 60, 15 * min)
        assertTrue(b.notify)
    }
}
