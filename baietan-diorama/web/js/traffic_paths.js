// Ground-plane distances measure travel. Elevation and painter's depth remain
// separate so vehicles can drive onto elevated decks or duck beneath tunnels cleanly.
export function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

export function smoothstep(e0, e1, x) {
  const t = clamp((x - e0) / (e1 - e0), 0, 1);
  return t * t * (3 - 2 * t);
}

export function lerp(a, b, t) {
  return a + (b - a) * t;
}

// Stateless deterministic variation for reproducible simulation across seeks.
export function hash01(n) {
  let x = Math.imul(n ^ (n >>> 16), 0x7feb352d);
  x = Math.imul(x ^ (x >>> 15), 0x846ca68b);
  return ((x ^ (x >>> 16)) >>> 0) / 4294967296;
}

export function preparePath(raw) {
  const rawPts = raw.points || [];
  if (rawPts.length < 2) return null;
  const pts = [];
  const elevs = [];
  const sortYs = [];
  const rawElev = Array.isArray(raw.elevPx) ? raw.elevPx : null;
  const constElev = typeof raw.elevPx === 'number'
    ? raw.elevPx
    : (typeof raw.deckElevationPx === 'number' ? raw.deckElevationPx : 0);
  const rawSort = Array.isArray(raw.sortYPerVertex)
    ? raw.sortYPerVertex
    : (Array.isArray(raw.sortY) ? raw.sortY : null);
  const constSortOverride = typeof raw.sortY === 'number' ? raw.sortY : null;
  const constSortBias = typeof raw.sortBias === 'number'
    ? raw.sortBias
    : (raw.isBridge ? 2.5 : 0);

  for (let i = 0; i < rawPts.length; i++) {
    const p = rawPts[i];
    const x = Array.isArray(p) ? p[0] : p.x;
    const y = Array.isArray(p) ? p[1] : p.y;
    if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
    // Skip duplicate consecutive points so zero-length segments never enter the path.
    if (pts.length > 0 && pts[pts.length - 1][0] === x && pts[pts.length - 1][1] === y) continue;
    const el = rawElev ? (rawElev[i] ?? constElev) : (p.elevPx ?? constElev);
    const sy = rawSort
      ? (rawSort[i] ?? (constSortOverride ?? (y + constSortBias)))
      : (constSortOverride ?? (y + constSortBias));
    pts.push([x, y]);
    elevs.push(el);
    sortYs.push(sy);
  }
  if (pts.length < 2) return null;

  const cum = [0];
  let total = 0;
  for (let i = 1; i < pts.length; i++) {
    const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    total += d;
    cum.push(total);
  }
  if (total < 4) return null;

  return {
    id: raw.id || 'path',
    roadId: raw.roadId || raw.id || 'path',
    dir: raw.dir ?? 1,
    zone: raw.zone || '',
    name: raw.nameZh || raw.name || '',
    roadClass: raw.class || raw.kind || 'avenue',
    isBridge: !!raw.isBridge,
    isTunnel: !!(raw.isTunnel || raw.hasTunnel),
    tunnel: raw.tunnel || null,
    tunnelSegments: Array.isArray(raw.tunnelSegments) ? raw.tunnelSegments : null,
    tunnelSpan: raw.tunnelSpan || null,
    tunnelPortals: raw.tunnelPortals || null,
    portalMarkers: raw.portalMarkers || null,
    undergroundFlags: Array.isArray(raw.inTunnelPerVertex)
      ? raw.inTunnelPerVertex
      : (Array.isArray(raw.underground) ? raw.underground : null),
    closed: !!raw.closed,
    speedScale: typeof raw.speedScale === 'number' ? raw.speedScale : 1.0,
    densityWeight: typeof raw.densityWeight === 'number' ? raw.densityWeight : 1.0,
    reflectInWater: raw.reflectInWater === true || (!!raw.isBridge && raw.reflectInWater !== false),
    pts,
    elevs,
    sortYs,
    cum,
    length: total,
  };
}

export function samplePathAt(path, dist) {
  const len = path.length;
  const d = path.closed ? ((dist % len) + len) % len : clamp(dist, 0, len);

  let lo = 0;
  let hi = path.cum.length - 2;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (path.cum[mid + 1] < d) lo = mid + 1;
    else hi = mid;
  }
  const segStart = path.cum[lo];
  const segLen = Math.max(0.0001, path.cum[lo + 1] - segStart);
  const t = clamp((d - segStart) / segLen, 0, 1);

  const a = path.pts[lo];
  const b = path.pts[lo + 1];
  const x = a[0] + (b[0] - a[0]) * t;
  const y = a[1] + (b[1] - a[1]) * t;
  const elev = path.elevs[lo] + (path.elevs[lo + 1] - path.elevs[lo]) * t;
  const sortY = path.sortYs[lo] + (path.sortYs[lo + 1] - path.sortYs[lo]) * t;
  const dx = b[0] - a[0];
  const dy = (b[1] - path.elevs[lo + 1]) - (a[1] - path.elevs[lo]);
  const inv = 1 / (Math.hypot(dx, dy) || 1);
  return {
    x,
    y: y - elev,
    groundY: y,
    elev,
    sortY,
    tx: dx * inv,
    ty: dy * inv,
  };
}
