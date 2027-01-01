package app.kavro

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.unit.dp

private val Far = Color(0xFF131313)
private val Near = Color(0xFF212121)
private val Dark = Color(0xFF343434)
private val Lit = Color(0xFFFFCF70)
private val Star = Color(0xFF6A6A6A)
private const val ROOF = 13 // cells from the ground to the roof the cat sits on
private val BAYER = intArrayOf(0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)

/** The cat on a roof at night. Windows light up while the computer is connected. One cell is one pixel of the cat. */
@Composable
fun Rooftops(mood: Int, lit: Boolean) = Box(Modifier.fillMaxWidth().height(204.dp)) {
    Canvas(Modifier.fillMaxSize()) { city(lit) }
    Cat(mood, 128.dp, Modifier.align(Alignment.BottomEnd).offset(x = (-28).dp, y = -(ROOF * 4).dp))
}

private fun noise(n: Int) = ((n * 1103515245L + 12345L) xor (n * 2654435761L)).let { ((it shr 9) and 0xFFFF).toInt() }

private fun DrawScope.city(lit: Boolean) {
    val px = 4.dp.toPx()
    val cols = (size.width / px).toInt() + 1
    val rows = (size.height / px).toInt()
    fun cell(x: Int, y: Int, c: Color, w: Int = 1, h: Int = 1) = drawRect(c, Offset(x * px, y * px), Size(w * px, h * px))

    for (i in 0 until 16) cell(noise(i * 7 + 3) % cols, noise(i * 13 + 5) % (rows / 2), Star)
    val catRoof = cols - 44
    for ((layer, color) in listOf(Far, Near).withIndex()) {
        var x = 0
        var n = 40 * layer
        while (x < cols) {
            val last = layer == 1 && x >= catRoof
            var w = if (last) cols - x else 9 + noise(n + 1) % 8
            if (layer == 1 && !last && x + w > catRoof - 6) w = catRoof - x // the cat's building starts on a clean edge
            val h = if (last) ROOF else if (layer == 0) 24 + noise(n + 2) % 12 else 13 + noise(n + 2) % 14
            val top = rows - h
            for (y in top until rows) {
                val left = rows - y // the last rows thin out, so the city melts into the black below
                for (cx in x until minOf(x + w, cols)) if (left > 6 || BAYER[(y % 4) * 4 + cx % 4] < left * 16 / 7) cell(cx, y, color)
            }
            if (layer == 1) for (wy in top + 3 until rows - 5 step 4) for (wx in x + 2 until x + w - 3 step 5)
                if (noise(wx * 31 + wy) % 5 < 3) cell(wx, wy, if (lit) Lit else Dark, 2, 2)
            x += w
            n++
        }
    }
}
