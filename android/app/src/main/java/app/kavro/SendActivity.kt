package app.kavro

import android.app.Activity
import android.app.PendingIntent
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.service.quicksettings.TileService
import android.widget.Toast

/** Invisible. Takes shares and selected text, or reads the clipboard the instant it has focus (Android's rule for clipboard access). */
class SendActivity : Activity() {
    private var clipboard = false

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        when (intent.action) {
            Intent.ACTION_SEND, Intent.ACTION_SEND_MULTIPLE, Intent.ACTION_PROCESS_TEXT -> { share(); end() }
            else -> clipboard = true
        }
    }

    override fun onWindowFocusChanged(focus: Boolean) {
        super.onWindowFocusChanged(focus)
        if (focus && clipboard) { clipboard = false; Hub.sendClipboard(this); end() }
    }

    @Suppress("DEPRECATION")
    private fun share() {
        val files = (if (intent.action == Intent.ACTION_SEND_MULTIPLE) intent.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM)
            else listOfNotNull(intent.getParcelableExtra<Uri>(Intent.EXTRA_STREAM))).orEmpty()
        val text = (intent.getCharSequenceExtra(Intent.EXTRA_PROCESS_TEXT) ?: intent.getCharSequenceExtra(Intent.EXTRA_TEXT))?.toString()
        when {
            Hub.link == null -> Hub.notice("Your computer is away")
            files.isNotEmpty() -> { files.forEach { Hub.sendFile(it, context = this) }; if (files.size > 1) Hub.notice("Sending ${files.size} files") else Hub.notice("Sending") }
            !text.isNullOrBlank() -> { Hub.send("clip", "text" to text); Hub.notice("Copied to ${Hub.ui.value.computer}") }
        }
    }

    private fun end() {
        Hub.notices.value?.let { Toast.makeText(applicationContext, it, Toast.LENGTH_SHORT).show() }
        Hub.notices.value = null
        finish()
    }
}

class ClipTile : TileService() {
    override fun onClick() {
        val i = Intent(this, SendActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (Build.VERSION.SDK_INT >= 34) startActivityAndCollapse(PendingIntent.getActivity(this, 4, i, PendingIntent.FLAG_IMMUTABLE))
        else @Suppress("DEPRECATION") startActivityAndCollapse(i)
    }

    override fun onStartListening() {
        qsTile?.apply { state = if (Hub.ui.value.online) android.service.quicksettings.Tile.STATE_ACTIVE else android.service.quicksettings.Tile.STATE_INACTIVE; updateTile() }
    }
}
