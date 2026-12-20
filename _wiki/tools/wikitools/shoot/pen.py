"""A pen that behaves like a hand. Strokes are timed (slow start, fast middle), width follows speed, the path drifts,
and the ink edge is uneven. Every mark takes its own seed, so a rebuild repeats it exactly."""

import itertools
import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

K = 6  # work scale per CSS px
TYPE_FONT, TYPE_SIZE, TYPE_WEIGHT = "NotoSansJP-VF.ttf", 17, 700
AIM = math.radians(45)  # an arrowhead may turn at most this far from the line between the arrow's start and its target


def misaimed(start, to, head: float) -> bool:
    """Whether an arrowhead at angle `head` fails to point the way `to` lies from `start`: an arrow that starts beside
    its target arrives level, one that starts above or below it arrives upright."""
    way = math.atan2(to[1] - start[1], to[0] - start[0])
    return abs((head - way + math.pi) % (2 * math.pi) - math.pi) > AIM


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
        self.aims = []  # (start, target, head angle) of every arrow that points at a part

    def aim(self, start, to, back) -> None:
        self.aims.append((tuple(start), tuple(to), math.atan2(to[1] - back[1], to[0] - back[0])))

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
        """Uneven edge: blur, add grain, cut again. Stops when an arrow points away from its target."""
        if wrong := [(a, b) for a, b, head in self.aims if misaimed(a, b, head)]:
            raise ValueError(f"arrows that do not point the way their target lies from their start (start, target in CSS px): {wrong}")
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


def note(pen, n, x, y, to, seed, k=0.62, h=19, gap=6, line=24, head=11):
    """A number and its arrow. The arrow always starts as an underline below the number, with a gap, then bends once to the target."""
    if isinstance(to[0], (tuple, list)):
        return rays(pen, n, x, y, to, seed, head)
    _arrow(pen, x, y, to, seed, k, h, gap, line, head, first=n is not None)
    number(pen, n, x, y + 1)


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


def rays(pen, n, x, y, tos, seed, head=11, reach=17):
    """One number, several arrows: each leaves the number from its own point, on the side it heads to, and never meets another."""
    number(pen, n, x, y + 1)
    for i, to in enumerate(tos):
        a = math.atan2(to[1] - y, to[0] - x)
        s = (x + reach * math.cos(a), y + reach * math.sin(a) * 0.9)
        q = (s[0] + (to[0] - s[0]) * 0.55, to[1] + (s[1] - to[1]) * 0.35)  # level out before the target
        path = [s, ((s[0] + q[0]) / 2, (s[1] + q[1]) / 2), q, ((q[0] + to[0]) / 2, to[1] + (q[1] - to[1]) * 0.15), to]
        pen.stroke(path, seed + i * 7, 0.3, 0.1)
        _head(pen, to, path[-2], seed + i * 7 + 3, head)
        pen.aim((x, y), to, path[-2])


def hook(pen, n, x, y, to, seed, h=19, gap=6, line=24, head=11, swing=26):
    """The return arrow: it leaves the number's underline to the right, turns down and around, and arrives level, pointing left, at to."""
    r = random.Random(seed)
    uy = y + h / 2 + gap
    number(pen, n, x, y + 1)
    e = x + line / 2
    R = max(swing, (to[1] - uy) / 2)
    path = [
        (x - line / 2, uy + r.uniform(-0.8, 0.8)),
        (x, uy + r.uniform(-0.3, 0.5)),
        (e, uy),
        (e + R * 0.75, uy + R * 0.12),
        (e + R, uy + R * 0.6),
        (e + R * 0.95, to[1] - R * 0.45),
        (e + R * 0.55, to[1] - R * 0.05),
        ((e + to[0]) / 2 + R * 0.1, to[1] + r.uniform(-0.4, 0.4)),
        to,
    ]
    pen.stroke(path, seed, 0.35, 0.1)
    _head(pen, to, path[-2], seed + 3, head)


def _arrow(pen, x, y, to, seed, k, h, gap, line, head, first):
    """From beside its target the arrow bends twice and arrives level; from above or below, it bends once and arrives upright."""
    r = random.Random(seed)
    s = 1 if to[0] >= x else -1
    uy = y + h / 2 + gap
    u = (x + s * line / 2, uy + r.uniform(-0.4, 0.4))
    if abs(to[0] - x) >= abs(to[1] - uy):
        m = u[0] + (to[0] - u[0]) * 0.5
        bends = (u, (m, uy), (m, to[1]), to)
    else:
        bends = (u, (u[0] + (to[0] - u[0]) * k, uy), to)

    def bz(t):
        n = len(bends) - 1
        return tuple(sum(math.comb(n, i) * (1 - t) ** (n - i) * t**i * p[a] for i, p in enumerate(bends)) for a in (0, 1))

    start = [(x - s * line / 2, uy + r.uniform(-0.8, 0.8)), (x, uy + r.uniform(-0.3, 0.5))] if first else [(x + s * line * 0.15, uy)]
    pen.stroke([*start, u, *(bz(t) for t in (0.3, 0.55, 0.8)), to], seed, 0.35, 0.1)
    _head(pen, to, bz(0.84), seed, head)
    pen.aim((x, uy), to, bz(0.84))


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


def underline(pen, x0, x1, y, seed):
    """A line under a long part such as a bar: drawn left to right, a little uneven, lifting at the end."""
    r = random.Random(seed)
    n = max(3, int((x1 - x0) / 90))
    pts = [(x0 + (x1 - x0) * i / n + r.uniform(-1, 1) * (0 < i < n), y + r.uniform(-0.9, 0.9)) for i in range(n + 1)]
    pen.stroke(pts, seed, 0.5, 0.35)


def arrow(pen, pts, seed, head=11):
    """A drawn line and its two-stroke head, for the diagrams."""
    r = random.Random(seed)
    pen.stroke(pts, seed, 0.5, 0.1)
    to = pts[-1]
    path, L = spline(pts, 200)
    q = path[-12 if L < 150 else -5]
    t = math.atan2(to[1] - q[1], to[0] - q[0])
    for k, (a, length) in enumerate(((r.uniform(0.5, 0.62), head * 1.08), (-r.uniform(0.46, 0.58), head * 0.92))):
        w = (to[0] - length * math.cos(t + a), to[1] - length * math.sin(t + a))
        m = ((w[0] + to[0]) / 2, (w[1] + to[1]) / 2 + 0.4)
        pen.stroke([w, m, to] if k == 0 else [to, m, w], seed + 1 + k, 0.1, 0 if k == 0 else 0.4)


def both(pen, pts, seed):
    """An arrow with a head at each end."""
    arrow(pen, pts, seed)
    r = random.Random(seed + 9)
    to = pts[0]
    path, L = spline(pts, 200)
    q = path[11 if L < 150 else 4]
    t = math.atan2(to[1] - q[1], to[0] - q[0])
    for k, (a, length) in enumerate(((r.uniform(0.5, 0.62), 11.8), (-r.uniform(0.46, 0.58), 10.2))):
        w = (to[0] - length * math.cos(t + a), to[1] - length * math.sin(t + a))
        m = ((w[0] + to[0]) / 2, (w[1] + to[1]) / 2 + 0.4)
        pen.stroke([w, m, to] if k == 0 else [to, m, w], seed + 5 + k, 0.1, 0 if k == 0 else 0.4)
