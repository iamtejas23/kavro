package app.kavro

import android.annotation.SuppressLint
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import android.os.Handler
import android.os.Looper
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update
import org.json.JSONObject
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicInteger

data class Media(val title: String, val artist: String, val playing: Boolean)
data class UiState(
    val computer: String? = null,
    val online: Boolean = false,
    val media: Media? = null,
    val clip: String? = null,
    val transfer: Pair<String, Float>? = null,
)

/** Process-wide state shared by the service, the tile, the share sheet and the UI. */
@SuppressLint("StaticFieldLeak") // holds the application context only
object Hub {
    lateinit var ctx: Context
    lateinit var store: Store
    val ui = MutableStateFlow(UiState())
    val notices = MutableStateFlow<String?>(null)
    private val out = Executors.newSingleThreadExecutor()
    private val files = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private val ids = AtomicInteger(1)
    @Volatile var link: Link? = null

    fun init(c: Context) {
        ctx = c.applicationContext
        store = Store(ctx)
        ui.update { it.copy(computer = store.computer?.name) }
        if (store.computer != null) start()
    }

    /** Fails harmlessly when Android forbids a background start; opening the app starts it again. */
    fun start() {
        runCatching { ctx.startForegroundService(Intent(ctx, LinkService::class.java)) }
    }

    fun paired() {
        ui.update { it.copy(computer = store.computer?.name) }
        start()
    }

    fun unpair() {
        store.forget()
        ui.value = UiState()
        ctx.stopService(Intent(ctx, LinkService::class.java))
    }

    fun notice(text: String) { notices.value = text }

    fun send(m: JSONObject) {
        val l = link ?: return
        out.execute { runCatching { l.send(m) }.onFailure { l.close() } }
    }

    fun send(t: String, vararg kv: Pair<String, Any?>) = send(json(t, *kv))

    /** Android lets an app read the clipboard only while it is on screen and focused, so callers must be. */
    fun sendClipboard(context: Context): Boolean {
        val clip = context.getSystemService(ClipboardManager::class.java).primaryClip
        val item = clip?.takeIf { it.itemCount > 0 }?.getItemAt(0)
        val uri = item?.uri
        if (link == null) notice("Your computer is away")
        else if (uri != null && clip.description.hasMimeType("image/*")) sendFile(uri, "clip", context)
        else {
            val text = item?.coerceToText(context)?.toString()
            if (text.isNullOrEmpty()) { notice("Your clipboard is empty"); return false }
            val secret = clip.description.extras?.getBoolean("android.content.extra.IS_SENSITIVE") == true
            send("clip", "text" to text, "secret" to secret)
            notice("Copied to ${ui.value.computer}")
        }
        return link != null
    }

    fun setClipboard(data: ClipData) = main.post { ctx.getSystemService(ClipboardManager::class.java).setPrimaryClip(data) }

    fun sendFile(uri: Uri, purpose: String = "download", context: Context = ctx) {
        val l = link ?: return notice("Your computer is away")
        // Open now: a share sheet's read grant ends with the activity that received it.
        val own = uri.scheme != "content" || uri.authority?.startsWith(ctx.packageName) == true
        val fd = if (own) null else runCatching { context.contentResolver.openAssetFileDescriptor(uri, "r") }.getOrNull()
        if (fd == null) return notice("Couldn't open that file")
        val name = runCatching {
            context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
                if (it.moveToFirst()) it.getString(0) else null
            }
        }.getOrNull() ?: uri.lastPathSegment ?: "file"
        files.execute {
            runCatching {
                var size = fd.length
                var source = fd.createInputStream() as java.io.InputStream
                var temp: File? = null
                if (size < 0) { // streamed documents don't know their size
                    temp = File.createTempFile("send", null, ctx.cacheDir).also { f -> f.outputStream().use(source::copyTo) }
                    source.close(); size = temp.length(); source = temp.inputStream()
                }
                val id = ids.getAndIncrement()
                l.send(json("file", "id" to id, "name" to name, "size" to size, "for" to purpose))
                val buf = ByteArray(64 * 1024)
                var sent = 0L
                source.use {
                    while (true) {
                        val n = it.read(buf); if (n < 0) break
                        l.chunk(id, buf, n); sent += n
                        if (size > 1_000_000) progress(name, sent.toFloat() / size)
                    }
                }
                temp?.delete()
                l.send(json("file_end", "id" to id, "ok" to (sent == size)))
                if (purpose != "clip") notice("Sent $name") else notice("Copied to ${ui.value.computer}")
            }.onFailure { notice("Couldn't send $name") }
            fd.close()
            progress(null, 0f)
        }
    }

    fun progress(name: String?, part: Float) = ui.update { it.copy(transfer = name?.let { n -> n to part }) }
}
