import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { loadWorldData } from '../web/js/world_data.js';
import { evalAstronomical72h } from '../web/js/traffic.js';

const root = new URL('../', import.meta.url);
const read = file => readFileSync(new URL(file.replace(/^\//, ''), root));
const json = file => JSON.parse(read(file));
const data = json('data/world.json');
const district = json(data.districts.find(d => d.status === 'active').data);
const projected = json('data/osm_projected.json');
const world = await loadWorldData(json);

test('the map, district, fabric, and road network share a projection and canvas', () => {
  const p = projected.meta.projection;
  for (const source of [data.projection, district.projection]) {
    for (const key of ['lat0', 'lon0', 'isoUnitsPerMeter']) assert.equal(source[key], p[key], key);
  }
  for (const canvas of [projected.meta.canvas, json(district.fabricManifest).canvas, world.trafficNetwork.canvas]) {
    for (const key of ['width', 'height', 'origin']) assert.deepEqual(canvas[key], district.canvas[key], key);
  }
  const refs = [...projected.heroLandmarks, ...projected.flankLandmarks];
  for (const lm of district.landmarks) {
    const ref = refs.find(r => r.id === lm.id);
    assert.ok(ref, lm.id);
    const [lat, lon] = ref.geo;
    const e = (lon - p.lon0) * p.metersPerDegLon, s = (p.lat0 - lat) * p.metersPerDegLat;
    const [x, y] = lm.osmCenter; // The visual anchor can be intentionally displaced.
    assert.ok(Math.abs((e - s) * p.isoUnitsPerMeter - x) < .1, lm.id + ' east');
    assert.ok(Math.abs((e + s) * p.isoUnitsPerMeter / 2 - y) < .1, lm.id + ' south');
  }
});

test('the displayed skyline includes the named landmarks and keeps both Tianhe gaps', () => {
  const ids = new Set(world.landmarks.map(l => l.id));
  const retired = new Set(['cbd_west_cluster', 'cbd_east_cluster']);
  const expected = [...projected.heroLandmarks, ...projected.flankLandmarks]
    .map(l => l.id).filter(id => !retired.has(id));
  assert.deepEqual(ids, new Set(expected));
  assert.equal(ids.size, world.landmarks.length);
  const east = (id, field) => {
    const point = district.landmarks.find(l => l.id === id);
    assert.ok(point, id);
    const [x, y] = point[field];
    return x + 2 * y;
  };
  // The paving follows the geographic centres. The visual anchors sit at
  // the front of each sprite, so check their relative order independently.
  const malls = ['teemall', 'parc_central', 'grandview_mall'];
  const anchors = malls.map(id => east(id, 'world'));
  assert.ok(anchors[0] < anchors[1] && anchors[1] < anchors[2]);
  const [west, centre, eastEnd] = malls.map(id => east(id, 'osmCenter'));
  for (const [id, from, to] of [['trio_west_lane', west, centre], ['trio_east_lane', centre, eastEnd]]) {
    const lane = projected.centralAxisPromenade.segments.find(s => s.id === id);
    assert.ok(lane, id);
    const edges = lane.points.map(([x, y]) => x + 2 * y);
    assert.ok(from < Math.min(...edges) && Math.min(...edges) < Math.max(...edges) && Math.max(...edges) < to, id);
  }
  const blocked = new Set(projected.flankLandmarks.flatMap(l => l.blockedContextIds));
  assert.deepEqual(projected.contextBuildings.filter(b => blocked.has(b.id)).map(b => b.id), []);
  assert.equal(world.fabricBuildingCount, projected.contextBuildings.length);
});

test('active landmarks use registered day, normal and emission maps with real anchors', () => {
  const { sprites } = json('assets/iso/manifest.json');
  for (const lm of district.landmarks) {
    const info = sprites[lm.id];
    assert.ok(info, lm.id);
    assert.deepEqual(lm.sprite.anchor, info.anchor, lm.id);
    const [x, y] = info.anchor;
    assert.ok(x >= 0 && x < info.width && y >= 0 && y < info.height, lm.id);
    for (const channel of ['day', 'normal', 'emit']) {
      const file = info.files[channel];
      assert.equal(file, lm.sprite[channel], lm.id + '/' + channel);
      const png = read(file);
      assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [info.width, info.height], file);
    }
  }
});

test('shadows reverse across noon, the clock wraps without resetting the city', () => {
  const [am, noon, pm] = [8, 12.25, 17.5].map(evalAstronomical72h);
  assert.ok(am.sunDir[0] > 0 && pm.sunDir[0] < 0);
  assert.ok(am.shadowSweep[0] < 0 && pm.shadowSweep[0] > 0);
  assert.ok(Math.hypot(...noon.shadowSweep) < Math.min(Math.hypot(...am.shadowSweep), Math.hypot(...pm.shadowSweep)));
  for (const h of [24, 48, 72]) {
    assert.equal(evalAstronomical72h(h - 1/60).clockLabel, '23:59');
    assert.equal(evalAstronomical72h(h).clockLabel, '00:00');
    assert.equal(evalAstronomical72h(h + 1/60).clockLabel, '00:01');
  }
  assert.equal(evalAstronomical72h(78).clockHour, 78);
  assert.equal(evalAstronomical72h(78).clockLabel, '06:00');
});
