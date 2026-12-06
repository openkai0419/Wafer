import json
import random
import time
from functools import cache
from itertools import count
from pathlib import Path

from extensions.additional_layout._bento_seams import SeamGrid, Slot

BAND_UNITS = 24
FRAME_SIDES = range(4, 10)
MAX_BAND_UNITS = 30
PATTERNS_PER_WIDTH = 16
FIRST_LIMIT = 6
SECONDS_PER_LIMIT = 60
BUDGET_PER_ATTEMPT = 20000
MIN_PART = FRAME_SIDES.start
DATA_PATH = Path(__file__).with_name("bento_frames.json")
SHAPES = [(w, h) for w in FRAME_SIDES for h in FRAME_SIDES]


def first_empty(owner, units):
    for y, row in enumerate(owner):
        for x in range(units):
            if row[x] < 0:
                return x, y
    return None


def fits(owner, units, x, y, w, h):
    run = 0
    while x + run < units and owner[y][x + run] < 0:
        run += 1
    if w > run or 0 < run - w < MIN_PART:
        return False
    below = BAND_UNITS - y - h
    if below < 0 or 0 < below < MIN_PART:
        return False
    return all(owner[y + j][x + i] < 0 for j in range(h) for i in range(w))


def pack_band(units: int, limit: int, rng: random.Random, budget: int) -> tuple[Slot, ...] | None:
    grid = SeamGrid(units, BAND_UNITS)
    placed = []
    steps = 0

    def search():
        nonlocal steps
        steps += 1
        if steps > budget:
            return False
        spot = first_empty(grid.owner, units)
        if spot is None:
            return True
        x, y = spot
        shapes = SHAPES[:]
        rng.shuffle(shapes)
        for w, h in shapes:
            if not fits(grid.owner, units, x, y, w, h):
                continue
            slot = Slot(x, y, w, h)
            grid.fill(slot, len(placed))
            placed.append(slot)
            if max(grid.runs_touching(slot)) <= limit and search():
                return True
            placed.pop()
            grid.fill(slot, -1)
        return False

    if not search():
        return None
    return tuple(sorted(placed, key=lambda s: (s.row, s.col)))


def find_patterns(units: int, limit: int, rng: random.Random, found: dict, deadline: float) -> None:
    while len(found) < PATTERNS_PER_WIDTH and time.monotonic() < deadline:
        frames = pack_band(units, limit, rng, BUDGET_PER_ATTEMPT)
        if frames is not None:
            found.setdefault(frames, None)


def generate() -> dict:
    from wafer.core.logs import AppLogger

    widths = {}
    previous = FIRST_LIMIT
    for units in range(4, MAX_BAND_UNITS + 1):
        started = time.monotonic()
        rng = random.Random(units)
        found = {}
        for limit in count(max(FIRST_LIMIT, previous - 1)):
            if limit >= BAND_UNITS:
                raise RuntimeError(f"No band packing for width {units} under limit {BAND_UNITS}")
            find_patterns(units, limit, rng, found, time.monotonic() + SECONDS_PER_LIMIT)
            if len(found) >= PATTERNS_PER_WIDTH:
                break
        previous = limit
        widths[str(units)] = {"limit": limit, "patterns": [[list(slot) for slot in frames] for frames in found]}
        AppLogger.info(f"width {units}: limit {limit}, {len(found)} patterns, {time.monotonic() - started:.1f}s")
    return {"band_units": BAND_UNITS, "frame_sides": [FRAME_SIDES.start, FRAME_SIDES.stop - 1], "widths": widths}


def dump(data: dict, path: Path) -> None:
    lines = []
    for units, entry in data["widths"].items():
        patterns = ",\n".join("   " + json.dumps(p, separators=(",", ":")) for p in entry["patterns"])
        lines.append(f'  "{units}": {{"limit": {entry["limit"]}, "patterns": [\n{patterns}\n  ]}}')
    head = f'{{"band_units": {data["band_units"]}, "frame_sides": {json.dumps(data["frame_sides"])}, "widths": {{\n'
    path.write_text(head + ",\n".join(lines) + "\n}}\n", encoding="utf-8")


@cache
def band_patterns(units: int) -> tuple[tuple[tuple[Slot, ...], ...], int]:
    if units < MIN_PART:
        height = BAND_UNITS // 3
        return (tuple(Slot(0, row, units, height) for row in range(0, BAND_UNITS, height)),), BAND_UNITS
    entry = json.loads(DATA_PATH.read_text(encoding="utf-8"))["widths"][str(units)]
    patterns = tuple(tuple(Slot(*frame) for frame in pattern) for pattern in entry["patterns"])
    return patterns, entry["limit"]


if __name__ == "__main__":
    dump(generate(), DATA_PATH)
