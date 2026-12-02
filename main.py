#!/usr/bin/env python3
"""Cutest Kitten Picture Showdown -- procedural kitten in a teacup.

Draws one 1024x1024 PNG of a tiny orange kitten curled in a teacup on a
sunlit windowsill.

Pure Python standard library ONLY (math, os, random, struct, zlib). The
first version of this entry used Pillow and was REJECTED at stage: the
grader runs ``python3 -P -s /bot/main.py`` in a pinned python3.13 image
that is stdlib-only, so ``from PIL import Image`` raised ModuleNotFoundError
and the run exited 1. This rewrite draws every pixel with the small
rasterizer below onto an RGB bytearray and encodes the PNG by hand
(signature, IHDR, zlib-compressed IDAT, IEND), so it runs anywhere a
stock python3 runs. No network, no downloaded assets, no font files:
the caption uses a tiny built-in 5x7 bitmap font.

Fully deterministic: all strokes come from a fixed-seed RNG, so two runs
produce byte-identical output.
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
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
WHITE = (255, 255, 255)


def lerp(a, b, t):
    """Linear interpolation between two RGB colours."""
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---------------------------------------------------------------- canvas
class Canvas:
    """An RGB bytearray plus the few drawing primitives the scene needs."""

    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.buf = bytearray(w * h * 3)

    def _off(self, x, y):
        return (y * self.w + x) * 3

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            o = self._off(x, y)
            self.buf[o:o + 3] = bytes(c)

    def blend(self, x, y, c, a):
        """Alpha-composite colour c (alpha a, 0..255) over pixel (x, y)."""
        if a <= 0 or not (0 <= x < self.w and 0 <= y < self.h):
            return
        if a >= 255:
            self.set(x, y, c)
            return
        o = self._off(x, y)
        b = self.buf
        ia = 255 - a
        b[o] = (c[0] * a + b[o] * ia) // 255
        b[o + 1] = (c[1] * a + b[o + 1] * ia) // 255
        b[o + 2] = (c[2] * a + b[o + 2] * ia) // 255

    def hspan(self, y, x0, x1, c):
        """Fill one horizontal run of row y with colour c."""
        if y < 0 or y >= self.h:
            return
        x0 = max(x0, 0)
        x1 = min(x1, self.w - 1)
        if x1 < x0:
            return
        row = bytes(c) * (x1 - x0 + 1)
        o = (y * self.w + x0) * 3
        self.buf[o:o + len(row)] = row

    def fill_rect(self, x, y, w, h, c):
        for yy in range(y, y + h):
            self.hspan(yy, x, x + w - 1, c)

    def vgrad(self, x0, y0, x1, y1, top, bottom):
        """Fill a rectangle with a vertical gradient."""
        h = y1 - y0
        for y in range(y0, y1 + 1):
            t = (y - y0) / max(h, 1)
            self.hspan(y, x0, x1, lerp(top, bottom, t))

    def ellipse(self, cx, cy, rx, ry, c):
        """Filled ellipse centred on (cx, cy) with radii (rx, ry)."""
        y0 = max(0, int(math.floor(cy - ry)))
        y1 = min(self.h - 1, int(math.ceil(cy + ry)))
        for y in range(y0, y1 + 1):
            dy = (y - cy) / ry
            q = 1.0 - dy * dy
            if q <= 0:
                continue
            dx = rx * math.sqrt(q)
            self.hspan(y, int(math.ceil(cx - dx)), int(math.floor(cx + dx)), c)

    def disc(self, cx, cy, r, c):
        self.ellipse(cx, cy, r, r, c)

    def ellipse_ring(self, cx, cy, rx, ry, c, w, inner):
        """A w-pixel ring around an ellipse: outer ellipse in c, then a
        slightly smaller one in `inner` (the colour underneath)."""
        self.ellipse(cx, cy, rx, ry, c)
        self.ellipse(cx, cy, rx - w, ry - w, inner)

    def poly(self, pts, c):
        """Filled polygon (scanline fill)."""
        ys = [p[1] for p in pts]
        y0 = max(0, int(math.ceil(min(ys))))
        y1 = min(self.h - 1, int(math.floor(max(ys))))
        n = len(pts)
        for y in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                x0, ya = pts[i]
                x1, yb = pts[(i + 1) % n]
                if (ya <= y < yb) or (yb <= y < ya):
                    t = (y - ya) / (yb - ya)
                    xs.append(x0 + t * (x1 - x0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.hspan(y, int(math.ceil(xs[i])),
                           int(math.floor(xs[i + 1])), c)

    def line(self, x0, y0, x1, y1, c, w=1):
        """Thick line, drawn as a chain of small discs."""
        dx = x1 - x0
        dy = y1 - y0
        steps = int(max(abs(dx), abs(dy))) + 1
        r = w / 2.0
        for i in range(steps + 1):
            t = i / steps
            self.disc(int(round(x0 + dx * t)), int(round(y0 + dy * t)), r, c)

    def polyline(self, pts, c, w=1):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0],
                      pts[i + 1][1], c, w)

    def arc(self, cx, cy, rx, ry, start, end, c, w=1):
        """Elliptical arc; angles in degrees, 0 = 3 o'clock, clockwise
        (screen coordinates, y grows downwards) -- the PIL convention."""
        if end <= start:
            end += 360
        pts = []
        a = start
        while a <= end:
            rad = math.radians(a)
            pts.append((cx + rx * math.cos(rad), cy + ry * math.sin(rad)))
            a += 2
        rad = math.radians(end)
        pts.append((cx + rx * math.cos(rad), cy + ry * math.sin(rad)))
        self.polyline(pts, c, w)

    def _rrect_row(self, y, x0, y0, x1, y1, r):
        """Horizontal extent of a rounded rect at row y, or None."""
        if y < y0 + r:
            dy = (y0 + r) - y
            off = r - math.sqrt(max(0.0, r * r - dy * dy))
            return x0 + off, x1 - off
        if y > y1 - r:
            dy = y - (y1 - r)
            off = r - math.sqrt(max(0.0, r * r - dy * dy))
            return x0 + off, x1 - off
        return float(x0), float(x1)

    def rrect(self, x0, y0, x1, y1, r, c):
        """Filled rounded rectangle."""
        for y in range(y0, y1 + 1):
            xa, xb = self._rrect_row(y, x0, y0, x1, y1, r)
            self.hspan(y, int(math.ceil(xa)), int(math.floor(xb)), c)

    def rrect_vgrad(self, x0, y0, x1, y1, r, top, bottom):
        """Rounded rectangle filled with a vertical gradient."""
        h = y1 - y0
        for y in range(y0, y1 + 1):
            t = (y - y0) / max(h, 1)
            xa, xb = self._rrect_row(y, x0, y0, x1, y1, r)
            self.hspan(y, int(math.ceil(xa)), int(math.floor(xb)),
                       lerp(top, bottom, t))

    def rrect_outline(self, x0, y0, x1, y1, r, c, w):
        """Rounded-rectangle outline, drawn as a thick perimeter path."""
        pts = []

        def corner(cx, cy, a0, a1):
            a = a0
            while a <= a1:
                rad = math.radians(a)
                pts.append((cx + r * math.cos(rad), cy + r * math.sin(rad)))
                a += 3

        corner(x0 + r, y0 + r, 180, 270)
        corner(x1 - r, y0 + r, 270, 360)
        corner(x1 - r, y1 - r, 0, 90)
        corner(x0 + r, y1 - r, 90, 180)
        self.polyline(pts, c, w)

    def soft_disc(self, cx, cy, r, c, alpha):
        """A soft translucent disc (glows and shadows).

        The old Pillow version stacked 24 concentric rings; the stacked
        overlay alpha at normalised distance u is about
        1 - exp(-4.2 * alpha/255 * (1-u)^2), which this reproduces directly.
        """
        x0 = max(0, int(cx - r))
        x1 = min(self.w - 1, int(cx + r))
        y0 = max(0, int(cy - r))
        y1 = min(self.h - 1, int(cy + r))
        k = 4.2 * alpha / 255.0
        for y in range(y0, y1 + 1):
            dy = y - cy
            for x in range(x0, x1 + 1):
                dx = x - cx
                d = math.sqrt(dx * dx + dy * dy)
                if d >= r:
                    continue
                u = 1.0 - d / r
                a = int(255 * (1.0 - math.exp(-k * u * u)))
                if a > 0:
                    self.blend(x, y, c, a)


# ---------------------------------------------------------------- 5x7 font
# Glyphs for the caption "hello, sunshine" only: h e l o , space s u n i.
GLYPHS = {
    "h": ("#....", "#....", "####.", "#...#", "#...#", "#...#", "#...#"),
    "e": (".....", ".###.", "#...#", "#####", "#....", "#...#", ".###."),
    "l": (".##..", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "o": (".....", ".###.", "#...#", "#...#", "#...#", "#...#", ".###."),
    ",": (".....", ".....", ".....", ".....", ".##..", ".##..", "#...."),
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
    "s": (".####", "#...#", "#....", ".###.", "....#", "#...#", "####."),
    "u": (".....", ".....", "#...#", "#...#", "#...#", "#...#", ".###."),
    "n": (".....", ".....", "####.", "#...#", "#...#", "#...#", "#...#"),
    "i": ("..#..", ".....", ".##..", "..#..", "..#..", "..#..", ".###."),
}


def text_width(text, scale):
    return len(text) * 6 * scale - scale


def draw_text(img, x, y, text, color, scale=6):
    cx = x
    for ch in text:
        g = GLYPHS.get(ch, GLYPHS[" "])
        for r, row in enumerate(g):
            for col, bit in enumerate(row):
                if bit == "#":
                    img.fill_rect(cx + col * scale, y + r * scale,
                                  scale, scale, color)
        cx += 6 * scale


# ---------------------------------------------------------------- PNG encode
def _chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data +
            struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def write_png(path, img):
    """Encode the canvas as an 8-bit RGB PNG (filter 0 per row)."""
    w, h = img.w, img.h
    raw = bytearray()
    stride = w * 3
    buf = img.buf
    for y in range(h):
        raw.append(0)
        raw += buf[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += _chunk(b"IHDR", ihdr)
    png += _chunk(b"IDAT", zlib.compress(bytes(raw), 6))
    png += _chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    os.chmod(path, 0o644)
    return len(png)


# ---------------------------------------------------------------- scene
def draw_window(img):
    """The sunlit window behind the scene."""
    # sky inside a rounded window frame
    img.rrect_vgrad(90, 60, 934, 640, 26, SKY_TOP, SKY_BOT)
    # sun with a soft halo
    img.soft_disc(700, 210, 150, SUN, 130)
    img.ellipse(700, 210, 50, 50, SUN_CORE)
    img.ellipse(700, 210, 32, 32, (255, 244, 190))
    # sun rays
    for k in range(12):
        ang = math.radians(k * 30 + 8)
        x1 = 700 + 62 * math.cos(ang)
        y1 = 210 + 62 * math.sin(ang)
        x2 = 700 + 96 * math.cos(ang)
        y2 = 210 + 96 * math.sin(ang)
        img.line(x1, y1, x2, y2, (255, 222, 140), 7)
    # two soft clouds
    for cx, cy, s in [(250, 190, 1.0), (420, 140, 0.7)]:
        for ox, oy, r in [(-52, 8, 34), (0, -12, 44), (52, 10, 32)]:
            img.ellipse(cx + ox, cy + oy, r * s, r * s * 0.7, WHITE)
    # window frame: outer border, mullions, inner line
    img.rrect_outline(90, 60, 934, 640, 26, FRAME, 18)
    img.line(512, 60, 512, 640, FRAME, 14)
    img.line(90, 350, 934, 350, FRAME, 14)
    img.rrect_outline(104, 74, 920, 626, 18, FRAME_LIGHT, 4)
    # a tiny bird on the far sill of the window, for charm
    img.ellipse(846, 311, 16, 11, (90, 110, 140))
    img.ellipse(860, 304, 8, 8, (90, 110, 140))
    img.poly([(866, 302), (878, 306), (866, 310)], (240, 170, 60))
    img.line(838, 322, 856, 322, (90, 110, 140), 3)


def draw_sill(img):
    """The wooden windowsill the teacup sits on."""
    img.fill_rect(40, 640, 945, 77, SILL)
    img.fill_rect(40, 640, 945, 13, (198, 148, 100))
    img.fill_rect(40, 706, 945, 11, SILL_DARK)
    # wood grain
    for y in (668, 684, 698):
        pts = [(x, y + int(3 * math.sin(x / 90.0 + y)))
               for x in range(40, 985, 12)]
        img.polyline(pts, SILL_DARK, 2)
    # soft shadow where the cup will sit
    img.soft_disc(512, 880, 260, (120, 70, 40), 90)


def draw_cup(img):
    """The teacup and saucer (drawn first; the kitten sits inside)."""
    # saucer
    img.ellipse(512, 868, 182, 38, CUP)
    img.ellipse_ring(512, 865, 160, 27, CUP_SHADE, 4, CUP)
    # cup body: tapered sides, rounded bottom
    img.poly([(372, 700), (652, 700), (622, 850), (402, 850)], CUP)
    img.ellipse_ring(512, 710, 140, 20, CUP_SHADE, 4, (255, 252, 244))
    img.ellipse(512, 851, 120, 21, CUP_SHADE)
    # handle on the right
    img.arc(675, 775, 55, 55, 270, 90, CUP, 26)
    img.arc(675, 775, 55, 55, 270, 90, CUP_SHADE, 4)
    # little blue flowers around the cup
    for cx in (430, 512, 594):
        for k in range(5):
            ang = math.radians(k * 72 - 90)
            px = cx + 11 * math.cos(ang)
            py = 780 + 11 * math.sin(ang)
            img.ellipse(px, py, 7, 7, FLOWER)
        img.ellipse(cx, 780, 5, 5, (255, 205, 90))
    # steam curls rising from the cup
    for x0 in (452, 512, 572):
        pts = []
        for t in range(0, 61):
            yy = 690 - t * 1.6
            xx = x0 + 14 * math.sin(t / 9.0 + x0)
            pts.append((xx, yy))
        img.polyline(pts, WHITE, 6)


def draw_kitten(img):
    """The kitten itself, curled in the cup with big pleading eyes."""
    # --- ears (behind the head) ---
    img.poly([(398, 500), (360, 380), (478, 440)], FUR)
    img.poly([(404, 486), (378, 404), (458, 448)], PINK)
    img.poly([(626, 500), (664, 380), (546, 440)], FUR)
    img.poly([(620, 486), (646, 404), (566, 448)], PINK)
    # ear tufts
    for ex, ey, dx in [(368, 392, -1), (656, 392, 1)]:
        for k in range(4):
            img.line(ex + dx * k * 6, ey, ex + dx * (k * 6 + 4), ey - 16,
                     FUR_DARK, 3)

    # --- head: a big round face peeking over the cup rim ---
    img.ellipse(512, 560, 150, 140, FUR)
    # cheek fluff: little scallops along the lower face
    for cx in range(380, 645, 22):
        yy = 660 + int(14 * math.sin((cx - 380) / 265.0 * math.pi))
        img.ellipse(cx, yy + 3, 14, 13, FUR)
    # forehead stripes
    for sx, sy, ex, ey in [(470, 438, 462, 478), (512, 430, 512, 474),
                           (554, 438, 562, 478), (436, 462, 452, 494),
                           (588, 462, 572, 494)]:
        img.line(sx, sy, ex, ey, FUR_DARK, 9)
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
        img.line(cx, cy, cx + ln * math.cos(ang + 1.57),
                 cy + ln * math.sin(ang + 1.57), col, 2)

    # --- big round eyes: the whole point of the picture ---
    for ex in (452, 572):
        img.ellipse(ex, 560, 46, 46, WHITE)
        img.ellipse(ex, 560, 34, 34, EYE_IRIS)
        img.ellipse(ex, 560, 16, 20, (40, 24, 12))
        img.ellipse(ex - 12, 540, 10, 10, WHITE)
        img.ellipse(ex + 15, 571, 5, 5, WHITE)
        # upper lash line
        img.arc(ex, 560, 46, 46, 200, 340, (60, 35, 20), 5)
    # tiny worried eyebrows (extra melt factor)
    img.arc(452, 512, 32, 16, 200, 340, FUR_DARK, 5)
    img.arc(572, 512, 32, 16, 200, 340, FUR_DARK, 5)

    # --- nose, mouth, whiskers ---
    img.poly([(498, 632), (526, 632), (512, 650)], NOSE)
    img.arc(500, 662, 12, 14, 0, 180, (120, 70, 50), 4)
    img.arc(524, 662, 12, 14, 0, 180, (120, 70, 50), 4)
    for wy in (640, 656, 672):
        img.line(380, wy, 470, wy - 8, WHITE, 3)
        img.line(644, wy, 554, wy - 8, WHITE, 3)
    # blush
    img.ellipse(414, 634, 22, 14, (255, 150, 150))
    img.ellipse(610, 634, 22, 14, (255, 150, 150))

    # --- paws draped over the cup rim ---
    for px in (430, 594):
        img.ellipse(px, 703, 34, 27, FUR)
        img.ellipse(px, 691, 34, 15, BELLY)
        for toe in (-14, 0, 14):
            img.line(px + toe, 706, px + toe, 724, FUR_DARK, 3)
    # --- tail curling over the right rim ---
    img.arc(680, 720, 80, 80, 300, 120, FUR, 34)
    img.arc(680, 720, 80, 80, 300, 120, FUR_DARK, 6)
    img.ellipse(726, 770, 26, 22, FUR)
    # tail tip
    img.ellipse(728, 771, 16, 15, BELLY)
    # --- a soft warm glow on the kitten's sunny side ---
    img.soft_disc(640, 520, 170, SUN, 60)


def draw_caption(img):
    """One short line of text, low and out of the kitten's way."""
    text = "hello, sunshine"
    scale = 6
    x = (W - text_width(text, scale)) // 2
    draw_text(img, x + 2, 940, text, WHITE, scale)
    draw_text(img, x, 938, text, BROWN, scale)


def vignette(img):
    """A very light warm vignette so the picture feels finished:
    soft dark discs tucked into the four corners."""
    for cx, cy in [(-80, -80), (W + 80, -80),
                   (-80, H + 80), (W + 80, H + 80)]:
        img.soft_disc(cx, cy, 480, (120, 70, 30), 20)


def output_path():
    """Where the PNG goes: OUTPUT_PATH wins (local testing), then
    MAKEFUN_OUTPUT_DIR (the grader sets it to /output), then /output."""
    p = os.environ.get("OUTPUT_PATH")
    if p:
        return p
    d = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if d:
        return os.path.join(d, "entry.png")
    return "/output/entry.png"


def main():
    img = Canvas(W, H)
    img.vgrad(0, 0, W, H, CREAM_TOP, CREAM_BOT)
    draw_window(img)
    draw_sill(img)
    draw_cup(img)
    draw_kitten(img)
    draw_caption(img)
    vignette(img)
    out = output_path()
    d = os.path.dirname(out)
    if d:
        os.makedirs(d, exist_ok=True)
    size = write_png(out, img)
    print("wrote", out, (W, H), size, "bytes")


if __name__ == "__main__":
    main()
