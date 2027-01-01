#!/usr/bin/env python3
"""Pixel art for the README: a city at different hours, feature icons and the banner.
art.py wallpaper OUT W H   |   art.py readme"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/images"
BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5]
# sky from top to horizon, then building layers from far to near, then the windows
HOURS = {
    "night": (["#000000", "#000000", "#06070d"], ["#131313", "#212121"], "#ffcf70"),
    "dawn": (["#7fb4d9", "#b9d3de", "#f6dcc4", "#ffc9a3"], ["#c9b2b4", "#94899c", "#5d5b76"], "#ffe7ad"),
    "day": (["#58b7e8", "#86cdee", "#b9e3f2", "#e4f4f1"], ["#b4d3dc", "#82adbd", "#4f7f95"], "#e9fbff"),
    "dusk": (["#2b2a5c", "#6a4480", "#c9657f", "#ffa873"], ["#8a4a72", "#54345f", "#2a2044"], "#ffd57e"),
}


def noise(n):
    return (((n * 1103515245 + 12345) ^ (n * 2654435761)) >> 9) & 0xFFFF


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def city(w, h, hour="dusk", seed=0, tall=.42):
    """One pixel is one cell; scale up with NEAREST."""
    sky, layers, glow = HOURS[hour]
    im = Image.new("RGB", (w, h))
    px = im.load()
    sky = [rgb(c) for c in sky]
    for y in range(h):
        at = min(len(sky) - 1.001, y / (h * .8) * (len(sky) - 1))
        i, part = int(at), at % 1
        for x in range(w):
            px[x, y] = sky[i + (part * 16 > BAYER[(y % 4) * 4 + x % 4] + .5)]
    if hour == "night":
        for i in range(w * h // 260):
            px[noise(seed + i * 7 + 3) % w, noise(seed + i * 13 + 5) % max(1, h // 2)] = (106, 106, 106)
    else:
        r, cx, cy = max(4, h // 11), int(w * (.2 + noise(seed + 9) % 50 / 100)), int(h * .3)
        for y in range(-r, r + 1):
            for x in range(-r, r + 1):
                if x * x + y * y <= r * r + 1 and 0 <= cx + x < w and 0 <= cy + y < h:
                    px[cx + x, cy + y] = (255, 246, 220)
    for n, color in enumerate(layers):
        near = n == len(layers) - 1
        depth = 1 - n / len(layers) * .55
        x, k, c = 0, seed * 31 + n * 97, rgb(color)
        while x < w:
            bw = 7 + noise(k + 1) % 9
            top = h - int(h * tall * depth * (.55 + noise(k + 2) % 100 / 180))
            for cx in range(x, min(w, x + bw)):
                for y in range(top, h):
                    px[cx, y] = c
            if near:
                for wy in range(top + 2, h - 1, 4):
                    for wx in range(x + 2, min(w, x + bw) - 2, 4):
                        if noise(wx * 31 + wy + seed) % 5 < 2:
                            for q in range(4):
                                px[min(w - 1, wx + q % 2), min(h - 1, wy + q // 2)] = rgb(glow)
            x += bw
            k += 3
    return im


def big(im, k):
    return im.resize((im.width * k, im.height * k), Image.NEAREST)


# "#" is white, "g" is green
ICONS = {
    "clipboard": """
....gggg....
.####gg####.
.#...gg...#.
.#........#.
.#.######.#.
.#........#.
.#.######.#.
.#........#.
.#.####...#.
.#........#.
.##########.
............""",
    "messages": """
............
.##########.
.#........#.
.#........#.
.#.g.gg.g.#.
.#.g.gg.g.#.
.#........#.
.#........#.
.####.#####.
....#.#.....
....##......
............""",
    "notifications": """
.....##.....
....####....
...#....#...
..#......#..
..#......#..
..#......#..
..#......#..
.#........#.
############
............
....gggg....
.....gg.....""",
    "photos": """
............
############
#..........#
#..gg......#
#..gg...#..#
#......###.#
#..#..######
#.##########
############
............
............
............""",
    "files": """
.....gg.....
....gggg....
...gggggg...
.....gg.....
.....gg.....
.....gg.....
#....gg....#
#....gg....#
#..........#
#..........#
############
............""",
    "trackpad": """
..#.........
..##........
..###.......
..####......
..#####.....
..######....
..#######...
..#####.....
..##.##.....
..#...##..g.
......##.ggg
..........g.""",
    "media": """
............
.##.....gg..
.####...gg..
.######.gg..
.#########..
.#########..
.######.gg..
.####...gg..
.##.....gg..
............
.gggggg.....
.###########""",
    "find": """
....####....
..##....##..
.#..gggg..#.
.#.g....g.#.
#..g.##.g..#
#..g.##.g..#
.#.g....g.#.
.#..gggg..#.
..##....##..
....####....
............
............""",
    "lock": """
....####....
...#....#...
...#....#...
...#....#...
.##########.
.#........#.
.#...gg...#.
.#...gg...#.
.#...gg...#.
.#........#.
.##########.
............""",
}


# Only used in the privacy diagram
STEPS = {
    "qr": """
####.##.####
#..#.#..#..#
#..#..#.#..#
####.#..####
......#.....
#.gg.gg.#.##
.#.g..g..#..
.....#.#..#.
####..gg.#.#
#..#.g.g.##.
#..#..#.g..#
####.#..##.#""",
    "shield": """
.....##.....
..###..###..
.#........#.
.#......g.#.
.#.....gg.#.
.#.g..gg..#.
.#.gggg...#.
..#.gg...#..
..#......#..
...#....#...
....#..#....
.....##.....""",
    "ticket": """
............
############
#..........#
#....gg....#
##..ggg...##
.#...gg...#.
.#...gg...#.
##...gg...##
#...gggg...#
#..........#
############
............""",
    "switch": """
............
............
.##########.
#......gggg#
#......gggg#
#......gggg#
.##########.
............
............
............
............
............""",
    "key": """
............
..####......
.#....#.....
#......#....
#..gg..#####
#..gg......#
#......##.##
.#....#.#.#.
..####..###.
............
............
............""",
    "noserver": """
....###.....
..##...##...
.#.......#..
#.........##
#..g...g...#
#...g.g....#
#....g.....#
.##.g.g.###.
...g...g....
............
............
............""",
}


def icon(art):
    rows = art.strip("\n").split("\n")
    im = Image.new("RGBA", (18, 18), (0, 0, 0, 255))
    for x, y in ((0, 0), (1, 0), (0, 1)):
        for cx in (x, 17 - x):
            for cy in (y, 17 - y):
                im.putpixel((cx, cy), (0, 0, 0, 0))
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c != ".":
                im.putpixel((x + 3, y + 3), (255, 255, 255, 255) if c == "#" else (12, 206, 107, 255))
    return big(im, 8)


def font(size, weight):
    f = ImageFont.truetype(str(ROOT / "linux/kavro/assets/Figtree.ttf"), size)
    f.set_variation_by_axes([weight])
    return f


def banner():
    im = big(city(320, 110, "night", 4, .5), 8)
    d = ImageDraw.Draw(im)
    cat = Image.open(ROOT / "android/app/src/main/res/drawable-nodpi/cat_awake.png").convert("RGBA").resize((512, 512), Image.NEAREST)
    roof = im.height - 120
    d.rectangle((im.width - 760, roof, im.width, im.height), fill="#212121")
    px, glow = im.load(), rgb("#ffcf70")  # drop windows that the cat's roof cuts through
    for x in range(im.width - 776, im.width):
        for y in range(roof - 16 if x >= im.width - 760 else roof - 32, roof if x >= im.width - 760 else im.height):
            if px[x, y] == glow:
                px[x, y] = rgb("#212121")
    for i in range(7):
        if i % 3 != 1:
            d.rectangle((im.width - 700 + i * 96, roof + 48, im.width - 684 + i * 96, roof + 63), fill="#ffcf70")
    im.paste(cat, (im.width - 640, roof - 512), cat)
    d.text((140, 130), "Kavro", "white", font(220, 800))
    d.text((152, 400), "Your phone, in your Linux top bar.", "#c9c9c9", font(66, 500))
    return im


def device(w, h, screen, foot=0):
    """A laptop or phone drawn in cells, with the cat on its screen."""
    im = Image.new("RGBA", (w + foot * 2, h + (4 if foot else 0)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((foot, 0, foot + w - 1, h - 1), fill="#8d8d94")
    for x in (foot, foot + w - 1):
        for y in (0, h - 1):
            im.putpixel((x, y), (0, 0, 0, 0))
    d.rectangle((foot + 1, 1, foot + w - 2, h - 2), fill="#34343a")
    im.paste(screen.resize((w - 4, h - 4), Image.NEAREST), (foot + 2, 2))
    if foot:
        d.rectangle((0, h, im.width - 1, h + 1), fill="#a9a9b0")
        d.rectangle((2, h + 2, im.width - 3, h + 3), fill="#5b5b62")
        d.rectangle((im.width // 2 - 4, h, im.width // 2 + 3, h), fill="#34343a")
    return im


def privacy():
    """How pairing works, as a picture."""
    im = Image.new("RGB", (1800, 1290), "black")
    d = ImageDraw.Draw(im)
    k = 9
    cat = Image.open(ROOT / "android/app/src/main/res/drawable-nodpi/cat_awake.png").convert("RGBA").resize((32, 32), Image.NEAREST)
    for kind, w, h, foot, cx, name in (("dusk", 44, 30, 4, 305, "Your computer"), ("night", 25, 46, 0, 1560, "Your phone")):
        scene = city(w - 4, h - 4, kind, 3 if foot else 6, .5)
        if foot:  # the notch, as on the real thing
            ImageDraw.Draw(scene).rectangle((0, 0, w, 1), fill="black")
            ImageDraw.Draw(scene).rectangle((w // 2 - 8, 2, w // 2 + 3, 3), fill="black")
            scene.putpixel((w // 2 + 1, 2), (12, 206, 107))
        dev = big(device(w, h, scene, foot), k)
        x, y = cx - dev.width // 2, 560 - dev.height // 2
        im.paste(dev, (x, y), dev)
        size = 192 if foot else 128
        face = cat.resize((size, size), Image.NEAREST)
        im.paste(face, (cx - size // 2, y + (h - 2) * k - size), face)
        d.text((cx, 830), name, "white", font(40, 700), anchor="mm")

    steps = [("qr", 1, "Shows a code", "Its fingerprint and a one-time secret"), ("shield", -1, "Connects", "Encrypted, and only to that fingerprint"),
             ("ticket", -1, "Sends the secret", "It works once, then never again"), ("key", 1, "Gives a key", "Random, and only for this phone")]
    left, right = 590, 1400
    d.text((90, 92), "Pairing, once", "white", font(60, 800), anchor="lm")
    for i, (art, way, title, sub) in enumerate(steps):
        y = 235 + i * 190
        glyph = icon(STEPS[art]).crop((24, 24, 120, 120))
        im.paste(glyph, (left + 15, y - 48), glyph)
        d.text((left + 160, y - 50), f"{i + 1}", "#0cce6b", font(40, 800), anchor="lm")
        d.text((left + 200, y - 50), title, "white", font(40, 700), anchor="lm")
        d.text((left + 160, y - 2), sub, "#a3a3a3", font(31, 500), anchor="lm")
        x0, x1, ay = left + 160, right, y + 54
        for x in range(x0, x1, 18):
            d.rectangle((x, ay, x + 8, ay + 8), fill="#0cce6b")
        tip = x1 if way > 0 else x0 - 9
        for n in range(3):
            for s in (-1, 1):
                d.rectangle((tip - way * n * 9, ay + s * n * 9, tip - way * n * 9 + 8, ay + s * n * 9 + 8), fill="#0cce6b")

    d.rectangle((90, 985, 1710, 987), fill="#2a2a2a")
    for i, (art, title, sub) in enumerate((("noserver", "No server", "Only your own Wi-Fi"), ("lock", "Encrypted", "TLS, every time"),
                                           ("switch", "You choose", "Disallow any part"))):
        x = 90 + i * 560
        glyph = icon({**ICONS, **STEPS}[art]).crop((24, 24, 120, 120))
        im.paste(glyph, (x, 1078), glyph)
        d.text((x + 130, 1102), title, "white", font(40, 700), anchor="lm")
        d.text((x + 130, 1150), sub, "#a3a3a3", font(31, 500), anchor="lm")
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width - 1, im.height - 1), 36, fill=255)
    im.putalpha(mask)
    return im


if __name__ == "__main__":
    if sys.argv[1] == "wallpaper":
        w, h = int(sys.argv[3]), int(sys.argv[4])
        k = max(1, round(w / 350))
        big(city(w // k + 1, h // k + 1, "dusk", 2, .36), k).crop((0, 0, w, h)).save(sys.argv[2])
    else:
        (OUT / "icons").mkdir(parents=True, exist_ok=True)
        banner().save(OUT / "banner.png", optimize=True)
        privacy().save(OUT / "privacy.png", optimize=True)
        for name, art in ICONS.items():
            icon(art).save(OUT / f"icons/{name}.png", optimize=True)
