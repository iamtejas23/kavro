#!/usr/bin/env python3
"""Turns raw screenshots into README images: frame.py STILLS_DIR FILM.mkv PHONE_DIR"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from PIL import Image, ImageDraw  # noqa: E402
from art import OUT, big, city  # noqa: E402

stills, film, phones = map(Path, sys.argv[1:])


def rounded(im, r):
    mask = Image.new("L", (im.width * 2, im.height * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), r * 2, fill=255)
    out = im.convert("RGBA")
    out.putalpha(mask.resize(im.size, Image.LANCZOS))
    return out


def phone(path, w):
    im = Image.open(path).convert("RGB")
    im = im.resize((w, im.height * w // im.width), Image.LANCZOS)
    body = Image.new("RGB", (im.width + 20, im.height + 20), "#2c2c30")
    body.paste(rounded(im, 38), (10, 10), rounded(im, 38))
    return rounded(body, 48)


def plate(names, hour, seed, out):
    shots = [phone(phones / f"{n}.png", 400) for n in names]
    w, h = 1800, shots[0].height + 130
    im = big(city(w // 6 + 1, h // 6 + 1, hour, seed, .4), 6).crop((0, 0, w, h)).convert("RGBA")
    gap = (w - sum(s.width for s in shots)) // (len(shots) + 1)
    x = gap
    for s in shots:
        im.alpha_composite(s, (x, 65))
        x += s.width + gap
    im = rounded(im, 36)
    im.quantize(255, method=Image.Quantize.FASTOCTREE, dither=0).save(OUT / out, optimize=True)


def panel(name, box=(270, 0, 930, 620)):
    im = Image.open(stills / f"{name}.png").convert("RGB").crop([v * 2 for v in box])
    im = im.resize((im.width * 3 // 4, im.height * 3 // 4), Image.LANCZOS)
    rounded(im, 22).save(OUT / f"panel-{name}.png", optimize=True)


for n in ("clipboard", "messages", "chat", "notifications", "photos", "settings"):
    panel(n)
for n in ("notch", "says"):
    panel(n, (330, 0, 870, 130))
plate(["3-home", "5-trackpad", "7-bottom"], "dusk", 21, "phone.png")
plate(["1-pair", "2-code", "4-clip"], "dawn", 8, "pairing.png")
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", film, "-vf",
                "crop=800:640:200:0,fps=20,split[a][b];[a]palettegen=max_colors=160[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
                OUT / "kavro.gif"], check=True)
