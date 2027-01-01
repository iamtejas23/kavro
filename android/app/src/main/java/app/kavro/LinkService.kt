package app.kavro

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.ClipData
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.database.ContentObserver
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.MediaPlayer
import android.media.RingtoneManager
import android.net.ConnectivityManager
import android.net.Network
import android.net.Uri
import android.os.BatteryManager
import android.os.Build
import android.os.Environment
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.provider.MediaStore
import android.provider.Telephony
import androidx.core.content.FileProvider
import kotlinx.coroutines.flow.update
import org.json.JSONObject
import java.io.File
import java.io.OutputStream
import java.util.concurrent.Executors
import java.util.concurrent.Semaphore
import java.util.concurrent.TimeUnit

/** Keeps one connection to the paired computer alive and answers its requests. */
class LinkService : Service() {
    private val wake = Semaphore(0)
    private val work = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var running = true
    private var battery = JSONObject()
    private var player: MediaPlayer? = null
    private val incoming = HashMap<Int, Incoming>()
    private lateinit var finder: Finder
    private lateinit var lan: Lan

    private class Incoming(val name: String, val size: Long, val clip: File?, val uri: Uri?, val stream: OutputStream, var got: Long = 0)

    private val network = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(n: Network) { wake.release() }
    }
    /** The SMS app saves messages on its own schedule; this says when the list has really changed. */
    private val smsWatch = object : ContentObserver(main) {
        private val tell = Runnable { if (Access.sms(this@LinkService)) Hub.send("sms_changed") }
        override fun onChange(self: Boolean) { main.removeCallbacks(tell); main.postDelayed(tell, 400) }
    }
    private var watchingSms = false
    private fun watchSms() {
        if (watchingSms || !Access.sms(this)) return
        watchingSms = runCatching { contentResolver.registerContentObserver(Telephony.Sms.CONTENT_URI, true, smsWatch) }.isSuccess
    }

    private val batteryWatch = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            val level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, 0) * 100 / i.getIntExtra(BatteryManager.EXTRA_SCALE, 100)
            val now = json("state", "battery" to level, "charging" to (i.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0))
            if (now.toString() != battery.toString()) { battery = now; sendState() }
        }
    }

    override fun onBind(i: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel("link", "Connection", NotificationManager.IMPORTANCE_MIN))
        nm.createNotificationChannel(NotificationChannel("alerts", "From your computer", NotificationManager.IMPORTANCE_HIGH))
        foreground()
        getSystemService(ConnectivityManager::class.java).registerDefaultNetworkCallback(network)
        registerReceiver(batteryWatch, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        finder = Finder(this) { wake.release() }
        lan = Lan(this) { wake.release() }.apply { start() }
        Thread(::connectLoop, "kavro-link").start()
    }

    override fun onStartCommand(i: Intent?, flags: Int, id: Int): Int {
        foreground()
        if (i?.action == "quiet") ring(false)
        wake.release()
        return START_STICKY
    }

    override fun onDestroy() {
        running = false
        wake.release()
        Hub.link?.close()
        finder.stop()
        lan.stop()
        ring(false)
        getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(network)
        unregisterReceiver(batteryWatch)
        contentResolver.unregisterContentObserver(smsWatch)
        super.onDestroy()
    }

    private fun foreground() {
        val name = Hub.store.computer?.name
        val online = Hub.ui.value.online
        val send = PendingIntent.getActivity(this, 1, Intent(this, SendActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE)
        val n = Notification.Builder(this, "link").setSmallIcon(R.drawable.ic_stat).setColor(getColor(R.color.green))
            .setContentTitle(if (online) "Connected to $name" else "Looking for $name").setOngoing(true).setContentIntent(openApp())
            .apply { if (online) addAction(Notification.Action.Builder(null, "Send clipboard", send).build()) }.build()
        if (Build.VERSION.SDK_INT >= 29) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE)
    }

    private fun openApp() = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)

    private fun connectLoop() {
        var wait = 2L
        while (running) {
            val c = Hub.store.computer ?: break
            val found = finder.hostsFor(c)
            try {
                Link.open(c.copy(hosts = (found + c.hosts).distinct())).use { l ->
                    l.send(Link.hello(Hub.store, "token" to Hub.store.token))
                    l.expect("welcome")
                    finder.stop()
                    Hub.store.rememberHosts(listOf(l.host) + c.hosts)
                    wait = 2
                    session(l)
                }
            } catch (e: Denied) {
                main.post { Hub.unpair(); Hub.notice("Your computer no longer knows this phone. Pair again.") }
                break
            } catch (_: Exception) {
            }
            if (Hub.ui.value.online) { Hub.link = null; Hub.ui.update { it.copy(online = false, media = null, transfer = null) }; if (running) foreground() }
            incoming.values.forEach(::discard); incoming.clear()
            if (!running) break
            finder.start()
            wake.drainPermits()
            if (wake.tryAcquire(wait, TimeUnit.SECONDS)) wait = 2 else wait = (wait * 2).coerceAtMost(30)
        }
        main.post { ring(false) }
    }

    private fun session(l: Link) {
        l.timeout(45_000)
        Hub.link = l
        Hub.ui.update { it.copy(online = true, computer = Hub.store.computer?.name) }
        foreground()
        sendState()
        Notifications.instance?.sendAll()
        val ping = Thread {
            runCatching { while (true) { Thread.sleep(15_000); l.send(json("ping")) } }
            l.close()
        }.apply { start() }
        try {
            while (running) when (val f = l.read()) {
                is Link.Chunk -> chunk(f)
                is Link.Message -> if (f.json.optString("t") == "denied") throw Denied()
                    else runCatching { handle(f.json) }.onFailure { android.util.Log.w("Kavro", "message ${f.json.optString("t")}", it) }
            }
        } finally {
            ping.interrupt()
        }
    }

    private fun sendState() {
        watchSms()
        Hub.send(JSONObject(battery.toString()).put("t", "state").put("caps", JSONObject()
            .put("sms", Access.sms(this)).put("notif", Access.notifications(this)).put("photos", Access.photos(this))))
    }

    private fun handle(m: JSONObject) {
        when (m.getString("t")) {
            "clip" -> {
                val text = m.getString("text")
                Hub.ui.update { it.copy(clip = text) }
                Hub.setClipboard(ClipData.newPlainText("Kavro", text))
            }
            "url" -> {
                val url = m.getString("url")
                if (url.startsWith("http://") || url.startsWith("https://")) alert(3, "Open link", url,
                    PendingIntent.getActivity(this, 3, Intent(Intent.ACTION_VIEW, Uri.parse(url)), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
            }
            "ring" -> main.post { ring(m.optBoolean("on", true)) }
            "file" -> begin(m)
            "file_end" -> incoming.remove(m.getInt("id"))?.let { finish(it, m.optBoolean("ok", true)) }
            "cmedia" -> Hub.ui.update {
                it.copy(media = if (m.isNull("title")) null else Media(m.getString("title"), m.optString("artist"), m.optBoolean("playing")))
            }
            "pmedia" -> if (Access.notifications(this)) Notifications.instance?.media(m.getString("cmd"))
            "notif_dismiss" -> if (Access.notifications(this)) Notifications.instance?.dismiss(m.getString("key"))
            "notif_reply" -> if (Access.notifications(this)) Notifications.instance?.reply(m.getString("key"), m.getString("text"))
            "sms_list" -> work.execute { if (Access.sms(this)) safely { Sms.threads(this) } else sendState() }
            "sms_open" -> work.execute { if (Access.sms(this)) safely { Sms.messages(this, m.getLong("thread"), m.getString("addr")) } }
            "sms_send" -> work.execute { Sms.send(this, m.getString("addr"), m.getString("body")) }
            "photos_list" -> work.execute { if (Access.photos(this)) safely { Photos.list(this) } else sendState() }
            "photo_get" -> if (Access.photos(this)) Hub.sendFile(Photos.uri(m.getLong("id")), "photo")
        }
    }

    private fun safely(f: () -> JSONObject) {
        runCatching(f).onSuccess(Hub::send).onFailure { android.util.Log.w("Kavro", it) }
    }

    // Files from the computer
    private fun begin(m: JSONObject) {
        val name = m.getString("name").replace(Regex("[\\u0000-\\u001f/\\\\]"), "_").trimStart('.').take(150).ifEmpty { "file" }
        val id = m.getInt("id")
        if (m.optString("for") == "clip") {
            val dir = File(cacheDir, "clips").apply { mkdirs() }
            dir.listFiles()?.sortedByDescending { it.lastModified() }?.drop(4)?.forEach { it.delete() }
            val f = File(dir, "${System.currentTimeMillis()}.png")
            incoming[id] = Incoming(name, m.getLong("size"), f, null, f.outputStream())
        } else {
            val uri = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, ContentValues().apply {
                put(MediaStore.Downloads.DISPLAY_NAME, name)
                put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/Kavro")
                put(MediaStore.Downloads.IS_PENDING, 1)
            }) ?: return
            incoming[id] = Incoming(name, m.getLong("size"), null, uri, contentResolver.openOutputStream(uri)!!)
        }
    }

    private fun chunk(c: Link.Chunk) {
        val x = incoming[c.id] ?: return
        x.got += c.data.size
        if (x.got > x.size || runCatching { x.stream.write(c.data) }.isFailure) { incoming.remove(c.id); discard(x); return Hub.notice("Couldn't save ${x.name}") }
        if (x.size > 1_000_000) Hub.progress(x.name, x.got.toFloat() / x.size)
    }

    private fun discard(x: Incoming) {
        runCatching { x.stream.close() }
        x.clip?.delete()
        x.uri?.let { contentResolver.delete(it, null, null) }
        Hub.progress(null, 0f)
    }

    private fun finish(x: Incoming, ok: Boolean) {
        if (!ok || x.got != x.size) return discard(x)
        x.stream.close()
        Hub.progress(null, 0f)
        if (x.clip != null) {
            val uri = FileProvider.getUriForFile(this, "app.kavro.files", x.clip)
            Hub.ui.update { it.copy(clip = "Image") }
            Hub.setClipboard(ClipData.newUri(contentResolver, "Kavro", uri))
            return
        }
        contentResolver.update(x.uri!!, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null)
        val view = Intent(Intent.ACTION_VIEW).setDataAndType(x.uri, contentResolver.getType(x.uri)).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        alert(100 + (x.uri.hashCode() and 0xffff), x.name, "Saved to Downloads",
            PendingIntent.getActivity(this, x.uri.hashCode(), view, PendingIntent.FLAG_IMMUTABLE))
        Hub.notice("Saved ${x.name}")
    }

    private fun alert(id: Int, title: String, text: String, tap: PendingIntent, action: Notification.Action? = null) {
        getSystemService(NotificationManager::class.java).notify(id, Notification.Builder(this, "alerts").setSmallIcon(R.drawable.ic_stat)
            .setColor(getColor(R.color.green)).setContentTitle(title).setContentText(text).setContentIntent(tap).setAutoCancel(true)
            .apply { action?.let(::addAction) }.build())
    }

    // Find my phone: alarm stream, so it sounds even on silent
    private fun ring(on: Boolean) {
        player?.run { stop(); release() }
        player = null
        main.removeCallbacksAndMessages("ring")
        val nm = getSystemService(NotificationManager::class.java)
        if (!on) { nm.cancel(2); Hub.send("ring", "on" to false); return }
        val audio = getSystemService(AudioManager::class.java)
        runCatching { audio.setStreamVolume(AudioManager.STREAM_ALARM, audio.getStreamMaxVolume(AudioManager.STREAM_ALARM), 0) }
        val sound = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM) ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE)
        player = runCatching {
            MediaPlayer().apply {
                setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).build())
                setDataSource(this@LinkService, sound); isLooping = true; prepare(); start()
            }
        }.getOrNull()
        val stop = PendingIntent.getService(this, 2, Intent(this, LinkService::class.java).setAction("quiet"), PendingIntent.FLAG_IMMUTABLE)
        alert(2, "Here I am", "${Hub.ui.value.computer} is looking for this phone", stop, Notification.Action.Builder(null, "Found it", stop).build())
        main.postDelayed({ ring(false) }, "ring", 60_000)
    }

    companion object {
        /** Permissions changed: tell the computer what it can now ask for. */
        fun refresh(c: Context) { if (Hub.store.computer != null) runCatching { c.startService(Intent(c, LinkService::class.java)) }; current?.sendState() }
        private var current: LinkService? = null
    }

    init { current = this }
}
