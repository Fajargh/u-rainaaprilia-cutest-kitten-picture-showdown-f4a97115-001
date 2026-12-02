#!/usr/bin/env python3
"""Cutest Kitten Picture Showdown -- procedural kitten in a teacup.

Draws one 1024x1024 PNG of a tiny orange kitten curled in a teacup on a
sunlit windowsill, using only Pillow. No network, no downloaded assets:
every pixel is drawn by this program.

Fully deterministic: all strokes come from a fixed-seed RNG, so two runs
produce byte-identical output.
"""
import math
import os
import random
from PIL import Image, ImageDraw, ImageFont

W = H = 1024
OUT = os.environ.get("OUTPUT_PATH", "/output/entry.png")
RNG = random.Random(20261202)

# ---------------------------------------------------------------- palette
CREAM_TOP = (255, 238, 205)
CREAM_BOT = (255, 214, 168)
SKY_TOP = (178, 218, 242)
SKY_BOT = (255, 228, 180)
SUN = (255, 210, 105)
SUN_CORE = (255, 232, 150)
FRAME = (122, 82, 52)
FRAME_LIGHT = (150, 104, 66)
SILL = (178, 126, 80)
SILL_DARK = (140, 94, 58)
CUP = (252, 246, 232)
CUP_SHADE = (232, 216, 196)
FLOWER = (146, 178, 214)
FUR = (244, 166, 96)
FUR_DARK = (216, 128, 58)
FUR_LIGHT = (255, 205, 150)
BELLY = (255, 230, 198)
PINK = (255, 172, 182)
NOSE = (232, 118, 128)
EYE_IRIS = (198, 128, 38)
BROWN = (96, 62, 40)


def lerp(a, b, t):
    """Linear interpolation between two RGB colours."""
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vgrad(size, top, bottom):
    """A vertical gradient image of the given size."""
    img = Image.new("RGB", size)
    px = img.load()
    h = size[1]
    for y in range(h):
        c = lerp(top, bottom, y / max(h - 1, 1))
        for x in range(size[0]):
            px[x, y] = c
    return img


def paste_rounded(base, layer, box, radius):
    """Paste `layer` onto `base` clipped to a rounded rectangle."""
    mask = Image.new("L", layer.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, layer.size[0] - 1, layer.size[1] - 1], radius=radius, fill=255
    )
    base.paste(layer, box, mask)


def soft_disc(overlay, cx, cy, r, colour, alpha):
    """A soft translucent disc (used for glows and shadows)."""
    d = ImageDraw.Draw(overlay)
    steps = 24
    for i in range(steps, 0, -1):
        rr = r * i / steps
        a = int(alpha * (1 - i / steps) * 0.35)
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=colour + (a,))


def draw_window(img):
    """The sunlit window behind the scene."""
    d = ImageDraw.Draw(img)
    # sky inside a rounded window frame
    sky = vgrad((844, 580), SKY_TOP, SKY_BOT)
    paste_rounded(img, sky, (90, 60), 26)
    d = ImageDraw.Draw(img)
    # sun with a soft halo
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    soft_disc(glow, 700, 210, 150, SUN, 130)
    img.paste(Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB"),
              (0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([650, 160, 750, 260], fill=SUN_CORE)
    d.ellipse([668, 178, 732, 242], fill=(255, 244, 190))
    # sun rays
    for k in range(12):
        ang = math.radians(k * 30 + 8)
        x1 = 700 + 62 * math.cos(ang)
        y1 = 210 + 62 * math.sin(ang)
        x2 = 700 + 96 * math.cos(ang)
        y2 = 210 + 96 * math.sin(ang)
        d.line([x1, y1, x2, y2], fill=(255, 222, 140), width=7)
    # two soft clouds
    for cx, cy, s in [(250, 190, 1.0), (420, 140, 0.7)]:
        for ox, oy, r in [(-52, 8, 34), (0, -12, 44), (52, 10, 32)]:
            d.ellipse([cx + ox - r * s, cy + oy - r * s * 0.7,
                       cx + ox + r * s, cy + oy + r * s * 0.7],
                      fill=(255, 255, 255))
    # window frame: outer border, mullions, sill shadow
    d.rounded_rectangle([90, 60, 934, 640], radius=26,
                        outline=FRAME, width=18)
    d.line([512, 60, 512, 640], fill=FRAME, width=14)
    d.line([90, 350, 934, 350], fill=FRAME, width=14)
    d.rounded_rectangle([104, 74, 920, 626], radius=18,
                        outline=FRAME_LIGHT, width=4)
    # a tiny bird on the far sill of the window, for charm
    d.ellipse([830, 300, 862, 322], fill=(90, 110, 140))
    d.ellipse([852, 296, 868, 312], fill=(90, 110, 140))
    d.polygon([(866, 302), (878, 306), (866, 310)], fill=(240, 170, 60))
    d.line([838, 322, 856, 322], fill=(90, 110, 140), width=3)


def draw_sill(img):
    """The wooden windowsill the teacup sits on."""
    d = ImageDraw.Draw(img)
    d.rectangle([40, 640, 984, 716], fill=SILL)
    d.rectangle([40, 640, 984, 652], fill=(198, 148, 100))
    d.rectangle([40, 706, 984, 716], fill=SILL_DARK)
    # wood grain
    for y in (668, 684, 698):
        wobble = [(x, y + int(3 * math.sin(x / 90.0 + y))) for x in range(40, 985, 12)]
        d.line(wobble, fill=SILL_DARK, width=2)
    # soft shadow where the cup will sit
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    soft_disc(sh, 512, 880, 260, (120, 70, 40), 90)
    img.paste(Image.alpha_composite(img.convert("RGBA"), sh).convert("RGB"),
              (0, 0))


def draw_cup(img):
    """The teacup and saucer (drawn first; the kitten sits inside)."""
    d = ImageDraw.Draw(img)
    # saucer
    d.ellipse([330, 830, 694, 906], fill=CUP)
    d.ellipse([352, 838, 672, 892], outline=CUP_SHADE, width=4)
    # cup body: tapered sides, rounded bottom
    d.polygon([(372, 700), (652, 700), (622, 850), (402, 850)], fill=CUP)
    d.ellipse([372, 690, 652, 730], fill=(255, 252, 244))
    d.ellipse([372, 690, 652, 730], outline=CUP_SHADE, width=4)
    d.ellipse([392, 830, 632, 872], fill=CUP_SHADE)
    # handle on the right
    d.arc([620, 720, 730, 830], start=270, end=90, fill=CUP, width=26)
    d.arc([620, 720, 730, 830], start=270, end=90, fill=CUP_SHADE, width=4)
    # little blue flowers around the cup
    for cx in (430, 512, 594):
        for k in range(5):
            ang = math.radians(k * 72 - 90)
            px = cx + 11 * math.cos(ang)
            py = 780 + 11 * math.sin(ang)
            d.ellipse([px - 7, py - 7, px + 7, py + 7], fill=FLOWER)
        d.ellipse([cx - 5, 775, cx + 5, 785], fill=(255, 205, 90))
    # steam curls rising from the cup
    for x0 in (452, 512, 572):
        pts = []
        for t in range(0, 61):
            yy = 690 - t * 1.6
            xx = x0 + 14 * math.sin(t / 9.0 + x0)
            pts.append((xx, yy))
        d.line(pts, fill=(255, 255, 255), width=6)


def draw_kitten(img):
    """The kitten itself, curled in the cup with big pleading eyes."""
    d = ImageDraw.Draw(img)
    # --- ears (behind the head) ---
    # left ear
    d.polygon([(398, 500), (360, 380), (478, 440)], fill=FUR)
    d.polygon([(404, 486), (378, 404), (458, 448)], fill=PINK)
    # right ear
    d.polygon([(626, 500), (664, 380), (546, 440)], fill=FUR)
    d.polygon([(620, 486), (646, 404), (566, 448)], fill=PINK)
    # ear tufts
    for ex, ey, dx in [(368, 392, -1), (656, 392, 1)]:
        for k in range(4):
            d.line([ex + dx * k * 6, ey, ex + dx * (k * 6 + 4), ey - 16],
                   fill=FUR_DARK, width=3)

    # --- head: a big round face peeking over the cup rim ---
    d.ellipse([362, 420, 662, 700], fill=FUR)
    # cheek fluff: little scallops along the lower face
    for cx in range(380, 645, 22):
        yy = 660 + int(14 * math.sin((cx - 380) / 265.0 * math.pi))
        d.ellipse([cx - 14, yy - 10, cx + 14, yy + 16], fill=FUR)
    # forehead stripes
    for sx, sy, ex, ey in [(470, 438, 462, 478), (512, 430, 512, 474),
                           (554, 438, 562, 478), (436, 462, 452, 494),
                           (588, 462, 572, 494)]:
        d.line([sx, sy, ex, ey], fill=FUR_DARK, width=9)
    # fur texture: short strokes fanning over the head
    for _ in range(260):
        ang = RNG.uniform(0, 2 * math.pi)
        rr = RNG.uniform(60, 138)
        cx = 512 + rr * math.cos(ang) * 1.0
        cy = 565 + rr * math.sin(ang) * 0.92
        if (cx - 512) ** 2 / 150 ** 2 + (cy - 565) ** 2 / 140 ** 2 > 1:
            continue
        ln = RNG.uniform(6, 14)
        col = RNG.choice([FUR_DARK, FUR_LIGHT, FUR])
        d.line([cx, cy, cx + ln * math.cos(ang + 1.57),
                cy + ln * math.sin(ang + 1.57)], fill=col, width=2)

    # --- big round eyes: the whole point of the picture ---
    for ex in (452, 572):
        d.ellipse([ex - 46, 514, ex + 46, 606], fill=(255, 255, 255))
        d.ellipse([ex - 34, 526, ex + 34, 594], fill=EYE_IRIS)
        d.ellipse([ex - 16, 540, ex + 16, 580], fill=(40, 24, 12))
        d.ellipse([ex - 22, 530, ex - 2, 550], fill=(255, 255, 255))
        d.ellipse([ex + 10, 566, ex + 20, 576], fill=(255, 255, 255))
        # upper lash line
        d.arc([ex - 46, 514, ex + 46, 606], start=200, end=340,
              fill=(60, 35, 20), width=5)
    # tiny worried eyebrows (extra melt factor)
    d.arc([420, 496, 484, 528], start=200, end=340, fill=FUR_DARK, width=5)
    d.arc([540, 496, 604, 528], start=200, end=340, fill=FUR_DARK, width=5)

    # --- nose, mouth, whiskers ---
    d.polygon([(498, 632), (526, 632), (512, 650)], fill=NOSE)
    d.arc([488, 648, 512, 676], start=0, end=180, fill=(120, 70, 50), width=4)
    d.arc([512, 648, 536, 676], start=0, end=180, fill=(120, 70, 50), width=4)
    for wy in (640, 656, 672):
        d.line([380, wy, 470, wy - 8], fill=(255, 255, 255), width=3)
        d.line([644, wy, 554, wy - 8], fill=(255, 255, 255), width=3)
    # blush
    d.ellipse([392, 620, 436, 648], fill=(255, 150, 150))
    d.ellipse([588, 620, 632, 648], fill=(255, 150, 150))

    # --- paws draped over the cup rim ---
    for px in (430, 594):
        d.ellipse([px - 34, 676, px + 34, 730], fill=FUR)
        d.ellipse([px - 34, 676, px + 34, 706], fill=BELLY)
        for toe in (-14, 0, 14):
            d.line([px + toe, 706, px + toe, 724], fill=FUR_DARK, width=3)
    # --- tail curling over the right rim ---
    d.arc([600, 640, 760, 800], start=300, end=120, fill=FUR, width=34)
    d.arc([600, 640, 760, 800], start=300, end=120, fill=FUR_DARK, width=6)
    d.ellipse([700, 748, 752, 792], fill=FUR)
    # tail tip
    d.ellipse([712, 756, 744, 786], fill=BELLY)
    # --- a soft warm glow on the kitten's sunny side ---
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    soft_disc(glow, 640, 520, 170, SUN, 60)
    img.paste(Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB"),
              (0, 0))


def draw_caption(img):
    """One short line of text, low and out of the kitten's way."""
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=46)
    except TypeError:
        font = ImageFont.load_default()
    text = "hello, sunshine"
    bbox = d.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    x = (W - tw) // 2
    d.text((x + 2, 940), text, font=font, fill=(255, 255, 255))
    d.text((x, 938), text, font=font, fill=BROWN)


def vignette(img):
    """A very light warm vignette so the picture feels finished."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    d.ellipse([-260, -260, W + 260, H + 260], outline=(120, 70, 30, 46), width=180)
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def main():
    img = vgrad((W, H), CREAM_TOP, CREAM_BOT)
    draw_window(img)
    draw_sill(img)
    draw_cup(img)
    draw_kitten(img)
    draw_caption(img)
    img = vignette(img)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    img.save(OUT, format="PNG")
    print("wrote", OUT, img.size, os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main()
