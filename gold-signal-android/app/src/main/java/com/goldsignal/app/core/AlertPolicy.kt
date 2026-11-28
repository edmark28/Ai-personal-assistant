package com.goldsignal.app.core

/** What the alert system remembers between checks. */
data class AlertState(
    /** The action seen on the previous check (BUY, SELL or WAIT). */
    val lastSeen: Action = Action.WAIT,
    /** Direction of the last notification sent, and when. */
    val lastAlertAction: Action = Action.WAIT,
    val lastAlertTime: Long = 0,
)

/**
 * Decides when a signal deserves a push notification:
 *  - only BUY or SELL, and only at or above the user's minimum confidence;
 *  - only when the signal is *new* (the previous check showed something else), so a BUY that
 *    stays a BUY for an hour notifies once;
 *  - no repeat of the same direction within [cooldownMs], so a setup hovering on the
 *    threshold (BUY → WAIT → BUY) doesn't spam you.
 */
object AlertPolicy {
    const val DEFAULT_COOLDOWN_MS = 60 * 60 * 1000L

    data class Decision(val notify: Boolean, val newState: AlertState)

    fun evaluate(
        state: AlertState,
        signal: Signal,
        minConfidence: Int,
        now: Long,
        cooldownMs: Long = DEFAULT_COOLDOWN_MS,
    ): Decision {
        val action = signal.action
        val seen = state.copy(lastSeen = action)
        if (action == Action.WAIT || signal.confidence < minConfidence) {
            // Below the bar counts as "no signal", so a later qualifying one is treated as new.
            return Decision(false, state.copy(lastSeen = Action.WAIT))
        }
        if (state.lastSeen == action) return Decision(false, seen)
        if (state.lastAlertAction == action && now - state.lastAlertTime < cooldownMs) {
            return Decision(false, seen)
        }
        return Decision(true, AlertState(lastSeen = action, lastAlertAction = action, lastAlertTime = now))
    }
}
