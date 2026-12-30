import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { TrafficSystem, TRAFFIC_FLOATS_PER_VERT, evalAstronomical72h } from '../web/js/traffic.js';
import { samplePathAt } from '../web/js/traffic_paths.js';
import { walkerPoint } from '../web/js/pedestrians.js';

const load = (name) => JSON.parse(readFileSync(new URL('../data/' + name + '.json', import.meta.url)));
const { landmarks } = load('landmarks_manifest');
const { groundBuildings, fabricBuildingCount } = load('fabric_manifest');
const network = load('traffic_network');

function makeCity() {
  const city = new TrafficSystem();
  city.loadFromJson(network);
  return city;
}

// A street crosses several blocks. Use a local list of convex ground polygons
// for each 32 px cell, padded for half a bus plus headlights and brake lights.
const cells = new Map();
const key = (x, y) => Math.floor(x / 32) + Math.floor(y / 32) * 1024;
const nearby = (x, y) => cells.get(key(x, y)) ?? [];
const foundations = landmarks.flatMap((h) =>
  (h.groundFootprints || []).map((points) => ({ id: h.id, points })));
for (const { id, cx, cy, du, dv } of groundBuildings) {
  const points = [[-du, -dv], [du, -dv], [du, dv], [-du, dv]]
    .map(([u, v]) => [cx + u - v, cy + (u + v) / 2]);
  foundations.push({ id, points });
}
for (const b of foundations) {
  const xs = b.points.map(([x]) => x), ys = b.points.map(([, y]) => y);
  b.left = Math.min(...xs);
  b.right = Math.max(...xs);
  b.top = Math.min(...ys);
  b.bottom = Math.max(...ys);
  for (let y = Math.floor((b.top - 8) / 32); y <= Math.floor((b.bottom + 8) / 32); y++) {
    for (let x = Math.floor((b.left - 8) / 32); x <= Math.floor((b.right + 8) / 32); x++) {
      const k = key(x * 32, y * 32);
      if (!cells.has(k)) cells.set(k, []);
      cells.get(k).push(b);
    }
  }
}

// All footprints and rendered quads are convex. Test complete edges, including
// the case where a turn clips a corner without any vertex landing inside it.
function separated(a, b) {
  for (let i = 0; i < a.length; i++) {
    const [x, y] = a[i], [u, v] = a[(i + 1) % a.length];
    const nx = y - v, ny = u - x;
    const project = ([px, py]) => nx * px + ny * py;
    const p = a.map(project), q = b.map(project);
    if (Math.max(...p) <= Math.min(...q) || Math.max(...q) <= Math.min(...p)) return true;
  }
  return false;
}

function checkClear(path, d, quad, self = null) {
  const [[x, y], [x1, y1], [x2, y2], [x3, y3]] = quad;
  // Buildings can span several cells. Only actors fit within the 8 px padding.
  const candidates = self === null ? nearby((x + x2) / 2, (y + y2) / 2) : foundations;
  for (const b of candidates) {
    if (b.id === self) continue;
    if (Math.max(x, x1, x2, x3) <= b.left || Math.min(x, x1, x2, x3) >= b.right ||
        Math.max(y, y1, y2, y3) <= b.top || Math.min(y, y1, y2, y3) >= b.bottom) continue;
    if (!separated(b.points, quad) && !separated(quad, b.points)) {
      assert.fail(path.id + ' enters ' + b.id + ' at ' + d.toFixed(1) + ' px');
    }
  }
}

test('registered plinths and fitted background buildings occupy distinct ground parcels', () => {
  assert.equal(groundBuildings.length, fabricBuildingCount);
  assert.equal(landmarks.filter((h) => h.groundFootprints?.length).length, 19);
  for (const b of foundations) checkClear({ id: b.id }, 0, b.points, b.id);
});

test('both edges of every pedestrian group keep their feet off building steps', () => {
  const city = makeCity();
  assert.equal(city.pedestrianPaths.length, 12);
  for (const path of city.pedestrianPaths) {
    const spread = Math.max(...city.groups.filter((g) => g.path === path)
      .flatMap((g) => g.people.map((p) => Math.abs(p.lateral))));
    assert.ok(spread > 0);
    for (let d = 0; d <= path.length; d += 0.25) {
      for (const lateral of [-spread, 0, spread]) {
        const pt = walkerPoint(path, d, { lateral, along: 0 });
        const x = Math.round(pt.x), y = Math.round(pt.groundY);
        if (!path.isBridge) assert.ok(Math.abs(pt.groundY + 1 - pt.sortY) < 1e-6);
        checkClear(path, d, [[x - 2, y - 1], [x + 2, y - 1], [x + 2, y + 1], [x - 2, y + 1]]);
      }
    }
  }
});

test('a braking bus, its roof, lamps, shadow and full night trails stay off all ground parcels', () => {
  const city = makeCity();
  const bus = { type: 'bus', len: 8.6, wid: 3.1, body: [1, 1, 1], roof: [1, 1, 1] };
  const night = evalAstronomical72h(21.2);
  assert.equal(city.flow.roads.length, 28);
  city.flow.sample = () => 1;
  city.groups = [];
  for (const road of city.flow.roads) {
    const onDeck = road.roadId === 'renmin_bridge';
    for (let d = 0; d <= road.length; d += 0.5) {
      road.cars = [{ style: bus, d, prev: d, entry: 0, exit: road.length,
        tail: Math.max(0, d - 54), gate: 0, v: 1.5, braking: true }];
      const { sceneVerts: v } = city.buildFrameBatches(42, night, { timelapseTrails: true });
      if (road.tunnels.some((t) => d >= t.start && d <= t.end)) assert.equal(v.length, 0);
      const stride = TRAFFIC_FLOATS_PER_VERT;
      for (let i = 0; i < v.length; i += 6 * stride) {
        assert.equal(v[i + 8], Number(onDeck));
        if (road.bridge) continue;
        const at = (index) => [v[i + index * stride], v[i + index * stride + 1]];
        checkClear(road, d, [at(0), at(1), at(2), at(5)]);
      }
      if (v.length) {
        const head = samplePathAt(road, d);
        const bodyHeights = [];
        // The body is sorted among the segments on downhill stretches.
        for (let i = 7; i < v.length; i += stride * 6) bodyHeights.push(v[i]);
        assert.ok(bodyHeights.some((y) => Math.abs(y - head.groundY) < 1e-3));
      }
    }
    road.cars = [];
  }
});
