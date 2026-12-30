import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { TrafficSystem, evalAstronomical72h, TRAFFIC_FLOATS_PER_VERT } from '../web/js/traffic.js';
import { RoadTraffic } from '../web/js/traffic_flow.js';
import { preparePath, samplePathAt } from '../web/js/traffic_paths.js';
import { footfall, groupMotion } from '../web/js/pedestrians.js';
import { loadWorldData } from '../web/js/world_data.js';
import { DioramaRenderer } from '../web/js/renderer.js';

const root = new URL('../', import.meta.url);
const readJson = (file) => JSON.parse(readFileSync(new URL(file.replace(/^\//, ''), root), 'utf8'));

const network = readJson('data/traffic_network.json');
const lanes = (network.roadLanes || []).map(preparePath).filter(Boolean);

function makeCity() {
  const t = new TrafficSystem();
  t.loadFromJson(network);
  return t;
}

function renderHour(t, h) {
  const batches = t.buildFrameBatches(h * 2.05, evalAstronomical72h(h), { timelapseTrails: true });
  const { items, sceneVerts, mirrorVerts } = batches;
  let offset = 0;
  let depth = -Infinity;
  for (const item of items) {
    assert.equal(item.offsetVerts, offset);
    assert.ok(item.sortY >= depth, 'traffic batches strictly depth-sorted');
    depth = item.sortY;
    offset += item.countVerts;
  }
  assert.equal(sceneVerts.length, offset * TRAFFIC_FLOATS_PER_VERT);
  assert.ok(sceneVerts.every(Number.isFinite));
  assert.ok(!mirrorVerts || mirrorVerts.every(Number.isFinite));
  return {
    ...t.stats,
    vehicles: t.activeVehicleCount,
    people: t.activePedestrianCount,
    reflections: !!mirrorVerts,
  };
}

test('Zhujiang Tunnel and both covered stretches of Baietan South Road hide vehicles and restart trails outside each exit', () => {
  const t = makeCity();
  const tunnelRoads = t.flow.roads.filter((r) => r.tunnels.length);
  assert.deepEqual(tunnelRoads.map((r) => [r.id, r.tunnels.length]).sort(), [
    ['baietan_south_rd_fwd', 2], ['baietan_south_rd_rev', 2],
    ['zhujiang_tunnel_nb', 1], ['zhujiang_tunnel_sb', 1],
  ]);

  // Isolate a single long braking bus with long exposure across every tunnel lane
  t.flow.sample = () => 1;
  t.groups = [];
  const bus = { type: 'bus', len: 8.6, wid: 3.1, body: [1, 1, 1], roof: [1, 1, 1] };

  const sections = tunnelRoads.flatMap((road) => road.tunnels.map((span) => ({ road, ...span })));
  for (const { road: r, start, end } of sections) {
    assert.ok(r.gates.every((g) => g.x < start || g.x > end), r.id + ' no tunnel spawns');
    assert.ok(end - start >= 20, `${r.id} has a substantial covered stretch`);
    assert.ok(
      r.stops.every((s) => s.clear < start || s.line > end),
      `${r.id} has no surface signal inside a covered stretch`
    );

    const pEntry = samplePathAt(r, start);
    const pExit = samplePathAt(r, end);
    const dirX = pExit.x - pEntry.x;
    const dirY = pExit.y - pEntry.y;
    const dirLen = Math.hypot(dirX, dirY) || 1;
    const ux = dirX / dirLen;
    const uy = dirY / dirLen;
    const projAlong = (x, y) => (x - pEntry.x) * ux + (y - pEntry.y) * uy;
    const spanProj = projAlong(pExit.x, pExit.y);

    for (const hour of [9.5, 20.5]) {
      const testDistances = [
        Math.max(10, start - 20),
        start,
        (start + end) * 0.5,
        end,
        Math.min(r.length - 2, end + 18),
      ];
      for (const d of testDistances) {
        r.cars = [{
          style: bus, d, prev: d, entry: 0, exit: r.length,
          tail: Math.max(0, d - 48), gate: 0, v: 1.5, braking: true,
        }];
        const { sceneVerts, mirrorVerts } = t.buildFrameBatches(
          hour * 2.05,
          evalAstronomical72h(hour),
          { timelapseTrails: true }
        );
        assert.equal(t.activeVehicleCount, 1);

        if (d >= start && d <= end) {
          assert.equal(t.stats.underground, 1, `${r.id} underground counter at d=${d}`);
          assert.equal(sceneVerts.length, 0, `${r.id} vehicle/lights/trails must vanish underground`);
          assert.equal(mirrorVerts, null, `${r.id} water reflections must vanish underground`);
        } else if (d < start - 10 || d > end + 10) {
          assert.ok(sceneVerts.length > 0, `${r.id} visible outside portals at d=${d}`);
          assert.equal(mirrorVerts, null, `${r.id} tunnel lane never leaks water reflections`);
          for (let i = 0; i < sceneVerts.length; i += TRAFFIC_FLOATS_PER_VERT) {
            const p = projAlong(sceneVerts[i], sceneVerts[i + 1]);
            if (d > end + 10) {
              assert.ok(p >= spanProj - 6, `${r.id} post-exit trail must restart outside exit portal`);
            }
          }
        }
      }
    }
    r.cars = [];
  }
});

test('rush-hour & off-peak traffic modulation, commute tide, and quiet late night work continuously', () => {
  const t = makeCity();
  const am = renderHour(t, 8.5);
  const noon = renderHour(t, 12.5);
  const pm = renderHour(t, 18.5);
  const lateNight = renderHour(t, 27.0); // Day 2 03:00

  assert.ok(am.vehicles > noon.vehicles * 1.3, `morning rush (${am.vehicles}) > noon (${noon.vehicles})`);
  assert.ok(pm.vehicles > noon.vehicles * 1.2, `evening rush (${pm.vehicles}) > noon (${noon.vehicles})`);
  assert.ok(lateNight.vehicles < noon.vehicles * 0.5, `late night (${lateNight.vehicles}) < half noon`);
  assert.ok(am.inbound >= am.outbound, `morning peak favors Fangcun->Huangsha inbound (${am.inbound} vs ${am.outbound})`);
  assert.ok(pm.outbound >= pm.inbound, `evening peak favors Huangsha->Fangcun outbound (${pm.outbound} vs ${pm.inbound})`);
});

test('pedestrians surge during evening night-tour hours (18:30-22:30) and clear surface roadways', () => {
  const { flow, groups, pedestrianPaths } = makeCity();
  assert.ok(pedestrianPaths.length > 0, 'expected pedestrian walkways');

  const countCrowd = (hour) => {
    const foot = footfall(hour);
    let total = 0;
    let nightTourZones = 0;
    for (const g of groups) {
      const m = groupMotion(g, hour * 2.05, foot);
      if (!m) continue;
      const n = m.alpha * g.people.length;
      total += n;
      if (g.zoneKey === 'yongqingfang' || g.zoneKey === 'baietan_waterfront') {
        nightTourZones += n;
      }
    }
    return { total, nightTourZones };
  };

  const earlyMorning = countCrowd(7.0);
  const eveningTour = countCrowd(20.0);
  const lateNight = countCrowd(3.0);
  assert.ok(eveningTour.nightTourZones > earlyMorning.nightTourZones * 1.4, 'evening night-tour surge in Yongqingfang & Baietan');
  assert.ok(lateNight.total < eveningTour.total * 0.2, 'quiet late night walkways');

  // Verify pedestrian paths have valid geometry & finite bounds
  for (const p of pedestrianPaths) {
    assert.ok(p.length >= 10, `${p.id} walkway length`);
    assert.ok(p.pts.every(([x, y]) => Number.isFinite(x) && Number.isFinite(y)));
  }

  // Verify no walkway centerline sits directly on top of a same-elevation surface car lane for sustained overlap
  for (const w of pedestrianPaths) {
    let overlappingSamples = 0;
    const totalSamples = Math.max(1, Math.ceil(w.length / 6));
    for (let d = 0; d <= w.length; d += 6) {
      const pt = samplePathAt(w, d);
      let hit = false;
      for (const r of flow.roads) {
        for (let rd = 0; rd <= r.length; rd += 8) {
          if (r.tunnels.some(({ start, end }) => rd >= start && rd <= end)) continue;
          const car = samplePathAt(r, rd);
          if (Math.abs(car.elev - pt.elev) > 3.5) continue;
          if (Math.hypot(car.x - pt.x, car.y - pt.y) < 3.0) {
            hit = true;
            break;
          }
        }
        if (hit) break;
      }
      if (hit) overlappingSamples++;
    }
    // Allow isolated street crosswalk intersections (<30% of walkway length)
    assert.ok(
      overlappingSamples / totalSamples < 0.30,
      `walkway ${w.id} overlaps surface car lane (${overlappingSamples}/${totalSamples})`
    );
  }
});

test('fixed-timestep car-following prevents overlaps, preserves trips across midnight, and reproduces seeks deterministically', () => {
  const t = new RoadTraffic(lanes);
  const snapshot = (h, sim = h * 2.05, continuous = true) => {
    t.sample(h, sim, continuous);
    return t.roads.map((r) => r.cars.map((c) => [c.seed, c.d, c.v, c.tail]));
  };

  const snap20 = snapshot(20.5);
  assert.deepEqual(snapshot(20.5), snap20, 'seeking to same hour is deterministic');
  assert.notDeepEqual(snapshot(44.5), snap20, 'subsequent day varies naturally');

  // Step continuously across midnight (23:30 -> 00:30) and verify zero car collisions or regressions
  let prevCars = new Set();
  for (let min = 23 * 60 + 30; min <= 24 * 60 + 30; min++) {
    const h = min / 60;
    t.sample(h, h * 2.05, true);
    const curr = new Set();
    for (const r of t.roads) {
      let leader = null;
      for (const c of r.cars) {
        curr.add(c);
        assert.ok(c.entry <= c.prev && c.prev <= c.d && c.d < c.exit, `${r.id} monotonic progress`);
        if (leader) {
          assert.ok(
            leader.d - c.d - (leader.style.len + c.style.len) * 0.5 >= 1.49,
            `${r.id} safe bumper gap`
          );
        }
        leader = c;
      }
    }
    for (const c of prevCars) {
      if (!curr.has(c)) assert.ok(c.d >= c.exit, 'no car erased mid-journey across midnight');
    }
    prevCars = curr;
  }
});

test('Water Bus S06 ferry and Baietan Pearl River night cruises animate cleanly beneath Renmin Bridge', async () => {
  const world = await loadWorldData(async (url) => readJson(url));
  assert.ok(world.waterRoutes.length >= 2, 'expected Water Bus S06 + Pearl River cruise routes');

  const renmin = world.landmarks.find((l) => l.id === 'renmin_bridge');
  const scene = {
    world,
    continuousMode: true,
    dynamicSprites: { ferry_s06: {}, cruise_gold: {}, cruise_cyan: {} },
  };

  for (let f = 0; f < 120; f++) {
    scene.simTime = (6 + f * 0.2) * 2.05;
    const actors = DioramaRenderer.prototype._getAnimatedActors.call(scene);
    assert.ok(actors.length >= 2, 'expected active ferry & cruise vessels');
    for (const a of actors) {
      assert.ok(Number.isFinite(a.worldX) && Number.isFinite(a.worldY));
      if (renmin) assert.ok(a.sortY < renmin.sortY, 'vessels pass beneath Renmin Bridge');
    }
  }
});
