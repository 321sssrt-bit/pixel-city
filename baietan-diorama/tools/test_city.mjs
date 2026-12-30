import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { inflateSync } from 'node:zlib';
import { loadWorldData, PROJECTION, latLonToWorld } from '../web/js/world_data.js';
import { evalAstronomical72h } from '../web/js/traffic.js';
import { preparePath, samplePathAt } from '../web/js/traffic_paths.js';

const root = new URL('../', import.meta.url);
const readBin = (file) => readFileSync(new URL(file.replace(/^\//, ''), root));
const readJson = (file) => JSON.parse(readBin(file).toString('utf8'));

const REQUIRED_LANDMARK_IDS = [
  'baietan_mixc', 'etanfang', 'gba_art_center', 'art_center_pier',
  'fangcun_tunnel_portal', 'xinyi_club', 'white_swan_hotel', 'shamian_church',
  'hsbc_shamian', 'shamian_exhibition', 'our_lady_lourdes', 'renmin_bridge',
  'canton_customs', 'nanfang_building', 'link_plaza_huangsha', 'huangsha_pier',
  'huangsha_tunnel_portal', 'gz_railway_museum', 'bahe_huiguan',
  'yongqingfang_core', 'bruce_lee_house', 'cantonese_opera_museum', 'moon_bridge',
];

function pngSize(buf) {
  assert.equal(buf.subarray(0, 8).toString('hex'), '89504e470d0a1a0a', 'valid PNG signature');
  return [buf.readUInt32BE(16), buf.readUInt32BE(20)];
}

const projected = readJson('data/osm_projected.json');
const world = await loadWorldData(async (url) => readJson(url));

test('projection, canvas, and all 5 terrain plates share the locked 1792x1152 contract', () => {
  assert.equal(world.canvas.width, 1792);
  assert.equal(world.canvas.height, 1152);
  assert.deepEqual(world.canvas.origin, [-896, -576]);

  const proj = projected.meta?.projection;
  if (proj) {
    const lat0 = proj.lat0 ?? proj.LAT0;
    const lon0 = proj.lon0 ?? proj.LON0;
    const k = proj.isoUnitsPerMeter ?? proj.ISO_UNITS_PER_METER;
    if (lat0 != null) assert.ok(Math.abs(lat0 - PROJECTION.lat0) < 1e-6);
    if (lon0 != null) assert.ok(Math.abs(lon0 - PROJECTION.lon0) < 1e-6);
    if (k != null) assert.ok(Math.abs(k - PROJECTION.isoUnitsPerMeter) < 1e-6);
  }

  for (const [label, file] of Object.entries(world.plates)) {
    const [w, h] = pngSize(readBin(file));
    assert.deepEqual([w, h], [world.canvas.width, world.canvas.height], `${label} size`);
  }
});

test('all 23 required hero landmarks exist with valid coordinates and registered day/normal/emit PNGs', () => {
  const ids = new Set(world.landmarks.map((l) => l.id));
  assert.equal(ids.size, world.landmarks.length, 'landmark IDs must be unique');
  for (const reqId of REQUIRED_LANDMARK_IDS) {
    assert.ok(ids.has(reqId), `missing required landmark: ${reqId}`);
  }

  const projLms = projected.landmarks || projected.heroLandmarks || [];
  const projById = new Map(projLms.map((l) => [l.id, l]));

  for (const lm of world.landmarks) {
    assert.ok(Number.isFinite(lm.worldX) && Number.isFinite(lm.worldY), `${lm.id} finite coords`);
    assert.ok(lm.nameZh && lm.caption, `${lm.id} display copy`);

    const sizes = ['day', 'normal', 'emit'].map((ch) => pngSize(readBin(lm.files[ch])));
    assert.deepEqual(sizes[0], sizes[1], `${lm.id} day/normal size mismatch`);
    assert.deepEqual(sizes[0], sizes[2], `${lm.id} day/emit size mismatch`);
    if (lm.width != null && lm.height != null) {
      assert.deepEqual(sizes[0], [lm.width, lm.height], `${lm.id} manifest size mismatch`);
    }
    if (lm.anchorX != null && lm.anchorY != null) {
      assert.ok(lm.anchorX >= 0 && lm.anchorX <= sizes[0][0], `${lm.id} anchorX in bounds`);
      assert.ok(lm.anchorY >= 0 && lm.anchorY <= sizes[0][1], `${lm.id} anchorY in bounds`);
    }

    const ref = projById.get(lm.id);
    const geo = ref?.geo || (ref?.lat != null && ref?.lon != null ? [ref.lat, ref.lon] : null);
    const osmCenter = ref?.osmCenter;
    if (geo && Array.isArray(osmCenter)) {
      const expected = latLonToWorld(geo[0], geo[1]);
      assert.ok(Math.abs(expected.x - osmCenter[0]) < 0.5, `${lm.id} osmCenter X`);
      assert.ok(Math.abs(expected.y - osmCenter[1]) < 0.5, `${lm.id} osmCenter Y`);
    }
  }
});

test('city fabric bands are disjoint from landmarks, registered, and match total building count', () => {
  assert.ok(world.fabricBands.length > 0, 'expected non-empty fabricBands');
  const landmarkIds = new Set(world.landmarks.map((l) => l.id));
  const bandIds = new Set();
  let sum = 0;

  for (const band of world.fabricBands) {
    assert.ok(!landmarkIds.has(band.id), `band ID collides with landmark: ${band.id}`);
    assert.ok(!bandIds.has(band.id), `duplicate band ID: ${band.id}`);
    bandIds.add(band.id);
    assert.ok(Number.isFinite(band.worldX) && Number.isFinite(band.worldY), `${band.id} finite coords`);
    const sizes = ['day', 'normal', 'emit'].map((ch) => pngSize(readBin(band.files[ch])));
    assert.deepEqual(sizes[0], sizes[1], `${band.id} day/normal size`);
    assert.deepEqual(sizes[0], sizes[2], `${band.id} day/emit size`);
    if (band.width != null && band.height != null) {
      assert.deepEqual(sizes[0], [band.width, band.height], `${band.id} manifest size`);
    }
    sum += band.buildingCount;
  }
  assert.equal(sum, world.fabricBuildingCount);
  assert.ok(sum > 50, `expected rich background city fabric (>50 buildings), got ${sum}`);
});

test('sun/shadow direction reverses across noon, midnight wraps smoothly, and Moon Bridge lights up at 19:00', () => {
  const [am, noon, pm] = [8.0, 12.25, 17.5].map(evalAstronomical72h);
  assert.ok(am.sunDir[0] > 0 && pm.sunDir[0] < 0, 'sun moves East -> West');
  assert.ok(am.shadowSweep[0] < 0 && pm.shadowSweep[0] > 0, 'shadows reverse West -> East');
  assert.ok(
    Math.hypot(...noon.shadowSweep) < Math.min(Math.hypot(...am.shadowSweep), Math.hypot(...pm.shadowSweep)),
    'noon shadows are shortest'
  );

  for (const h of [24, 48, 72]) {
    assert.equal(evalAstronomical72h(h - 1 / 60).clockLabel, '23:59');
    assert.equal(evalAstronomical72h(h).clockLabel, '00:00');
    assert.equal(evalAstronomical72h(h + 1 / 60).clockLabel, '00:01');
  }
  assert.equal(evalAstronomical72h(78).clockHour, 78);
  assert.equal(evalAstronomical72h(78).clockLabel, '06:00');

  // 19:00 Moon Bridge special warm arch illumination
  const pre19 = evalAstronomical72h(15.0);
  const at1930 = evalAstronomical72h(19.5);
  assert.ok(pre19.moonBridgeGlow < 0.05, 'Moon Bridge arch off in afternoon');
  assert.ok(at1930.moonBridgeGlow > 0.9, 'Moon Bridge arch glowing after 19:00');
});

function decodePngRgba(buf) {
  assert.equal(buf.subarray(0, 8).toString('hex'), '89504e470d0a1a0a', 'valid PNG signature');
  let pos = 8;
  let width = 0;
  let height = 0;
  let bitDepth = 0;
  let colorType = 0;
  const idatChunks = [];

  while (pos < buf.length) {
    const len = buf.readUInt32BE(pos);
    const type = buf.subarray(pos + 4, pos + 8).toString('ascii');
    const data = buf.subarray(pos + 8, pos + 8 + len);
    pos += 12 + len;
    if (type === 'IHDR') {
      width = data.readUInt32BE(0);
      height = data.readUInt32BE(4);
      bitDepth = data[8];
      colorType = data[9];
    } else if (type === 'IDAT') {
      idatChunks.push(data);
    } else if (type === 'IEND') {
      break;
    }
  }

  assert.equal(bitDepth, 8, `expected 8-bit PNG, got ${bitDepth}`);
  const bppByType = { 0: 1, 2: 3, 4: 2, 6: 4 };
  const bpp = bppByType[colorType];
  assert.ok(bpp, `unsupported PNG colorType=${colorType}`);

  const raw = inflateSync(Buffer.concat(idatChunks));
  const stride = width * bpp;
  const recon = new Uint8Array(height * stride);
  const paeth = (a, b, c) => {
    const p = a + b - c;
    const pa = Math.abs(p - a);
    const pb = Math.abs(p - b);
    const pc = Math.abs(p - c);
    return pa <= pb && pa <= pc ? a : pb <= pc ? b : c;
  };

  for (let y = 0; y < height; y++) {
    const filter = raw[y * (stride + 1)];
    const srcOff = y * (stride + 1) + 1;
    const dstOff = y * stride;
    for (let x = 0; x < stride; x++) {
      const val = raw[srcOff + x];
      const a = x >= bpp ? recon[dstOff + x - bpp] : 0;
      const b = y > 0 ? recon[dstOff - stride + x] : 0;
      const c = x >= bpp && y > 0 ? recon[dstOff - stride + x - bpp] : 0;
      let out = val;
      if (filter === 1) out = (val + a) & 0xff;
      else if (filter === 2) out = (val + b) & 0xff;
      else if (filter === 3) out = (val + ((a + b) >> 1)) & 0xff;
      else if (filter === 4) out = (val + paeth(a, b, c)) & 0xff;
      recon[dstOff + x] = out;
    }
  }

  const rgba = new Uint8Array(width * height * 4);
  if (colorType === 6) {
    rgba.set(recon);
  } else {
    for (let i = 0, p = 0; i < width * height; i++, p += 4) {
      if (colorType === 2) {
        rgba[p] = recon[i * 3];
        rgba[p + 1] = recon[i * 3 + 1];
        rgba[p + 2] = recon[i * 3 + 2];
        rgba[p + 3] = 255;
      } else if (colorType === 0) {
        const v = recon[i];
        rgba[p] = v;
        rgba[p + 1] = v;
        rgba[p + 2] = v;
        rgba[p + 3] = 255;
      } else if (colorType === 4) {
        const v = recon[i * 2];
        rgba[p] = v;
        rgba[p + 1] = v;
        rgba[p + 2] = v;
        rgba[p + 3] = recon[i * 2 + 1];
      }
    }
  }
  return { width, height, data: rgba };
}

function getAlpha(img, x, y) {
  if (x < 0 || y < 0 || x >= img.width || y >= img.height) return 0;
  return img.data[(y * img.width + x) * 4 + 3];
}

function getPixel(img, x, y) {
  if (x < 0 || y < 0 || x >= img.width || y >= img.height) return [0, 0, 0, 0];
  const off = (y * img.width + x) * 4;
  return [img.data[off], img.data[off + 1], img.data[off + 2], img.data[off + 3]];
}

test('Enning Road and Art Center facades occlude traffic down to their ground contact', () => {
  const file = readBin(world.facadeDepth);
  assert.deepEqual(pngSize(file), [world.canvas.width, world.canvas.height]);
  assert.equal(file[25], 0, 'single-channel depth map');
  const depth = decodePngRgba(file);
  // These three facades have uninterrupted sightlines, so their entire silhouettes
  // must match. Other landmarks can be partly occluded by a nearer landmark.
  for (const id of ['gba_art_center', 'bahe_huiguan', 'yongqingfang_core']) {
    const lm = world.landmarks.find((l) => l.id === id);
    const left = Math.round(lm.worldX - world.canvas.originX) - lm.anchorX;
    const top = Math.round(lm.worldY - world.canvas.originY) - lm.anchorY;
    const sprite = decodePngRgba(readBin(lm.files.day));
    for (let x = 0; x < sprite.width; x++) {
      let foot;
      for (let y = sprite.height - 1; y >= 0; y--) {
        if (!getAlpha(sprite, x, y)) continue;
        foot ??= y;
        assert.equal(getPixel(depth, left + x, top + y)[0], foot - y + 1,
          `${id} sprite and depth disagree at (${x}, ${y})`);
      }
    }
  }
});

test('Renmin Bridge sprite covers full water crossing span of renmin_bridge_sb/nb onto solid land at both ends', () => {
  const waterMask = decodePngRgba(readBin(world.plates.riverMask));
  const landClip = decodePngRgba(readBin(world.plates.islandClip));
  const originX = world.canvas.originX;
  const originY = world.canvas.originY;

  const isWaterWorld = (wx, wy) => {
    const px = Math.round(wx - originX);
    const py = Math.round(wy - originY);
    return getAlpha(waterMask, px, py) >= 128;
  };
  const isSolidLandWorld = (wx, wy) => {
    const px = Math.round(wx - originX);
    const py = Math.round(wy - originY);
    return getAlpha(landClip, px, py) >= 128 && getAlpha(waterMask, px, py) < 128;
  };

  const bridge = world.landmarks.find((l) => l.id === 'renmin_bridge');
  assert.ok(bridge, 'renmin_bridge landmark exists');
  const bridgeDay = decodePngRgba(readBin(bridge.files.day));
  const bridgeNorm = decodePngRgba(readBin(bridge.files.normal));

  const left = bridge.worldX - bridge.anchorX;
  const top = bridge.worldY - bridge.anchorY;
  const isSpriteOpaqueAt = (wx, wy) => {
    const sx = Math.round(wx - left);
    const sy = Math.round(wy - top);
    return getAlpha(bridgeDay, sx, sy) >= 128;
  };
  const isDeckUpwardNormalAt = (wx, wy) => {
    const sx = Math.round(wx - left);
    const sy = Math.round(wy - top);
    const [, g, , a] = getPixel(bridgeNorm, sx, sy);
    return a >= 128 && g >= 178; // >= 0.7 * 255 keeps traffic visible on bridge deck
  };

  const trafficJson = readJson('data/traffic_network.json');
  const targetLaneIds = ['renmin_bridge_sb', 'renmin_bridge_nb'];

  for (const laneId of targetLaneIds) {
    const rawLane = (trafficJson.roadLanes || []).find((l) => l.id === laneId);
    assert.ok(rawLane, `missing road lane ${laneId}`);
    const path = preparePath(rawLane);
    assert.ok(path, `invalid path for ${laneId}`);

    let firstWaterD = Infinity;
    let lastWaterD = -Infinity;
    let waterSamples = 0;
    let uncoveredWaterSamples = 0;
    let badNormalSamples = 0;

    for (let d = 0; d <= path.length; d += 1.0) {
      const pt = samplePathAt(path, d);
      if (isWaterWorld(pt.x, pt.groundY)) {
        waterSamples++;
        if (d < firstWaterD) firstWaterD = d;
        if (d > lastWaterD) lastWaterD = d;
        if (!isSpriteOpaqueAt(pt.x, pt.y)) uncoveredWaterSamples++;
        if (!isDeckUpwardNormalAt(pt.x, pt.y)) badNormalSamples++;
      }
    }

    assert.ok(waterSamples >= 50, `${laneId} expected substantial water crossing, got ${waterSamples}`);
    assert.equal(uncoveredWaterSamples, 0, `${laneId} has ${uncoveredWaterSamples} water samples uncovered by renmin_bridge sprite`);
    assert.equal(badNormalSamples, 0, `${laneId} has ${badNormalSamples} water samples without upward deck normal`);

    // Verify bridge deck extends continuously onto solid land past BOTH ends of the water crossing
    const checkAbutment = (edgeD, stepDir, label) => {
      let foundSolidLandCovered = false;
      const edgePt = samplePathAt(path, edgeD);
      const tx = edgePt.tx * stepDir;
      const ty = edgePt.ty * stepDir;
      for (let dist = 1; dist <= 24; dist += 1) {
        const probeD = edgeD + stepDir * dist;
        let wx, groundY, deckY;
        if (probeD >= 0 && probeD <= path.length) {
          const p = samplePathAt(path, probeD);
          wx = p.x;
          groundY = p.groundY;
          deckY = p.y;
        } else {
          // Extrapolate along lane tangent onto the approach apron when polyline begins at shoreline
          const over = probeD < 0 ? -probeD : probeD - path.length;
          wx = edgePt.x + tx * over;
          groundY = edgePt.groundY + ty * over;
          deckY = edgePt.y + ty * over;
        }
        if (isSolidLandWorld(wx, groundY)) {
          if (isSpriteOpaqueAt(wx, deckY)) {
            foundSolidLandCovered = true;
            break;
          }
        }
      }
      assert.ok(foundSolidLandCovered, `${laneId} ${label} abutment must extend onto solid land covered by bridge sprite`);
    };

    checkAbutment(firstWaterD, -1, 'entry');
    checkAbutment(lastWaterD, +1, 'exit');
  }

  // Also verify northmost and southmost ends of renmin_bridge sprite rest firmly on solid land
  const opaquePts = [];
  for (let sy = 0; sy < bridgeDay.height; sy++) {
    for (let sx = 0; sx < bridgeDay.width; sx++) {
      if (getAlpha(bridgeDay, sx, sy) >= 128) opaquePts.push([sx, sy]);
    }
  }
  assert.ok(opaquePts.length >= 80, 'renmin_bridge sprite has substantial opaque area');
  const northEnd = opaquePts.slice(0, 40);
  const southEnd = opaquePts.slice(-40);
  for (const [sx, sy] of northEnd) {
    assert.ok(isSolidLandWorld(left + sx, top + sy), `renmin_bridge north end (${sx},${sy}) must sit on solid land`);
  }
  for (const [sx, sy] of southEnd) {
    assert.ok(isSolidLandWorld(left + sx, top + sy), `renmin_bridge south end (${sx},${sy}) must sit on solid land`);
  }
});

test('non-bridge/non-pier landmarks have 0 base pixels on water_mask.png and stay within land_clip.png', () => {
  const waterMask = decodePngRgba(readBin(world.plates.riverMask));
  const landClip = decodePngRgba(readBin(world.plates.islandClip));
  const originX = world.canvas.originX;
  const originY = world.canvas.originY;

  const WATER_SPANNING_IDS = new Set([
    'renmin_bridge',
    'moon_bridge',
    'art_center_pier',
    'huangsha_pier',
  ]);

  for (const lm of world.landmarks) {
    const img = decodePngRgba(readBin(lm.files.day));
    const left = lm.worldX - lm.anchorX;
    const top = lm.worldY - lm.anchorY;

    let baseCols = 0;
    let waterCols = 0;
    let offLandCols = 0;
    let dryLandCols = 0;

    for (let sx = 0; sx < img.width; sx++) {
      let bottomSy = -1;
      for (let sy = img.height - 1; sy >= 0; sy--) {
        if (getAlpha(img, sx, sy) >= 128) {
          bottomSy = sy;
          break;
        }
      }
      if (bottomSy < 0) continue;
      baseCols++;
      const px = Math.round(left + sx - originX);
      const py = Math.round(top + bottomSy - originY);
      const onWater = getAlpha(waterMask, px, py) >= 128;
      const onLand = getAlpha(landClip, px, py) >= 128;
      if (onWater) waterCols++;
      if (!onLand) offLandCols++;
      if (onLand && !onWater) dryLandCols++;
    }

    assert.ok(baseCols > 0, `${lm.id} must have opaque pixels`);
    if (WATER_SPANNING_IDS.has(lm.id)) {
      if (lm.id === 'art_center_pier' || lm.id === 'huangsha_pier') {
        assert.ok(
          dryLandCols >= 10,
          `${lm.id} pier must connect firmly to dry land quay (only ${dryLandCols}/${baseCols} dry cols)`
        );
      }
      continue;
    }

    assert.equal(
      waterCols,
      0,
      `non-bridge/non-pier landmark ${lm.id} has ${waterCols}/${baseCols} base columns on water_mask.png`
    );
    assert.equal(
      offLandCols,
      0,
      `non-bridge/non-pier landmark ${lm.id} has ${offLandCols}/${baseCols} base columns outside land_clip.png`
    );
  }
});
