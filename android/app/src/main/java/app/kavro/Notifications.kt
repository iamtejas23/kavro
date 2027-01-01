package app.kavro

import android.app.Notification
import android.app.RemoteInput
import android.content.ComponentName
import android.content.Intent
import android.graphics.Bitmap
import android.media.MediaMetadata
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.os.Bundle
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import androidx.core.graphics.drawable.toBitmap
import org.json.JSONObject

/** Mirrors notifications and media playback. Android starts it once the user grants notification access. */
class Notifications : NotificationListenerService() {
    private val icons = HashMap<String, String?>()
    private var controller: MediaController? = null
    private var lastMedia = ""

    private val playback = object : MediaController.Callback() {
        override fun onPlaybackStateChanged(s: PlaybackState?) = sendMedia(false)
        override fun onMetadataChanged(m: MediaMetadata?) = sendMedia(false)
        override fun onSessionDestroyed() = follow(emptyList())
    }
    private val sessions = MediaSessionManager.OnActiveSessionsChangedListener { follow(it ?: emptyList()) }

    override fun onListenerConnected() {
        instance = this
        runCatching {
            val m = getSystemService(MediaSessionManager::class.java)
            val me = ComponentName(this, Notifications::class.java)
            m.addOnActiveSessionsChangedListener(sessions, me)
            follow(m.getActiveSessions(me))
        }
        LinkService.refresh(this)
        sendAll()
    }

    override fun onListenerDisconnected() {
        instance = null
        runCatching { getSystemService(MediaSessionManager::class.java).removeOnActiveSessionsChangedListener(sessions) }
        LinkService.refresh(this)
    }

    /** The user changed their mind about sharing: fill the computer's list, or empty it. */
    fun sharingChanged() {
        if (Access.notifications(this)) return sendAll()
        runCatching { activeNotifications.forEach { Hub.send("notif_gone", "key" to it.key) } }
        lastMedia = ""
        Hub.send("pmedia", "title" to null)
    }

    fun sendAll() {
        runCatching { activeNotifications.sortedBy { it.postTime }.forEach { send(it, old = true) } }
        sendMedia(true)
    }

    override fun onNotificationPosted(s: StatusBarNotification) = send(s, old = false)
    override fun onNotificationRemoved(s: StatusBarNotification) = Hub.send("notif_gone", "key" to s.key)

    private fun send(s: StatusBarNotification, old: Boolean) {
        if (!Access.notifications(this)) return
        val n = s.notification
        val call = n.category == Notification.CATEGORY_CALL
        if (s.packageName == packageName || n.flags and Notification.FLAG_GROUP_SUMMARY != 0 || (s.isOngoing && !call)) return
        val x = n.extras
        val title = x.getCharSequence(Notification.EXTRA_TITLE)?.toString().orEmpty()
        val text = (x.getCharSequence(Notification.EXTRA_BIG_TEXT) ?: x.getCharSequence(Notification.EXTRA_TEXT))?.toString().orEmpty()
        if (title.isBlank() && text.isBlank()) return
        val app = runCatching { packageManager.getApplicationLabel(packageManager.getApplicationInfo(s.packageName, 0)).toString() }.getOrDefault(s.packageName)
        val icon = icons.getOrPut(s.packageName) {
            runCatching { packageManager.getApplicationIcon(s.packageName).toBitmap(72, 72).base64(Bitmap.CompressFormat.PNG, 100) }.getOrNull()
        }
        // Updates that don't alert on the phone shouldn't alert on the computer either
        val silent = old || n.flags and Notification.FLAG_ONLY_ALERT_ONCE != 0 && seen.contains(s.key)
        seen.add(s.key)
        Hub.send("notif", "key" to s.key, "app" to app, "title" to title, "text" to text.take(1000), "when" to s.postTime,
            "icon" to icon, "reply" to (replyAction(n) != null), "old" to silent, "call" to call)
    }

    private val seen = HashSet<String>()
    private fun replyAction(n: Notification) = n.actions?.firstOrNull { a -> a.remoteInputs?.any { it.allowFreeFormInput } == true }

    fun dismiss(key: String) = cancelNotification(key)

    fun reply(key: String, text: String) {
        val a = activeNotifications.firstOrNull { it.key == key }?.notification?.let(::replyAction) ?: return
        val fill = Intent()
        RemoteInput.addResultsToIntent(a.remoteInputs, fill, Bundle().apply { a.remoteInputs.forEach { putCharSequence(it.resultKey, text) } })
        a.actionIntent.send(this, 0, fill)
    }

    private fun follow(all: List<MediaController>) {
        controller?.unregisterCallback(playback)
        controller = all.firstOrNull { it.playbackState?.state == PlaybackState.STATE_PLAYING } ?: all.firstOrNull()
        controller?.registerCallback(playback)
        sendMedia(false)
    }

    private fun sendMedia(force: Boolean) {
        if (!Access.notifications(this)) return
        val meta = controller?.metadata
        val m: JSONObject = json("pmedia", "title" to meta?.getString(MediaMetadata.METADATA_KEY_TITLE),
            "artist" to (meta?.getString(MediaMetadata.METADATA_KEY_ARTIST) ?: ""), "playing" to (controller?.playbackState?.state == PlaybackState.STATE_PLAYING))
        if (force || m.toString() != lastMedia) { lastMedia = m.toString(); Hub.send(m) }
    }

    fun media(cmd: String) {
        val c = controller ?: return
        when (cmd) {
            "toggle" -> if (c.playbackState?.state == PlaybackState.STATE_PLAYING) c.transportControls.pause() else c.transportControls.play()
            "next" -> c.transportControls.skipToNext()
            "prev" -> c.transportControls.skipToPrevious()
        }
    }

    companion object { @Volatile var instance: Notifications? = null }
}
