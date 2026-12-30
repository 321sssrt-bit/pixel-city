import { buildRoadNetwork } from './road_network.js';
import { clamp, hash01, lerp, smoothstep } from './traffic_paths.js';

// Scaled for ISO_UNITS_PER_METER = 0.45 (2x finer than gz-diorama: crisp taxis, sedans & Yangcheng buses)
const CAR_COLORS = [
  { type: 'sedan', body: [0.95, 0.92, 0.86], roof: [1.00, 0.98, 0.94], len: 5.4, wid: 2.7 }, // Pearl ivory
  { type: 'sedan', body: [0.76, 0.80, 0.85], roof: [0.90, 0.94, 0.97], len: 5.4, wid: 2.7 }, // Silver
  { type: 'sedan', body: [0.34, 0.38, 0.44], roof: [0.50, 0.54, 0.62], len: 5.4, wid: 2.7 }, // Charcoal
  { type: 'sedan', body: [0.76, 0.32, 0.28], roof: [0.90, 0.46, 0.40], len: 5.4, wid: 2.7 }, // Lingnan crimson
  { type: 'sedan', body: [0.38, 0.54, 0.68], roof: [0.54, 0.70, 0.84], len: 5.4, wid: 2.7 }, // Steel blue
  { type: 'taxi',  body: [0.99, 0.80, 0.24], roof: [1.00, 0.92, 0.54], len: 5.6, wid: 2.8 }, // Guangzhou yellow taxi
  { type: 'taxi',  body: [0.22, 0.76, 0.74], roof: [0.56, 0.92, 0.90], len: 5.6, wid: 2.8 }, // Guangzhou teal taxi
  { type: 'bus',   body: [0.24, 0.58, 0.82], roof: [0.95, 0.94, 0.88], len: 8.6, wid: 3.1 }, // Yangcheng blue-white bus
];

// Simulated Baietan / Huangsha / Renmin Bridge / Zhujiang Tunnel demand curve:
// Morning peak (08:30): Fangcun -> Huangsha inbound surge;
// Evening peak (18:30): Huangsha -> Fangcun outbound + night-tour arrivals;
// Late night (02:00-04:30): calm sparse traffic.
const DEMAND = [
  [0, 62], [1.5, 32], [3, 28], [5, 36], [6, 82], [7, 190],
  [7.75, 320], [8.5, 410], [9.5, 225], [10.5, 165], [12.5, 175],
  [15, 172], [16.5, 210], [17, 260], [18.5, 360], [19.2, 330],
  [20.2, 245], [21.5, 185], [22.5, 138], [23.2, 96], [24, 62],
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

// Positive in morning peak (Fangcun -> Huangsha), negative in evening peak (Huangsha -> Fangcun)
export function commute(hour) {
  const h = ((hour % 24) + 24) % 24;
  return smoothstep(6.0, 7.8, h) * (1 - smoothstep(8.9, 10.4, h))
    - smoothstep(16.2, 18.0, h) * (1 - smoothstep(19.6, 21.3, h));
}

function fleet(seed) {
  const kind = hash01(seed);
  if (kind < 0.14) return CAR_COLORS[7];
  if (kind < 0.28) return CAR_COLORS[5];
  if (kind < 0.42) return CAR_COLORS[6];
  return CAR_COLORS[Math.floor(hash01(seed + 1) * 5)];
}

function moveCars(road) {
  const cars = road.cars;
  let ahead = null;
  let kept = 0;

  for (const g of road.gates) {
    const density = g.count / Math.max(g.end - g.x, 1);
    const slowdown = (g.onBridge || g.hasTunnel) ? 0.22 : 0.48;
    g.speed += (1 - slowdown * smoothstep(0.018, 0.068, density) - g.speed) * 0.16;
    g.count = 0;
  }

  for (const car of cars) {
    car.prev = car.d;
    const half = car.style.len * 0.5;
    let room = Infinity;
    let vLead = 0;

    if (ahead) {
      room = ahead.d - car.d - half - ahead.style.len * 0.5 - 1.5;
      vLead = ahead.v;
    }

    const stop = road.stops[car.stop];
    if (stop) {
      const toLine = stop.line - half - car.d;
      const blocked = ahead && ahead.v < 0.45 &&
        ahead.d - ahead.style.len * 0.5 < stop.clear + car.style.len + 1.5;
      if (toLine < 26 && (!stop.green || blocked) && toLine < room) {
        room = toLine;
        vLead = 0;
      }
    }

    const safe = Math.max(0, room);
    const v = Math.min(
      car.cruise * road.gates[car.gate].speed,
      car.v + 0.28,
      safe,
      Math.sqrt(vLead * vLead + 0.72 * safe),
      safe * 0.36 + vLead * 0.45
    );
    car.braking = v < car.v - 0.05 || v < 0.25;
    car.v = v;
    car.d += v;
    car.tail += (car.d - car.tail) * (v < 0.25 ? 0.15 : 0.036);

    if (car.d >= car.exit) continue;
    if (stop && car.d + half > stop.line) car.stop++;

    const crossing = road.stops[car.stop - 1];
    if (crossing && car.d - half < crossing.clear) {
      if (road.ns) crossing.signal.busyNS = true;
      else crossing.signal.busyEW = true;
    }

    while (car.gate + 1 < road.gates.length && car.d >= road.gates[car.gate].end) {
      car.gate++;
    }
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
  const front = cars[i - 1];
  const back = cars[i];
  const gap = front ? front.d - d - (front.style.len + style.len) * 0.5 : Infinity;
  if (gap < 1.8 || (back && d - back.d < (back.style.len + style.len) * 0.5 + 1.8 + back.v * 2)) return;

  let last = gateIndex;
  // Ensure vehicles entering tunnel/bridge approaches traverse the entire crossing cleanly!
  while (last + 1 < gates.length && (gates[last].hasTunnel || gates[last].onBridge || hash01(seed + 3 + last) < 0.42)) {
    last++;
  }
  const cruise = 2.05 * road.speedScale * (0.90 + hash01(seed + 2) * 0.2) * (style.type === 'bus' ? 0.84 : 1);
  cars.splice(i, 0, {
    seed,
    style,
    d,
    prev: d,
    tail: d,
    entry: d,
    exit: gates[last].end,
    stop: g.stop,
    gate: gateIndex,
    cruise,
    v: Math.min(cruise * 0.8, (gap - 1.5) * 0.4),
    braking: false,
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
        g.stop = road.stops.filter((s) => s.line <= g.x + 3.5).length;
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
      for (const road of this.roads) {
        for (const g of road.gates) {
          g.bias = hash01(g.seed + 541 * day);
          g.load = 0.88 + 0.24 * hash01(g.seed + 383 * day + 1);
        }
      }
    }

    const tide = commute(hour + 0.12);
    const demandNow = trafficDemand(hour + 0.12);
    const present = this.roads.reduce((n, r) => n + r.cars.length, 0);
    const volume = clamp(demandNow + (demandNow - present) * 2, 0.25 * demandNow, 1.15 * demandNow);

    for (const signal of this.signals) {
      const t = tick + signal.seed;
      const cycle = Math.floor(t / signal.period);
      const age = t - cycle * signal.period;
      const split = signal.period * (0.46 + 0.08 * hash01(signal.seed + cycle));
      signal.age = age;
      signal.ns = age < split - 6 && !signal.busyEW;
      signal.ew = age >= split && age < signal.period - 6 && !signal.busyNS;
      signal.busyNS = signal.busyEW = false;
    }

    for (const road of this.roads) {
      for (const s of road.stops) {
        s.green = road.ns ? s.signal.ns : s.signal.ew;
      }
      moveCars(road);
      for (let i = 0; i < road.gates.length; i++) {
        const g = road.gates[i];
        const inboundBias = 1 + 0.48 * g.inbound * tide;
        const prefill = (g.onBridge || g.hasTunnel) && g.inbound > 0.1
          ? smoothstep(5.9, 6.9, h) * (1 - smoothstep(7.4, 8.6, h))
          : 0;
        const demand = volume * g.weight * g.load * inboundBias * (1 + 0.65 * prefill);
        g.target = Math.floor(demand + g.bias);
        admit(road, i, tick);
      }
    }
  }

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
      this.tick = continuous && goal >= 0
        ? (goal <= 4 * 1440 ? -180 : Math.floor(goal / 1440 - 2) * 1440)
        : goal - 260;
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
