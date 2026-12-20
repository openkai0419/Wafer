"""A pen that behaves like a hand. Strokes are timed (slow start, fast middle), width follows speed, the path drifts,
and the ink edge is uneven. Every mark takes its own seed, so a rebuild repeats it exactly."""

import itertools
import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

K = 6  # work scale per CSS px
TYPE_FONT, TYPE_SIZE, TYPE_WEIGHT = "NotoSansJP-VF.ttf", 17, 700
FRONT = math.radians(45)  # a pointing arrow starts at most this far from straight in front of the side it enters
SQUARE = math.radians(15)  # an arrowhead turns at most this far from straight into the side it enters
REACH = 16  # an arrowhead stops at most this far (CSS px) outside the part it points at
MIDDLE = 0.25  # and enters the side away from its ends by at least this share of the side
GAP = 7  # how far outside the part a drawn arrowhead stops
SIDES = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}  # each side's outward way


def entered(box, tip):
    """The side of `box` (x, y, w, h) that `tip` stands just outside of, or None at a corner or inside."""
    x, y, w, h = box
    out = {"left": x - tip[0], "right": tip[0] - x - w, "top": y - tip[1], "bottom": tip[1] - y - h}
    beyond = [side for side, d in out.items() if d > 0]
    return beyond[0] if len(beyond) == 1 else None


def facing(box, start):
    """The side of `box` that faces `start`: the one it stands farthest beyond."""
    x, y, w, h = box
    cx, cy = x + w / 2, y + h / 2
    ex, ey = abs(start[0] - cx) - w / 2, abs(start[1] - cy) - h / 2
    if ex >= ey:
        return "left" if start[0] < cx else "right"
    return "top" if start[1] < cy else "bottom"


def beside(box, side, at):
    """The point GAP outside `side` of `box`, at the share `at` along it, kept in the side's middle half."""
    x, y, w, h = box
    ox, oy = SIDES[side]
    at = min(1 - MIDDLE, max(MIDDLE, at))
    if ox:
        return (x - GAP if ox < 0 else x + w + GAP, y + h * at)
    return (x + w * at, y - GAP if oy < 0 else y + h + GAP)


def tip_on(box, side, start):
    """Where an arrow from `start` stops before `side` of `box`: as near `start` as the side's middle half allows."""
    x, y, w, h = box
    return beside(box, side, (start[1] - y) / h if SIDES[side][0] else (start[0] - x) / w)


def turn(a: float, b: float) -> float:
    return abs((a - b + math.pi) % (2 * math.pi) - math.pi)


def faults(start, box, tip, head: float, pointing: bool) -> list[str]:
    """What is wrong with an arrowhead at `tip`, angle `head`, that should point at `box`: it must stop just outside one
    side, away from its ends, and enter straight; a pointing arrow (not a line of the diagrams) must also start in front
    of that side."""
    side = entered(box, tip)
    if side is None:
        return ["the head stops at a corner of the part or inside it"]
    x, y, w, h = box
    ox, oy = SIDES[side]
    found = []
    reach = (x - tip[0], tip[0] - x - w, y - tip[1], tip[1] - y - h)[list(SIDES).index(side)]
    if reach > REACH:
        found.append(f"the head stops {reach:.0f} px before the {side} side")
    along, lo, length = (tip[1], y, h) if ox else (tip[0], x, w)
    if not lo + length * MIDDLE - 0.5 <= along <= lo + length * (1 - MIDDLE) + 0.5:
        found.append(f"the head enters the {side} side near its end")
    if turn(head, math.atan2(-oy, -ox)) > SQUARE:
        found.append(f"the head enters the {side} side aslant")
    if pointing and turn(math.atan2(start[1] - tip[1], start[0] - tip[0]), math.atan2(oy, ox)) > FRONT:
        found.append(f"the arrow starts away from the front of the {side} side")
    return found


def spline(pts, n=400, closed=False):
    """Centripetal Catmull-Rom through the points, resampled evenly by length."""
    P = [np.array(p, float) for p in pts]
    P = [P[-2], *P, P[1]] if closed else [2 * P[0] - P[1], *P, 2 * P[-1] - P[-2]]
    out = []
    for a, b, c, d in zip(P, P[1:], P[2:], P[3:]):
        t = [0]
        for u, v in ((a, b), (b, c), (c, d)):
            t.append(t[-1] + max(1e-3, np.linalg.norm(v - u)) ** 0.5)
        for s in np.linspace(t[1], t[2], 60, endpoint=False):
            A1 = (t[1] - s) / (t[1] - t[0]) * a + (s - t[0]) / (t[1] - t[0]) * b
            A2 = (t[2] - s) / (t[2] - t[1]) * b + (s - t[1]) / (t[2] - t[1]) * c
            A3 = (t[3] - s) / (t[3] - t[2]) * c + (s - t[2]) / (t[3] - t[2]) * d
            B1 = (t[2] - s) / (t[2] - t[0]) * A1 + (s - t[0]) / (t[2] - t[0]) * A2
            B2 = (t[3] - s) / (t[3] - t[1]) * A2 + (s - t[1]) / (t[3] - t[1]) * A3
            out.append((t[2] - s) / (t[2] - t[1]) * B1 + (s - t[1]) / (t[2] - t[1]) * B2)
    out.append(P[-2])
    o = np.array(out)
    L = np.r_[0, np.cumsum(np.hypot(*np.diff(o, axis=0).T))]
    q = np.linspace(0, L[-1], n)
    return np.c_[np.interp(q, L, o[:, 0]), np.interp(q, L, o[:, 1])], L[-1]


class Pen:
    def __init__(self, w, h, width=2.3):
        self.m = Image.new("L", (int(w * K), int(h * K)), 0)
        self.d = ImageDraw.Draw(self.m)
        self.w = width
        self.type = []
        self.aims = []  # (start, part, tip, head angle, pointing) of every arrowhead

    def aim(self, start, box, tip, back, pointing) -> None:
        self.aims.append((tuple(start), tuple(box), tuple(tip), math.atan2(tip[1] - back[1], tip[0] - back[0]), pointing))

    def stroke(self, pts, seed, drift=1.0, lift=0.45, width=None, closed=False):
        r = random.Random(seed)
        p, L = spline(pts, max(60, int(sum(math.dist(a, b) for a, b in itertools.pairwise(pts)) * 4)), closed)
        n = len(p)
        t = np.linspace(0, 1, n)
        # slow wander of the hand plus a faint tremor
        for ax in (0, 1):
            amp = drift * min(1.6, L / 60)
            waves = ((0.75 * r.uniform(0.6, 1.2), r.uniform(0.5, 0.9), r.random()), (0.4 * r.uniform(0.5, 1.2), r.uniform(1.4, 2.3), r.random()))
            p[:, ax] += np.sin(math.pi * t) ** 0.5 * sum(amp * a * np.sin(2 * math.pi * (f * t + ph)) for a, f, ph in waves)
            p[:, ax] += 0.10 * np.sin(2 * math.pi * (L / r.uniform(7, 11) * t + r.random()))
        if closed:
            p += (p[0] - p[-1]) * t[:, None]
        # speed: slow at the start, slower where the path turns
        dx = np.gradient(p, axis=0)
        ang = np.unwrap(np.arctan2(dx[:, 1], dx[:, 0]))
        turn = np.convolve(np.abs(np.gradient(ang)), np.ones(15) / 15, "same") * n / max(L, 1)
        press = 1.18 - 0.42 * np.sin(math.pi * np.clip(t * 1.05, 0, 1)) ** 0.8 + np.clip(turn * 0.8, 0, 0.35) + 0.09 * np.sin(2 * math.pi * (r.uniform(1.2, 2.4) * t + r.random()))
        if closed:
            press = 0.92 + 0.14 * np.sin(2 * math.pi * (t + r.random())) + 0.06 * np.sin(2 * math.pi * (3 * t + r.random()))  # the same width where it meets
        else:
            press *= np.minimum(1, 0.55 + t * L / 5)  # the nib lands
            press *= np.where(t > 1 - 0.22, 1 - lift * (np.clip(t - 0.78, 0, 1) / 0.22) ** 1.6, 1)  # and lifts off
        hw = (width or self.w) / 2 * press
        for (x, y), h in zip(p, hw):
            self.d.ellipse([(x - h) * K, (y - h * 0.9) * K, (x + h) * K, (y + h * 0.9) * K], fill=255)

    def ink(self, seed=1):
        """Uneven edge: blur, add grain, cut again. Stops when an arrowhead does not point straight at its part."""
        if wrong := [f"{[round(v) for v in box]} from {[round(v) for v in start]}: {', '.join(f)}" for start, box, tip, head, pointing in self.aims if (f := faults(start, box, tip, head, pointing))]:
            raise ValueError("arrowheads that do not point straight at their part (part x, y, w, h and start in CSS px):\n" + "\n".join(wrong))
        a = np.asarray(self.m.filter(ImageFilter.GaussianBlur(K * 0.22)), float) / 255
        g = np.random.default_rng(seed)
        small = g.normal(0, 1, (a.shape[0] // 4 + 1, a.shape[1] // 4 + 1))
        nz = np.asarray(Image.fromarray((small * 40 + 128).clip(0, 255).astype("uint8")).resize((a.shape[1], a.shape[0]), Image.BICUBIC), float) / 40 - 3.2
        out = Image.fromarray((np.clip((a - 0.5 + nz * 0.075) * 5 + 0.5, 0, 1) * 255).astype("uint8"))
        if self.type:
            face = ImageFont.truetype(TYPE_FONT, TYPE_SIZE * K)
            face.set_variation_by_axes([TYPE_WEIGHT])
            d = ImageDraw.Draw(out)
            for text, x, y in self.type:
                d.text((x * K, y * K), text, font=face, fill=255, anchor="mm")
        return out


def number(pen, n, x, y):
    """The number of a list in the page's own type; it is laid over the ink, so its edge stays clean."""
    if n is not None:
        pen.type.append((str(n), x, y))


def note(pen, n, x, y, parts, seed, h=19, gap=6, line=24, head=11):
    """A number and its arrows, one to each of `parts` (boxes x, y, w, h; one box or a list). One arrow starts as an
    underline below the number; several leave the number each from its own point. Each enters the side of its part that
    faces where it starts, straight."""
    if isinstance(parts[0], (tuple, list)):
        number(pen, n, x, y + 1)
        for i, part in enumerate(parts):
            side = facing(part, (x, y))
            tip = tip_on(part, side, (x, y))
            a = math.atan2(tip[1] - y, tip[0] - x)
            s = (x + 17 * math.cos(a), y + 17 * math.sin(a) * 0.9)
            _curve(pen, s, (math.cos(a), math.sin(a)), [], part, side, tip, seed + i * 7, head)
        return
    r = random.Random(seed)
    uy = y + h / 2 + gap
    side = facing(parts, (x, uy))
    tip = tip_on(parts, side, (x, uy))
    s = 1 if tip[0] >= x else -1
    u = (x + s * line / 2, uy + r.uniform(-0.4, 0.4))
    if (tip[0] - u[0]) * s < 0:
        raise ValueError(
            f"a number at {x:.0f}, {y:.0f} stands straight {'below' if side == 'bottom' else 'above'} its part {parts}: its underline runs past where the arrow enters; move the number aside by half its underline or more"
        )
    lead = [(x - s * line / 2, uy + r.uniform(-0.8, 0.8)), (x, uy + r.uniform(-0.3, 0.5))] if n is not None else [(x + s * line * 0.15, uy)]
    _curve(pen, u, (s, 0), lead, parts, side, tip, seed, head)
    number(pen, n, x, y + 1)


def _curve(pen, u, way, lead, part, side, tip, seed, head):
    """The shaft from `u`, leaving the way `way` points, to `tip`, where it arrives straight into `side` of `part`."""
    ox, oy = SIDES[side]
    d = math.dist(u, tip) * 0.45
    ahead = min(d, max(0.0, ((tip[0] - u[0]) * way[0] + (tip[1] - u[1]) * way[1]) * 0.9))  # never past the tip: no loop
    bends = (u, (u[0] + way[0] * ahead, u[1] + way[1] * ahead), (tip[0] + ox * d, tip[1] + oy * d), tip)

    def bz(t):
        return tuple(sum(math.comb(3, i) * (1 - t) ** (3 - i) * t**i * p[a] for i, p in enumerate(bends)) for a in (0, 1))

    pen.stroke([*lead, u, *(bz(t) for t in (0.3, 0.55, 0.8)), tip], seed, 0.35, 0.1)
    back = (tip[0] + ox, tip[1] + oy)
    _head(pen, tip, back, seed, head)
    pen.aim(u, part, tip, back, True)


def _head(pen, to, back, seed, head):
    """The two strokes of an arrowhead at to, the shaft arriving from back."""
    r = random.Random(seed)
    t = math.atan2(to[1] - back[1], to[0] - back[0]) + r.uniform(-0.06, 0.06)
    a1, a2 = r.uniform(0.50, 0.64), r.uniform(0.46, 0.60)
    l1, l2 = head * r.uniform(0.98, 1.15), head * r.uniform(0.82, 0.96)
    w1 = (to[0] - l1 * math.cos(t + a1), to[1] - l1 * math.sin(t + a1))
    w2 = (to[0] - l2 * math.cos(t - a2), to[1] - l2 * math.sin(t - a2))
    tip = (to[0] + math.cos(t), to[1] + math.sin(t))

    def bow(p, q, k):
        return ((p[0] + q[0]) / 2 + (q[1] - p[1]) * k, (p[1] + q[1]) / 2 - (q[0] - p[0]) * k)

    pen.stroke([w1, bow(w1, tip, 0.08), tip], seed + 1, 0.1, 0)
    pen.stroke([tip, bow(tip, w2, 0.08), w2], seed + 2, 0.1, 0.4)


def loop(pen, x, y, w, h, seed):
    """One closed round: it ends exactly where it began, so there is neither a gap nor a doubled line."""
    r = random.Random(seed)

    def j(k):
        return r.uniform(-k, k)

    def side(a, b, long):
        return [a + (b - a) * f for f in ((0.25, 0.5, 0.75) if long else (0.5,) if abs(b - a) > 40 else ())]

    c = min(min(w, h) * 0.32, 14)
    q = min(2.4, min(w, h) * 0.06 + 0.6)
    x0 = x + c + (w - 2 * c) * 0.38
    pts = [(x0, y + j(q * 0.3))] + [(px, y + j(q * 0.6)) for px in side(x0, x + w - c, w > 200)] + [(x + w - c, y + j(q * 0.3)), (x + w - c * 0.25, y + c * 0.25), (x + w, y + c)]
    pts += [(x + w + j(q * 0.6), py) for py in side(y + c, y + h - c, h > 120)] + [(x + w, y + h - c), (x + w - c * 0.25, y + h - c * 0.25), (x + w - c, y + h)]
    pts += [(px, y + h + j(q * 0.6)) for px in side(x + w - c, x + c, w > 200)] + [(x + c, y + h), (x + c * 0.25, y + h - c * 0.25), (x, y + h - c)]
    pts += [(x + j(q * 0.6), py) for py in side(y + h - c, y + c, h > 120)] + [(x, y + c), (x + c * 0.25, y + c * 0.25), (x + c, y + j(q * 0.3))]
    pts.append(pts[0])
    pen.stroke(pts, seed, 0.35 if min(w, h) > 60 else 0.16, closed=True)


def bracket(pen, n, side, edge, a, b, seed, curly=False, gap=7, depth=9):
    """A range along one edge of a region: ] for one area, } for several parts taken together. side is where the
    mark stands (right, left, top, bottom); edge is that side's line, a..b the span along it. The number stands
    beside the mark's middle, in the page's own type."""
    r = random.Random(seed)

    def j(k):
        return r.uniform(-k, k)

    out = {"right": (1, 0), "left": (-1, 0), "bottom": (0, 1), "top": (0, -1)}[side]

    def at(u, v):
        return (edge + out[0] * v, u) if out[0] else (u, edge + out[1] * v)

    m = (a + b) / 2
    v0, v1 = gap, gap + depth
    if curly:
        c = min(10, (b - a) * 0.18)
        top = [at(a + j(0.4), v0), at(a + c * 0.35, v0 + depth * 0.45), at(a + c, v0 + depth * 0.5 + j(0.3)), at(m - c, v0 + depth * 0.5 + j(0.3)), at(m - c * 0.35, v0 + depth * 0.55), at(m, v1 + 3)]
        low = [at(m, v1 + 3), at(m + c * 0.35, v0 + depth * 0.55), at(m + c, v0 + depth * 0.5 + j(0.3)), at(b - c, v0 + depth * 0.5 + j(0.3)), at(b - c * 0.35, v0 + depth * 0.45), at(b + j(0.4), v0)]
        pen.stroke(top, seed, 0.3, 0.25)
        pen.stroke(low, seed + 1, 0.3, 0.3)
        tip = v1 + 3
    else:
        c = min(4, (b - a) * 0.1)
        pts = [at(a + j(0.4), v0), at(a + j(0.3), v1 - c), at(a + c, v1), at(a + (b - a) * 0.5, v1 + j(0.5)), at(b - c, v1), at(b + j(0.3), v1 - c), at(b + j(0.4), v0)]
        pen.stroke(pts, seed, 0.3, 0.3)
        tip = v1
    x, y = at(m, tip + 15 if out[0] else tip + 16)
    number(pen, n, x, y + 1)


def link(pen, a, a_side, b, b_side, seed, via=(), both=False, a_at=0.5, b_at=0.5, lead=None):
    """A line of the diagrams from `a_side` of box `a` to `b_side` of box `b`, leaving and arriving straight, through `via`
    on the way; its head points at `b`, and with both at `a` too. a_at, b_at: where along each side, 0 to 1; lead: how
    far the line runs straight from each end (a share of its length when None)."""
    s, e = beside(a, a_side, a_at), beside(b, b_side, b_at)
    d = lead or min(40, max(12, math.dist(s, e) * 0.3))
    (ax, ay), (bx, by) = SIDES[a_side], SIDES[b_side]
    pts = [s, (s[0] + ax * d, s[1] + ay * d), *via, (e[0] + bx * d, e[1] + by * d), e]
    pen.stroke(pts, seed, 0.5, 0.1)
    _end(pen, pts, b, seed + 1, 11)
    if both:
        _end(pen, pts[::-1], a, seed + 5, 11.8)


def _end(pen, pts, box, seed, head):
    """The head at the end of `pts`, along the line's last stretch."""
    r = random.Random(seed)
    to = pts[-1]
    path, L = spline(pts, 200)
    q = path[-12 if L < 150 else -5]
    t = math.atan2(to[1] - q[1], to[0] - q[0])
    for k, (a, length) in enumerate(((r.uniform(0.5, 0.62), head * 1.08), (-r.uniform(0.46, 0.58), head * 0.92))):
        w = (to[0] - length * math.cos(t + a), to[1] - length * math.sin(t + a))
        m = ((w[0] + to[0]) / 2, (w[1] + to[1]) / 2 + 0.4)
        pen.stroke([w, m, to] if k == 0 else [to, m, w], seed + k, 0.1, 0 if k == 0 else 0.4)
    pen.aim(pts[0], box, to, q, False)
