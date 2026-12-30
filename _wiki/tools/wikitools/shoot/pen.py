"""A pen that behaves like a hand. Strokes are timed (slow start, fast middle), width follows speed, the path drifts,
and the ink edge is uneven. Every mark takes its own seed, so a rebuild repeats it exactly."""

import itertools
import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

K = 6  # work scale per CSS px
TYPE_FONT, TYPE_SIZE, TYPE_WEIGHT = "NotoSansJP-VF.ttf", 17, 700
SLANT = math.radians(45)  # an arrowhead enters its side at most this far from square: aslant, never sliding along it
AIM = math.radians(45)  # a pointing arrowhead turns at most this far from the ways that lead from its number into the part
EDGE = 48  # a picture has an edge where its light changes by more than this (0-255) within EDGE_REACH px (2x)
EDGE_REACH = 2
FILL = 0.6  # it holds text or a part where edges fill more than this share of the CSS px within FILL_REACH around; a
FILL_REACH = 4  # lone line, such as a border or a scroll bar, fills less
LIGHT = 185  # the ink over a picture is white: it vanishes where the picture is lighter than this (0-255) on average
LIGHT_REACH = 3  # within this many CSS px around (thin light text is not a light area)
LIGHT_RUN = 20  # an arrow may run over a light area for at most this many CSS px
REACH = 16  # an arrowhead stops at most this far (CSS px) outside the part it points at
MIDDLE = 0.25  # and enters the side away from its ends by at least this share of the side
GAP = 7  # how far outside the part a drawn arrowhead stops
LINE_REACH = 24  # a line of the diagrams stops at most this far (CSS px) outside the node it points at
ARC = math.radians(60)  # a line of the diagrams that turns less than this in all is an arc; when a third of it turns
CURVED = math.radians(10)  # more than CURVED, each third turns at least EVEN of what its busiest third turns
EVEN = 0.4
BEND = math.radians(0.5)  # a line bends where it turns faster than this per CSS px, taken over BEND_SPAN px; a bend
BEND_SPAN = 9  # that turns more than CORNER is a corner, of radius its length over its turn. The corners of one
CORNER = math.radians(30)  # diagram are at most ROUND times apart in radius
ROUND = 1.4
CORNER_RADIUS = 50  # every corner of a line of the diagrams turns with this radius (CSS px)
ARC_RADIUS = 250  # and every arc between two facing nodes off line curves with this one
LEAN = math.radians(40)  # an arc between facing sides leans at most this far from square
MARGIN = 12  # a line that comes around keeps this far inside the picture
STEEP = math.radians(30)  # and leaves its side at least this far from running along it
ARC_STEP = 6  # px between the points that lay out an arc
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


def off_aim(start, box, head: float) -> float:
    """How far `head` turns away from every way that leads from `start` into `box`: 0 when it points into the box."""
    x, y, w, h = box
    middle = math.atan2(y + h / 2 - start[1], x + w / 2 - start[0])
    ways = [(math.atan2(cy - start[1], cx - start[0]) - middle + math.pi) % (2 * math.pi) - math.pi for cx in (x, x + w) for cy in (y, y + h)]
    at = (head - middle + math.pi) % (2 * math.pi) - math.pi
    return max(0.0, at - max(ways), min(ways) - at)


def faults(start, box, tip, head: float, pointing: bool, path=(), busy=None, avoided=(), light=None) -> list[str]:
    """What is wrong with an arrowhead at `tip`, angle `head`, that should point at `box`: a pointing arrow must stop just
    outside one side, away from its ends, enter it at most SLANT from square and head the way its number (`start`, a
    point) sees the part; a line of the diagrams, from the node `start` (a box), must stop near its node, heading into
    it. The arrow's `path` must not run over what `busy` marks (a bool array, CSS px) nor over an `avoided` box, except
    a box that holds its part or its start, nor for more than LIGHT_RUN over what `light` marks, where its white ink
    would vanish."""
    found = aimed(start, box, tip, head) if pointing else reached(box, tip, head)
    origin = tuple(start) if len(start) == 4 else (*start, 0, 0)
    others = [b for b in avoided if not (inside(box, b) or inside(origin, b))]
    if over := crossed(path, box, busy, others):
        found.append(f"the arrow runs over something else in the picture at {over[0]:.0f}, {over[1]:.0f}")
    if (run := lit_run(path, box, light))[0] > LIGHT_RUN:
        found.append(f"the arrow runs {run[0]:.0f} px over a light part of the picture from {run[1][0]:.0f}, {run[1][1]:.0f}, where its white ink vanishes")
    return found


def aimed(start, box, tip, head: float) -> list[str]:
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
    if turn(head, math.atan2(-oy, -ox)) > SLANT:
        found.append(f"the head slides along the {side} side")
    if off_aim(start, box, head) > AIM:
        found.append("the head turns away from the way its number sees the part")
    return found


def reached(box, tip, head: float) -> list[str]:
    x, y, w, h = box
    gap = math.hypot(max(x - tip[0], 0, tip[0] - x - w), max(y - tip[1], 0, tip[1] - y - h))
    if gap == 0:
        return ["the head stops inside the node"]
    found = [f"the head stops {gap:.0f} px before the node"] if gap > LINE_REACH else []
    if not heads_into(box, tip, head):
        found.append("the head does not point into the node")
    return found


def heads_into(box, tip, head: float) -> bool:
    """Whether the ray from `tip` at angle `head` meets `box`."""
    x, y, w, h = box
    near, far = 0.0, math.inf
    for p, d, lo, hi in ((tip[0], math.cos(head), x, x + w), (tip[1], math.sin(head), y, y + h)):
        if abs(d) < 1e-9:
            if not lo <= p <= hi:
                return False
            continue
        a, b = sorted(((lo - p) / d, (hi - p) / d))
        near, far = max(near, a), min(far, b)
    return near <= far


def headings(pts) -> tuple[np.ndarray, np.ndarray]:
    """The way a line through `pts` runs about every CSS px along it, and how far along it each is."""
    path, _ = spline(pts, max(64, int(sum(math.dist(a, b) for a, b in itertools.pairwise(pts)))))
    step = np.diff(path, axis=0)
    return np.unwrap(np.arctan2(step[:, 1], step[:, 0])), np.r_[0, np.cumsum(np.hypot(*step.T))][:-1]


def corners(pts) -> list[float]:
    """The radius of each corner of a line through `pts`: each stretch that bends faster than BEND and turns more than
    CORNER in all."""
    way, along = headings(pts)
    rate = np.abs(np.convolve(np.gradient(way, along), np.ones(BEND_SPAN) / BEND_SPAN, "same")) > BEND
    found = []
    for bent, run in itertools.groupby(range(len(way)), key=lambda i: rate[i]):
        if bent:
            run = list(run)
            a, b = run[0], min(run[-1] + 1, len(way) - 1)
            if (turned := abs(way[b] - way[a])) > CORNER:
                found.append((along[b] - along[a]) / turned)
    return found


def uneven(lines) -> list[str]:
    """What breaks the even curves of one diagram's `lines` (points of each): an arc that bends in one part and runs
    straight in another, corners turning with radii more than ROUND apart."""
    found, radii = [], []
    for pts in lines:
        way, along = headings(pts)
        cut = [0, *np.searchsorted(along, along[-1] * np.array([1 / 3, 2 / 3])), len(way) - 1]
        thirds = [abs(way[b] - way[a]) for a, b in itertools.pairwise(cut)]
        if abs(way[-1] - way[0]) < ARC and max(thirds) > CURVED and min(thirds) < EVEN * max(thirds):
            found.append(f"the arc from {pts[0][0]:.0f}, {pts[0][1]:.0f} bends in one part and runs straight in another (turns {', '.join(f'{math.degrees(t):.0f}' for t in thirds)}° by thirds)")
        radii += [(r, pts[0]) for r in corners(pts)]
    if radii and (big := max(radii))[0] > ROUND * (small := min(radii))[0]:
        found.append(f"corners turn with radii {small[0]:.0f} (line from {small[1][0]:.0f}, {small[1][1]:.0f}) and {big[0]:.0f} (line from {big[1][0]:.0f}, {big[1][1]:.0f})")
    return found


def inside(box, around) -> bool:
    x, y, w, h = box
    ax, ay, aw, ah = around
    return ax <= x and ay <= y and x + w <= ax + aw and y + h <= ay + ah


def crossed(path, box, busy, avoided) -> tuple[float, float] | None:
    """The first point of `path`, outside the gap before `box`, that lies over something `busy` marks or in an `avoided` box."""
    x, y, w, h = box
    for px, py in path:
        if x - GAP - 1 <= px <= x + w + GAP + 1 and y - GAP - 1 <= py <= y + h + GAP + 1:
            continue
        i, j = round(py), round(px)
        if busy is not None and 0 <= i < busy.shape[0] and 0 <= j < busy.shape[1] and busy[i, j]:
            return (px, py)
        if any(ax <= px <= ax + aw and ay <= py <= ay + ah for ax, ay, aw, ah in avoided):
            return (px, py)
    return None


def lit_run(path, box, light) -> tuple[float, tuple[float, float]]:
    """The longest stretch of `path`, outside the gap before `box`, over what `light` marks, and where it starts."""
    x, y, w, h = box
    best, run, begun = 0.0, 0.0, (0.0, 0.0)
    start = begun
    for a, b in itertools.pairwise(path):
        i, j = round(b[1]), round(b[0])
        near = x - GAP - 1 <= b[0] <= x + w + GAP + 1 and y - GAP - 1 <= b[1] <= y + h + GAP + 1
        if light is not None and not near and 0 <= i < light.shape[0] and 0 <= j < light.shape[1] and light[i, j]:
            if run == 0:
                start = a
            run += math.dist(a, b)
            if run > best:
                best, begun = run, start
        else:
            run = 0.0
    return best, begun


def light_in(im: Image.Image) -> np.ndarray:
    """Where a picture (2x px) is light, per CSS px: lighter than LIGHT on average within LIGHT_REACH around."""
    gray = np.asarray(im.convert("L"), float)
    h, w = gray.shape[0] // 2, gray.shape[1] // 2
    px = gray[: h * 2, : w * 2].reshape(h, 2, w, 2).mean(axis=(1, 3))
    k = 2 * LIGHT_REACH + 1
    total = np.pad(np.pad(px, LIGHT_REACH, mode="edge").cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    mean = (total[k:, k:] - total[:-k, k:] - total[k:, :-k] + total[:-k, :-k]) / (k * k)
    return mean > LIGHT


def busy_in(im: Image.Image) -> np.ndarray:
    """Where a picture (2x px) holds text or a part, per CSS px: where its edges fill more than FILL of the area around."""
    light = im.convert("L")
    size = EDGE_REACH * 2 + 1
    spread = np.asarray(light.filter(ImageFilter.MaxFilter(size)), int) - np.asarray(light.filter(ImageFilter.MinFilter(size)), int)
    h, w = spread.shape[0] // 2, spread.shape[1] // 2
    edges = (spread[: h * 2, : w * 2] > EDGE).reshape(h, 2, w, 2).any(axis=(1, 3))
    k = 2 * FILL_REACH + 1
    total = np.pad(np.pad(edges.astype(int), FILL_REACH).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    filled = (total[k:, k:] - total[:-k, k:] - total[k:, :-k] + total[:-k, :-k]) / (k * k)
    return filled > FILL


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
        self.aims = []  # (start, part, tip, head angle, pointing, path) of every arrowhead
        self.busy = np.zeros((int(math.ceil(h)), int(math.ceil(w))), bool)  # where the pictures under the ink hold something
        self.light = np.zeros_like(self.busy)  # and where they are light
        self.avoided = []
        self.lines = []  # the points of every line of a diagram

    def aim(self, start, box, tip, back, pointing, pts) -> None:
        path, length = spline(pts, 64)
        path, _ = spline(pts, max(64, int(length)))
        self.aims.append((tuple(start), tuple(box), tuple(tip), math.atan2(tip[1] - back[1], tip[0] - back[0]), pointing, [tuple(q) for q in path]))

    def over(self, im: Image.Image, x: float, y: float) -> None:
        """Marks what the picture `im` (2x px) holds where it lies, its top left at x, y (CSS px): no arrow may run over it;
        and where it is light, which an arrow may cross but not run along. A picture laid later lies in front."""
        x, y = round(x), round(y)
        h, w = self.busy.shape
        for marks, found in ((self.busy, busy_in(im)), (self.light, light_in(im))):
            sub = found[max(0, -y) : max(0, h - y), max(0, -x) : max(0, w - x)]
            marks[max(0, y) : max(0, y) + sub.shape[0], max(0, x) : max(0, x) + sub.shape[1]] = sub

    def avoid(self, box) -> None:
        """Marks a box (x, y, w, h, CSS px), such as a node of a diagram, that only the arrows leaving it or pointing into
        it may run over."""
        self.avoided.append(tuple(box))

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
        """Uneven edge: blur, add grain, cut again. Stops when an arrow does not point at its part (faults) or the lines of
        a diagram do not curve evenly (uneven)."""
        if wrong := [
            f"{[round(v) for v in box]} from {[round(v) for v in start]}: {', '.join(f)}"
            for start, box, tip, head, pointing, path in self.aims
            if (f := faults(start, box, tip, head, pointing, path, self.busy, self.avoided, self.light))
        ]:
            raise ValueError("arrows that do not point at their part (part x, y, w, h and start in CSS px):\n" + "\n".join(wrong))
        if odd := uneven(self.lines):
            raise ValueError("lines of the diagram that do not curve evenly (CSS px):\n" + "\n".join(odd))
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


def note(pen, n, x, y, parts, seed, side=None, bend=None, h=19, gap=6, line=24, head=11):
    """A number and its arrows, one to each of `parts` (boxes x, y, w, h; one box or a list). One arrow starts as an
    underline below the number; several leave the number each from its own point. Each enters `side` of its part, the
    side that faces the number when None: square by default, or with `bend` (0 to 1) aslant into the side's middle,
    bending once at that share of the way across."""
    many = isinstance(parts[0], (tuple, list))
    if many:
        number(pen, n, x, y + 1)
        for i, part in enumerate(parts):
            sd = side or facing(part, (x, y))
            tip = beside(part, sd, 0.5) if bend is not None else tip_on(part, sd, (x, y))
            a = math.atan2(tip[1] - y, tip[0] - x)
            s = (x + 17 * math.cos(a), y + 17 * math.sin(a) * 0.9)
            if bend is None:
                _curve(pen, (x, y), s, (math.cos(a), math.sin(a)), [], part, sd, tip, seed + i * 7, head)
            else:
                q = (s[0] + (tip[0] - s[0]) * bend, tip[1] + (s[1] - tip[1]) * 0.35)  # level out before the part
                path = [s, ((s[0] + q[0]) / 2, (s[1] + q[1]) / 2), q, ((q[0] + tip[0]) / 2, tip[1] + (q[1] - tip[1]) * 0.15), tip]
                pen.stroke(path, seed + i * 7, 0.3, 0.1)
                _head(pen, tip, path[-2], seed + i * 7 + 3, head)
                pen.aim((x, y), part, tip, path[-2], True, path)
        return
    r = random.Random(seed)
    uy = y + h / 2 + gap
    side = side or facing(parts, (x, uy))
    tip = beside(parts, side, 0.5) if bend is not None else tip_on(parts, side, (x, uy))
    s = 1 if tip[0] >= x else -1
    u = (x + s * line / 2, uy + r.uniform(-0.4, 0.4))
    if (tip[0] - u[0]) * s < 0:
        raise ValueError(
            f"a number at {x:.0f}, {y:.0f} stands straight {'below' if side == 'bottom' else 'above'} its part {parts}: its underline runs past where the arrow enters; move the number aside by half its underline or more"
        )
    lead = [(x - s * line / 2, uy + r.uniform(-0.8, 0.8)), (x, uy + r.uniform(-0.3, 0.5))] if n is not None else [(x + s * line * 0.15, uy)]
    if bend is None:
        _curve(pen, (x, uy), u, (s, 0), lead, parts, side, tip, seed, head)
    else:
        c = (u[0] + (tip[0] - u[0]) * bend, uy)

        def bz(t):
            return tuple((1 - t) ** 2 * p + 2 * t * (1 - t) * q + t * t * e for p, q, e in zip(u, c, tip))

        path = [*lead, u, *(bz(t) for t in (0.3, 0.55, 0.8)), tip]
        pen.stroke(path, seed, 0.35, 0.1)
        _head(pen, tip, bz(0.84), seed, head)
        pen.aim((x, uy), parts, tip, bz(0.84), True, path)
    number(pen, n, x, y + 1)


def _curve(pen, start, u, way, lead, part, side, tip, seed, head):
    """The shaft from `u`, leaving the way `way` points, to `tip`, where it arrives straight into `side` of `part`; `start`
    is where its number stands."""
    ox, oy = SIDES[side]
    d = math.dist(u, tip) * 0.45
    ahead = min(d, max(0.0, ((tip[0] - u[0]) * way[0] + (tip[1] - u[1]) * way[1]) * 0.9))  # never past the tip: no loop
    bends = (u, (u[0] + way[0] * ahead, u[1] + way[1] * ahead), (tip[0] + ox * d, tip[1] + oy * d), tip)

    def bz(t):
        return tuple(sum(math.comb(3, i) * (1 - t) ** (3 - i) * t**i * p[a] for i, p in enumerate(bends)) for a in (0, 1))

    path = [*lead, u, *(bz(t) for t in (0.3, 0.55, 0.8)), tip]
    pen.stroke(path, seed, 0.35, 0.1)
    back = (tip[0] + ox, tip[1] + oy)
    _head(pen, tip, back, seed, head)
    pen.aim(start, part, tip, back, True, path)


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


def links(pen, lines, seed):
    """The lines of one diagram, each (a, a_side, b, b_side, both): from `a_side` of box `a` to `b_side` of box `b`, its
    head at `b`, and with both at `a` too. The sides alone give each line its shape (route); lines that share a side
    leave it spread evenly along it, in the order of the nodes at their other end."""
    for i, ((a, a_side, b, b_side, both), (a_at, b_at)) in enumerate(zip(lines, spread(lines))):
        _line(pen, route(pen, a, a_side, a_at, b, b_side, b_at), a, b, seed + 10 * i, both)


def spread(lines) -> list[tuple[float, float]]:
    """Where along its side each end of `lines` stands, 0 to 1: the middle, or evenly apart where several share a side."""
    ends = {}
    for i, (a, a_side, b, b_side, _) in enumerate(lines):
        ends.setdefault((tuple(a), a_side), []).append((centre(b), i, 0))
        ends.setdefault((tuple(b), b_side), []).append((centre(a), i, 1))
    at = [[0.5, 0.5] for _ in lines]
    for (_, side), group in ends.items():
        axis = 1 if SIDES[side][0] else 0
        for k, (_, i, end) in enumerate(sorted(group, key=lambda g: g[0][axis])):
            at[i][end] = (k + 1) / (len(group) + 1)
    return [tuple(a) for a in at]


def centre(box) -> tuple[float, float]:
    x, y, w, h = box
    return (x + w / 2, y + h / 2)


def route(pen, a, a_side, a_at, b, b_side, b_at) -> list[tuple[float, float]]:
    """The points of a line of the diagrams from `a_side` of box `a` to `b_side` of box `b`, starting and ending GAP
    outside them at a_at, b_at along the sides. Facing sides make a straight line when the ends are level, else an arc
    of ARC_RADIUS whose ends slide toward each other along their sides until it leans at most LEAN; sides at a right
    angle make one corner; the same side of both makes a line that comes around, running CORNER_RADIUS beyond the
    farther end but MARGIN inside the picture, its ends leaving aslant where there is no room to turn square. Every
    corner turns with CORNER_RADIUS."""
    out_a, out_b = SIDES[a_side], SIDES[b_side]
    s, e = beside(a, a_side, a_at), beside(b, b_side, b_at)
    if out_a == (-out_b[0], -out_b[1]):
        return facing_line(a, a_side, b, b_side, s, e)
    if a_side == b_side:
        return around(pen, out_a, s, e)
    return cornered(out_a, out_b, s, e)


def facing_line(a, a_side, b, b_side, s, e):
    way = SIDES[a_side]
    across, along = (0, 1) if way[0] else (1, 0)
    depth = (e[across] - s[across]) * way[across]
    if depth <= 0:
        raise ValueError(f"the {b_side} side of {b} does not face the {a_side} side of {a} from beyond it")
    s, e = list(s), list(e)
    if (excess := abs(e[along] - s[along]) - depth * math.tan(LEAN)) > 0:
        toward = 1 if e[along] > s[along] else -1
        room_s = middle_room(a, along, s[along], toward)
        room_e = middle_room(b, along, e[along], -toward)
        give_s = min(room_s, max(excess / 2, excess - room_e))
        s[along] += toward * give_s
        e[along] -= toward * min(room_e, excess - give_s)
    s, e = tuple(s), tuple(e)
    chord = math.atan2(e[1] - s[1], e[0] - s[0])
    lean = (math.atan2(way[1], way[0]) - chord + math.pi) % (2 * math.pi) - math.pi
    length = math.dist(s, e)
    half = min(math.asin(min(1.0, length / (2 * ARC_RADIUS))), abs(lean))
    if half < math.radians(0.5):
        return [s, *((s[0] + (e[0] - s[0]) * k / 3, s[1] + (e[1] - s[1]) * k / 3) for k in (1, 2)), e]
    bend = math.copysign(half, lean)
    return arc(s, chord + bend, -2 * bend, length / (2 * math.sin(half)))


def middle_room(box, along, at, toward) -> float:
    """How far `at` may move `toward` along axis `along` and stay in the middle half of the side of `box`."""
    lo, length = box[along], box[along + 2]
    edge = lo + length * (1 - MIDDLE) if toward > 0 else lo + length * MIDDLE
    return max(0.0, (edge - at) * toward)


def around(pen, out, s, e):
    size = (pen.m.size[0] / K, pen.m.size[1] / K)
    axis = 0 if out[0] else 1
    reach = max(s[axis] * out[axis], e[axis] * out[axis]) + CORNER_RADIUS
    limit = (size[axis] - MARGIN) if out[axis] > 0 else -MARGIN
    run = min(reach, limit)
    side = 1 - axis
    v = [0, 0]
    v[side] = 1 if e[side] > s[side] else -1
    v = tuple(v)
    reach_s, reach_e = run - s[axis] * out[axis], run - e[axis] * out[axis]
    if min(reach_s, reach_e) < CORNER_RADIUS * (1 - math.cos(STEEP)):
        raise ValueError(f"the line that comes around from {s} to {e} has no room to leave its side: move the node away from the edge of the picture or widen it")
    return leg(s, out, v, reach_s) + leg(e, out, (-v[0], -v[1]), reach_e)[::-1]


def cornered(out_a, out_b, s, e):
    axis = 0 if out_a[0] else 1
    reach = (e[axis] - s[axis]) * out_a[axis]
    if reach < CORNER_RADIUS or (s[1 - axis] - e[1 - axis]) * out_b[1 - axis] < CORNER_RADIUS:
        raise ValueError(f"no room for a corner between {s} and {e}")
    return [*leg(s, out_a, (-out_b[0], -out_b[1]), reach), e]


def leg(p, out, v, reach) -> list[tuple[float, float]]:
    """From `p`, out the way `out` and around a corner of CORNER_RADIUS into the way `v`, `reach` out from `p`: square
    when there is room for the whole corner, else leaving aslant so that the corner ends just there."""
    turn_sign = 1 if out[0] * v[1] - out[1] * v[0] > 0 else -1
    if reach >= CORNER_RADIUS:
        straight = reach - CORNER_RADIUS
        start = (p[0] + out[0] * straight, p[1] + out[1] * straight)
        return [p, *([start] if straight > 1 else []), *arc(start, math.atan2(out[1], out[0]), turn_sign * math.pi / 2, CORNER_RADIUS)[1:]]
    tilt = math.acos(1 - max(reach, 0.0) / CORNER_RADIUS)
    return arc(p, math.atan2(v[1], v[0]) - turn_sign * tilt, turn_sign * tilt, CORNER_RADIUS)


def arc(start, heading, turn, radius) -> list[tuple[float, float]]:
    """Points every ARC_STEP px along a circle of `radius` from `start`, leaving at `heading` and turning by `turn`."""
    sign = 1 if turn >= 0 else -1
    cx, cy = start[0] + radius * math.cos(heading + sign * math.pi / 2), start[1] + radius * math.sin(heading + sign * math.pi / 2)
    n = max(2, math.ceil(abs(turn) * radius / ARC_STEP))
    return [(cx + radius * math.cos(heading - sign * math.pi / 2 + turn * k / n), cy + radius * math.sin(heading - sign * math.pi / 2 + turn * k / n)) for k in range(n + 1)]


def _line(pen, pts, a, b, seed, both=False):
    """Draws a line of the diagrams through `pts` from beside box `a` to beside box `b`: its head points at `b`, and with
    both at `a` too."""
    pts = [tuple(p) for p in pts]
    pen.stroke(pts, seed, 0.5, 0.1)
    _end(pen, pts, a, b, random.Random(seed), seed + 1, (11 * 1.08, 11 * 0.92))
    if both:
        _end(pen, pts[::-1], b, a, random.Random(seed + 9), seed + 5, (11.8, 10.2))
    pen.lines.append(pts)


def _end(pen, pts, start, box, r, seed, sizes):
    """The head at the end of `pts`, along the line's last stretch, pointing at `box`; the line leaves `start`."""
    to = pts[-1]
    path, L = spline(pts, 200)
    q = path[-12 if L < 150 else -5]
    t = math.atan2(to[1] - q[1], to[0] - q[0])
    for k, (a, length) in enumerate(((r.uniform(0.5, 0.62), sizes[0]), (-r.uniform(0.46, 0.58), sizes[1]))):
        w = (to[0] - length * math.cos(t + a), to[1] - length * math.sin(t + a))
        m = ((w[0] + to[0]) / 2, (w[1] + to[1]) / 2 + 0.4)
        pen.stroke([w, m, to] if k == 0 else [to, m, w], seed + k, 0.1, 0 if k == 0 else 0.4)
    pen.aim(start, box, to, q, False, pts)
