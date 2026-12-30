import { clamp, hash01, preparePath, samplePathAt } from './traffic_paths.js';

// Only contiguous roads are joined. In particular, the two disconnected sections
// of Yuejiang West Road must never send a car across the intervening water.
const CONNECTIONS = [
  ['guangzhou_ave_mid', 'gz_bridge', 'yizhou_rd'],
  ['liede_ave', 'liede_bridge', 'liede_south_approach'],
  ['tiyu_west_rd', 'huaxia_rd'],
  ['tiyu_east_rd', 'xiancun_rd'],
];

// Portal eastings (metres from the map meridian) of through roads in the
// cached OSM ways. The surface-only terrain omits these links, but the lane
// extractor joins the ends. Preserve travel distance below the plazas.
const TUNNELS = {
  linjiang_ave: [[-412, 353]], // 新中轴隧道
  huacheng_ave: [[-180, 157]], // CBD 隧道
  jinsui_rd: [[-148, 140]],    // 金穗路隧道
  yuejiang_west_rd: [[-131, 116], [1414, 1736]], // 广州塔、琶醍两段
};

// X + 2Y removes the north-south component of the 2:1 projection. Project
// both portals onto each directed lane independently, including split roads.
function tunnelOn(road) {
  const spans = TUNNELS[road.roadId];
  if (!spans) return null;
  const east = road.pts.map(([x, y]) => (x + 2 * y) / (2 * .225));
  function distanceAt(m) {
    for (let i = 1; i < east.length; i++) {
      const dx = east[i] - east[i - 1];
      if (!dx) continue;
      const t = (m - east[i - 1]) / dx;
      if (t >= 0 && t <= 1) return road.cum[i - 1] + t * (road.cum[i] - road.cum[i - 1]);
    }
    return null;
  }
  for (const [west, eastEnd] of spans) {
    const a = distanceAt(west), b = distanceAt(eastEnd);
    if (a !== null && b !== null) return { start: Math.min(a, b), end: Math.max(a, b) };
  }
  return null;
}

function underground(road, d, margin = 0) {
  const t = road.tunnel;
  return t && d >= t.start - margin && d <= t.end + margin;
}

function connect(parts, id) {
  const points = [], elevPx = [], sortYPerVertex = [];
  let start, end;
  for (const p of parts) {
    // The south approach overlaps the Liede deck. Trim the overlap rather than
    // making northbound traffic drive backwards onto the ramp.
    const south = p.roadId === 'liede_south_approach' || p.roadId === 'yizhou_rd';
    // The second point northbound is less than one pixel from the raised
    // deck. Use the next ground point for a continuous, drivable grade.
    const trim = south && parts.length > 1
      ? (p.roadId === 'liede_south_approach' && p.dir < 0 ? 2 : 1) : 0;
    if (p.isBridge) start = points.length;
    for (let i = p.dir > 0 ? trim : 0; i < p.pts.length - (p.dir < 0 ? trim : 0); i++) {
      points.push(p.pts[i]);
      elevPx.push(p.elevs[i]);
      sortYPerVertex.push(p.sortYs[i]);
    }
    if (p.isBridge) end = points.length - 1;
  }
  const main = parts.find(p => p.roadId === id) || parts[0];
  const road = preparePath({
    ...main, id: main.id, roadId: id, nameZh: main.name, class: main.roadClass,
    points, elevPx, sortYPerVertex,
  });
  road.ns = parts.length > 1 || id.startsWith('zhujiang_');
  road.parts = parts.map(p => p.id);
  road.bridge = start === undefined ? null : { start: road.cum[start], end: road.cum[end] };
  road.tunnel = tunnelOn(road);
  road.stops = [];
  return road;
}

function corridors(lanes) {
  const available = new Set(lanes);
  const roads = [];
  for (const chain of CONNECTIONS) {
    for (const dir of [1, -1]) {
      const parts = chain.map(id => lanes.find(p => p.roadId === id && p.dir === dir));
      if (parts.some(p => !p)) continue;
      parts.forEach(p => available.delete(p));
      roads.push(connect(dir > 0 ? parts : parts.reverse(), chain[0]));
    }
  }
  for (const lane of available) roads.push(connect([lane], lane.roadId));
  return roads;
}

// Locate the stop bars on *both* carriageways from the projected OSM polylines.
// Opposing directions share one controller. Elevated decks have no lights.
function findCrossing(a, b) {
  for (let i = 1; i < a.pts.length; i++) {
    const [ax, ay] = a.pts[i - 1], [bx, by] = a.pts[i];
    const ux = bx - ax, uy = by - ay;
    for (let j = 1; j < b.pts.length; j++) {
      const [cx, cy] = b.pts[j - 1], [dx, dy] = b.pts[j];
      const vx = dx - cx, vy = dy - cy;
      const det = ux * vy - vx * uy;
      if (Math.abs(det) < 1e-6) continue;
      const u = ((cx - ax) * vy - (cy - ay) * vx) / det;
      const v = ((cx - ax) * uy - (cy - ay) * ux) / det;
      // Some polylines stop just shy of the junction. Extend only the first
      // and last tangent to find its controller, never the drivable geometry.
      const da = a.cum[i - 1] + u * (a.cum[i] - a.cum[i - 1]);
      const db = b.cum[j - 1] + v * (b.cum[j] - b.cum[j - 1]);
      if ((u < 0 && i > 1) || (u > 1 && i < a.pts.length - 1) ||
          (v < 0 && j > 1) || (v > 1 && j < b.pts.length - 1)) continue;
      if (da < -16 || da > a.length + 16 || db < -16 || db > b.length + 16) continue;
      return [clamp(da, 0, a.length), clamp(db, 0, b.length)];
    }
  }
  return null;
}

function addStop(road, signal, at) {
  const stop = road.stops.find(s => s.signal === signal);
  if (stop) {
    stop.line = Math.min(stop.line, at - 4);
    stop.clear = Math.max(stop.clear, at + 4);
  } else {
    road.stops.push({ signal, line: at - 4, clear: at + 4 });
  }
}

function junctions(roads) {
  const signals = new Map();
  for (const ns of roads.filter(r => r.ns)) {
    for (const ew of roads.filter(r => !r.ns)) {
      const hit = findCrossing(ns, ew);
      if (!hit) continue;
      const [a, b] = hit;
      // Yuejiang West goes under the south ramps. Do not signal a crossing
      // there, or count both the deck and its overlapping approach.
      if (ns.bridge && a > ns.bridge.start - 7 && a < ns.bridge.end + 7) continue;
      if (underground(ew, b, 6) || underground(ns, a, 6)) continue;
      const key = ns.roadId + '/' + ew.roadId;
      if (!signals.has(key)) {
        const seed = 907 * (signals.size + 1);
        signals.set(key, { id: key, seed, period: 62 + Math.floor(hash01(seed) * 18) });
      }
      const signal = signals.get(key);
      addStop(ns, signal, a);
      addStop(ew, signal, b);
    }
  }
  for (const road of roads) {
    road.entry = Math.max(0, ...road.stops.filter(s => s.line <= 6).map(s => s.clear + 4));
    road.stops = road.stops.filter(s => s.line > 6).sort((a, b) => a.line - b.line);
  }
  return [...signals.values()];
}

// Entry/exit points model traffic joining from the edge of the map, crossing
// streets and the smaller side streets omitted from the arterial centre lines.
function accessPoints(road) {
  const entries = [road.entry];
  for (const stop of road.stops) {
    const at = road.bridge && Math.abs(stop.clear - road.bridge.start) < 14
      ? stop.line - 11 : stop.clear + 4;
    if (at > entries.at(-1) + 34 && at < road.length - 34) entries.push(at);
  }
  if (road.bridge) {
    for (const x of [road.bridge.start - 10, road.bridge.end + 10]) {
      if (entries.every(d => Math.abs(d - x) > 36)) entries.push(x);
    }
  }
  entries.push(road.length);
  // Side-street access is only possible above ground. Keep each covered
  // section in one link, even if it is longer than the normal gate spacing.
  if (road.tunnel) {
    for (const x of [road.tunnel.start - 14, road.tunnel.end + 14]) {
      if (x > road.entry && x < road.length && entries.every(d => Math.abs(d - x) > 36)) entries.push(x);
    }
  }
  entries.sort((a, b) => a - b);
  const cuts = [];
  for (let i = 1; i < entries.length; i++) {
    const from = entries[i - 1], len = entries[i] - from;
    const onBridge = road.bridge && from < road.bridge.end && entries[i] > road.bridge.start;
    const steps = onBridge ? 1 : Math.ceil(len / 144);
    for (let j = 0; j < steps; j++) {
      const x = from + j * len / steps;
      if (!underground(road, x, 8)) cuts.push(x);
    }
  }
  return cuts.map((x, i) => {
    const end = cuts[i + 1] ?? road.length;
    const mid = samplePathAt(road, (x + end) / 2);
    const onBridge = road.bridge && x < road.bridge.end && end > road.bridge.start;
    // Positive means travelling toward the office/retail core.
    const axis = road.ns ? (2 * mid.groundY - mid.x) + 125 : (2 * mid.groundY + mid.x);
    const inbound = clamp(-road.dir * axis / 110, -1, 1);
    const weight = (end - x) * road.densityWeight * (onBridge ? 1.32 : 1.0);
    return { x, end, inbound, weight, onBridge: !!onBridge };
  });
}

export function buildRoadNetwork(lanes) {
  const roads = corridors(lanes);
  const signals = junctions(roads);
  let weight = 0;
  for (const [i, road] of roads.entries()) {
    road.seed = 1879 + i * 8731;
    road.gates = accessPoints(road);
    for (const g of road.gates) weight += g.weight;
  }
  for (const r of roads) for (const g of r.gates) g.weight /= weight;
  return { roads, signals };
}
