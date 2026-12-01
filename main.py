#!/usr/bin/env python3
"""Pip - the tiny robot coffee buddy.

A pure-stdlib program that paints one square PNG of the cutest tiny robot
buddy hugging a warm cup of coffee, and writes it to /output/entry.png
(or $MAKEFUN_OUTPUT_DIR when set).

The picture is drawn with signed-distance-field shapes on a 1024x1024
canvas, so every edge is smoothly anti-aliased and the whole image is a
clean, bold, flat illustration that still reads as a game icon at small
size: one big cream robot, front and centre, both hands wrapped around a
terracotta mug, latte heart on top, steam curling up, warm honey light.

No network, no randomness, no clock: two runs write byte-identical files.
The program pins its own expected output hash and byte count and refuses
to report success when the bytes it just wrote do not match them.
"""

import hashlib
import math
import os
import struct
import sys
import zlib

W = H = 1024

# Pinned by the author after the first verified run; the program checks
# its own output against these two values before it prints success.
EXPECTED_SHA256 = "96a373cf7fef08884ba98c76d155cdec3faac02a5734d2208a2b2023a69e22a9"
EXPECTED_BYTES = 55491

# ---------------------------------------------------------------- palette
CREAM = (255, 247, 230)
CREAM_DEEP = (251, 235, 201)
OUTLINE = (122, 74, 33)
DARK = (46, 33, 24)
COPPER = (201, 111, 63)
COPPER_DARK = (168, 84, 44)
TERRA = (217, 123, 74)
COFFEE = (91, 58, 38)
BEAN = (107, 66, 38)
BEAN_LINE = (196, 138, 90)
BLUSH = (244, 169, 160)
HEART_RED = (232, 106, 90)
WHITE = (255, 255, 255)
BG_TOP = (243, 193, 132)
BG_BOTTOM = (253, 239, 210)
GLOW = (255, 231, 184)
HONEY = (232, 178, 90)
SHADOW = (122, 74, 33)

buf = bytearray(W * H * 3)


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


# ------------------------------------------------------------------ canvas
def paint(x0, y0, x1, y1, sdf, color, alpha=1.0):
    """Blend `color` over the canvas where sdf(p) < 0.5.

    sdf takes (x, y) pixel centres and returns a signed distance in
    pixels (negative inside). Coverage is the 1 px anti-aliased band
    around the edge. `alpha` is a float, or a function of the distance.
    """
    cr, cg, cb = color
    fn = callable(alpha)
    xa = max(0, int(x0))
    xb = min(W, int(x1) + 1)
    ya = max(0, int(y0))
    yb = min(H, int(y1) + 1)
    for y in range(ya, yb):
        row = y * W * 3
        yc = y + 0.5
        for x in range(xa, xb):
            d = sdf(x + 0.5, yc)
            if d >= 0.5:
                continue
            cov = 0.5 - d
            if cov > 1.0:
                cov = 1.0
            a = alpha(d) if fn else alpha * cov
            if a <= 0.0:
                continue
            i = row + x * 3
            if a >= 1.0:
                buf[i] = cr
                buf[i + 1] = cg
                buf[i + 2] = cb
            else:
                na = 1.0 - a
                buf[i] = int(cr * a + buf[i] * na + 0.5)
                buf[i + 1] = int(cg * a + buf[i + 1] * na + 0.5)
                buf[i + 2] = int(cb * a + buf[i + 2] * na + 0.5)


# ------------------------------------------------------------- shape SDFs
def sd_circle(cx, cy, r):
    def f(x, y):
        return math.hypot(x - cx, y - cy) - r

    return f


def sd_ellipse(cx, cy, rx, ry):
    m = rx if rx < ry else ry

    def f(x, y):
        nx = (x - cx) / rx
        ny = (y - cy) / ry
        return (math.hypot(nx, ny) - 1.0) * m

    return f


def sd_rrect(cx, cy, hw, hh, r):
    def f(x, y):
        qx = abs(x - cx) - (hw - r)
        qy = abs(y - cy) - (hh - r)
        ax = qx if qx > 0.0 else 0.0
        ay = qy if qy > 0.0 else 0.0
        return math.hypot(ax, ay) + min(max(qx, qy), 0.0) - r

    return f


def sd_segment(x1, y1, x2, y2, r):
    ex = x2 - x1
    ey = y2 - y1
    den = ex * ex + ey * ey

    def f(x, y):
        wx = x - x1
        wy = y - y1
        t = (wx * ex + wy * ey) / den if den else 0.0
        t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
        dx = wx - ex * t
        dy = wy - ey * t
        return math.hypot(dx, dy) - r

    return f


def sd_annulus(cx, cy, radius, thick):
    def f(x, y):
        return abs(math.hypot(x - cx, y - cy) - radius) - thick

    return f


def sd_polygon(verts):
    """Signed distance to a simple polygon (iq's formulation)."""
    n = len(verts)

    def f(x, y):
        d2 = (x - verts[0][0]) ** 2 + (y - verts[0][1]) ** 2
        s = 1.0
        for i in range(n):
            x1, y1 = verts[i]
            x2, y2 = verts[(i + 1) % n]
            ex = x2 - x1
            ey = y2 - y1
            wx = x - x1
            wy = y - y1
            den = ex * ex + ey * ey
            t = (wx * ex + wy * ey) / den if den else 0.0
            t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
            bx = wx - ex * t
            by = wy - ey * t
            b2 = bx * bx + by * by
            if b2 < d2:
                d2 = b2
            c = y >= y1
            cc = y < y2
            cd = ex * wy > ey * wx
            if (c and cc and cd) or (not c and not cc and not cd):
                s = -s
        return s * math.sqrt(d2)

    return f


def sd_heart(cx, cy, s):
    """A heart from two circles and a downward triangle, as one SDF."""
    c1 = sd_circle(cx - 0.34 * s, cy - 0.30 * s, 0.38 * s)
    c2 = sd_circle(cx + 0.34 * s, cy - 0.30 * s, 0.38 * s)
    tri = sd_polygon([
        (cx - 0.66 * s, cy - 0.06 * s),
        (cx + 0.66 * s, cy - 0.06 * s),
        (cx, cy + 0.78 * s),
    ])

    def f(x, y):
        d = c1(x, y)
        d2 = c2(x, y)
        if d2 < d:
            d = d2
        d3 = tri(x, y)
        if d3 < d:
            d = d3
        return d

    return f


def sd_star(cx, cy, s):
    """A four-point sparkle."""
    pts = [
        (0.0, -1.0), (0.22, -0.22), (1.0, 0.0), (0.22, 0.22),
        (0.0, 1.0), (-0.22, 0.22), (-1.0, 0.0), (-0.22, -0.22),
    ]
    verts = [(cx + px * s, cy + py * s) for px, py in pts]
    return sd_polygon(verts)


# -------------------------------------------------------------- primitives
def circle(cx, cy, r, color, alpha=1.0):
    paint(cx - r - 1, cy - r - 1, cx + r + 1, cy + r + 1,
          sd_circle(cx, cy, r), color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=1.0):
    paint(cx - rx - 1, cy - ry - 1, cx + rx + 1, cy + ry + 1,
          sd_ellipse(cx, cy, rx, ry), color, alpha)


def rrect(x0, y0, x1, y1, r, color, alpha=1.0):
    cx = (x0 + x1) / 2.0
    cy = (y0 + y1) / 2.0
    hw = (x1 - x0) / 2.0
    hh = (y1 - y0) / 2.0
    paint(x0 - 1, y0 - 1, x1 + 1, y1 + 1,
          sd_rrect(cx, cy, hw, hh, r), color, alpha)


def capsule(x1, y1, x2, y2, r, color, alpha=1.0):
    paint(min(x1, x2) - r - 1, min(y1, y2) - r - 1,
          max(x1, x2) + r + 1, max(y1, y2) + r + 1,
          sd_segment(x1, y1, x2, y2, r), color, alpha)


def polyline(points, r, color, alpha=1.0):
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        capsule(x1, y1, x2, y2, r, color, alpha)


def heart(cx, cy, s, color, alpha=1.0):
    paint(cx - s - 1, cy - s - 1, cx + s + 1, cy + s + 1,
          sd_heart(cx, cy, s), color, alpha)


def star(cx, cy, s, color, alpha=1.0):
    paint(cx - s - 1, cy - s - 1, cx + s + 1, cy + s + 1,
          sd_star(cx, cy, s), color, alpha)


def outlined_rrect(x0, y0, x1, y1, r, fill, pad=7):
    rrect(x0 - pad, y0 - pad, x1 + pad, y1 + pad, r + pad, OUTLINE)
    rrect(x0, y0, x1, y1, r, fill)


def outlined_circle(cx, cy, r, fill, pad=7):
    circle(cx, cy, r + pad, OUTLINE)
    circle(cx, cy, r, fill)


# ------------------------------------------------------------------ scene
def draw_background():
    for y in range(H):
        t = y / (H - 1)
        r = int(BG_TOP[0] + (BG_BOTTOM[0] - BG_TOP[0]) * t + 0.5)
        g = int(BG_TOP[1] + (BG_BOTTOM[1] - BG_TOP[1]) * t + 0.5)
        b = int(BG_TOP[2] + (BG_BOTTOM[2] - BG_TOP[2]) * t + 0.5)
        buf[y * W * 3:(y + 1) * W * 3] = bytes((r, g, b)) * W
    # Warm glow behind the robot, fading to nothing at its edge.
    gx, gy, gr = 512.0, 500.0, 430.0

    def glow_alpha(d):
        nd = d / gr + 1.0  # 0 at centre, 1 at the rim
        if nd >= 1.0:
            return 0.0
        return 0.5 * (1.0 - nd * nd)

    paint(gx - gr - 1, gy - gr - 1, gx + gr + 1, gy + gr + 1,
          sd_circle(gx, gy, gr), GLOW, glow_alpha)


def draw_decor():
    dots = [
        (120, 180, 8, HONEY), (200, 120, 6, COPPER), (880, 150, 8, HONEY),
        (930, 260, 6, COPPER), (90, 420, 7, HONEY), (950, 480, 8, COPPER),
        (150, 650, 6, COPPER), (880, 660, 7, HONEY), (240, 330, 5, HONEY),
        (790, 330, 5, COPPER), (700, 140, 6, HONEY), (320, 110, 7, COPPER),
        (120, 780, 5, HONEY), (905, 780, 5, COPPER),
    ]
    for x, y, r, c in dots:
        circle(x, y, r, c, 0.55)
    star(180, 250, 18, HONEY, 0.8)
    star(848, 300, 16, BLUSH, 0.8)
    star(770, 130, 14, HONEY, 0.8)
    star(150, 700, 14, BLUSH, 0.8)
    heart(300, 200, 16, BLUSH, 0.85)
    heart(730, 210, 14, BLUSH, 0.85)


def draw_bean(cx, cy, rx, ry):
    ellipse(cx, cy, rx, ry, BEAN)
    # The bean's crease: a shallow S-curve across its middle.
    pts = []
    for i in range(9):
        t = i / 8.0
        pts.append((cx - rx * 0.7 + t * rx * 1.4,
                    cy + 5.0 * math.sin(t * math.pi) - 2.0))
    polyline(pts, 3.0, BEAN_LINE, 0.9)


def draw_robot():
    # Soft ground shadow.
    ellipse(512, 878, 250, 30, SHADOW, 0.16)

    # Feet.
    outlined_rrect(424, 806, 496, 850, 16, COPPER_DARK, pad=6)
    outlined_rrect(528, 806, 600, 850, 16, COPPER_DARK, pad=6)

    # Body and belly panel.
    outlined_rrect(388, 540, 636, 822, 64, CREAM, pad=7)
    rrect(424, 640, 600, 800, 36, CREAM_DEEP)

    # Arms reaching in to hold the mug (drawn before the mug).
    capsule(398, 648, 440, 706, 20, OUTLINE)
    capsule(398, 648, 440, 706, 14, CREAM)
    capsule(626, 648, 584, 706, 20, OUTLINE)
    capsule(626, 648, 584, 706, 14, CREAM)

    # Head, ears, antenna.
    outlined_circle(358, 402, 24, COPPER, pad=6)
    circle(358, 402, 12, COPPER_DARK)
    outlined_circle(666, 402, 24, COPPER, pad=6)
    circle(666, 402, 12, COPPER_DARK)
    outlined_rrect(368, 272, 656, 540, 76, CREAM, pad=7)
    capsule(512, 274, 512, 206, 6, COPPER)
    heart(512, 176, 34, HEART_RED)

    # Scarf: band and a knot at its right end.
    rrect(370, 512, 654, 576, 26, OUTLINE)
    rrect(374, 516, 650, 572, 24, TERRA)
    circle(648, 544, 22, OUTLINE)
    circle(648, 544, 17, TERRA)

    # Face: big eyes with highlights, blush, a smile.
    ellipse(452, 408, 30, 42, DARK)
    ellipse(572, 408, 30, 42, DARK)
    circle(441, 392, 11, WHITE)
    circle(561, 392, 11, WHITE)
    circle(463, 424, 4.5, WHITE)
    circle(583, 424, 4.5, WHITE)
    ellipse(406, 474, 27, 15, BLUSH, 0.85)
    ellipse(618, 474, 27, 15, BLUSH, 0.85)
    smile = []
    for i in range(21):
        a = math.radians(25.0 + 130.0 * i / 20.0)
        smile.append((512 + 34 * math.cos(a), 462 + 34 * math.sin(a)))
    polyline(smile, 4.5, OUTLINE)

    # Mug: handle ring, body, coffee with a latte heart, cream band.
    paint(600 - 48, 716 - 48, 600 + 48, 716 + 48,
          sd_annulus(600, 716, 30, 13), OUTLINE)
    paint(600 - 48, 716 - 48, 600 + 48, 716 + 48,
          sd_annulus(600, 716, 30, 8), COPPER)
    outlined_rrect(438, 640, 586, 790, 24, COPPER, pad=7)
    ellipse(512, 644, 62, 16, COFFEE)
    heart(512, 645, 24, CREAM)
    rrect(446, 748, 578, 770, 8, CREAM)

    # Hands wrapped around the mug's sides, straddling its edge.
    outlined_circle(436, 706, 20, CREAM, pad=5)
    outlined_circle(588, 706, 20, CREAM, pad=5)


def draw_foreground():
    draw_bean(130, 905, 30, 20)
    draw_bean(205, 935, 26, 18)
    draw_bean(895, 910, 30, 20)
    draw_bean(950, 940, 26, 18)


def render():
    draw_background()
    draw_decor()
    draw_robot()
    draw_foreground()
    return bytes(buf)


# --------------------------------------------------------------------- PNG
def png_chunk(kind, data):
    chunk = kind + data
    return struct.pack(">I", len(data)) + chunk + struct.pack(
        ">I", zlib.crc32(chunk) & 0xFFFFFFFF)


def encode_png(rgb, w, h):
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += rgb[y * w * 3:(y + 1) * w * 3]
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", ihdr)
        + png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + png_chunk(b"IEND", b"")
    )


# --------------------------------------------------------------------- main
def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    png = encode_png(render(), W, H)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(png)
    digest = hashlib.sha256(png).hexdigest()
    if len(png) > 1048576:
        print(f"FAIL: entry.png is {len(png)} bytes, over the 1 MiB cap",
              file=sys.stderr)
        return 1
    if EXPECTED_SHA256 and digest != EXPECTED_SHA256:
        print(f"FAIL: sha256 {digest} != pinned {EXPECTED_SHA256}",
              file=sys.stderr)
        return 1
    if EXPECTED_BYTES and len(png) != EXPECTED_BYTES:
        print(f"FAIL: {len(png)} bytes != pinned {EXPECTED_BYTES}",
              file=sys.stderr)
        return 1
    print(f"entry.png: {len(png)} bytes, {W}x{H}, sha256={digest}")
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
