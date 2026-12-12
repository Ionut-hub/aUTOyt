// Illustrated documentary scenes as SVG (layered silhouettes, atmospheric light).
// scene(spec, W, H) -> SVG string. Spec fields: sky, layers[], props[], special, seed, focus.
'use strict';

function rng(seed) {
  let s = (seed >>> 0) || 1;
  return () => { s ^= s << 13; s >>>= 0; s ^= s >> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; };
}
const lerp = (a, b, t) => a + (b - a) * t;
function hex(c) { const n = parseInt(c.slice(1), 16); return [n >> 16, (n >> 8) & 255, n & 255]; }
function mix(c1, c2, t) { const a = hex(c1), b = hex(c2); return '#' + a.map((v, i) => Math.round(lerp(v, b[i], t)).toString(16).padStart(2, '0')).join(''); }

const SKIES = {
  day:      { top: '#5d93b8', mid: '#a9c9d6', hor: '#efe6c8', near: '#0d2417', haze: '#b8ccc0', sun: '#fff6d8', light: 0.9 },
  dawn:     { top: '#2d4470', mid: '#9a7a9a', hor: '#f7c08e', near: '#120f1c', haze: '#c99a96', sun: '#ffe2b0', light: 0.75 },
  dusk:     { top: '#221c44', mid: '#a0465f', hor: '#f29a52', near: '#140b16', haze: '#a85a63', sun: '#ffcf8a', light: 0.7 },
  night:    { top: '#03070f', mid: '#0c1a30', hor: '#1f3a58', near: '#02050a', haze: '#1c2f45', sun: '#dfe8ff', light: 0.35 },
  storm:    { top: '#0c1016', mid: '#232c35', hor: '#4b5862', near: '#05090a', haze: '#3b4850', sun: '#cfe0ff', light: 0.4 },
  overcast: { top: '#5d6a70', mid: '#8c9894', hor: '#c3c8bb', near: '#0c1c14', haze: '#99a69c', sun: '#ffffff', light: 0.6 },
  arctic:   { top: '#6f8fb0', mid: '#b9cddc', hor: '#eef3f5', near: '#1b2733', haze: '#c9d6df', sun: '#fffbea', light: 0.95 },
  winter:   { top: '#1d2a3d', mid: '#5b6b80', hor: '#b7b4b0', near: '#0b1016', haze: '#7d8794', sun: '#f4efe0', light: 0.55 },
  green:    { top: '#284a36', mid: '#4f7a54', hor: '#a8c48a', near: '#06140c', haze: '#7fa07a', sun: '#fbffd8', light: 0.7 },
};

function defs(p, W, H) {
  return `<defs>
  <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${p.top}"/><stop offset="0.55" stop-color="${p.mid}"/><stop offset="1" stop-color="${p.hor}"/></linearGradient>
  <radialGradient id="sunglow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="${p.sun}" stop-opacity="0.95"/><stop offset="0.25" stop-color="${p.sun}" stop-opacity="0.35"/><stop offset="1" stop-color="${p.sun}" stop-opacity="0"/></radialGradient>
  <radialGradient id="vig" cx="0.5" cy="0.5" r="0.75"><stop offset="0.55" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity="0.6"/></radialGradient>
  <linearGradient id="water" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${mix(p.hor, p.mid, 0.3)}"/><stop offset="1" stop-color="${mix(p.top, p.near, 0.5)}"/></linearGradient>
  <linearGradient id="mistg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${p.haze}" stop-opacity="0"/><stop offset="0.6" stop-color="${p.haze}" stop-opacity="0.55"/><stop offset="1" stop-color="${p.haze}" stop-opacity="0"/></linearGradient>
  <filter id="blur8"><feGaussianBlur stdDeviation="${W / 300}"/></filter>
  <filter id="blur30"><feGaussianBlur stdDeviation="${W / 80}"/></filter>
  <filter id="glow"><feGaussianBlur stdDeviation="${W / 250}" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  <filter id="grain" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="3" result="n"/><feColorMatrix type="saturate" values="0"/><feComponentTransfer><feFuncA type="table" tableValues="0 0.10"/></feComponentTransfer></filter>
  <filter id="paper"><feTurbulence type="fractalNoise" baseFrequency="0.012" numOctaves="3" seed="7"/><feColorMatrix type="saturate" values="0"/><feComponentTransfer><feFuncA type="table" tableValues="0 0.06"/></feComponentTransfer></filter>
  </defs>`;
}

// ---------------------------------------------------------------- terrain
function ridge(r, W, H, base, amp, rough, color, op = 1) {
  let d = `M0 ${H} L0 ${base}`;
  const n = 60; let y = base, v = 0;
  for (let i = 0; i <= n; i++) {
    v = v * 0.75 + (r() - 0.5) * rough;
    y = base - amp * (0.5 + 0.5 * Math.sin(i / n * Math.PI * (1.3 + r() * 0.05) + r() * 0.2)) + v * amp;
    d += ` L${(i / n * W).toFixed(1)} ${y.toFixed(1)}`;
  }
  return `<path d="${d} L${W} ${H} Z" fill="${color}" opacity="${op}"/>`;
}

function canopyLine(r, W, H, base, size, color, opts = {}) {
  // a tree line of round crowns + palms + emergent trees
  let s = `<g fill="${color}">`;
  s += `<rect x="0" y="${base}" width="${W}" height="${H - base}"/>`;
  let x = -size;
  while (x < W + size) {
    const rr = size * (0.5 + r() * 0.7);
    const yy = base - rr * (0.3 + r() * 0.9);
    // crown = cluster of circles
    for (let k = 0; k < 5; k++) {
      s += `<circle cx="${(x + (r() - 0.5) * rr).toFixed(1)}" cy="${(yy + (r() - 0.3) * rr * 0.7).toFixed(1)}" r="${(rr * (0.5 + r() * 0.5)).toFixed(1)}"/>`;
    }
    if (opts.palms && r() < opts.palms) s += palm(r, x + rr, base, size * (2.2 + r() * 1.4), color);
    if (opts.emergent && r() < opts.emergent) s += emergent(r, x, base, size * (2.6 + r() * 1.5), color);
    x += rr * (0.9 + r() * 0.6);
  }
  return s + '</g>';
}

function palm(r, x, base, h, color) {
  const lean = (r() - 0.5) * h * 0.35;
  const tx = x + lean, ty = base - h;
  let s = `<path d="M${x - h * 0.02} ${base} Q${x + lean * 0.3} ${base - h * 0.5} ${tx} ${ty} L${tx + h * 0.025} ${ty} Q${x + lean * 0.3 + h * 0.03} ${base - h * 0.5} ${x + h * 0.03} ${base} Z" fill="${color}"/>`;
  for (let k = 0; k < 9; k++) {
    const a = -Math.PI / 2 + (k / 8 - 0.5) * Math.PI * 1.7 + (r() - 0.5) * 0.2;
    const L = h * (0.32 + r() * 0.14);
    const ex = tx + Math.cos(a) * L, ey = ty + Math.sin(a) * L * 0.55 + L * 0.35;
    const mx = tx + Math.cos(a) * L * 0.5, my = ty + Math.sin(a) * L * 0.5 - L * 0.12;
    s += `<path d="M${tx} ${ty} Q${mx} ${my - L * 0.08} ${ex} ${ey} Q${mx} ${my + L * 0.1} ${tx} ${ty + h * 0.012} Z" fill="${color}"/>`;
  }
  return s;
}

function emergent(r, x, base, h, color) {
  const top = base - h;
  let s = `<path d="M${x - h * 0.02} ${base} L${x - h * 0.008} ${top + h * 0.2} L${x + h * 0.008} ${top + h * 0.2} L${x + h * 0.02} ${base} Z" fill="${color}"/>`;
  const w = h * (0.35 + r() * 0.2);
  for (let k = 0; k < 9; k++) {
    s += `<ellipse cx="${x + (r() - 0.5) * w}" cy="${top + h * 0.12 + (r() - 0.5) * h * 0.12}" rx="${w * (0.2 + r() * 0.2)}" ry="${h * (0.05 + r() * 0.05)}" fill="${color}"/>`;
  }
  return s;
}

function canopyTop(r, W, H, p) {
  // seen from above: cauliflower carpet
  let s = `<rect width="${W}" height="${H}" fill="${mix('#1d3b22', p.near, 0.2)}"/>`;
  const greens = ['#24502c', '#2f6335', '#3d7a3e', '#4e8c47', '#1c4224', '#5b9a4f'];
  const n = Math.round(W * H / 2600);
  const items = [];
  for (let i = 0; i < n; i++) items.push([r() * W, r() * H, (12 + r() * 46) * W / 1920]);
  items.sort((a, b) => a[2] - b[2]);
  for (const [x, y, rr] of items) {
    const g = mix(greens[Math.floor(r() * greens.length)], p.haze, 0.15);
    s += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${rr.toFixed(1)}" fill="${mix(g, '#000000', 0.35)}"/>`;
    s += `<circle cx="${(x - rr * 0.18).toFixed(1)}" cy="${(y - rr * 0.18).toFixed(1)}" r="${(rr * 0.8).toFixed(1)}" fill="${g}"/>`;
    s += `<circle cx="${(x - rr * 0.35).toFixed(1)}" cy="${(y - rr * 0.35).toFixed(1)}" r="${(rr * 0.35).toFixed(1)}" fill="${mix(g, '#e8f0b0', 0.25)}"/>`;
  }
  return s;
}

function water(r, W, H, top, bottom, p, narrow) {
  let s = '';
  if (narrow) {
    const w0 = W * 0.08, w1 = W * 0.7;
    s += `<path d="M${W / 2 - w0} ${top} C${W * 0.35} ${lerp(top, bottom, 0.4)} ${W * 0.62} ${lerp(top, bottom, 0.6)} ${W / 2 - w1 / 2} ${bottom} L${W / 2 + w1 / 2} ${bottom} C${W * 0.75} ${lerp(top, bottom, 0.6)} ${W * 0.52} ${lerp(top, bottom, 0.4)} ${W / 2 + w0} ${top} Z" fill="url(#water)"/>`;
  } else {
    s += `<rect x="0" y="${top}" width="${W}" height="${bottom - top}" fill="url(#water)"/>`;
  }
  for (let i = 0; i < 70; i++) {
    const y = lerp(top, bottom, Math.pow(r(), 0.8));
    const t = (y - top) / (bottom - top);
    const len = W * (0.02 + r() * 0.08) * (0.4 + t);
    const x = narrow ? W / 2 + (r() - 0.5) * W * 0.6 * t : r() * W;
    s += `<rect x="${x}" y="${y}" width="${len}" height="${Math.max(1.5, 3 * t)}" fill="${p.sun}" opacity="${0.06 + 0.18 * r()}"/>`;
  }
  return s;
}

function floor(r, W, H, p) {
  // big foreground leaves and roots in the corners
  const c = p.near, c2 = mix(p.near, p.haze, 0.18);
  let s = `<g>`;
  for (const side of [0, 1]) {
    for (let k = 0; k < 7; k++) {
      const U = Math.min(W, H); const bx = side ? W + W * 0.02 : -W * 0.02, by = H - U * (0.3 - r() * 0.35);
      const a = (side ? Math.PI : 0) + (side ? 1 : -1) * (0.2 + r() * 1.0);
      const L = U * (0.25 + r() * 0.35), w = L * (0.22 + r() * 0.12);
      const ex = bx + Math.cos(a) * L, ey = by + Math.sin(a) * L;
      const nx = -Math.sin(a) * w, ny = Math.cos(a) * w;
      const mx = (bx + ex) / 2, my = (by + ey) / 2;
      s += `<path d="M${bx} ${by} Q${mx + nx} ${my + ny} ${ex} ${ey} Q${mx - nx} ${my - ny} ${bx} ${by} Z" fill="${k % 2 ? c : c2}"/>`;
      s += `<path d="M${bx} ${by} L${ex} ${ey}" stroke="${mix(c2, p.haze, 0.25)}" stroke-width="${W / 900}" opacity="0.5"/>`;
    }
  }
  return s + '</g>';
}

// ---------------------------------------------------------------- props
function plane(x, y, sc, ang, color, broken, glowFire) {
  // side view of a four-engine turboprop airliner
  const g = `<g transform="translate(${x} ${y}) rotate(${ang}) scale(${sc})">
    <path d="M-260 -6 Q-280 0 -258 12 L200 16 Q260 14 290 4 Q300 -2 288 -8 Q250 -22 200 -22 L-200 -22 Z" fill="${color}"/>
    <path d="M-230 -20 L-290 -86 L-262 -86 L-180 -20 Z" fill="${color}"/>
    <path d="M-250 6 L-320 16 L-310 22 L-230 14 Z" fill="${color}"/>
    ${broken ? '' : `<path d="M-20 4 L-120 40 L-90 44 L60 8 Z" fill="${mix(color, '#000000', 0.25)}"/>`}
    <rect x="-10" y="-4" width="60" height="14" rx="7" fill="${color}"/>
    <rect x="-70" y="2" width="56" height="12" rx="6" fill="${mix(color, '#000000', 0.2)}"/>
    ${Array.from({ length: 14 }, (_, i) => `<circle cx="${-170 + i * 26}" cy="-8" r="4" fill="#f6e7b8" opacity="0.7"/>`).join('')}
    ${broken ? `<path d="M-20 4 L-60 30 L-40 36 L0 10 Z" fill="${color}"/>` : ''}
    ${glowFire ? `<g filter="url(#glow)"><ellipse cx="-40" cy="20" rx="60" ry="16" fill="#ff8a2a" opacity="0.9"/><ellipse cx="-60" cy="22" rx="30" ry="8" fill="#ffe08a"/></g>` : ''}
  </g>`;
  return g;
}

function figure(x, y, h, pose, color, rim) {
  // a girl in a summer dress, silhouette; y = feet
  const s = h / 100;
  const parts = {
    walk: `<circle cx="0" cy="-88" r="7"/><path d="M-6 -95 Q4 -104 8 -88 L12 -70 L4 -74 Z"/><path d="M-5 -80 L5 -80 L14 -40 L-12 -40 Z"/><path d="M-6 -42 L-14 0 L-9 0 L0 -40 Z"/><path d="M3 -42 L10 -2 L15 -2 L8 -42 Z"/><path d="M-4 -78 L-14 -56 L-11 -55 L0 -74 Z"/><path d="M4 -78 L12 -58 L9 -56 L1 -74 Z"/>`,
    wade: `<circle cx="0" cy="-88" r="7"/><path d="M-6 -95 Q4 -104 8 -88 L12 -70 L4 -74 Z"/><path d="M-5 -80 L5 -80 L14 -40 L-12 -40 Z"/><path d="M-4 -78 L-20 -62 L-17 -60 L0 -73 Z"/><path d="M4 -78 L20 -64 L18 -61 L1 -73 Z"/><rect x="-14" y="-40" width="28" height="14"/><rect x="-14" y="-26" width="28" height="14" opacity="0.5"/>`,
    sit: `<circle cx="0" cy="-58" r="7"/><path d="M-6 -65 Q4 -74 8 -58 L11 -44 L4 -46 Z"/><path d="M-6 -50 L5 -50 Q12 -30 10 -16 L-10 -16 Q-12 -30 -6 -50 Z"/><path d="M-10 -18 L22 -20 L22 -12 L-10 -8 Z"/><path d="M14 -20 L24 0 L18 0 L10 -16 Z"/><path d="M2 -46 L14 -28 L10 -26 L-2 -42 Z"/>`,
    lie: `<g transform="rotate(-90)"><circle cx="0" cy="-88" r="7"/><path d="M-5 -80 L5 -80 L14 -40 L-12 -40 Z"/><path d="M-6 -42 L-8 0 L-3 0 L0 -40 Z"/><path d="M3 -42 L6 -2 L11 -2 L8 -42 Z"/></g>`,
    stand: `<circle cx="0" cy="-88" r="7"/><path d="M-6 -95 Q4 -104 8 -88 L11 -70 L4 -74 Z"/><path d="M-5 -80 L5 -80 L13 -40 L-13 -40 Z"/><path d="M-6 -42 L-7 0 L-2 0 L0 -40 Z"/><path d="M2 -42 L3 0 L8 0 L7 -40 Z"/><path d="M-5 -78 L-11 -50 L-8 -49 L-1 -74 Z"/><path d="M5 -78 L11 -50 L8 -49 L1 -74 Z"/>`,
    man: `<circle cx="0" cy="-90" r="7.5"/><path d="M-8 -82 L8 -82 L10 -44 L-10 -44 Z"/><path d="M-9 -46 L-9 0 L-3 0 L0 -44 Z"/><path d="M1 -44 L3 0 L9 0 L9 -46 Z"/><path d="M-8 -80 L-14 -48 L-10 -47 L-5 -76 Z"/><path d="M8 -80 L14 -48 L10 -47 L5 -76 Z"/><path d="M-10 -96 L10 -96 L6 -102 L-6 -102 Z"/>`,
    woman: `<path d="M-9 -86 Q-10 -101 0 -101 Q10 -101 9 -86 Q8 -78 0 -78 Q-8 -78 -9 -86 Z"/><path d="M-7 -80 L7 -80 Q10 -60 15 -18 Q0 -14 -15 -18 Q-10 -60 -7 -80 Z"/><path d="M-6 -78 L-15 -46 L-11 -44 L-3 -72 Z"/><path d="M6 -78 L14 -48 L10 -46 L3 -72 Z"/><path d="M-6 -20 L-6 0 L-1 0 L-1 -20 Z"/><path d="M2 -20 L2 0 L7 0 L7 -20 Z"/><path d="M-9 -2 L-1 -2 L-1 1 L-10 1 Z"/><path d="M2 -2 L10 -2 L10 1 L2 1 Z"/>`,
  };
  let g = `<g transform="translate(${x} ${y}) scale(${s})" fill="${color}">${parts[pose] || parts.walk}</g>`;
  if (rim) g = `<g filter="url(#glow)" opacity="0.5" fill="${rim}"><g transform="translate(${x - h * 0.01} ${y}) scale(${s})">${parts[pose] || parts.walk}</g></g>` + g;
  return g;
}

function seats(x, y, h, color, ang = 0, withGirl = false) {
  const s = h / 100;
  let g = `<g transform="translate(${x} ${y}) rotate(${ang}) scale(${s})" fill="${color}">`;
  for (let i = 0; i < 3; i++) {
    const ox = -75 + i * 52;
    g += `<path d="M${ox} -100 Q${ox - 4} -60 ${ox} -30 L${ox + 44} -30 Q${ox + 48} -60 ${ox + 44} -100 Q${ox + 22} -108 ${ox} -100 Z"/><rect x="${ox - 4}" y="-34" width="52" height="16" rx="5"/>`;
  }
  g += `<rect x="-78" y="-18" width="160" height="8"/><rect x="-66" y="-12" width="6" height="12"/><rect x="62" y="-12" width="6" height="12"/>`;
  if (withGirl) g += `<circle cx="-27" cy="-82" r="11" fill="${mix(color, '#000000', 0.3)}"/><path d="M-42 -70 L-12 -70 L-8 -30 L-46 -30 Z" fill="${mix(color, '#000000', 0.3)}"/>`;
  return g + '</g>';
}

function birdV(x, y, w, color, flap = 0.5) {
  return `<path d="M${x - w} ${y - w * 0.3 * flap} Q${x - w * 0.4} ${y - w * 0.4 * flap} ${x} ${y} Q${x + w * 0.4} ${y - w * 0.4 * flap} ${x + w} ${y - w * 0.3 * flap} Q${x + w * 0.45} ${y - w * 0.12} ${x} ${y + w * 0.12} Q${x - w * 0.45} ${y - w * 0.12} ${x - w} ${y - w * 0.3 * flap} Z" fill="${color}"/>`;
}

function hut(x, y, w, color, light) {
  const h = w * 0.8;
  return `<g fill="${color}"><rect x="${x - w * 0.42}" y="${y - h * 0.3}" width="${w * 0.04}" height="${h * 0.3}"/><rect x="${x + w * 0.38}" y="${y - h * 0.3}" width="${w * 0.04}" height="${h * 0.3}"/>
  <rect x="${x - w * 0.45}" y="${y - h * 0.62}" width="${w * 0.9}" height="${h * 0.34}"/>
  <path d="M${x - w * 0.62} ${y - h * 0.58} L${x} ${y - h * 1.1} L${x + w * 0.62} ${y - h * 0.58} Z"/></g>
  ${light ? `<rect x="${x - w * 0.12}" y="${y - h * 0.55}" width="${w * 0.16}" height="${h * 0.18}" fill="#ffc46b" filter="url(#glow)"/>` : ''}`;
}

function boat(x, y, w, color) {
  return `<g fill="${color}"><path d="M${x - w / 2} ${y - w * 0.06} L${x + w / 2} ${y - w * 0.08} Q${x + w * 0.45} ${y + w * 0.04} ${x + w * 0.3} ${y + w * 0.04} L${x - w * 0.4} ${y + w * 0.03} Z"/><rect x="${x + w * 0.46}" y="${y - w * 0.15}" width="${w * 0.06}" height="${w * 0.14}"/></g>`;
}

function caiman(x, y, w, color) {
  return `<g fill="${color}"><path d="M${x - w / 2} ${y} Q${x - w * 0.2} ${y - w * 0.05} ${x + w * 0.3} ${y - w * 0.03} L${x + w / 2} ${y} Z"/><circle cx="${x + w * 0.28}" cy="${y - w * 0.045}" r="${w * 0.02}"/><circle cx="${x + w * 0.2}" cy="${y - w * 0.045}" r="${w * 0.02}"/>
  ${Array.from({ length: 6 }, (_, i) => `<path d="M${x - w * 0.3 + i * w * 0.07} ${y - w * 0.02} l${w * 0.02} ${-w * 0.03} l${w * 0.02} ${w * 0.03} Z"/>`).join('')}</g>`;
}

function bolt(r, x, y0, y1, W) {
  let d = `M${x} ${y0}`, cx = x;
  const n = 12;
  for (let i = 1; i <= n; i++) { cx += (r() - 0.5) * W * 0.05; d += ` L${cx} ${lerp(y0, y1, i / n)}`; }
  return `<g filter="url(#glow)"><path d="${d}" stroke="#e8f0ff" stroke-width="${W / 400}" fill="none"/><path d="${d}" stroke="#9fc0ff" stroke-width="${W / 120}" fill="none" opacity="0.35"/></g>`;
}

function clouds(r, W, H, y, color, n, scale = 1, op = 0.9) {
  let s = `<g fill="${color}" opacity="${op}" filter="url(#blur8)">`;
  for (let i = 0; i < n; i++) {
    const cx = r() * W, cy = y + (r() - 0.5) * H * 0.15, w = W * (0.12 + r() * 0.2) * scale;
    for (let k = 0; k < 7; k++) s += `<ellipse cx="${cx + (r() - 0.5) * w}" cy="${cy + (r() - 0.5) * w * 0.15}" rx="${w * (0.2 + r() * 0.25)}" ry="${w * (0.08 + r() * 0.12)}"/>`;
  }
  return s + '</g>';
}

function city(r, W, H, base, color, lights) {
  let s = `<g fill="${color}">`; let x = 0;
  while (x < W) {
    const w = W * (0.02 + r() * 0.04), h = H * (0.05 + r() * 0.18);
    s += `<rect x="${x}" y="${base - h}" width="${w}" height="${h + 2}"/>`;
    if (lights) for (let k = 0; k < h / (H * 0.02); k++) for (let j = 0; j < w / (W * 0.008); j++) if (r() < 0.35) s += `<rect x="${x + j * W * 0.008 + 3}" y="${base - h + k * H * 0.02 + 6}" width="${W * 0.003}" height="${H * 0.007}" fill="#ffd68a" opacity="0.8"/>`;
    x += w + W * 0.003;
  }
  return s + '</g>';
}

function building(x, base, w, h, color, cross) {
  let s = `<rect x="${x - w / 2}" y="${base - h}" width="${w}" height="${h}" fill="${color}"/>`;
  for (let i = 0; i < 4; i++) for (let j = 0; j < 6; j++) s += `<rect x="${x - w / 2 + w * (0.08 + j * 0.15)}" y="${base - h + h * (0.12 + i * 0.2)}" width="${w * 0.08}" height="${h * 0.1}" fill="#ffe3a6" opacity="${0.5 + (i + j) % 3 * 0.2}"/>`;
  if (cross) s += `<g fill="#d83a3a"><rect x="${x - w * 0.03}" y="${base - h - h * 0.3}" width="${w * 0.06}" height="${h * 0.22}"/><rect x="${x - w * 0.1}" y="${base - h - h * 0.22}" width="${w * 0.2}" height="${h * 0.06}"/></g>`;
  return s;
}

function tower(x, base, h, color) {
  return `<g fill="${color}"><rect x="${x - h * 0.04}" y="${base - h}" width="${h * 0.08}" height="${h}"/><path d="M${x - h * 0.12} ${base - h} L${x + h * 0.12} ${base - h} L${x + h * 0.09} ${base - h * 1.12} L${x - h * 0.09} ${base - h * 1.12} Z"/><rect x="${x - h * 0.1}" y="${base - h * 1.1}" width="${h * 0.2}" height="${h * 0.06}" fill="#bfe0ff" opacity="0.7"/></g>`;
}

function bat(x, y, w, color) {
  return `<path transform="translate(${x} ${y}) scale(${w / 100})" d="M0 0 Q-10 -12 -22 -8 Q-34 -18 -50 -10 Q-44 -2 -40 8 Q-32 2 -26 8 Q-18 2 -12 10 Q-6 4 0 8 Q6 4 12 10 Q18 2 26 8 Q32 2 40 8 Q44 -2 50 -10 Q34 -18 22 -8 Q10 -12 0 0 Z" fill="${color}"/>`;
}

// ---------------------------------------------------------------- special scenes
function cabin(r, W, H, p) {
  const wall = '#2a2622', dark = '#0e0c0b';
  let s = `<rect width="${W}" height="${H}" fill="${wall}"/>`;
  // perspective cabin: vanishing point center
  const vx = W * 0.5, vy = H * 0.42;
  s += `<path d="M0 0 L${vx - W * 0.12} ${vy - H * 0.12} L${vx + W * 0.12} ${vy - H * 0.12} L${W} 0 Z" fill="#3a342e"/>`;
  s += `<path d="M0 ${H} L${vx - W * 0.12} ${vy + H * 0.12} L${vx + W * 0.12} ${vy + H * 0.12} L${W} ${H} Z" fill="#1b1714"/>`;
  s += `<rect x="${vx - W * 0.12}" y="${vy - H * 0.12}" width="${W * 0.24}" height="${H * 0.24}" fill="#151210"/>`;
  // windows on left wall with lightning outside
  for (let i = 0; i < 5; i++) {
    const t = i / 5, x = lerp(W * 0.04, vx - W * 0.13, Math.pow(t, 0.7)), sc = lerp(1, 0.25, Math.pow(t, 0.7));
    const y = lerp(H * 0.3, vy - H * 0.04, Math.pow(t, 0.7));
    s += `<ellipse cx="${x}" cy="${y}" rx="${W * 0.025 * sc}" ry="${H * 0.06 * sc}" fill="${i === 1 ? '#dfe9ff' : '#5a6b80'}" ${i === 1 ? 'filter="url(#glow)"' : ''}/>`;
  }
  // seat rows
  for (let row = 0; row < 7; row++) {
    const t = row / 7, k = lerp(1, 0.22, Math.pow(t, 0.6));
    const y = lerp(H * 1.02, vy + H * 0.06, Math.pow(t, 0.6));
    for (const side of [-1, 1]) {
      for (let j = 0; j < 3; j++) {
        const x = vx + side * (W * 0.09 * k + j * W * 0.11 * k);
        s += `<path d="M${x - W * 0.045 * k} ${y} L${x - W * 0.04 * k} ${y - H * 0.3 * k} Q${x} ${y - H * 0.34 * k} ${x + W * 0.04 * k} ${y - H * 0.3 * k} L${x + W * 0.045 * k} ${y} Z" fill="${mix('#4a3f3a', dark, 0.4 + 0.5 * t)}"/>`;
        if (r() < 0.55) s += `<circle cx="${x}" cy="${y - H * 0.33 * k}" r="${W * 0.018 * k}" fill="${dark}"/>`;
      }
    }
  }
  // falling luggage
  for (let i = 0; i < 9; i++) {
    const x = W * (0.2 + r() * 0.6), y = H * (0.15 + r() * 0.4), w = W * (0.03 + r() * 0.04);
    s += `<rect x="${x}" y="${y}" width="${w}" height="${w * 0.65}" rx="${w * 0.08}" transform="rotate(${(r() - 0.5) * 70} ${x} ${y})" fill="${['#7a3b2e', '#2e4a6b', '#6b5a2e', '#3f5d3a', '#8a2f2f'][i % 5]}"/>`;
  }
  // flash light from window
  s += `<ellipse cx="${W * 0.18}" cy="${H * 0.4}" rx="${W * 0.35}" ry="${H * 0.45}" fill="#cfe0ff" opacity="0.12" filter="url(#blur30)"/>`;
  return s;
}

function windowView(r, W, H, p, spec) {
  // inside the plane: oval window, two silhouettes looking out
  let s = `<rect width="${W}" height="${H}" fill="#24201d"/>`;
  const cx = W * 0.58, cy = H * 0.42, rx = W * 0.17, ry = H * 0.3;
  s += `<clipPath id="win"><ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}"/></clipPath>`;
  s += `<g clip-path="url(#win)"><rect x="${cx - rx}" y="${cy - ry}" width="${rx * 2}" height="${ry * 2}" fill="url(#sky)"/>`;
  s += canopyLine(r, W, H, cy + ry * 0.45, W * 0.012, mix(p.haze, p.near, 0.4));
  s += clouds(r, W, H, cy - ry * 0.3, p.storm ? '#3a4652' : '#ffffff', 5, 0.6, 0.8) + '</g>';
  s += `<ellipse cx="${cx}" cy="${cy}" rx="${rx * 1.12}" ry="${ry * 1.1}" fill="none" stroke="#3b3530" stroke-width="${W * 0.03}"/>`;
  s += `<ellipse cx="${cx}" cy="${cy}" rx="${rx * 1.12}" ry="${ry * 1.1}" fill="none" stroke="#14110f" stroke-width="${W * 0.004}"/>`;
  // two heads (mother and daughter) in silhouette, lower left
  s += `<g fill="#0a0908"><circle cx="${W * 0.36}" cy="${H * 0.62}" r="${H * 0.1}"/><path d="M${W * 0.24} ${H} Q${W * 0.26} ${H * 0.74} ${W * 0.36} ${H * 0.72} Q${W * 0.48} ${H * 0.74} ${W * 0.5} ${H} Z"/>`;
  s += `<circle cx="${W * 0.16}" cy="${H * 0.58}" r="${H * 0.11}"/><path d="M${W * 0.02} ${H} Q${W * 0.04} ${H * 0.72} ${W * 0.16} ${H * 0.7} Q${W * 0.3} ${H * 0.72} ${W * 0.31} ${H} Z"/></g>`;
  s += `<ellipse cx="${cx}" cy="${cy}" rx="${rx * 1.6}" ry="${ry * 1.5}" fill="${p.sun}" opacity="0.08" filter="url(#blur30)"/>`;
  return s;
}

function book(r, W, H) {
  let s = `<rect width="${W}" height="${H}" fill="#1a120c"/>`;
  s += `<ellipse cx="${W * 0.62}" cy="${H * 0.25}" rx="${W * 0.5}" ry="${H * 0.6}" fill="#ffcf8a" opacity="0.18" filter="url(#blur30)"/>`;
  s += `<rect y="${H * 0.62}" width="${W}" height="${H * 0.38}" fill="#3a2416"/>`;
  const cx = W * 0.5, cy = H * 0.66;
  s += `<path d="M${cx} ${cy} Q${cx - W * 0.12} ${cy - H * 0.06} ${cx - W * 0.26} ${cy - H * 0.02} L${cx - W * 0.27} ${cy + H * 0.13} Q${cx - W * 0.12} ${cy + H * 0.08} ${cx} ${cy + H * 0.14} Z" fill="#efe3c8"/>`;
  s += `<path d="M${cx} ${cy} Q${cx + W * 0.12} ${cy - H * 0.06} ${cx + W * 0.26} ${cy - H * 0.02} L${cx + W * 0.27} ${cy + H * 0.13} Q${cx + W * 0.12} ${cy + H * 0.08} ${cx} ${cy + H * 0.14} Z" fill="#f4ead2"/>`;
  for (let i = 0; i < 9; i++) for (const side of [-1, 1]) s += `<path d="M${cx + side * W * 0.03} ${cy + i * H * 0.012} Q${cx + side * W * 0.13} ${cy - H * 0.04 + i * H * 0.012} ${cx + side * W * 0.23} ${cy - H * 0.005 + i * H * 0.012}" stroke="#8a7a62" stroke-width="${H * 0.003}" fill="none" opacity="0.6"/>`;
  // a pressed leaf and a photo
  s += `<ellipse cx="${cx + W * 0.14}" cy="${cy + H * 0.07}" rx="${W * 0.04}" ry="${H * 0.015}" fill="#5d7a3a" transform="rotate(-20 ${cx + W * 0.14} ${cy + H * 0.07})"/>`;
  s += `<g transform="rotate(-8 ${cx - W * 0.15} ${cy + H * 0.05})"><rect x="${cx - W * 0.2}" y="${cy - H * 0.02}" width="${W * 0.09}" height="${H * 0.12}" fill="#f8f2e4"/><rect x="${cx - W * 0.193}" y="${cy - H * 0.01}" width="${W * 0.076}" height="${H * 0.08}" fill="#6b7d6a"/></g>`;
  // lamp
  s += `<path d="M${W * 0.78} ${H * 0.62} L${W * 0.8} ${H * 0.3} L${W * 0.81} ${H * 0.3} L${W * 0.8} ${H * 0.62} Z" fill="#0d0907"/><path d="M${W * 0.72} ${H * 0.3} L${W * 0.89} ${H * 0.3} L${W * 0.84} ${H * 0.18} L${W * 0.77} ${H * 0.18} Z" fill="#2a1c12"/>`;
  return s;
}

function fall(r, W, H, p, spec) {
  let s = canopyTop(r, W, H, p);
  s += clouds(r, W, H, H * 0.12, '#dfe6ea', 4, 1.3, 0.55) + clouds(r, W, H, H * 0.9, '#dfe6ea', 3, 1.3, 0.5);
  s += `<rect width="${W}" height="${H}" fill="${p.haze}" opacity="0.25"/>`;
  const sc = Math.min(W, H) * 0.0045;
  s += `<ellipse cx="${W * 0.5 + W * 0.02}" cy="${H * 0.5 + H * 0.04}" rx="${W * 0.06}" ry="${W * 0.025}" fill="#000" opacity="0.25" filter="url(#blur8)"/>`;
  s += `<g transform="translate(${W * 0.5} ${H * 0.5}) rotate(${spec.angle || -24}) scale(${sc})">
    ${[0, 1, 2].map(i => `<rect x="${-60 + i * 42}" y="-30" width="36" height="56" rx="8" fill="#5a5048"/><rect x="${-58 + i * 42}" y="-26" width="32" height="12" rx="5" fill="#3d362f"/>`).join('')}
    <circle cx="-42" cy="6" r="10" fill="#e8d8b0"/><path d="M-56 12 L-28 12 L-30 40 L-54 40 Z" fill="#d9e4ee"/>
    <path d="M-56 16 L-76 2" stroke="#e8d8b0" stroke-width="5"/><path d="M-28 16 L-10 30" stroke="#e8d8b0" stroke-width="5"/></g>`;
  return s;
}

function portrait2(r, W, H, p) {
  // mother and daughter silhouettes facing each other at dusk
  let s = `<rect width="${W}" height="${H}" fill="url(#sky)"/>`;
  s += `<circle cx="${W * 0.5}" cy="${H * 0.62}" r="${H * 0.5}" fill="url(#sunglow)"/>`;
  s += ridge(r, W, H, H * 0.78, H * 0.05, 0.4, mix(p.haze, p.near, 0.5));
  const c = p.near;
  s += `<g fill="${c}"><circle cx="${W * 0.38}" cy="${H * 0.38}" r="${H * 0.075}"/><path d="M${W * 0.3} ${H * 0.34} Q${W * 0.38} ${H * 0.25} ${W * 0.44} ${H * 0.33} L${W * 0.43} ${H * 0.48} L${W * 0.32} ${H * 0.48} Z"/><path d="M${W * 0.28} ${H} L${W * 0.31} ${H * 0.52} Q${W * 0.38} ${H * 0.44} ${W * 0.45} ${H * 0.52} L${W * 0.47} ${H} Z"/>`;
  s += `<circle cx="${W * 0.6}" cy="${H * 0.45}" r="${H * 0.065}"/><path d="M${W * 0.55} ${H * 0.42} Q${W * 0.6} ${H * 0.35} ${W * 0.66} ${H * 0.42} L${W * 0.67} ${H * 0.6} L${W * 0.54} ${H * 0.6} Z"/><path d="M${W * 0.52} ${H} L${W * 0.54} ${H * 0.57} Q${W * 0.6} ${H * 0.51} ${W * 0.66} ${H * 0.57} L${W * 0.68} ${H} Z"/></g>`;
  return s;
}

// ---------------------------------------------------------------- compose
// ---------------------------------------------------------------- winter / war / arctic set
function snowfield(r, W, H, base, color, hi) {
  // rolling snow with soft blue shadows and a lit crest
  let d = `M0 ${H} L0 ${base}`; const n = 40;
  for (let i = 0; i <= n; i++) d += ` L${(i / n * W).toFixed(1)} ${(base - H * 0.025 * Math.sin(i * 0.45 + r() * 0.3) - H * 0.01 * r()).toFixed(1)}`;
  let s = `<path d="${d} L${W} ${H} Z" fill="${color}"/>`;
  s += `<path d="${d.replace(`M0 ${H} L0 ${base}`, `M0 ${base}`)}" fill="none" stroke="${hi}" stroke-width="${H / 300}" opacity="0.6"/>`;
  for (let i = 0; i < 14; i++) s += `<ellipse cx="${r() * W}" cy="${base + (H - base) * (0.2 + r() * 0.7)}" rx="${W * (0.05 + r() * 0.12)}" ry="${H * 0.008}" fill="${hi}" opacity="${0.15 + r() * 0.2}"/>`;
  return s;
}

function icesea(r, W, H, base, p) {
  let s = `<rect x="0" y="${base}" width="${W}" height="${H - base}" fill="url(#water)"/>`;
  for (let i = 0; i < 26; i++) {
    const t = Math.pow(r(), 0.7), y = lerp(base, H, t), w = W * (0.03 + r() * 0.1) * (0.4 + t * 1.6), h = w * (0.08 + r() * 0.06);
    const x = r() * W;
    s += `<path d="M${x - w / 2} ${y} L${x - w * 0.35} ${y - h} L${x + w * 0.3} ${y - h * 1.1} L${x + w / 2} ${y} Z" fill="${mix(p.hor, '#ffffff', 0.5)}" opacity="0.92"/><rect x="${x - w / 2}" y="${y}" width="${w}" height="${h * 0.5}" fill="${mix(p.mid, p.near, 0.3)}" opacity="0.5"/>`;
  }
  return s;
}

function trench(r, W, H, base, p) {
  // a front-line trench seen from no man's land: mud parapet, sandbags, timber posts
  const mud = mix(p.near, '#3b2e22', 0.35), bag = mix(p.haze, '#8a7a60', 0.4);
  let s = `<rect x="0" y="${base}" width="${W}" height="${H - base}" fill="${mud}"/>`;
  let x = -20;
  while (x < W) {
    const w = W * (0.025 + r() * 0.01), h = w * 0.45, row = r() < 0.5 ? 2 : 3;
    for (let k = 0; k < row; k++) s += `<rect x="${x + (k % 2) * w * 0.5}" y="${base - h * (k + 1) + 2}" width="${w}" height="${h}" rx="${h * 0.4}" fill="${mix(bag, mud, 0.15 + 0.2 * r())}" stroke="${mud}" stroke-width="${W / 900}"/>`;
    x += w * (0.95 + r() * 0.2);
  }
  for (let i = 0; i < 9; i++) { const px = r() * W; const U = Math.min(W, H); s += `<rect x="${px}" y="${base - U * (0.08 + r() * 0.06)}" width="${U * 0.008}" height="${U * 0.2}" fill="${mix(mud, '#000000', 0.3)}"/>`; }
  return s;
}

function wire(r, W, H, base, color) {
  let s = `<g stroke="${color}" fill="none" stroke-width="${W / 1100}">`;
  const posts = [];
  for (let x = -W * 0.02; x < W * 1.05; x += W * (0.08 + r() * 0.05)) posts.push([x, base + (r() - 0.5) * H * 0.02]);
  for (const [x, y] of posts) s += `<path d="M${x} ${y} L${x + W * 0.004} ${y - H * 0.07}" stroke-width="${W / 400}"/><path d="M${x - W * 0.02} ${y} L${x + W * 0.025} ${y - H * 0.06}" stroke-width="${W / 500}"/>`;
  for (let k = 0; k < 3; k++) {
    let d = '';
    for (let i = 0; i < posts.length; i++) { const [x, y] = posts[i]; const yy = y - H * (0.02 + k * 0.022); d += (i ? ' Q' + (x - W * 0.04) + ' ' + (yy + H * 0.015) + ' ' : 'M') + x + ' ' + yy; }
    s += `<path d="${d}"/>`;
  }
  for (let i = 0; i < 40; i++) { const x = r() * W, y = base - H * (0.02 + r() * 0.05); s += `<circle cx="${x}" cy="${y}" r="${W / 450}" stroke-width="${W / 1400}"/>`; }
  return s + '</g>';
}

function soldier(x, y, h, pose, color) {
  // WWI soldier silhouette: brodie/pickelhaube-neutral round helmet, greatcoat, rifle
  const s = h / 100;
  const body = `<path d="M-9 -95 Q0 -110 9 -95 Z"/><ellipse cx="0" cy="-95" rx="15" ry="2.6"/><circle cx="0" cy="-88" r="7"/><path d="M-10 -80 L10 -80 L16 -30 L-16 -30 Z"/>`;
  const legs = { stand: `<path d="M-10 -32 L-9 0 L-3 0 L-1 -32 Z"/><path d="M1 -32 L3 0 L9 0 L10 -32 Z"/>`,
                 walk: `<path d="M-8 -32 L-16 0 L-10 0 L0 -32 Z"/><path d="M2 -32 L10 0 L16 0 L9 -32 Z"/>`,
                 sit: `<path d="M-14 -32 L18 -30 L18 -22 L-14 -24 Z"/><path d="M12 -30 L18 0 L12 0 L8 -26 Z"/>` };
  const arms = { stand: `<path d="M-10 -78 L-16 -46 L-12 -45 L-6 -74 Z"/><path d="M8 -78 L18 -50 L14 -48 L4 -74 Z"/><rect x="16" y="-118" width="2.6" height="88" transform="rotate(8 17 -74)"/>`,
                 walk: `<path d="M-10 -78 L-18 -50 L-14 -48 L-6 -74 Z"/><path d="M8 -78 L18 -52 L14 -50 L4 -74 Z"/><rect x="-24" y="-96" width="2.6" height="70" transform="rotate(-25 -22 -62)"/>`,
                 wave: `<path d="M-10 -78 L-24 -108 L-20 -110 L-6 -76 Z"/><path d="M8 -78 L14 -48 L10 -47 L4 -74 Z"/><path d="M-27 -108 L-28 -118 L-25.5 -118 L-25 -111 L-24 -120 L-21.5 -120 L-22 -110 L-20 -117 L-17.6 -116 L-19 -106 L-16 -110 L-14.5 -108.5 L-19 -101 Z"/>`,
                 sit: `<path d="M-8 -78 L10 -56 L8 -52 L-10 -72 Z"/>` };
  if (pose === 'sit') return `<g transform="translate(${x} ${y}) scale(${s})" fill="${color}"><path d="M-9 -65 Q0 -80 9 -65 Z"/><ellipse cx="0" cy="-65" rx="15" ry="2.6"/><circle cx="0" cy="-58" r="7"/><path d="M-10 -50 L8 -50 Q14 -30 12 -18 L-12 -18 Q-14 -30 -10 -50 Z"/><path d="M-10 -20 L22 -22 L22 -14 L-10 -10 Z"/><path d="M14 -22 L24 0 L18 0 L10 -18 Z"/><path d="M2 -46 L16 -28 L12 -26 L-2 -42 Z"/><rect x="-22" y="-80" width="2.6" height="80" transform="rotate(-12 -21 -40)"/></g>`;
  let g = `<g transform="translate(${x} ${y}) scale(${s})" fill="${color}">${body}${(legs[pose] || legs.stand)}${(arms[pose] || arms.stand)}</g>`;
  return g;
}

function xmastree(x, y, h, color, lights) {
  let s = `<g><path d="M${x} ${y - h} L${x - h * 0.32} ${y - h * 0.12} L${x + h * 0.32} ${y - h * 0.12} Z" fill="${color}"/><path d="M${x} ${y - h * 0.82} L${x - h * 0.24} ${y - h * 0.42} L${x + h * 0.24} ${y - h * 0.42} Z" fill="${color}"/><rect x="${x - h * 0.04}" y="${y - h * 0.13}" width="${h * 0.08}" height="${h * 0.13}" fill="${color}"/>`;
  if (lights) {
    s += `<g filter="url(#glow)">`;
    const rr = rng(Math.round(x + h));
    for (let i = 0; i < 18; i++) { const t = 0.15 + rr() * 0.8, w = h * 0.3 * t; s += `<circle cx="${x + (rr() - 0.5) * 2 * w}" cy="${y - h + t * h * 0.85}" r="${h * 0.014}" fill="#ffd27a"/>`; }
    s += `<circle cx="${x}" cy="${y - h}" r="${h * 0.03}" fill="#fff1b0"/></g>`;
    s += `<circle cx="${x}" cy="${y - h * 0.5}" r="${h * 0.9}" fill="url(#sunglow)" opacity="0.35"/>`;
  }
  return s + '</g>';
}

function lantern(x, y, sz) {
  return `<circle cx="${x}" cy="${y}" r="${sz * 2.4}" fill="url(#sunglow)" opacity="0.7"/><g filter="url(#glow)"><rect x="${x - sz * 0.25}" y="${y - sz * 0.4}" width="${sz * 0.5}" height="${sz * 0.7}" rx="${sz * 0.1}" fill="#ffcf6a"/></g>`;
}

function crosses(r, x, y, sz, n, color) {
  let s = `<g fill="${color}">`;
  for (let k = 0; k < n; k++) { const cx = x + (k - (n - 1) / 2) * sz * 0.9 + (r() - 0.5) * sz * 0.2, h = sz * (0.8 + r() * 0.3), cy = y + (r() - 0.5) * sz * 0.1;
    s += `<rect x="${cx - sz * 0.04}" y="${cy - h}" width="${sz * 0.08}" height="${h}"/><rect x="${cx - sz * 0.22}" y="${cy - h * 0.78}" width="${sz * 0.44}" height="${sz * 0.07}"/>`; }
  return s + '</g>';
}

function tent(x, y, w, color, light) {
  const h = w * 0.55;
  let s = `<path d="M${x - w / 2} ${y} L${x} ${y - h} L${x + w / 2} ${y} Z" fill="${color}"/><path d="M${x} ${y - h} L${x + w * 0.08} ${y} L${x - w * 0.08} ${y} Z" fill="${light ? '#ffcf7a' : mix(color, '#000000', 0.4)}" ${light ? 'filter="url(#glow)"' : ''}/><rect x="${x - w * 0.01}" y="${y - h * 1.12}" width="${w * 0.02}" height="${h * 0.14}" fill="${color}"/>`;
  return s;
}

function bear(x, y, w, color) {
  const s = w / 100;
  return `<g transform="translate(${x} ${y}) scale(${s})" fill="${color}"><path d="M-50 -10 Q-52 -42 -20 -46 L30 -44 Q48 -42 52 -30 L66 -34 Q74 -32 72 -24 L58 -18 Q56 -10 50 -10 L50 0 L40 0 L38 -12 L-26 -12 L-28 0 L-38 0 L-40 -10 Z"/><path d="M-50 -10 L-50 0 L-40 0 Z"/><circle cx="66" cy="-36" r="3"/></g>`;
}

function ship(x, y, w, color, kind) {
  const s = w / 100;
  if (kind === 'steam') return `<g transform="translate(${x} ${y}) scale(${s})" fill="${color}"><path d="M-50 0 L50 0 L42 12 L-44 12 Z"/><rect x="-30" y="-10" width="50" height="10"/><rect x="-6" y="-30" width="9" height="20"/><rect x="-36" y="-48" width="2" height="40"/><rect x="26" y="-44" width="2" height="36"/></g>`;
  return `<g transform="translate(${x} ${y}) scale(${s})" fill="${color}"><path d="M-50 0 L50 0 L44 12 L-42 12 Z"/><rect x="-22" y="-70" width="2.4" height="70"/><rect x="14" y="-62" width="2.4" height="62"/><path d="M-19 -66 L-19 -14 L6 -18 Z" opacity="0.85"/><path d="M17 -58 L17 -12 L38 -14 Z" opacity="0.85"/><rect x="-50" y="-4" width="100" height="4"/></g>`;
}

function city2(r, W, H, base, color, lights) {
  // two rows of houses with varied roofs (pitched, flat, dome, spire) and lit windows
  let s = '';
  for (const row of [0, 1]) {
    const c = row ? color : mix(color, '#ffffff', 0.12);
    const b = base + row * H * 0.035;
    s += `<g fill="${c}">`; let x = -W * 0.02;
    while (x < W) {
      const w = W * (0.035 + r() * 0.05), h = H * (0.05 + r() * (row ? 0.1 : 0.16)), roof = r();
      s += `<rect x="${x}" y="${b - h}" width="${w}" height="${h + H * 0.04}"/>`;
      if (roof < 0.45) s += `<path d="M${x - w * 0.04} ${b - h} L${x + w / 2} ${b - h - w * 0.4} L${x + w * 1.04} ${b - h} Z"/>`;
      else if (roof < 0.53) s += `<circle cx="${x + w / 2}" cy="${b - h}" r="${w * 0.32}"/><rect x="${x + w * 0.48}" y="${b - h - w * 0.55}" width="${w * 0.04}" height="${w * 0.3}"/>`;
      else if (roof < 0.6) s += `<path d="M${x + w * 0.3} ${b - h} L${x + w / 2} ${b - h - w * 1.3} L${x + w * 0.7} ${b - h} Z"/>`;
      else if (roof < 0.75) s += `<rect x="${x + w * 0.65}" y="${b - h - w * 0.25}" width="${w * 0.12}" height="${w * 0.25}"/>`;
      if (lights && row) for (let k = 0; k < h / (H * 0.025); k++) for (let j = 0; j < w / (W * 0.012); j++) if (r() < 0.3) s += `<rect x="${x + j * W * 0.012 + W * 0.004}" y="${b - h + k * H * 0.025 + H * 0.01}" width="${W * 0.004}" height="${H * 0.009}" fill="#ffd68a" opacity="0.85"/>`;
      x += w + W * (0.002 + r() * 0.006);
    }
    s += '</g>';
  }
  return s;
}

function scene(spec, W, H) {
  const r = rng(spec.seed || 7);
  const p = Object.assign({}, SKIES[spec.sky || 'day']);
  p.storm = spec.sky === 'storm';
  const U = Math.min(W, H);
  let s = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">` + defs(p, W, H);

  if (spec.special === 'cabin') s += cabin(r, W, H, p);
  else if (spec.special === 'window') s += windowView(r, W, H, p, spec);
  else if (spec.special === 'book') s += book(r, W, H);
  else if (spec.special === 'fall') s += fall(r, W, H, p, spec);
  else if (spec.special === 'portrait') s += portrait2(r, W, H, p);
  else if (spec.special === 'canopytop') s += canopyTop(r, W, H, p);
  else {
    const hor = H * (spec.horizon || 0.62);
    s += `<rect width="${W}" height="${H}" fill="url(#sky)"/>`;
    const sunx = W * (spec.sunx ?? 0.68), suny = hor - H * (spec.sunh ?? 0.12);
    if (spec.sky === 'night') {
      for (let i = 0; i < 260; i++) s += `<circle cx="${r() * W}" cy="${r() * hor * 0.9}" r="${(r() * 1.6 + 0.3) * U / 1080}" fill="#fff" opacity="${0.2 + r() * 0.7}"/>`;
      if (spec.moon !== false) s += `<circle cx="${sunx}" cy="${hor - H * 0.4}" r="${U * 0.25}" fill="url(#sunglow)"/><circle cx="${sunx}" cy="${hor - H * 0.4}" r="${U * 0.035}" fill="#f2f0e6"/>`;
    } else if (spec.sky !== 'storm' && spec.sky !== 'overcast') {
      s += `<circle cx="${sunx}" cy="${suny}" r="${U * 0.55}" fill="url(#sunglow)"/><circle cx="${sunx}" cy="${suny}" r="${U * 0.045}" fill="${p.sun}"/>`;
    }
    if (spec.sky === 'storm') s += clouds(r, W, H, H * 0.18, '#1a2027', 7, 1.6, 0.95) + clouds(r, W, H, H * 0.35, '#2a333c', 6, 1.4, 0.8);
    else if (spec.clouds !== false) s += clouds(r, W, H, H * 0.2, mix(p.hor, '#ffffff', 0.3), 3, 1.3, 0.22);
    if (spec.sky === 'storm' && spec.lightning !== false) s += bolt(r, W * (0.25 + r() * 0.5), 0, hor * 0.9, W);

    const L = spec.layers || ['mountains', 'jungle'];
    const nL = L.length;
    L.forEach((layer, i) => {
      const depth = (i + 1) / (nL + 0.5);
      const col = mix(p.haze, p.near, Math.pow(depth, 1.3));
      const base = hor + (H - hor) * (i / (nL + 0.3)) * 0.6;
      if (layer === 'mountains') s += ridge(r, W, H, hor + H * 0.02, H * 0.22, 0.5, mix(p.haze, p.near, 0.25 + depth * 0.2), 1);
      else if (layer === 'hills') s += ridge(r, W, H, base, H * 0.08, 0.6, col);
      else if (layer === 'jungle') s += canopyLine(r, W, H, base, U * 0.045 * (0.6 + depth), col, { palms: 0.08 * depth, emergent: 0.05 });
      else if (layer === 'junglenear') s += canopyLine(r, W, H, base + H * 0.06, U * 0.07, col, { palms: 0.18, emergent: 0.06 });
      else if (layer === 'river') s += water(r, W, H, base, H, p, false);
      else if (layer === 'stream') s += water(r, W, H, base, H, p, true);
      else if (layer === 'city') s += city2(r, W, H, base, col, spec.sky === 'night' || spec.sky === 'dusk' || spec.sky === 'winter');
      else if (layer === 'snow') s += snowfield(r, W, H, base, mix(p.hor, p.haze, 0.25 + depth * 0.35), mix(p.hor, '#ffffff', 0.6));
      else if (layer === 'ice') s += icesea(r, W, H, base, p);
      else if (layer === 'trench') s += trench(r, W, H, base + H * 0.05, p);
      else if (layer === 'wire') s += wire(r, W, H, base + H * 0.04, mix(col, '#000000', 0.3));
      else if (layer === 'ground') s += `<rect x="0" y="${base}" width="${W}" height="${H - base}" fill="${col}"/>`;
      if (i === 0 && spec.mist !== false) s += `<rect x="0" y="${base - H * 0.08}" width="${W}" height="${H * 0.16}" fill="url(#mistg)"/>`;
    });

    const near = p.near;
    for (const pr of spec.props || []) {
      const x = W * (pr.x ?? 0.5), y = H * (pr.y ?? 0.85), sz = U * (pr.size ?? 0.2);
      const c = pr.color || near;
      if (pr.t === 'plane') s += plane(x, y, sz / 600, pr.angle || 0, pr.color || mix(p.near, p.haze, 0.25), pr.broken, pr.fire);
      else if (pr.t === 'figure') s += figure(x, y, sz, pr.pose || 'walk', c, pr.rim === false ? null : mix(p.sun, '#ffffff', 0.3));
      else if (pr.t === 'seats') s += seats(x, y, sz, pr.color || mix(near, p.haze, 0.15), pr.angle || 0, pr.girl);
      else if (pr.t === 'birds' || pr.t === 'vultures') for (let k = 0; k < (pr.n || 5); k++) s += birdV(x + (r() - 0.5) * W * 0.3, y + (r() - 0.5) * H * 0.15, sz * (0.08 + r() * 0.06), c, 0.4 + r() * 0.8);
      else if (pr.t === 'hut') s += hut(x, y, sz, c, pr.light);
      else if (pr.t === 'boat') s += boat(x, y, sz, c);
      else if (pr.t === 'caiman') s += caiman(x, y, sz, c);
      else if (pr.t === 'bats') for (let k = 0; k < (pr.n || 7); k++) s += bat(x + (r() - 0.5) * W * 0.4, y + (r() - 0.5) * H * 0.25, sz * (0.12 + r() * 0.1), c);
      else if (pr.t === 'hospital') s += building(x, y, sz * 1.6, sz * 0.8, c, true);
      else if (pr.t === 'building') s += building(x, y, sz * 1.6, sz * 0.8, c, false);
      else if (pr.t === 'tower') s += tower(x, y, sz, c);
      else if (pr.t === 'bolt') s += bolt(r, x, 0, y, W);
      else if (pr.t === 'fire') s += `<g filter="url(#glow)"><ellipse cx="${x}" cy="${y}" rx="${sz}" ry="${sz * 0.3}" fill="#ff7a1a" opacity="0.8"/><ellipse cx="${x}" cy="${y}" rx="${sz * 0.45}" ry="${sz * 0.12}" fill="#ffe08a"/></g>`;
      else if (pr.t === 'heli') s += `<g fill="${c}" transform="translate(${x} ${y}) scale(${sz / 100})"><ellipse cx="0" cy="0" rx="30" ry="14"/><rect x="20" y="-4" width="60" height="5"/><rect x="76" y="-14" width="5" height="16"/><rect x="-60" y="-20" width="120" height="3"/><rect x="-2" y="-20" width="4" height="8"/><rect x="-22" y="14" width="40" height="3"/></g>`;
      else if (pr.t === 'soldier') s += soldier(x, y, sz, pr.pose || 'stand', c);
      else if (pr.t === 'soldiers') for (let k = 0; k < (pr.n || 4); k++) s += soldier(x + (k - ((pr.n || 4) - 1) / 2) * sz * 0.38 + (r() - 0.5) * sz * 0.1, y + (r() - 0.5) * sz * 0.04, sz * (0.9 + r() * 0.15), ['stand', 'walk', 'wave', 'stand'][(k + (pr.seed || 0)) % 4], c);
      else if (pr.t === 'tree') s += xmastree(x, y, sz, c, pr.light !== false);
      else if (pr.t === 'lantern') s += lantern(x, y, sz * 0.1);
      else if (pr.t === 'crosses') s += crosses(r, x, y, sz, pr.n || 5, c);
      else if (pr.t === 'tent') s += tent(x, y, sz, c, pr.light);
      else if (pr.t === 'bear') s += bear(x, y, sz, pr.color || mix(p.hor, '#ffffff', 0.4));
      else if (pr.t === 'ship') s += ship(x, y, sz, c, pr.kind);
      else if (pr.t === 'ball') s += `<circle cx="${x}" cy="${y - sz * 0.05}" r="${sz * 0.05}" fill="${c}"/>`;
      else if (pr.t === 'searchlight') s += `<path d="M${x} ${y} L${x - sz} ${H} L${x + sz} ${H} Z" fill="#fff8d0" opacity="0.08" filter="url(#blur8)"/>`;
    }
    if (spec.floor) s += floor(r, W, H, p);
    if (spec.rays) for (let i = 0; i < 7; i++) { const x0 = sunx + (r() - 0.5) * W * 0.2; s += `<path d="M${x0} ${-H * 0.1} L${x0 - W * 0.05 - r() * W * 0.2} ${H} L${x0 + W * 0.02 + r() * W * 0.08} ${H} Z" fill="${p.sun}" opacity="${0.04 + r() * 0.05}" filter="url(#blur8)"/>`; }
    if (spec.snow) for (let i = 0; i < 380; i++) s += `<circle cx="${r() * W}" cy="${r() * H}" r="${(0.6 + r() * 2.2) * U / 1080}" fill="#ffffff" opacity="${0.25 + r() * 0.5}"/>`;
    if (spec.sky === 'storm' || spec.rain) for (let i = 0; i < 500; i++) { const x = r() * W * 1.2, y = r() * H, l = H * (0.02 + r() * 0.04); s += `<path d="M${x} ${y} l${-l * 0.25} ${l}" stroke="#c8d4e0" stroke-width="${U / 1000}" opacity="${0.15 + r() * 0.25}"/>`; }
  }
  s += `<rect width="${W}" height="${H}" filter="url(#paper)"/><rect width="${W}" height="${H}" fill="url(#vig)"/></svg>`;
  return s;
}

module.exports = { scene };
