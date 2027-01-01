package app.kavro

import android.Manifest
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Computer
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.google.zxing.BarcodeFormat
import com.journeyapps.barcodescanner.BarcodeView
import com.journeyapps.barcodescanner.DefaultDecoderFactory
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext

@Composable
fun PairScreen() {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    val finder = remember { Finder(c) }
    val found by finder.found.collectAsState()
    var busy by remember { mutableStateOf<String?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var code by remember { mutableStateOf<Pair<String, CompletableDeferred<Boolean>>?>(null) }
    var confirmed by remember { mutableStateOf(false) }
    var camera by remember { mutableStateOf(Access.has(c, Manifest.permission.CAMERA)) }
    val askCamera = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { camera = it }
    val lan = remember { Lan(c) }
    DisposableEffect(Unit) { lan.start(); finder.start(); onDispose { finder.stop(); lan.stop() } }

    fun pair(target: Computer) {
        if (busy != null) return
        busy = target.name; error = null; confirmed = false
        scope.launch {
            val r = withContext(Dispatchers.IO) {
                runCatching {
                    Link.pair(Hub.store, target) { digits ->
                        val answer = CompletableDeferred<Boolean>()
                        code = digits to answer
                        runBlocking { answer.await() }
                    }
                }
            }
            code = null; busy = null
            r.onSuccess { Hub.paired() }.onFailure {
                error = if (it is Denied) "Not paired. Open Pair a phone in Kavro on your computer and try again."
                else "Couldn't reach ${target.name}. Check that both are on the same Wi-Fi and Kavro is open there."
            }
        }
    }

    code?.let { (digits, answer) ->
        BackHandler { answer.complete(false) }
        Column(Modifier.fillMaxSize().padding(24.dp), Arrangement.Center, Alignment.CenterHorizontally) {
            Cat(if (confirmed) R.drawable.cat_happy else R.drawable.cat_awake, 128.dp)
            Spacer(Modifier.height(20.dp))
            Heading(if (confirmed) "Now confirm on your computer" else "Does your computer show this code?")
            Text("${digits.take(3)} ${digits.drop(3)}", Modifier.padding(vertical = 12.dp), Teal, 56.sp, fontWeight = FontWeight.ExtraBold, letterSpacing = 3.sp, lineHeight = 64.sp)
            if (!confirmed) Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Pill("No") { answer.complete(false) }
                Pill("Yes, pair", go = true) { confirmed = true; answer.complete(true) }
            }
        }
        return
    }

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp), Arrangement.spacedBy(14.dp)) {
        Row(Modifier.padding(start = 4.dp, top = 28.dp), verticalAlignment = Alignment.Bottom) {
            Column(Modifier.weight(1f).padding(bottom = 20.dp), Arrangement.spacedBy(6.dp)) {
                Headline("Meet your computer")
                Note("Open Kavro there and choose Pair.")
            }
            Cat(R.drawable.cat_awake, 128.dp, Modifier.offset(y = 14.dp))
        }
        Box(Modifier.fillMaxWidth().aspectRatio(1.15f).clip(RoundedCornerShape(26.dp)).background(Raised), Alignment.Center) {
            if (camera && busy == null) Scanner { text -> Computer.fromQr(text)?.let(::pair) ?: run { error = "That isn't a Kavro code." } }
            else if (busy != null) Column(horizontalAlignment = Alignment.CenterHorizontally) {
                CircularProgressIndicator(color = Green); Spacer(Modifier.height(16.dp)); Note("Pairing with $busy")
            } else Column(Modifier.padding(28.dp), Arrangement.spacedBy(16.dp), Alignment.CenterHorizontally) {
                Text("Scan the code on your computer screen", textAlign = TextAlign.Center)
                Pill("Use camera", go = true) { askCamera.launch(Manifest.permission.CAMERA) }
            }
        }
        error?.let { Text(it, Modifier.padding(horizontal = 4.dp), Pink) }
        Card(pad = 8.dp) {
            found.forEach { pc ->
                Row(
                    Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).clickable(busy == null) { pair(pc.copy(fp = null)) }.padding(12.dp, 14.dp),
                    Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
                ) {
                    Icon(Icons.Rounded.Computer, null, tint = Teal)
                    Column { Heading(pc.name); Note("On this Wi-Fi", lines = 1) }
                }
            }
            if (found.isEmpty()) Note("Looking for computers on this Wi-Fi", Modifier.padding(12.dp, 14.dp))
            var address by remember { mutableStateOf("") }
            val go = { if (address.isNotBlank()) address.trim().let { a -> pair(Computer(a, listOf(a.substringBefore(":")), a.substringAfter(":", "").toIntOrNull() ?: PORT, null)) } }
            OutlinedTextField(
                address, { address = it }, Modifier.fillMaxWidth().padding(4.dp), placeholder = { Text("Or type its IP address", color = Muted) }, singleLine = true,
                shape = RoundedCornerShape(18.dp), keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Go), keyboardActions = KeyboardActions(onGo = { go() }),
                colors = OutlinedTextFieldDefaults.colors(unfocusedBorderColor = Line, focusedBorderColor = Green, cursorColor = Green),
                trailingIcon = { if (address.isNotBlank()) TextButton({ go() }) { Text("Pair", color = Green, fontWeight = FontWeight.SemiBold) } },
            )
        }
        Spacer(Modifier.height(24.dp))
    }
}

@Composable
private fun Scanner(onCode: (String) -> Unit) {
    val latest by rememberUpdatedState(onCode)
    var view by remember { mutableStateOf<BarcodeView?>(null) }
    AndroidView({ ctx ->
        BarcodeView(ctx).apply {
            decoderFactory = DefaultDecoderFactory(listOf(BarcodeFormat.QR_CODE))
            previewScalingStrategy = com.journeyapps.barcodescanner.camera.CenterCropStrategy()
            var last = ""
            decodeContinuous { r -> if (r.text != last) { last = r.text; latest(r.text) } }
            resume(); view = this
        }
    }, Modifier.fillMaxSize())
    val owner = androidx.lifecycle.compose.LocalLifecycleOwner.current
    DisposableEffect(owner, view) {
        val o = androidx.lifecycle.LifecycleEventObserver { _, e ->
            if (e == androidx.lifecycle.Lifecycle.Event.ON_RESUME) view?.resume()
            if (e == androidx.lifecycle.Lifecycle.Event.ON_PAUSE) view?.pause()
        }
        owner.lifecycle.addObserver(o)
        onDispose { owner.lifecycle.removeObserver(o); view?.pause() }
    }
}
