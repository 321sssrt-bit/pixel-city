/**
 * Crisp isometric pixel-art procedural fallback generator for the Guangzhou Paper Diorama.
 *
 * Uses the EXACT locked projection (`48x50`, `center=[23.5,24.5]`, `1152x768`, `origin=[-608,-368]`)
 * and exact `suggestedCanvas` + `anchor` dimensions from `central_axis.json`.
 *
 * Automatically bypassed on a per-asset basis as soon as real artist PNGs appear in `gz-diorama/assets/iso/`.
 */

const PAL = {
  ink: [59, 40, 32],            // #3B2820
  limestoneHi: [239, 233, 216], // #EFE9D8
  limestoneMid: [214, 204, 182],// #D6CCB6
  limestoneShd: [158, 147, 123],// #9E937B
  earthHi: [184, 164, 126],     // #B8A47E
  earthMid: [150, 126, 98],
  earthShd: [112, 90, 72],
  grassSun: [148, 182, 102],
  grassMid: [108, 152, 82],
  grassShd: [76, 118, 66],
  roadMid: [146, 142, 134],
  roadShd: [114, 112, 108],
  roadLine: [232, 224, 204],
  plazaHi: [234, 227, 208],
  plazaMid: [214, 204, 184],
  riverBedDeep: [44, 96, 112],
  riverBedMid: [66, 128, 140],
  riverBedShoal: [154, 164, 136],
  riverCutTop: [96, 178, 192],
  riverCutMid: [54, 123, 152],
  riverCutDeep: [34, 82, 108],
  steelLight: [184, 196, 207],
  steelMid: [130, 144, 158],
  steelDark: [86, 97, 110],
  glassHi: [139, 187, 212],
  glassMid: [110, 144, 168],
  citicTeal: [92, 183, 184],
  ctfWarm: [217, 194, 172],
  ctfWarmShd: [168, 146, 128],
  mahogany: [122, 58, 46],
  mahoganyDk: [82, 38, 32],
  copperHi: [196, 115, 59],
  charcoal: [68, 74, 84],
  charcoalHi: [96, 104, 116],
  ivory: [240, 236, 224],
  ivoryShd: [204, 198, 184],
  terracotta: [201, 111, 83],
  brick: [168, 91, 73],
  brickShd: [122, 64, 52],
  kapokHi: [238, 122, 104],
  emitGold: [255, 212, 106],
  emitAmber: [248, 162, 64],
  emitWarm: [255, 236, 176],
  emitCyan: [112, 234, 255],
  emitIce: [216, 246, 255],
  emitRose: [255, 92, 168],
  emitViolet: [168, 114, 255],
  emitRed: [255, 86, 74],
};

function packNorm(nx, ny, nz) {
  const len = Math.hypot(nx, ny, nz) || 1;
  return [
    Math.round(((nx / len) * 0.5 + 0.5) * 255),
    Math.round(((ny / len) * 0.5 + 0.5) * 255),
    Math.round(((nz / len) * 0.5 + 0.5) * 255),
  ];
}

const N_TOP = packNorm(0.0, 0.78, 0.62);
const N_SW = packNorm(-0.66, 0.06, 0.75);
const N_SE = packNorm(0.66, 0.06, 0.75);
const N_ROOF_SW = packNorm(-0.46, 0.62, 0.63);
const N_ROOF_SE = packNorm(0.46, 0.62, 0.63);
const N_GROUND = packNorm(0.0, 0.84, 0.54);

class PixelBuf {
  constructor(w, h) {
    this.w = w;
    this.h = h;
    this.data = new Uint8ClampedArray(w * h * 4);
  }
  set(x, y, rgb, a = 255) {
    const ix = Math.floor(x), iy = Math.floor(y);
    if (ix < 0 || iy < 0 || ix >= this.w || iy >= this.h) return;
    const i = (iy * this.w + ix) * 4;
    this.data[i] = rgb[0];
    this.data[i + 1] = rgb[1];
    this.data[i + 2] = rgb[2];
    this.data[i + 3] = a;
  }
  clear(x, y) {
    const ix = Math.floor(x), iy = Math.floor(y);
    if (ix < 0 || iy < 0 || ix >= this.w || iy >= this.h) return;
    this.data[(iy * this.w + ix) * 4 + 3] = 0;
  }
  alpha(x, y) {
    const ix = Math.floor(x), iy = Math.floor(y);
    if (ix < 0 || iy < 0 || ix >= this.w || iy >= this.h) return 0;
    return this.data[(iy * this.w + ix) * 4 + 3];
  }
  line(x0, y0, x1, y1, rgb) {
    let ix0 = Math.round(x0), iy0 = Math.round(y0);
    const ix1 = Math.round(x1), iy1 = Math.round(y1);
    const dx = Math.abs(ix1 - ix0), dy = Math.abs(iy1 - iy0);
    const sx = ix0 < ix1 ? 1 : -1, sy = iy0 < iy1 ? 1 : -1;
    let err = dx - dy;
    while (true) {
      this.set(ix0, iy0, rgb, 255);
      if (ix0 === ix1 && iy0 === iy1) break;
      const e2 = 2 * err;
      if (e2 > -dy) { err -= dy; ix0 += sx; }
      if (e2 < dx) { err += dx; iy0 += sy; }
    }
  }
  toCanvas() {
    const c = document.createElement('canvas');
    c.width = this.w;
    c.height = this.h;
    c.getContext('2d').putImageData(new ImageData(this.data, this.w, this.h), 0, 0);
    return c;
  }
}

class TripleSprite {
  constructor(w, h, anchorX, anchorY) {
    this.w = w;
    this.h = h;
    this.anchorX = Math.floor(anchorX);
    this.anchorY = Math.floor(anchorY);
    this.day = new PixelBuf(w, h);
    this.norm = new PixelBuf(w, h);
    this.emit = new PixelBuf(w, h);
  }
  put(x, y, rgb, nrm = N_TOP, em = null) {
    this.day.set(x, y, rgb, 255);
    this.norm.set(x, y, nrm, 255);
    if (em) this.emit.set(x, y, em, 255);
  }
  proj(ox, oy, u, v, z = 0) {
    return [ox + Math.round(u - v), oy + Math.floor((u + v) * 0.5) - Math.round(z)];
  }
  box(ox, oy, u0, v0, u1, v1, z0, z1, opts = {}) {
    const cTop = opts.top || PAL.ivory;
    const cSW = opts.sw || PAL.steelLight;
    const cSE = opts.se || PAL.steelMid;
    const winColor = opts.winColor || null;
    const winEmit = opts.winEmit || null;
    const bandStep = opts.bandStep || 5;
    const mullionStep = opts.mullionStep || 4;

    for (let u = u0; u <= u1; u++) {
      const sx = ox + Math.round(u - v1);
      const syBase = oy + Math.floor((u + v1) * 0.5);
      for (let z = z0; z <= z1; z++) {
        const sy = syBase - z;
        let col = cSW, em = null;
        if (winColor && z > z0 + 2 && z < z1 - 1 && u > u0 && u < u1) {
          if ((z % bandStep !== 0) && (u % mullionStep !== 0)) {
            col = winColor;
            if (winEmit) {
              const h = Math.sin(u * 12.9898 + z * 78.233) * 43758.5453;
              if (h - Math.floor(h) > (opts.emitDensity ?? 0.42)) em = winEmit;
            }
          }
        }
        this.put(sx, sy, col, N_SW, em);
      }
    }
    for (let v = v0; v <= v1; v++) {
      const sx = ox + Math.round(u1 - v);
      const syBase = oy + Math.floor((u1 + v) * 0.5);
      for (let z = z0; z <= z1; z++) {
        const sy = syBase - z;
        let col = cSE, em = null;
        if (winColor && z > z0 + 2 && z < z1 - 1 && v > v0 && v < v1) {
          if ((z % bandStep !== 0) && (v % mullionStep !== 0)) {
            col = [Math.max(20, winColor[0] - 22), Math.max(20, winColor[1] - 20), Math.max(20, winColor[2] - 14)];
            if (winEmit) {
              const h = Math.sin(v * 19.13 + z * 61.7) * 43758.5453;
              if (h - Math.floor(h) > (opts.emitDensity ?? 0.45)) em = winEmit;
            }
          }
        }
        this.put(sx, sy, col, N_SE, em);
      }
    }
    for (let u = u0; u <= u1; u++) {
      for (let v = v0; v <= v1; v++) {
        const [sx, sy] = this.proj(ox, oy, u, v, z1);
        const isEdge = (u === u0 || v === v0 || u === u1 || v === v1);
        this.put(sx, sy, isEdge && opts.rimColor ? opts.rimColor : cTop, N_TOP, isEdge && opts.crownEmit ? opts.crownEmit : null);
      }
    }
  }
  finalize() {
    const w = this.w, h = this.h;
    const out = [];
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        if (this.day.alpha(x, y) === 0) {
          if (
            this.day.alpha(x - 1, y) > 0 ||
            this.day.alpha(x + 1, y) > 0 ||
            this.day.alpha(x, y - 1) > 0 ||
            this.day.alpha(x, y + 1) > 0
          ) {
            out.push([x, y]);
          }
        }
      }
    }
    for (const [x, y] of out) {
      this.day.set(x, y, PAL.ink, 255);
      this.norm.set(x, y, N_TOP, 255);
    }
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        if (this.day.alpha(x, y) === 0) this.emit.clear(x, y);
      }
    }
    return {
      day: this.day.toCanvas(),
      normal: this.norm.toCanvas(),
      emit: this.emit.toCanvas(),
      width: this.w,
      height: this.h,
      anchorX: this.anchorX,
      anchorY: this.anchorY,
      hasEmit: true,
      hasNormal: true,
      isFallback: true,
    };
  }
}

// ---------------------------------------------------------------------------
// 1. Organic 48x50 Guangzhou Map-Slice Terrain Plates (1152x768)
// ---------------------------------------------------------------------------

function smin(a, b, k) {
  const h = Math.max(k - Math.abs(a - b), 0) / k;
  return Math.min(a, b) - h * h * k * 0.25;
}

function sdCapsule(px, py, ax, ay, bx, by, r) {
  const pax = px - ax, pay = py - ay;
  const bax = bx - ax, bay = by - ay;
  const h = Math.max(0, Math.min(1, (pax * bax + pay * bay) / (bax * bax + bay * bay || 1)));
  return Math.hypot(pax - bax * h, pay - bay * h) - r;
}

function sdEllipse(px, py, cx, cy, rx, ry) {
  const dx = (px - cx) / rx, dy = (py - cy) / ry;
  return (Math.hypot(dx, dy) - 1) * Math.min(rx, ry);
}

function guangzhouIslandSDF(gx, gy) {
  const northSpine = sdCapsule(gx, gy, 22, 2.5, 22, 16, 6.2);
  const tianheLobe = sdEllipse(gx, gy, 22, 15, 9.6, 3.6);
  const cbdCore = sdEllipse(gx, gy, 22, 24.5, 11.4, 7.2);
  const riverWest = sdCapsule(gx, gy, 3.2, 34.5, 22, 34.5, 4.4);
  const riverEast = sdCapsule(gx, gy, 22, 34.5, 44.5, 35.6, 4.8);
  const partyPierLobe = sdEllipse(gx, gy, 40.5, 38.2, 6.0, 2.6);
  const southPromontory = sdCapsule(gx, gy, 22, 37.5, 22.5, 45.8, 6.4);

  let d = smin(northSpine, tianheLobe, 2.4);
  d = smin(d, cbdCore, 2.6);
  d = smin(d, riverWest, 2.8);
  d = smin(d, riverEast, 2.8);
  d = smin(d, partyPierLobe, 2.0);
  d = smin(d, southPromontory, 2.6);

  const wobble = 0.28 * Math.sin(gx * 0.55 + gy * 0.35) + 0.16 * Math.cos(gx * 0.9 - gy * 0.7);
  return d + wobble;
}

function pearlRiverSDF(gx, gy) {
  const centerY = 34.8 - 1.15 * Math.sin((gx - 18) * 0.115) + 0.45 * Math.cos((gx - 24) * 0.18);
  const halfW = 3.25 + 0.45 * Math.sin((gx - 10) * 0.14);
  let d = Math.abs(gy - centerY) - halfW;
  const ersha = sdEllipse(gx, gy, 10.6, 33.1, 5.2, 1.35);
  d = Math.max(d, -ersha);
  const haixinsha = sdEllipse(gx, gy, 22.0, 33.2, 4.1, 1.22);
  d = Math.max(d, -haixinsha);
  return d;
}

export function generateFallbackTerrain(canvasCfg, gridConfig) {
  const W = canvasCfg.width;
  const H = canvasCfg.height;
  const ox = canvasCfg.originX;
  const oy = canvasCfg.originY;
  const cliffH = canvasCfg.cliffHeight || 22;
  const riverDrop = canvasCfg.riverDrop || 4;
  const cx = gridConfig?.center?.[0] ?? 23.5;
  const cy = gridConfig?.center?.[1] ?? 24.5;

  const groundDay = new PixelBuf(W, H);
  const groundN = new PixelBuf(W, H);
  const riverBed = new PixelBuf(W, H);
  const riverMask = new PixelBuf(W, H);
  const islandClip = new PixelBuf(W, H);

  const inTop = new Uint8Array(W * H);
  const isWater = new Uint8Array(W * H);
  const isWaterRaw = new Uint8Array(W * H);

  for (let py = 0; py < H; py++) {
    const wy = oy + py;
    for (let px = 0; px < W; px++) {
      const wx = ox + px;
      const u = wx / 16;
      const v = wy / 8;
      const gx = 0.5 * (v + u) + cx;
      const gy = 0.5 * (v - u) + cy;
      if (guangzhouIslandSDF(gx, gy) <= 0) {
        const idx = py * W + px;
        inTop[idx] = 1;
        islandClip.set(px, py, [255, 255, 255], 255);
        if (pearlRiverSDF(gx, gy) < 0) isWaterRaw[idx] = 1;
      }
    }
  }

  for (let py = 0; py < H; py++) {
    for (let px = 0; px < W; px++) {
      const idx = py * W + px;
      if (isWaterRaw[idx]) {
        const upY = Math.max(0, py - riverDrop);
        if (isWaterRaw[upY * W + px] || !inTop[upY * W + px]) {
          isWater[idx] = 1;
          riverMask.set(px, py, [255, 255, 255], 255);
        }
      }
    }
  }

  for (let py = 0; py < H; py++) {
    const wy = oy + py;
    for (let px = 0; px < W; px++) {
      const idx = py * W + px;
      if (!isWaterRaw[idx]) continue;
      const wx = ox + px;
      const gx = 0.5 * (wy / 8 + wx / 16) + cx;
      const gy = 0.5 * (wy / 8 - wx / 16) + cy;
      const rDist = -pearlRiverSDF(gx, gy);
      const grain = Math.sin(px * 0.25 + py * 0.17) * 0.5 + 0.5;
      const col = rDist < 0.7 ? PAL.riverBedShoal : (rDist < 1.6 && grain > 0.52 ? PAL.riverBedMid : PAL.riverBedDeep);
      riverBed.set(px, py, col, 255);
    }
  }

  for (let py = 0; py < H; py++) {
    const wy = oy + py;
    for (let px = 0; px < W; px++) {
      const idx = py * W + px;
      if (!inTop[idx] || isWater[idx]) continue;

      if (isWaterRaw[idx] && !isWater[idx]) {
        groundDay.set(px, py, (py % 2 === 0) ? PAL.limestoneMid : PAL.limestoneShd, 255);
        groundN.set(px, py, N_SW, 255);
        continue;
      }

      const wx = ox + px;
      const gx = 0.5 * (wy / 8 + wx / 16) + cx;
      const gy = 0.5 * (wy / 8 - wx / 16) + cy;
      const dither = ((px + py) & 1) === 0;
      const patch = Math.sin(gx * 1.1 + gy * 0.7) * 0.5 + 0.5;

      let col = dither ? PAL.plazaHi : PAL.plazaMid;
      const isRoad =
        Math.abs(gy - 6.2) < 0.55 ||
        Math.abs(gy - 13.0) < 0.55 ||
        Math.abs(gy - 19.0) < 0.72 ||
        Math.abs(gy - 30.2) < 0.55 ||
        (Math.abs(gy - 38.0) < 0.55 && gx > 5 && gx < 43) ||
        (Math.abs(gx - 17.2) < 0.42 && gy > 18 && gy < 30.5) ||
        (Math.abs(gx - 26.8) < 0.42 && gy > 18 && gy < 30.5);
      const isTramTrack = Math.abs(gy - 38.5) < 0.36 && gx >= 24 && gx <= 43.5;
      const isTianhePark = Math.abs(gx - 22) < 5.2 && gy >= 7.0 && gy <= 12.2;
      const isParcGreen = Math.abs(gx - 22) < 2.4 && gy >= 13.8 && gy <= 16.4;
      const isFlowerSquare = Math.abs(gx - 22) < 2.2 && gy >= 19.8 && gy <= 29.6;
      const isErsha = sdEllipse(gx, gy, 10.6, 33.1, 5.1, 1.35) < 0;
      const isHaixinsha = sdEllipse(gx, gy, 22.0, 33.2, 4.0, 1.2) < 0;
      const isSouthPark = Math.abs(gx - 22.5) < 3.6 && gy >= 39.2 && gy <= 46.8;
      const isArtPool = sdEllipse(gx, gy, 23.0, 45.2, 2.3, 1.55) < 0;

      if (isArtPool) {
        col = dither ? [107, 184, 199] : [88, 166, 184];
      } else if (isTramTrack) {
        col = dither ? PAL.grassSun : PAL.grassMid;
      } else if (isRoad) {
        col = dither ? PAL.roadMid : PAL.roadShd;
        if ((Math.abs(gy - 19.0) < 0.14 || Math.abs(gy - 30.2) < 0.14 || Math.abs(gy - 38.0) < 0.14) && (Math.floor(gx * 2) % 2 === 0)) {
          col = PAL.roadLine;
        }
      } else if (isHaixinsha) {
        col = (Math.abs(gy - 33.2) < 0.45) ? [94, 140, 168] : PAL.limestoneHi;
      } else if (isErsha || isTianhePark || isParcGreen || isFlowerSquare || isSouthPark) {
        if (isFlowerSquare && Math.abs(gx - 22) < 0.62) {
          col = dither ? PAL.plazaHi : PAL.limestoneMid;
        } else {
          col = patch > 0.56 ? PAL.grassSun : (patch > 0.25 ? PAL.grassMid : PAL.grassShd);
        }
      } else {
        const blockLine = (Math.abs(gx - Math.round(gx)) < 0.08 || Math.abs(gy - Math.round(gy)) < 0.08);
        col = blockLine ? PAL.limestoneMid : (patch > 0.5 ? PAL.plazaHi : PAL.limestoneHi);
      }

      const rDist = pearlRiverSDF(gx, gy);
      if (rDist >= 0 && rDist < 0.42) col = PAL.limestoneHi;

      groundDay.set(px, py, col, 255);
      groundN.set(px, py, N_GROUND, 255);
    }
  }

  for (let px = 0; px < W; px++) {
    for (let py = 0; py < H - 1; py++) {
      const idx = py * W + px;
      if (!inTop[idx] || inTop[(py + 1) * W + px]) continue;

      let yLeft = py, yRight = py;
      for (let d = -6; d <= 6; d++) {
        const ly = py + d;
        if (px > 1 && ly >= 0 && ly < H - 1 && inTop[ly * W + (px - 2)] && !inTop[(ly + 1) * W + (px - 2)]) yLeft = ly;
        if (px < W - 2 && ly >= 0 && ly < H - 1 && inTop[ly * W + (px + 2)] && !inTop[(ly + 1) * W + (px + 2)]) yRight = ly;
      }
      const isSunlitSW = yRight >= yLeft;
      const cliffNorm = isSunlitSW ? N_SW : N_SE;
      const riverMouth = isWater[idx] === 1;

      for (let dy = 1; dy <= cliffH; dy++) {
        const cy2 = py + dy;
        if (cy2 >= H || inTop[cy2 * W + px]) break;
        let col;
        if (riverMouth) {
          col = dy <= 2 ? PAL.riverCutTop : (dy <= 10 ? (((px + dy) % 3 === 0) ? PAL.riverCutTop : PAL.riverCutMid) : PAL.riverCutDeep);
        } else {
          col = dy <= 3 ? (isSunlitSW ? PAL.limestoneHi : PAL.limestoneMid)
            : dy <= 8 ? (isSunlitSW ? PAL.limestoneMid : PAL.limestoneShd)
            : dy <= 14 ? (isSunlitSW ? PAL.earthHi : PAL.earthMid)
            : (isSunlitSW ? PAL.earthMid : PAL.earthShd);
          if (dy === 4 || dy === 9 || dy === 15) {
            col = [Math.max(30, col[0] - 18), Math.max(25, col[1] - 16), Math.max(20, col[2] - 14)];
          }
        }
        groundDay.set(px, cy2, col, 255);
        groundN.set(px, cy2, cliffNorm, 255);
      }
    }
  }

  const outlinePts = [];
  for (let y = 1; y < H - 1; y++) {
    for (let x = 1; x < W - 1; x++) {
      const opaque = groundDay.alpha(x, y) > 0 || isWater[y * W + x] === 1;
      if (!opaque) {
        if (
          groundDay.alpha(x - 1, y) > 0 || groundDay.alpha(x + 1, y) > 0 ||
          groundDay.alpha(x, y - 1) > 0 || groundDay.alpha(x, y + 1) > 0 ||
          isWater[y * W + (x - 1)] === 1 || isWater[y * W + (x + 1)] === 1 ||
          isWater[(y - 1) * W + x] === 1 || isWater[(y + 1) * W + x] === 1
        ) {
          outlinePts.push([x, y]);
        }
      }
    }
  }
  for (const [x, y] of outlinePts) {
    groundDay.set(x, y, PAL.ink, 255);
    groundN.set(x, y, N_GROUND, 255);
  }

  return {
    groundDay: groundDay.toCanvas(),
    groundNormal: groundN.toCanvas(),
    riverBed: riverBed.toCanvas(),
    riverMask: riverMask.toCanvas(),
    islandClip: islandClip.toCanvas(),
    width: W,
    height: H,
  };
}

// ---------------------------------------------------------------------------
// 2. Fallback Landmark Sprites (aligned to central_axis.json IDs & anchors)
// ---------------------------------------------------------------------------

function buildCantonTower(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  const cx = ax, baseY = ay - 12;
  for (let z = 0; z < 8; z++) {
    for (let dx = -22; dx <= 22; dx++) {
      for (let dy = -11; dy <= 11; dy++) {
        if ((dx * dx) / 484 + (dy * dy) / 121 <= 1) {
          s.put(cx + dx, baseY + dy - z, z === 7 ? PAL.limestoneHi : (dx < 0 ? PAL.limestoneMid : PAL.limestoneShd), dx < 0 ? N_SW : N_SE);
        }
      }
    }
  }
  const bodyH = 136;
  for (let z = 6; z <= bodyH; z++) {
    const t = (z - 6) / (bodyH - 6);
    const waist = t - 0.62;
    const rx = 6.2 + 12.2 * waist * waist * 2.6 + (1 - t) * 4.2;
    const ry = rx * 0.48;
    const sy = baseY - z;
    const coreRx = rx * 0.64;
    for (let dx = -Math.ceil(coreRx); dx <= Math.ceil(coreRx); dx++) {
      const nx = dx / Math.max(coreRx, 1);
      s.put(cx + dx, sy, nx < -0.15 ? PAL.steelMid : PAL.steelDark, packNorm(nx * 0.72, 0.14, Math.sqrt(Math.max(0.1, 1 - nx * nx * 0.52))));
    }
    const bandEmit = [PAL.emitRose, PAL.emitViolet, PAL.emitCyan, PAL.emitGold][Math.floor(z / 12) % 4];
    const isRing = (z % 6 === 0);
    for (let i = 0; i < 16; i++) {
      for (const ang of [(i / 16) * Math.PI * 2 + t * 2.3, (i / 16) * Math.PI * 2 - t * 2.3]) {
        if (Math.sin(ang) < -0.25) continue;
        const px = cx + Math.round(Math.cos(ang) * rx);
        const py = sy + Math.round(Math.sin(ang) * ry * 0.35);
        const em = (isRing || (z % 3 === 0 && Math.abs(Math.cos(ang)) < 0.85)) ? bandEmit : null;
        s.put(px, py, Math.cos(ang) < 0.15 ? PAL.steelLight : PAL.steelMid, packNorm(Math.cos(ang) * 0.75, 0.18, 0.64), em);
      }
    }
  }
  for (let dx = -12; dx <= 12; dx++) {
    const tiltY = Math.round(dx * 0.18);
    s.put(cx + dx, baseY - 139 + tiltY, PAL.ivory, N_TOP, PAL.emitIce);
    s.put(cx + dx, baseY - 138 + tiltY, PAL.glassHi, N_SW, PAL.emitGold);
  }
  for (let z = 140; z <= 184; z++) {
    const w = z < 156 ? 2 : 1;
    for (let dx = -w + 1; dx <= w - 1; dx++) {
      s.put(cx + dx, baseY - z, PAL.ivory, N_TOP, (z % 8 === 0) ? PAL.emitIce : (z >= 182 ? PAL.emitRed : null));
    }
  }
  s.put(cx, baseY - 185, PAL.kapokHi, N_TOP, PAL.emitRed);
  return s.finalize();
}

function buildCTFEast(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  const ox = ax, oy = ay - 30;
  const opts = {
    top: PAL.limestoneHi, sw: PAL.ctfWarm, se: PAL.ctfWarmShd, winColor: PAL.glassMid,
    winEmit: PAL.emitGold, crownEmit: PAL.emitWarm, rimColor: PAL.ivory, bandStep: 5, mullionStep: 3, emitDensity: 0.36,
  };
  s.box(ox, oy, 0, 0, 26, 26, 0, 74, opts);
  s.box(ox, oy, 2, 0, 24, 22, 74, 108, opts);
  s.box(ox, oy, 4, 2, 22, 18, 108, 134, opts);
  s.box(ox, oy, 6, 4, 20, 16, 134, 148, opts);
  return s.finalize();
}

function buildIFCWest(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  const cx = ax, baseY = ay - 14, Hpx = 124;
  for (let z = 0; z <= Hpx; z++) {
    const t = z / Hpx;
    const rx = Math.max(6, Math.round(15 * (1 - 0.36 * t * t)));
    const sy = baseY - z;
    for (let dx = -rx; dx <= rx; dx++) {
      const nx = dx / Math.max(rx, 1);
      const isDiag = ((Math.abs(dx) + z) % 8 === 0) || ((Math.abs(dx) - z + 400) % 8 === 0);
      const isTopRing = z >= Hpx - 2;
      let col = nx < 0 ? PAL.glassHi : PAL.glassMid;
      let em = null;
      if (isDiag || isTopRing) {
        col = nx < 0 ? PAL.ivory : PAL.steelLight;
        em = isTopRing ? PAL.emitIce : PAL.emitCyan;
      } else if (((dx * 17 + z * 31) & 15) === 0 && z > 6) {
        em = PAL.emitIce;
      }
      s.put(cx + dx, sy, col, packNorm(nx * 0.72, 0.12, Math.sqrt(Math.max(0.15, 1 - nx * nx * 0.5))), em);
    }
  }
  return s.finalize();
}

function buildCITIC(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  const ox = ax, oy = ay - 28;
  // Twin flanking side residential towers
  s.box(ox - 28, oy - 4, 0, 0, 14, 14, 0, 42, { top: PAL.steelLight, sw: PAL.steelLight, se: PAL.steelMid, winColor: PAL.citicTeal, winEmit: PAL.emitGold, emitDensity: 0.44 });
  s.box(ox + 28, oy + 4, 0, 0, 14, 14, 0, 42, { top: PAL.steelLight, sw: PAL.steelLight, se: PAL.steelMid, winColor: PAL.citicTeal, winEmit: PAL.emitGold, emitDensity: 0.44 });
  // Main 80-story turquoise tower
  s.box(ox, oy, 2, 2, 24, 22, 0, 92, {
    top: PAL.steelLight, sw: PAL.steelLight, se: PAL.steelMid, winColor: PAL.citicTeal,
    winEmit: PAL.emitCyan, bandStep: 4, mullionStep: 4, emitDensity: 0.40, crownEmit: PAL.emitIce, rimColor: PAL.ivory,
  });
  s.box(ox, oy, 6, 6, 20, 18, 92, 98, { top: PAL.ivory, sw: PAL.steelLight, se: PAL.steelMid, crownEmit: PAL.emitIce, rimColor: PAL.ivory });
  for (let z = 98; z <= 114; z++) {
    const [sx1, sy1] = s.proj(ox, oy, 8, 16, z);
    const [sx2, sy2] = s.proj(ox, oy, 18, 8, z);
    s.put(sx1, sy1, PAL.ivory, N_TOP, PAL.emitIce);
    s.put(sx2, sy2, PAL.ivory, N_TOP, PAL.emitIce);
  }
  return s.finalize();
}

function buildStadium(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  const cx = ax, cy = ay - 36;
  for (let z = 0; z <= 16; z++) {
    for (let dx = -52; dx <= 52; dx++) {
      for (let dy = -26; dy <= 26; dy++) {
        const d = Math.hypot(dx / 50, dy / 24);
        if (d <= 1.0 && d >= 0.66) {
          const lit = dx < 4, isRim = z >= 14;
          const em = (isRim && ((dx + dy) % 7 === 0)) ? PAL.emitWarm : null;
          s.put(cx + dx, cy + dy - z, isRim ? PAL.ivory : (lit ? PAL.limestoneHi : PAL.limestoneShd), isRim ? N_TOP : (lit ? N_SW : N_SE), em);
        } else if (z === 2 && d < 0.66) {
          s.put(cx + dx, cy + dy - z, d > 0.50 ? PAL.terracotta : (((dx + dy) & 2) ? PAL.grassSun : PAL.grassMid), N_TOP);
        }
      }
    }
  }
  return s.finalize();
}

function buildParcCentral(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  const cx = ax, cy = ay - 24;
  for (let dx = -34; dx <= 34; dx++) {
    for (let dy = -16; dy <= 16; dy++) {
      const r = Math.hypot(dx / 32, dy / 15);
      if (r < 0.95 && r > 0.52 && Math.abs(dx) > 4) {
        for (let z = 0; z <= 9; z++) {
          const isRoof = z >= 7;
          s.put(cx + dx, cy + dy - z, isRoof ? PAL.ivory : PAL.glassHi, isRoof ? N_TOP : N_SW, (z === 9 && r > 0.82) ? PAL.emitWarm : null);
        }
      } else if (r <= 0.52) {
        s.put(cx + dx, cy + dy, ((dx + dy) & 1) ? PAL.grassSun : PAL.grassMid, N_TOP);
      }
    }
  }
  return s.finalize();
}

function buildOperaHouse(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  for (let z = 0; z <= 20; z++) {
    const shrink = 1 - (z / 24) * (z / 24);
    const rx = Math.round(24 * shrink), ry = Math.round(12 * shrink);
    for (let dx = -rx; dx <= rx; dx++) {
      for (let dy = -ry; dy <= ry; dy++) {
        if ((dx * dx) / (rx * rx + 1) + (dy * dy) / (ry * ry + 1) <= 1) {
          const seam = ((dx + z * 2) % 9 === 0) || ((dx - dy - z) % 11 === 0);
          s.put(ax - 12 + dx, ay - 22 + dy - z, seam ? PAL.ivory : (dx < 2 ? PAL.charcoalHi : PAL.charcoal), dx < 0 ? N_ROOF_SW : N_ROOF_SE, seam && z > 3 && z < 16 ? PAL.emitAmber : null);
        }
      }
    }
  }
  for (let z = 0; z <= 13; z++) {
    const shrink = 1 - (z / 16) * (z / 16);
    const rx = Math.round(14 * shrink), ry = Math.round(7 * shrink);
    for (let dx = -rx; dx <= rx; dx++) {
      for (let dy = -ry; dy <= ry; dy++) {
        if ((dx * dx) / (rx * rx + 1) + (dy * dy) / (ry * ry + 1) <= 1) {
          const seam = ((dx + z * 2) % 7 === 0);
          s.put(ax + 18 + dx, ay - 15 + dy - z, seam ? PAL.limestoneShd : PAL.ivory, dx < 0 ? N_ROOF_SW : N_ROOF_SE, seam ? PAL.emitGold : null);
        }
      }
    }
  }
  return s.finalize();
}

function buildGDMuseum(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  const ox = ax, oy = ay - 30;
  s.box(ox, oy, 6, 6, 24, 24, 0, 6, { top: PAL.charcoal, sw: PAL.charcoalHi, se: PAL.charcoal });
  s.box(ox, oy, 0, 0, 30, 28, 6, 23, {
    top: PAL.mahogany, sw: PAL.mahogany, se: PAL.mahoganyDk, winColor: PAL.copperHi,
    winEmit: PAL.emitAmber, bandStep: 4, mullionStep: 5, emitDensity: 0.35, rimColor: PAL.copperHi,
  });
  return s.finalize();
}

function buildGZLibrary(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  const ox = ax, oy = ay - 26;
  s.box(ox, oy, 0, 2, 24, 22, 0, 12, { top: PAL.limestoneHi, sw: PAL.limestoneHi, se: PAL.limestoneMid, winColor: PAL.glassHi, winEmit: PAL.emitGold, emitDensity: 0.35 });
  s.box(ox, oy, 3, 0, 26, 20, 12, 24, { top: PAL.ivory, sw: PAL.limestoneHi, se: PAL.limestoneShd, winColor: PAL.glassMid, winEmit: PAL.emitAmber, emitDensity: 0.38 });
  return s.finalize();
}

function buildHaixinsha(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  const cx = ax, cy = ay - 28;
  for (let z = 0; z <= 8; z++) {
    for (let dx = -44; dx <= 34; dx++) {
      const curveY = -Math.round(Math.cos((dx / 44) * Math.PI * 0.5) * 11);
      s.put(cx + dx, cy + curveY - z, z % 2 === 0 ? PAL.glassHi : PAL.glassMid, N_SW, z === 8 ? PAL.emitIce : null);
    }
  }
  const sailColors = [PAL.emitCyan, PAL.emitRose, PAL.emitGold, PAL.emitCyan];
  for (let i = 0; i < 4; i++) {
    const mx = cx - 40 + i * 28;
    const my = cy + 6 + (i - 1.5) * 4;
    for (let z = 0; z <= 34; z++) {
      const w = Math.max(2, Math.round(5 - Math.abs(z - 16) * 0.16));
      for (let dx = -w; dx <= w; dx++) {
        const isFrame = (dx === -w || dx === w || z === 0 || z === 34);
        s.put(mx + dx, my - z, isFrame ? PAL.ivory : PAL.glassHi, N_SW, isFrame ? PAL.emitIce : sailColors[i]);
      }
    }
  }
  return s.finalize();
}

function buildHaixinBridge(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  for (let i = 0; i <= 84; i++) {
    const t = i / 84;
    const dx = Math.round(-48 + t * 96);
    const dy = Math.round(-18 + t * 36 + Math.sin(t * Math.PI) * 6);
    for (let w = -2; w <= 2; w++) {
      s.put(ax + dx, ay - 30 + dy + w, w === 0 ? PAL.limestoneHi : PAL.ivory, N_TOP, w === 0 ? PAL.emitIce : null);
    }
    const archZ = Math.round(Math.sin(t * Math.PI) * 20);
    s.put(ax + dx, ay - 30 + dy - archZ, PAL.ivory, N_TOP, PAL.emitCyan);
    s.put(ax + dx, ay - 29 + dy - archZ, PAL.steelLight, N_SW, PAL.emitIce);
    if (i % 7 === 0 && archZ > 3) {
      for (let z = 2; z < archZ; z += 2) s.put(ax + dx, ay - 30 + dy - z, PAL.steelLight, N_SW);
    }
  }
  return s.finalize();
}

function buildLiedeBridge(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  for (let i = -58; i <= 58; i++) {
    const dx = Math.round(-i * 0.85);
    const dy = Math.round(i * 0.43);
    for (let w = -3; w <= 3; w++) {
      const col = Math.abs(w) === 3 ? PAL.ivory : PAL.roadMid;
      s.put(ax + dx + w, ay - 42 + dy, col, N_TOP, (Math.abs(w) === 3 && Math.abs(i) % 8 === 0) ? PAL.emitGold : null);
    }
  }
  const px0 = ax, py0 = ay - 42;
  for (let z = 0; z <= 50; z++) {
    const spread = Math.round(Math.sin((z / 50) * Math.PI) * 14);
    for (const side of [-1, 1]) {
      s.put(px0 + side * spread, py0 - z, PAL.ivory, side < 0 ? N_SW : N_SE, PAL.emitCyan);
      s.put(px0 + side * (spread + 1), py0 - z, PAL.steelLight, side < 0 ? N_SW : N_SE, PAL.emitIce);
    }
  }
  for (let k = 1; k <= 5; k++) {
    const topZ = 16 + k * 6, span = k * 9;
    s.day.line(px0, py0 - topZ, px0 - Math.round(span * 0.85), py0 + Math.round(span * 0.43), PAL.steelLight);
    s.day.line(px0, py0 - topZ, px0 + Math.round(span * 0.85), py0 - Math.round(span * 0.43), PAL.steelLight);
  }
  return s.finalize();
}

function buildGZBridge(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  for (let i = -44; i <= 44; i++) {
    const dx = Math.round(-i * 0.85);
    const dy = Math.round(i * 0.43);
    for (let w = -3; w <= 3; w++) {
      const isRail = Math.abs(w) === 3;
      s.put(ax + dx + w, ay - 32 + dy, isRail ? PAL.limestoneHi : PAL.roadMid, N_TOP, (isRail && Math.abs(i) % 9 === 0) ? PAL.emitAmber : null);
    }
    if (Math.abs(i) % 20 === 0) {
      for (let z = 1; z <= 8; z++) s.put(ax + dx, ay - 32 + dy + z, PAL.limestoneShd, N_SW);
    }
  }
  return s.finalize();
}

function buildArtMuseum(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  const cx = ax, cy = ay - 26;
  for (let p = 0; p < 5; p++) {
    const ang = (p / 5) * Math.PI * 2 + 0.3;
    const ox = Math.round(Math.cos(ang) * 16), oy = Math.round(Math.sin(ang) * 8);
    for (let z = 0; z <= 16; z++) {
      const r = Math.max(3, 12 - Math.abs(z - 9));
      for (let dx = -r; dx <= r; dx++) {
        for (let dy = -Math.ceil(r * 0.5); dy <= Math.ceil(r * 0.5); dy++) {
          if ((dx * dx) / (r * r + 1) + (dy * dy) / (r * r * 0.25 + 1) <= 1) {
            const isRim = z >= 14;
            s.put(cx + ox + dx, cy + oy + dy - z, isRim ? PAL.ivory : PAL.glassHi, isRim ? N_TOP : N_SW, isRim ? PAL.emitWarm : null);
          }
        }
      }
    }
  }
  return s.finalize();
}

function buildCluster(W, H, ax, ay, warm) {
  const s = new TripleSprite(W, H, ax, ay);
  const ox = ax, oy = ay - 26;
  s.box(ox - 18, oy - 8, 0, 0, 14, 14, 0, 62, {
    top: PAL.limestoneHi, sw: warm ? PAL.ctfWarm : PAL.steelLight, se: warm ? PAL.ctfWarmShd : PAL.steelMid,
    winColor: PAL.glassHi, winEmit: warm ? PAL.emitGold : PAL.emitIce, emitDensity: 0.42,
  });
  s.box(ox + 16, oy - 2, 0, 0, 14, 14, 0, 78, {
    top: PAL.ivory, sw: PAL.steelLight, se: PAL.steelDark,
    winColor: PAL.glassMid, winEmit: warm ? PAL.emitAmber : PAL.emitCyan, emitDensity: 0.40,
  });
  s.box(ox, oy + 6, 0, 0, 14, 14, 0, 52, {
    top: PAL.limestoneHi, sw: PAL.limestoneHi, se: PAL.limestoneMid,
    winColor: PAL.glassHi, winEmit: PAL.emitWarm, emitDensity: 0.44,
  });
  return s.finalize();
}

function buildGenericTower(W, H, ax, ay, heightPx, swCol, seCol, winCol, emitCol, widthU = 18) {
  const s = new TripleSprite(W, H, ax, ay);
  const ox = ax, oy = ay - widthU - 4;
  s.box(ox, oy, 0, 0, widthU, widthU, 0, heightPx, {
    top: PAL.limestoneHi, sw: swCol, se: seCol, winColor: winCol, winEmit: emitCol,
    bandStep: 5, mullionStep: 4, emitDensity: 0.42, rimColor: PAL.ivory,
  });
  return s.finalize();
}

function buildWaterfall(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  s.box(ax, ay - 20, 0, 0, 28, 10, 0, 12, {
    top: PAL.limestoneHi, sw: PAL.glassHi, se: PAL.citicTeal, winColor: PAL.ivory, winEmit: PAL.emitIce, bandStep: 3, mullionStep: 3, emitDensity: 0.25,
  });
  return s.finalize();
}

function buildPartyPier(W, H, ax, ay) {
  const s = new TripleSprite(W, H, ax, ay);
  const ox = ax - 10, oy = ay - 22;
  s.box(ox, oy, 0, 0, 18, 14, 0, 14, { top: PAL.limestoneMid, sw: PAL.brick, se: PAL.brickShd, winColor: PAL.emitAmber, winEmit: PAL.emitAmber, emitDensity: 0.28 });
  s.box(ox + 22, oy + 6, 0, 0, 14, 12, 0, 18, { top: PAL.steelLight, sw: PAL.steelLight, se: PAL.steelMid, winColor: PAL.emitGold, winEmit: PAL.emitGold, emitDensity: 0.32 });
  return s.finalize();
}

export function generateFallbackLandmark(lm) {
  const W = lm.suggestedCanvas?.[0] || 112;
  const H = lm.suggestedCanvas?.[1] || 112;
  const ax = lm.anchorX ?? Math.floor(W / 2);
  const ay = lm.anchorY ?? (H - 8);
  switch (lm.id) {
    case 'canton_tower': return buildCantonTower(W, H, ax, ay);
    case 'ctf_east_tower': return buildCTFEast(W, H, ax, ay);
    case 'gz_ifc_west': return buildIFCWest(W, H, ax, ay);
    case 'citic_plaza': return buildCITIC(W, H, ax, ay);
    case 'tianhe_sports_center': return buildStadium(W, H, ax, ay);
    case 'parc_central': return buildParcCentral(W, H, ax, ay);
    case 'gz_opera_house': return buildOperaHouse(W, H, ax, ay);
    case 'gd_museum': return buildGDMuseum(W, H, ax, ay);
    case 'gz_library': return buildGZLibrary(W, H, ax, ay);
    case 'childrens_palace': return buildGenericTower(W, H, ax, ay, 22, PAL.ivory, PAL.ivoryShd, PAL.glassHi, PAL.emitIce, 20);
    case 'haixinsha': return buildHaixinsha(W, H, ax, ay);
    case 'haixin_bridge': return buildHaixinBridge(W, H, ax, ay);
    case 'liede_bridge': return buildLiedeBridge(W, H, ax, ay);
    case 'gz_bridge': return buildGZBridge(W, H, ax, ay);
    case 'gz_art_museum': return buildArtMuseum(W, H, ax, ay);
    case 'east_station_waterfall': return buildWaterfall(W, H, ax, ay);
    case 'party_pier': return buildPartyPier(W, H, ax, ay);
    case 'teemall': return buildGenericTower(W, H, ax, ay, 58, PAL.ctfWarm, PAL.limestoneShd, PAL.glassMid, PAL.emitAmber, 22);
    case 'grandview_mall': return buildGenericTower(W, H, ax, ay, 52, PAL.limestoneHi, PAL.limestoneMid, PAL.citicTeal, PAL.emitGold, 24);
    case 'cbd_west_cluster': return buildCluster(W, H, ax, ay, false);
    case 'cbd_east_cluster': return buildCluster(W, H, ax, ay, true);
    default: return buildGenericTower(W, H, ax, ay, lm.heightPx || 60, PAL.steelLight, PAL.steelMid, PAL.glassHi, PAL.emitIce, 18);
  }
}

export function generateCruiseBoatSprite(accent = 'gold') {
  const W = 28, H = 18, ax = 14, ay = 13;
  const s = new TripleSprite(W, H, ax, ay);
  const em = accent === 'rose' ? PAL.emitRose : (accent === 'gold' ? PAL.emitGold : PAL.emitCyan);
  for (let dx = -8; dx <= 8; dx++) {
    const h = Math.max(1, 3 - Math.floor(Math.abs(dx) / 4));
    for (let dy = 0; dy < h; dy++) {
      s.put(ax + dx, ay - 1 - dy, dx < 0 ? PAL.ivory : PAL.steelLight, N_SW, dy === 1 ? em : null);
    }
  }
  for (let dx = -4; dx <= 4; dx++) {
    s.put(ax + dx, ay - 4, PAL.glassHi, N_SW, PAL.emitWarm);
    s.put(ax + dx, ay - 5, PAL.ivory, N_TOP, em);
  }
  return s.finalize();
}

export function generateTramSprite() {
  const W = 24, H = 16, ax = 12, ay = 12;
  const s = new TripleSprite(W, H, ax, ay);
  for (let dx = -7; dx <= 7; dx++) {
    s.put(ax + dx, ay - 2, PAL.citicTeal, N_SW);
    s.put(ax + dx, ay - 3, (Math.abs(dx) % 3 !== 0) ? PAL.glassHi : PAL.ivory, N_SW, (Math.abs(dx) % 3 !== 0) ? PAL.emitWarm : null);
    s.put(ax + dx, ay - 4, PAL.ivory, N_TOP);
  }
  return s.finalize();
}
