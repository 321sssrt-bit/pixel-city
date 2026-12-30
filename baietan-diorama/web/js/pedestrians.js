import { clamp, hash01, preparePath, samplePathAt, smoothstep } from './traffic_paths.js';
import { commute } from './traffic_flow.js';

// The generated points already follow the pavement and carry its ground depth.
export function makeWalks(raw) {
  return Array.isArray(raw) ? raw.map(preparePath).filter(Boolean) : [];
}

const WARDROBE = [
  [244, 237, 217], [212, 68, 59], [86, 122, 166], [245, 198, 91], [78, 155, 135],
  [141, 122, 196], [230, 141, 169], [62, 90, 128], [229, 138, 60], [144, 216, 216],
].map((rgb) => rgb.map((v) => v / 255));

function classifyWalkZone(path) {
  const z = `${path.zone || ''} ${path.id || ''} ${path.name || ''}`.toLowerCase();
  if (z.includes('yongqing') || z.includes('enning') || z.includes('xiguan') || z.includes('opera') || z.includes('lizhiwan')) {
    return 'yongqingfang';
  }
  if (z.includes('shamian')) return 'shamian';
  if (z.includes('baietan') || z.includes('fangcun') || z.includes('mixc') || z.includes('art_center') || z.includes('promenade') || z.includes('waterfront') || z.includes('east_edge') || z.includes('yanjiang')) {
    return 'baietan_waterfront';
  }
  if (z.includes('huangsha') || z.includes('pier') || z.includes('bridge')) return 'huangsha';
  return 'shamian';
}

export function walkingGroups(walks) {
  if (!walks.length) return [];
  const weight = (p) => p.length * p.densityWeight;
  const total = Math.max(walks.reduce((sum, p) => sum + weight(p), 0), 1);
  const groups = [];

  for (const [i, path] of walks.entries()) {
    const zoneKey = classifyWalkZone(path);
    const isTransit = zoneKey === 'huangsha';
    const cap = Math.max(4, Math.round(360 * weight(path) / total));
    // Keep lateral width compact so walkers stay cleanly inside Qilou arcades, Shamian tree-lined avenues, and riverside paths
    const width = path.id === 'ped_enning_qilou_walk'
      ? 0.9
      : (path.isBridge ? 1.15 : (zoneKey === 'yongqingfang' ? 1.55 : 2.1));

    let balance = 0;
    for (let k = 0; k < cap;) {
      const seed = (i + 1) * 65537 + k * 337;
      const commuter = isTransit && hash01(seed) < 0.58;
      const n = hash01(seed + 1);
      const size = Math.min(cap - k, n < 0.40 ? 1 : (n < 0.84 ? 2 : 3));
      const dir = commuter && balance ? -Math.sign(balance) : (hash01(seed + 2) < 0.5 ? 1 : -1);
      if (commuter) balance += dir * size;
      const side = dir * width * 0.42 + (hash01(seed + 3) - 0.5) * width * 0.8;
      const people = [];
      for (let j = 0; j < size; j++) {
        const s = seed + j * 37 + 8;
        const jacket = Math.floor(hash01(s) * WARDROBE.length);
        people.push({
          color: WARDROBE[jacket],
          stride: hash01(s + 1) * 6.28,
          along: (j - (size - 1) / 2) * 3.8,
          lateral: clamp(side + (j % 2 ? 0.95 : -0.95), -width, width),
          bag: hash01(s + 2) < (commuter ? 0.65 : 0.22),
          hat: hash01(s + 3) < (commuter ? 0.06 : 0.24),
        });
      }
      groups.push({
        path,
        zoneKey,
        people,
        dir,
        commuter,
        inbound: dir > 0,
        phase: ((k + size * 0.5 + (hash01(seed + 4) - 0.5) * 0.65) / cap) * path.length,
        speed: (commuter ? 11.2 : 5.8) * (0.82 + hash01(seed + 5) * 0.36),
        rank: hash01(seed + 6) * 0.96 + 0.02,
        restPeriod: 4.5 + hash01(seed + 7) * 4.5,
        restOffset: hash01(seed + 13) * 7,
      });
      k += size;
    }
  }
  return groups;
}

/**
 * Baietan / Shamian / Yongqingfang pedestrian rhythm:
 * - Morning tai-chi & transit commuters (06:30–09:30)
 * - Steady daytime heritage strolling in Shamian & Yongqingfang
 * - Vibrant evening night-tour surge (18:30–22:30) across Yongqingfang Qilou,
 *   Moon Bridge, Shamian waterfront, and Baietan Art Center / MixC promenade!
 */
export function footfall(hour) {
  const h = ((hour % 24) + 24) % 24;
  const peak = commute(hour);
  const local = h < 1.5 ? h + 24 : h;
  const awake = smoothstep(5.4, 7.8, local) * (1 - smoothstep(22.4, 24.8, local));
  const morningStroll = smoothstep(6.2, 7.6, h) * (1 - smoothstep(9.0, 10.6, h));
  const afternoon = smoothstep(11.0, 14.0, h) * (1 - smoothstep(16.8, 18.2, h));
  // Prominent evening night-tour wave peaking cleanly across 18:30–22:30
  const nightTour = smoothstep(17.4, 18.7, local) * (1 - smoothstep(21.8, 23.4, local));
  const morning = Math.max(0, peak);
  const afterWork = Math.max(0, -peak);

  return {
    peak,
    yongqingfang: clamp(0.015 + awake * (0.28 + 0.24 * afternoon + 0.66 * nightTour), 0, 1),
    shamian: clamp(0.015 + awake * (0.34 + 0.22 * morningStroll + 0.22 * afternoon + 0.46 * nightTour), 0, 1),
    baietan_waterfront: clamp(0.015 + awake * (0.24 + 0.18 * morningStroll + 0.16 * afternoon + 0.62 * nightTour), 0, 1),
    huangsha: clamp(0.015 + awake * (0.36 + 0.42 * morning + 0.36 * afterWork + 0.22 * nightTour), 0, 1),
  };
}

export function groupMotion(group, time, foot) {
  const { path, zoneKey, dir, commuter, inbound, speed, phase, restOffset, restPeriod } = group;
  const bias = commuter ? foot.peak * (inbound ? 0.18 : -0.18) : 0;
  const baseDensity = foot[zoneKey] ?? foot.shamian;
  const density = clamp(baseDensity + bias, 0, 1);
  const fade = Math.min(0.045, group.rank * 0.35);
  const alpha = smoothstep(group.rank - fade, group.rank + fade, density);
  if (alpha < 0.03) return null;

  const t = time + restOffset;
  const cycle = Math.floor(t / restPeriod);
  const elapsed = t - cycle * restPeriod;
  const duration = restPeriod * (commuter ? 1 : 0.72);
  const moving = elapsed < duration;
  const travel = (cycle * duration + Math.min(duration, elapsed)) * speed;
  const pos = phase + travel * dir;
  const d = ((pos % path.length) + path.length) % path.length;

  const extent = Math.abs(group.people.at(-1).along);
  const edge = path.closed ? 1 : smoothstep(extent, extent + 5, Math.min(d, path.length - d));
  return { d, travel, moving, alpha: alpha * edge };
}

export function walkerPoint(path, d, member) {
  const pt = samplePathAt(path, d + member.along);
  return {
    x: pt.x - pt.ty * member.lateral,
    y: pt.y + pt.tx * member.lateral,
    groundY: pt.groundY + pt.tx * member.lateral,
    sortY: pt.sortY + (path.isBridge ? 0.5 : pt.tx * member.lateral + 1),
  };
}
