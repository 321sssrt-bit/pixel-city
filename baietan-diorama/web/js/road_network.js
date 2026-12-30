import { clamp, hash01, preparePath, samplePathAt } from './traffic_paths.js';

// Locked Zhujiang Tunnel portal coordinates (Huangsha north portal & Fangcun south portal)
// projected with LAT0=23.1100, LON0=113.2355, ISO_UNITS_PER_METER=0.45.
// Used as fallback only if a Zhujiang Tunnel lane does not provide explicit tunnel distances/flags.
const ZHUJIANG_PORTAL_NORTH = [13.5, -94.0];
const ZHUJIANG_PORTAL_SOUTH = [-534.0, 66.0];

function projectPointOnPath(road, target) {
  let bestDist = Infinity;
  let bestAlong = 0;
  for (let i = 1; i < road.pts.length; i++) {
    const [ax, ay] = road.pts[i - 1];
    const [bx, by] = road.pts[i];
    const ux = bx - ax;
    const uy = by - ay;
    const lenSq = ux * ux + uy * uy;
    const t = lenSq > 1e-8
      ? clamp(((target[0] - ax) * ux + (target[1] - ay) * uy) / lenSq, 0, 1)
      : 0;
    const px = ax + ux * t;
    const py = ay + uy * t;
    const d = Math.hypot(px - target[0], py - target[1]);
    if (d < bestDist) {
      bestDist = d;
      bestAlong = road.cum[i - 1] + t * (road.cum[i] - road.cum[i - 1]);
    }
  }
  return { along: bestAlong, dist: bestDist };
}

// Use path distances at the actual vertices. A single carriageway may pass
// beneath several buildings, with a visible street between the covered spans.
function resolveTunnels(road) {
  if (road.tunnelSegments?.length) {
    return road.tunnelSegments.map((seg) => {
      const a = road.cum[seg.entryIdx] ?? seg.entryDistPx;
      const b = road.cum[seg.exitIdx] ?? seg.exitDistPx;
      if (!Number.isFinite(a) || !Number.isFinite(b) || a < 0 || b <= a || b > road.length + 0.1) {
        throw new Error('Invalid tunnel portals on ' + road.id);
      }
      return { start: a, end: Math.min(b, road.length) };
    });
  }
  const legacy = resolveSingleTunnel(road);
  return legacy ? [legacy] : [];
}

function resolveSingleTunnel(road) {
  if (road.portalMarkers?.entry && road.portalMarkers?.exit) {
    const d0 = road.portalMarkers.entry.distPx;
    const d1 = road.portalMarkers.exit.distPx;
    if (Number.isFinite(d0) && Number.isFinite(d1)) {
      const a = clamp(d0, 0, road.length);
      const b = clamp(d1, 0, road.length);
      if (Math.abs(b - a) >= 8) return { start: Math.min(a, b), end: Math.max(a, b) };
    }
  }

  if (road.tunnel && Number.isFinite(road.tunnel.start) && Number.isFinite(road.tunnel.end)) {
    const a = clamp(road.tunnel.start, 0, road.length);
    const b = clamp(road.tunnel.end, 0, road.length);
    if (Math.abs(b - a) >= 8) return { start: Math.min(a, b), end: Math.max(a, b) };
  }

  if (Array.isArray(road.tunnelSpan) && road.tunnelSpan.length === 2 &&
      Number.isFinite(road.tunnelSpan[0]) && Number.isFinite(road.tunnelSpan[1])) {
    const [s0, s1] = road.tunnelSpan;
    // Interpret as fractional [0..1] if both <= 1, else arc-length distance
    const a = (s0 >= 0 && s1 <= 1 && s1 > s0) ? s0 * road.length : clamp(s0, 0, road.length);
    const b = (s0 >= 0 && s1 <= 1 && s1 > s0) ? s1 * road.length : clamp(s1, 0, road.length);
    if (Math.abs(b - a) >= 8) return { start: Math.min(a, b), end: Math.max(a, b) };
  }

  if (Array.isArray(road.tunnelPortals) && road.tunnelPortals.length >= 2) {
    const p0 = projectPointOnPath(road, road.tunnelPortals[0]);
    const p1 = projectPointOnPath(road, road.tunnelPortals[1]);
    if (Math.abs(p1.along - p0.along) >= 8) {
      return { start: Math.min(p0.along, p1.along), end: Math.max(p0.along, p1.along) };
    }
  }

  if (Array.isArray(road.undergroundFlags) && road.undergroundFlags.length === road.pts.length) {
    let first = -1, last = -1;
    for (let i = 0; i < road.undergroundFlags.length; i++) {
      if (road.undergroundFlags[i]) {
        if (first < 0) first = i;
        last = i;
      }
    }
    if (first >= 0 && last > first) {
      return { start: road.cum[first], end: road.cum[last] };
    }
  }

  // Per-vertex negative elevation marks submerged tunnel segments
  let negFirst = -1, negLast = -1;
  for (let i = 0; i < road.elevs.length; i++) {
    if (road.elevs[i] < -0.5) {
      if (negFirst < 0) negFirst = i;
      negLast = i;
    }
  }
  if (negFirst >= 0 && negLast > negFirst) {
    return { start: road.cum[negFirst], end: road.cum[negLast] };
  }

  // Fallback for named Zhujiang Tunnel lanes
  const idLower = `${road.id} ${road.roadId}`.toLowerCase();
  if (road.isTunnel || idLower.includes('tunnel') || idLower.includes('suidao')) {
    const pn = projectPointOnPath(road, ZHUJIANG_PORTAL_NORTH);
    const ps = projectPointOnPath(road, ZHUJIANG_PORTAL_SOUTH);
    if (pn.dist < 140 && ps.dist < 140 && Math.abs(pn.along - ps.along) >= 24) {
      return { start: Math.min(pn.along, ps.along), end: Math.max(pn.along, ps.along) };
    }
    // If lane itself is already trimmed closely around portals, leave 12% approach at each end
    return { start: road.length * 0.14, end: road.length * 0.86 };
  }

  return null;
}

function resolveBridge(road) {
  if (road.isBridge) {
    // Detect elevated span if elevPx rises and falls, otherwise entire lane
    let first = -1, last = -1;
    for (let i = 0; i < road.elevs.length; i++) {
      if (road.elevs[i] > 1.0) {
        if (first < 0) first = i;
        last = i;
      }
    }
    if (first >= 0 && last > first) {
      return { start: road.cum[first], end: road.cum[last] };
    }
    return { start: 0, end: road.length };
  }
  // Check if an arterial contains an elevated bridge section (e.g., Renmin Bridge / viaduct)
  let first = -1, last = -1;
  for (let i = 0; i < road.elevs.length; i++) {
    if (road.elevs[i] > 3.5) {
      if (first < 0) first = i;
      last = i;
    }
  }
  if (first >= 0 && last > first && road.cum[last] - road.cum[first] >= 24) {
    return { start: road.cum[first], end: road.cum[last] };
  }
  return null;
}

function underground(road, d, margin = 0) {
  return road.tunnels.some((t) => d >= t.start - margin && d <= t.end + margin);
}

function isNorthSouthCorridor(road) {
  const a = road.pts[0];
  const b = road.pts[road.pts.length - 1];
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  // In 2:1 iso where North = (+X, -Y) and East = (+X, +Y):
  //   north_comp ~ (dx - 2*dy), east_comp ~ (dx + 2*dy)
  const northComp = Math.abs(dx - 2 * dy);
  const eastComp = Math.abs(dx + 2 * dy);
  return northComp >= eastComp;
}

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
      if (u < -0.05 || u > 1.05 || v < -0.05 || v > 1.05) continue;
      const da = a.cum[i - 1] + clamp(u, 0, 1) * (a.cum[i] - a.cum[i - 1]);
      const db = b.cum[j - 1] + clamp(v, 0, 1) * (b.cum[j] - b.cum[j - 1]);
      // Skip grade-separated crossings (elevated viaduct/bridge over surface street)
      const ea = samplePathAt(a, da).elev;
      const eb = samplePathAt(b, db).elev;
      if (Math.abs(ea - eb) > 3.5) continue;
      return [da, db];
    }
  }
  return null;
}

function addStop(road, signal, at) {
  const stop = road.stops.find((s) => s.signal === signal);
  if (stop) {
    stop.line = Math.min(stop.line, at - 4);
    stop.clear = Math.max(stop.clear, at + 4);
  } else {
    road.stops.push({ signal, line: at - 4, clear: at + 4 });
  }
}

function junctions(roads) {
  const signals = new Map();
  const nsRoads = roads.filter((r) => r.ns);
  const ewRoads = roads.filter((r) => !r.ns);
  for (const ns of nsRoads) {
    for (const ew of ewRoads) {
      if (ns.roadId === ew.roadId) continue;
      const hit = findCrossing(ns, ew);
      if (!hit) continue;
      const [a, b] = hit;
      // Never put surface signals on bridge decks or inside tunnel segments!
      if (ns.bridge && a > ns.bridge.start - 8 && a < ns.bridge.end + 8) continue;
      if (ew.bridge && b > ew.bridge.start - 8 && b < ew.bridge.end + 8) continue;
      if (underground(ns, a, 12) || underground(ew, b, 12)) continue;
      const key = `${ns.roadId}/${ew.roadId}`;
      if (!signals.has(key)) {
        const seed = 907 * (signals.size + 1);
        signals.set(key, { id: key, seed, period: 58 + Math.floor(hash01(seed) * 20) });
      }
      const signal = signals.get(key);
      addStop(ns, signal, a);
      addStop(ew, signal, b);
    }
  }
  for (const road of roads) {
    road.entry = Math.max(0, ...road.stops.filter((s) => s.line <= 8).map((s) => s.clear + 4));
    road.stops = road.stops.filter((s) => s.line > 8).sort((a, b) => a.line - b.line);
  }
  return [...signals.values()];
}

function accessPoints(road) {
  const entries = [road.entry];
  for (const stop of road.stops) {
    const at = stop.clear + 4;
    if (at > entries.at(-1) + 34 && at < road.length - 34) entries.push(at);
  }
  if (road.bridge) {
    for (const x of [road.bridge.start - 10, road.bridge.end + 10]) {
      if (x > road.entry && x < road.length - 20 && entries.every((d) => Math.abs(d - x) > 34)) {
        entries.push(x);
      }
    }
  }
  for (const tunnel of road.tunnels) {
    // Keep each covered section in one link. Never spawn inside it.
    for (const x of [tunnel.start - 16, tunnel.end + 16]) {
      if (x > road.entry && x < road.length - 20 && entries.every((d) => Math.abs(d - x) > 34)) {
        entries.push(x);
      }
    }
  }
  entries.push(road.length);
  entries.sort((a, b) => a - b);

  const cuts = [];
  for (let i = 1; i < entries.length; i++) {
    const from = entries[i - 1];
    const to = entries[i];
    const len = to - from;
    if (len < 6) continue;
    const onBridge = road.bridge && from < road.bridge.end && to > road.bridge.start;
    const inTunnel = road.tunnels.some((t) => from < t.end && to > t.start);
    const steps = (onBridge || inTunnel) ? 1 : Math.ceil(len / 150);
    for (let j = 0; j < steps; j++) {
      const x = from + (j * len) / steps;
      if (!underground(road, x, 10)) cuts.push(x);
    }
  }
  if (cuts.length === 0) cuts.push(0);

  return cuts.map((x, i) => {
    const end = cuts[i + 1] ?? road.length;
    const mid = samplePathAt(road, (x + end) * 0.5);
    const onBridge = !!(road.bridge && x < road.bridge.end && end > road.bridge.start);
    const hasTunnel = road.tunnels.some((t) => x < t.end && end > t.start);
    // Morning commute tide: Fangcun (SW) -> Huangsha / Old Town / East (NE/E).
    // In 2:1 iso, North-East is (+tx, -ty), so (tx - 2*ty) > 0 is Fangcun->Huangsha inbound!
    const northFlow = mid.tx - 2.0 * mid.ty;
    const inbound = clamp(northFlow * 0.85, -1, 1);
    const weight = (end - x) * road.densityWeight * (onBridge || hasTunnel ? 1.28 : 1.0);
    return { x, end, inbound, weight, onBridge, hasTunnel };
  });
}

export function buildRoadNetwork(lanes) {
  const roads = lanes.map((lane) => {
    const road = {
      ...lane,
      ns: isNorthSouthCorridor(lane),
      parts: [lane.id],
      bridge: resolveBridge(lane),
      tunnels: resolveTunnels(lane),
      stops: [],
    };
    // Ensure tunnel segments never trigger water reflections directly from tunnel deck
    if (road.tunnels.length) {
      road.reflectInWater = false;
    }
    return road;
  });

  const signals = junctions(roads);
  let totalWeight = 0;
  for (const [i, road] of roads.entries()) {
    road.seed = 1879 + i * 8731;
    road.gates = accessPoints(road);
    for (const g of road.gates) totalWeight += g.weight;
  }
  const safeTotal = Math.max(totalWeight, 1);
  for (const r of roads) {
    for (const g of r.gates) g.weight /= safeTotal;
  }
  return { roads, signals };
}
