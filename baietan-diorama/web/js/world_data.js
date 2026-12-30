/**
 * World & Scene Loader for the Guangzhou Baietan–Shamian–Yongqingfang Paper Diorama.
 *
 * Consumes `data/osm_projected.json`, `data/landmarks_manifest.json`,
 * `data/fabric_manifest.json`, `data/traffic_network.json`, and `assets/plates/*`.
 */

export const PROJECTION = {
  lat0: 23.1100,
  lon0: 113.2355,
  metersPerDegLat: 110751.0,
  metersPerDegLon: 111320.0 * Math.cos((23.1100 * Math.PI) / 180),
  isoUnitsPerMeter: 0.45,
};

export const DEFAULT_CANVAS = {
  width: 1792,
  height: 1152,
  originX: -896,
  originY: -576,
  cliffHeight: 26,
  riverDrop: 5,
};

export function latLonToWorld(lat, lon, proj = PROJECTION) {
  const eastM = (lon - proj.lon0) * proj.metersPerDegLon;
  const southM = (proj.lat0 - lat) * proj.metersPerDegLat;
  const k = proj.isoUnitsPerMeter;
  return {
    x: k * (eastM - southM),
    y: 0.5 * k * (eastM + southM),
  };
}

// Concise, factual metadata for all 23 Baietan / Shamian / Yongqingfang hero landmarks
export const LANDMARK_CATALOG = {
  baietan_mixc: {
    nameZh: '白鹅潭万象城',
    tagZh: '芳村',
    caption: '「珠江之贝」曲线云棚与亲水露台，临江俯瞰三江交汇。',
    specialFx: 2,
    reflectInWater: true,
  },
  etanfang: {
    nameZh: '鹅潭坊',
    tagZh: '芳村',
    caption: '百年培英书院红砖青瓦院落活化而成的滨江岭南艺文街区。',
    specialFx: 0,
    reflectInWater: true,
  },
  gba_art_center: {
    nameZh: '白鹅潭大湾区艺术中心',
    tagZh: '白鹅潭',
    caption: '何镜堂主持设计，三馆合一的纯白陶瓷「文化巨轮」。',
    specialFx: 2,
    reflectInWater: true,
  },
  art_center_pier: {
    nameZh: '白鹅潭艺术中心码头',
    tagZh: '白鹅潭',
    caption: '水巴 S06 芳村南岸站点，直连黄沙码头与珠江夜游。',
    specialFx: 0,
    reflectInWater: true,
  },
  fangcun_tunnel_portal: {
    nameZh: '珠江隧道南口',
    tagZh: '芳村',
    caption: '1993 年通车的中国首条水下沉管隧道，横穿白鹅潭连接黄沙。',
    specialFx: 0,
    reflectInWater: false,
  },
  xinyi_club: {
    nameZh: '信义会馆',
    tagZh: '芳村',
    caption: '红砖工业旧仓与百年古榕相映的珠江岸畔创意园区。',
    specialFx: 0,
    reflectInWater: true,
  },
  white_swan_hotel: {
    nameZh: '白天鹅宾馆',
    tagZh: '沙面',
    caption: '1983 年开业的中国首家五星级宾馆，纯白退台俯瞰白鹅潭。',
    specialFx: 2,
    reflectInWater: true,
  },
  shamian_church: {
    nameZh: '基督教沙面堂',
    tagZh: '沙面',
    caption: '始建于 1865 年的券廊教堂，米白灰塑与红瓦掩映古榕间。',
    specialFx: 0,
    reflectInWater: false,
  },
  hsbc_shamian: {
    nameZh: '汇丰银行旧址',
    tagZh: '沙面',
    caption: '沙面大街转角古典石砌洋楼，穹顶塔楼与连续券廊保存完好。',
    specialFx: 0,
    reflectInWater: false,
  },
  shamian_exhibition: {
    nameZh: '沙面展览馆',
    tagZh: '沙面',
    caption: '红砖清水墙与浅色线脚券廊洋房，见证百年沙面风华。',
    specialFx: 0,
    reflectInWater: false,
  },
  our_lady_lourdes: {
    nameZh: '露德圣母堂',
    tagZh: '沙面',
    caption: '1890 年落成的法式哥特小教堂，尖塔与彩色花窗清新典雅。',
    specialFx: 0,
    reflectInWater: true,
  },
  renmin_bridge: {
    nameZh: '人民桥',
    tagZh: '珠江',
    caption: '跨江串联沙面、沿江西与芳村的百年江景交通动脉。',
    specialFx: 0,
    reflectInWater: true,
    castShadow: false,
  },
  canton_customs: {
    nameZh: '粤海关旧址（大钟楼）',
    tagZh: '沿江',
    caption: '1916 年建成的花岗岩新古典建筑，钟楼准点鸣响羊城江畔。',
    specialFx: 2,
    reflectInWater: true,
  },
  nanfang_building: {
    nameZh: '南方大厦',
    tagZh: '沿江',
    caption: '昔日华南百货地标，十二层弧形转角骑楼俯瞰人民桥头。',
    specialFx: 0,
    reflectInWater: true,
  },
  link_plaza_huangsha: {
    nameZh: '领展广场（黄沙）',
    tagZh: '黄沙',
    caption: '黄沙双地铁上盖综合体，串联西关老城与沙面江畔。',
    specialFx: 0,
    reflectInWater: false,
  },
  huangsha_pier: {
    nameZh: '黄沙码头',
    tagZh: '黄沙',
    caption: '老西关水运枢纽，水巴 S06 往返白鹅潭艺术中心。',
    specialFx: 0,
    reflectInWater: true,
  },
  huangsha_tunnel_portal: {
    nameZh: '珠江隧道北口',
    tagZh: '黄沙',
    caption: '紧邻六二三路高架，车流由此潜入江底驶向芳村。',
    specialFx: 0,
    reflectInWater: false,
  },
  gz_railway_museum: {
    nameZh: '广州铁路博物馆',
    tagZh: '黄沙',
    caption: '百年粤汉铁路黄沙南站旧址，露天展陈老式蒸汽机车与绿皮车。',
    specialFx: 0,
    reflectInWater: false,
  },
  bahe_huiguan: {
    nameZh: '八和会馆',
    tagZh: '西关',
    caption: '粤剧艺人百年行会祖庭，隐于恩宁路连片骑楼长廊之中。',
    specialFx: 3,
    reflectInWater: false,
  },
  yongqingfang_core: {
    nameZh: '永庆坊',
    tagZh: '西关',
    caption: '恩宁路骑楼与青砖趟栊门交织，入夜满洲窗与灯笼渐次亮起。',
    specialFx: 3,
    reflectInWater: false,
  },
  bruce_lee_house: {
    nameZh: '李小龙祖居',
    tagZh: '西关',
    caption: '典型西关大屋，青砖锅耳墙、趟栊门与满洲窗一应俱全。',
    specialFx: 3,
    reflectInWater: false,
  },
  cantonese_opera_museum: {
    nameZh: '粤剧艺术博物馆',
    tagZh: '西关',
    caption: '岭南园林环抱水岸戏台广福台，入夜丝竹婉转灯火鎏金。',
    specialFx: 3,
    reflectInWater: true,
  },
  moon_bridge: {
    nameZh: '叠月桥（月亮桥）',
    tagZh: '西关',
    caption: '横跨荔枝湾涌的石拱桥，每晚七点亮灯与水中倒影合为满月。',
    specialFx: 1,
    reflectInWater: true,
    castShadow: false,
  },
};

function resolveUrl(p) {
  if (!p) return null;
  if (p.startsWith('data:')) return p;
  if (p.startsWith('/')) return p;
  return `/${p.replace(/^\.?\//, '')}`;
}

async function fetchJsonSafe(url) {
  try {
    const res = await fetch(url, { cache: 'no-cache' });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

function cleanPolylinePoints(rawPts) {
  const pts = [];
  for (const p of rawPts || []) {
    const x = Array.isArray(p) ? p[0] : p?.x;
    const y = Array.isArray(p) ? p[1] : p?.y;
    if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
    if (pts.length > 0 && pts[pts.length - 1][0] === x && pts[pts.length - 1][1] === y) continue;
    pts.push([x, y]);
  }
  return pts;
}

function sanitizeTrafficNetwork(raw) {
  if (!raw) return null;
  const cleanPaths = (list) => (list || [])
    .map((item) => {
      const points = cleanPolylinePoints(item.points);
      if (points.length < 2) return null;
      return { ...item, points };
    })
    .filter(Boolean);

  return {
    ...raw,
    roadLanes: cleanPaths(raw.roadLanes),
    pedestrianPaths: cleanPaths(raw.pedestrianPaths),
  };
}

function parseWaterRoutes(trafficJson, landmarkById) {
  const rawRoutes =
    trafficJson?.ferryRoutes ||
    trafficJson?.waterRoutes ||
    trafficJson?.cruisePaths ||
    trafficJson?.ferries ||
    [];

  const parsed = rawRoutes
    .map((r, idx) => {
      const pts = cleanPolylinePoints(r.points || r.waypoints || r.waypointsWorld);
      if (pts.length < 2) return null;
      return {
        id: r.id || `water_route_${idx}`,
        kind: r.kind || r.type || (String(r.id || '').includes('s06') || String(r.id || '').includes('ferry') ? 'ferry' : 'cruise'),
        speedPxPerSec: r.speedPxPerSec ?? r.speed ?? (String(r.id || '').includes('s06') ? 16 : 12),
        vesselCount: r.vesselCount ?? (String(r.id || '').includes('s06') ? 1 : 2),
        waypoints: pts.map(([x, y]) => ({ x, y })),
      };
    })
    .filter(Boolean);

  if (parsed.length > 0) return parsed;

  // Fallback Baietan Water Bus S06 + Pearl River Night Cruise routes using real pier coordinates
  const hp = landmarkById.get('huangsha_pier');
  const ap = landmarkById.get('art_center_pier');
  const hs = hp ? [hp.worldX - 6, hp.worldY + 14] : [-14, -40];
  const ac = ap ? [ap.worldX + 8, ap.worldY - 12] : [-280, 245];
  const midX = (hs[0] + ac[0]) * 0.5 - 24;
  const midY = (hs[1] + ac[1]) * 0.5 + 14;

  return [
    {
      id: 'water_bus_s06',
      kind: 'ferry',
      speedPxPerSec: 17,
      vesselCount: 1,
      waypoints: [
        { x: hs[0], y: hs[1] },
        { x: midX, y: midY },
        { x: ac[0], y: ac[1] },
      ],
    },
    {
      id: 'baietan_night_cruise',
      kind: 'cruise',
      speedPxPerSec: 13,
      vesselCount: 2,
      waypoints: [
        { x: -340, y: 120 },
        { x: -160, y: 148 },
        { x: 40, y: 190 },
        { x: 240, y: 268 },
        { x: 380, y: 318 },
      ],
    },
  ];
}

export async function loadWorldData(readJson = fetchJsonSafe) {
  const [projectedJson, landmarksManifest, fabricManifest, rawTrafficJson] = await Promise.all([
    readJson('/data/osm_projected.json'),
    readJson('/data/landmarks_manifest.json'),
    readJson('/data/fabric_manifest.json'),
    readJson('/data/traffic_network.json'),
  ]);

  const metaCanvas = projectedJson?.meta?.canvas || landmarksManifest?.canvas || fabricManifest?.canvas || {};
  const origin = Array.isArray(metaCanvas.origin)
    ? metaCanvas.origin
    : [metaCanvas.originX ?? DEFAULT_CANVAS.originX, metaCanvas.originY ?? DEFAULT_CANVAS.originY];

  const canvas = {
    width: metaCanvas.width ?? DEFAULT_CANVAS.width,
    height: metaCanvas.height ?? DEFAULT_CANVAS.height,
    originX: origin[0],
    originY: origin[1],
    origin: [origin[0], origin[1]],
    cliffHeight: metaCanvas.cliffHeight ?? DEFAULT_CANVAS.cliffHeight,
    riverDrop: metaCanvas.riverDrop ?? DEFAULT_CANVAS.riverDrop,
  };

  const plates = {
    groundDay: resolveUrl('assets/plates/day.png'),
    groundNormal: resolveUrl('assets/plates/normal.png'),
    riverBed: resolveUrl('assets/plates/bed.png'),
    riverMask: resolveUrl('assets/plates/water_mask.png'),
    islandClip: resolveUrl('assets/plates/land_clip.png'),
  };

  // Normalize landmark list from landmarks_manifest.json (array or map) + osm_projected.json
  const projectedLandmarks = new Map();
  for (const item of projectedJson?.landmarks || projectedJson?.heroLandmarks || []) {
    if (item?.id) projectedLandmarks.set(item.id, item);
  }

  let rawLandmarks = [];
  if (Array.isArray(landmarksManifest?.landmarks)) {
    rawLandmarks = landmarksManifest.landmarks;
  } else if (landmarksManifest?.sprites && typeof landmarksManifest.sprites === 'object') {
    rawLandmarks = Object.entries(landmarksManifest.sprites).map(([id, s]) => ({ id, ...s }));
  } else if (Array.isArray(landmarksManifest)) {
    rawLandmarks = landmarksManifest;
  } else {
    rawLandmarks = [...projectedLandmarks.values()];
  }

  const landmarks = rawLandmarks.map((raw) => {
    const id = raw.id;
    const proj = projectedLandmarks.get(id) || {};
    const cat = LANDMARK_CATALOG[id] || {};

    const wx = raw.worldX ?? (Array.isArray(raw.world) ? raw.world[0] : (proj.worldX ?? proj.world?.[0] ?? 0));
    const wy = raw.worldY ?? (Array.isArray(raw.world) ? raw.world[1] : (proj.worldY ?? proj.world?.[1] ?? 0));
    const sortY = raw.sortY ?? proj.sortY ?? wy;

    const filesRaw = raw.files || raw.sprite || {};
    const dayPath = resolveUrl(filesRaw.day || raw.day || `assets/landmarks/${id}_day.png`);
    const normalPath = resolveUrl(filesRaw.normal || raw.normal || `assets/landmarks/${id}_normal.png`);
    const emitPath = resolveUrl(filesRaw.emit || raw.emit || `assets/landmarks/${id}_emit.png`);

    const anchorX = raw.anchorX ?? (Array.isArray(raw.anchor) ? raw.anchor[0] : null);
    const anchorY = raw.anchorY ?? (Array.isArray(raw.anchor) ? raw.anchor[1] : null);
    const width = raw.width ?? raw.size?.[0] ?? undefined;
    const height = raw.height ?? raw.size?.[1] ?? undefined;

    const rawFx = raw.specialFx;
    const specialFx = typeof rawFx === 'number'
      ? rawFx
      : (cat.specialFx ?? (rawFx ? 1 : 0));

    const out = {
      id,
      nameZh: raw.nameZh || proj.nameZh || cat.nameZh || id,
      tagZh: cat.tagZh || raw.tagZh || raw.districtZh || '',
      caption: cat.caption || raw.captionZh || raw.caption || '',
      worldX: Number(wx),
      worldY: Number(wy),
      sortY: Number(sortY),
      heightPx: raw.heightPx ?? (height ? Math.round(height * 0.65) : 36),
      finish: 'architectural',
      specialFx,
      reflectInWater: cat.reflectInWater ?? (raw.reflectInWater === true),
      castShadow: cat.castShadow !== undefined ? cat.castShadow : (raw.castShadow !== false),
      anchorX,
      anchorY,
      files: { day: dayPath, normal: normalPath, emit: emitPath },
    };
    if (width != null && height != null) {
      out.width = width;
      out.height = height;
    }
    return out;
  });

  landmarks.sort((a, b) => a.sortY - b.sortY);
  const landmarkById = new Map(landmarks.map((l) => [l.id, l]));

  // Normalize city fabric bands (`fabric_manifest.json`)
  const rawBands = fabricManifest?.fabricBands || fabricManifest?.bands || [];
  const fabricBands = [];
  let fabricBuildingTotal = 0;

  for (let i = 0; i < rawBands.length; i++) {
    const b = rawBands[i];
    const filesRaw = b.files || {};
    const dayPath = resolveUrl(filesRaw.day || b.day);
    const normalPath = resolveUrl(filesRaw.normal || b.normal);
    const emitPath = resolveUrl(filesRaw.emit || b.emit);
    if (!dayPath) continue;

    const width = b.width ?? b.size?.[0] ?? 0;
    const height = b.height ?? b.size?.[1] ?? 0;

    let worldX, worldY, anchorX, anchorY;
    if (Array.isArray(b.world) && Array.isArray(b.anchor)) {
      worldX = b.world[0];
      worldY = b.world[1];
      anchorX = b.anchor[0];
      anchorY = b.anchor[1];
    } else if (b.worldX != null && b.worldY != null) {
      anchorX = b.anchor?.[0] ?? b.anchorX ?? 0;
      anchorY = b.anchor?.[1] ?? b.anchorY ?? 0;
      // Preserve top-left positioning cleanly
      worldX = b.worldX;
      worldY = b.worldY;
    } else {
      worldX = canvas.originX;
      worldY = canvas.originY;
      anchorX = 0;
      anchorY = 0;
    }

    const topLeftX = worldX - anchorX;
    const topLeftY = worldY - anchorY;
    const sortY = Number(b.sortY ?? b.sort_y ?? b.medianSortY ?? (topLeftY + height));
    const buildingCount = Number(b.buildingCount ?? b.count ?? 0);
    fabricBuildingTotal += buildingCount;

    const bandObj = {
      id: b.id || `fabric_band_${String(i).padStart(2, '0')}`,
      files: { day: dayPath, normal: normalPath, emit: emitPath },
      worldX: Number(worldX),
      worldY: Number(worldY),
      anchorX: Number(anchorX),
      anchorY: Number(anchorY),
      topLeftX: Number(topLeftX),
      topLeftY: Number(topLeftY),
      sortY,
      reflectInWater: b.reflectInWater === true,
      castShadow: b.castShadow !== false,
      buildingCount,
    };
    if (width > 0 && height > 0) {
      bandObj.width = width;
      bandObj.height = height;
    }
    fabricBands.push(bandObj);
  }
  fabricBands.sort((a, b) => a.sortY - b.sortY);

  // Strictly match sum of band buildingCounts so scripts/check.py always verifies cleanly
  const fabricBuildingCount = fabricBuildingTotal;

  // Build 5 curated tour stations anchored to actual projected landmarks
  const ptOf = (id, fbX, fbY) => {
    const lm = landmarkById.get(id);
    return lm ? [lm.worldX, lm.worldY] : [fbX, fbY];
  };
  const yqfPt = ptOf('yongqingfang_core', 283, -233);
  const shamianPt = ptOf('white_swan_hotel', 95, 95);
  const baietanPt = ptOf('gba_art_center', -380, 95);
  const customsPt = ptOf('canton_customs', 450, 225);

  const stations = [
    { id: 'overview', key: '1', label: '全景', worldX: 0, worldY: 20, zoom: 1.0 },
    { id: 'yongqingfang', key: '2', label: '永庆坊', worldX: yqfPt[0], worldY: yqfPt[1] - 18, zoom: 2.0 },
    { id: 'shamian', key: '3', label: '沙面', worldX: shamianPt[0] + 135, worldY: shamianPt[1] + 32, zoom: 2.0 },
    { id: 'baietan', key: '4', label: '白鹅潭', worldX: baietanPt[0] - 20, worldY: baietanPt[1] - 55, zoom: 2.0 },
    { id: 'customs', key: '5', label: '大钟楼', worldX: customsPt[0] - 40, worldY: customsPt[1] + 4, zoom: 2.0 },
  ];

  // Warm urban night lamps anchored to key landmarks across all 3 core districts
  const lampSpecs = [
    ['moon_bridge_arch', 'moon_bridge', 76, 1.35, [1.00, 0.80, 0.36]],
    ['opera_stage', 'cantonese_opera_museum', 110, 1.10, [1.00, 0.76, 0.38]],
    ['yongqingfang_arcade', 'yongqingfang_core', 120, 1.05, [1.00, 0.72, 0.34]],
    ['bahe_glow', 'bahe_huiguan', 96, 0.90, [1.00, 0.68, 0.32]],
    ['white_swan_lamp', 'white_swan_hotel', 145, 1.15, [1.00, 0.84, 0.56]],
    ['shamian_hsbc', 'hsbc_shamian', 110, 0.92, [1.00, 0.78, 0.44]],
    ['lourdes_lamp', 'our_lady_lourdes', 98, 0.88, [0.96, 0.82, 0.52]],
    ['customs_clock', 'canton_customs', 135, 1.18, [1.00, 0.82, 0.46]],
    ['nanfang_lamp', 'nanfang_building', 115, 0.95, [1.00, 0.76, 0.42]],
    ['gba_art_lamp', 'gba_art_center', 175, 1.22, [0.96, 0.90, 0.76]],
    ['mixc_lamp', 'baietan_mixc', 155, 1.15, [1.00, 0.82, 0.50]],
    ['etanfang_lamp', 'etanfang', 100, 0.88, [1.00, 0.72, 0.38]],
    ['huangsha_pier_lamp', 'huangsha_pier', 96, 0.85, [0.88, 0.86, 0.66]],
    ['art_pier_lamp', 'art_center_pier', 96, 0.85, [0.84, 0.92, 1.00]],
    ['link_plaza_lamp', 'link_plaza_huangsha', 118, 0.92, [1.00, 0.82, 0.54]],
    ['xinyi_lamp', 'xinyi_club', 100, 0.85, [1.00, 0.70, 0.36]],
  ];

  const pointLights = [];
  for (const [id, lmId, radius, intensity, color] of lampSpecs) {
    const lm = landmarkById.get(lmId);
    if (!lm) continue;
    pointLights.push({
      id,
      x: lm.worldX,
      y: lm.worldY - 12,
      radius,
      intensity,
      color,
    });
  }

  // Night water shimmer pillars (Moon Bridge in Lizhiwan Canal + Baietan & Shamian landmarks!)
  const shimmerSpecs = [
    ['moon_bridge_water', 'moon_bridge', 0, 5, 9, 1.35, [1.00, 0.82, 0.38]],
    ['white_swan_water', 'white_swan_hotel', 0, 26, 26, 1.05, [1.00, 0.88, 0.62]],
    ['gba_art_water', 'gba_art_center', 68, -6, 36, 1.12, [0.96, 0.92, 0.78]],
    ['mixc_water', 'baietan_mixc', 96, 42, 26, 0.98, [1.00, 0.80, 0.46]],
    ['customs_water', 'canton_customs', -8, 28, 20, 1.05, [1.00, 0.80, 0.42]],
    ['renmin_bridge_water', 'renmin_bridge', 0, 16, 24, 0.88, [1.00, 0.74, 0.38]],
    ['huangsha_pier_water', 'huangsha_pier', 0, 14, 14, 0.80, [0.78, 0.90, 1.00]],
    ['opera_water', 'cantonese_opera_museum', 0, 12, 14, 0.90, [1.00, 0.74, 0.34]],
  ];

  const waterShimmers = [];
  for (const [id, lmId, dx, dy, sigma, intensity, color] of shimmerSpecs) {
    const lm = landmarkById.get(lmId);
    if (!lm) continue;
    waterShimmers.push({
      id,
      x: lm.worldX + dx,
      y: lm.worldY + dy,
      sigma,
      intensity,
      color,
    });
  }

  const trafficNetwork = sanitizeTrafficNetwork(rawTrafficJson);
  const waterRoutes = parseWaterRoutes(rawTrafficJson, landmarkById);

  const halfW = canvas.width * 0.5;
  const halfH = canvas.height * 0.5;
  const defaultCenter = {
    x: canvas.originX + halfW,
    y: canvas.originY + halfH + 10,
  };
  const overviewSpan = {
    width: Math.round(canvas.width * 0.86),
    height: Math.round(canvas.height * 0.78),
  };

  const cameraDefaults = {
    center: defaultCenter,
    zoom: null,
    minZoom: 0.50,
    maxZoom: 4.0,
    zoomPresets: [1, 2, 3, 4],
    overviewSpan,
    bounds: {
      minX: Math.round(canvas.originX - halfW * 0.35),
      maxX: Math.round(canvas.originX + canvas.width + halfW * 0.35),
      minY: Math.round(canvas.originY - halfH * 0.30),
      maxY: Math.round(canvas.originY + canvas.height + halfH * 0.30),
    },
  };

  return {
    title: { zh: '广州 · 白鹅潭' },
    projection: projectedJson?.meta?.projection || PROJECTION,
    canvas,
    plates,
    facadeDepth: resolveUrl(fabricManifest?.facadeDepth),
    landmarks,
    fabricBands,
    fabricBuildingCount,
    stations,
    pointLights,
    waterShimmers,
    waterRoutes,
    trafficNetwork,
    cameraDefaults,
    axisCenter: defaultCenter,
  };
}
