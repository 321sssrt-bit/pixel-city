import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { TrafficSystem, evalAstronomical72h, TRAFFIC_FLOATS_PER_VERT } from '../web/js/traffic.js';
import { RoadTraffic } from '../web/js/traffic_flow.js';
import { preparePath, samplePathAt } from '../web/js/traffic_paths.js';
import { footfall, groupMotion, walkerPoint } from '../web/js/pedestrians.js';
import { loadWorldData } from '../web/js/world_data.js';
import { DioramaRenderer } from '../web/js/renderer.js';

const network = JSON.parse(readFileSync(new URL('../data/traffic_network.json', import.meta.url)));
const lanes = network.roadLanes.map(preparePath);

function city() {
  const t = new TrafficSystem();
  t.loadFromJson(network);
  return t;
}

function render(t, h) {
  const batches = t.buildFrameBatches(h * 2.05, evalAstronomical72h(h), { timelapseTrails: true });
  const { items, sceneVerts, mirrorVerts } = batches;
  let offset = 0, depth = -Infinity;
  for (const item of items) {
    assert.equal(item.offsetVerts, offset);
    assert.ok(item.sortY >= depth);
    depth = item.sortY;
    offset += item.countVerts;
  }
  assert.equal(sceneVerts.length, offset * TRAFFIC_FLOATS_PER_VERT);
  assert.ok(sceneVerts.every(Number.isFinite));
  assert.ok(!mirrorVerts || mirrorVerts.every(Number.isFinite));
  return { ...t.stats, vehicles: t.activeVehicleCount, people: t.activePedestrianCount, reflections: !!mirrorVerts };
}

test('approaches join both bridge decks, leaving the water gap on Yuejiang West open', () => {
  const { roads, signals } = new RoadTraffic(lanes);
  assert.deepEqual(roads.flatMap(r => r.parts).sort(), lanes.map(p => p.id).sort());
  assert.equal(roads.filter(r => r.bridge).length, 4);
  assert.equal(roads.filter(r => r.id.startsWith('yuejiang_west')).length, 4);
  assert.equal(signals.length, 19);
  for (const r of roads.filter(r => r.bridge)) {
    const { start, end } = r.bridge;
    assert.ok(start > 0 && end < r.length);
    assert.ok(r.gates.every(g => g.x < start || g.x > end));
    assert.ok(r.stops.every(s => s.line < start || s.line > end));
    assert.equal(samplePathAt(r, 0).elev, 0);
    const deck = lanes.find(l => l.isBridge && r.parts.includes(l.id));
    assert.ok(Math.abs(end - start - deck.length) < 1e-8);
    for (const d of deck.cum) {
      const original = samplePathAt(deck, d);
      const joined = samplePathAt(r, start + d);
      assert.ok(original.elev > 0 && Math.abs(joined.elev - original.elev) < 1e-8);
      assert.ok(Math.hypot(original.x - joined.x, original.y - joined.y) < 1e-8);
    }
    assert.equal(samplePathAt(r, r.length).elev, 0);
    for (let i = 1; i < r.pts.length; i++) {
      assert.ok(Math.abs(r.elevs[i] - r.elevs[i - 1]) < r.cum[i] - r.cum[i - 1]);
    }
  }
});

test('tunnel traffic travels through without surface signals, emission or light trails across a plaza', () => {
  const t = city();
  const roads = t.flow.roads.filter(r => r.tunnel);
  assert.equal(roads.length, 10);
  assert.equal(roads.filter(r => r.roadId === 'linjiang_ave').length, 2);
  // Isolate one long, braking bus with a long exposure. This checks actual
  // render buffers, including the separate water pass and both directions.
  t.flow.sample = () => 1;
  t.groups = [];
  const style = { type: 'bus', len: 7, wid: 2.7, body: [1, 1, 1], roof: [1, 1, 1] };
  for (const r of roads) {
    const { start, end } = r.tunnel;
    assert.ok(r.gates.some(g => g.x < start && g.end > end), r.id);
    assert.ok(r.stops.every(s => s.clear < start || s.line > end), r.id);
    const east = p => r.dir * (p.x + 2 * p.y);
    const entry = east(samplePathAt(r, start)), exit = east(samplePathAt(r, end));
    for (const hour of [12, 21]) {
      for (const d of [start - 14, start, (start + end) / 2, end, end + 7, end + 16]) {
        r.cars = [{ style, d, prev: d, entry: 0, exit: r.length, tail: d - 48, gate: 0, v: 1, braking: true }];
        const { sceneVerts, mirrorVerts } = t.buildFrameBatches(hour * 2.05, evalAstronomical72h(hour),
          { timelapseTrails: true });
        assert.equal(t.activeVehicleCount, 1);
        if (d >= start && d <= end) {
          assert.equal(t.stats.underground, 1);
          assert.equal(sceneVerts.length, 0);
          assert.equal(mirrorVerts, null);
        } else {
          assert.ok(sceneVerts.length > 0);
          if (r.reflectInWater && hour === 21 && d === end + 16) assert.ok(mirrorVerts?.length);
          for (let i = 0; i < sceneVerts.length; i += TRAFFIC_FLOATS_PER_VERT) {
            const u = east({ x: sceneVerts[i], y: sceneVerts[i + 1] });
            assert.ok(d < start ? u < entry : u > exit, r.id);
          }
        }
      }
    }
    r.cars = [];
  }
});

test('the full width of each walk stays clear of surface traffic, including the Tianhe forecourts', () => {
  const { flow, groups, pedestrianPaths } = city();
  // Include the outside member of each group, even at an open path end.
  const walks = pedestrianPaths.map(p => {
    const width = Math.max(...groups.filter(g => g.path === p).flatMap(g => g.people.map(m => Math.abs(m.lateral))));
    const points = [];
    for (let d = 0; d <= Math.ceil(p.length); d++) points.push(samplePathAt(p, d));
    return { id: p.id, points, width };
  });
  for (const r of flow.roads) {
    for (let d = 0; d <= Math.ceil(r.length); d++) {
      if (r.tunnel && d >= r.tunnel.start && d <= r.tunnel.end) continue;
      const car = samplePathAt(r, d);
      for (const w of walks) {
        const radius = w.width + 4;
        for (const p of w.points) {
          const dx = car.x - p.x, dy = car.y - p.y;
          if (Math.abs(dx) >= radius || dx * dx + dy * dy >= radius * radius) continue;
          // The riverside path continues below the elevated Liede deck.
          assert.ok(car.elev > 5 && car.sortY > p.sortY + 5, w.id + ' / ' + r.id);
        }
      }
    }
  }
});

test('peak crowds leave room on the Linjiang and Tianhe plazas through all three days', () => {
  const { groups } = city();
  let south = 0, shops = 0;
  for (let frame = 0; frame < 900; frame++) {
    const h = 6 + frame * .08, foot = footfall(h);
    let byMuseum = 0, byMall = 0;
    for (const g of groups) {
      const m = groupMotion(g, h * 2.05, foot);
      if (!m || m.alpha < .045) continue;
      for (const member of g.people) {
        const { x, y } = walkerPoint(g.path, m.d, member);
        if (x >= -235 && x <= -151 && y >= 75 && y <= 127) byMuseum++;
        if (x >= 170 && x <= 318 && y >= -163 && y <= -83) byMall++;
      }
    }
    south = Math.max(south, byMuseum);
    shops = Math.max(shops, byMall);
  }
  assert.ok(south >= 10 && south <= 36);
  assert.ok(shops >= 30 && shops <= 65);
});

test('three-day film has a sharper inbound rush, sustained outbound rush and quiet nights', () => {
  const t = city();
  for (const day of [0, 24, 48]) {
    const am = render(t, day + 8.5);
    const noon = render(t, day + 12.5);
    const pm = render(t, day + 18.5);
    const lateRush = render(t, day + 19.5);
    const evening = render(t, day + 21);
    const night = render(t, day + 27);
    assert.ok(am.vehicles >= 650 && am.vehicles <= 750);
    assert.ok(pm.vehicles >= 520 && pm.vehicles <= 600);
    assert.ok(lateRush.vehicles > 400);
    assert.ok(noon.vehicles >= 230 && noon.vehicles <= 270);
    assert.ok(evening.vehicles >= 280 && evening.vehicles <= 320);
    assert.ok(night.vehicles >= 35 && night.vehicles <= 65);
    assert.ok(am.inbound > 2 * am.outbound && am.northbound > 2 * am.southbound && am.southbound > 0);
    assert.ok(pm.outbound > 2 * pm.inbound && pm.southbound > 1.5 * pm.northbound && pm.northbound > 0);
    assert.ok(am.meanSpeed < pm.meanSpeed && pm.meanSpeed < noon.meanSpeed);
    assert.ok(am.braking > 0 && pm.braking > 0 && !noon.reflections && evening.reflections);
    assert.ok(am.people >= 350 && am.people <= 425 && pm.people >= 425 && pm.people <= 500 && night.people < 30);
    assert.ok(noon.resting > 50 && evening.resting > 50);
    if (day === 48) {
      assert.equal(am.queueRoad, 'liede_ave_rev');
      assert.ok(am.longestQueue >= 20 && noon.longestQueue < 8);
    } else {
      assert.ok(am.longestQueue < 20);
    }
  }
});

test('drivers follow, respect phases and cross successive links, including the day-four boundary', () => {
  const t = new RoadTraffic(lanes);
  const crossed = new Set();
  const throughTunnel = new Set();
  const stoppedSince = new WeakMap();
  let twoCycles = false, spillback = false;
  let previous = new Set();
  for (let minute = 360; minute <= 79 * 60; minute++) {
    const h = minute / 60;
    t.sample(h, h * 2.05);
    const current = new Set();
    for (const s of t.signals) assert.ok(!(s.busyNS && s.busyEW), s.id);
    for (const r of t.roads) {
      let leader, queues = 0;
      for (const c of r.cars) {
        current.add(c);
        assert.ok(c.entry <= c.prev && c.prev <= c.d && c.d < c.exit);
        if (leader) assert.ok(leader.d - c.d - (leader.style.len + c.style.len) / 2 >= 1.19999);
        if (r.bridge && c.entry < r.bridge.start && c.d > r.bridge.end) crossed.add(r.id);
        if (r.tunnel && c.entry < r.tunnel.start && c.d > r.tunnel.end) throughTunnel.add(r.id);
        const passed = r.stops[c.stop - 1];
        if (passed && c.prev < c.d && c.prev + c.style.len / 2 <= passed.line) assert.ok(passed.green);
        const next = r.stops[c.stop];
        if (c.v < .02 && next) {
          if (!stoppedSince.has(c)) stoppedSince.set(c, minute);
          if (minute - stoppedSince.get(c) >= 2 * next.signal.period) twoCycles = true;
          if (next.line - c.d < 5) queues++;
        } else stoppedSince.delete(c);
        leader = c;
      }
      if (r.bottleneck && h > 56 && h < 58 && queues >= 2 && r.cars.filter(c => c.v < .02).length >= 35) {
        spillback = true;
      }
    }
    // No clock or demand change may erase an in-progress journey.
    for (const car of previous) if (!current.has(car)) assert.ok(car.d >= car.exit);
    previous = current;
  }
  assert.equal(crossed.size, 4);
  assert.equal(throughTunnel.size, 10);
  assert.ok(twoCycles && spillback);
});

test('seeking, pausing and changing render cadence reproduce the film, subsequent days vary', () => {
  const t = new RoadTraffic(lanes);
  function snapshot(h, sim = h * 2.05, continuous = true) {
    t.sample(h, sim, continuous);
    return t.roads.map(r => r.cars.map(c => [c.seed, c.d, c.v, c.tail]));
  }
  const rush = snapshot(56.48);
  assert.deepEqual(snapshot(56.48), rush);
  assert.notDeepEqual(snapshot(80.48), rush);
  const first = snapshot(8.48);
  assert.notDeepEqual(rush, first);
  for (let i = 32; i < 631; i++) t.sample(6 + i * .08, i / 30);
  assert.deepEqual(snapshot(56.48), rush);
  const preset = snapshot(18.5, 12, false);
  assert.deepEqual(snapshot(18.5, 12, false), preset);
  assert.notDeepEqual(snapshot(18.5, 13, false), preset);
  assert.deepEqual(snapshot(56.48), rush);
  assert.equal(evalAstronomical72h(23.999).clockLabel, '00:00');
  assert.equal(evalAstronomical72h(78).clockLabel, '06:00');
});

test('commuting groups reverse direction, lunch fills plazas, the evening crowd moves to the river', () => {
  const { groups } = city();
  function count(hour) {
    let inbound = 0, outbound = 0, river = 0, plazas = 0;
    const foot = footfall(hour);
    for (const g of groups) {
      const m = groupMotion(g, hour * 2.05, foot);
      if (!m) continue;
      const n = m.alpha * g.people.length;
      if (g.commuter) {
        assert.ok(m.moving);
        if (g.inbound) inbound += n;
        else outbound += n;
      }
      if (['pearl_river', 'south_waterfront', 'south_anchor'].includes(g.path.zone)) river += n;
      if (['cbd_core', 'tianhe_retail'].includes(g.path.zone)) plazas += n;
    }
    return { inbound, outbound, river, plazas };
  }
  const am = count(8.5), pm = count(18.5);
  assert.ok(am.inbound > am.outbound && pm.inbound < pm.outbound);
  assert.ok(count(12.5).plazas > 1.4 * count(15).plazas);
  assert.ok(count(21).river > 1.7 * am.river && count(3).river < 10);
  assert.ok(groups.some(g => g.people.length > 2 && !g.commuter));
});

test('cruise boats never cover a bridge queue or pass through each other', async () => {
  const root = new URL('../', import.meta.url);
  const world = await loadWorldData(path => JSON.parse(readFileSync(new URL(path.slice(1), root))));
  const bridges = world.landmarks.filter(l => l.id.endsWith('_bridge'));
  const scene = { world, continuousMode: true, dynamicSprites: { boat_gold: {}, boat_cyan: {} } };
  for (let f = 0; f < 900; f++) {
    scene.simTime = (6 + f * .08) * 2.05;
    const boats = DioramaRenderer.prototype._getAnimatedActors.call(scene);
    assert.equal(boats.length, 4);
    for (const [i, a] of boats.entries()) {
      assert.ok(bridges.every(b => a.sortY < b.sortY));
      for (const b of boats.slice(i + 1)) {
        assert.ok(Math.abs(a.worldX - b.worldX) > 17 || Math.abs(a.worldY - b.worldY) > 6);
      }
    }
  }
});
