package app.kavro

import android.Manifest.permission.*
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.ContentUris
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.provider.ContactsContract
import android.provider.MediaStore
import android.provider.Telephony
import android.telephony.SmsManager
import android.util.Base64
import android.util.Size
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream

object Access {
    val SMS = arrayOf(READ_SMS, SEND_SMS, RECEIVE_SMS, READ_CONTACTS)
    val PHOTOS = when {
        Build.VERSION.SDK_INT >= 34 -> arrayOf(READ_MEDIA_IMAGES, READ_MEDIA_VISUAL_USER_SELECTED)
        Build.VERSION.SDK_INT >= 33 -> arrayOf(READ_MEDIA_IMAGES)
        else -> arrayOf(READ_EXTERNAL_STORAGE)
    }

    fun has(c: Context, p: String) = ContextCompat.checkSelfPermission(c, p) == PERMISSION_GRANTED

    /** What Android permits is one thing; what the user wants shared is another. Both must say yes. */
    fun sms(c: Context) = Hub.store.shares("sms") && smsGranted(c)
    fun photos(c: Context) = Hub.store.shares("photos") && photosGranted(c)
    fun notifications(c: Context) = Hub.store.shares("notifications") && listenerGranted(c)

    fun smsGranted(c: Context) = has(c, READ_SMS) && has(c, SEND_SMS)
    fun photosGranted(c: Context) = PHOTOS.any { has(c, it) }
    fun listenerGranted(c: Context) = c.packageName in NotificationManagerCompat.getEnabledListenerPackages(c)
    fun awake(c: Context) = c.getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(c.packageName)
}

object Sms {
    private val names = HashMap<String, String>()

    fun name(c: Context, addr: String): String = names.getOrPut(addr) {
        if (!Access.has(c, READ_CONTACTS) || addr.isBlank()) return addr
        runCatching {
            c.contentResolver.query(Uri.withAppendedPath(ContactsContract.PhoneLookup.CONTENT_FILTER_URI, Uri.encode(addr)),
                arrayOf(ContactsContract.PhoneLookup.DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) it.getString(0) else null }
        }.getOrNull() ?: addr
    }

    fun threads(c: Context): JSONObject {
        val threads = LinkedHashMap<Long, JSONObject>()
        c.contentResolver.query(Telephony.Sms.CONTENT_URI, arrayOf("thread_id", "address", "body", "date", "read", "type"),
            "type != ${Telephony.Sms.MESSAGE_TYPE_DRAFT}", null, "date DESC")?.use {
            var scanned = 0
            while (it.moveToNext() && threads.size < 100 && scanned++ < 5000) {
                val id = it.getLong(0)
                val t = threads.getOrPut(id) {
                    val addr = it.getString(1) ?: ""
                    JSONObject().put("id", id).put("addr", addr).put("name", name(c, addr).ifBlank { "Unknown" })
                        .put("snippet", (it.getString(2) ?: "").take(160)).put("date", it.getLong(3)).put("unread", 0)
                }
                if (it.getInt(4) == 0 && it.getInt(5) == Telephony.Sms.MESSAGE_TYPE_INBOX) t.put("unread", t.getInt("unread") + 1)
            }
        }
        return json("sms_threads", "threads" to JSONArray(threads.values))
    }

    fun messages(c: Context, thread: Long, addr: String): JSONObject {
        val id = if (thread != 0L) thread else Telephony.Threads.getOrCreateThreadId(c, addr)
        val list = ArrayList<JSONObject>()
        c.contentResolver.query(Telephony.Sms.CONTENT_URI, arrayOf("body", "date", "type"), "thread_id = ?", arrayOf("$id"), "date DESC")?.use {
            while (it.moveToNext() && list.size < 200)
                list += JSONObject().put("body", it.getString(0) ?: "").put("date", it.getLong(1)).put("me", it.getInt(2) != Telephony.Sms.MESSAGE_TYPE_INBOX)
        }
        return json("sms_msgs", "thread" to id, "addr" to addr, "msgs" to JSONArray(list.reversed()))
    }

    fun send(c: Context, addr: String, body: String) {
        fun fail(why: String) = Hub.send("sms_result", "ok" to false, "why" to why)
        if (!Access.sms(c)) return fail("Allow messages in Kavro on your phone.")
        runCatching {
            @Suppress("DEPRECATION")
            val sms = if (Build.VERSION.SDK_INT >= 31) c.getSystemService(SmsManager::class.java) else SmsManager.getDefault()
            val parts = sms.divideMessage(body)
            val action = "app.kavro.SENT.${System.nanoTime()}"
            val done = object : BroadcastReceiver() {
                var left = parts.size
                var bad = false
                override fun onReceive(x: Context, i: Intent) {
                    if (resultCode != android.app.Activity.RESULT_OK) bad = true
                    if (--left > 0) return
                    c.unregisterReceiver(this)
                    if (bad) fail("Check your phone's signal.") else Hub.send("sms_result", "ok" to true)
                }
            }
            ContextCompat.registerReceiver(c, done, IntentFilter(action), ContextCompat.RECEIVER_NOT_EXPORTED)
            val pi = parts.indices.map { PendingIntent.getBroadcast(c, it, Intent(action).setPackage(c.packageName), PendingIntent.FLAG_IMMUTABLE) }
            sms.sendMultipartTextMessage(addr, null, parts, ArrayList(pi), null)
        }.onFailure { fail("This phone can't send texts.") }
    }
}

class SmsReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        val parts = Telephony.Sms.Intents.getMessagesFromIntent(i)?.filterNotNull() ?: return
        val addr = parts.firstOrNull()?.displayOriginatingAddress ?: return
        if (!Access.sms(c)) return
        val pending = goAsync()
        // The SMS app writes the message to the shared store a moment after this broadcast.
        Thread {
            Thread.sleep(700)
            Hub.send("sms_new", "addr" to addr, "name" to Sms.name(c, addr), "body" to parts.joinToString("") { it.displayMessageBody ?: "" })
            pending.finish()
        }.start()
    }
}

object Photos {
    fun uri(id: Long): Uri = ContentUris.withAppendedId(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, id)

    fun list(c: Context): JSONObject {
        val items = JSONArray()
        c.contentResolver.query(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, arrayOf("_id", "_display_name", "date_added"), null, null, "date_added DESC")?.use {
            while (it.moveToNext() && items.length() < 32) {
                val id = it.getLong(0)
                val b = runCatching { c.contentResolver.loadThumbnail(uri(id), Size(240, 240), null) }.getOrNull() ?: continue
                items.put(JSONObject().put("id", id).put("name", it.getString(1)).put("date", it.getLong(2) * 1000).put("thumb", b.base64(Bitmap.CompressFormat.JPEG, 72)))
            }
        }
        return json("photos", "items" to items)
    }
}

fun Bitmap.base64(f: Bitmap.CompressFormat, q: Int): String =
    Base64.encodeToString(ByteArrayOutputStream().also { compress(f, q, it) }.toByteArray(), Base64.NO_WRAP)

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) { if (Hub.store.computer != null) Hub.start() }
}
