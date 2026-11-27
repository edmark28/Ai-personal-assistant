package com.lyra.assistant.services

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

object Http {
    val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .build()

    private const val UA = "LyraAssistant/1.0 (Android personal assistant)"

    fun getJson(url: String, headers: Map<String, String> = emptyMap()): JSONObject {
        val b = Request.Builder().url(url).header("User-Agent", UA)
        headers.forEach { (k, v) -> b.header(k, v) }
        client.newCall(b.build()).execute().use { r ->
            val body = r.body?.string().orEmpty()
            if (!r.isSuccessful) error("HTTP ${r.code}: ${body.take(300)}")
            return if (body.trimStart().startsWith("[")) JSONObject().put("items", org.json.JSONArray(body)) else JSONObject(body)
        }
    }

    fun postJson(url: String, json: JSONObject, headers: Map<String, String> = emptyMap()): JSONObject {
        val b = Request.Builder().url(url).header("User-Agent", UA)
            .post(json.toString().toRequestBody("application/json".toMediaType()))
        headers.forEach { (k, v) -> b.header(k, v) }
        client.newCall(b.build()).execute().use { r ->
            val body = r.body?.string().orEmpty()
            if (!r.isSuccessful) error("HTTP ${r.code}: ${body.take(300)}")
            return JSONObject(body)
        }
    }
}
