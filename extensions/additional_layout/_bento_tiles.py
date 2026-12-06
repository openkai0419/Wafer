import random
from collections import namedtuple
from functools import cache
from itertools import product

from ._bento_seams import Slot

Tile = namedtuple("Tile", "width height")


def shapes_of(sides):
    return tuple(Tile(w, h) for w, h in product(sides, repeat=2))


GRAINS = {
    "fine": (Tile(2, 2), Tile(3, 2), Tile(2, 3), Tile(3, 3)),
    "medium": shapes_of((3, 4)),
    "coarse": shapes_of((4, 5, 6)),
}
GRAIN_WEIGHTS = {"fine": 3, "medium": 3, "coarse": 2}
FALLBACK = {"coarse": "medium", "medium": "fine"}
LEAF_SIDE = 9
TILINGS_PER_FRAME = 24
LEAF_ATTEMPTS = 3 * TILINGS_PER_FRAME
ATTEMPT_STEPS = 600


@cache
def sides_of(grain):
    return tuple(sorted({side for tile in GRAINS[grain] for side in tile}))


@cache
def tileable(length, sides):
    reach = [True] + [False] * length
    for n in range(1, length + 1):
        reach[n] = any(n >= s and reach[n - s] for s in sides)
    return reach[length]


def grain_for(width, height, grain):
    while True:
        sides = sides_of(grain)
        if grain not in FALLBACK or (tileable(width, sides) and tileable(height, sides)):
            return grain
        grain = FALLBACK[grain]


def sorted_slots(slots):
    return tuple(sorted(slots, key=lambda s: (s.row, s.col)))


def compose(length, sides, rng):
    parts = []
    while length:
        options = [s for s in sides if s <= length and (length == s or tileable(length - s, sides))]
        parts.append(rng.choice(options))
        length -= parts[-1]
    return parts


def striped_tiling(width, height, sides, rng):
    slots = []
    row = 0
    for tall in compose(height, sides, rng):
        col = 0
        for wide in compose(width, sides, rng):
            slots.append(Slot(col, row, wide, tall))
            col += wide
        row += tall
    return sorted_slots(slots)


def random_tiling(width, height, tiles, rng):
    full = (1 << (width * height)) - 1
    shapes = []
    for tile in tiles:
        bits = 0
        for r in range(tile.height):
            for c in range(tile.width):
                bits |= 1 << (r * width + c)
        shapes.append((tile, bits))
    steps = 0
    placed = []

    def place(mask):
        nonlocal steps
        if mask == full:
            return True
        steps += 1
        if steps > ATTEMPT_STEPS:
            return False
        pos = (~mask & (mask + 1)).bit_length() - 1
        row, col = divmod(pos, width)
        order = shapes[:]
        rng.shuffle(order)
        for tile, bits in order:
            if col + tile.width > width or row + tile.height > height:
                continue
            moved = bits << pos
            if mask & moved:
                continue
            placed.append(Slot(col, row, tile.width, tile.height))
            if place(mask | moved):
                return True
            placed.pop()
            if steps > ATTEMPT_STEPS:
                return False
        return False

    return sorted_slots(placed) if place(0) else None


@cache
def leaf_tilings(width, height, grain):
    rng = random.Random(f"{width}x{height}:{grain}")
    found = {}
    for _ in range(LEAF_ATTEMPTS):
        if len(found) == TILINGS_PER_FRAME:
            break
        tiling = random_tiling(width, height, GRAINS[grain], rng)
        if tiling:
            found[tiling] = None
    if not found:
        found[striped_tiling(width, height, sides_of(grain), rng)] = None
    return tuple(found)


def cuts(length, sides, low, high):
    return [a for a in range(max(1, low), min(length, high + 1)) if tileable(a, sides) and tileable(length - a, sides)]


def pinwheel_pair(length, sides, rng):
    options = [
        (a, b)
        for a in cuts(length, sides, length // 5, length // 2)
        for b in cuts(length, sides, length // 2, length - length // 5)
        if b > a and tileable(b - a, sides)
    ]
    return rng.choice(options) if options else None


def pinwheel(x, y, w, h, sides, rng):
    px, py = pinwheel_pair(w, sides, rng), pinwheel_pair(h, sides, rng)
    if not px or not py:
        return None
    x0, x1 = px
    y0, y1 = py
    centre = (x + x0, y + y0, x1 - x0, y1 - y0)
    if rng.random() < 0.5:
        arms = [(x, y, x1, y0), (x + x1, y, w - x1, y1), (x + x0, y + y1, w - x0, h - y1), (x, y + y0, x0, h - y0)]
    else:
        arms = [(x, y, x0, y1), (x + x0, y, w - x0, y0), (x + x1, y + y0, w - x1, h - y0), (x, y + y1, x1, h - y1)]
    return [*arms, centre]


def cut_once(x, y, w, h, sides, rng):
    if w >= h:
        a = rng.choice(cuts(w, sides, w // 4, w - w // 4) or cuts(w, sides, 1, w))
        return [(x, y, a, h), (x + a, y, w - a, h)]
    a = rng.choice(cuts(h, sides, h // 4, h - h // 4) or cuts(h, sides, 1, h))
    return [(x, y, w, a), (x, y + a, w, h - a)]


def split_leaves(width, height, sides, rng):
    leaves = []
    stack = [(0, 0, width, height)]
    while stack:
        region = stack.pop()
        x, y, w, h = region
        if w <= LEAF_SIDE and h <= LEAF_SIDE:
            leaves.append(region)
            continue
        parts = pinwheel(x, y, w, h, sides, rng) if min(w, h) > LEAF_SIDE else None
        stack.extend(parts or cut_once(x, y, w, h, sides, rng))
    return leaves


@cache
def frame_tilings(width, height, grain):
    used = grain_for(width, height, grain)
    if width <= LEAF_SIDE and height <= LEAF_SIDE:
        return leaf_tilings(width, height, used)
    rng = random.Random(f"{width}x{height}:{grain}")
    sides = sides_of(used)
    found = {}
    for _ in range(TILINGS_PER_FRAME):
        slots = []
        for x, y, w, h in split_leaves(width, height, sides, rng):
            tiling = rng.choice(leaf_tilings(w, h, used))
            slots.extend(Slot(x + s.col, y + s.row, s.width, s.height) for s in tiling)
        found[sorted_slots(slots)] = None
    return tuple(found)
