export const GAP = 4;
const LAYOUTS = { justified, masonry };
const LAYOUT_DEFAULT = 'justified';

export function layoutOrDefault(name) {
  return Object.hasOwn(LAYOUTS, name) ? name : LAYOUT_DEFAULT;
}

export function layoutRects(name, aspects, width, size) {
  const rects = { height: GAP };
  for (const key of ['x', 'y', 'w', 'h']) rects[key] = new Int32Array(aspects.length);
  LAYOUTS[name](rects, aspects, width, size);
  return rects;
}

function clampAspect(a) {
  return Math.min(Math.max(a || 1, 0.2), 5);
}

function justified(rects, aspects, width, rowHeight) {
  const last = aspects.length - 1;
  let start = 0, sum = 0, y = GAP;
  for (let i = 0; i <= last; i++) {
    sum += clampAspect(aspects[i]);
    const gaps = (i - start) * GAP;
    const full = sum * rowHeight + gaps >= width;
    if (!full && i !== last) continue;
    const scale = full ? (width - gaps) / (sum * rowHeight) : 1;
    const h = Math.round(rowHeight * scale);
    const edge = (share) => Math.round((share / sum) * (width - gaps));
    let before = 0;
    for (let k = start; k <= i; k++) {
      const after = before + clampAspect(aspects[k]);
      rects.x[k] = GAP + (k - start) * GAP + edge(before);
      rects.y[k] = y;
      rects.w[k] = edge(after) - edge(before);
      rects.h[k] = h;
      before = after;
    }
    y += h + GAP;
    start = i + 1;
    sum = 0;
  }
  rects.height = y;
}

function masonry(rects, aspects, width, columnWidth) {
  const lanes = Math.max(1, Math.round((width + GAP) / (columnWidth + GAP)));
  const left = (lane) => GAP + Math.round((lane * (width + GAP)) / lanes);
  const bottoms = new Array(lanes).fill(GAP);
  for (let i = 0; i < aspects.length; i++) {
    let lane = 0;
    for (let k = 1; k < lanes; k++) if (bottoms[k] < bottoms[lane]) lane = k;
    rects.x[i] = left(lane);
    rects.y[i] = bottoms[lane];
    rects.w[i] = left(lane + 1) - left(lane) - GAP;
    rects.h[i] = Math.round(rects.w[i] / clampAspect(aspects[i]));
    bottoms[lane] += rects.h[i] + GAP;
  }
  rects.height = Math.max(...bottoms);
}
