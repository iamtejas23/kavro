package app.kavro

import androidx.compose.animation.animateColorAsState
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.FilterQuality
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.painter.BitmapPainter
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.imageResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

// Black, white, one grey and one action colour. Everything else is pixel art.
val Ink = Color(0xFF000000)
val Raised = Color(0xFF141414)
val Line = Color(0xFF242424)
val Cream = Color(0xFFFFFFFF)
val Muted = Color(0xFFA3A3A3)
val Green = Color(0xFF0CCE6B)
val Pink = Color(0xFFFF9E92)

@OptIn(ExperimentalTextApi::class)
private val Figtree = FontFamily(listOf(400, 600, 800).map {
    Font(R.font.figtree, FontWeight(it), variationSettings = FontVariation.Settings(FontVariation.weight(it)))
})

@Composable
fun KavroTheme(content: @Composable () -> Unit) {
    val base = TextStyle(fontFamily = Figtree, color = Cream)
    MaterialTheme(
        colorScheme = darkColorScheme(primary = Green, onPrimary = Ink, background = Ink, surface = Ink, onBackground = Cream, onSurface = Cream),
        typography = Typography(bodyLarge = base.copy(fontSize = 16.sp, lineHeight = 23.sp), labelLarge = base.copy(fontSize = 16.sp, fontWeight = FontWeight.SemiBold)),
    ) { Surface(color = Ink, contentColor = Cream, content = content) }
}

@Composable
fun Headline(s: String, m: Modifier = Modifier) = Text(s, m, fontFamily = Figtree, fontWeight = FontWeight.ExtraBold, fontSize = 32.sp, lineHeight = 36.sp, letterSpacing = (-0.6).sp)

@Composable
fun Heading(s: String, m: Modifier = Modifier) = Text(s, m, fontWeight = FontWeight.SemiBold, fontSize = 17.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)

@Composable
fun Note(s: String, m: Modifier = Modifier, lines: Int = Int.MAX_VALUE) = Text(s, m, color = Muted, fontSize = 15.sp, lineHeight = 21.sp, maxLines = lines, overflow = TextOverflow.Ellipsis)

/** Nearest-neighbour scaling keeps every pixel square. */
@Composable
fun Cat(mood: Int, size: Dp, m: Modifier = Modifier) =
    Image(BitmapPainter(ImageBitmap.imageResource(mood), filterQuality = FilterQuality.None), null, m.size(size))

@Composable
fun Rule() = Box(Modifier.fillMaxWidth().height(1.dp).background(Line))

/** One thing to do, as a plain line of text. */
@Composable
fun Action(title: String, sub: String, icon: ImageVector, enabled: Boolean = true, onClick: () -> Unit) = Row(
    Modifier.fillMaxWidth().clickable(enabled, role = Role.Button, onClick = onClick).padding(horizontal = 24.dp, vertical = 14.dp),
    verticalAlignment = Alignment.CenterVertically,
) {
    Column(Modifier.weight(1f).padding(end = 16.dp)) {
        Text(title, color = if (enabled) Cream else Muted, fontWeight = FontWeight.SemiBold, fontSize = 17.sp)
        Note(sub)
    }
    Icon(icon, null, Modifier.size(22.dp), Muted)
}

@Composable
fun Pill(text: String, m: Modifier = Modifier, go: Boolean = false, icon: ImageVector? = null, danger: Boolean = false, enabled: Boolean = true, label: String? = null, onClick: () -> Unit) {
    val bg = animateColorAsState(if (!enabled) Line.copy(alpha = .6f) else if (go) Green else Line, label = "pill")
    val fg = if (!enabled) Muted else if (go) Ink else if (danger) Pink else Cream
    Row(
        m.clip(CircleShape).background(bg.value).clickable(enabled, role = Role.Button, onClick = onClick).semantics { label?.let { contentDescription = it } }.heightIn(min = 48.dp).padding(horizontal = 20.dp, vertical = 12.dp),
        Arrangement.Center, Alignment.CenterVertically,
    ) {
        if (icon != null) { Icon(icon, null, Modifier.size(20.dp), fg); Spacer(Modifier.width(9.dp)) }
        Text(text, color = fg, fontWeight = FontWeight.SemiBold, fontSize = 16.sp, maxLines = 1)
    }
}

@Composable
fun RoundIcon(icon: ImageVector, label: String, tint: Color = Cream, onClick: () -> Unit) =
    IconButton(onClick) { Icon(icon, label, tint = tint) }
