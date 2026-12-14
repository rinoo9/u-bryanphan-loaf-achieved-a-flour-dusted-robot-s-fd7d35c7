#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted kitchen robot hoists its first sourdough.

Pure standard library. A tiny scanline rasterizer draws the scene at twice
the final size, box-downsamples it for smooth edges, and a hand-rolled PNG
encoder (zlib + CRC) writes /output/entry.png. Fully deterministic.
"""

import math
import os
import random
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor while drawing
W = SIZE * SS
H = SIZE * SS

INK = (74, 44, 26)        # warm dark-brown outline
CREAM = (255, 246, 226)
FLOUR = (255, 252, 245)


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * H * 3)
        self._blend_cache = {}

    def _span(self, y, x0, x1, color, alpha):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        row = y * W * 3
        if alpha >= 1.0:
            seg = bytes(color) * (x1 - x0 + 1)
            self.buf[row + x0 * 3: row + (x1 + 1) * 3] = seg
        else:
            # per-channel translation tables keep blending at C speed
            key = (color, alpha)
            tables = self._blend_cache.get(key)
            if tables is None:
                inv = 1.0 - alpha
                tables = [bytes(round(v * inv + color[ch] * alpha)
                                for v in range(256)) for ch in range(3)]
                self._blend_cache[key] = tables
            start = row + x0 * 3
            stop = row + (x1 + 1) * 3
            for ch in range(3):
                seg = bytes(self.buf[start + ch:stop:3]).translate(tables[ch])
                self.buf[start + ch:stop:3] = seg

    def poly(self, pts, color, alpha=1.0):
        """Scanline-fill a polygon given in final-image coordinates."""
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        y_lo = max(0, int(math.floor(min(ys))))
        y_hi = min(H - 1, int(math.ceil(max(ys))))
        n = len(p)
        for y in range(y_lo, y_hi + 1):
            yc = y + 0.5
            hits = []
            for i in range(n):
                x1, y1 = p[i]
                x2, y2 = p[(i + 1) % n]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    hits.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            hits.sort()
            for k in range(0, len(hits) - 1, 2):
                self._span(y, int(math.ceil(hits[k] - 0.5)),
                           int(math.floor(hits[k + 1] - 0.5)), color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, rot=0.0, steps=56):
        pts = []
        cr, sr = math.cos(rot), math.sin(rot)
        for i in range(steps):
            a = 2.0 * math.pi * i / steps
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
        self.poly(pts, color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha, steps=40)

    def rrect(self, x, y, w, h, r, color, alpha=1.0, rot=0.0):
        cx, cy = x + w / 2.0, y + h / 2.0
        pts = []
        corners = [(x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                    (x + r, y + h - r, 90), (x + r, y + r, 180)]
        for ccx, ccy, start in corners:
            for i in range(9):
                a = math.radians(start + 90.0 * i / 8.0)
                pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
        if rot:
            cr, sr = math.cos(rot), math.sin(rot)
            pts = [(cx + (px - cx) * cr - (py - cy) * sr,
                    cy + (px - cx) * sr + (py - cy) * cr) for px, py in pts]
        self.poly(pts, color, alpha)

    def line(self, p1, p2, width, color, alpha=1.0):
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * width / 2.0, dx / length * width / 2.0
        self.poly([(p1[0] + nx, p1[1] + ny), (p2[0] + nx, p2[1] + ny),
                   (p2[0] - nx, p2[1] - ny), (p1[0] - nx, p1[1] - ny)],
                  color, alpha)
        self.circle(p1[0], p1[1], width / 2.0, color, alpha)
        self.circle(p2[0], p2[1], width / 2.0, color, alpha)

    def stroke(self, pts, width, color, alpha=1.0, closed=False):
        seq = list(pts) + ([pts[0]] if closed else [])
        for i in range(len(seq) - 1):
            self.line(seq[i], seq[i + 1], width, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=1.0, rot=0.0):
        steps = max(8, int(abs(a1 - a0) / 6.0))
        cr, sr = math.cos(rot), math.sin(rot)
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
        self.stroke(pts, width, color, alpha)

    def vgrad(self, y0, y1, top, bottom):
        for y in range(int(y0 * SS), int(y1 * SS)):
            t = (y / SS - y0) / max(1.0, (y1 - y0))
            self._span(y, 0, W - 1, mix(top, bottom, t), 1.0)

    def outlined_ellipse(self, cx, cy, rx, ry, color, ow=6.0, rot=0.0):
        self.ellipse(cx, cy, rx + ow, ry + ow, INK, rot=rot)
        self.ellipse(cx, cy, rx, ry, color, rot=rot)

    def outlined_rrect(self, x, y, w, h, r, color, ow=6.0, rot=0.0):
        self.rrect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow, INK, rot=rot)
        self.rrect(x, y, w, h, r, color, rot=rot)


def blob(cv, cx, cy, rx, ry, color, alpha, rng, wobble=0.35, rot=0.0):
    """An irregular soft-edged-ish splotch (flour, spills, puffs)."""
    pts = []
    phase = rng.uniform(0.0, 6.28)
    cr, sr = math.cos(rot), math.sin(rot)
    for i in range(28):
        a = 2.0 * math.pi * i / 28
        k = 1.0 + wobble * math.sin(3.0 * a + phase) \
            + 0.18 * math.sin(7.0 * a + phase * 2.0)
        ex, ey = rx * k * math.cos(a), ry * k * math.sin(a)
        pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
    cv.poly(pts, color, alpha)


def sparkle(cv, cx, cy, r, color):
    pts = []
    for i in range(8):
        a = math.pi * i / 4.0
        rad = r if i % 2 == 0 else r * 0.32
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    cv.poly(pts, color)


def heart(cv, cx, cy, s, color):
    pts = []
    for i in range(40):
        a = 2.0 * math.pi * i / 40
        x = 16.0 * math.sin(a) ** 3
        y = (13.0 * math.cos(a) - 5.0 * math.cos(2 * a)
             - 2.0 * math.cos(3 * a) - math.cos(4 * a))
        pts.append((cx + x * s / 16.0, cy - y * s / 16.0))
    cv.poly(pts, color)


def draw_kitchen(cv, rng):
    cv.vgrad(0, 1024, (250, 222, 168), (238, 183, 116))
    # soft sun glow, upper left
    cv.ellipse(190, 210, 300, 260, (255, 240, 196), alpha=0.55)
    cv.ellipse(190, 210, 190, 165, (255, 246, 214), alpha=0.55)

    # arched window, left
    cv.outlined_rrect(78, 96, 232, 380, 110, (196, 228, 232), ow=7)
    cv.rrect(96, 114, 196, 344, 94, (219, 240, 238))
    cv.circle(168, 208, 42, (255, 214, 92))
    cv.ellipse(240, 300, 66, 26, (255, 255, 250), alpha=0.9)
    cv.ellipse(150, 356, 58, 22, (255, 255, 250), alpha=0.85)
    cv.line((194, 116), (194, 458), 9, (146, 96, 58))
    cv.line((98, 292), (290, 292), 9, (146, 96, 58))
    cv.rrect(64, 468, 262, 26, 10, (160, 104, 62))
    cv.rrect(64, 468, 262, 10, 5, (196, 138, 86))
    # little plant on the sill
    cv.poly([(238, 468), (282, 468), (274, 428), (246, 428)], (196, 92, 62))
    cv.stroke([(260, 428), (260, 402)], 6, (84, 138, 74))
    cv.ellipse(240, 396, 20, 11, (104, 168, 88), rot=-0.6)
    cv.ellipse(282, 394, 20, 11, (88, 152, 78), rot=0.6)
    cv.ellipse(261, 382, 13, 20, (120, 184, 100))

    # shelf with jars, right
    cv.rrect(706, 252, 256, 22, 8, (160, 104, 62))
    cv.rrect(706, 252, 256, 9, 4, (196, 138, 86))
    jars = [(742, 168, 56, 84, (238, 226, 200), (206, 84, 66)),
            (820, 186, 48, 66, (246, 232, 206), (84, 140, 150)),
            (892, 158, 58, 94, (240, 222, 192), (222, 150, 64))]
    for jx, jy, jw, jh, body, lid in jars:
        cv.outlined_rrect(jx, jy, jw, jh, 12, body, ow=5)
        cv.rrect(jx - 3, jy - 16, jw + 6, 20, 7, lid)
        cv.ellipse(jx + jw / 2, jy + jh * 0.62, jw * 0.34, jh * 0.26,
                   (255, 255, 250), alpha=0.75)
    # hanging pan + ladle under the shelf
    cv.line((768, 274), (768, 316), 7, INK)
    cv.outlined_ellipse(768, 356, 44, 44, (96, 104, 114), ow=6)
    cv.ellipse(768, 356, 30, 30, (70, 78, 88))
    cv.ellipse(754, 342, 12, 8, (190, 200, 210), alpha=0.8, rot=-0.6)
    cv.line((900, 274), (900, 330), 7, INK)
    cv.outlined_ellipse(900, 356, 26, 30, (196, 138, 86), ow=5)
    cv.ellipse(900, 352, 16, 20, (170, 112, 64))

    # bunting of warm bulbs across the top
    pts = []
    for i in range(41):
        x = 330 + (1024 - 330) * i / 40.0
        y = 44 + 46 * math.sin(math.pi * i / 40.0)
        pts.append((x, y))
    cv.stroke(pts, 4, (120, 80, 50))
    for i in range(1, 8):
        x = 330 + (1024 - 330) * i / 8.0
        y = 44 + 46 * math.sin(math.pi * i / 8.0)
        cv.line((x, y), (x, y + 16), 4, (120, 80, 50))
        cv.circle(x, y + 27, 19, (255, 196, 92), alpha=0.35)
        cv.circle(x, y + 27, 10, (255, 220, 130))

    # wooden counter the robot stands on
    cv.vgrad(856, 1024, (172, 106, 62), (128, 74, 42))
    cv.rrect(-10, 842, 1044, 30, 12, (196, 130, 78))
    cv.rrect(-10, 842, 1044, 11, 5, (222, 162, 104))
    for x in range(90, 1024, 150):
        cv.line((x, 884), (x - 26, 1024), 5, (104, 60, 34), alpha=0.65)
    cv.ellipse(512, 892, 300, 34, (90, 50, 28), alpha=0.35)


def draw_flour_bag(cv, rng):
    # tipped-over flour sack, lower left, with a spilled mound
    blob(cv, 300, 884, 120, 26, FLOUR, 0.95, rng)
    blob(cv, 238, 896, 86, 20, (244, 238, 226), 0.9, rng)
    sack = [(96, 900), (104, 782), (150, 736), (236, 742), (282, 796),
            (292, 862), (250, 900)]
    cv.stroke(sack, 13, INK, closed=True)
    cv.poly(sack, (232, 206, 168))
    cv.poly([(104, 782), (150, 736), (236, 742), (262, 782), (200, 806),
             (128, 804)], (244, 222, 186))
    cv.ellipse(196, 838, 56, 40, (250, 240, 218))
    # wheat sprig printed on the sack
    cv.stroke([(196, 868), (196, 812)], 5, (196, 142, 66))
    for k in range(4):
        yy = 856 - k * 13
        cv.ellipse(182, yy, 13, 6, (216, 162, 80), rot=-0.7)
        cv.ellipse(210, yy, 13, 6, (216, 162, 80), rot=0.7)
    blob(cv, 150, 770, 34, 16, FLOUR, 0.85, rng)
    blob(cv, 262, 820, 26, 14, FLOUR, 0.8, rng)


def draw_props_right(cv, rng):
    # mixing bowl with a hopeful blob of dough
    cv.ellipse(856, 806, 96, 30, (90, 50, 28), alpha=0.3)
    bowl = [(762, 778), (950, 778), (922, 848), (790, 848)]
    cv.stroke(bowl, 13, INK, closed=True)
    cv.poly(bowl, (206, 84, 66))
    cv.ellipse(856, 780, 94, 24, (232, 116, 92))
    cv.ellipse(856, 776, 84, 20, (250, 236, 210))
    blob(cv, 836, 762, 52, 26, (252, 242, 220), 1.0, rng, wobble=0.18)
    blob(cv, 888, 770, 30, 17, (246, 232, 204), 1.0, rng, wobble=0.18)
    cv.arc(856, 806, 66, 30, 25, 155, 7, (255, 214, 190), alpha=0.8)
    # rolling pin resting in front
    cv.line((724, 902), (916, 878), 34, INK)
    cv.line((724, 902), (916, 878), 24, (222, 178, 124))
    cv.line((700, 906), (730, 902), 15, (160, 104, 62))
    cv.line((910, 879), (942, 874), 15, (160, 104, 62))
    blob(cv, 820, 886, 44, 10, FLOUR, 0.75, rng)


def draw_robot(cv, rng):
    teal = (47, 168, 160)
    teal_dark = (34, 132, 128)
    metal = (238, 232, 218)

    # raised arms first, so the body overlaps the shoulders
    for sx, ex, hx in ((392, 300, 322), (632, 724, 700)):
        cv.line((sx, 628), (ex, 452), 62, INK)
        cv.line((sx, 628), (ex, 452), 48, teal_dark)
        cv.line((ex, 452), (hx, 272), 58, INK)
        cv.line((ex, 452), (hx, 272), 44, teal)
        cv.outlined_ellipse(ex, 452, 34, 34, (255, 196, 92), ow=6)
        cv.circle(ex, 452, 11, INK)
        # mitten hand gripping under the board
        cv.outlined_ellipse(hx, 256, 34, 27, metal, ow=6)
        cv.arc(hx, 250, 20, 15, 200, 340, 6, (170, 160, 142))
        blob(cv, ex + 6, 430, 22, 13, FLOUR, 0.85, rng)

    # stubby legs and shoes on the counter
    for lx in (446, 578):
        cv.rrect(lx - 26, 812, 52, 58, 16, teal_dark)
        cv.outlined_ellipse(lx, 884, 56, 24, (206, 84, 66), ow=6)
        cv.ellipse(lx - 18, 874, 22, 9, (255, 255, 250), alpha=0.55)

    # round enamel body
    cv.outlined_rrect(362, 556, 300, 282, 96, teal, ow=7)
    cv.ellipse(438, 640, 66, 110, (255, 255, 250), alpha=0.20, rot=0.25)
    cv.ellipse(612, 786, 60, 66, (20, 90, 88), alpha=0.35)
    # chest gauge + buttons peeking above the apron
    cv.outlined_ellipse(512, 606, 30, 30, CREAM, ow=5)
    cv.arc(512, 606, 20, 20, 180, 360, 5, (206, 84, 66))
    cv.line((512, 606), (526, 590), 6, INK)
    cv.circle(512, 606, 5, INK)

    # apron, generously flour-dusted
    apron = [(428, 648), (596, 648), (628, 826), (396, 826)]
    cv.stroke(apron, 12, INK, closed=True)
    cv.poly(apron, (253, 248, 238))
    cv.line((428, 648), (596, 648), 10, (222, 214, 196))
    cv.rrect(468, 748, 88, 58, 12, (236, 226, 204))
    cv.arc(512, 756, 44, 16, 0, 180, 6, (190, 176, 148))
    cv.stroke([(468, 760), (468, 794), (480, 806), (544, 806), (556, 794),
               (556, 760)], 5, (190, 176, 148))
    # a wooden spoon tucked in the pocket
    cv.line((548, 752), (574, 696), 11, (170, 112, 64))
    cv.outlined_ellipse(578, 684, 17, 23, (196, 138, 86), ow=5, rot=0.4)
    # flour smudges sit on the apron edges, leaving pocket and spoon readable
    for (fx, fy, frx, fry) in ((448, 696, 34, 20), (584, 724, 26, 15),
                               (438, 800, 30, 15), (596, 802, 28, 14),
                               (512, 664, 44, 13)):
        blob(cv, fx, fy, frx, fry, (238, 232, 218), 0.95, rng)
    blob(cv, 404, 612, 30, 18, FLOUR, 0.8, rng)
    blob(cv, 630, 640, 26, 16, FLOUR, 0.8, rng)

    # neck ring, then the dome head
    cv.rrect(468, 528, 88, 40, 14, (255, 196, 92))
    cv.line((468, 548), (556, 548), 6, (206, 150, 58))
    cv.outlined_ellipse(512, 432, 178, 152, metal, ow=7)
    cv.ellipse(424, 366, 62, 40, (255, 255, 255), alpha=0.65, rot=-0.5)
    # ear caps
    for ex in (336, 688):
        cv.outlined_ellipse(ex, 448, 26, 38, (255, 196, 92), ow=6)
        cv.circle(ex, 448, 10, (206, 120, 52))

    # face screen
    cv.outlined_rrect(398, 344, 228, 168, 74, (38, 48, 74), ow=6)
    cv.ellipse(462, 382, 62, 26, (255, 255, 255), alpha=0.14, rot=-0.35)
    glow = (255, 206, 92)
    # left eye: wide and shining
    cv.circle(464, 420, 30, glow, alpha=0.35)
    cv.circle(464, 420, 19, glow)
    cv.circle(470, 413, 7, (255, 252, 240))
    # right eye: squinting with pride
    cv.arc(562, 424, 24, 17, 195, 345, 11, glow)
    # proud little open smile
    cv.arc(512, 452, 30, 24, 15, 165, 10, glow)
    cv.ellipse(512, 476, 17, 10, (255, 150, 130))
    # rosy cheeks, one half-buried in flour
    cv.ellipse(428, 462, 24, 14, (255, 138, 128), alpha=0.85)
    cv.ellipse(596, 462, 24, 14, (255, 138, 128), alpha=0.85)
    blob(cv, 428, 458, 26, 15, FLOUR, 0.9, rng)
    blob(cv, 470, 348, 44, 15, FLOUR, 0.9, rng)
    blob(cv, 610, 372, 30, 18, FLOUR, 0.85, rng)
    blob(cv, 392, 500, 34, 17, FLOUR, 0.85, rng)

    # tiny chef hat, knocked sideways by the effort
    hat_cx, hat_cy, tilt = 448, 292, -0.32
    for (hx, hy, hr) in ((-52, 6, 40), (0, -22, 50), (54, 4, 42), (8, 14, 46)):
        px = hat_cx + hx * math.cos(tilt) - hy * math.sin(tilt)
        py = hat_cy + hx * math.sin(tilt) + hy * math.cos(tilt)
        cv.outlined_ellipse(px, py, hr, hr * 0.82, (253, 250, 242), ow=6,
                            rot=tilt)
    cv.rrect(hat_cx - 74, hat_cy + 26, 148, 40, 16, (246, 240, 228),
             rot=tilt)
    cv.stroke([(hat_cx - 74, hat_cy + 26), (hat_cx + 74, hat_cy + 26)],
              6, (214, 204, 184))
    blob(cv, hat_cx + 30, hat_cy - 34, 34, 17, FLOUR, 0.95, rng)
    # antenna with a cherry-red bulb, springing the other way
    cv.arc(596, 300, 44, 52, -95, 25, 8, INK)
    cv.outlined_ellipse(640, 252, 19, 19, (226, 74, 74), ow=5)
    cv.circle(633, 245, 6, (255, 255, 255), alpha=0.85)


def draw_loaf(cv, rng):
    # wooden board, tilted; the loaf is sliding toward the low edge
    board = [(262, 252), (762, 214), (772, 248), (272, 288)]
    cv.stroke(board, 13, INK, closed=True)
    cv.poly(board, (196, 138, 86))
    cv.poly([(262, 252), (762, 214), (766, 230), (266, 270)],
            (222, 168, 112))
    for t in (0.22, 0.48, 0.74):
        x = 262 + (762 - 262) * t
        y = 252 + (214 - 252) * t
        cv.line((x, y + 8), (x + 6, y + 30), 4, (160, 104, 62), alpha=0.7)
    blob(cv, 356, 252, 52, 11, FLOUR, 0.9, rng, rot=-0.08)
    blob(cv, 690, 226, 40, 9, FLOUR, 0.85, rng, rot=-0.08)

    # the lopsided sourdough: tall proud dome leaning left, right side
    # sagging down past the board edge like it might slide off
    loaf = [(312, 240), (310, 188), (340, 128), (404, 82), (484, 62),
            (562, 74), (630, 104), (682, 146), (716, 192), (734, 234),
            (728, 272), (694, 276), (664, 252), (600, 238), (500, 232),
            (404, 240), (344, 248)]
    cv.stroke(loaf, 14, INK, closed=True)
    cv.poly(loaf, (214, 138, 66))
    # baked shading: pale belly, deep golden crown, dark sagging toe
    cv.ellipse(496, 224, 186, 34, (238, 184, 112), alpha=0.85, rot=-0.03)
    cv.ellipse(478, 108, 162, 50, (186, 104, 44), alpha=0.75, rot=-0.06)
    cv.ellipse(408, 98, 92, 34, (226, 156, 78), alpha=0.9, rot=-0.14)
    cv.ellipse(706, 238, 30, 38, (168, 88, 38), alpha=0.85)
    cv.ellipse(348, 176, 32, 54, (240, 190, 120), alpha=0.8, rot=0.3)
    # flour dusting across the crown
    blob(cv, 458, 82, 92, 23, FLOUR, 0.92, rng, rot=-0.07)
    blob(cv, 580, 104, 56, 17, FLOUR, 0.85, rng, rot=0.1)
    blob(cv, 372, 120, 40, 15, FLOUR, 0.8, rng, rot=-0.3)
    # scoring slashes, opening like a grin
    for (sx, sy, srot) in ((398, 136, -0.5), (496, 120, -0.35),
                           (592, 140, -0.15)):
        cv.arc(sx, sy, 54, 21, 200, 340, 16, (146, 78, 34), rot=srot)
        cv.arc(sx, sy - 4, 54, 21, 205, 335, 10, (250, 226, 178), rot=srot)
    # a crumb escaping over the edge
    cv.circle(756, 286, 10, (214, 138, 66))
    cv.circle(742, 322, 7, (226, 156, 78))
    cv.circle(762, 352, 5, (238, 184, 112))


def draw_air(cv, rng):
    # flour still hanging in the air from the great battle
    for _ in range(150):
        x = rng.uniform(40, 984)
        y = rng.uniform(60, 830)
        r = rng.uniform(2.0, 6.5)
        cv.circle(x, y, r, FLOUR, alpha=rng.uniform(0.35, 0.9))
    for (px, py, pr) in ((250, 560, 34), (782, 520, 38), (700, 356, 28),
                         (318, 356, 25), (640, 640, 25)):
        blob(cv, px, py, pr, pr * 0.62, FLOUR, 0.32, rng)
        blob(cv, px, py, pr * 0.62, pr * 0.4, FLOUR, 0.45, rng)
    # pride sparkles and one small heart over the loaf
    for (sx, sy, sr, col) in ((238, 150, 26, (255, 196, 92)),
                              (806, 140, 30, (255, 196, 92)),
                              (862, 300, 20, (255, 170, 120)),
                              (168, 640, 20, (255, 196, 92)),
                              (512, 44, 22, (255, 220, 130))):
        sparkle(cv, sx, sy, sr, col)
    heart(cv, 820, 210, 30, (238, 102, 110))
    heart(cv, 196, 250, 20, (244, 138, 140))
    # gentle warm shading in the corners to keep the eye on the robot
    for (vx, vy) in ((0, 0), (1024, 0), (0, 1024), (1024, 1024)):
        cv.ellipse(vx, vy, 340, 300, (140, 78, 38), alpha=0.13)


def render():
    rng = random.Random(20261214)
    cv = Canvas()
    draw_kitchen(cv, rng)
    draw_flour_bag(cv, rng)
    draw_props_right(cv, rng)
    draw_robot(cv, rng)
    draw_loaf(cv, rng)
    draw_air(cv, rng)
    # box-downsample SS x SS blocks to the final size
    out = bytearray(SIZE * SIZE * 3)
    src = cv.buf
    for y in range(SIZE):
        for x in range(SIZE):
            acc = [0, 0, 0]
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    acc[0] += src[i]
                    acc[1] += src[i + 1]
                    acc[2] += src[i + 2]
            j = (y * SIZE + x) * 3
            n = SS * SS
            out[j] = acc[0] // n
            out[j + 1] = acc[1] // n
            out[j + 2] = acc[2] // n
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(png_bytes(render()))
    os.chmod(path, 0o644)


if __name__ == "__main__":
    main()
