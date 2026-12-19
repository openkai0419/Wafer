export const GAP = 4;
const LAYOUTS = { justified, masonry };
const LAYOUT_DEFAULT = 'justified';

export function knownLayout(name) {
  return Object.hasOwn(LAYOUTS, name) ? name : LAYOUT_DEFAULT;
}

export function layoutCells(name, aspects, width, size) {
  const cells = { height: GAP };
  for (const key of ['x', 'y', 'w', 'h']) cells[key] = new Int32Array(aspects.length);
  LAYOUTS[name](cells, aspects, width, size);
  return cells;
}

function clampAspect(a) {
  return Math.min(Math.max(a || 1, 0.2), 5);
}

function justified(cells, aspects, width, size) {
  const last = aspects.length - 1;
  let start = 0, sum = 0, y = GAP;
  for (let i = 0; i <= last; i++) {
    sum += clampAspect(aspects[i]);
    const gaps = (i - start) * GAP;
    const full = sum * size + gaps >= width;
    if (!full && i !== last) continue;
    const scale = full ? (width - gaps) / (sum * size) : 1;
    const h = Math.round(size * Math.min(scale, 1.5));
    const edge = (share) => Math.round((share / sum) * (width - gaps));
    let before = 0;
    for (let k = start; k <= i; k++) {
      const after = before + clampAspect(aspects[k]);
      cells.x[k] = GAP + (k - start) * GAP + edge(before);
      cells.y[k] = y;
      cells.w[k] = edge(after) - edge(before);
      cells.h[k] = h;
      before = after;
    }
    y += h + GAP;
    start = i + 1;
    sum = 0;
  }
  cells.height = y;
}

function masonry(cells, aspects, width, size) {
  const lanes = Math.max(1, Math.round((width + GAP) / (size + GAP)));
  const left = (lane) => GAP + Math.round((lane * (width + GAP)) / lanes);
  const bottoms = new Array(lanes).fill(GAP);
  for (let i = 0; i < aspects.length; i++) {
    let lane = 0;
    for (let k = 1; k < lanes; k++) if (bottoms[k] < bottoms[lane]) lane = k;
    cells.x[i] = left(lane);
    cells.y[i] = bottoms[lane];
    cells.w[i] = left(lane + 1) - left(lane) - GAP;
    cells.h[i] = Math.round(cells.w[i] / clampAspect(aspects[i]));
    bottoms[lane] += cells.h[i] + GAP;
  }
  cells.height = Math.max(...bottoms);
}
