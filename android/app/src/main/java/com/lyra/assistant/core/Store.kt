package com.lyra.assistant.core

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** Tiny JSON-file store for tasks and memories (kept in the app's private storage). */
class JsonStore(context: Context, name: String) {
    private val file = File(context.filesDir, "$name.json")

    @Synchronized
    fun load(): JSONArray = try {
        if (file.exists()) JSONArray(file.readText()) else JSONArray()
    } catch (e: Exception) {
        JSONArray()
    }

    @Synchronized
    fun save(arr: JSONArray) {
        val tmp = File(file.parentFile, file.name + ".tmp")
        tmp.writeText(arr.toString(2))
        tmp.renameTo(file)
    }

    fun list(): List<JSONObject> = load().let { a -> (0 until a.length()).map { a.getJSONObject(it) } }
    fun saveAll(items: List<JSONObject>) = save(JSONArray().apply { items.forEach { put(it) } })
}
