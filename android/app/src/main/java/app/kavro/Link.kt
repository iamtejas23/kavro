package app.kavro

import android.content.Context
import android.net.Uri
import android.os.Build
import android.provider.Settings
import org.json.JSONObject
import java.io.BufferedOutputStream
import java.io.Closeable
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.IOException
import java.net.InetSocketAddress
import java.net.Socket
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.UUID
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocket
import javax.net.ssl.X509TrustManager

const val PORT = 48321
private const val MAX_FRAME = 8 * 1024 * 1024

fun hex(b: ByteArray) = b.joinToString("") { "%02x".format(it) }
fun sha256(b: ByteArray): ByteArray = MessageDigest.getInstance("SHA-256").digest(b)
fun json(t: String, vararg kv: Pair<String, Any?>) =
    JSONObject().put("t", t).apply { kv.forEach { (k, v) -> put(k, v ?: JSONObject.NULL) } }

class Denied : IOException("denied")

data class Computer(val name: String, val hosts: List<String>, val port: Int, val fp: String?, val secret: String? = null) {
    companion object {
        fun fromQr(text: String): Computer? = runCatching {
            val u = Uri.parse(text)
            if (u.scheme != "kavro" || u.host != "pair") return null
            Computer(
                u.getQueryParameter("n") ?: "Computer",
                u.getQueryParameter("h")!!.split(",").filter { it.isNotBlank() },
                u.getQueryParameter("p")!!.toInt(),
                u.getQueryParameter("f")!!.takeIf { it.length == 64 }!!,
                u.getQueryParameter("s")!!,
            )
        }.getOrNull()
    }
}

/** The paired computer, kept in app-private storage that is excluded from backups. */
class Store(context: Context) {
    private val p = context.getSharedPreferences("kavro", Context.MODE_PRIVATE)
    val deviceId: String = p.getString("id", null) ?: UUID.randomUUID().toString().also { p.edit().putString("id", it).apply() }
    val deviceName: String = Settings.Global.getString(context.contentResolver, Settings.Global.DEVICE_NAME) ?: Build.MODEL
    val token get() = p.getString("token", null)
    val computer
        get() = p.getString("fp", null)?.let {
            Computer(p.getString("name", "Computer")!!, p.getString("hosts", "")!!.split(",").filter(String::isNotBlank), p.getInt("port", PORT), it)
        }

    fun save(c: Computer, token: String) = p.edit().putString("fp", c.fp).putString("name", c.name)
        .putString("hosts", c.hosts.joinToString(",")).putInt("port", c.port).putString("token", token).apply()

    fun rememberHosts(hosts: List<String>) = p.edit().putString("hosts", hosts.distinct().take(6).joinToString(",")).apply()
    fun shares(what: String) = p.getBoolean("share_$what", true)
    fun share(what: String, on: Boolean) = p.edit().putBoolean("share_$what", on).apply()
    fun forget() = p.edit().remove("fp").remove("token").remove("name").remove("hosts").apply()
}

/** One TLS connection. Reading happens on the caller's thread; writes are safe from any background thread. */
class Link private constructor(private val socket: SSLSocket, val fp: String, val host: String) : Closeable {
    private val input = DataInputStream(socket.inputStream.buffered(128 * 1024))
    private val output = DataOutputStream(BufferedOutputStream(socket.outputStream, 128 * 1024))

    sealed interface Frame
    class Message(val json: JSONObject) : Frame
    class Chunk(val id: Int, val data: ByteArray) : Frame

    fun send(m: JSONObject) {
        val b = m.toString().toByteArray()
        synchronized(output) { output.writeInt(b.size); output.writeByte(0); output.write(b); output.flush() }
    }

    fun chunk(id: Int, data: ByteArray, n: Int) = synchronized(output) {
        output.writeInt(n + 4); output.writeByte(1); output.writeInt(id); output.write(data, 0, n); output.flush()
    }

    fun read(): Frame {
        val n = input.readInt()
        val kind = input.readByte().toInt()
        if (n < 0 || n > MAX_FRAME) throw IOException("frame too large")
        if (kind == 1) return Chunk(input.readInt(), ByteArray(n - 4).also(input::readFully))
        return Message(JSONObject(String(ByteArray(n).also(input::readFully))))
    }

    fun expect(t: String): JSONObject {
        val m = (read() as? Message)?.json ?: throw IOException("unexpected data")
        if (m.getString("t") == "denied") throw Denied()
        if (m.getString("t") != t) throw IOException("expected $t")
        return m
    }

    fun timeout(ms: Int) { socket.soTimeout = ms }
    override fun close() { runCatching { socket.close() } }

    companion object {
        /** Connects to the first host that answers. With a fingerprint, anything else is refused during the handshake. */
        fun open(c: Computer): Link {
            var last: Exception = IOException("no address")
            // Wi-Fi first, then whatever route Android prefers (USB, VPN, a wired adapter)
            for (net in listOf(Lan.network, null).distinct()) for (h in c.hosts) {
                if (net != null && h.startsWith("127.")) continue
                try { return open(h, c.port, c.fp, net) } catch (e: Exception) { last = e }
            }
            throw last
        }

        private fun open(host: String, port: Int, pin: String?, net: android.net.Network?): Link {
            var seen = ""
            val trust = object : X509TrustManager {
                override fun checkClientTrusted(c: Array<out X509Certificate>, a: String) = throw CertificateException()
                override fun checkServerTrusted(c: Array<out X509Certificate>, a: String) {
                    seen = hex(sha256(c[0].encoded))
                    if (pin != null && seen != pin) throw CertificateException("This is a different computer")
                }
                override fun getAcceptedIssuers() = emptyArray<X509Certificate>()
            }
            val ctx = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), SecureRandom()) }
            val raw = Socket()
            try {
                net?.bindSocket(raw)
                raw.connect(InetSocketAddress(host, port), 4000)
                raw.tcpNoDelay = true
                val s = ctx.socketFactory.createSocket(raw, host, port, true) as SSLSocket
                s.soTimeout = 10_000
                s.startHandshake()
                return Link(s, seen, host)
            } catch (e: Exception) {
                raw.close()
                throw e
            }
        }

        fun hello(store: Store, vararg kv: Pair<String, Any?>) =
            json("hello", "v" to 1, "id" to store.deviceId, "name" to store.deviceName, *kv)

        /** Pairs and returns once the computer has issued a token. [confirm] blocks until the user has compared the codes. */
        fun pair(store: Store, c: Computer, confirm: (String) -> Boolean) {
            open(c).use { l ->
                if (c.secret != null) {
                    l.send(hello(store, "secret" to c.secret))
                } else {
                    l.send(hello(store, "ask" to true))
                    val commit = l.expect("commit").getString("h")
                    val nc = hex(ByteArray(16).also { SecureRandom().nextBytes(it) })
                    l.send(json("nonce", "n" to nc))
                    val ns = l.expect("reveal").getString("n")
                    if (hex(sha256(ns.toByteArray())) != commit) throw Denied()
                    val d = sha256("${l.fp}|$ns|$nc".toByteArray())
                    val code = java.math.BigInteger(1, d.copyOf(8)).mod(1_000_000.toBigInteger()).toInt()
                    if (!confirm("%06d".format(code))) throw Denied()
                    l.send(json("confirm"))
                }
                l.timeout(120_000)
                val w = l.expect("welcome")
                store.save(c.copy(name = w.getString("name"), fp = l.fp, hosts = listOf(l.host) + (c.hosts - l.host)), w.getString("token"))
            }
        }
    }
}
