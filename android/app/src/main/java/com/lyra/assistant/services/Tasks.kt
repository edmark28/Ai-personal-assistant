package com.lyra.assistant.services

import android.content.Context
import com.lyra.assistant.alerts.Scheduler
import com.lyra.assistant.core.JsonStore
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

data class Task(
    val id: Long, val title: String, val due: Long?, val priority: String,
    val done: Boolean, val callMe: Boolean, val notes: String,
) {
    fun json(): JSONObject = JSONObject().put("id", id).put("title", title).put("due", due ?: 0L)
        .put("priority", priority).put("done", done).put("call", callMe).put("notes", notes)

    companion object {
        fun from(o: JSONObject) = Task(
            o.getLong("id"), o.optString("title"), o.optLong("due").takeIf { it > 0 },
            o.optString("priority", "normal"), o.optBoolean("done"), o.optBoolean("call"), o.optString("notes"),
        )
    }
}

/** Your to-do list. Tasks with a due time get an exact alarm; high priority ones make Lyra call you. */
class Tasks(private val context: Context) {
    private val store = JsonStore(context, "tasks")
    private val fmt = SimpleDateFormat("EEE d MMM, h:mm a", Locale.getDefault())

    fun all(): List<Task> = store.list().map { Task.from(it) }
    private fun save(list: List<Task>) = store.saveAll(list.map { it.json() })
    fun open(): List<Task> = all().filter { !it.done }.sortedWith(compareBy({ it.due ?: Long.MAX_VALUE }, { it.id }))

    fun add(title: String, due: Long?, priority: String, callMe: Boolean, notes: String = ""): Task {
        val t = Task(System.currentTimeMillis(), title, due, priority, false, callMe || priority == "high", notes)
        save(all() + t)
        if (due != null && due > System.currentTimeMillis()) Scheduler.scheduleTask(context, t)
        return t
    }

    fun match(query: String): Task? {
        val q = query.lowercase()
        return open().firstOrNull { it.title.lowercase() == q } ?: open().firstOrNull { it.title.lowercase().contains(q) }
            ?: open().firstOrNull { q.contains(it.title.lowercase()) } ?: query.toLongOrNull()?.let { id -> all().firstOrNull { it.id == id } }
    }

    fun complete(id: Long) = update(id) { it.copy(done = true) }.also { Scheduler.cancelTask(context, id) }
    fun delete(id: Long) { save(all().filter { it.id != id }); Scheduler.cancelTask(context, id) }
    fun get(id: Long) = all().firstOrNull { it.id == id }

    fun update(id: Long, f: (Task) -> Task): Task? {
        var res: Task? = null
        save(all().map { if (it.id == id) f(it).also { n -> res = n } else it })
        res?.let { if (!it.done && it.due != null && it.due > System.currentTimeMillis()) Scheduler.scheduleTask(context, it) }
        return res
    }

    fun describe(list: List<Task>) = if (list.isEmpty()) "No open tasks." else list.joinToString("\n") { t ->
        val overdue = t.due != null && t.due < System.currentTimeMillis()
        "- [${t.id}] ${t.title}" + (t.due?.let { " (due ${fmt.format(Date(it))}${if (overdue) ", OVERDUE" else ""})" } ?: "") +
            (if (t.priority != "normal") " [${t.priority}]" else "") + (if (t.notes.isNotBlank()) " notes: ${t.notes}" else "")
    }

    fun rescheduleAll() = open().filter { (it.due ?: 0) > System.currentTimeMillis() }.forEach { Scheduler.scheduleTask(context, it) }
}

/** Things Lyra remembers about you between conversations. */
class Memory(context: Context) {
    private val store = JsonStore(context, "memory")
    fun facts(): List<String> = store.list().map { it.optString("fact") }
    fun remember(fact: String) = store.saveAll(store.list() + JSONObject().put("fact", fact).put("at", System.currentTimeMillis()))
    fun forget(query: String): Int {
        val before = store.list()
        val after = before.filterNot { it.optString("fact").lowercase().contains(query.lowercase()) }
        store.saveAll(after)
        return before.size - after.size
    }
    fun asText() = facts().takeIf { it.isNotEmpty() }?.joinToString("\n") { "- $it" } ?: "(nothing yet)"
}
