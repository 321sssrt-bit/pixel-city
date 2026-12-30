/**
 * Monotonic city time drives the light, road traffic and crowds. Only the HUD
 * rounds to minutes. The animation never rewinds after the third day.
 */
import { clamp, lerp, preparePath, samplePathAt, smoothstep } from './traffic_paths.js';
import { RoadTraffic, trafficDemand } from './traffic_flow.js';
import { footfall, groupMotion, makeWalks, walkerPoint, walkingGroups } from './pedestrians.js';

/**
 * Evaluates all continuous lighting, Blue Hour, sun/shadow, North-to-South window turn-on wave,
 * traffic rush tide, and trail intensity parameters for monotonic `clockHour` (e.g. 6.0 -> 78.0).
 */
export function evalAstronomical72h(clockHour) {
  const rawHour = Number.isFinite(clockHour) ? clockHour : 12.5;
  // Integer total minutes eliminates floating-point drift (21:12 vs 21:11) & midnight jump!
  const totalMins = Math.round(rawHour * 60);
  const dayMins = ((totalMins % 1440) + 1440) % 1440;
  const hh = Math.floor(dayMins / 60);
  const mm = dayMins % 60;
  const h = ((rawHour % 24) + 24) % 24;

  // Day index anchored at 06:00 start, cycling seamlessly D1 -> D2 -> D3 -> D1 infinitely
  // while unwrapped `clockHour` keeps advancing monotonically (zero wrap jump or frame-825 reset!)
  const dayOffset = Math.floor((totalMins - 360) / 1440);
  const dayIndex = (((dayOffset % 3) + 3) % 3) + 1;

  // Dawn: 04:45 -> 07:30 (cool lavender-rose archival sky + low eastern golden sun)
  const dawnUp = smoothstep(4.6, 5.9, h);
  const dawnDown = 1.0 - smoothstep(6.2, 7.6, h);
  const dawnAmount = clamp(dawnUp * dawnDown, 0, 1);

  // Golden Sunset ("橘子海"): 16:30 -> 19:05
  const duskUp = smoothstep(16.4, 17.85, h);
  const duskDown = 1.0 - smoothstep(18.10, 19.15, h);
  const sunsetDusk = clamp(duskUp * duskDown, 0, 1);
  const sunriseWarmth = clamp(smoothstep(5.8, 6.5, h) * (1.0 - smoothstep(6.7, 7.5, h)) * 0.45, 0, 1);
  const duskAmount = clamp(Math.max(sunsetDusk, sunriseWarmth), 0, 1);

  // Dedicated Blue Hour (18:10 -> 19:45): rich archival twilight indigo #455A83 + warm horizon
  const blueHourUp = smoothstep(18.10, 18.75, h);
  const blueHourDown = 1.0 - smoothstep(19.05, 19.78, h);
  const blueHourAmount = clamp(blueHourUp * blueHourDown, 0, 1);

  // Night: fades out 05:00 -> 06:45, rises 18:00 -> 19:35
  const nightMorningFade = 1.0 - smoothstep(5.0, 6.75, h);
  const nightEveningRise = smoothstep(18.00, 19.40, h);
  const nightAmount = clamp(Math.max(nightMorningFade, nightEveningRise), 0, 1);

  // Progressive North-to-South building window turn-on wave (17:25 -> 19:35) & morning fade
  const eveningTurnOn = smoothstep(17.35, 19.45, h);
  const morningTurnOff = 1.0 - smoothstep(5.25, 6.85, h);
  const emitWave = clamp(Math.max(eveningTurnOn, morningTurnOff), 0, 1);

  // Continuous midnight-wrapped clocks so 23:55 -> 00:00 -> 00:05 has zero seam
  const hl = h < 5.5 ? h + 24.0 : h;

  // Stronger Late-Night office dimming (00:30 -> 04:45): dims ordinary offices 0.68 while keeping landmarks/bridges/traffic radiant
  const lateOfficeDim = clamp(smoothstep(23.5, 24.75, hl) * (1.0 - smoothstep(28.1, 29.1, hl)) * 0.68, 0, 0.68);

  // True physical East -> Zenith -> West solar arc across daylight (05:30 -> 19:00)
  // Compass-Accurate A: East = Bottom-Right (+X, +Y), West = Top-Left (-X, -Y)
  const sunT = clamp((h - 5.5) / 13.5, 0, 1);
  const angle = sunT * Math.PI;
  const elev = Math.sin(angle);
  const horiz = -Math.cos(angle);

  const sunX = Math.cos(angle) * 0.92; // +0.92 East sunrise -> 0.0 Noon -> -0.92 West sunset
  const sunY = 0.24 + elev * 0.76;     // low golden angle at sunrise/sunset, high overhead at noon
  const sunZ = 0.34 + 0.16 * elev;     // slightly southern winter Guangzhou sun at noon
  const sunDirNight = [0.42, 0.72, 0.55];
  const sunDir = [
    lerp(sunX, sunDirNight[0], nightAmount),
    lerp(sunY, sunDirNight[1], nightAmount),
    lerp(sunZ, sunDirNight[2], nightAmount),
  ];

  // True sweeping shadows:
  // Morning (sun in East): [-1.32, -0.42] casts long shadows West / Top-Left
  // Noon (high zenith):    [ 0.00, -0.14] compact shadows tucked at building feet
  // Sunset (sun in West):  [+1.32, +0.42] casts long shadows East / Bottom-Right
  const lenScale = 1.32 - 0.62 * elev;
  const shadowSweepX = horiz * lenScale;
  const shadowSweepY = horiz * (0.42 - 0.10 * elev) - 0.14 * elev;

  // Drifting crescent moon horizontal position across clean upper-left sky
  const nightClock = h >= 18.0 ? (h - 18.0) / 12.0 : (h + 6.0) / 12.0;
  const moonPhase = clamp(nightClock, 0, 1);

  const trafficDensity = trafficDemand(rawHour) / 710;
  const crowd = footfall(rawHour);

  // Boosted dusk & Blue Hour light-trail gain so sunset rush already sparks luminous trails!
  const lightTrailGain = clamp(duskAmount * 0.78 + blueHourAmount * 0.88 + nightAmount * 1.0 + dawnAmount * 0.35, 0, 1);

  const uiTheme = (nightAmount > 0.50 || blueHourAmount > 0.55)
    ? 'night'
    : (duskAmount > 0.35 || dawnAmount > 0.45 ? 'dusk' : 'day');

  const clockLabel = `${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`;

  return {
    clockHour: rawHour,
    dayIndex,
    hourOfDay: h,
    clockLabel,
    uiTheme,
    dawnAmount,
    duskAmount,
    blueHourAmount,
    nightAmount,
    emitWave,
    lateOfficeDim,
    sunDir,
    sunElev: elev,
    shadowSweep: [shadowSweepX, shadowSweepY],
    moonPhase,
    trafficDensity,
    crowd,
    lightTrailGain,
  };
}

export const TRAFFIC_FLOATS_PER_VERT = 7;

// Reuse geometry between frames. The light trails alone can span thousands
// of separately depth-sorted segments at dusk.
class VertexBuffer {
  constructor() {
    this.data = new Float32Array(65536);
    this.used = 0;
  }

  reserve(n) {
    if (this.used + n <= this.data.length) return;
    const larger = new Float32Array(Math.max(this.used + n, this.data.length * 2));
    larger.set(this.data);
    this.data = larger;
  }

  vertex(x, y, r, g, b, a, glow) {
    const i = this.used, out = this.data;
    out[i] = x;
    out[i + 1] = y;
    out[i + 2] = r;
    out[i + 3] = g;
    out[i + 4] = b;
    out[i + 5] = a;
    out[i + 6] = glow;
    this.used = i + TRAFFIC_FLOATS_PER_VERT;
  }
}

function pushQuad(arr, x0, y0, x1, y1, x2, y2, x3, y3, r, g, b, a, glow) {
  arr.reserve(6 * TRAFFIC_FLOATS_PER_VERT);
  arr.vertex(x0, y0, r, g, b, a, glow);
  arr.vertex(x1, y1, r, g, b, a, glow);
  arr.vertex(x2, y2, r, g, b, a, glow);
  arr.vertex(x0, y0, r, g, b, a, glow);
  arr.vertex(x2, y2, r, g, b, a, glow);
  arr.vertex(x3, y3, r, g, b, a, glow);
}

function rect(arr, x, y, w, h, r, g, b, a) {
  pushQuad(arr, x,y, x+w,y, x+w,y+h, x,y+h, r,g,b,a,0);
}

function pushOrientedBox(arr, cx, cy, tx, ty, halfLen, halfWid, r, g, b, a, glow) {
  const nx = -ty;
  const ny = tx;
  const lx = tx * halfLen;
  const ly = ty * halfLen;
  const wx = nx * halfWid;
  const wy = ny * halfWid;
  pushQuad(
    arr,
    cx - lx - wx, cy - ly - wy,
    cx + lx - wx, cy + ly - wy,
    cx + lx + wx, cy + ly + wy,
    cx - lx + wx, cy - ly + wy,
    r, g, b, a, glow
  );
}

export class TrafficSystem {
  constructor() {
    this.loaded = false;
    this.activeVehicleCount = 0;
    this.activePedestrianCount = 0;
    this.geometry = new VertexBuffer();
    this.reflections = new VertexBuffer();
    this.sorted = new VertexBuffer();
  }

  loadFromJson(json) {
    if (!json) return;
    this.roadLanes = (json.roadLanes || []).map(preparePath).filter(Boolean);
    this.pedestrianPaths = makeWalks(json.pedestrianPaths || []);
    this.flow = new RoadTraffic(this.roadLanes);
    this.groups = walkingGroups(this.pedestrianPaths);
    this.loaded = this.roadLanes.length > 0 || this.pedestrianPaths.length > 0;
  }

  /**
   * Generates per-segment depth-sorted vertex batches for `fboScene` AND
   * cascading vertical ripple reflections for bridge/riverside traffic trails in `fboMirror`.
   */
  buildFrameBatches(simTime, astro, options = {}) {
    if (!this.loaded) {
      this.activeVehicleCount = 0;
      this.activePedestrianCount = 0;
      return { items: [], sceneVerts: null, mirrorVerts: null };
    }

    const timelapseTrails = !!options.timelapseTrails;
    const trailGain = astro.lightTrailGain;
    const duskW = astro.duskAmount;
    const blueW = astro.blueHourAmount || 0;
    const nightW = astro.nightAmount;
    const dawnW = astro.dawnAmount;
    const fraction = this.flow.sample(astro.clockHour, simTime, options.continuous !== false);

    // Ambient body tint matching Pass 2 diorama_grade across Dawn / Day / Sunset / Blue Hour / Night
    let ambR = 1.0, ambG = 1.0, ambB = 0.98;
    if (dawnW > 0.001) {
      ambR = lerp(ambR, 0.96, dawnW);
      ambG = lerp(ambG, 0.84, dawnW);
      ambB = lerp(ambB, 0.90, dawnW);
    }
    if (duskW > 0.001) {
      ambR = lerp(ambR, 1.08, duskW);
      ambG = lerp(ambG, 0.80, duskW);
      ambB = lerp(ambB, 0.60, duskW);
    }
    if (blueW > 0.001) {
      ambR = lerp(ambR, 0.56, blueW * 0.7);
      ambG = lerp(ambG, 0.66, blueW * 0.7);
      ambB = lerp(ambB, 0.88, blueW * 0.7);
    }
    if (nightW > 0.001) {
      ambR = lerp(ambR, 0.34, nightW);
      ambG = lerp(ambG, 0.40, nightW);
      ambB = lerp(ambB, 0.56, nightW);
    }

    const items = [];
    const vertices = this.geometry, mirrorArr = this.reflections;
    vertices.used = mirrorArr.used = this.sorted.used = 0;
    let first = 0;
    const finish = (sortY) => {
      items.push({ sortY, first, countVerts: (vertices.used - first) / TRAFFIC_FLOATS_PER_VERT });
      first = vertices.used;
    };
    let activeVeh = 0, activePed = 0, braking = 0, stopped = 0, slowVehicles = 0;
    let northbound = 0, southbound = 0, inbound = 0, speedSum = 0;
    let longestQueue = 0, queueRoad = null, underground = 0;

    for (const lane of this.flow.roads) {
      let queue = 0, ahead = Infinity;
      for (const v of lane.cars) {
        const dist = lerp(v.prev, v.d, fraction);
        const bridge = lane.bridge && dist >= lane.bridge.start && dist <= lane.bridge.end;
        const speed = v.v * 30;
        activeVeh++;
        speedSum += speed;
        if (v.braking) braking++;
        if (lane.gates[v.gate].inbound > 0) inbound++;
        if (bridge) {
          if (lane.dir < 0) northbound++;
          else southbound++;
        }
        if (speed < 1) stopped++;
        if (speed < 15) {
          slowVehicles++;
          queue = ahead - dist < 12 ? queue + 1 : 1;
          if (queue > longestQueue) {
            longestQueue = queue;
            queueRoad = lane.id;
          }
        } else queue = 0;
        ahead = dist;

        // The simulation keeps following the same car below the plaza. Test
        // the entire sprite before emitting any shadow, lights or reflection.
        let vis = .22 + .78 * smoothstep(0, 5, Math.min(dist - v.entry, v.exit - dist));
        let tail = v.tail;
        if (lane.tunnel) {
          const { start, end } = lane.tunnel;
          const clearance = Math.max(start - dist, dist - end);
          if (clearance <= 0) underground++;
          // The diagonal portal also cuts across the raised bus roof
          // and the offset shadow, both outside the wheel footprint.
          const extent = v.style.len / 2 + 2.75;
          if (clearance <= extent) continue;
          vis *= smoothstep(extent, extent + 5, clearance);
          // Even the outer glow of the first trail after a portal must
          // remain on the exposed part of the carriageway.
          if (dist > end) tail = Math.max(tail, end + 4);
        }
        const head = samplePathAt(lane, dist);
        // Trails behind stopped cars collapse to their brake lights.
        const isOncoming = head.ty > 0.04 || (Math.abs(head.ty) <= 0.04 && head.tx > 0);

        const trailLen = Math.min(52, Math.max(0, dist - tail)) *
          (timelapseTrails ? 1 : .30) * trailGain;
        if (trailGain > .04 && trailLen > 1.5) {
          const steps = Math.ceil(trailLen / 4);
          const stepD = trailLen / steps;

          const coreCol = isOncoming ? [0.96, 0.98, 1.00] : [1.00, 0.17, 0.23];
          const tailCol = isOncoming ? [1.00, 0.95, 0.82] : [1.00, 0.29, 0.22];
          const auraCol = isOncoming ? [0.94, 0.93, 0.82] : [0.96, 0.16, 0.22];

          let prev = head;
          for (let s = 1; s <= steps; s++) {
            const cur = samplePathAt(lane, dist - s * stepD);
            const segDist = Math.hypot(cur.x - prev.x, cur.y - prev.y);
            if (segDist > stepD * 2.2) break;

            const t0 = 1.0 - (s - 1) / steps;
            const t1 = 1.0 - s / steps;
            // Gentler decay exponent (0.85) keeps long light rivers continuous & vivid!
            const fade = Math.pow((t0 + t1) * 0.5, 0.85) * trailGain * vis;
            const halfW = (timelapseTrails ? 1.45 : 0.85) * (0.45 + 0.55 * t0);

            const dx = prev.x - cur.x;
            const dy = prev.y - cur.y;
            const inv = 1 / (segDist || 1);
            const nx = -dy * inv * halfW;
            const ny = dx * inv * halfW;

            const cr = lerp(tailCol[0], coreCol[0], t0);
            const cg = lerp(tailCol[1], coreCol[1], t0);
            const cb = lerp(tailCol[2], coreCol[2], t0);
            const alpha = clamp(fade * (timelapseTrails ? 0.96 : 0.74), 0, 0.98);

            const segVerts = vertices;
            // Outer soft glow aura
            if (timelapseTrails && alpha > 0.06) {
              const hnx = nx * 2.25;
              const hny = ny * 2.25;
              pushQuad(
                segVerts,
                prev.x - hnx, prev.y - hny,
                cur.x - hnx, cur.y - hny,
                cur.x + hnx, cur.y + hny,
                prev.x + hnx, prev.y + hny,
                auraCol[0], auraCol[1], auraCol[2], alpha * 0.36, 1.0
              );
            }

            // Crisp vivid core ribbon
            pushQuad(
              segVerts,
              prev.x - nx, prev.y - ny,
              cur.x - nx, cur.y - ny,
              cur.x + nx, cur.y + ny,
              prev.x + nx, prev.y + ny,
              cr, cg, cb, alpha, 1.0
            );

            // Per-segment exact sortY so long trails never poke through skyscrapers!
            finish((prev.sortY + cur.sortY) * .5 - .1);

            // Cascading vertical Pearl River shimmer reflections (+4, +8, +12 px decay) for bridges & waterfront!
            const at = dist - (s - .5) * stepD;
            const span = lane.bridge && at >= lane.bridge.start && at <= lane.bridge.end;
            if ((span || lane.reflectInWater) && alpha > 0.08) {
              const baseMy0 = prev.groundY + 4 + prev.elev * 0.82;
              const baseMy1 = cur.groundY + 4 + cur.elev * 0.82;
              const cascadeSteps = span ? 3 : 2;
              for (let r = 0; r < cascadeSteps; r++) {
                const drop = r * 4.0;
                const sway = Math.sin(simTime * 2.6 + prev.x * 0.08 + r * 1.9) * (1.2 + r * 0.6);
                const rAlpha = alpha * (r === 0 ? 0.92 : (r === 1 ? 0.52 : 0.28));
                const mnx = nx * (1.25 + r * 0.35);
                const mny = ny * (0.90 + r * 0.25);
                pushQuad(
                  mirrorArr,
                  prev.x + sway - mnx, baseMy0 + drop - mny,
                  cur.x + sway - mnx, baseMy1 + drop - mny,
                  cur.x + sway + mnx, baseMy1 + drop + mny,
                  prev.x + sway + mnx, baseMy0 + drop + mny,
                  cr, cg, cb, clamp(rAlpha, 0, 0.95), 1.0
                );
              }
            }

            prev = cur;
          }
        }

        // The roof sits a pixel higher than the wheels. At native resolution
        // preserve a dark window between the bonnet and the bright roof.
        const { x, y, tx, ty } = head;
        const { len, wid, body, roof, type } = v.style;
        const bus = type === 'bus';
        const hl = len * .5, hw = wid * .5;
        const opacity = vis * (1 - .12 * nightW);
        pushOrientedBox(vertices, x + .35, y + .7, tx, ty, hl + .25, hw + .45,
          .11, .105, .13, opacity * .8, 0);
        pushOrientedBox(vertices, x, y, tx, ty, hl, hw,
          body[0] * ambR, body[1] * ambG, body[2] * ambB, opacity, 0);
        const glass = bus ? .80 : .62;
        pushOrientedBox(vertices, x + tx * .07, y + ty * .07 - .6, tx, ty,
          hl * glass, hw * .96, .14 * ambR, .24 * ambG, .34 * ambB, opacity, 0);
        const rx = x - tx * .35;
        const ry = y - ty * .35 - (bus ? 1.5 : 1);
        pushOrientedBox(vertices, rx, ry, tx, ty, hl * (bus ? .83 : .43), hw * .76,
          roof[0] * ambR, roof[1] * ambG, roof[2] * ambB, opacity, 0);
        if (type === 'taxi') rect(vertices, Math.floor(rx), Math.floor(ry - .5), 1, 1,
          1, .74, .23, opacity);

        // Headlights & ruby taillights at Dusk / Blue Hour / Night
        if (trailGain > .05 || v.braking) {
          const fx = head.x + head.tx * (hl + 0.35);
          const fy = head.y + head.ty * (hl + 0.35);
          const rx = head.x - head.tx * (hl + 0.35);
          const ry = head.y - head.ty * (hl + 0.35);
          const lampA = clamp(trailGain * vis, 0, 1);
          if (lampA > .04) pushOrientedBox(vertices, fx, fy, tx, ty, .85, .90, .98, .98, .90, lampA, 1);
          const rear = v.braking ? vis * .97 : lampA * .77;
          pushOrientedBox(vertices, rx, ry, tx, ty, .75, v.braking ? 1.24 : .85,
            1, v.braking ? .10 : .18, .16, rear, 1);
        }

        finish(head.sortY);
      }
    }

    // Ground contact, swinging feet, tunic, sunlit face, hair/hat and a small
    // satchel. Pixel-aligned silhouettes stay legible at overview and at 2x.
    const warmth = (nightW + blueW * .6) * .31;
    const crowd = astro.crowd || footfall(astro.clockHour);
    let resting = 0;
    for (const group of this.groups) {
      const m = groupMotion(group, simTime, crowd);
      if (!m || m.alpha < .045) continue;
      const a = m.alpha;
      for (const p of group.people) {
        const pt = walkerPoint(group.path, m.d, p);
        const x = Math.round(pt.x), y = Math.round(pt.y);
        const stride = m.moving ? Math.sin(m.travel * .95 + p.stride) : 0;
        const step = stride > .48 ? 1 : (stride < -.48 ? -1 : 0);
        activePed++;
        if (!m.moving) resting++;
        rect(vertices, x - 1, y, 3, 1, .20, .14, .12, a * .46);
        rect(vertices, x - 1 + Math.min(step, 0), y - 1, 2 + Math.abs(step), 1, .16, .17, .22, a);
        rect(vertices, x - 1, y - 3, 2, 2, p.color[0] * (ambR + warmth),
          p.color[1] * (ambG + warmth * .93), p.color[2] * (ambB + warmth * .7), a);
        if (p.bag) rect(vertices, x + (group.dir > 0 ? -2 : 1), y - 2, 1, 1, .38, .22, .14, a);
        rect(vertices, x - 1, y - 4, 2, 1, .94 * (ambR + warmth), .78 * (ambG + warmth), .64 * (ambB + warmth), a);
        if (p.hat) rect(vertices, x - 1, y - 5, 3, 1, .98 * ambR, .87 * ambG, .64 * ambB, a);
        else rect(vertices, x - 1, y - 5, 2, 1, .23, .16, .13, a);
        finish(pt.sortY);
      }
    }

    this.activeVehicleCount = activeVeh;
    this.activePedestrianCount = activePed;
    this.stats = {
      inbound, outbound: activeVeh - inbound, northbound, southbound, braking, stopped, slowVehicles, underground,
      meanSpeed: speedSum / Math.max(1, activeVeh), longestQueue, queueRoad, resting,
    };

    // Merge with opaque buildings by sortY in the renderer, keeping each short
    // section of a trail at its own depth. No per-vehicle buffer uploads.
    items.sort((a, b) => a.sortY - b.sortY);
    this.sorted.reserve(vertices.used);
    const dst = this.sorted.data, src = vertices.data;
    let cursor = 0;
    for (const item of items) {
      item.offsetVerts = cursor / TRAFFIC_FLOATS_PER_VERT;
      const end = item.first + item.countVerts * TRAFFIC_FLOATS_PER_VERT;
      for (let j = item.first; j < end; j++) dst[cursor++] = src[j];
    }
    return {
      items, sceneVerts: dst.subarray(0, cursor),
      mirrorVerts: mirrorArr.used ? mirrorArr.data.subarray(0, mirrorArr.used) : null,
    };
  }
}
