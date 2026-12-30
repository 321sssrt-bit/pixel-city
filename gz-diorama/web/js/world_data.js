/**
 * World & District Schema Loader for the Guangzhou Paper Diorama (OSM v2 + City Fabric).
 *
 * Strictly consumes `gz-diorama/data/world.json`, `gz-diorama/data/districts/central_axis.json`,
 * `gz-diorama/assets/iso/manifest.json`, and optional `fabricManifest` (`assets/iso/fabric/manifest.json`).
 */

export const TILE_W = 32;
export const TILE_H = 16;

export const DEFAULT_GRID = {
  width: 48,
  height: 50,
  tileW: 32,
  tileH: 16,
  center: [23.5, 24.5],
};

export const DEFAULT_CANVAS = {
  width: 1792,
  height: 1152,
  originX: -896,
  originY: -544,
  cliffHeight: 26,
  riverDrop: 5,
};

export function gridToWorld(gx, gy, grid = DEFAULT_GRID) {
  const cx = grid?.center?.[0] ?? 23.5;
  const cy = grid?.center?.[1] ?? 24.5;
  const hw = (grid?.tileW ?? TILE_W) * 0.5;
  const hh = (grid?.tileH ?? TILE_H) * 0.5;
  return {
    x: ((gx - cx) - (gy - cy)) * hw,
    y: ((gx - cx) + (gy - cy)) * hh,
  };
}

function resolveUrl(p) {
  if (!p) return null;
  if (p.startsWith('/')) return p;
  return `/${p.replace(/^\.?\//, '')}`;
}

function parseHexColor(hex) {
  if (!hex || typeof hex !== 'string') return null;
  const m = hex.trim().match(/^#?([0-9a-f]{6})$/i);
  if (!m) return null;
  const n = parseInt(m[1], 16);
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
}

function normalizeColor(col) {
  if (Array.isArray(col) && col.length >= 3) {
    const maxv = Math.max(col[0], col[1], col[2]);
    return maxv > 1.0 ? [col[0] / 255, col[1] / 255, col[2] / 255] : [col[0], col[1], col[2]];
  }
  if (typeof col === 'string') return parseHexColor(col);
  return null;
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

function parseWaypoints(obj, grid) {
  if (!obj) return [];
  if (Array.isArray(obj.waypointsWorld) && obj.waypointsWorld.length > 0) {
    return obj.waypointsWorld.map(([x, y]) => ({ x, y }));
  }
  if (Array.isArray(obj.waypoints) && obj.waypoints.length > 0) {
    return obj.waypoints.map((pt) => (Array.isArray(pt) ? { x: pt[0], y: pt[1] } : { x: pt.x, y: pt.y }));
  }
  if (Array.isArray(obj.waypointsGrid) && obj.waypointsGrid.length > 0) {
    return obj.waypointsGrid.map(([gx, gy]) => gridToWorld(gx, gy, grid));
  }
  return [];
}

// H5 sailing lanes with clearance for a 17 px hull on the painted river mask.
// The southern lane bends away from the tower promenade and Party Pier.
const RIVER_LANES = {
  pearl_cruise_eastbound: [[-590,56],[-470,91],[-340,130],[-220,186],[-95,236],[50,308]],
  pearl_cruise_westbound: [[40,339],[-50,286],[-105,263],[-235,207],[-365,145],[-495,100],[-610,73]],
};

export async function loadWorldData(readJson = fetchJsonSafe) {
  const [worldJson, manifestJson, trafficJson] = await Promise.all([
    readJson('/data/world.json'),
    readJson('/assets/iso/manifest.json'),
    readJson('/data/traffic_network.json'),
  ]);

  let districtJson = null;
  if (worldJson?.districts) {
    const active = worldJson.districts.find((d) => d.status === 'active') || worldJson.districts[0];
    if (active?.data) {
      districtJson = await readJson(resolveUrl(active.data));
    }
  }
  if (!districtJson) {
    districtJson = await readJson('/data/districts/central_axis.json');
  }
  if (!districtJson) {
    throw new Error('Unable to load /data/districts/central_axis.json');
  }

  const grid = {
    width: districtJson.grid?.width ?? DEFAULT_GRID.width,
    height: districtJson.grid?.height ?? DEFAULT_GRID.height,
    tileW: districtJson.grid?.tileW ?? DEFAULT_GRID.tileW,
    tileH: districtJson.grid?.tileH ?? DEFAULT_GRID.tileH,
    center: districtJson.grid?.center ?? DEFAULT_GRID.center,
  };

  const rawCanvas = districtJson.canvas || {};
  const canvas = {
    width: rawCanvas.width ?? DEFAULT_CANVAS.width,
    height: rawCanvas.height ?? DEFAULT_CANVAS.height,
    originX: rawCanvas.origin?.[0] ?? DEFAULT_CANVAS.originX,
    originY: rawCanvas.origin?.[1] ?? DEFAULT_CANVAS.originY,
    cliffHeight: rawCanvas.cliffHeight ?? DEFAULT_CANVAS.cliffHeight,
    riverDrop: rawCanvas.riverDrop ?? DEFAULT_CANVAS.riverDrop,
  };

  const manifestSprites = manifestJson?.sprites || {};

  const plates = {
    groundDay: resolveUrl(districtJson.plates?.groundDay || 'assets/iso/tiles/diorama_ground_day.png'),
    groundNormal: resolveUrl(districtJson.plates?.groundNormal || 'assets/iso/tiles/diorama_ground_n.png'),
    riverBed: resolveUrl(districtJson.plates?.riverBed || 'assets/iso/tiles/diorama_river_bed.png'),
    riverMask: resolveUrl(districtJson.plates?.riverMask || 'assets/iso/tiles/diorama_river_mask.png'),
    islandClip: resolveUrl(districtJson.plates?.islandClip || 'assets/iso/tiles/diorama_island_clip.png'),
  };

  // Optional OSM City Fabric manifest (depth-sorted context building bands)
  const fabricManifestPath = districtJson.fabricManifest || districtJson.fabric?.manifest || null;
  let fabricManifest = null;
  if (fabricManifestPath) {
    fabricManifest = await readJson(resolveUrl(fabricManifestPath));
  } else {
    // Also probe canonical path cleanly so fabric renders even before central_axis.json updates
    fabricManifest = await readJson('/assets/iso/fabric/manifest.json');
  }

  const fabricBands = [];
  let fabricBuildingTotal = 0;
  if (fabricManifest && Array.isArray(fabricManifest.bands)) {
    for (let i = 0; i < fabricManifest.bands.length; i++) {
      const b = fabricManifest.bands[i];
      const dayPath = resolveUrl(b.day || b.files?.day);
      const normalPath = resolveUrl(b.normal || b.files?.normal);
      const emitPath = resolveUrl(b.emit || b.files?.emit);
      if (!dayPath) continue;

      const width = b.width ?? 0;
      const height = b.height ?? 0;

      // Normalize both `{ world: [wx, wy], anchor: [ax, ay] }` and `{ worldX, worldY }` (top-left) formats
      let worldX, worldY, anchorX, anchorY;
      if (Array.isArray(b.world) && Array.isArray(b.anchor)) {
        worldX = b.world[0];
        worldY = b.world[1];
        anchorX = b.anchor[0];
        anchorY = b.anchor[1];
      } else if (b.worldX != null && b.worldY != null) {
        anchorX = b.anchor?.[0] ?? b.anchorX ?? 0;
        anchorY = b.anchor?.[1] ?? b.anchorY ?? 0;
        worldX = b.worldX + anchorX;
        worldY = b.worldY + anchorY;
      } else {
        worldX = canvas.originX;
        worldY = canvas.originY;
        anchorX = 0;
        anchorY = 0;
      }

      const topLeftX = worldX - anchorX;
      const topLeftY = worldY - anchorY;
      const sortY = b.sortY ?? b.sort_y ?? b.medianSortY ?? (topLeftY + height);
      const buildingCount = b.buildingCount ?? b.count ?? 0;
      fabricBuildingTotal += buildingCount;

      fabricBands.push({
        id: b.id || `band_${String(i).padStart(2, '0')}`,
        files: { day: dayPath, normal: normalPath, emit: emitPath },
        width,
        height,
        worldX,
        worldY,
        anchorX,
        anchorY,
        topLeftX,
        topLeftY,
        sortY,
        reflectInWater: b.reflectInWater === true,
        castShadow: b.castShadow !== false,
        buildingCount,
      });
    }
    fabricBands.sort((a, b) => a.sortY - b.sortY);
  }
  const fabricBuildingCount = fabricManifest?.totalBuildings ?? fabricManifest?.buildingCount ?? fabricBuildingTotal;

  // Landmarks — sort uniformly on `sortY` (exact world wy scale!) so landmarks interleave cleanly with fabricBands
  const landmarks = (districtJson.landmarks || []).map((raw) => {
    const id = raw.id;
    const man = manifestSprites[id] || null;
    const gx = raw.grid?.[0] ?? 22;
    const gy = raw.grid?.[1] ?? 24;
    const worldPos = Array.isArray(raw.world)
      ? { x: raw.world[0], y: raw.world[1] }
      : gridToWorld(gx, gy, grid);

    const dayPath = resolveUrl(man?.files?.day || raw.sprite?.day || `assets/iso/landmarks/${id}.png`);
    const normalPath = resolveUrl(man?.files?.normal || raw.sprite?.normal || `assets/iso/landmarks/${id}_n.png`);
    const emitPath = resolveUrl(man?.files?.emit || raw.sprite?.emit || `assets/iso/landmarks/${id}_emit.png`);

    const anchor = man?.anchor || raw.sprite?.anchor || null;
    const suggestedCanvas = raw.sprite?.suggestedCanvas || [112, 112];

    let specialFx = 0;
    if (raw.animation === 'canton_led_bands' || id === 'canton_tower') specialFx = 1;
    else if (raw.animation === 'haixinsha_sails' || id === 'haixinsha') specialFx = 2;

    const baseSortY = raw.sortY ?? worldPos.y;
    const sortY = baseSortY + (raw.sortBias || 0);

    return {
      id,
      nameZh: raw.nameZh || id,
      nameEn: raw.nameEn || '',
      caption: raw.captionZh || raw.captionEn || '',
      heightReal: raw.realHeightM ? `${raw.realHeightM} m` : '',
      heightPx: raw.scaledHeightPx || 40,
      gx,
      gy,
      fw: raw.footprint?.[0] ?? 2,
      fd: raw.footprint?.[1] ?? 2,
      worldX: worldPos.x,
      worldY: worldPos.y,
      sortY,
      zone: raw.zone || '',
      finish: 'architectural',
      specialFx,
      reflectInWater: raw.reflectInWater !== false,
      castShadow: raw.castShadow !== false,
      fallbackColor: raw.fallbackColor || '#B8C4CF',
      suggestedCanvas,
      anchorX: anchor?.[0] ?? null,
      anchorY: anchor?.[1] ?? null,
      files: { day: dayPath, normal: normalPath, emit: emitPath },
    };
  });

  landmarks.sort((a, b) => a.sortY - b.sortY);

  // Camera tour stations (1-5) — snap close-up stations (2-5) to exact integer 2.0x for razor-sharp pixels
  const stations = (districtJson.cameraPresets || []).map((p, idx) => {
    let z = p.zoom ?? 2.0;
    if (idx > 0 && z >= 1.5 && z <= 2.4) z = 2.0;
    return {
      id: p.id || `station_${idx + 1}`,
      key: p.key || String(idx + 1),
      label: p.labelZh || p.labelEn || `站点 ${idx + 1}`,
      worldX: p.center?.[0] ?? 0,
      worldY: p.center?.[1] ?? 0,
      zoom: z,
    };
  });

  // Night lamps
  const pointLights = (districtJson.nightLamps || []).map((l) => {
    const wp = Array.isArray(l.world) ? { x: l.world[0], y: l.world[1] } : gridToWorld(l.grid?.[0] ?? 22, l.grid?.[1] ?? 24, grid);
    return {
      id: l.id,
      x: wp.x,
      y: wp.y - 16,
      radius: l.radius ?? 96,
      intensity: l.intensity ?? 1.0,
      color: normalizeColor(l.color) || [1.0, 0.78, 0.42],
    };
  });

  // Water shimmer anchors
  const defaultShimmerColors = [
    [0.74, 0.94, 1.0],
    [0.44, 0.90, 1.0],
    [1.0, 0.80, 0.44],
    [0.72, 0.95, 1.0],
    [1.0, 0.46, 0.76],
  ];
  const waterShimmers = (districtJson.waterShimmerAnchors || []).map((s, i) => ({
    id: s.id,
    x: s.world?.[0] ?? 0,
    y: s.world?.[1] ?? 0,
    sigma: s.sigma ?? 20,
    intensity: s.intensity ?? 1.0,
    color: normalizeColor(s.color) || defaultShimmerColors[i % defaultShimmerColors.length],
  }));

  // Animated Pearl River night cruise boats & Haizhu Tram (exact world px/sec speed)
  const cruisePaths = (districtJson.animations?.cruisePaths || []).map((cp, idx) => ({
    id: cp.id || `cruise_${idx}`,
    speedPxPerSec: cp.speedPxPerSec ?? cp.speedWorldPxPerSec ?? ((cp.speedTilesPerSec || 0.48) * 28),
    accent: idx === 0 ? 'gold' : 'cyan',
    waypoints: RIVER_LANES[cp.id]?.map(([x, y]) => ({ x, y })) ?? parseWaypoints(cp, grid),
  })).filter((cp) => cp.waypoints.length >= 2);

  const tramRaw = districtJson.animations?.tramTrack || null;
  const tramPts = parseWaypoints(tramRaw, grid);
  const tramTrack = (tramRaw && tramPts.length >= 2) ? {
    id: tramRaw.id || 'haizhu_tram',
    speedPxPerSec: tramRaw.speedPxPerSec ?? tramRaw.speedWorldPxPerSec ?? ((tramRaw.speedTilesPerSec || 0.72) * 28),
    waypoints: tramPts,
  } : null;

  // Planned neighboring Guangzhou districts + cartographic hints from world.json
  const plannedDistricts = (worldJson?.districts || [])
    .filter((d) => d.status !== 'active')
    .map((d) => ({
      id: d.id,
      nameZh: d.nameZh || d.id,
      worldX: d.worldOffset?.[0] ?? 0,
      worldY: d.worldOffset?.[1] ?? 0,
      footprintHint: Array.isArray(d.footprintHint) ? d.footprintHint : [],
    }));

  const cartographicHints = worldJson?.cartographicHints || {
    riverContinuationWest: [],
    riverContinuationEast: [],
    axisMeridianLine: null,
  };

  // Dynamic pan bounds & overview framing scaled automatically to canvas dimensions
  const halfW = canvas.width * 0.5;
  const halfH = canvas.height * 0.5;
  const defaultCenter = {
    x: worldJson?.camera?.defaultCenter?.[0] ?? (canvas.originX + halfW),
    y: worldJson?.camera?.defaultCenter?.[1] ?? (canvas.originY + halfH - 20),
  };
  const overviewSpan = {
    width: Math.round(canvas.width * 0.85),
    height: Math.round(canvas.height * 0.76),
  };

  const cameraDefaults = {
    center: defaultCenter,
    zoom: worldJson?.camera?.defaultZoom ?? null,
    minZoom: worldJson?.camera?.minZoom ?? 0.50,
    maxZoom: worldJson?.camera?.maxZoom ?? 4.0,
    zoomPresets: Array.isArray(worldJson?.camera?.zoomPresets) ? worldJson.camera.zoomPresets : [1, 2, 3, 4],
    overviewSpan,
    bounds: worldJson?.camera?.panBounds || {
      minX: Math.round(canvas.originX - halfW * 0.45),
      maxX: Math.round(canvas.originX + canvas.width + halfW * 0.45),
      minY: Math.round(canvas.originY - halfH * 0.35),
      maxY: Math.round(canvas.originY + canvas.height + halfH * 0.35),
    },
  };

  return {
    title: worldJson?.title || { zh: '广州 · 新中轴' },
    grid,
    canvas,
    plates,
    landmarks,
    fabricBands,
    fabricBuildingCount,
    stations,
    pointLights,
    waterShimmers,
    cruisePaths,
    tramTrack,
    trafficNetwork: trafficJson,
    plannedDistricts,
    cartographicHints,
    cameraDefaults,
    axisCenter: defaultCenter,
  };
}
