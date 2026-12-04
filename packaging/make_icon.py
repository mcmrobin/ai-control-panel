#!/usr/bin/env python3
"""Render the app icon (PNG, several sizes) into packaging/icons/.

Design: a rounded tile with a blue→mauve gradient (the app's Catppuccin
palette), a white processor chip ("runs on your own hardware") and a
four-point spark in its centre ("AI"). Drawn at 4x and downsampled for
smooth edges. Needs python3-pil.
"""
import math
import os

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "icons")
SIZES = [16, 24, 32, 48, 64, 128, 256, 512]
S = 2048  # working canvas

TOP_LEFT = (0x5B, 0x8D, 0xF6)      # blue
BOTTOM_RIGHT = (0xA8, 0x6E, 0xF0)  # mauve
INK = (0x1E, 0x1E, 0x2E)           # app background colour
WHITE = (255, 255, 255)


def gradient(size):
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2 * (size - 1))
            px[x, y] = tuple(round(a + (b - a) * t) for a, b in zip(TOP_LEFT, BOTTOM_RIGHT))
    return img


def spark(cx, cy, r, waist):
    """Four-point star: sharp tips on the axes, concave (astroid) sides.

    `waist` puffs the middle out a little so the star isn't spindly.
    """
    pts = []
    for i in range(256):
        t = 2 * math.pi * i / 256
        ct, st = math.cos(t), math.sin(t)
        x = r * math.copysign(abs(ct) ** 3, ct) + waist * ct
        y = r * math.copysign(abs(st) ** 3, st) + waist * st
        pts.append((cx + x, cy + y))
    return pts


def render():
    margin = int(S * 0.06)
    tile = int(S - 2 * margin)
    radius = int(tile * 0.23)

    # Soft drop shadow under the tile
    shadow = Image.new("L", (S, S), 0)
    ImageDraw.Draw(shadow).rounded_rectangle(
        (margin, margin + S * 0.02, margin + tile, margin + tile + S * 0.02), radius, fill=110)
    shadow = shadow.filter(ImageFilter.GaussianBlur(S * 0.02))
    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    canvas.paste(Image.new("RGBA", (S, S), (17, 17, 27, 255)), (0, 0), shadow)

    # Gradient tile
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((margin, margin, margin + tile, margin + tile), radius, fill=255)
    grad = gradient(256).resize((S, S), Image.BICUBIC).convert("RGBA")
    canvas.paste(grad, (0, 0), mask)

    # Subtle top highlight
    hl = Image.new("L", (S, S), 0)
    ImageDraw.Draw(hl).ellipse((-S * 0.3, -S * 0.75, S * 1.3, S * 0.42), fill=40)
    hl = Image.composite(hl, Image.new("L", (S, S), 0), mask)
    canvas.paste(Image.new("RGBA", (S, S), WHITE + (255,)), (0, 0), hl)

    d = ImageDraw.Draw(canvas)
    c = S / 2

    # Chip body
    body = S * 0.25
    stroke = int(S * 0.045)
    pin_len = S * 0.075
    pin_w = S * 0.04
    for i in (-1, 0, 1):
        off = i * S * 0.13
        for (x0, y0, x1, y1) in (
            (c + off - pin_w / 2, c - body - pin_len, c + off + pin_w / 2, c - body),   # top
            (c + off - pin_w / 2, c + body, c + off + pin_w / 2, c + body + pin_len),   # bottom
            (c - body - pin_len, c + off - pin_w / 2, c - body, c + off + pin_w / 2),   # left
            (c + body, c + off - pin_w / 2, c + body + pin_len, c + off + pin_w / 2),   # right
        ):
            d.rounded_rectangle((x0, y0, x1, y1), pin_w / 2, fill=WHITE)
    d.rounded_rectangle((c - body, c - body, c + body, c + body), S * 0.06, fill=INK,
                        outline=WHITE, width=stroke)

    # Spark in the middle of the chip
    d.polygon(spark(c, c, S * 0.17, S * 0.03), fill=WHITE)
    # small companion spark, top-right of the tile
    d.polygon(spark(c + S * 0.3, c - S * 0.3, S * 0.07, S * 0.012), fill=WHITE)

    os.makedirs(OUT, exist_ok=True)
    for size in SIZES:
        canvas.resize((size, size), Image.LANCZOS).save(os.path.join(OUT, f"ai-control-panel-{size}.png"))


if __name__ == "__main__":
    render()
    print("icons written to", OUT)
