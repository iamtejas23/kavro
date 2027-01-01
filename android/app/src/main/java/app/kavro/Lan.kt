package app.kavro

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest

/**
 * Holds on to Wi-Fi. When Android judges mobile data to be better it makes that the default and lets Wi-Fi go,
 * and ordinary sockets then leave through the mobile network, where the computer does not exist.
 */
class Lan(context: Context, private val onChange: () -> Unit = {}) {
    private val cm = context.getSystemService(ConnectivityManager::class.java)
    private val callback = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(n: Network) { network = n; onChange() }
        override fun onLost(n: Network) { if (network == n) network = null }
    }

    fun start() {
        val wifi = NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
            .removeCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET).build()
        runCatching { cm.requestNetwork(wifi, callback) }
    }

    fun stop() { runCatching { cm.unregisterNetworkCallback(callback) } }

    companion object { @Volatile var network: Network? = null; private set }
}
