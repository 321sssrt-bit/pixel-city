/**
 * Crisp pixel-art watercraft sprites (Water Bus S06 ferry & Pearl River night cruises)
 * and lightweight fallback generators when real plates/sprites are not yet built.
 * Strictly uses warm Afterbloom paper palette with warm espresso outlines (#3B2820).
 */

const PAL = {
  ink: [59, 40, 32],
  ivory: [242, 236, 222],
  ivoryShd: [204, 196, 180],
  steelLight: [184, 196, 207],
  steelMid: [130, 144, 158],
  ferryBlue: [66, 126, 168],
  ferryTeal: [62, 146, 148],
  glassHi: [148, 196, 218],
  timber: [164, 108, 66],
  crimson: [184, 66, 54],
  emitGold: [255, 212, 106],
  emitAmber: [248, 162, 64],
  emitWarm: [255, 236, 176],
  emitCyan: [118, 228, 248],
  emitCrimson: [255, 108, 86],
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
      isFallback: false,
    };
  }
}

/**
 * Guangzhou Water Bus S06 (Huangsha Pier <-> Baietan Art Center Pier):
 * Iconic white-and-blue double-deck commuter catamaran with warm glowing passenger cabin.
 */
export function generateWaterBusSprite() {
  const W = 28, H = 18, ax = 14, ay = 13;
  const s = new TripleSprite(W, H, ax, ay);
  // Lower hull + water trim
  for (let dx = -8; dx <= 8; dx++) {
    const taper = Math.abs(dx) >= 7 ? 1 : 0;
    s.put(ax + dx, ay - 1, dx < 0 ? PAL.ferryBlue : PAL.steelMid, dx < 0 ? N_SW : N_SE);
    if (!taper) {
      s.put(ax + dx, ay - 2, PAL.ivory, N_SW, Math.abs(dx) === 6 ? PAL.emitWarm : null);
    }
  }
  // Main passenger cabin with crisp glowing windows
  for (let dx = -6; dx <= 6; dx++) {
    const isWin = Math.abs(dx) % 2 === 0 && Math.abs(dx) <= 4;
    s.put(ax + dx, ay - 3, isWin ? PAL.glassHi : PAL.ivory, N_SW, isWin ? PAL.emitWarm : null);
    s.put(ax + dx, ay - 4, PAL.ivory, N_TOP);
  }
  // Wheelhouse & S06 turquoise roof stripe
  for (let dx = -4; dx <= 3; dx++) {
    s.put(ax + dx, ay - 5, dx >= 1 ? PAL.glassHi : PAL.ferryTeal, N_TOP, dx >= 1 ? PAL.emitGold : PAL.emitCyan);
  }
  return s.finalize();
}

/**
 * Pearl River Night Cruise boat gliding across Baietan three-river confluence:
 * Lingnan lantern-lit pavilion deck (`gold`) or modern illuminated cruiser (`cyan`).
 */
export function generateCruiseBoatSprite(accent = 'gold') {
  const W = 34, H = 20, ax = 17, ay = 15;
  const s = new TripleSprite(W, H, ax, ay);
  const isGold = accent === 'gold';
  const emPrimary = isGold ? PAL.emitGold : PAL.emitCyan;
  const emTrim = isGold ? PAL.emitCrimson : PAL.emitWarm;

  // Sleek tapered hull
  for (let dx = -11; dx <= 11; dx++) {
    const h = Math.max(1, 3 - Math.floor(Math.abs(dx) / 5));
    for (let dy = 0; dy < h; dy++) {
      const hullCol = isGold
        ? (dy === 0 ? PAL.timber : PAL.ivory)
        : (dx < 0 ? PAL.ivory : PAL.steelLight);
      const em = dy === 1 && Math.abs(dx) % 3 === 0 ? emPrimary : null;
      s.put(ax + dx, ay - 1 - dy, hullCol, dx < 0 ? N_SW : N_SE, em);
    }
  }
  // Illuminated viewing deck & Lingnan eaves / glass roof
  for (let dx = -7; dx <= 7; dx++) {
    const isWin = Math.abs(dx) % 2 === 1;
    s.put(ax + dx, ay - 4, isWin ? PAL.glassHi : (isGold ? PAL.crimson : PAL.ivory), N_SW, isWin ? PAL.emitWarm : emTrim);
    s.put(ax + dx, ay - 5, isGold ? PAL.crimson : PAL.ivory, N_TOP, Math.abs(dx) % 3 === 0 ? emPrimary : null);
  }
  // Upper lantern canopy
  for (let dx = -4; dx <= 4; dx++) {
    s.put(ax + dx, ay - 6, isGold ? PAL.timber : PAL.steelLight, N_TOP, Math.abs(dx) % 2 === 0 ? emPrimary : null);
  }
  return s.finalize();
}

export function generateFallbackLandmark(lm) {
  const W = lm.suggestedCanvas?.[0] || 96;
  const H = lm.suggestedCanvas?.[1] || 96;
  const ax = lm.anchorX ?? Math.floor(W * 0.5);
  const ay = lm.anchorY ?? (H - 8);
  const s = new TripleSprite(W, H, ax, ay);
  const h = Math.max(14, Math.min(H - 24, lm.heightPx || 28));
  for (let dy = 0; dy < h; dy++) {
    for (let dx = -12; dx <= 12; dx++) {
      const isWin = dy > 3 && dy < h - 3 && dy % 4 === 0 && Math.abs(dx) % 4 === 1;
      const col = dx < 0 ? PAL.ivory : PAL.ivoryShd;
      s.put(ax + dx, ay - 4 - dy, isWin ? PAL.glassHi : col, dx < 0 ? N_SW : N_SE, isWin ? PAL.emitAmber : null);
    }
  }
  return { ...s.finalize(), isFallback: true };
}

export function generateFallbackTerrain(canvas) {
  const w = canvas.width || 1792;
  const h = canvas.height || 1152;
  const make = (rgba) => {
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    const ctx = c.getContext('2d');
    ctx.fillStyle = rgba;
    ctx.fillRect(0, 0, w, h);
    return c;
  };
  return {
    width: w,
    height: h,
    groundDay: make('#dfd5be'),
    groundNormal: make('#80d4c2'),
    riverBed: make('#2d6070'),
    riverMask: make('rgba(0,0,0,0)'),
    islandClip: make('#ffffff'),
    isFallback: true,
  };
}
