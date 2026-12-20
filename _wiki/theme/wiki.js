const root = document.documentElement;
const $$ = (q) => [...document.querySelectorAll(q)];

const q = document.getElementById('q');
const hits = document.getElementById('hits');

function setLang(lang) {
  root.lang = root.dataset.lang = lang;
  $$('[data-set-lang]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.setLang === lang)));
  localStorage.setItem('lang', lang);
  q.placeholder = lang === 'ja' ? 'Wiki 内を検索' : 'Search the wiki';
  if (q.value) search();
}
$$('[data-set-lang]').forEach((b) => b.addEventListener('click', () => setLang(b.dataset.setLang)));


/* Captures exist once per theme: name.webp and name-light.webp. */
function setTheme(theme) {
  root.dataset.theme = theme;
  $$('[data-themed]').forEach((el) => ['src', 'srcset', 'poster'].forEach((k) => {
    const v = el.getAttribute(k);
    if (v) el.setAttribute(k, v.replace(/(media\/[a-z_]+)(-light)?(?=[@.])/g, `$1${theme === 'light' ? '-light' : ''}`));
  }));
}
setTheme(localStorage.getItem('theme') || 'dark');
document.getElementById('theme').addEventListener('click', () => {
  setTheme(root.dataset.theme === 'dark' ? 'light' : 'dark');
  localStorage.setItem('theme', root.dataset.theme);
  $$('.clip video').forEach((v) => { if (!v.closest('.clip').querySelector('.play').classList.contains('paused')) v.play(); });
});

const nav = document.getElementById('nav');
const menu = document.getElementById('menu');
function openNav(open) { nav.classList.toggle('open', open); menu.setAttribute('aria-expanded', String(open)); }
menu.addEventListener('click', () => openNav(!nav.classList.contains('open')));
nav.addEventListener('click', (e) => e.target.closest('a[href]') && openNav(false));
const here = nav.querySelector('.here');
if (here && here.offsetTop + 60 > nav.clientHeight) nav.scrollTop = here.offsetTop - nav.clientHeight / 3;

$$('.opts input').forEach((input) => input.addEventListener('change', () =>
  input.closest('.picker').querySelectorAll('[data-ly]').forEach((el) => el.classList.toggle('on', el.dataset.ly === input.value))));

const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
$$('.clip').forEach((clip) => {
  const video = clip.querySelector('video');
  const button = clip.querySelector('.play');
  let stopped = still;
  const sync = () => button.classList.toggle('paused', video.paused);
  ['play', 'pause'].forEach((name) => video.addEventListener(name, sync));
  button.addEventListener('click', () => { stopped = !video.paused; if (stopped) video.pause(); else video.play(); });
  new IntersectionObserver(([e]) => { if (!e.isIntersecting) video.pause(); else if (!stopped) video.play().catch(sync); }, { threshold: .35 }).observe(video);
  sync();
});

/* Menu of a command page: a submenu opens below its row; a description longer than its two lines, or with a picture, opens on a click. */
function fitNotes() {
  $$('.mi:not(.open) > .ds').forEach((ds) => {
    const tx = ds.firstElementChild;
    const can = ds.offsetParent !== null && (!!tx.querySelector('figure') || tx.scrollHeight > tx.clientHeight + 1);
    ds.parentElement.classList.toggle('can', can);
    if (can) { ds.tabIndex = 0; ds.setAttribute('role', 'button'); ds.setAttribute('aria-expanded', 'false'); }
    else { ds.removeAttribute('tabindex'); ds.removeAttribute('role'); ds.removeAttribute('aria-expanded'); }
  });
}
function toggleNote(ds) {
  const row = ds.parentElement;
  if (!row.matches('.can, .open')) return;
  ds.setAttribute('aria-expanded', String(row.classList.toggle('open')));
  fitNotes();
}
$$('.mi > button.nm').forEach((b) => b.addEventListener('click', () => {
  const open = b.getAttribute('aria-expanded') !== 'true';
  b.setAttribute('aria-expanded', String(open));
  b.parentElement.nextElementSibling.hidden = !open;
  fitNotes();
}));
document.addEventListener('click', (e) => { const ds = e.target.closest('.mi > .ds'); if (ds && !e.target.closest('a')) toggleNote(ds); });
document.addEventListener('keydown', (e) => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('.mi > .ds[role=button]')) { e.preventDefault(); toggleNote(e.target); } });
function revealRow() {
  const row = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
  for (let box = row && row.closest('.nested'); box; box = box.parentElement.closest('.nested')) {
    if (box.hidden) box.previousElementSibling.querySelector('button.nm').click();
  }
  if (row && row.matches('.sub') && row.nextElementSibling.hidden) row.querySelector('button.nm').click();
  if (row && row.closest('.nested, .sub')) row.scrollIntoView();
}
addEventListener('hashchange', revealRow);
revealRow();
let fitting = 0;
addEventListener('resize', () => { cancelAnimationFrame(fitting); fitting = requestAnimationFrame(fitNotes); });
fitNotes();
document.fonts.ready.then(fitNotes);

const links = $$('#nav .toc a');
const spy = () => {
  const y = innerHeight * .35;
  const now = links.filter((a) => document.querySelector(a.hash).getBoundingClientRect().top < y).pop();
  links.forEach((a) => a.classList.toggle('now', a === now));
};
addEventListener('scroll', spy, { passive: true });
spy();

/* Search: every word must appear; hiragana = katakana, full width = half width. */
const norm = (s) => s.normalize('NFKC').toLowerCase().replace(/[\u30a1-\u30f6]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0x60));
const rows = window.WIKI_INDEX.map((r) => ({ ...r, np: r.p.map(norm), nh: r.h.map(norm), nt: r.t.map(norm), na: norm(r.a) }));
const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
function marked(text, words) {
  const n = norm(text);
  if (n.length !== text.length) return esc(text);
  const on = new Array(text.length).fill(false);
  words.forEach((w) => { for (let i = n.indexOf(w); i >= 0; i = n.indexOf(w, i + 1)) on.fill(true, i, i + w.length); });
  return text.replace(/[\s\S]/g, (c, i) => `${on[i] && !on[i - 1] ? '<mark>' : ''}${esc(c)}${on[i] && !on[i + 1] ? '</mark>' : ''}`);
}
function search() {
  const words = norm(q.value).split(/\s+/).filter(Boolean);
  hits.hidden = !words.length;
  if (!words.length) return;
  const l = root.dataset.lang === 'ja' ? 0 : 1;
  const o = 1 - l;
  const found = rows.map((r) => {
    let score = 0;
    for (const w of words) {
      const s = r.nh[l] === w ? (r.u.includes('#') ? 12 : 14) : r.nh[l].startsWith(w) ? 8 : r.nh[l].includes(w) ? 6 : r.na.includes(w) ? 5 : r.np[l].includes(w) ? 3 : r.nt[l].includes(w) ? 2 : r.nh[o].includes(w) || r.np[o].includes(w) ? 1 : 0;
      if (!s) return null;
      score += s;
    }
    return { r, score };
  }).filter(Boolean).sort((a, b) => b.score - a.score).slice(0, 12);
  hits.innerHTML = found.map(({ r }, i) => {
    const first = Math.min(...words.map((w) => r.nt[l].indexOf(w)).filter((x) => x >= 0));
    const from = Number.isFinite(first) && first > 24 ? first - 12 : 0;
    const text = (from ? '…' : '') + r.t[l].slice(from, from + 90);
    return `<a role="option" href="${r.u}" aria-selected="${!i}">${r.h[l] === r.p[l] ? '' : `<small>${esc(r.p[l])}</small>`}<b>${marked(r.h[l], words)}</b>${text ? `<p>${marked(text, words)}</p>` : ''}</a>`;
  }).join('') || `<p class="none">${l ? 'No results.' : '見つかりません。'}</p>`;
}
q.addEventListener('input', search);
q.addEventListener('focus', search);
q.addEventListener('keydown', (e) => {
  const all = [...hits.querySelectorAll('a')];
  const at = all.findIndex((a) => a.getAttribute('aria-selected') === 'true');
  if (e.key === 'Escape') { hits.hidden = true; q.blur(); }
  if (e.isComposing || !all.length) return;
  if (e.key === 'Enter') all[at].click();
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    const next = all[(at + (e.key === 'ArrowDown' ? 1 : all.length - 1)) % all.length];
    all[at].setAttribute('aria-selected', 'false'); next.setAttribute('aria-selected', 'true'); next.scrollIntoView({ block: 'nearest' });
  }
});
hits.addEventListener('click', () => { hits.hidden = true; q.blur(); });
document.addEventListener('pointerdown', (e) => { if (!e.target.closest('#search')) hits.hidden = true; });
document.addEventListener('keydown', (e) => { if (e.key === '/' && !e.target.closest('input')) { e.preventDefault(); q.focus(); q.select(); } });
setLang('ja');
