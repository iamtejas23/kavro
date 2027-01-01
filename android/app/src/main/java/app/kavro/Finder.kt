package app.kavro

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.net.wifi.WifiManager
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update

/** Finds computers announcing _kavro._tcp on the local network. */
class Finder(context: Context, private val onFound: () -> Unit = {}) {
    private val nsd = context.getSystemService(NsdManager::class.java)
    private val lock = context.applicationContext.getSystemService(WifiManager::class.java)?.createMulticastLock("kavro")?.apply { setReferenceCounted(false) }
    val found = MutableStateFlow<List<Computer>>(emptyList())
    private var listener: NsdManager.DiscoveryListener? = null

    /** The TXT record carries the start of the fingerprint; the handshake still checks all of it. */
    fun hostsFor(c: Computer) = found.value.filter { it.fp != null && c.fp!!.startsWith(it.fp) }.flatMap { it.hosts }

    @Synchronized fun start() {
        if (listener != null) return
        runCatching { lock?.acquire() }
        val l = object : NsdManager.DiscoveryListener {
            override fun onServiceFound(s: NsdServiceInfo) = resolve(s, 3)
            override fun onServiceLost(s: NsdServiceInfo) = found.update { all -> all.filter { it.name != s.serviceName } }
            override fun onStartDiscoveryFailed(t: String, e: Int) { listener = null }
            override fun onStopDiscoveryFailed(t: String, e: Int) {}
            override fun onDiscoveryStarted(t: String) {}
            override fun onDiscoveryStopped(t: String) {}
        }
        listener = l
        runCatching { nsd.discoverServices("_kavro._tcp", NsdManager.PROTOCOL_DNS_SD, l) }.onFailure { listener = null }
    }

    @Suppress("DEPRECATION")
    private fun resolve(s: NsdServiceInfo, tries: Int) {
        nsd.resolveService(s, object : NsdManager.ResolveListener {
            override fun onResolveFailed(x: NsdServiceInfo, e: Int) {
                // Only one resolve may run at a time on older Android versions
                if (tries > 0) android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({ runCatching { resolve(s, tries - 1) } }, 700)
            }
            override fun onServiceResolved(x: NsdServiceInfo) {
                val host = x.host?.hostAddress ?: return
                val fp = x.attributes["fp"]?.let { String(it) }
                found.update { all -> all.filter { it.name != x.serviceName } + Computer(x.serviceName, listOf(host), x.port, fp) }
                onFound()
            }
        })
    }

    @Synchronized fun stop() {
        listener?.let { runCatching { nsd.stopServiceDiscovery(it) } }
        listener = null
        runCatching { lock?.release() }
    }
}
