#!/usr/bin/env python3
"""Snowman on his first beach job: a melting ice-cream seller.

Draws one original 1024x1024 family-friendly picture with a small
flat-shape rasteriser (2x supersampling, box downsample) and writes it
as a PNG to /output/entry.png (or argv[1]).  Standard library only,
deterministic, no network, no input files.
"""
import math
import os
import struct
import sys
import zlib

S = 2                      # supersampling factor
W = H = 1024 * S
buf = bytearray(W * H * 3)


def hx(c):
    return (int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16))


def px(x, y, col, a=1.0):
    if 0 <= x < W and 0 <= y < H:
        i = (y * W + x) * 3
        if a >= 1.0:
            buf[i:i + 3] = bytes(col)
        else:
            buf[i] = int(buf[i] * (1 - a) + col[0] * a)
            buf[i + 1] = int(buf[i + 1] * (1 - a) + col[1] * a)
            buf[i + 2] = int(buf[i + 2] * (1 - a) + col[2] * a)


def rect(x0, y0, x1, y1, col, a=1.0):
    col = hx(col)
    xa, xb = max(0, int(x0 * S)), min(W, int(x1 * S))
    for y in range(max(0, int(y0 * S)), min(H, int(y1 * S))):
        i = (y * W + xa) * 3
        if a >= 1.0:
            buf[i:i + (xb - xa) * 3] = bytes(col) * (xb - xa)
        else:
            for x in range(xa, xb):
                px(x, y, col, a)


def ellipse(cx, cy, rx, ry, col, a=1.0, y0=None, y1=None):
    col = hx(col)
    top = cy - ry if y0 is None else max(cy - ry, y0)
    bot = cy + ry if y1 is None else min(cy + ry, y1)
    for yy in range(int(top * S), int(bot * S) + 1):
        t = ((yy / S - cy) / ry) ** 2
        if t >= 1:
            continue
        dx = rx * math.sqrt(1 - t)
        xa, xb = max(0, int((cx - dx) * S)), min(W, int((cx + dx) * S))
        i = (yy * W + xa) * 3
        if a >= 1.0:
            buf[i:i + (xb - xa) * 3] = bytes(col) * (xb - xa)
        else:
            for x in range(xa, xb):
                px(x, yy, col, a)


def circle(cx, cy, r, col, a=1.0):
    ellipse(cx, cy, r, r, col, a)


def poly(points, col, a=1.0):
    col = hx(col)
    ys = [p[1] for p in points]
    n = len(points)
    for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
        y = yy / S
        nodes = []
        for i in range(n):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for k in range(0, len(nodes) - 1, 2):
            xa = max(0, int(nodes[k] * S))
            xb = min(W, int(nodes[k + 1] * S))
            i = (yy * W + xa) * 3
            if a >= 1.0:
                buf[i:i + (xb - xa) * 3] = bytes(col) * (xb - xa)
            else:
                for x in range(xa, xb):
                    px(x, yy, col, a)


def line(x1, y1, x2, y2, w, col, a=1.0):
    """Thick round-capped segment."""
    col = hx(col)
    r = w / 2
    xa, xb = int((min(x1, x2) - r) * S), int((max(x1, x2) + r) * S)
    ya, yb = int((min(y1, y2) - r) * S), int((max(y1, y2) + r) * S)
    dx, dy = x2 - x1, y2 - y1
    ll = dx * dx + dy * dy or 1
    for yy in range(max(0, ya), min(H, yb) + 1):
        y = yy / S
        for xx in range(max(0, xa), min(W, xb) + 1):
            x = xx / S
            t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / ll))
            if (x - x1 - t * dx) ** 2 + (y - y1 - t * dy) ** 2 <= r * r:
                px(xx, yy, col, a)


def path(points, w, col, a=1.0):
    for i in range(len(points) - 1):
        line(points[i][0], points[i][1], points[i + 1][0],
             points[i + 1][1], w, col, a)


def arc(cx, cy, rx, ry, a0, a1, w, col, a=1.0):
    pts = []
    steps = max(8, int(abs(a1 - a0) * 24))
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
    path(pts, w, col, a)


def bez(p0, p1, p2, p3, w, col, a=1.0):
    pts = []
    for i in range(41):
        t = i / 40
        u = 1 - t
        pts.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    path(pts, w, col, a)


def drop(cx, cy, r, col, a=1.0):
    poly([(cx, cy - r * 1.9), (cx - r * 0.72, cy + r * 0.25),
          (cx + r * 0.72, cy + r * 0.25)], col, a)
    circle(cx, cy + r * 0.35, r * 0.78, col, a)


def background():
    # sky gradient
    top, bot = hx("#5fcbe8"), hx("#d9f6ef")
    for y in range(int(470 * S)):
        t = y / (470 * S)
        col = bytes(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        buf[y * W * 3:(y + 1) * W * 3] = col * W
    # smug sun, top right, with triangular rays
    for k in range(12):
        a = k * math.pi / 6 + 0.13
        a2 = a + 0.16
        poly([(872 + 108 * math.cos(a), 148 + 108 * math.sin(a)),
              (872 + 168 * math.cos(a + 0.08), 148 + 168 * math.sin(a + 0.08)),
              (872 + 108 * math.cos(a2), 148 + 108 * math.sin(a2))], "#ffb703")
    circle(872, 148, 104, "#ffd23f")
    circle(872, 148, 92, "#ffe066")
    # sunglasses + smirk: the sun knows exactly what it is doing
    ellipse(838, 138, 30, 20, "#264653")
    ellipse(908, 138, 30, 20, "#264653")
    line(866, 132, 882, 132, 8, "#264653")
    line(812, 128, 780, 112, 8, "#264653")
    line(934, 128, 966, 112, 8, "#264653")
    arc(876, 176, 34, 22, 0.25, 2.35, 8, "#b5651d")
    ellipse(800, 182, 17, 10, "#ff9e7d", 0.8)
    ellipse(950, 182, 17, 10, "#ff9e7d", 0.8)
    # clouds
    for cx, cy, r in [(150, 108, 46), (205, 92, 58), (262, 112, 42),
                      (520, 76, 34), (566, 64, 42), (610, 80, 30)]:
        ellipse(cx, cy, r * 1.25, r * 0.62, "#ffffff", 0.95)
    # distant sailboat, kept clear of the snowman's thumbs-up
    poly([(36, 452), (90, 452), (78, 470), (48, 470)], "#e63946")
    poly([(63, 448), (63, 398), (92, 448)], "#ffffff")
    poly([(58, 448), (58, 410), (36, 448)], "#ffd6a5")
    # sea
    rect(0, 462, 1024, 628, "#17a2b8")
    rect(0, 462, 1024, 486, "#48cae4")
    for cx, cy, r in [(90, 540, 52), (300, 572, 64), (560, 536, 48),
                      (820, 578, 70), (160, 604, 58), (700, 606, 52)]:
        arc(cx, cy, r, r * 0.30, math.pi * 1.08, math.pi * 1.92, 7,
            "#caf0f8", 0.85)
    # sand
    rect(0, 616, 1024, 1024, "#f7d08a")
    ellipse(512, 640, 640, 52, "#fbe3ae")
    for cx, cy in [(80, 760), (180, 940), (940, 900), (860, 980),
                   (60, 880), (660, 960), (980, 760), (420, 985)]:
        ellipse(cx, cy, 26, 7, "#eab676", 0.7)
    # starfish and shells
    for k in range(5):
        a = -math.pi / 2 + k * 2 * math.pi / 5
        line(112, 842, 112 + 34 * math.cos(a), 842 + 34 * math.sin(a),
             17, "#ff7b54")
    circle(112, 842, 13, "#ff9e6d")
    for cx, cy, col in [(196, 902, "#ffb3c6"), (916, 842, "#cdb4db"),
                        (70, 972, "#ffc8dd")]:
        ellipse(cx, cy, 24, 16, col)
        arc(cx, cy + 4, 15, 10, math.pi, 2 * math.pi, 4, "#ffffff", 0.8)


def cone(cx, cy, scale, scoop, drip=True):
    """Ice-cream cone: tip down, scoop centred at (cx, cy)."""
    poly([(cx - 26 * scale, cy + 22 * scale), (cx + 26 * scale, cy + 22 * scale),
          (cx, cy + 92 * scale)], "#d99a4e")
    for t in (-0.55, 0.0, 0.55):
        line(cx + t * 34 * scale, cy + 30 * scale,
             cx + t * 10 * scale, cy + 76 * scale, 4 * scale, "#b97a33", 0.75)
    circle(cx, cy, 34 * scale, scoop)
    circle(cx - 24 * scale, cy + 18 * scale, 17 * scale, scoop)
    circle(cx + 24 * scale, cy + 18 * scale, 17 * scale, scoop)
    ellipse(cx - 12 * scale, cy - 14 * scale, 13 * scale, 8 * scale,
            "#ffffff", 0.55)
    if drip:
        drop(cx + 20 * scale, cy + 42 * scale, 8 * scale, scoop)


def cart():
    # ground shadow
    ellipse(782, 884, 215, 30, "#d9a05b", 0.55)
    # awning poles
    line(640, 470, 640, 700, 13, "#8d6e63")
    line(936, 470, 936, 700, 13, "#8d6e63")
    # cart body
    rect(618, 640, 958, 838, "#fff6e9")
    rect(618, 640, 958, 676, "#2a9d8f")
    for x in range(618, 958, 68):
        rect(x, 676, x + 34, 838, "#ffe8d6")
    rect(618, 806, 958, 838, "#e63946")
    # big cone emblem on the front (no words needed)
    cone(788, 724, 0.78, "#ff8fab")
    # counter and tubs of scoops
    rect(600, 612, 976, 646, "#264653")
    for cx, col in [(664, "#ff8fab"), (742, "#90e0a8"), (820, "#ffd93d"),
                    (898, "#b388ff")]:
        poly([(cx - 34, 612), (cx + 34, 612), (cx + 26, 646),
              (cx - 26, 646)], "#e9ecef")
        circle(cx - 17, 606, 19, col)
        circle(cx + 15, 602, 21, col)
        circle(cx, 588, 20, col)
        drop(cx + 26, 626, 7, col)
    # striped scalloped awning
    for i in range(8):
        x = 596 + i * 52
        col = "#e63946" if i % 2 == 0 else "#fff6e9"
        poly([(x, 392), (x + 52, 392), (x + 66, 486), (x - 14, 486)], col)
        circle(x + 26, 486, 26, col)
    rect(596, 372, 1012, 396, "#c1121f")
    # thermometer nailed to the pole: red at the top
    rect(922, 500, 946, 606, "#ffffff")
    rect(929, 516, 939, 592, "#e63946")
    circle(934, 600, 15, "#e63946")
    for y in (522, 544, 566):
        line(946, y, 958, y, 5, "#264653")
    # wheels
    for cx in (676, 892):
        circle(cx, 862, 40, "#264653")
        circle(cx, 862, 24, "#e9ecef")
        circle(cx, 862, 9, "#e63946")
    # seagull on the awning, already served, wearing sunglasses
    ellipse(690, 340, 52, 30, "#ffffff")
    circle(738, 318, 24, "#ffffff")
    poly([(758, 314), (792, 324), (758, 332)], "#ffb703")
    ellipse(742, 312, 13, 9, "#264653")
    arc(688, 338, 34, 18, 0.15, 2.9, 7, "#ced4da")
    line(676, 366, 676, 384, 6, "#ffb703")
    line(700, 366, 700, 384, 6, "#ffb703")
    cone(796, 348, 0.42, "#90e0a8")


def snowman():
    # the puddle he is bravely not standing in, allegedly
    ellipse(348, 902, 248, 48, "#7fd4e8")
    ellipse(348, 894, 205, 36, "#a9e6f5")
    arc(250, 902, 62, 14, 0.1, math.pi - 0.1, 6, "#ffffff", 0.8)
    arc(452, 916, 76, 16, 0.1, math.pi - 0.1, 6, "#ffffff", 0.7)
    circle(150, 884, 16, "#a9e6f5")
    circle(560, 884, 13, "#a9e6f5")
    # slumping body: three spheres, each a little lower than it should be
    ellipse(348, 772, 188, 138, "#eaf7fb")
    ellipse(348, 772, 188, 138, "#ffffff", y0=700)
    ellipse(348, 604, 142, 122, "#eaf7fb")
    ellipse(348, 604, 142, 122, "#ffffff", y0=540)
    ellipse(356, 424, 112, 104, "#eaf7fb")
    ellipse(356, 424, 112, 104, "#ffffff", y0=366)
    # melt drips running down head and belly
    for cx, cy, r in [(262, 452, 15), (452, 440, 13), (238, 640, 16),
                      (462, 628, 14), (300, 852, 17), (420, 846, 14)]:
        drop(cx, cy, r, "#ffffff")
        drop(cx, cy, r * 0.55, "#d8f3fa")
    # one coal button has given up and slid down, leaving a trail
    bez((348, 640), (366, 690), (338, 720), (372, 766), 9, "#bde6f2")
    circle(348, 566, 13, "#264653")
    circle(348, 622, 13, "#264653")
    circle(376, 774, 13, "#264653")
    # apron with a blank first-day badge
    poly([(282, 556), (414, 556), (448, 716), (248, 716)], "#fff1f2")
    for x in (300, 348, 396):
        line(x, 566, x + (x - 348) * 0.35, 724, 13, "#ffb3c6")
    rect(392, 584, 438, 622, "#ffd93d")
    circle(415, 603, 10, "#e63946")
    # bow tie
    poly([(348, 516), (306, 496), (306, 538)], "#e63946")
    poly([(348, 516), (390, 496), (390, 538)], "#e63946")
    circle(348, 516, 13, "#c1121f")
    # left stick arm: a big brave thumbs-up
    line(228, 596, 132, 500, 17, "#7f5539")
    line(132, 500, 104, 452, 13, "#7f5539")
    line(132, 500, 158, 462, 13, "#7f5539")
    line(158, 462, 196, 470, 13, "#7f5539")
    # white glove so the thumbs-up reads at a glance
    circle(128, 478, 30, "#ffffff")
    ellipse(112, 438, 15, 30, "#ffffff")
    arc(128, 478, 30, 30, 0.4, 5.6, 5, "#bde6f2")
    # right stick arm holding the tray out to the customer
    line(472, 600, 586, 566, 17, "#7f5539")
    line(586, 566, 612, 536, 12, "#7f5539")
    line(586, 566, 620, 566, 12, "#7f5539")
    # tray of three cones, carefully shaded by a tiny umbrella.
    # The umbrella covers the ice cream. It does not cover him.
    ellipse(592, 548, 96, 15, "#adb5bd")
    ellipse(592, 542, 96, 15, "#e9ecef")
    cone(528, 486, 0.62, "#ff8fab")
    cone(592, 472, 0.68, "#ffd93d")
    cone(656, 486, 0.62, "#90e0a8")
    line(592, 532, 592, 398, 9, "#264653")
    for i in range(6):
        x = 478 + i * 38
        col = "#2a9d8f" if i % 2 == 0 else "#fff6e9"
        poly([(592, 356), (x, 424), (x + 38, 424)], col)
        circle(x + 19, 424, 19, col)
    circle(592, 350, 10, "#e63946")
    # face: eyes flicking sideways at the sun, grin holding firm
    circle(318, 412, 15, "#264653")
    circle(388, 412, 15, "#264653")
    circle(326, 406, 5, "#ffffff")
    circle(396, 406, 5, "#ffffff")
    arc(316, 384, 24, 13, math.pi * 1.12, math.pi * 1.82, 8, "#264653")
    arc(390, 384, 24, 13, math.pi * 1.18, math.pi * 1.88, 8, "#264653")
    # carrot nose, drooping in the heat
    poly([(344, 420), (492, 478), (346, 466)], "#fb8500")
    line(392, 440, 398, 456, 6, "#d96c00")
    line(428, 452, 432, 464, 6, "#d96c00")
    # brave grin, one corner wobbling
    arc(344, 452, 52, 38, 0.30, 2.55, 9, "#264653")
    ellipse(272, 462, 24, 14, "#ffb3c6", 0.9)
    ellipse(436, 462, 22, 13, "#ffb3c6", 0.9)
    # sweat drops and steam curls
    drop(238, 386, 14, "#48cae4")
    drop(486, 372, 12, "#48cae4")
    drop(214, 462, 11, "#48cae4")
    for cx in (300, 368, 428):
        bez((cx, 306), (cx - 26, 272), (cx + 26, 244), (cx - 6, 208),
            9, "#ffffff", 0.85)
    # oversized first-day cap, sliding over one eye
    ellipse(340, 330, 104, 58, "#2a9d8f", y1=344)
    poly([(238, 338), (452, 318), (486, 348), (268, 372)], "#1d7874")
    circle(340, 278, 17, "#ffd93d")
    circle(340, 306, 9, "#fff6e9")


def crab():
    # first customer, coin ready, not mentioning the puddle
    ellipse(548, 934, 96, 20, "#d9a05b", 0.55)
    for sx in (-1, 1):
        for k in range(3):
            line(548 + sx * 52, 916 + k * 8, 548 + sx * (96 + k * 8),
                 934 + k * 10, 11, "#e76f51")
        circle(548 + sx * 84, 862, 30, "#e76f51")
        poly([(548 + sx * 84, 862), (548 + sx * 118, 830),
              (548 + sx * 112, 872)], "#f4845f")
    ellipse(548, 902, 72, 46, "#f4845f")
    ellipse(548, 890, 56, 34, "#f7a072")
    line(526, 866, 520, 834, 9, "#e76f51")
    line(570, 866, 576, 834, 9, "#e76f51")
    circle(520, 826, 15, "#ffffff")
    circle(576, 826, 15, "#ffffff")
    circle(524, 822, 7, "#264653")
    circle(580, 822, 7, "#264653")
    arc(548, 898, 24, 15, 0.25, math.pi - 0.25, 7, "#9c3d1e")
    ellipse(508, 902, 13, 8, "#ffb3c6", 0.9)
    ellipse(588, 902, 13, 8, "#ffb3c6", 0.9)
    # the coin, held high
    circle(636, 828, 24, "#ffd93d")
    circle(636, 828, 17, "#ffe066")
    arc(636, 828, 10, 10, 0, 2 * math.pi, 5, "#e0a800")


def save(path):
    raw = bytearray()
    for y in range(1024):
        raw.append(0)
        for x in range(1024):
            acc = [0, 0, 0]
            for dy in range(S):
                i = ((y * S + dy) * W + x * S) * 3
                for dx in range(S):
                    j = i + dx * 3
                    acc[0] += buf[j]
                    acc[1] += buf[j + 1]
                    acc[2] += buf[j + 2]
            raw += bytes((acc[0] // 4, acc[1] // 4, acc[2] // 4))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    background()
    cart()
    snowman()
    crab()
    save(sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png")


if __name__ == "__main__":
    main()
