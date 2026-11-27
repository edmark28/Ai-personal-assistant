package com.lyra.assistant

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** Wake-word parsing, mirrored from Assistant.extractCommand (pure logic, no Android needed). */
class LogicTest {
    private val words = listOf("hey lyra", "lyrah", "lyra", "lira")

    private fun extract(heard: String): String? {
        val t = heard.lowercase().trim()
        for (w in words) {
            val idx = Regex("\\b${Regex.escape(w)}\\b").find(t) ?: continue
            if (idx.range.first > 12) continue
            return heard.trim().substring(idx.range.last + 1).trim().trimStart(',', '.', '!', '?', ' ')
        }
        return null
    }

    @Test fun commandAfterName() = assertEquals("what's the weather", extract("Lyra, what's the weather"))
    @Test fun heyName() = assertEquals("play music", extract("hey Lyra play music"))
    @Test fun nameOnly() = assertEquals("", extract("Lyra"))
    @Test fun notAddressed() = assertNull(extract("I was telling my friend about Lyra yesterday"))
    @Test fun misheard() = assertEquals("call me in 5 minutes", extract("Lira call me in 5 minutes"))
}
