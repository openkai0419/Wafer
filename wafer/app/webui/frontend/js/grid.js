import { thumbUrl, THUMB_SIZE_DEFAULT, THUMB_STEPS } from './api.js';
import { GAP, layoutOrDefault, layoutRects } from './layouts.js';
import { load } from './store.js';

const PAGE = 200;

function thumbStepFor(width, height) {
  const needed = Math.ceil(Math.max(width, height) * devicePixelRatio);
  return THUMB_STEPS.find((step) => step >= needed) ?? THUMB_STEPS.at(-1);
}

function firstIndex(sorted, passes) {
  let low = 0, high = sorted.length;
  while (low < high) {
    const mid = (low + high) >> 1;
    if (passes(sorted[mid])) high = mid;
    else low = mid + 1;
  }
  return low;
}

export class Grid {
  constructor(scrollEl, canvasEl, onOpen) {
    this.scroll = scrollEl;
    this.canvas = canvasEl;
    this.onOpen = onOpen;
    this.client = null;
    this.total = 0;
    this.cellRects = null;
    this.laidOutWidth = 0;
    this.tallest = 0;
    this.items = new Map();
    this.pending = new Set();
    this.cells = new Map();
    this._renderScheduled = false;
    this.scroll.addEventListener('scroll', () => this.scheduleRender());
    new ResizeObserver(() => (this.scroll.clientWidth === this.laidOutWidth ? this.render() : this.relayout())).observe(this.scroll);
    this.canvas.addEventListener('click', (e) => {
      const cell = e.target.closest('.cell');
      if (cell) this.onOpen(Number(cell.dataset.i));
    });
  }

  setQuery(client, aspects, keepScroll = false) {
    this.client = client;
    this.aspects = aspects;
    this.total = aspects.length;
    this.items.clear();
    this.pending.clear();
    if (!keepScroll) this.scroll.scrollTop = 0;
    this.relayout();
  }

  relayout() {
    if (!this.aspects) return;
    const width = this.scroll.clientWidth - 2 * GAP;
    if (width <= 0) return;
    this.laidOutWidth = this.scroll.clientWidth;
    this.cellRects = layoutRects(layoutOrDefault(load('layout')), this.aspects, width, load('thumbSize', THUMB_SIZE_DEFAULT));
    this.tallest = this.cellRects.h.reduce((tallest, h) => Math.max(tallest, h), 0);
    this.canvas.style.height = `${this.cellRects.height}px`;
    this.cells.clear();
    this.canvas.textContent = '';
    this.render();
  }

  visibleCells() {
    const { y, h } = this.cellRects;
    const screen = this.scroll.clientHeight;
    const top = this.scroll.scrollTop - screen;
    const bottom = this.scroll.scrollTop + screen * 2;
    const visible = new Set();
    const end = firstIndex(y, (cellTop) => cellTop > bottom);
    for (let i = firstIndex(y, (cellTop) => cellTop + this.tallest >= top); i < end; i++) {
      if (y[i] + h[i] >= top) visible.add(i);
    }
    return visible;
  }

  scheduleRender() {
    if (this._renderScheduled) return;
    this._renderScheduled = true;
    requestAnimationFrame(() => {
      this._renderScheduled = false;
      this.render();
    });
  }

  render() {
    if (!this.cellRects) return;
    const wanted = this.visibleCells();
    for (const [i, el] of this.cells) {
      if (!wanted.has(i)) {
        el.remove();
        this.cells.delete(i);
      }
    }
    for (const i of wanted) this.renderCell(i);
    this.fetchMissing(wanted);
  }

  renderCell(i) {
    const { x, y, w, h } = this.cellRects;
    let cell = this.cells.get(i);
    if (!cell) {
      cell = document.createElement('div');
      cell.className = 'cell';
      cell.dataset.i = i;
      this.canvas.appendChild(cell);
      this.cells.set(i, cell);
    }
    cell.style.cssText = `left:${x[i]}px;top:${y[i]}px;width:${w[i]}px;height:${h[i]}px`;
    this.fillCell(cell, i, thumbStepFor(w[i], h[i]));
  }

  fillCell(cell, i, size) {
    const item = this.items.get(i);
    if (!item || cell.dataset.filled === `${this.client.id}:${i}:${size}`) return;
    cell.dataset.filled = `${this.client.id}:${i}:${size}`;
    cell.title = item.name;
    const img = document.createElement('img');
    img.loading = 'lazy';
    img.src = thumbUrl(this.client.db, item.path, size, item.mtime);
    img.onerror = () => {
      const label = document.createElement('div');
      label.className = `placeholder ${item.kind}`;
      label.textContent = item.name;
      cell.replaceChildren(label);
    };
    cell.replaceChildren(img);
  }

  async fetchMissing(wanted) {
    const pages = new Set();
    for (const i of wanted) {
      if (!this.items.has(i)) pages.add(Math.floor(i / PAGE));
    }
    await Promise.all([...pages].filter((page) => !this.pending.has(page)).map((page) => this.fetchPage(page)));
  }

  async fetchPage(page) {
    this.pending.add(page);
    const client = this.client;
    try {
      const data = await client.items(page * PAGE, PAGE);
      if (client !== this.client) return;
      const end = Math.min(page * PAGE + PAGE, this.total);
      for (let i = page * PAGE; i < end; i++) this.items.set(i, null);
      for (const item of data.items) this.items.set(item.i, item);
      this.render();
    } catch (e) {
      console.error(e);
    } finally {
      if (client === this.client) this.pending.delete(page);
    }
  }

  item(i) {
    return this.items.get(i);
  }
}
