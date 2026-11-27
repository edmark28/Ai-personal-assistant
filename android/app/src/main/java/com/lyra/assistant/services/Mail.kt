package com.lyra.assistant.services

import com.lyra.assistant.core.Settings
import java.util.Properties
import javax.mail.Address
import javax.mail.Flags
import javax.mail.Folder
import javax.mail.Message
import javax.mail.Multipart
import javax.mail.Part
import javax.mail.Session
import javax.mail.Transport
import javax.mail.UIDFolder
import javax.mail.internet.InternetAddress
import javax.mail.internet.MimeMessage
import javax.mail.search.FlagTerm

data class MailItem(
    val uid: Long, val fromName: String, val from: String, val subject: String,
    val date: String, val snippet: String, val unread: Boolean,
)

/** Any IMAP inbox. For Gmail use an App Password (myaccount.google.com/apppasswords). Opens read-only. */
class Mail(private val s: Settings) {
    val configured get() = s.mailUser.isNotBlank() && s.mailPassword.isNotBlank()

    private fun session(): Session = Session.getInstance(Properties().apply {
        put("mail.store.protocol", "imaps")
        put("mail.imaps.host", s.imapHost)
        put("mail.imaps.port", "993")
        put("mail.imaps.timeout", "20000")
        put("mail.imaps.connectiontimeout", "15000")
        put("mail.smtp.host", s.smtpHost)
        put("mail.smtp.port", "465")
        put("mail.smtp.auth", "true")
        put("mail.smtp.ssl.enable", "true")
        put("mail.smtp.timeout", "20000")
    })

    private fun <T> inbox(block: (Folder, UIDFolder) -> T): T {
        check(configured) { "Email isn't set up. Add your email address and app password in Lyra's settings." }
        val store = session().getStore("imaps")
        store.connect(s.imapHost, s.mailUser, s.mailPassword.replace(" ", ""))
        try {
            val f = store.getFolder("INBOX")
            f.open(Folder.READ_ONLY)
            try { return block(f, f as UIDFolder) } finally { f.close(false) }
        } finally {
            store.close()
        }
    }

    private fun name(a: Array<Address>?): Pair<String, String> {
        val ia = a?.firstOrNull() as? InternetAddress ?: return "" to ""
        return (ia.personal ?: ia.address.orEmpty()) to ia.address.orEmpty()
    }

    private fun text(p: Part, depth: Int = 0): String {
        if (depth > 6) return ""
        return when {
            p.isMimeType("text/plain") -> p.content.toString()
            p.isMimeType("text/html") -> p.content.toString()
                .replace(Regex("(?is)<(script|style).*?</\\1>"), " ")
                .replace(Regex("<[^>]+>"), " ").replace("&nbsp;", " ").replace("&amp;", "&")
            p.isMimeType("multipart/*") -> {
                val mp = p.content as Multipart
                val parts = (0 until mp.count).map { mp.getBodyPart(it) }
                val plain = parts.firstOrNull { it.isMimeType("text/plain") }
                if (plain != null) text(plain, depth + 1) else parts.joinToString("\n") { text(it, depth + 1) }
            }
            else -> ""
        }
    }

    private fun item(m: Message, uf: UIDFolder, withBody: Boolean): MailItem {
        val (n, a) = name(m.from)
        val body = if (withBody) text(m) else ""
        return MailItem(
            uf.getUID(m), n, a, m.subject.orEmpty(), m.sentDate?.toString().orEmpty(),
            body.replace(Regex("\\s+"), " ").trim(), !m.isSet(Flags.Flag.SEEN)
        )
    }

    fun recent(limit: Int = 10, unreadOnly: Boolean = true): Pair<Int, List<MailItem>> = inbox { f, uf ->
        val unread = f.unreadMessageCount
        val msgs = if (unreadOnly) f.search(FlagTerm(Flags(Flags.Flag.SEEN), false)) else {
            val n = f.messageCount
            if (n == 0) emptyArray() else f.getMessages(maxOf(1, n - limit + 1), n)
        }
        unread to msgs.takeLast(limit).reversed().map { item(it, uf, false) }
    }

    fun read(uid: Long): MailItem? = inbox { _, uf ->
        uf.getMessageByUID(uid)?.let { m ->
            val it = item(m, uf, true)
            it.copy(snippet = it.snippet.take(6000))
        }
    }

    fun search(query: String, limit: Int = 8): List<MailItem> = inbox { f, uf ->
        val q = query.lowercase()
        val n = f.messageCount
        if (n == 0) return@inbox emptyList()
        f.getMessages(maxOf(1, n - 300), n).reversed().asSequence().filter { m ->
            val (nm, ad) = name(m.from)
            listOf(nm, ad, m.subject.orEmpty()).any { it.lowercase().contains(q) }
        }.take(limit).map { item(it, uf, false) }.toList()
    }

    /** New messages since the given UID, with a short body snippet for triage. */
    fun since(uid: Long): List<MailItem> = inbox { f, uf ->
        val msgs = if (uid <= 0) {
            val n = f.messageCount
            if (n == 0) emptyArray() else f.getMessages(maxOf(1, n - 9), n)
        } else uf.getMessagesByUID(uid + 1, UIDFolder.LASTUID)
        msgs.filterNotNull().filter { uf.getUID(it) > uid }.map { m ->
            item(m, uf, true).let { it.copy(snippet = it.snippet.take(400)) }
        }
    }

    fun send(to: String, subject: String, body: String) {
        check(configured) { "Email isn't set up." }
        val session = session()
        val msg = MimeMessage(session).apply {
            setFrom(InternetAddress(s.mailUser))
            setRecipients(Message.RecipientType.TO, InternetAddress.parse(to))
            setSubject(subject)
            setText(body)
        }
        Transport.send(msg, s.mailUser, s.mailPassword.replace(" ", ""))
    }
}
