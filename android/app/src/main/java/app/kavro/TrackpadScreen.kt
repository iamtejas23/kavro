package app.kavro

import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.automirrored.rounded.ArrowForward
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChange
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp

private fun input(k: String, vararg kv: Pair<String, Any?>) = Hub.send("input", "k" to k, *kv)

@Composable
fun TrackpadScreen(computer: String, onClose: () -> Unit) {
    val view = LocalView.current
    DisposableEffect(Unit) { view.keepScreenOn = true; onDispose { view.keepScreenOn = false } }
    Column(Modifier.fillMaxSize().padding(16.dp, 8.dp, 16.dp, 16.dp), Arrangement.spacedBy(12.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            RoundIcon(Icons.Rounded.Close, "Close trackpad", onClick = onClose)
            Heading(computer, Modifier.weight(1f).padding(start = 4.dp))
            TextButton({ input("key", "s" to "esc") }) { Text("Esc", color = Muted) }
            RoundIcon(Icons.AutoMirrored.Rounded.ArrowBack, "Left arrow", Muted) { input("key", "s" to "left") }
            RoundIcon(Icons.AutoMirrored.Rounded.ArrowForward, "Right arrow", Muted) { input("key", "s" to "right") }
        }
        Box(
            Modifier.fillMaxWidth().weight(1f).clip(RoundedCornerShape(30.dp)).background(Raised)
                .semantics { contentDescription = "Trackpad" }.pointerInput(Unit) { trackpad(density) },
            Alignment.Center,
        ) {
            Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Note("Tap to click"); Note("Two fingers scroll or right-click")
            }
        }
        Row(Modifier.height(64.dp), Arrangement.spacedBy(12.dp)) {
            MouseButton("Left button", 1, Modifier.weight(1f)); MouseButton("Right button", 3, Modifier.weight(1f))
        }
        LiveKeyboard()
    }
}

private suspend fun androidx.compose.ui.input.pointer.PointerInputScope.trackpad(density: Float) = awaitEachGesture {
    val start = awaitFirstDown(requireUnconsumed = false).uptimeMillis
    var fingers = 1
    var travelled = 0f
    var scroll = 0f
    var end = start
    while (true) {
        val e = awaitPointerEvent()
        val down = e.changes.filter { it.pressed }
        end = e.changes.maxOf { it.uptimeMillis }
        if (down.isEmpty()) break
        fingers = maxOf(fingers, down.size)
        val d = down.fold(Offset.Zero) { a, p -> a + p.positionChange() } / (down.size * density)
        travelled += d.getDistance()
        if (travelled > 6) {
            if (fingers == 1) {
                val boost = 1.4f + (d.getDistance() / 6f).coerceAtMost(2.4f) // slow is precise, fast crosses the screen
                if (d != Offset.Zero) input("move", "x" to (d.x * boost).toDouble(), "y" to (d.y * boost).toDouble())
            } else if (down.size >= 2) {
                scroll -= d.y
                val n = (scroll / 14).toInt()
                if (n != 0) { scroll -= n * 14; input("scroll", "n" to n) }
            }
        }
        e.changes.forEach { it.consume() }
    }
    if (travelled <= 6 && end - start < 300) input("click", "b" to if (fingers == 1) 1 else 3)
}

@Composable
private fun MouseButton(label: String, b: Int, m: Modifier) {
    var held by remember { mutableStateOf(false) }
    Box(m.fillMaxHeight().clip(RoundedCornerShape(22.dp)).background(if (held) Green else Raised).semantics { contentDescription = label }
        .pointerInput(b) { detectTapGestures(onPress = { held = true; input("down", "b" to b); tryAwaitRelease(); input("up", "b" to b); held = false }) })
}

/** Sends each edit as it happens, including corrections the phone's keyboard makes. */
@Composable
private fun LiveKeyboard() {
    var text by remember { mutableStateOf("") }
    OutlinedTextField(
        text,
        { new ->
            val same = text.commonPrefixWith(new).let { if (it.isNotEmpty() && it.last().isHighSurrogate()) it.dropLast(1) else it }
            val gone = text.substring(same.length)
            repeat(gone.codePointCount(0, gone.length)) { input("key", "s" to "backspace") }
            if (new.length > same.length) input("text", "s" to new.substring(same.length))
            text = new
        },
        Modifier.fillMaxWidth(), placeholder = { Text("Type on your computer", color = Muted) }, singleLine = true, shape = RoundedCornerShape(22.dp),
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
        keyboardActions = KeyboardActions(onSend = { input("key", "s" to "enter"); text = "" }),
        colors = OutlinedTextFieldDefaults.colors(unfocusedBorderColor = Line, focusedBorderColor = Green, cursorColor = Green),
    )
}
