#!/usr/bin/env python3
"""Tiny Robot Coffee Buddy — a cozy indie-game icon, drawn in code.

Writes one square PNG (1024x1024, well under 1 MiB) of the cutest tiny
robot buddy holding a cup of coffee, to /output/entry.png.

Pure standard library: the picture is rasterised into an RGB buffer with
small span-fill primitives (circles, ellipses, rounded rects, polygons,
thick paths) and encoded as a PNG with zlib. No third-party packages,
no network, no external files — the art is fully deterministic.
"""

import math
import os
import struct
import zlib

W = H = 1024

# ---- palette (warm, cozy) ----
BG_TOP = (255, 243, 223)      # cream
BG_BOTTOM = (255, 210, 160)   # warm peach
GLOW = (255, 249, 236)        # soft halo behind the robot
SHADOW = (242, 168, 104)      # ground shadow
TEAL = (99, 191, 169)         # robot body
TEAL_DARK = (46, 125, 110)    # robot outline / feet
TEAL_EAR = (74, 164, 143)     # robot ears
PANEL = (234, 251, 243)       # pale mint face / belly panel
INK = (43, 38, 32)            # eyes / mouth
BLUSH = (255, 158, 138)       # cheeks
CORAL = (255, 122, 89)        # antenna ball / cup band / hearts
CUP = (255, 246, 232)         # coffee cup
CUP_OUTLINE = (138, 75, 42)   # cup outline / handle
COFFEE = (107, 66, 38)        # coffee surface
STEAM = (255, 247, 234)       # steam curls
BEAN = (122, 74, 43)          # coffee beans
BEAN_LINE = (169, 113, 75)    # bean crease
SPARKLE = (255, 217, 142)     # little sparkles
WHITE = (255, 255, 255)


class Canvas:
    """A flat RGB canvas with span-fill drawing primitives."""

    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.rows = [bytearray(w * 3) for _ in range(h)]

    def hspan(self, y, x0, x1, rgb):
        """Fill one horizontal run [x0, x1) on row y."""
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0))
        x1 = min(self.w, int(x1))
        if x1 <= x0:
            return
        self.rows[y][x0 * 3:x1 * 3] = bytes(rgb) * (x1 - x0)

    def vgrad(self, top, bottom):
        """Fill the whole canvas with a vertical gradient."""
        for y in range(self.h):
            t = y / max(1, self.h - 1)
            rgb = tuple(round(top[i] + (bottom[i] - top[i]) * t)
                        for i in range(3))
            self.rows[y][:] = bytes(rgb) * self.w

    def circle(self, cx, cy, r, rgb):
        r = int(r)
        for dy in range(-r, r + 1):
            dx = int(math.sqrt(max(0, r * r - dy * dy)))
            self.hspan(cy + dy, cx - dx, cx + dx + 1, rgb)

    def ellipse(self, cx, cy, rx, ry, rgb):
        rx, ry = int(rx), int(ry)
        for dy in range(-ry, ry + 1):
            t = 1.0 - (dy * dy) / float(ry * ry)
            dx = int(rx * math.sqrt(max(0.0, t)))
            self.hspan(cy + dy, cx - dx, cx + dx + 1, rgb)

    def rrect(self, x0, y0, x1, y1, r, rgb):
        """Filled rounded rectangle, corners of radius r."""
        for y in range(y0, y1):
            if y < y0 + r:
                dy = (y0 + r) - y
                inset = int(r - math.sqrt(max(0, r * r - dy * dy)))
                self.hspan(y, x0 + inset, x1 - inset, rgb)
            elif y >= y1 - r:
                dy = y - (y1 - r)
                inset = int(r - math.sqrt(max(0, r * r - dy * dy)))
                self.hspan(y, x0 + inset, x1 - inset, rgb)
            else:
                self.hspan(y, x0, x1, rgb)

    def poly(self, pts, rgb):
        """Filled polygon (scanline)."""
        n = len(pts)
        lo = max(0, min(p[1] for p in pts))
        hi = min(self.h - 1, max(p[1] for p in pts))
        for y in range(lo, hi + 1):
            xs = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / float(y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.hspan(y, math.ceil(xs[i]), math.floor(xs[i + 1]) + 1, rgb)

    def thick_path(self, pts, width, rgb):
        """A polyline drawn as overlapping circles (round caps/joins)."""
        r = max(1, width // 2)
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dist = math.hypot(x2 - x1, y2 - y1)
            steps = max(1, int(dist / max(1, r // 2)) + 1)
            for s in range(steps + 1):
                t = s / steps
                self.circle(round(x1 + (x2 - x1) * t),
                            round(y1 + (y2 - y1) * t), r, rgb)

    def heart(self, cx, cy, s, rgb):
        """A small heart centred near (cx, cy), size s."""
        self.circle(cx - s // 2, cy - s // 4, s // 2, rgb)
        self.circle(cx + s // 2, cy - s // 4, s // 2, rgb)
        self.poly([(cx - s, cy), (cx + s, cy), (cx, cy + s)], rgb)

    def sparkle(self, cx, cy, s, rgb):
        """A four-point diamond sparkle."""
        self.poly([(cx, cy - s), (cx + s // 3, cy), (cx, cy + s),
                   (cx - s // 3, cy)], rgb)

    def bean(self, cx, cy, rx, ry, angle_deg=0):
        """A coffee bean: brown ellipse with a lighter crease."""
        # (axis-aligned; the crease gives it its bean read)
        self.ellipse(cx, cy, rx, ry, BEAN)
        self.ellipse(cx, cy, rx - 6, ry - 6, (140, 88, 52))
        self.thick_path([(cx - rx + 8, cy), (cx + rx - 8, cy)], 5, BEAN_LINE)


def arc_points(cx, cy, r, a0, a1, step=8):
    """Points along a circular arc (degrees, y grows downwards)."""
    return [(round(cx + r * math.cos(math.radians(a))),
             round(cy + r * math.sin(math.radians(a))))
            for a in range(a0, a1 + 1, step)]


def mix(a, b, t):
    """Linear blend of two RGB colours (t=0 -> a, t=1 -> b)."""
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def draw() -> Canvas:
    c = Canvas(W, H)

    # ---- backdrop: warm gradient + soft halo ----
    c.vgrad(BG_TOP, BG_BOTTOM)
    # stepped radial fade so the halo melts into the backdrop instead
    # of ending on a hard circular edge
    for i, r in enumerate((400, 370, 340, 310, 280)):
        c.circle(512, 540, r, mix((255, 242, 214), (255, 251, 240),
                                  i / 4.0))

    # ---- quiet decorations behind the robot ----
    c.bean(150, 300, 30, 20)
    c.bean(882, 318, 30, 20)
    c.bean(140, 690, 26, 18)
    c.sparkle(298, 262, 16, SPARKLE)
    c.sparkle(728, 268, 16, SPARKLE)
    c.sparkle(748, 760, 14, SPARKLE)
    c.circle(200, 470, 7, SPARKLE)
    c.circle(830, 520, 7, SPARKLE)
    c.circle(856, 640, 6, SPARKLE)
    c.circle(170, 560, 6, SPARKLE)

    # ---- ground shadow ----
    c.ellipse(512, 902, 270, 30, SHADOW)

    # ---- antenna ----
    c.thick_path([(512, 308), (512, 242)], 12, TEAL_DARK)
    c.circle(512, 224, 23, CORAL)
    c.circle(505, 217, 7, WHITE)

    # ---- ears ----
    c.circle(330, 430, 30, TEAL_EAR)
    c.circle(694, 430, 30, TEAL_EAR)

    # ---- body ----
    c.rrect(366, 554, 658, 846, 58, TEAL_DARK)
    c.rrect(372, 560, 652, 840, 54, TEAL)
    c.rrect(402, 600, 622, 802, 40, PANEL)
    c.circle(425, 628, 8, CORAL)
    c.circle(599, 628, 8, CORAL)

    # ---- feet ----
    c.ellipse(455, 852, 54, 24, TEAL_DARK)
    c.ellipse(569, 852, 54, 24, TEAL_DARK)

    # ---- head ----
    c.rrect(326, 294, 698, 566, 90, TEAL_DARK)
    c.rrect(332, 300, 692, 560, 86, TEAL)
    c.rrect(360, 330, 664, 542, 58, PANEL)

    # ---- face: big eyes, blush, smile ----
    for ex in (448, 576):
        c.circle(ex, 430, 40, INK)
        c.circle(ex - 12, 416, 13, WHITE)
        c.circle(ex + 13, 443, 5, WHITE)
    c.ellipse(398, 498, 28, 16, BLUSH)
    c.ellipse(626, 498, 28, 16, BLUSH)
    c.thick_path(arc_points(512, 486, 30, 20, 160), 8, INK)

    # ---- arms reaching to hold the cup ----
    c.thick_path([(388, 626), (420, 668), (450, 700)], 42, TEAL_DARK)
    c.thick_path([(388, 626), (420, 668), (450, 700)], 34, TEAL)
    c.thick_path([(636, 626), (604, 668), (574, 700)], 42, TEAL_DARK)
    c.thick_path([(636, 626), (604, 668), (574, 700)], 34, TEAL)
    c.circle(450, 705, 22, TEAL_DARK)
    c.circle(450, 705, 17, TEAL)
    c.circle(574, 705, 22, TEAL_DARK)
    c.circle(574, 705, 17, TEAL)

    # ---- coffee cup (the clear co-star) ----
    # handle, drawn first so the cup body overlaps its join
    c.circle(600, 716, 30, CUP_OUTLINE)
    c.circle(600, 716, 16, TEAL)
    # cup body: trapezoid, wider at the rim
    c.poly([(432, 644), (592, 644), (568, 788), (456, 788)], CUP_OUTLINE)
    c.poly([(438, 650), (586, 650), (562, 782), (462, 782)], CUP)
    # coral band with a little heart
    c.poly([(447, 700), (577, 700), (569, 742), (455, 742)], CORAL)
    c.heart(512, 716, 13, WHITE)
    # coffee surface at the rim
    c.ellipse(512, 652, 70, 13, COFFEE)
    c.ellipse(512, 652, 52, 8, (130, 84, 48))

    # ---- steam curls rising from the cup ----
    for x0, phase in ((478, 0.0), (546, 1.0)):
        pts = [(round(x0 + 10 * math.sin(t * 2 * math.pi + phase)),
                round(642 - 97 * t)) for t in
               [i / 20 for i in range(21)]]
        c.thick_path(pts, 10, STEAM)

    # ---- a tiny floating heart by the steam ----
    c.heart(620, 584, 15, CORAL)

    # ---- foreground beans ----
    c.bean(140, 890, 30, 20)
    c.bean(890, 880, 30, 20)

    return c


def write_png(path, canvas: Canvas):
    raw = b"".join(b"\x00" + bytes(row) for row in canvas.rows)

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        return out + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    canvas = draw()
    try:
        os.makedirs("/output", exist_ok=True)
        out = "/output/entry.png"
        size = write_png(out, canvas)
    except OSError:
        out = os.path.join(os.getcwd(), "entry.png")
        size = write_png(out, canvas)
    print(f"wrote {out} ({W}x{H}, {size} bytes, "
          f"limit 1048576 bytes)")


if __name__ == "__main__":
    main()
