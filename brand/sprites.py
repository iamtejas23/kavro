#!/usr/bin/env python3
"""Draws the Kavro cat as a true 32x32 sprite and writes every icon both apps use."""
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
LINUX = ROOT / "linux/kavro/assets"
RES = ROOT / "android/app/src/main/res"
PAL = {".": (0, 0, 0, 0), "#": (12, 13, 23, 255), "g": (74, 75, 92, 255), "w": (255, 249, 241, 255),
       "s": (226, 215, 205, 255), "p": (255, 158, 146, 255), "t": (15, 224, 208, 255)}
GREEN = (12, 206, 107, 255)

# Left half only; mirrored. "f" is face fur, coloured by patch() below.
HALF = """
................
......###.......
.....##g##......
.....#ggg##.....
.....#gppg##....
....##gpppg##...
....#gppppgg####
....#gpppp#fffff
....#gppp##fffff
....#gpp##ffffff
....#g##ffffffff
....###fffffffff
....##ffffffffff
....#fffffffffff
...##fffffffffff
...#ffffffffffff
...#ffffffffffff
...#ffffffffffff
.#####ffffffffff
...#ffffffffffff
.#####ffffffffff
...##fffffffffff
....##ffffffffff
....####ffffffff
...##gg####sssss
...#gttgg#######
...#ggttttg####t
...##gggttt###tt
....#########tt#
...##ggggg##gtt#
..##gggggg#gg#tt
..#ggggggg#ggg#t
""".strip().split("\n")
PATCH_FROM = {7: 16, 8: 16, 9: 16, 10: 16, 11: 17, 12: 18, 13: 18, 14: 19, 15: 24, 16: 26}
EYES = {
    "awake": ["######", "#tt#w#", "#tt#t#", "#tttt#", "f####f"],
    "asleep": ["ffffff", "ffffff", "#ffff#", "f####f", "ffffff"],
    "happy": ["ffffff", "f####f", "#ffff#", "ffffff", "ffffff"],
}


def grid(mood):
    g = [list(r + r[::-1]) for r in HALF]
    for dy, row in enumerate(EYES[mood]):
        for dx, c in enumerate(row):
            if c != "f":
                g[14 + dy][7 + dx] = g[14 + dy][24 - dx] = c
    for y, xs in {19: (14, 15, 16, 17), 20: (15, 16), 21: (12, 15, 16, 19), 22: (13, 14, 17, 18)}.items():
        for x in xs:
            g[y][x] = "#"
    for y in range(32):
        for x in range(32):
            if g[y][x] == "f":
                dark = x >= PATCH_FROM.get(y, 99) or (y in (7, 8) and x < 14)
                g[y][x] = "g" if dark else "w"
    return g


def sprite(mood):
    im = Image.new("RGBA", (32, 32))
    im.putdata([PAL[c] for row in grid(mood) for c in row])
    return im


def up(im, n):
    return im.resize((im.width * n, im.height * n), Image.NEAREST)


def tile(size, bg=GREEN, radius=0.0):
    """App icon: cat standing on the bottom edge of the green square, as in the logo."""
    from PIL import ImageDraw
    n = max(1, size // 32)
    base = Image.new("RGBA", (size, size), bg)
    cat = up(sprite("awake"), n)
    base.alpha_composite(cat, ((size - cat.width) // 2, size - cat.height))
    if radius:
        big = Image.new("L", (size * 4, size * 4))
        ImageDraw.Draw(big).rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), radius * size * 4, fill=255)
        base.putalpha(big.resize((size, size), Image.LANCZOS))
    return base


def main():
    for m in EYES:
        im = up(sprite(m), 8)
        up(sprite(m), 6).save(LINUX / f"cat-{m}.png")
        im.save(RES / "drawable-nodpi" / f"cat_{m}.png")
    tile(576, radius=0.2).resize((512, 512), Image.LANCZOS).save(LINUX / "kavro.png")
    tile(576, radius=0.2).resize((512, 512), Image.LANCZOS).save(ROOT / "brand/icon.png")
    # Tray: head only, legible at 22 px
    head = sprite("awake").crop((1, 0, 31, 24))
    tray = Image.new("RGBA", (30, 30)); tray.alpha_composite(head, (0, 4)); up(tray, 4).save(LINUX / "tray.png")
    dim = sprite("asleep").crop((1, 0, 31, 24))
    tray = Image.new("RGBA", (30, 30)); tray.alpha_composite(dim, (0, 4)); up(tray, 4).save(LINUX / "tray-away.png")
    # Adaptive icon foreground: 108dp canvas at 4x, cat inside the 66dp safe zone
    fg = Image.new("RGBA", (432, 432))
    cat = up(sprite("awake"), 9)
    fg.alpha_composite(cat, ((432 - 288) // 2, 84))
    # extend shoulders to the bottom edge so launcher masks never show a gap
    last = cat.crop((0, 279, 288, 280)).resize((288, 432 - 84 - 288), Image.NEAREST)
    fg.alpha_composite(last, (72, 372))
    fg.save(RES / "drawable-nodpi/ic_launcher_fg.png")
    # Status bar icon: white silhouette with cut-out eyes
    g = grid("awake"); st = Image.new("RGBA", (24, 24))
    for y in range(24):
        for x in range(24):
            sx, sy = x + 4, y + 1
            on = g[sy][sx] != "." and not (14 <= sy <= 18 and g[sy][sx] in "#tw" and (7 <= sx <= 12 or 19 <= sx <= 24))
            st.putpixel((x, y), (255, 255, 255, 255 if on else 0))
    up(st, 4).save(RES / "drawable-nodpi/ic_stat.png")


if __name__ == "__main__":
    main()
