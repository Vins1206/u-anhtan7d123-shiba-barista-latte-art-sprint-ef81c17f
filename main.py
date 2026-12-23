"""Shiba Barista Latte Art Sprint entry.

Pure-stdlib procedural illustration: a focused Shiba Inu barista pouring
latte art into a ceramic cup. Renders at 2x and box-downsamples to a
1024x1024 PNG written to /output/entry.png. Deterministic: every run
produces byte-identical output.
"""

import math
import os
import struct
import zlib

SIZE = 1024
SS = 2  # supersampling factor for anti-aliasing
W = SIZE * SS

# Palette (warm cafe, teal accents)
INK = (89, 51, 31)
CREAM = (255, 243, 221)
PAPER = (255, 250, 238)
ORANGE = (222, 133, 47)
ORANGE_D = (196, 106, 33)
ORANGE_L = (240, 164, 82)
TEAL = (31, 111, 107)
TEAL_D = (22, 84, 82)
TEAL_L = (64, 148, 141)
BROWN = (101, 58, 33)
COFFEE = (122, 72, 40)
COFFEE_D = (92, 50, 27)
PINK = (244, 166, 152)
STEEL = (196, 205, 212)
STEEL_D = (140, 154, 166)
STEEL_L = (232, 238, 242)
WOOD = (166, 108, 62)
WOOD_D = (132, 80, 42)
WOOD_L = (196, 138, 84)


def _blend(dst, i, color):
    a = color[3] / 255.0
    dst[i] = int(dst[i] * (1 - a) + color[0] * a)
    dst[i + 1] = int(dst[i + 1] * (1 - a) + color[1] * a)
    dst[i + 2] = int(dst[i + 2] * (1 - a) + color[2] * a)


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * W * 3)

    def _span(self, x0, x1, y, color):
        if y < 0 or y >= W:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if len(color) == 3 or color[3] >= 255:
            self.buf[base:base + n * 3] = bytes(color[:3]) * n
        else:
            for k in range(n):
                _blend(self.buf, base + k * 3, color)

    def gradient_rect(self, x, y, w, h, top, bottom):
        x0, y0 = int(x * SS), int(y * SS)
        x1, y1 = int((x + w) * SS), int((y + h) * SS)
        span = max(1, y1 - y0)
        for yy in range(max(0, y0), min(W, y1)):
            t = (yy - y0) / span
            c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self._span(x0, x1 - 1, yy, c)

    def polygon(self, points, color):
        pts = [(p[0] * SS, p[1] * SS) for p in points]
        ys = [p[1] for p in pts]
        y_lo = max(0, int(math.floor(min(ys))))
        y_hi = min(W - 1, int(math.ceil(max(ys))))
        n = len(pts)
        for y in range(y_lo, y_hi + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    nodes.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(int(math.ceil(nodes[i] - 0.5)),
                           int(math.floor(nodes[i + 1] - 0.5)), y, color)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        steps = 72
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(steps):
            t = 2 * math.pi * i / steps
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.polygon(pts, color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def rrect(self, x, y, w, h, r, color, rot=0.0):
        pts = []
        corners = [(x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                    (x + r, y + h - r, 90), (x + r, y + r, 180)]
        for cx, cy, start in corners:
            for i in range(9):
                t = math.radians(start + i * 11.25)
                pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        if rot:
            mx, my = x + w / 2, y + h / 2
            a = math.radians(rot)
            ca, sa = math.cos(a), math.sin(a)
            pts = [(mx + (px - mx) * ca - (py - my) * sa,
                    my + (px - mx) * sa + (py - my) * ca) for px, py in pts]
        self.polygon(pts, color)

    def _disc(self, cx, cy, r, color):
        cx, cy, r = cx * SS, cy * SS, r * SS
        y_lo = max(0, int(cy - r))
        y_hi = min(W - 1, int(cy + r))
        for y in range(y_lo, y_hi + 1):
            dy = y + 0.5 - cy
            if abs(dy) >= r:
                continue
            dx = math.sqrt(r * r - dy * dy)
            self._span(int(cx - dx), int(cx + dx), y, color)

    def stroke(self, points, width, color, closed=False):
        pts = list(points)
        if closed and pts:
            pts.append(pts[0])
        r = width / 2
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dist = math.hypot(x2 - x1, y2 - y1)
            steps = max(1, int(dist / max(1.0, r * 0.6)))
            for s in range(steps + 1):
                t = s / steps
                self._disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color)

    def ellipse_outline(self, cx, cy, rx, ry, width, color, rot=0.0,
                        start=0.0, end=360.0):
        steps = max(8, int(abs(end - start) / 4))
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(steps + 1):
            t = math.radians(start + (end - start) * i / steps)
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.stroke(pts, width, color)

    def curve(self, p0, p1, p2, p3, width, color):
        pts = []
        for i in range(41):
            t = i / 40
            mt = 1 - t
            x = (mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0]
                 + 3 * mt * t * t * p2[0] + t ** 3 * p3[0])
            y = (mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1]
                 + 3 * mt * t * t * p2[1] + t ** 3 * p3[1])
            pts.append((x, y))
        self.stroke(pts, width, color)
        return pts


FONT = {
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", ".#.#."],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "&": [".##..", "#..#.", "#.#..", ".#...", "#.#.#", "#..#.", ".##.#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    " ": ["....."] * 7,
}


def draw_text(cv, text, x, y, cell, color):
    cx = x
    for ch in text:
        glyph = FONT[ch]
        for row, line in enumerate(glyph):
            for col, mark in enumerate(line):
                if mark == "#":
                    cv.rrect(cx + col * cell, y + row * cell,
                             cell * 0.98, cell * 0.98, cell * 0.16, color)
        cx += cell * 5.7


def paw_print(cv, cx, cy, scale, color):
    cv.ellipse(cx, cy + 10 * scale, 17 * scale, 13 * scale, color)
    for dx, dy in [(-20, -6), (-7, -14), (7, -14), (20, -6)]:
        cv.ellipse(cx + dx * scale, cy + dy * scale,
                   7 * scale, 9 * scale, color)


def draw_background(cv):
    cv.gradient_rect(0, 0, SIZE, SIZE, (250, 231, 199), (238, 196, 152))
    # soft bokeh
    for cx, cy, r, a in [(120, 130, 55, 46), (920, 300, 70, 40),
                         (860, 120, 38, 52), (70, 420, 44, 38),
                         (960, 560, 52, 34), (210, 60, 30, 55)]:
        cv.circle(cx, cy, r, (255, 248, 226, a))
    # arched window, left
    cv.rrect(56, 120, 210, 430, 100, TEAL_D)
    cv.rrect(72, 136, 178, 398, 86, (255, 224, 168))
    cv.polygon([(92, 500), (168, 300), (214, 300), (140, 500)],
               (255, 240, 205, 120))
    cv.stroke([(161, 140), (161, 530)], 10, TEAL_D)
    cv.stroke([(76, 330), (246, 330)], 10, TEAL_D)
    cv.circle(205, 215, 30, (255, 244, 200))
    # hanging lamps, clear of the ears and the sign
    for lx in (322, 545):
        cv.stroke([(lx, 0), (lx, 66)], 6, INK)
        cv.polygon([(lx - 48, 112), (lx + 48, 112), (lx + 22, 62),
                    (lx - 22, 62)], TEAL)
        cv.stroke([(lx - 48, 112), (lx + 48, 112)], 7, INK)
        cv.circle(lx, 122, 16, (255, 226, 150))
        cv.circle(lx, 122, 32, (255, 230, 160, 60))
    # sign board, top right, clear of the ear tip
    cv.rrect(640, 40, 344, 104, 18, TEAL_D)
    cv.rrect(652, 52, 320, 80, 12, TEAL)
    draw_text(cv, "PAWS & POUR", 664, 66, 5.0, CREAM)
    paw_print(cv, 812, 122, 0.5, (255, 243, 221, 190))
    # shelf with cups, right wall
    cv.rrect(806, 452, 196, 16, 7, WOOD_D)
    for i, col in enumerate([TEAL_L, (214, 120, 92), CREAM]):
        x = 828 + i * 62
        cv.rrect(x, 414, 42, 38, 8, col)
        cv.ellipse_outline(x + 48, 433, 11, 13, 6, col, start=-80, end=80)
    # wall wainscot line
    cv.gradient_rect(0, 700, SIZE, 70, (242, 205, 162), (236, 192, 146))


def draw_counter(cv):
    # counter surface in perspective, front edge at the bottom
    cv.polygon([(0, 768), (SIZE, 768), (SIZE, SIZE), (0, SIZE)], WOOD)
    cv.gradient_rect(0, 768, SIZE, 256, WOOD_L, WOOD_D)
    cv.stroke([(0, 768), (SIZE, 768)], 8, WOOD_D)
    for y, wdt in [(828, 5), (898, 6), (972, 7)]:
        cv.stroke([(0, y), (SIZE, y)], wdt, (146, 90, 48, 160))
    for x in (140, 420, 700, 930):
        cv.stroke([(x, 776), (x - 60, SIZE)], 4, (146, 90, 48, 110))


def draw_shiba(cv):
    # curled tail, left of body
    cv.circle(196, 672, 74, ORANGE_D)
    cv.circle(196, 672, 74, ORANGE)
    cv.ellipse_outline(196, 672, 74, 74, 7, INK)
    cv.circle(196, 672, 44, CREAM)
    cv.circle(214, 656, 26, ORANGE_L)

    # body behind the counter
    cv.ellipse(438, 716, 252, 238, ORANGE)
    cv.ellipse_outline(438, 716, 252, 238, 7, INK, start=180, end=360)
    # shirt
    cv.ellipse(438, 690, 196, 196, PAPER)
    # apron
    apron = [(322, 566), (554, 566), (592, 800), (284, 800)]
    cv.polygon(apron, TEAL)
    cv.stroke(apron + [apron[0]], 7, INK)
    cv.polygon([(322, 566), (400, 566), (386, 800), (284, 800)], TEAL_L)
    # apron straps
    cv.stroke([(348, 572), (322, 492)], 26, TEAL_D)
    cv.stroke([(528, 572), (556, 492)], 26, TEAL_D)
    # apron pocket + paw logo + name tag
    cv.rrect(392, 690, 96, 74, 12, TEAL_D)
    cv.stroke([(392, 702), (488, 702)], 6, CREAM)
    paw_print(cv, 440, 632, 0.9, CREAM)
    cv.rrect(492, 596, 66, 34, 8, CREAM)
    cv.stroke([(504, 608), (546, 608)], 6, TEAL_D)
    cv.stroke([(504, 620), (536, 620)], 6, TEAL_D)

    # ears
    for ear, inner in [([(268, 300), (306, 96), (452, 212)],
                        [(316, 262), (338, 150), (416, 214)]),
                       ([(560, 196), (648, 84), (668, 292)],
                        [(584, 208), (632, 140), (638, 258)])]:
        cv.polygon(ear, ORANGE)
        cv.stroke(ear + [ear[0]], 7, INK)
        cv.polygon(inner, PINK)
    # head
    cv.ellipse(452, 382, 232, 202, ORANGE)
    cv.ellipse(420, 340, 196, 166, ORANGE_L)
    cv.ellipse_outline(452, 382, 232, 202, 7, INK)
    # cream cheeks and muzzle (shifted toward the cup)
    cv.ellipse(452, 470, 184, 128, CREAM)
    cv.ellipse(534, 474, 112, 80, PAPER)
    # barista cap between the ears
    cv.ellipse(452, 214, 158, 62, TEAL)
    cv.polygon([(294, 214), (610, 214), (610, 246), (294, 246)], TEAL)
    cv.stroke([(294, 246), (610, 246)], 7, INK)
    cv.ellipse(452, 196, 132, 48, TEAL_L)
    cv.ellipse(572, 250, 76, 20, TEAL_D, rot=7)  # brim toward the cup
    cv.ellipse_outline(572, 250, 76, 20, 5, INK, rot=7, start=0, end=180)
    paw_print(cv, 452, 206, 0.62, CREAM)

    # focused brows, gently angled down toward the pour
    cv.stroke([(336, 318), (418, 338)], 13, BROWN)
    cv.stroke([(572, 314), (500, 336)], 13, BROWN)
    # eyes locked down-right on the cup
    for ex, ey in [(382, 392), (536, 388)]:
        cv.ellipse(ex, ey, 30, 36, PAPER)
        cv.ellipse(ex + 9, ey + 12, 19, 24, (46, 30, 20))
        cv.circle(ex + 15, ey + 4, 6, (255, 255, 255))
        cv.ellipse_outline(ex, ey, 30, 36, 6, INK, start=180, end=360)
        # lowered lid = concentration
        cv.ellipse(ex, ey - 30, 32, 13, ORANGE_L)
        cv.stroke([(ex - 30, ey - 18), (ex + 30, ey - 22)], 7, INK)
    # nose, mouth, concentration tongue
    cv.ellipse(604, 446, 34, 25, (52, 34, 26))
    cv.ellipse(592, 437, 12, 8, (120, 92, 78))
    cv.curve((604, 470), (600, 492), (578, 500), (556, 494), 7, INK)
    cv.ellipse(548, 510, 20, 30, (242, 138, 150), rot=18)
    cv.stroke([(548, 492), (552, 526)], 5, (214, 102, 118))
    # blush
    cv.ellipse(322, 470, 40, 24, (244, 166, 152, 130))
    cv.ellipse(612, 506, 34, 20, (244, 166, 152, 110))
    # one bead of effort
    cv.ellipse(656, 330, 13, 20, (150, 205, 235))
    cv.circle(651, 322, 5, (235, 248, 255))


def _heart_shape(cv, cx, cy, size, color):
    flat = 0.58
    cv.ellipse(cx - size * 0.34, cy - size * 0.16 * flat,
               size * 0.37, size * 0.37 * flat, color)
    cv.ellipse(cx + size * 0.34, cy - size * 0.16 * flat,
               size * 0.37, size * 0.37 * flat, color)
    cv.polygon([(cx - size * 0.66, cy - size * 0.02),
                (cx + size * 0.66, cy - size * 0.02),
                (cx, cy + size * 0.78 * flat)], color)


def latte_heart(cv, cx, cy, size):
    """One tulip heart, flattened, with a coffee outline between layers."""
    _heart_shape(cv, cx, cy - 2, size * 1.18, COFFEE)
    _heart_shape(cv, cx, cy, size, CREAM)


def draw_pitcher_and_cup(cv):
    # right arm: rolled cream sleeve, then orange forearm to the handle
    cv.curve((556, 632), (648, 648), (716, 640), (764, 618), 80, INK)
    cv.curve((556, 632), (648, 648), (716, 640), (764, 618), 66, PAPER)
    cv.curve((748, 624), (796, 606), (828, 588), (854, 572), 64, INK)
    cv.curve((748, 624), (796, 606), (828, 588), (854, 572), 52, ORANGE)

    # saucer shadow + saucer
    cv.ellipse(706, 956, 248, 44, (110, 64, 34, 120))
    cv.ellipse(706, 942, 238, 46, CREAM)
    cv.ellipse_outline(706, 942, 238, 46, 6, INK)
    cv.ellipse(706, 938, 168, 32, (238, 222, 196))

    # cup handle (behind body edge)
    cv.ellipse_outline(884, 838, 66, 62, 30, TEAL_D, start=-95, end=95)
    cv.ellipse_outline(884, 838, 66, 62, 30, TEAL, start=-95, end=95)
    # cup body
    body = [(532, 748), (880, 748), (846, 902), (800, 934),
            (612, 934), (566, 902)]
    cv.polygon(body, TEAL)
    cv.polygon([(532, 748), (640, 748), (626, 934), (612, 934),
                (566, 902)], TEAL_L)
    cv.polygon([(800, 748), (880, 748), (846, 902), (800, 934)], TEAL_D)
    cv.stroke(body + [body[0]], 7, INK)
    paw_print(cv, 706, 846, 1.15, CREAM)
    # rim + coffee surface
    cv.ellipse(706, 748, 176, 54, TEAL_D)
    cv.ellipse_outline(706, 748, 176, 54, 7, INK)
    cv.ellipse(706, 748, 158, 45, COFFEE)
    cv.ellipse(706, 744, 140, 38, COFFEE_D)
    # tulip latte art: three stacked hearts, largest nearest the viewer
    latte_heart(cv, 706, 760, 66)
    latte_heart(cv, 706, 736, 48)
    latte_heart(cv, 706, 718, 32)
    cv.curve((706, 784), (704, 768), (708, 754), (706, 742), 6, CREAM)

    # short steam curls, left of the stream
    for sx, top in [(574, 632), (612, 614)]:
        cv.curve((sx, 696), (sx - 16, 670), (sx + 16, 652),
                 (sx - 3, top), 8, (255, 255, 255, 120))

    # milk pitcher, tilted, spout toward the cup
    cv.ellipse_outline(884, 566, 42, 56, 20, STEEL_D, start=-100, end=110)
    jug = [(668, 560), (716, 512), (842, 478), (884, 560),
           (856, 668), (740, 692), (684, 640)]
    cv.polygon(jug, STEEL)
    cv.polygon([(716, 512), (780, 496), (772, 686), (740, 692),
                (684, 640)], STEEL_L)
    cv.polygon([(842, 478), (884, 560), (856, 668), (806, 682)],
               STEEL_D)
    cv.stroke(jug + [jug[0]], 7, INK)
    # milk surface at the lip + spout
    cv.ellipse(752, 530, 36, 15, PAPER, rot=-24)
    cv.polygon([(668, 560), (636, 596), (676, 606)], STEEL)
    cv.stroke([(668, 560), (636, 596), (676, 606)], 6, INK)
    # paw gripping the handle
    cv.ellipse(884, 566, 42, 50, ORANGE, rot=18)
    cv.ellipse_outline(884, 566, 42, 50, 6, INK, rot=18)
    for dx in (-18, 0, 18):
        cv.stroke([(884 + dx, 532), (888 + dx, 560)], 6, INK)

    # the pour: a thin, steady stream into the rosetta's heart
    cv.polygon([(644, 592), (656, 596), (712, 724), (700, 728)], PAPER)
    cv.curve((650, 594), (668, 646), (692, 690), (706, 722), 7, PAPER)
    cv.circle(706, 726, 10, CREAM)


def draw_foreground(cv):
    # left paw steadying the saucer: rolled sleeve, orange forearm
    cv.curve((352, 742), (392, 806), (424, 850), (452, 880), 66, INK)
    cv.curve((352, 742), (392, 806), (424, 850), (452, 880), 54, PAPER)
    cv.curve((440, 868), (468, 894), (492, 910), (512, 920), 58, INK)
    cv.curve((440, 868), (468, 894), (492, 910), (512, 920), 46, ORANGE)
    cv.ellipse(528, 928, 52, 36, ORANGE, rot=-14)
    cv.ellipse_outline(528, 928, 52, 36, 6, INK, rot=-14)
    for dx in (-24, 0, 24):
        cv.stroke([(528 + dx, 906), (534 + dx, 930)], 6, INK)
    # scattered coffee beans
    for bx, by, rot in [(168, 952, 24), (238, 978, -18), (936, 962, 40),
                        (884, 992, -30), (120, 896, 55)]:
        cv.ellipse(bx, by, 26, 18, COFFEE_D, rot=rot)
        cv.ellipse_outline(bx, by, 26, 18, 4, INK, rot=rot)
        a = math.radians(rot)
        cv.stroke([(bx - 20 * math.cos(a), by - 20 * math.sin(a)),
                   (bx + 20 * math.cos(a), by + 20 * math.sin(a))],
                  5, (70, 38, 20))
    # small croissant plate, front left
    cv.ellipse(252, 884, 108, 30, CREAM)
    cv.ellipse_outline(252, 884, 108, 30, 6, INK)
    for i, (cx, cy, r) in enumerate([(196, 862, 30), (232, 848, 38),
                                     (272, 848, 38), (308, 862, 30)]):
        cv.circle(cx, cy, r, (216, 150, 76) if i % 2 else (198, 128, 60))
        cv.ellipse_outline(cx, cy, r, r, 5, BROWN, start=200, end=340)
        cv.ellipse_outline(cx, cy + 4, r * 0.62, r * 0.62, 5,
                           (170, 104, 48), start=210, end=330)


def render():
    cv = Canvas()
    draw_background(cv)
    draw_shiba(cv)
    draw_counter(cv)
    draw_pitcher_and_cup(cv)
    draw_foreground(cv)
    return cv.buf


def downsample(buf):
    out = bytearray(SIZE * SIZE * 3)
    stride = W * 3
    for y in range(SIZE):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        o = y * SIZE * 3
        for x in range(SIZE):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            j = o + x * 3
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4]
                          + buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5]
                          + buf[i1 + 2] + buf[i1 + 5]) >> 2
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    row = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += rgb[y * row:(y + 1) * row]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    data = png_bytes(downsample(render()))
    os.makedirs("/output", exist_ok=True)
    with open("/output/entry.png", "wb") as fh:
        fh.write(data)


if __name__ == "__main__":
    main()
