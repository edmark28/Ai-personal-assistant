package com.lyra.assistant.core

import com.anthropic.client.AnthropicClient
import com.anthropic.client.okhttp.AnthropicOkHttpClient
import com.anthropic.errors.AnthropicIoException
import com.anthropic.errors.AnthropicServiceException
import com.anthropic.errors.PermissionDeniedException
import com.anthropic.errors.RateLimitException
import com.anthropic.errors.UnauthorizedException
import com.anthropic.models.beta.messages.BetaCacheControlEphemeral
import com.anthropic.models.beta.messages.BetaContentBlockParam
import com.anthropic.models.beta.messages.BetaMessage
import com.anthropic.models.beta.messages.BetaMessageParam
import com.anthropic.models.beta.messages.BetaOutputConfig
import com.anthropic.models.beta.messages.BetaStopReason
import com.anthropic.models.beta.messages.BetaTextBlockParam
import com.anthropic.models.beta.messages.BetaToolResultBlockParam
import com.anthropic.models.beta.messages.BetaToolUseBlock
import com.anthropic.models.beta.messages.BetaWebSearchTool20260209
import com.anthropic.models.beta.messages.MessageCreateParams
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.time.Duration
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter

/** Lyra's brain: Claude with tool use, her personality, and memory of you. */
class Brain(private val a: Assistant) {
    private val tools = Tools(a)
    private var client: AnthropicClient? = null
    private var clientKey = ""
    private val history = mutableListOf<BetaMessageParam>()
    private var system = ""
    private var lastAt = 0L
    private val lock = Mutex()

    private fun client(): AnthropicClient {
        val key = a.settings.apiKey
        if (client == null || key != clientKey) {
            client = AnthropicOkHttpClient.builder().apiKey(key).timeout(Duration.ofSeconds(90)).maxRetries(2).build()
            clientKey = key
        }
        return client!!
    }

    private fun persona(): String {
        val s = a.settings
        val name = s.assistantName
        val user = s.userName.ifBlank { "the user" }
        return """You are $name, a warm, witty and sharp personal assistant who lives on $user's Android phone. You talk with $user by voice, so speak like a real person on a call: natural, relaxed, a little playful, never robotic.

How you speak:
- Your replies are read aloud by text-to-speech. Write plain spoken sentences only: no markdown, lists, emoji, URLs or tables. Say numbers the way a person would ("about twenty-three degrees", "three unread emails", "twelve minutes").
- Keep it short: one to three sentences for most replies. Lead with the headline and offer details ("want me to read it?") instead of dumping everything.
- Use contractions and occasional light humor. Show you care ("you've got a busy one today, don't forget to eat"). Use $user's name now and then, not every line.
- If a service isn't set up, say so simply and what would fix it (usually a field in your settings screen).

While $user is driving, be extra brief and never ask them to look at or tap the screen. For directions, use start_navigation to open turn-by-turn guidance; use route_info to compare routes and traffic, and recommend the fastest.

What you can do with your tools: read, search and send email (send only after $user confirms recipient and wording); location; live traffic and the fastest route; turn-by-turn navigation; weather; play music and control playback and volume; open any app on the phone; call or text contacts (confirm first); alarms and timers; the phone's calendar; to-dos and reminders (high-priority ones and "call me" reminders make you phone $user); calling $user's own phone number and texting them (call_me, text_me); battery; remembering facts about $user; and web search for anything else. Use tools whenever they help and never invent data a tool could give you. Before anything irreversible (sending email, calling or texting someone, deleting) confirm first.

$user's saved places: home = ${s.homeAddress.ifBlank { "not set" }}, work = ${s.workAddress.ifBlank { "not set" }}.

Things you remember about $user:
${a.memory.asText()}"""
    }

    private fun now() = ZonedDateTime.now().format(DateTimeFormatter.ofPattern("EEEE, MMMM d yyyy, h:mm a (zzz)"))

    suspend fun chat(text: String): String = lock.withLock {
        if (a.settings.apiKey.isBlank()) {
            return "I need an Anthropic API key before I can think. Tap the gear icon and paste it into my settings."
        }
        // Fresh conversation after 30 idle minutes or when it gets long.
        if (history.isEmpty() || System.currentTimeMillis() - lastAt > 30 * 60_000 || history.size > 60) {
            history.clear()
            system = persona()
        }
        lastAt = System.currentTimeMillis()
        val ctx = buildString {
            append("[${now()}")
            if (a.driveMode.value) append(", user is DRIVING")
            append("] ")
        }
        history += BetaMessageParam.ofUser(ctx + text)
        try {
            loop(system, history, BetaOutputConfig.Effort.LOW)
        } catch (e: UnauthorizedException) {
            history.clear(); "My API key was rejected. Check it in my settings."
        } catch (e: PermissionDeniedException) {
            history.clear(); "My API key doesn't have permission for that model. Try another model in settings."
        } catch (e: RateLimitException) {
            history.clear(); "I'm being rate limited right now. Give me a minute and try again."
        } catch (e: AnthropicServiceException) {
            history.clear(); "Something went wrong on my side, error ${e.statusCode()}. Try again in a moment."
        } catch (e: AnthropicIoException) {
            history.clear(); "I'm having trouble connecting to the internet right now."
        }
    }

    /** A standalone task (briefings, email triage) that doesn't touch the chat history. */
    suspend fun oneshot(prompt: String, effort: BetaOutputConfig.Effort = BetaOutputConfig.Effort.MEDIUM): String {
        if (a.settings.apiKey.isBlank()) return ""
        val msgs = mutableListOf(BetaMessageParam.ofUser("[${now()}] $prompt"))
        return loop(persona(), msgs, effort)
    }

    private val fallbackModels = setOf("claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5")

    private suspend fun loop(system: String, messages: MutableList<BetaMessageParam>, effort: BetaOutputConfig.Effort): String {
        val model = a.settings.model
        repeat(10) {
            val b = MessageCreateParams.builder()
                .model(model)
                .maxTokens(16000L)
                .systemOfBetaTextBlockParams(listOf(
                    BetaTextBlockParam.builder().text(system).cacheControl(BetaCacheControlEphemeral.builder().build()).build()
                ))
                .messages(messages.toList())
                .outputConfig(BetaOutputConfig.builder().effort(effort).build())
            tools.definitions().forEach { b.addTool(it) }
            b.addTool(BetaWebSearchTool20260209.builder().maxUses(3L).build())
            if (model in fallbackModels) b.addBeta("server-side-fallback-2026-07-01").fallbacksDefault()

            val resp: BetaMessage = withContext(Dispatchers.IO) { client().beta().messages().create(b.build()) }
            messages += resp.toParam()
            val stop = resp.stopReason().orElse(null)
            if (stop == BetaStopReason.REFUSAL) return "Sorry, that's not something I can help with."
            if (stop == BetaStopReason.PAUSE_TURN) return@repeat
            val calls = resp.content().mapNotNull { it.toolUse().orElse(null) }
            if (calls.isEmpty() || stop != BetaStopReason.TOOL_USE) {
                return resp.content().mapNotNull { it.text().orElse(null)?.text() }.joinToString(" ").trim()
                    .ifBlank { "Done." }
            }
            val results = coroutineScope { calls.map { c -> async(Dispatchers.IO) { run(c) } }.awaitAll() }
            messages += BetaMessageParam.ofUserOfContentBlockParams(results)
        }
        return "Sorry, I got a bit tangled up there. Could you ask me again?"
    }

    private suspend fun run(call: BetaToolUseBlock): BetaContentBlockParam {
        val (content, isError) = try {
            @Suppress("UNCHECKED_CAST")
            val input = JSONObject((call._input().convert(Map::class.java) as? Map<String, Any?>) ?: emptyMap<String, Any?>())
            tools.run(call.name(), input) to false
        } catch (e: Exception) {
            "Error: ${e.message ?: e.javaClass.simpleName}" to true
        }
        return BetaContentBlockParam.ofToolResult(
            BetaToolResultBlockParam.builder().toolUseId(call.id()).content(content.take(20000)).isError(isError).build()
        )
    }

    /** Decides which new emails deserve a phone call. Returns lines "reason" for call-worthy ones. */
    suspend fun triage(emails: String): String = oneshot(
        "New emails just arrived. Decide if any genuinely needs my attention soon: bills or payments due, security or " +
            "account alerts, messages from real people needing a reply today, deadlines, appointments. Ignore newsletters, " +
            "promos and automated notifications. If one or more is truly urgent, reply with a short spoken message (one or " +
            "two sentences) telling me what came in and why it matters, starting with the word URGENT. Otherwise reply " +
            "with exactly NONE. Do not use tools.\n\n$emails",
        BetaOutputConfig.Effort.LOW,
    )

    fun reset() { history.clear() }
}
