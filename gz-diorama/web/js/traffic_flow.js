import { buildRoadNetwork } from './road_network.js';
import { clamp, hash01, lerp, smoothstep } from './traffic_paths.js';

const CAR_COLORS = [
  { type: 'sedan', body: [0.95, 0.92, 0.86], roof: [1.00, 0.98, 0.94], len: 4.6, wid: 2.3 }, // Pearl ivory
  { type: 'sedan', body: [0.76, 0.80, 0.85], roof: [0.90, 0.94, 0.97], len: 4.6, wid: 2.3 }, // Silver
  { type: 'sedan', body: [0.32, 0.36, 0.42], roof: [0.48, 0.52, 0.60], len: 4.6, wid: 2.3 }, // Charcoal
  { type: 'sedan', body: [0.76, 0.32, 0.28], roof: [0.90, 0.46, 0.40], len: 4.6, wid: 2.3 }, // Lingnan crimson
  { type: 'sedan', body: [0.38, 0.54, 0.68], roof: [0.54, 0.70, 0.84], len: 4.6, wid: 2.3 }, // Steel blue
  { type: 'taxi',  body: [0.99, 0.80, 0.24], roof: [1.00, 0.92, 0.54], len: 4.8, wid: 2.4 }, // Guangzhou bright yellow taxi
  { type: 'taxi',  body: [0.22, 0.76, 0.74], roof: [0.56, 0.92, 0.90], len: 4.8, wid: 2.4 }, // Guangzhou teal taxi
  { type: 'bus',   body: [0.24, 0.58, 0.82], roof: [0.95, 0.94, 0.88], len: 7.0, wid: 2.7 }, // Yangcheng blue-white bus
];

// Piecewise demand in vehicles, before admission at side streets. One simulation
// step is one city minute (1/30 s at the H5 rate). Positions are interpolated.
const DEMAND = [
  [0, 105], [1.5, 47], [3, 45], [5, 54], [6, 120], [7, 300],
  [7.75, 555], [8.5, 710], [9.5, 340], [10.5, 238], [12.5, 243],
  [15, 236], [16.5, 282], [17, 342], [18.5, 560], [19, 524],
  [20, 375], [21, 288], [22, 254], [23, 180], [24, 105],
];

export function trafficDemand(hour) {
  const h = ((hour % 24) + 24) % 24;
  for (let i = 1; i < DEMAND.length; i++) {
    const [end, b] = DEMAND[i];
    if (h <= end) {
      const [start, a] = DEMAND[i - 1];
      return lerp(a, b, smoothstep(start, end, h));
    }
  }
  return DEMAND[0][1];
}

export function commute(hour) {
  const h = ((hour % 24) + 24) % 24;
  return smoothstep(6, 7.8, h) * (1 - smoothstep(8.9, 10.4, h))
    - smoothstep(16, 18, h) * (1 - smoothstep(19.5, 21.2, h));
}

// Occasional concentrated surges. A shorter release window and extra arrivals
// at successive upstream entrances produce spillback, never a scripted queue.
const HOTSPOTS = [
  ['liede_ave_rev', 'huacheng_ave'],
  ['tiyu_west_rd_fwd', 'jinsui_rd'],
  ['guangzhou_ave_mid_rev', 'huacheng_ave'],
  ['tiyu_east_rd_fwd', 'huangpu_ave'],
];

function surge(day) {
  if (hash01(day + 193) < 0.82) return null;
  const [roadId, cross] = HOTSPOTS[Math.floor(hash01(day + 56) * HOTSPOTS.length)];
  return { roadId, cross };
}

function fleet(seed) {
  const kind = hash01(seed);
  if (kind < .13) return CAR_COLORS[7];
  if (kind < .26) return CAR_COLORS[5];
  if (kind < .39) return CAR_COLORS[6];
  return CAR_COLORS[Math.floor(hash01(seed + 1) * 5)];
}

function moveCars(road) {
  const cars = road.cars;
  let ahead = null, kept = 0;
  for (const g of road.gates) {
    // Local crowding reduces cruising speed even between lights. A clearing
    // link gradually speeds back up independently of the clock and the boats.
    const density = g.count / (g.end - g.x);
    const slowdown = g.onBridge ? .19 : .50;
    g.speed += (1 - slowdown * smoothstep(.022, .074, density) - g.speed) * .16;
    g.count = 0;
  }
  for (const car of cars) {
    car.prev = car.d;
    const half = car.style.len / 2;
    let room = Infinity, vLead = 0;
    if (ahead) {
      // Follow the actual rear bumper, including the longer city buses.
      room = ahead.d - car.d - half - ahead.style.len / 2 - 1.2;
      vLead = ahead.v;
    }
    const stop = road.stops[car.stop];
    if (stop) {
      const toLine = stop.line - half - car.d;
      const blocked = ahead && ahead.v < .45 &&
        ahead.d - ahead.style.len / 2 < stop.clear + car.style.len + 1.2;
      if (toLine < 24 && (!stop.green || blocked) && toLine < room) {
        room = toLine;
        vLead = 0;
      }
    }
    // Acceleration bound, braking distance and a hard minimum gap prevent cars
    // passing through a stopped leader, even across several red-light phases.
    const safe = Math.max(0, room);
    const v = Math.min(car.cruise * road.gates[car.gate].speed, car.v + .24, safe,
      Math.sqrt(vLead * vLead + .65 * safe), safe * .36 + vLead * .45);
    car.braking = v < car.v - .05 || v < .25;
    car.v = v;
    car.d += v;
    // Approximate the recent exposure length from actual travel. Stop lamps
    // replace long ribbons gradually as the tail catches a braking vehicle.
    car.tail += (car.d - car.tail) * (v < .25 ? .15 : .033);
    if (car.d >= car.exit) continue;
    if (stop && car.d + half > stop.line) car.stop++;
    const crossing = road.stops[car.stop - 1];
    if (crossing && car.d - half < crossing.clear) {
      // Let a bus already in the junction finish crossing even after its
      // green phase ends. Never let the transverse queue run through it.
      if (road.ns) crossing.signal.busyNS = true;
      else crossing.signal.busyEW = true;
    }
    if (car.d >= road.gates[car.gate].end) car.gate++;
    road.gates[car.gate].count++;
    cars[kept++] = car;
    ahead = car;
  }
  cars.length = kept;
}

function admit(road, gateIndex, tick) {
  const { gates, cars } = road;
  const g = gates[gateIndex];
  if (tick < g.ready || g.count >= g.target) return;
  const d = g.x;
  const seed = (Math.imul(tick, 104729) + g.seed) | 0;
  const style = fleet(seed);
  let i = 0;
  while (i < cars.length && cars[i].d > d) i++;
  const front = cars[i - 1], back = cars[i];
  const gap = front ? front.d - d - (front.style.len + style.len) / 2 : Infinity;
  if (gap < 1.45 || (back && d - back.d < (back.style.len + style.len) / 2 + 1.6 + back.v * 2)) return;

  // A share of through traffic stays on the corridor past its next access.
  let last = gateIndex;
  while (last + 1 < gates.length && hash01(seed + 3 + last) < .34) last++;
  const cruise = 1.65 * road.speedScale * (.90 + hash01(seed + 2) * .2) * (style.type === 'bus' ? .84 : 1);
  cars.splice(i, 0, {
    seed, style, d, prev: d, tail: d, entry: d, exit: gates[last].end,
    stop: g.stop, gate: gateIndex, cruise, v: Math.min(cruise * .8, (gap - 1.2) * .4), braking: false,
  });
  g.ready = tick + 3 + Math.floor(hash01(seed + 17) * 3);
}

export class RoadTraffic {
  constructor(lanes) {
    const { roads, signals } = buildRoadNetwork(lanes);
    this.roads = roads;
    this.signals = signals;
    for (const road of roads) {
      road.cars = [];
      for (const [i, g] of road.gates.entries()) {
        g.seed = road.seed + i * 163;
        g.stop = road.stops.filter(s => s.line <= g.x + 3.5).length;
      }
    }
    this.tick = null;
    this.day = null;
  }

  _step(tick, hour) {
    const day = Math.floor(hour / 24);
    const h = hour - day * 24;
    if (day !== this.day) {
      this.day = day;
      this.hotspot = surge(day);
      for (const road of this.roads) {
        const s = this.hotspot?.roadId === road.id
          ? road.stops.find(s => s.signal.id.endsWith('/' + this.hotspot.cross)) : null;
        road.bottleneck = s || null;
        for (const g of road.gates) {
          g.bias = hash01(g.seed + 541 * day);
          g.load = .87 + .26 * hash01(g.seed + 383 * day + 1);
        }
      }
    }
    const tide = commute(hour + .12);
    const demandNow = trafficDemand(hour + .12);
    const present = this.roads.reduce((n, r) => n + r.cars.length, 0);
    // Queues take time to discharge. Meter new trips down as already-admitted
    // traffic accumulates; never remove a car just because rush hour is over.
    const volume = clamp(demandNow + (demandNow - present) * 2, .25 * demandNow, 1.13 * demandNow);
    const pressure = smoothstep(5.95, 7.1, h) * (1 - smoothstep(8.55, 9.25, h));

    for (const signal of this.signals) {
      // All phases use an absolute tick, so neither midnight nor day four
      // restarts a light. Vary the split slightly on every new cycle.
      const t = tick + signal.seed;
      const cycle = Math.floor(t / signal.period);
      const age = t - cycle * signal.period;
      const release = smoothstep(8.65, 9.4, h) * (1 - smoothstep(10.6, 11.6, h));
      const split = signal.period * (.46 + .08 * hash01(signal.seed + cycle) + .18 * release);
      signal.age = age;
      signal.ns = age < split - 6 && !signal.busyEW;
      signal.ew = age >= split && age < signal.period - 6 && !signal.busyNS;
      signal.busyNS = signal.busyEW = false;
    }
    for (const road of this.roads) {
      for (const s of road.stops) {
        s.green = road.ns ? s.signal.ns : s.signal.ew;
        if (road.bottleneck && pressure > 0 && s.line <= road.bottleneck.line &&
            s.line > road.bottleneck.line - 190 && s.signal.age > 34 - 32 * pressure) s.green = false;
      }
      moveCars(road);
      for (let i = 0; i < road.gates.length; i++) {
        const g = road.gates[i];
        const inboundBias = 1 + .46 * g.inbound * tide;
        // Start feeding the long approaches early. At 08:30 a commuter
        // should already be waiting at the far end of the bridge.
        const prefill = g.onBridge && road.dir < 0
          ? smoothstep(5.8, 6.75, h) * (1 - smoothstep(7.25, 8.45, h)) : 0;
        const demand = volume * g.weight * g.load * inboundBias * (1 + prefill);
        const jam = road.bottleneck && g.x < road.bottleneck.line && road.bottleneck.line - g.x < 470;
        g.target = Math.floor(demand * (jam ? 1 + pressure * 2.45 : 1) + g.bias);
        admit(road, i, tick);
      }
    }
  }

  // Live playback and offline frame seeks share one fixed-step simulation.
  // A manual light preset freezes demand, while cars and signals keep moving.
  sample(clockHour, simTime, continuous = true) {
    const reset = this.tick === null || continuous !== this.continuous ||
      (!continuous && (this.lockHour !== clockHour || simTime < this.simTime));
    if (reset) {
      this.anchor = simTime;
      this.lockHour = clockHour;
      this.continuous = continuous;
    }
    this.simTime = simTime;
    const exact = clockHour * 60 + (continuous ? 0 : (simTime - this.anchor) * 30);
    const goal = Math.floor(exact);
    if (reset || goal < this.tick || goal - this.tick > 3 * 1440) {
      // Pre-roll from a quiet night on a seek. Ordinary looping never resets.
      this.tick = continuous && goal >= 0
        ? (goal <= 4 * 1440 ? -180 : Math.floor(goal / 1440 - 2) * 1440)
        : goal - 280;
      this.day = null;
      for (const signal of this.signals) signal.busyNS = signal.busyEW = false;
      for (const r of this.roads) {
        r.cars.length = 0;
        for (const g of r.gates) {
          g.ready = this.tick + Math.floor(hash01(g.seed) * 8);
          g.speed = 1;
          g.count = 0;
        }
      }
    }
    while (this.tick < goal) {
      this.tick++;
      this._step(this.tick, continuous ? this.tick / 60 : clockHour);
    }
    return exact - goal;
  }
}
