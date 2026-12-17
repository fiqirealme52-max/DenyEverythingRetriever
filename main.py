#!/usr/bin/env python3
"""Deny Everything: a proud golden retriever in an exploded sofa cushion."""
import math
import os
import random
import struct
import zlib

S = 2  # supersample factor: design at 1024, render at 2048
W = 1024 * S

OUTLINE = (43, 26, 14)
WALL = (251, 238, 205)
FLOOR = (232, 196, 143)
TEAL = (13, 110, 105)
TEAL_DARK = (8, 74, 72)
TEAL_LIGHT = (24, 145, 140)
TEAL_PALE = (64, 175, 166)
GOLD = (242, 174, 44)
GOLD_DARK = (201, 122, 26)
GOLD_DEEP = (171, 95, 18)
CREAM = (255, 243, 214)
WHITE = (255, 255, 255)
FLUFF_SHADE = (222, 233, 238)
FLUFF_LINE = (168, 188, 198)
PINK = (232, 138, 138)
PINK_DARK = (205, 105, 105)
NOSE = (58, 36, 21)

LW = 12 * S          # main outline width at render size
LW_THIN = 5 * S


class Canvas:
    """Pure-stdlib raster canvas with the small ImageDraw-style API used
    below (ellipse / rounded_rectangle / polygon / line / arc /
    rectangle). Shapes are polygon-approximated and scanline-filled
    with slice assignment per span; no per-pixel fill loops."""

    def __init__(self, width, height, background):
        self.width = width
        self.height = height
        self.buf = bytearray(bytes(background) * (width * height))

    def _fill_polygon(self, points, fill):
        if fill is None or len(points) < 3:
            return
        colour = bytes(fill)
        edges = []
        count = len(points)
        for i in range(count):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % count]
            if y1 == y2:
                continue
            if y1 > y2:
                x1, y1, x2, y2 = x2, y2, x1, y1
            edges.append((y1, y2, x1, (x2 - x1) / (y2 - y1)))
        if not edges:
            return
        edges.sort(key=lambda edge: edge[0])
        y_lo = max(0, int(math.floor(min(edge[0] for edge in edges))))
        y_hi = min(self.height - 1,
                   int(math.ceil(max(edge[1] for edge in edges))) - 1)
        active = []
        index = 0
        buf = self.buf
        width = self.width
        for y in range(y_lo, y_hi + 1):
            centre_y = y + 0.5
            while index < len(edges) and edges[index][0] <= centre_y:
                active.append(edges[index])
                index += 1
            if active:
                active = [edge for edge in active if edge[1] > centre_y]
            if len(active) < 2:
                continue
            crossings = sorted(edge[2] + (centre_y - edge[0]) * edge[3]
                               for edge in active)
            row = y * width * 3
            for i in range(0, len(crossings) - 1, 2):
                x0 = int(math.ceil(crossings[i] - 0.5))
                x1 = int(math.ceil(crossings[i + 1] - 0.5))
                if x1 <= 0 or x0 >= width:
                    continue
                x0 = max(0, x0)
                x1 = min(width, x1)
                if x1 > x0:
                    offset = row + x0 * 3
                    buf[offset:offset + (x1 - x0) * 3] = colour * (x1 - x0)

    def _ellipse_points(self, box, shrink=0.0):
        x0, y0, x1, y1 = box
        cx = (x0 + x1) / 2
        cy = (y0 + y1) / 2
        rx = (x1 - x0) / 2 - shrink
        ry = (y1 - y0) / 2 - shrink
        if rx <= 0 or ry <= 0:
            return None
        segments = max(24, min(160, int(max(rx, ry) * 0.9)))
        return [(cx + rx * math.cos(2 * math.pi * i / segments),
                 cy + ry * math.sin(2 * math.pi * i / segments))
                for i in range(segments)]

    def ellipse(self, box, fill=None, outline=None, width=1):
        if outline is not None and width and width > 0:
            outer = self._ellipse_points(box)
            if outer is not None:
                self._fill_polygon(outer, outline)
            if fill is not None:
                inner = self._ellipse_points(box, float(width))
                if inner is not None:
                    self._fill_polygon(inner, fill)
        elif fill is not None:
            points = self._ellipse_points(box)
            if points is not None:
                self._fill_polygon(points, fill)

    def _rounded_points(self, box, radius, shrink=0.0):
        x0, y0, x1, y1 = box
        x0 += shrink
        y0 += shrink
        x1 -= shrink
        y1 -= shrink
        if x1 <= x0 or y1 <= y0:
            return None
        r = max(0.0, min(radius - shrink, (x1 - x0) / 2, (y1 - y0) / 2))
        if r <= 0:
            return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        segments = max(6, min(40, int(r * 0.6)))
        points = []
        corners = [(x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270),
                   (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90)]
        for cx, cy, start in corners:
            for i in range(segments + 1):
                angle = math.radians(start + 90 * i / segments)
                points.append((cx + r * math.cos(angle),
                               cy + r * math.sin(angle)))
        return points

    def rounded_rectangle(self, box, radius=0, fill=None, outline=None,
                          width=1):
        if outline is not None and width and width > 0:
            outer = self._rounded_points(box, radius)
            if outer is not None:
                self._fill_polygon(outer, outline)
            if fill is not None:
                inner = self._rounded_points(box, radius, float(width))
                if inner is not None:
                    self._fill_polygon(inner, fill)
        elif fill is not None:
            points = self._rounded_points(box, radius)
            if points is not None:
                self._fill_polygon(points, fill)

    def _fill_rect(self, x0, y0, x1, y1, fill):
        # inclusive bounds, clipped to the canvas
        x0 = max(0, x0)
        y0 = max(0, y0)
        x1 = min(self.width - 1, x1)
        y1 = min(self.height - 1, y1)
        if x1 < x0 or y1 < y0 or fill is None:
            return
        colour = bytes(fill) * (x1 - x0 + 1)
        stride = self.width * 3
        for y in range(y0, y1 + 1):
            offset = y * stride + x0 * 3
            self.buf[offset:offset + len(colour)] = colour

    def rectangle(self, box, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = (int(round(value)) for value in box)
        self._fill_rect(x0, y0, x1, y1, fill)
        if outline is not None and width and width > 0:
            w = int(width)
            self._fill_rect(x0, y0, x1, y0 + w - 1, outline)
            self._fill_rect(x0, y1 - w + 1, x1, y1, outline)
            self._fill_rect(x0, y0, x0 + w - 1, y1, outline)
            self._fill_rect(x1 - w + 1, y0, x1, y1, outline)

    def polygon(self, points, fill=None, outline=None, width=1):
        self._fill_polygon(points, fill)
        if outline is not None and points:
            self.line(list(points) + [points[0]], fill=outline, width=width)

    def line(self, points, fill=None, width=1, joint=None):
        if fill is None or not points:
            return
        radius = width / 2
        for i in range(len(points) - 1):
            x1, y1 = points[i]
            x2, y2 = points[i + 1]
            dx = x2 - x1
            dy = y2 - y1
            length = math.hypot(dx, dy)
            if length == 0:
                continue
            nx = -dy / length * radius
            ny = dx / length * radius
            self._fill_polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                                (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)],
                               fill)
        # round caps and joints
        for x, y in points:
            circle = self._ellipse_points(
                [x - radius, y - radius, x + radius, y + radius])
            if circle is not None:
                self._fill_polygon(circle, fill)

    def arc(self, box, start, end, fill=None, width=1):
        x0, y0, x1, y1 = box
        cx = (x0 + x1) / 2
        cy = (y0 + y1) / 2
        # stroke grows inward from the bounding ellipse
        rx = max(1.0, (x1 - x0) / 2 - width / 2)
        ry = max(1.0, (y1 - y0) / 2 - width / 2)
        sweep = (end - start) % 360 or 360
        approx = sweep / 360 * 2 * math.pi * math.sqrt((rx * rx + ry * ry) / 2)
        steps = max(8, min(220, int(approx / 4) + 1))
        points = []
        for i in range(steps + 1):
            angle = math.radians(start + sweep * i / steps)
            points.append((cx + rx * math.cos(angle),
                           cy + ry * math.sin(angle)))
        self.line(points, fill=fill, width=width)

    def to_png(self, out_width, out_height):
        """Box-average downscale (integer factor) and encode a PNG."""
        factor_x = self.width // out_width
        factor_y = self.height // out_height
        stride = self.width * 3
        rows = []
        if factor_x == 2 and factor_y == 2:
            for oy in range(out_height):
                top = self.buf[(2 * oy) * stride:(2 * oy + 1) * stride]
                bottom = self.buf[(2 * oy + 1) * stride:(2 * oy + 2) * stride]
                out = bytearray(out_width * 3)
                for channel in range(3):
                    a = top[channel::6]
                    b = top[channel + 3::6]
                    c = bottom[channel::6]
                    d = bottom[channel + 3::6]
                    out[channel::3] = bytes(
                        (p + q + r + s + 2) // 4
                        for p, q, r, s in zip(a, b, c, d))
                rows.append(b"\x00" + bytes(out))
        else:
            for oy in range(out_height):
                out = bytearray(out_width * 3)
                for ox in range(out_width):
                    for channel in range(3):
                        total = 0
                        for dy in range(factor_y):
                            base = ((oy * factor_y + dy) * self.width
                                    + ox * factor_x) * 3 + channel
                            for dx in range(factor_x):
                                total += self.buf[base + dx * 3]
                        out[ox * 3 + channel] = total // (factor_x * factor_y)
                rows.append(b"\x00" + bytes(out))
        raw = b"".join(rows)

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data
                    + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

        header = struct.pack(">IIBBBBB", out_width, out_height,
                             8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
                + chunk(b"IDAT", zlib.compress(raw, 9))
                + chunk(b"IEND", b""))


def b(box):
    return tuple(v * S for v in box)


def pts(points):
    return [(x * S, y * S) for x, y in points]


def ellipse(d, box, fill, outline=OUTLINE, width=LW):
    d.ellipse(b(box), fill=fill, outline=outline, width=width)


def rrect(d, box, radius, fill, outline=OUTLINE, width=LW):
    d.rounded_rectangle(b(box), radius=radius * S, fill=fill,
                        outline=outline, width=width)


def poly(d, points, fill, outline=OUTLINE, width=LW):
    d.polygon(pts(points), fill=fill)
    if outline is not None:
        d.line(pts(points + [points[0]]), fill=outline, width=width,
               joint="curve")


def line(d, points, fill=OUTLINE, width=LW):
    d.line(pts(points), fill=fill, width=width, joint="curve")
    # round caps
    r = width / 2
    for x, y in (points[0], points[-1]):
        d.ellipse([x * S - r, y * S - r, x * S + r, y * S + r], fill=fill)


def arc(d, box, start, end, fill=OUTLINE, width=LW):
    d.arc(b(box), start=start, end=end, fill=fill, width=width)


def fluff_blob(d, cx, cy, r, seed=0):
    """One wad of cushion stuffing: a single wide, wobbly silhouette.

    Drawn as ONE irregular outline (never a cluster of outlined circles,
    which reads as bath foam). Wide ellipse base, lobes of uneven size
    around the rim, a couple of soft inner creases and fibre strokes.
    """
    rng = random.Random(seed)
    rx = r * rng.uniform(1.25, 1.45)   # stuffing spreads sideways
    ry = r * rng.uniform(0.68, 0.8)
    lobes = rng.randint(4, 6)
    phase = rng.uniform(0, 6.28)
    phase2 = rng.uniform(0, 6.28)
    amp = rng.uniform(0.07, 0.11)
    squash_bottom = rng.uniform(0.82, 0.95)
    shape = []
    for i in range(72):
        a = 2 * math.pi * i / 72
        wob = (1 + amp * math.sin(lobes * a + phase)
               + 0.035 * math.sin((lobes + 3) * a + phase2))
        x = cx + rx * wob * math.cos(a)
        y = cy + ry * wob * math.sin(a)
        if math.sin(a) > 0:  # flatter underside where it rests
            y = cy + (y - cy) * squash_bottom
        shape.append((x, y))
    poly(d, shape, WHITE, outline=FLUFF_LINE, width=LW_THIN)
    # soft shading creases low in the wad, broken and off-centre
    for _ in range(3 if r >= 55 else 1):
        ox = rng.uniform(-0.75, 0.25) * rx
        oy = rng.uniform(-0.05, 0.4) * ry
        arc(d, (cx + ox, cy + oy, cx + ox + rx * rng.uniform(0.5, 0.8),
                cy + oy + ry * 0.75),
            rng.uniform(20, 55), rng.uniform(100, 155),
            fill=FLUFF_SHADE, width=LW_THIN)
    # a few short fibre strokes so it reads as filling, not foam
    for _ in range(5 if r >= 55 else 2):
        fx = cx + rng.uniform(-0.7, 0.7) * rx
        fy = cy + rng.uniform(-0.45, 0.45) * ry
        bend = rng.uniform(-14, 14)
        line(d, [(fx - r * 0.22, fy), (fx, fy + bend * 0.4),
                 (fx + r * 0.22, fy + bend)],
             fill=FLUFF_SHADE, width=max(2 * S, LW_THIN - S))


def draw_background(d):
    d.rectangle([0, 0, W, 735 * S], fill=WALL)
    d.rectangle([0, 735 * S, W, W], fill=FLOOR)
    line(d, [(0, 735), (1024, 735)], fill=(196, 154, 96), width=6 * S)
    # plain wall: negative space lets the airborne stuffing carry the top
    return []


def draw_sofa(d):
    # legs
    for x in (168, 812):
        rrect(d, (x, 812, x + 44, 884), 12, GOLD_DEEP)
    # backrest
    rrect(d, (96, 292, 928, 672), 72, TEAL)
    # backrest panel seams (vertical stitching)
    for x in (330, 694):
        for yy in range(330, 620, 34):
            line(d, [(x, yy), (x, yy + 18)], fill=TEAL_DARK, width=5 * S)
    # inner back shading panels
    rrect(d, (132, 326, 316, 612), 48, TEAL_LIGHT, outline=None, width=1)
    rrect(d, (708, 326, 892, 612), 48, TEAL_LIGHT, outline=None, width=1)
    # seat base
    rrect(d, (104, 648, 920, 838), 44, TEAL_DARK)
    # intact side cushions, slightly askew
    poly(d, [(168, 636), (398, 612), (412, 742), (182, 766)], TEAL_LIGHT)
    poly(d, [(856, 636), (626, 612), (612, 742), (842, 766)], TEAL_LIGHT)
    line(d, [(196, 660), (388, 640)], fill=TEAL_PALE, width=7 * S)
    line(d, [(828, 660), (636, 640)], fill=TEAL_PALE, width=7 * S)
    # armrests: big rounded blocks in front
    rrect(d, (38, 462, 216, 812), 84, TEAL)
    rrect(d, (808, 462, 986, 812), 84, TEAL)
    ellipse(d, (58, 474, 196, 596), TEAL_LIGHT)
    ellipse(d, (828, 474, 966, 596), TEAL_LIGHT)
    # exploded centre: dark hole
    ellipse(d, (352, 596, 672, 796), (6, 52, 50))
    # Torn cushion flaps peeled wide open, symmetric left/right and flung
    # far enough out + down that both read past the dog and the raised paw:
    # outer teal cloth, pale inner lining, zigzag burst seam on the torn
    # edge, stuffing strands spilling out of the rip.
    for sgn in (-1, 1):
        def mx(x):  # mirror around centre 512
            return 512 + sgn * (x - 512)
        # outer cloth flap, tip kicked out over the armrest
        poly(d, [(mx(408), 600), (mx(252), 486), (mx(150), 548),
                 (mx(196), 748), (mx(368), 786), (mx(452), 668)], TEAL_PALE)
        # darker fold shading along the flap's lower half
        poly(d, [(mx(196), 748), (mx(368), 786), (mx(452), 668),
                 (mx(330), 690), (mx(238), 668)],
             TEAL_LIGHT, outline=None, width=1)
        # pale inner lining exposed where the cloth tore away
        poly(d, [(mx(404), 622), (mx(286), 540), (mx(252), 596),
                 (mx(300), 724), (mx(402), 742)],
             (178, 222, 208), outline=OUTLINE, width=LW_THIN)
        # zigzag burst seam: broken cream stitching down the torn edge
        seam = []
        for i in range(11):
            t = i / 10
            x = 404 + (300 - 404) * t + (14 if i % 2 else -14)
            y = 622 + (724 - 622) * t
            seam.append((mx(x), y))
        line(d, seam, fill=CREAM, width=7 * S)
        # second zigzag along the flap tip edge
        tip = []
        for i in range(9):
            t = i / 8
            x = 252 + (196 - 252) * t + (12 if i % 2 else -12)
            y = 486 + (660 - 486) * t
            tip.append((mx(x), y))
        line(d, tip, fill=CREAM, width=6 * S)
        # stuffing bursting out of the rip: thick wavy white ribbons
        # ending in small wads, spilling over the torn edge
        for j, (x0, y0, dx, dy) in enumerate(
                [(360, 640, -84, -34), (340, 690, -98, 2),
                 (372, 726, -74, 40)]):
            ribbon = [(mx(x0 + dx * t), y0 + dy * t
                       + 16 * math.sin(t * 5.2 + j * 2.1))
                      for t in (0, 0.3, 0.6, 0.85, 1.0)]
            line(d, ribbon, fill=FLUFF_LINE, width=17 * S)
            line(d, ribbon, fill=WHITE, width=12 * S)
            fluff_blob(d, mx(x0 + dx), y0 + dy, 24, seed=300 + j
                       + (0 if sgn < 0 else 10))
    # burst seam: zigzag broken stitching around the hole rim
    zig = []
    for i in range(25):
        ang = math.pi * (0.08 + 0.84 * i / 24)
        rad_x = 168 + (16 if i % 2 else -4)
        rad_y = 104 + (12 if i % 2 else -3)
        zig.append((512 + rad_x * math.cos(ang), 700 - rad_y * math.sin(ang)))
    line(d, zig, fill=CREAM, width=6 * S)
    # loose threads springing from the seam
    for (x, y, dx, dy) in [(368, 640, -46, -34), (656, 640, 46, -34),
                           (512, 592, 10, -48), (424, 606, -30, -44),
                           (600, 606, 30, -44)]:
        line(d, [(x, y), (x + dx * 0.5, y + dy), (x + dx, y + dy * 0.4)],
             fill=CREAM, width=5 * S)


def draw_tail(d):
    # golden plume tail curling out of the fluff on the viewer's left:
    # a wavy-edged tapered curve, cream at the tip, wagging over the armrest
    spine = []
    for i in range(25):
        t = i / 24
        # quadratic bezier from nest to raised tip
        x = (1 - t) ** 2 * 368 + 2 * (1 - t) * t * 116 + t ** 2 * 108
        y = (1 - t) ** 2 * 800 + 2 * (1 - t) * t * 716 + t ** 2 * 520
        spine.append((x, y, t))
    left, right = [], []
    for i, (x, y, t) in enumerate(spine):
        x2, y2, _ = spine[min(i + 1, 24)]
        x1, y1, _ = spine[max(i - 1, 0)]
        dx, dy = x2 - x1, y2 - y1
        norm = math.hypot(dx, dy) or 1
        # full plume through the middle, tapering to a soft point
        width = 48 * (1 - 0.88 * t ** 2.4) * (1 + 0.15 * math.sin(t * 20))
        left.append((x - dy / norm * width, y + dx / norm * width))
        right.append((x + dy / norm * width, y - dx / norm * width))
    poly(d, left + right[::-1], GOLD)
    # feathering strokes down the plume, all golden (no cream tip block:
    # a pale squared tip read as a sock). Long darker strands follow the
    # curve and fan toward the tip like real retriever feathering.
    for off in (-0.45, 0.0, 0.45):
        strand = []
        for i, (x, y, t) in enumerate(spine):
            if i < 4 or i > 20:
                continue
            lx, ly = left[i]
            rx_, ry_ = right[i]
            f = 0.5 + off * (0.5 - 0.3 * t) + 0.05 * math.sin(t * 9 + off * 7)
            strand.append((lx + (rx_ - lx) * f, ly + (ry_ - ly) * f))
        line(d, strand, fill=GOLD_DARK, width=4 * S)
    # wag motion marks clear of the tip, out past the armrest
    arc(d, (30, 442, 172, 584), 188, 262, fill=OUTLINE, width=8 * S)
    arc(d, (0, 416, 172, 588), 192, 258, fill=OUTLINE, width=8 * S)


def draw_dog_body(d):
    # seated body, chest out, planted in the hole
    ellipse(d, (338, 430, 686, 816), GOLD)
    # cream chest bib
    ellipse(d, (424, 486, 600, 768), CREAM, outline=None, width=1)
    arc(d, (424, 486, 600, 768), 300, 240, fill=OUTLINE, width=LW_THIN)
    # haunches bulging at the sides
    ellipse(d, (300, 640, 452, 828), GOLD)
    ellipse(d, (572, 640, 724, 828), GOLD)
    line(d, [(356, 676), (340, 780)], fill=GOLD_DARK, width=7 * S)
    line(d, [(668, 676), (684, 780)], fill=GOLD_DARK, width=7 * S)


def draw_head(d):
    # floppy ears behind the skull
    poly(d, [(372, 220), (306, 248), (270, 320), (258, 430), (282, 526),
             (336, 572), (388, 528), (402, 400), (398, 300)], GOLD_DARK)
    poly(d, [(652, 220), (718, 248), (754, 320), (766, 430), (742, 526),
             (688, 572), (636, 528), (622, 400), (626, 300)], GOLD_DARK)
    line(d, [(330, 320), (316, 478)], fill=GOLD_DEEP, width=8 * S)
    line(d, [(694, 320), (708, 478)], fill=GOLD_DEEP, width=8 * S)
    # skull: ~390px wide, the hero of the frame
    ellipse(d, (317, 168, 707, 548), GOLD)
    # forehead tuft notch
    poly(d, [(470, 176), (512, 140), (554, 176), (528, 196), (496, 196)],
         GOLD, outline=None, width=1)
    # muzzle
    ellipse(d, (406, 368, 618, 536), CREAM)
    # nose: big, dark, glossy
    ellipse(d, (456, 374, 568, 450), NOSE)
    ellipse(d, (478, 386, 516, 408), (255, 255, 255), outline=None, width=1)
    # philtrum + smug asymmetric smirk, curling up on one side
    line(d, [(512, 448), (512, 476)], width=8 * S)
    line(d, [(512, 476), (492, 492), (466, 496), (446, 488)], width=9 * S)
    line(d, [(512, 476), (536, 494), (564, 498), (590, 486), (602, 460)],
         width=9 * S)
    # cheek crease on the smirk side
    arc(d, (566, 440, 630, 512), 300, 90, width=6 * S)
    # eyes: wide whites, pupils slammed to one corner (side-eye)
    for cx in (430, 594):
        ellipse(d, (cx - 44, 292, cx + 44, 352), WHITE)
    for cx in (430, 594):
        px = cx - 24  # both pupils glance to viewer's left
        ellipse(d, (px - 17, 304, px + 17, 342), OUTLINE, outline=None,
                width=1)
        ellipse(d, (px - 12, 308, px - 2, 320), WHITE, outline=None, width=1)
    # eyelid lines for a calm, unbothered look
    arc(d, (384, 280, 476, 340), 195, 345, width=9 * S)
    arc(d, (548, 280, 640, 340), 195, 345, width=9 * S)
    # brows: one raised high, one flat -- pure denial
    line(d, [(384, 246), (428, 218), (478, 234)], width=12 * S)
    line(d, [(552, 270), (596, 264), (642, 272)], width=12 * S)
    # freckle dots on the muzzle
    for (x, y) in [(448, 452), (470, 466), (576, 452), (554, 466)]:
        ellipse(d, (x - 5, y - 5, x + 5, y + 5), GOLD_DARK, outline=None,
                width=1)


def draw_front_legs(d):
    # oath paw pressed flat to the chest (viewer's left), elbow out
    line(d, [(396, 562), (332, 634), (428, 652)], fill=OUTLINE, width=66 * S)
    line(d, [(396, 562), (332, 634), (428, 652)], fill=GOLD, width=46 * S)
    # paw as a tilted ellipse with toe bumps along its top edge
    cx, cy, rx, ry, tilt = 478, 632, 74, 54, math.radians(-24)
    shape = []
    for i in range(36):
        a = 2 * math.pi * i / 36
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        shape.append((cx + ex * math.cos(tilt) - ey * math.sin(tilt),
                      cy + ex * math.sin(tilt) + ey * math.cos(tilt)))
    poly(d, shape, CREAM)
    for t in (-0.36, 0.0, 0.36):
        bx = cx + rx * t * math.cos(tilt) + ry * 0.55 * math.sin(tilt)
        by = cy + rx * t * math.sin(tilt) - ry * 0.55 * math.cos(tilt)
        line(d, [(bx, by), (bx + 10, by + 26)], width=7 * S)
    # raised STOP paw (viewer's right): arm up, pad facing the viewer
    line(d, [(622, 576), (716, 540)], fill=OUTLINE, width=72 * S)
    line(d, [(622, 576), (716, 540)], fill=GOLD, width=50 * S)
    # big paw
    ellipse(d, (672, 404, 856, 604), GOLD)
    ellipse(d, (692, 424, 836, 584), CREAM, outline=None, width=1)
    # toe beans: three across the top, one big pad below
    for cx in (718, 764, 810):
        ellipse(d, (cx - 25, 434, cx + 25, 492), PINK)
    ellipse(d, (714, 502, 814, 582), PINK)
    ellipse(d, (736, 514, 776, 542), (255, 255, 255), outline=None, width=1)
    # a guilty tuft of fluff stuck to the wrist of the raised paw
    fluff_blob(d, 668, 566, 30, seed=7)


def draw_fluff_nest(d):
    # throne of stuffing around the belly
    ring = [(322, 752, 84), (428, 792, 94), (548, 796, 96),
            (664, 778, 90), (730, 716, 76), (292, 686, 70),
            (512, 838, 100), (392, 840, 84), (636, 842, 86)]
    for i, (x, y, r) in enumerate(ring):
        fluff_blob(d, x, y, r, seed=20 + i)


def draw_hind_paws(d):
    # hind soles facing the viewer, poking out of the stuffing nest;
    # the foreground drift then swallows their bottom edge
    for cx in (322, 702):
        ellipse(d, (cx - 82, 786, cx + 82, 900), CREAM)
        for dx in (-46, 0, 46):
            ellipse(d, (cx + dx - 20, 800, cx + dx + 20, 844), PINK,
                    width=LW_THIN)
        ellipse(d, (cx - 38, 848, cx + 38, 894), PINK, width=LW_THIN)


def draw_foreground(d):
    # drift of stuffing spilling across the floor to both corners
    drift = [(60, 976, 104), (214, 1000, 112), (390, 984, 106),
             (562, 1004, 114), (732, 982, 108), (892, 1002, 110),
             (1000, 962, 96), (128, 922, 78), (896, 918, 82),
             (512, 940, 88)]
    for i, (x, y, r) in enumerate(drift):
        fluff_blob(d, x, y, r, seed=60 + i)
    # broad pressed smears in the drift (no small round toe dots:
    # rows of little circles read as bubbles again)


def draw_airborne(d):
    # a few larger irregular wads only -- no small round bubbles in the air
    spots = [(150, 250, 46), (262, 142, 38), (872, 238, 50), (772, 126, 36),
             (98, 408, 40), (934, 424, 42), (512, 64, 34)]
    for i, (x, y, r) in enumerate(spots):
        fluff_blob(d, x, y, r, seed=100 + i)


def draw_guilt(d):
    # wig of stuffing perched crookedly on the head
    fluff_blob(d, 408, 178, 58, seed=201)
    fluff_blob(d, 478, 148, 48, seed=202)
    fluff_blob(d, 352, 214, 40, seed=203)
    # one incriminating puff stuck to the nose
    fluff_blob(d, 566, 398, 26, seed=204)
    # and one on the left ear
    fluff_blob(d, 292, 452, 32, seed=205)


def render():
    canvas = Canvas(W, W, WALL)
    d = canvas
    draw_background(d)
    draw_sofa(d)
    draw_tail(d)
    draw_dog_body(d)
    draw_head(d)
    draw_front_legs(d)
    draw_fluff_nest(d)
    draw_hind_paws(d)
    draw_foreground(d)
    draw_airborne(d)
    draw_guilt(d)
    return canvas.to_png(1024, 1024)


def main():
    png = render()
    candidates = ["/output/entry.png",
                  os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "output", "entry.png")]
    last_err = None
    for path in candidates:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(png)
            print(f"wrote {path} ({len(png)} bytes)")
            return
        except OSError as err:
            last_err = err
    raise SystemExit(f"could not write entry.png: {last_err}")


if __name__ == "__main__":
    main()
