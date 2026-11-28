package com.lyra.assistant.services

import com.lyra.assistant.core.Settings
import okhttp3.Credentials
import okhttp3.FormBody
import okhttp3.Request
import org.json.JSONObject

/**
 * Real phone calls and texts to your own number through Twilio's REST API.
 * The call reads Lyra's message aloud in a Twilio neural voice (one-way: Twilio can't reach the phone app to
 * hold a conversation, so she says it twice and you can talk to her in the app afterwards).
 */
class Twilio(private val s: Settings) {
    val configured get() = s.twilioSid.isNotBlank() && s.twilioToken.isNotBlank() &&
        s.twilioFrom.isNotBlank() && s.myPhone.isNotBlank()

    private fun base() = "https://api.twilio.com/2010-04-01/Accounts/${s.twilioSid.trim()}"
    private fun auth() = Credentials.basic(s.twilioSid.trim(), s.twilioToken.trim())

    private fun post(path: String, form: Map<String, String>): JSONObject {
        val body = FormBody.Builder().apply { form.forEach { (k, v) -> add(k, v) } }.build()
        val req = Request.Builder().url(base() + path).header("Authorization", auth()).post(body).build()
        Http.client.newCall(req).execute().use { r ->
            val json = JSONObject(r.body?.string().orEmpty().ifBlank { "{}" })
            if (!r.isSuccessful) error(friendlyError(r.code, json))
            return json
        }
    }

    private fun get(path: String): JSONObject {
        val req = Request.Builder().url(base() + path).header("Authorization", auth()).build()
        Http.client.newCall(req).execute().use { r ->
            val json = JSONObject(r.body?.string().orEmpty().ifBlank { "{}" })
            if (!r.isSuccessful) error(friendlyError(r.code, json))
            return json
        }
    }

    /** Places the call and returns its SID. `greeting` is said once; `message` is repeated if it's short. */
    fun call(greeting: String, message: String): String {
        check(configured) { "Phone calls aren't set up. Add your Twilio details in Lyra's settings." }
        val twiml = twiml(greeting, message, s.callVoice)
        return post("/Calls.json", mapOf(
            "To" to normalize(s.myPhone), "From" to normalize(s.twilioFrom), "Twiml" to twiml, "Timeout" to "30",
        )).getString("sid")
    }

    /** queued, ringing, in-progress, completed, busy, no-answer, failed or canceled. */
    fun callStatus(sid: String): String = get("/Calls/$sid.json").optString("status")

    fun text(body: String): String {
        check(configured) { "Texts aren't set up. Add your Twilio details in Lyra's settings." }
        return post("/Messages.json", mapOf(
            "To" to normalize(s.myPhone), "From" to normalize(s.twilioFrom), "Body" to body.take(1500),
        )).getString("sid")
    }

    companion object {
        val VOICES = listOf(
            "Polly.Joanna-Neural" to "Joanna (US, warm)",
            "Polly.Salli-Neural" to "Salli (US, bright)",
            "Polly.Kendra-Neural" to "Kendra (US, calm)",
            "Polly.Ruth-Neural" to "Ruth (US, natural)",
            "Polly.Amy-Neural" to "Amy (British)",
            "Polly.Olivia-Neural" to "Olivia (Australian)",
            "Google.en-US-Neural2-F" to "Google Neural F (US)",
        )

        fun normalize(n: String): String {
            val digits = n.filter { it.isDigit() }
            return if (n.trim().startsWith("+")) "+$digits" else if (digits.startsWith("00")) "+${digits.drop(2)}" else "+$digits"
        }

        fun escape(t: String) = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("\"", "&quot;").replace("'", "&apos;")

        /** Twilio caps inline TwiML at 4000 characters, so long messages (briefings) are said once and trimmed. */
        fun twiml(greeting: String, message: String, voice: String): String {
            val v = escape(voice)
            val repeat = message.length <= 600
            val budget = 3400 - greeting.length
            val msg = escape(message.take(if (repeat) budget / 2 else budget))
            return buildString {
                append("<Response><Pause length=\"1\"/>")
                append("<Say voice=\"$v\">${escape(greeting)} $msg</Say>")
                if (repeat) append("<Pause length=\"1\"/><Say voice=\"$v\">Once more: $msg</Say>")
                append("<Say voice=\"$v\">Open me on your phone if you want to talk. Bye for now.</Say></Response>")
            }
        }

        fun friendlyError(code: Int, json: JSONObject): String = when (json.optInt("code")) {
            20003 -> "Twilio rejected the Account SID or Auth Token. Check them in settings."
            21211, 21217 -> "Your phone number isn't valid. Use the full international format, like +639171234567."
            21212, 21606, 21659 -> "The Twilio 'from' number isn't valid or can't call or text from this account."
            21219, 21608 -> "Your Twilio trial can only call verified numbers. Verify your number in the Twilio console first."
            21215, 13227 -> "Twilio's geo permissions block calls to your country. Enable it under Voice, Geo Permissions in the Twilio console."
            else -> "Twilio error $code: ${json.optString("message", "unknown problem")}"
        }
    }
}
