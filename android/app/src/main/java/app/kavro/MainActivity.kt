package app.kavro

import android.annotation.SuppressLint
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay

class MainActivity : ComponentActivity() {
    private val resumed = mutableIntStateOf(0)

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        enableEdgeToEdge(SystemBarStyle.dark(0), SystemBarStyle.dark(0))
        setContent { KavroTheme { Root(resumed.intValue) } }
    }

    override fun onResume() {
        super.onResume()
        resumed.intValue++ // permissions may have changed in system settings
        if (Hub.store.computer != null) { Hub.start(); LinkService.refresh(this) }
    }
}

@Composable
private fun Root(tick: Int) {
    val ui by Hub.ui.collectAsState()
    val notice by Hub.notices.collectAsState()
    val bar = remember { SnackbarHostState() }
    var trackpad by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(notice) {
        notice?.let { Hub.notices.value = null; bar.currentSnackbarData?.dismiss(); bar.showSnackbar(it, duration = SnackbarDuration.Short) }
    }
    Box(Modifier.fillMaxSize().safeDrawingPadding()) {
        val screen = if (ui.computer == null) "pair" else if (trackpad && ui.online) "trackpad" else "home"
        AnimatedContent(screen, transitionSpec = { fadeIn(tween(200)) togetherWith fadeOut(tween(120)) }, label = "screen") {
            when (it) {
                "pair" -> PairScreen()
                "trackpad" -> { BackHandler { trackpad = false }; TrackpadScreen(ui.computer ?: "") { trackpad = false } }
                else -> Home(ui, tick) { trackpad = true }
            }
        }
        SnackbarHost(bar, Modifier.align(Alignment.BottomCenter)) { d ->
            Text(d.visuals.message, Modifier.padding(20.dp).clip(RoundedCornerShape(22.dp)).background(Cream).padding(20.dp, 13.dp), Ink, fontWeight = FontWeight.SemiBold)
        }
    }
}

@Composable
private fun Home(ui: UiState, tick: Int, onTrackpad: () -> Unit) {
    val c = LocalContext.current
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { it.forEach { u -> Hub.sendFile(u) } }
    var happy by remember { mutableStateOf(false) }
    LaunchedEffect(happy) { if (happy) { delay(2500); happy = false } }

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        Rooftops(if (happy) R.drawable.cat_happy else if (ui.online) R.drawable.cat_awake else R.drawable.cat_asleep, ui.online)
        Column(Modifier.padding(24.dp, 8.dp, 24.dp, 20.dp)) {
            Headline(ui.computer ?: "")
            Note(if (ui.online) "Connected" else "Away. Looking on this Wi-Fi.", Modifier.padding(top = 4.dp, bottom = 24.dp))
            Pill("Send clipboard", Modifier.fillMaxWidth(), go = true, enabled = ui.online) { happy = Hub.sendClipboard(c) }
            Spacer(Modifier.height(10.dp))
            Pill("Send files", Modifier.fillMaxWidth(), enabled = ui.online) { pick.launch(arrayOf("*/*")) }
            ui.transfer?.let { (name, part) ->
                Note(name, Modifier.padding(top = 16.dp), lines = 1)
                LinearProgressIndicator({ part }, Modifier.fillMaxWidth().padding(top = 8.dp), color = Green, trackColor = Line, drawStopIndicator = {})
            }
        }
        AnimatedVisibility(ui.media != null) {
            val m = ui.media ?: return@AnimatedVisibility
            Column {
                Rule()
                Row(Modifier.padding(start = 24.dp, end = 12.dp, top = 8.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) { Heading(m.title); Note(m.artist.ifBlank { "Playing on ${ui.computer}" }, lines = 1) }
                    RoundIcon(Icons.Rounded.SkipPrevious, "Previous") { Hub.send("cmedia", "cmd" to "prev") }
                    RoundIcon(if (m.playing) Icons.Rounded.Pause else Icons.Rounded.PlayArrow, "Play or pause") { Hub.send("cmedia", "cmd" to "toggle") }
                    RoundIcon(Icons.Rounded.SkipNext, "Next") { Hub.send("cmedia", "cmd" to "next") }
                }
            }
        }
        Rule()
        Action("Trackpad", "Move the pointer and type", Icons.Rounded.Mouse, ui.online, onTrackpad)
        Rule()
        Action("Find", "Play a sound on ${ui.computer}", Icons.Rounded.NotificationsActive, ui.online) { Hub.send("ring", "on" to true); Hub.notice("Playing a sound on ${ui.computer}") }
        Rule()
        Action("Lock", "Lock the screen of ${ui.computer}", Icons.Rounded.Lock, ui.online) { Hub.send("lock"); Hub.notice("Locked ${ui.computer}") }
        ui.clip?.let {
            Rule()
            Column(Modifier.padding(24.dp, 14.dp)) { Note("Ready to paste"); Text(it, maxLines = 3, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis) }
        }
        Title("What ${ui.computer} can see")
        Permissions(tick)
        Title("Copy from any app")
        Note("Select text and choose Send to computer, or add the Send clipboard tile to Quick Settings. Android doesn't let apps read the clipboard on their own.", Modifier.padding(horizontal = 24.dp))
        var sure by remember { mutableStateOf(false) }
        LaunchedEffect(sure) { if (sure) { delay(4000); sure = false } }
        TextButton({ if (sure) Hub.unpair() else sure = true }, Modifier.padding(start = 12.dp, top = 28.dp, bottom = 32.dp)) {
            Text(if (sure) "Tap again to unpair" else "Unpair ${ui.computer}", color = Pink, fontWeight = FontWeight.SemiBold)
        }
    }
}

@Composable
private fun Title(s: String) = Heading(s, Modifier.padding(start = 24.dp, end = 24.dp, top = 36.dp, bottom = 10.dp))

@SuppressLint("BatteryLife") // a local-network link cannot use push messages instead
@Composable
private fun Permissions(tick: Int) {
    val c = LocalContext.current
    var n by remember { mutableIntStateOf(0) }
    val appInfo = { c.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:${c.packageName}"))) }
    var asked by rememberSaveable { mutableStateOf(emptyList<String>()) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { r ->
        n++; LinkService.refresh(c)
        // Android stops showing the dialog after two refusals; app info is then the only way.
        val denied = r.filterValues { !it }.keys.toList()
        if (denied.isNotEmpty() && denied.any { it in asked } && r.values.none { it }) appInfo()
        asked = asked + denied
    }
    LaunchedEffect(Unit) { if (Build.VERSION.SDK_INT >= 33 && !Access.has(c, android.Manifest.permission.POST_NOTIFICATIONS)) ask.launch(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS)) }
    val state = remember(tick, n) { listOf(Access.notifications(c), Access.sms(c), Access.photos(c), Access.awake(c)) }
    fun share(what: String, on: Boolean) {
        Hub.store.share(what, on); n++
        LinkService.refresh(c)
        if (what == "notifications") Notifications.instance?.sharingChanged()
    }
    Column {
        PermissionRow("Notifications", "See and answer them", state[0], { share("notifications", false) }) {
            share("notifications", true)
            if (!Access.listenerGranted(c)) c.startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
        }
        PermissionRow("Messages", "Read and send texts", state[1], { share("sms", false) }) {
            share("sms", true)
            if (!Access.smsGranted(c)) ask.launch(Access.SMS)
        }
        PermissionRow("Photos", "Browse recent photos", state[2], { share("photos", false) }) {
            share("photos", true)
            if (!Access.photosGranted(c)) ask.launch(Access.PHOTOS)
        }
        // Only Android can change this one, so both buttons open its own screen.
        PermissionRow("Stay connected", "Even while your phone sleeps", state[3], { c.startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)) }) {
            c.startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:${c.packageName}")))
        }
        if (Build.VERSION.SDK_INT >= 33 && !(Access.listenerGranted(c) && Access.smsGranted(c))) Column(Modifier.padding(24.dp, 14.dp, 24.dp, 0.dp)) {
            Note("Android says restricted setting? Open app info, tap the three dots, then Allow restricted settings.")
            TextButton(appInfo, contentPadding = PaddingValues(0.dp)) { Text("Open app info", color = Cream, fontWeight = FontWeight.SemiBold) }
        }
    }
}

@Composable
private fun PermissionRow(title: String, sub: String, on: Boolean, onDisallow: () -> Unit, onAllow: () -> Unit) = Column {
    Rule()
    Row(Modifier.fillMaxWidth().padding(24.dp, 12.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f).padding(end = 16.dp)) { Heading(title); Note(sub) }
        if (on) Pill("Disallow", danger = true, label = "Disallow $title", onClick = onDisallow)
        else Pill("Allow", label = "Allow $title", onClick = onAllow)
    }
}
