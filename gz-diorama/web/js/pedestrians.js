import { clamp, hash01, preparePath, samplePathAt, smoothstep } from './traffic_paths.js';
import { commute } from './traffic_flow.js';

// The sculpture, pools and steps painted into a landmark can occupy part of an
// otherwise valid OSM path. Keep the H5 routes on the walkable edges of each.
const EDGES = {
  ped_tianhe_sports_ring: [[334,-204],[364,-228],[414,-259],[448,-249],[481,-229],[498,-213],
    [487,-188],[456,-171],[416,-161],[377,-178],[334,-204]],
  // The sports-centre steps and the sunken mall are separate entrances.
  // Keep the visible ends on their own side of Tianhe Road.
  ped_sports_to_parc: [[377,-177],[343,-162],[323,-155]],
  ped_trio_plaza: [[177,-149],[200,-136],[219,-126],[239,-115],[265,-103],[285,-92],[299,-86]],
  ped_parc_central_loop: [[264,-154],[289,-142],[301,-133],[292,-125],[275,-117],[255,-117],
    [235,-128],[247,-142],[264,-154]],
  ped_tianhe_south_west: [[232,-120],[204,-105],[179,-93],[161,-84]],
  ped_tianhe_south_east: [[167,-78],[191,-90],[216,-103],[242,-116]],
  ped_flower_city_west: [[127,-74],[91,-56],[59,-43],[31,-34],[14,-28],[-24,-1],
    [-87,34],[-162,74],[-209,94]],
  ped_flower_city_east: [[-188,105],[-128,76],[-30,30],[58,-14],[83,-29],[97,-39],[115,-51],[147,-64]],
  ped_floating_lake_loop: [[101,-59],[116,-62],[117,-49],[102,-45],[94,-38],[72,-22],[42,-13],[17,-13],
    [18,-28],[43,-38],[70,-48],[101,-59]],
  ped_linjiang_waterfront: [[-346,26],[-266,70],[-179,118],[-100,160],[-50,195],[-43,213],[-20,226],[21,236]],
  ped_haixinsha_promenade: [[-323,101],[-309,115],[-288,129],[-264,139],
    [-234,147],[-204,156],[-173,166],[-138,184]],
  // The exposed quays pinch down to the road at either end. Finish the
  // walk on the banks before the pavement runs out, even for pairs.
  ped_canton_waterfront: [[-370,162],[-343,175],[-320,186],[-290,201],[-255,222],[-236,235]],
  ped_canton_to_art_museum: [[-417,193],[-421,211],[-444,231],[-442,245],[-423,242],[-410,253]],
  ped_party_pier_boardwalk: [[-102,292],[-83,295],[-65,298.5],[-47,303.5]],
};

// World coordinates, using the same ground origin as traffic_network.json.
// The new walks use actual open forecourts rather than placing dots over roofs.
const PLAZAS = [
  ['station', 'tianhe_retail', 1.45, [[547,-304],[578,-319],[597,-319],[609,-306],[625,-297]]],
  ['sports_south', 'sports_green', 1.4, [[313,-184],[337,-171],[359,-156],[384,-147],[405,-149],[430,-152],[455,-164]]],
  ['trio_steps', 'tianhe_retail', 1, [[194,-154],[213,-145],[232,-136],[254,-127],[274,-115],[296,-101]]],
  ['central_walk', 'cbd_core', 1.15, [[15,-10],[-20,10],[-71,35],[-145,72],[-161,80]]],
  ['opera_steps', 'cbd_core', 1.1, [[-212,91],[-223,92],[-248,81]]],
  ['museum', 'cbd_core', 1, [[-175,95],[-188,103],[-177,111],[-154,128]]],
  ['haixinsha_east', 'pearl_river', 1.55, [[-195,135],[-182,143],[-167,154],[-142,172],[-132,182]]],
  ['tower_square', 'south_anchor', 1.9, [[-476,222],[-458,219],[-442,213],[-430,202],[-426,193],
    [-423,200],[-439,219],[-454,228],[-476,222]]],
  ['media_steps', 'south_anchor', 1.6, [[-484,203],[-467,192],[-452,183],[-439,174]]],
  ['pier_garden', 'south_waterfront', 1.35, [[-75,320],[-50,328],[-52,341],[-73,332],[-75,320]]],
];

export function makeWalks(raw) {
  if (!raw.length) return [];
  const walks = raw.map(r => EDGES[r.id] ? { ...r, points: EDGES[r.id], elevPx: 0, sortYPerVertex: null } : r);
  if (raw.some(p => p.id === 'ped_trio_plaza')) {
    for (const [id, zone, densityWeight, points] of PLAZAS) {
      const [x,y] = points[0];
      walks.push({ id: 'ped_' + id, points, zone, densityWeight,
        closed: x === points.at(-1)[0] && y === points.at(-1)[1] });
    }
  }
  return walks.map(preparePath).filter(Boolean);
}

const WARDROBE = [
  [244,237,217], [212,68,59], [86,122,166], [245,198,91], [78,155,135],
  [141,122,196], [230,141,169], [62,90,128], [229,138,60], [144,216,216],
].map(rgb => rgb.map(v => v / 255));

export function walkingGroups(walks) {
  // Several short entrances share each forecourt. Give them a smaller share
  // of foot traffic than the long promenades to avoid stacking crowds.
  const workplace = p => ['cbd_core', 'tianhe_retail', 'tianhe_south'].includes(p.zone);
  const weight = p => p.length * p.densityWeight * (workplace(p) ? .70 : 1);
  const total = walks.reduce((sum, p) => sum + weight(p), 0);
  const groups = [];
  for (const [i, path] of walks.entries()) {
    const jobs = workplace(path);
    const cap = Math.round(500 * weight(path) / total);
    const quayside = ['ped_canton_waterfront', 'ped_party_pier_boardwalk'].includes(path.id);
    const narrow = ['ped_floating_lake_loop', 'ped_trio_steps',
      'ped_flower_city_east', 'ped_flower_city_west', 'ped_linjiang_waterfront',
      'ped_haixinsha_promenade', 'ped_haixinsha_east'].includes(path.id);
    const width = quayside ? 1.1 : path.isBridge ? 1.45 : narrow ? 1.6 : 2.85;
    const inbound = path.id.endsWith('_east') ? -1 : 1;
    let balance = 0;
    for (let k = 0; k < cap;) {
      const seed = (i + 1) * 65537 + k * 337;
      const commuter = jobs && hash01(seed) < .56;
      const n = hash01(seed + 1);
      const size = Math.min(cap - k, n < .42 ? 1 : (n < .86 ? 2 : 3));
      // Balance the base population by head count on short paths. The
      // time-dependent commute bias can then reverse even on quiet days.
      const dir = commuter && balance ? -Math.sign(balance) : (hash01(seed + 2) < .5 ? 1 : -1);
      if (commuter) balance += dir * size;
      const side = dir * width * .45 + (hash01(seed + 3) - .5) * width;
      const people = [];
      for (let j = 0; j < size; j++) {
        const s = seed + j * 37 + 8;
        const jacket = Math.floor(hash01(s) * WARDROBE.length);
        people.push({
          color: WARDROBE[jacket],
          stride: hash01(s + 1) * 6.28,
          along: (j - (size - 1) / 2) * 3.6,
          lateral: clamp(side + (j % 2 ? 1.25 : -1.25), -width, width),
          bag: hash01(s + 2) < (commuter ? .67 : .18),
          hat: hash01(s + 3) < (commuter ? .05 : .22),
        });
      }
      groups.push({
        path, people, dir, commuter, inbound: dir === inbound,
        phase: (k + size * .5 + (hash01(seed + 4) - .5) * .65) / cap * path.length,
        speed: (commuter ? 10.5 : 5.2) * (.82 + hash01(seed + 5) * .4),
        rank: hash01(seed + 6) * .98 + .01,
        restPeriod: 4.5 + hash01(seed + 7) * 4,
        restOffset: hash01(seed + 13) * 7,
      });
      k += size;
    }
  }
  return groups;
}

export function footfall(hour) {
  const h = ((hour % 24) + 24) % 24;
  const peak = commute(hour);
  const local = h < 1 ? h + 24 : h;
  const awake = smoothstep(5.45, 8.1, local) * (1 - smoothstep(22, 25, local));
  const lunch = smoothstep(10.75, 12.25, h) * (1 - smoothstep(13.1, 14.5, h));
  const stroll = smoothstep(15.6, 19.3, h) * (1 - smoothstep(21.3, 23.8, h));
  const morning = Math.max(0, peak);
  const afterWork = Math.max(0, -peak);
  const plaza = .017 + awake * (.48 + .36 * lunch + .45 * morning + .31 * afterWork + .12 * stroll);
  const river = .017 + awake * (.31 + .13 * morning + .18 * lunch + .67 * stroll + .07 * afterWork);
  return {
    peak,
    sports_green: .017 + awake * (.52 + .34 * morning + .25 * afterWork + .08 * stroll),
    tianhe_retail: plaza + .11 * awake * stroll,
    tianhe_south: plaza,
    cbd_core: plaza,
    pearl_river: river,
    south_anchor: river,
    south_waterfront: river,
  };
}

// The integral of a repeating walk/pause cycle keeps friends together. Resting
// stops both foot motion and translation. No group changes speed at midnight.
export function groupMotion(group, time, foot) {
  const { path, dir, commuter, inbound, speed, phase, restOffset, restPeriod } = group;
  const bias = commuter ? foot.peak * (inbound ? .16 : -.16) : 0;
  const density = clamp((foot[path.zone] ?? foot.cbd_core) + bias, 0, 1);
  const fade = Math.min(.045, group.rank * .35);
  const alpha = smoothstep(group.rank - fade, group.rank + fade, density);
  if (alpha < .03) return null;
  const t = time + restOffset;
  const cycle = Math.floor(t / restPeriod);
  const elapsed = t - cycle * restPeriod;
  const duration = restPeriod * (commuter ? 1 : .73);
  const moving = elapsed < duration;
  const travel = (cycle * duration + Math.min(duration, elapsed)) * speed;
  const pos = phase + travel * dir;
  const d = ((pos % path.length) + path.length) % path.length;
  // Keep the front and rear of a party clear of the street at open ends.
  const extent = group.people.at(-1).along;
  const edge = path.closed ? 1 : smoothstep(extent, extent + 5, Math.min(d, path.length - d));
  return { d, travel, moving, alpha: alpha * edge };
}

export function walkerPoint(path, d, member) {
  const pt = samplePathAt(path, d + member.along);
  return { x: pt.x - pt.ty * member.lateral, y: pt.y + pt.tx * member.lateral,
    sortY: pt.sortY + (path.isBridge ? .5 : pt.tx * member.lateral + 1) };
}
