/**
 * Faithful 5-Pass Afterbloom Paper Diorama WebGL2 Renderer for Guangzhou Baietan & Shamian.
 *
 * Interleaves all 23 hero landmarks, depth-sorted district city fabric bands,
 * Water Bus S06 ferries, Pearl River night cruises (with animated wake & reflections),
 * Zhujiang Tunnel / Renmin Bridge traffic, and Liwan pedestrians on ONE unified `sortY` scale.
 */

import {
  MAX_LIGHTS,
  MAX_SHIMMERS,
  FULLSCREEN_VS,
  WORLD_QUAD_VS,
  PAPER_BACKDROP_FS,
  SLAB_SHADOW_FS,
  DIORAMA_GRADE_FS,
  SILHOUETTE_FS,
  WATER_REFLECTION_FS,
  SHADOW_COMPOSITE_FS,
  ATMOSPHERE_OVERLAY_FS,
  SCENE_BLIT_FS,
  TRAFFIC_VS,
  TRAFFIC_FS,
} from './shaders.js';
import { evalAstronomical72h, TrafficSystem, TRAFFIC_FLOATS_PER_VERT } from './traffic.js';

const SUN_DIRS = {
  day: [-0.60, 0.72, 0.35],
  dusk: [-0.78, 0.48, 0.40],
  night: [0.42, 0.72, 0.55],
};

function normalize3(v) {
  const len = Math.hypot(v[0], v[1], v[2]) || 1;
  return [v[0] / len, v[1] / len, v[2] / len];
}

function compileShader(gl, type, source, label) {
  const sh = gl.createShader(type);
  gl.shaderSource(sh, source);
  gl.compileShader(sh);
  if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
    const log = gl.getShaderInfoLog(sh);
    gl.deleteShader(sh);
    throw new Error(`Shader compile error (${label}): ${log}`);
  }
  return sh;
}

function createProgram(gl, vsSrc, fsSrc, label) {
  const vs = compileShader(gl, gl.VERTEX_SHADER, vsSrc, `${label}:VS`);
  const fs = compileShader(gl, gl.FRAGMENT_SHADER, fsSrc, `${label}:FS`);
  const prog = gl.createProgram();
  gl.attachShader(prog, vs);
  gl.attachShader(prog, fs);
  gl.linkProgram(prog);
  gl.deleteShader(vs);
  gl.deleteShader(fs);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
    const log = gl.getProgramInfoLog(prog);
    gl.deleteProgram(prog);
    throw new Error(`Program link error (${label}): ${log}`);
  }
  const uniforms = {};
  const count = gl.getProgramParameter(prog, gl.ACTIVE_UNIFORMS);
  for (let i = 0; i < count; i++) {
    const info = gl.getActiveUniform(prog, i);
    if (!info) continue;
    const baseName = info.name.replace(/\[0\]$/, '');
    uniforms[baseName] = gl.getUniformLocation(prog, baseName);
  }
  return { program: prog, u: uniforms };
}

function createTexture(gl, source, filter = gl.NEAREST, singleChannel = false) {
  const tex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  if (source) {
    gl.texImage2D(gl.TEXTURE_2D, 0, singleChannel ? gl.R8 : gl.RGBA,
      singleChannel ? gl.RED : gl.RGBA, gl.UNSIGNED_BYTE, source);
  }
  return tex;
}

function createEmptyTexture(gl, w, h, filter = gl.NEAREST) {
  const tex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
  return tex;
}

function createFBO(gl, w, h, filter = gl.NEAREST) {
  const tex = createEmptyTexture(gl, w, h, filter);
  const fbo = gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  return { fbo, tex, width: w, height: h };
}

function polylineLength(waypoints) {
  let total = 0;
  for (let i = 0; i < waypoints.length - 1; i++) {
    total += Math.hypot(waypoints[i + 1].x - waypoints[i].x, waypoints[i + 1].y - waypoints[i].y);
  }
  return Math.max(total, 1);
}

function samplePolyline(waypoints, t) {
  if (!waypoints || waypoints.length === 0) return { x: 0, y: 0, dx: 1, dy: 0 };
  if (waypoints.length === 1) return { x: waypoints[0].x, y: waypoints[0].y, dx: 1, dy: 0 };
  let total = 0;
  const segLens = [];
  for (let i = 0; i < waypoints.length - 1; i++) {
    const l = Math.hypot(waypoints[i + 1].x - waypoints[i].x, waypoints[i + 1].y - waypoints[i].y);
    segLens.push(l);
    total += l;
  }
  const frac = Math.max(0, Math.min(1, t));
  const target = frac * total;
  let acc = 0;
  for (let i = 0; i < segLens.length; i++) {
    if (acc + segLens[i] >= target || i === segLens.length - 1) {
      const local = segLens[i] > 0 ? (target - acc) / segLens[i] : 0;
      const a = waypoints[i], b = waypoints[i + 1];
      return {
        x: a.x + (b.x - a.x) * local,
        y: a.y + (b.y - a.y) * local,
        dx: b.x - a.x,
        dy: b.y - a.y,
      };
    }
    acc += segLens[i];
  }
  return { x: waypoints[0].x, y: waypoints[0].y, dx: 1, dy: 0 };
}

function buildWakeVerts(actors, timeSec, nightW) {
  const out = [];
  const pushQ = (x0, y0, x1, y1, x2, y2, x3, y3, r, g, b, a, glow) => {
    out.push(
      x0, y0, r, g, b, a, glow, 0, 0,
      x1, y1, r, g, b, a, glow, 0, 0,
      x2, y2, r, g, b, a, glow, 0, 0,
      x0, y0, r, g, b, a, glow, 0, 0,
      x2, y2, r, g, b, a, glow, 0, 0,
      x3, y3, r, g, b, a, glow, 0, 0
    );
  };
  for (const a of actors) {
    if (!a.moving) continue;
    const len = Math.hypot(a.dx, a.dy) || 1;
    const tx = a.dx / len;
    const ty = a.dy / len;
    const nx = -ty;
    const ny = tx;
    const foamR = nightW > 0.4 ? 0.52 : 0.90;
    const foamG = nightW > 0.4 ? 0.72 : 0.96;
    const foamB = nightW > 0.4 ? 0.88 : 0.95;
    for (let k = 1; k <= 5; k++) {
      const dist = 7 + k * 4.2 + ((timeSec * 8 + k) % 2.2);
      const spread = 1.2 + k * 0.85;
      const alpha = (1 - k / 6) * (nightW > 0.4 ? 0.42 : 0.52);
      for (const side of [-1, 1]) {
        const cx = a.worldX - tx * dist + nx * side * spread;
        const cy = a.worldY - ty * dist + ny * side * spread + 1.5;
        pushQ(cx - 1.2, cy - 0.6, cx + 1.2, cy - 0.6, cx + 1.2, cy + 0.6, cx - 1.2, cy + 0.6,
          foamR, foamG, foamB, alpha, nightW * 0.35);
      }
    }
  }
  return out.length ? new Float32Array(out) : null;
}

export class DioramaRenderer {
  constructor(canvas) {
    this.canvas = canvas;
    const gl = canvas.getContext('webgl2', {
      antialias: false,
      alpha: false,
      depth: false,
      stencil: false,
      premultipliedAlpha: false,
      preserveDrawingBuffer: true,
    });
    if (!gl) {
      throw new Error('WebGL2 is required for the Guangzhou Baietan Paper Diorama viewer.');
    }
    this.gl = gl;

    this.quadVao = gl.createVertexArray();
    this.trafficVao = gl.createVertexArray();
    this.trafficVbo = gl.createBuffer();
    this.trafficMirrorVao = gl.createVertexArray();
    this.trafficMirrorVbo = gl.createBuffer();
    this.wakeVao = gl.createVertexArray();
    this.wakeVbo = gl.createBuffer();

    const setupBatchVao = (vao, vbo) => {
      gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
      const stride = TRAFFIC_FLOATS_PER_VERT * 4;
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 2, gl.FLOAT, false, stride, 0);
      gl.enableVertexAttribArray(1);
      gl.vertexAttribPointer(1, 4, gl.FLOAT, false, stride, 8);
      gl.enableVertexAttribArray(2);
      gl.vertexAttribPointer(2, 1, gl.FLOAT, false, stride, 24);
      gl.enableVertexAttribArray(3);
      gl.vertexAttribPointer(3, 2, gl.FLOAT, false, stride, 28);
      gl.bindVertexArray(null);
    };
    setupBatchVao(this.trafficVao, this.trafficVbo);
    setupBatchVao(this.trafficMirrorVao, this.trafficMirrorVbo);
    setupBatchVao(this.wakeVao, this.wakeVbo);

    this.progPaper = createProgram(gl, FULLSCREEN_VS, PAPER_BACKDROP_FS, 'PaperBackdrop');
    this.progSlab = createProgram(gl, WORLD_QUAD_VS, SLAB_SHADOW_FS, 'SlabShadow');
    this.progGrade = createProgram(gl, WORLD_QUAD_VS, DIORAMA_GRADE_FS, 'DioramaGrade');
    this.progSil = createProgram(gl, WORLD_QUAD_VS, SILHOUETTE_FS, 'Silhouette');
    this.progWater = createProgram(gl, WORLD_QUAD_VS, WATER_REFLECTION_FS, 'WaterReflection');
    this.progShadow = createProgram(gl, WORLD_QUAD_VS, SHADOW_COMPOSITE_FS, 'ShadowComposite');
    this.progAtmos = createProgram(gl, WORLD_QUAD_VS, ATMOSPHERE_OVERLAY_FS, 'AtmosphereOverlay');
    this.progBlit = createProgram(gl, WORLD_QUAD_VS, SCENE_BLIT_FS, 'SceneBlit');
    this.progTraffic = createProgram(gl, TRAFFIC_VS, TRAFFIC_FS, 'TrafficBatch');

    this.blackTex = createEmptyTexture(gl, 1, 1, gl.NEAREST);
    gl.bindTexture(gl.TEXTURE_2D, this.blackTex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([0, 0, 0, 0]));

    this.world = null;
    this.terrain = null;
    this.sprites = new Map();
    this.fabricSprites = new Map();
    this.dynamicSprites = {};
    this.fboShadow = null;
    this.fboMirror = null;
    this.fboScene = null;

    this.mode = 'day';
    this.continuousMode = false;
    this.clockHour = 9.5;
    this.dawnAmount = 0.0;
    this.duskAmount = 0.0;
    this.blueHourAmount = 0.0;
    this.nightAmount = 0.0;
    this.targetDawn = 0.0;
    this.targetDusk = 0.0;
    this.targetBlueHour = 0.0;
    this.targetNight = 0.0;
    this.emitWave = 1.0;
    this.moonBridgeGlow = 0.0;
    this.lateOfficeDim = 0.0;
    this.moonPhase = 0.52;
    this.astroSunDir = null;
    this.astroSunElev = 1.0;
    this.astroShadowSweep = null;
    this.timelapseTrails = false;
    this.smoothGlide = false;
    this.timeSec = 0.0;
    this.simTime = 0.0;
    this.traffic = new TrafficSystem();
    this._cachedAstro = evalAstronomical72h(9.5);

    this.hoveredId = null;
    this.selectedId = null;
    this.offscreenDirty = true;
    this.lastMirrorUpdate = -1;

    this.lightVec4 = new Float32Array(MAX_LIGHTS * 4);
    this.lightCol3 = new Float32Array(MAX_LIGHTS * 3);
    this.shimmerVec4 = new Float32Array(MAX_SHIMMERS * 4);
    this.shimmerCol3 = new Float32Array(MAX_SHIMMERS * 3);
    this.shimmerCount = 0;
  }

  setWorld(worldData) {
    this.world = worldData;

    const shimmers = worldData.waterShimmers || [];
    this.shimmerCount = Math.min(shimmers.length, MAX_SHIMMERS);
    for (let i = 0; i < this.shimmerCount; i++) {
      const s = shimmers[i];
      this.shimmerVec4[i * 4 + 0] = s.x;
      this.shimmerVec4[i * 4 + 1] = s.y;
      this.shimmerVec4[i * 4 + 2] = s.sigma;
      this.shimmerVec4[i * 4 + 3] = s.intensity;
      this.shimmerCol3[i * 3 + 0] = s.color[0];
      this.shimmerCol3[i * 3 + 1] = s.color[1];
      this.shimmerCol3[i * 3 + 2] = s.color[2];
    }

    if (worldData.trafficNetwork) {
      this.traffic.loadFromJson(worldData.trafficNetwork);
    }

    this.offscreenDirty = true;
  }

  setTerrainPlates(plates) {
    const gl = this.gl;
    if (this.terrain) {
      for (const k of ['groundDay', 'groundNormal', 'riverBed', 'riverMask', 'islandClip', 'facadeDepth']) {
        if (this.terrain[k] && this.terrain[k] !== this.blackTex) gl.deleteTexture(this.terrain[k]);
      }
    }
    const w = plates.width || plates.groundDay.width;
    const h = plates.height || plates.groundDay.height;
    this.terrain = {
      width: w,
      height: h,
      groundDay: createTexture(gl, plates.groundDay, gl.NEAREST),
      groundNormal: plates.groundNormal ? createTexture(gl, plates.groundNormal, gl.NEAREST) : this.blackTex,
      hasNormal: !!plates.groundNormal,
      riverBed: createTexture(gl, plates.riverBed, gl.NEAREST),
      riverMask: createTexture(gl, plates.riverMask, gl.NEAREST),
      islandClip: createTexture(gl, plates.islandClip, gl.NEAREST),
      facadeDepth: plates.facadeDepth ? createTexture(gl, plates.facadeDepth, gl.NEAREST, true) : null,
      isFallback: !!plates.isFallback,
    };

    if (!this.fboShadow || this.fboShadow.width !== w || this.fboShadow.height !== h) {
      if (this.fboShadow) { gl.deleteFramebuffer(this.fboShadow.fbo); gl.deleteTexture(this.fboShadow.tex); }
      if (this.fboMirror) { gl.deleteFramebuffer(this.fboMirror.fbo); gl.deleteTexture(this.fboMirror.tex); }
      if (this.fboScene) { gl.deleteFramebuffer(this.fboScene.fbo); gl.deleteTexture(this.fboScene.tex); }
      this.fboShadow = createFBO(gl, w, h, gl.NEAREST);
      this.fboMirror = createFBO(gl, w, h, gl.NEAREST);
      this.fboScene = createFBO(gl, w, h, gl.LINEAR);
    }
    this.offscreenDirty = true;
  }

  setSprite(id, asset) {
    const gl = this.gl;
    const prev = this.sprites.get(id);
    if (prev) {
      if (prev.texDay) gl.deleteTexture(prev.texDay);
      if (prev.texNorm && prev.texNorm !== this.blackTex) gl.deleteTexture(prev.texNorm);
      if (prev.texEmit && prev.texEmit !== this.blackTex) gl.deleteTexture(prev.texEmit);
    }
    const w = asset.width || asset.day.width;
    const h = asset.height || asset.day.height;

    let alphaData = null;
    try {
      const c = document.createElement('canvas');
      c.width = w;
      c.height = h;
      const ctx = c.getContext('2d', { willReadFrequently: true });
      ctx.drawImage(asset.day, 0, 0);
      const rgba = ctx.getImageData(0, 0, w, h).data;
      alphaData = new Uint8Array(w * h);
      for (let i = 0; i < w * h; i++) alphaData[i] = rgba[i * 4 + 3];
    } catch {
      alphaData = null;
    }

    this.sprites.set(id, {
      texDay: createTexture(gl, asset.day, gl.NEAREST),
      texNorm: asset.normal ? createTexture(gl, asset.normal, gl.NEAREST) : this.blackTex,
      texEmit: asset.emit ? createTexture(gl, asset.emit, gl.NEAREST) : this.blackTex,
      hasNormal: !!asset.normal,
      hasEmit: !!asset.emit,
      width: w,
      height: h,
      anchorX: asset.anchorX ?? Math.floor(w * 0.5),
      anchorY: asset.anchorY ?? (h - 8),
      alphaData,
      isFallback: !!asset.isFallback,
    });
    this.offscreenDirty = true;
  }

  setFabricBand(id, asset) {
    const gl = this.gl;
    const prev = this.fabricSprites.get(id);
    if (prev) {
      if (prev.texDay) gl.deleteTexture(prev.texDay);
      if (prev.texNorm && prev.texNorm !== this.blackTex) gl.deleteTexture(prev.texNorm);
      if (prev.texEmit && prev.texEmit !== this.blackTex) gl.deleteTexture(prev.texEmit);
    }
    const w = asset.width || asset.day.naturalWidth || asset.day.width;
    const h = asset.height || asset.day.naturalHeight || asset.day.height;
    this.fabricSprites.set(id, {
      texDay: createTexture(gl, asset.day, gl.NEAREST),
      texNorm: asset.normal ? createTexture(gl, asset.normal, gl.NEAREST) : this.blackTex,
      texEmit: asset.emit ? createTexture(gl, asset.emit, gl.NEAREST) : this.blackTex,
      hasNormal: !!asset.normal,
      hasEmit: !!asset.emit,
      width: w,
      height: h,
      anchorX: asset.anchorX ?? 0,
      anchorY: asset.anchorY ?? 0,
    });
    this.offscreenDirty = true;
  }

  setDynamicSprite(key, asset) {
    const gl = this.gl;
    this.dynamicSprites[key] = {
      texDay: createTexture(gl, asset.day, gl.NEAREST),
      texNorm: asset.normal ? createTexture(gl, asset.normal, gl.NEAREST) : this.blackTex,
      texEmit: asset.emit ? createTexture(gl, asset.emit, gl.NEAREST) : this.blackTex,
      hasNormal: !!asset.normal,
      hasEmit: !!asset.emit,
      width: asset.width,
      height: asset.height,
      anchorX: asset.anchorX,
      anchorY: asset.anchorY,
    };
  }

  setTimeOfDay(mode, instant = false) {
    this.mode = mode;
    this.continuousMode = false;
    this.timelapseTrails = false;
    this.clockHour = mode === 'night' ? 20.5 : (mode === 'dusk' ? 18.4 : 9.5);
    this.targetDawn = 0.0;
    this.targetDusk = mode === 'dusk' ? 1.0 : 0.0;
    this.targetBlueHour = mode === 'dusk' ? 0.25 : 0.0;
    this.targetNight = mode === 'night' ? 1.0 : 0.0;
    this.emitWave = 1.0;
    this.moonBridgeGlow = mode === 'night' ? 1.0 : (mode === 'dusk' ? 0.35 : 0.0);
    this.lateOfficeDim = 0.0;
    this.moonPhase = 0.52;
    this.astroSunDir = null;
    this.astroSunElev = 1.0;
    this.astroShadowSweep = null;
    this._cachedAstro = evalAstronomical72h(this.clockHour);
    if (instant) {
      this.dawnAmount = 0.0;
      this.duskAmount = this.targetDusk;
      this.blueHourAmount = this.targetBlueHour;
      this.nightAmount = this.targetNight;
    }
    this.offscreenDirty = true;
  }

  setContinuousHour(clockHour, opts = {}) {
    const astro = evalAstronomical72h(clockHour);
    this.continuousMode = true;
    this.clockHour = astro.clockHour;
    this.mode = astro.uiTheme;
    this.dawnAmount = astro.dawnAmount;
    this.duskAmount = astro.duskAmount;
    this.blueHourAmount = astro.blueHourAmount;
    this.nightAmount = astro.nightAmount;
    this.targetDawn = astro.dawnAmount;
    this.targetDusk = astro.duskAmount;
    this.targetBlueHour = astro.blueHourAmount;
    this.targetNight = astro.nightAmount;
    this.emitWave = astro.emitWave;
    this.moonBridgeGlow = astro.moonBridgeGlow;
    this.lateOfficeDim = astro.lateOfficeDim;
    this.moonPhase = astro.moonPhase;
    this.astroSunDir = astro.sunDir;
    this.astroSunElev = astro.sunElev ?? 1.0;
    this.astroShadowSweep = astro.shadowSweep;
    this._cachedAstro = astro;
    if (opts.timelapseTrails !== undefined) {
      this.timelapseTrails = !!opts.timelapseTrails;
    }
    if (opts.smoothGlide !== undefined) {
      this.smoothGlide = !!opts.smoothGlide;
    }
    if (opts.deterministicSimTime) {
      this.simTime = astro.clockHour * 2.05;
      this.timeSec = astro.clockHour * 0.75;
    }
    this.offscreenDirty = true;
    return astro;
  }

  updateLighting(dt) {
    if (this.continuousMode) return;
    const k = 1 - Math.exp(-7.0 * Math.min(dt, 0.05));
    const prevDawn = this.dawnAmount;
    const prevD = this.duskAmount;
    const prevB = this.blueHourAmount;
    const prevN = this.nightAmount;
    this.dawnAmount += (this.targetDawn - this.dawnAmount) * k;
    this.duskAmount += (this.targetDusk - this.duskAmount) * k;
    this.blueHourAmount += (this.targetBlueHour - this.blueHourAmount) * k;
    this.nightAmount += (this.targetNight - this.nightAmount) * k;
    if (Math.abs(this.targetDawn - this.dawnAmount) < 0.002) this.dawnAmount = this.targetDawn;
    if (Math.abs(this.targetDusk - this.duskAmount) < 0.002) this.duskAmount = this.targetDusk;
    if (Math.abs(this.targetBlueHour - this.blueHourAmount) < 0.002) this.blueHourAmount = this.targetBlueHour;
    if (Math.abs(this.targetNight - this.nightAmount) < 0.002) this.nightAmount = this.targetNight;
    if (
      Math.abs(prevDawn - this.dawnAmount) > 0.0005 ||
      Math.abs(prevD - this.duskAmount) > 0.0005 ||
      Math.abs(prevB - this.blueHourAmount) > 0.0005 ||
      Math.abs(prevN - this.nightAmount) > 0.0005
    ) {
      this.offscreenDirty = true;
    }
  }

  resizeIfNeeded() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const cssW = this.canvas.clientWidth || window.innerWidth || 1280;
    const cssH = this.canvas.clientHeight || window.innerHeight || 720;
    const targetW = Math.max(1, Math.round(cssW * dpr));
    const targetH = Math.max(1, Math.round(cssH * dpr));
    if (this.canvas.width !== targetW || this.canvas.height !== targetH) {
      this.canvas.width = targetW;
      this.canvas.height = targetH;
    }
    return { cssW, cssH, dpr, fbW: targetW, fbH: targetH };
  }

  _currentSunDir() {
    if (this.continuousMode && this.astroSunDir) {
      return normalize3(this.astroSunDir);
    }
    const d = SUN_DIRS.day;
    const k = SUN_DIRS.dusk;
    const n = SUN_DIRS.night;
    let x = d[0] + (k[0] - d[0]) * this.duskAmount;
    let y = d[1] + (k[1] - d[1]) * this.duskAmount;
    let z = d[2] + (k[2] - d[2]) * this.duskAmount;
    x = x + (n[0] - x) * this.nightAmount;
    y = y + (n[1] - y) * this.nightAmount;
    z = z + (n[2] - z) * this.nightAmount;
    return normalize3([x, y, z]);
  }

  _syncLightUniforms() {
    const lights = this.world?.pointLights || [];
    const gain = this.duskAmount * 0.56 + this.blueHourAmount * 0.86 + this.nightAmount * 1.08 + this.dawnAmount * 0.28;
    const count = Math.min(lights.length, MAX_LIGHTS);
    for (let i = 0; i < count; i++) {
      const l = lights[i];
      const moonBoost = l.id === 'moon_bridge_arch' ? (0.4 + 0.95 * this.moonBridgeGlow) : 1.0;
      this.lightVec4[i * 4 + 0] = l.x;
      this.lightVec4[i * 4 + 1] = l.y;
      this.lightVec4[i * 4 + 2] = l.radius;
      this.lightVec4[i * 4 + 3] = l.intensity * gain * moonBoost;
      this.lightCol3[i * 3 + 0] = l.color[0];
      this.lightCol3[i * 3 + 1] = l.color[1];
      this.lightCol3[i * 3 + 2] = l.color[2];
    }
    return count;
  }

  /**
   * Computes Water Bus S06 shuttle ferry (Huangsha Pier <-> Baietan Art Center Pier
   * with brief pier dwell) and Pearl River Night Cruises gliding across Baietan.
   */
  _getAnimatedActors() {
    const actors = [];
    if (!this.world) return actors;
    const boatTime = this.continuousMode ? this.simTime : this.timeSec;
    const routes = this.world.waterRoutes || [];
    const waterSortY = this.world.canvas.originY - 1;

    const ferryRoutes = routes.filter((r) => r.kind === 'ferry' || r.id.includes('s06') || r.id.includes('ferry'));
    const hasPairedFerry = ferryRoutes.length >= 2;

    for (let i = 0; i < routes.length; i++) {
      const route = routes[i];
      if (!route.waypoints || route.waypoints.length < 2) continue;
      const len = polylineLength(route.waypoints);
      const speed = route.speedPxPerSec || 15;
      const isFerry = route.kind === 'ferry' || route.id.includes('s06') || route.id.includes('ferry');

      if (isFerry) {
        const sp = this.dynamicSprites.ferry_s06 || this.dynamicSprites.cruise_cyan;
        if (!sp) continue;
        if (hasPairedFerry) {
          // Directed outbound & return Water Bus S06 routes with smooth brief dock pause at terminals
          const ferryIdx = ferryRoutes.indexOf(route);
          const travelTime = len / speed;
          const period = travelTime * 1.18;
          const phase = (((boatTime / period) + ferryIdx * 0.5) % 1 + 1) % 1;
          let t = 0;
          let moving = true;
          if (phase < 0.08) {
            t = 0;
            moving = false;
          } else if (phase > 0.92) {
            t = 1;
            moving = false;
          } else {
            t = (phase - 0.08) / 0.84;
          }
          const pos = samplePolyline(route.waypoints, t);
          actors.push({
            id: `${route.id}_0`,
            sprite: sp,
            worldX: pos.x,
            worldY: pos.y,
            dx: pos.dx,
            dy: pos.dy,
            moving,
            sortY: waterSortY,
            flipX: pos.dx < 0,
            reflectInWater: true,
            castShadow: false,
            finish: 'architectural',
            specialFx: 0,
          });
        } else {
          // Single-line ping-pong fallback with brief pier dwell
          const period = (len / speed) * 2.28;
          const phase = ((boatTime / period) % 1 + 1) % 1;
          let t = 0;
          let forward = true;
          let moving = true;
          if (phase < 0.06) { t = 0; moving = false; }
          else if (phase < 0.50) { t = (phase - 0.06) / 0.44; forward = true; }
          else if (phase < 0.56) { t = 1; forward = false; moving = false; }
          else { t = 1 - (phase - 0.56) / 0.44; forward = false; }
          const pos = samplePolyline(route.waypoints, t);
          const dx = forward ? pos.dx : -pos.dx;
          const dy = forward ? pos.dy : -pos.dy;
          actors.push({
            id: `${route.id}_0`,
            sprite: sp,
            worldX: pos.x,
            worldY: pos.y,
            dx,
            dy,
            moving,
            sortY: waterSortY,
            flipX: dx < 0,
            reflectInWater: true,
            castShadow: false,
            finish: 'architectural',
            specialFx: 0,
          });
        }
      } else {
        // Baietan Pearl River Night Cruises (2 staggered vessels per loop/lane)
        const count = route.vesselCount ?? 2;
        for (let b = 0; b < count; b++) {
          const sp = this.dynamicSprites[(i + b) % 2 === 0 ? 'cruise_gold' : 'cruise_cyan'];
          if (!sp) continue;
          const offset = i * 0.31 + b * (1 / count);
          const raw = ((boatTime * speed) / len + offset) % 1;
          const t = raw < 0 ? raw + 1 : raw;
          const pos = samplePolyline(route.waypoints, t);
          actors.push({
            id: `${route.id}_${b}`,
            sprite: sp,
            worldX: pos.x,
            worldY: pos.y,
            dx: pos.dx,
            dy: pos.dy,
            moving: true,
            sortY: waterSortY,
            flipX: pos.dx < 0,
            reflectInWater: true,
            castShadow: false,
            finish: 'architectural',
            specialFx: 0,
          });
        }
      }
    }
    return actors;
  }

  _bindGradeCommon(prog, camPos, camScale, camOffset, sunDir, lightCount) {
    const gl = this.gl;
    gl.useProgram(prog.program);
    gl.uniform2f(prog.u.u_cam_pos, camPos[0], camPos[1]);
    gl.uniform2f(prog.u.u_cam_scale, camScale[0], camScale[1]);
    gl.uniform2f(prog.u.u_cam_offset, camOffset[0], camOffset[1]);
    gl.uniform1f(prog.u.u_dawn_amount, this.dawnAmount);
    gl.uniform1f(prog.u.u_dusk_amount, this.duskAmount);
    gl.uniform1f(prog.u.u_blue_hour_amount, this.blueHourAmount);
    gl.uniform1f(prog.u.u_night_amount, this.nightAmount);
    gl.uniform1f(prog.u.u_emit_wave, this.emitWave);
    gl.uniform1f(prog.u.u_moon_bridge_glow, this.moonBridgeGlow);
    gl.uniform1f(prog.u.u_late_dim, this.lateOfficeDim);
    gl.uniform1f(prog.u.u_time_sec, this.timeSec);
    gl.uniform3f(prog.u.u_sun_dir, sunDir[0], sunDir[1], sunDir[2]);
    gl.uniform1i(prog.u.u_point_light_count, lightCount);
    if (lightCount > 0) {
      gl.uniform4fv(prog.u.u_point_lights, this.lightVec4);
      gl.uniform3fv(prog.u.u_point_light_colors, this.lightCol3);
    }
    gl.uniform1i(prog.u.u_tex, 0);
    gl.uniform1i(prog.u.u_normal_tex, 1);
    gl.uniform1i(prog.u.u_emit_tex, 2);
  }

  _drawGradedQuad(prog, opts) {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, opts.texDay);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, opts.texNorm || this.blackTex);
    gl.activeTexture(gl.TEXTURE2);
    gl.bindTexture(gl.TEXTURE_2D, opts.texEmit || this.blackTex);

    gl.uniform2f(prog.u.u_size, opts.width, opts.height);
    gl.uniform2f(prog.u.u_anchor, opts.anchorX, opts.anchorY);
    gl.uniform2f(prog.u.u_origin, opts.worldX, opts.worldY);
    gl.uniform2f(prog.u.u_axis_x, opts.axisX?.[0] ?? 1, opts.axisX?.[1] ?? 0);
    gl.uniform2f(prog.u.u_axis_y, opts.axisY?.[0] ?? 0, opts.axisY?.[1] ?? 1);
    gl.uniform4f(prog.u.u_uv_rect, 0, 0, 1, 1);
    gl.uniform2f(prog.u.u_tex_pixel_size, 1 / opts.width, 1 / opts.height);

    gl.uniform1f(prog.u.u_has_normal, opts.hasNormal ? 1.0 : 0.0);
    gl.uniform1f(prog.u.u_has_emit, opts.hasEmit ? 1.0 : 0.0);
    gl.uniform1f(prog.u.u_architectural_finish, opts.finish === 'architectural' ? 1.0 : 0.0);
    gl.uniform1f(prog.u.u_foliage_finish, opts.finish === 'foliage' ? 1.0 : 0.0);
    gl.uniform1f(prog.u.u_ground_finish, opts.finish === 'ground' ? 1.0 : 0.0);
    gl.uniform1f(prog.u.u_hover_highlight, opts.hover ? 1.0 : 0.0);
    gl.uniform1f(prog.u.u_special_fx, opts.specialFx || 0.0);

    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }

  _renderOffscreen(sunDir, lightCount, actors, trafficBatch) {
    const gl = this.gl;
    const c = this.world.canvas;
    const fboW = this.fboShadow.width;
    const fboH = this.fboShadow.height;

    const camPos = [c.originX, c.originY];
    const camScale = [2.0 / fboW, 2.0 / fboH];
    const camOffset = [-1.0, -1.0];

    gl.bindVertexArray(this.quadVao);
    gl.viewport(0, 0, fboW, fboH);

    // ---- 1. Offscreen Shadow Silhouette FBO ----
    if (this.offscreenDirty) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.fboShadow.fbo);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

      const pSil = this.progSil;
      gl.useProgram(pSil.program);
      gl.uniform2f(pSil.u.u_cam_pos, camPos[0], camPos[1]);
      gl.uniform2f(pSil.u.u_cam_scale, camScale[0], camScale[1]);
      gl.uniform2f(pSil.u.u_cam_offset, camOffset[0], camOffset[1]);
      gl.uniform1i(pSil.u.u_tex, 0);
      gl.uniform4f(pSil.u.u_uv_rect, 0, 0, 1, 1);

      const lights = this.world.pointLights || [];
      const daySweepX = this.continuousMode && this.astroShadowSweep
        ? this.astroShadowSweep[0]
        : (0.76 + (1.06 - 0.76) * this.duskAmount);
      const daySweepY = this.continuousMode && this.astroShadowSweep
        ? this.astroShadowSweep[1]
        : (0.36 + (0.42 - 0.36) * this.duskAmount);

      const nbT = Math.max(0, Math.min(1, (this.nightAmount - 0.32) / (0.75 - 0.32)));
      const nightShadowBlend = nbT * nbT * (3 - 2 * nbT);

      const drawCaster = (texDay, width, height, anchorX, anchorY, originX, originY, refX, refY) => {
        let sweepX = daySweepX;
        let sweepY = daySweepY;
        if (nightShadowBlend > 0.001 && lights.length > 0) {
          let best = Infinity;
          let nSweepX = daySweepX;
          let nSweepY = daySweepY;
          for (const lp of lights) {
            const dx = refX - lp.x;
            const dy = refY - lp.y;
            const d2 = dx * dx + dy * dy;
            if (d2 < best && d2 > 625) {
              best = d2;
              const d = Math.sqrt(d2);
              nSweepX = (dx / d) * 0.56;
              nSweepY = (dy / d) * 0.30;
            }
          }
          sweepX = daySweepX + (nSweepX - daySweepX) * nightShadowBlend;
          sweepY = daySweepY + (nSweepY - daySweepY) * nightShadowBlend;
        }
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, texDay);
        gl.uniform2f(pSil.u.u_size, width, height);
        gl.uniform2f(pSil.u.u_anchor, anchorX, anchorY);
        gl.uniform2f(pSil.u.u_origin, originX, originY);
        gl.uniform2f(pSil.u.u_axis_x, 1.0, 0.0);
        gl.uniform2f(pSil.u.u_axis_y, -sweepX, -sweepY);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      };

      for (const band of this.world.fabricBands || []) {
        if (!band.castShadow) continue;
        const sp = this.fabricSprites.get(band.id);
        if (!sp) continue;
        const groundAnchorY = Math.max(0, Math.min(sp.height, band.sortY - band.topLeftY));
        const midX = band.topLeftX + sp.width * 0.5;
        drawCaster(sp.texDay, sp.width, sp.height, 0, groundAnchorY, band.topLeftX, band.sortY - 4, midX, band.sortY);
      }

      for (const lm of this.world.landmarks) {
        if (!lm.castShadow) continue;
        const sp = this.sprites.get(lm.id);
        if (!sp) continue;
        drawCaster(sp.texDay, sp.width, sp.height, sp.anchorX, sp.anchorY, lm.worldX, lm.worldY - 6, lm.worldX, lm.worldY);
      }
    }

    // ---- 2. Offscreen BankMirror FBO ----
    const mirrorNeedsTick = Math.abs(this.timeSec - this.lastMirrorUpdate) > 0.065;
    if (this.offscreenDirty || mirrorNeedsTick) {
      this.lastMirrorUpdate = this.timeSec;
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.fboMirror.fbo);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND);
      gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

      const pGrade = this.progGrade;
      this._bindGradeCommon(pGrade, camPos, camScale, camOffset, sunDir, lightCount);

      const mirrorItems = [];
      for (const band of this.world.fabricBands || []) {
        if (!band.reflectInWater) continue;
        const sp = this.fabricSprites.get(band.id);
        if (!sp) continue;
        const groundAnchorY = Math.max(0, Math.min(sp.height, band.sortY - band.topLeftY));
        mirrorItems.push({
          ...sp,
          anchorX: 0,
          anchorY: groundAnchorY,
          worldX: band.topLeftX,
          worldY: band.sortY + 4,
          sortY: band.sortY,
          finish: 'architectural',
          specialFx: 0,
          flipX: false,
        });
      }
      for (const lm of this.world.landmarks) {
        if (!lm.reflectInWater) continue;
        const sp = this.sprites.get(lm.id);
        if (!sp) continue;
        mirrorItems.push({
          ...sp,
          worldX: lm.worldX,
          worldY: lm.worldY + (lm.id === 'moon_bridge' ? 2 : 4),
          sortY: lm.sortY,
          finish: lm.finish,
          specialFx: lm.specialFx,
          flipX: false,
        });
      }
      for (const a of actors) {
        if (!a.reflectInWater) continue;
        mirrorItems.push({
          ...a.sprite,
          worldX: a.worldX,
          worldY: a.worldY + 3,
          sortY: a.sortY,
          finish: a.finish,
          specialFx: 0,
          flipX: a.flipX,
        });
      }
      mirrorItems.sort((a, b) => a.sortY - b.sortY);

      for (const item of mirrorItems) {
        this._drawGradedQuad(pGrade, {
          ...item,
          axisX: [item.flipX ? -1.0 : 1.0, 0.0],
          axisY: [0.0, -0.82],
          hover: false,
        });
      }

      if (trafficBatch?.mirrorVerts && trafficBatch.mirrorVerts.length > 0) {
        const pTraf = this.progTraffic;
        gl.useProgram(pTraf.program);
        gl.uniform1i(pTraf.u.u_check_facades, 0);
        gl.uniform4f(pTraf.u.u_bridge_rect, 0, 0, 0, 0);
        gl.uniform2f(pTraf.u.u_cam_pos, camPos[0], camPos[1]);
        gl.uniform2f(pTraf.u.u_cam_scale, camScale[0], camScale[1]);
        gl.uniform2f(pTraf.u.u_cam_offset, camOffset[0], camOffset[1]);
        gl.bindVertexArray(this.trafficMirrorVao);
        gl.bindBuffer(gl.ARRAY_BUFFER, this.trafficMirrorVbo);
        gl.bufferData(gl.ARRAY_BUFFER, trafficBatch.mirrorVerts, gl.DYNAMIC_DRAW);
        gl.drawArrays(gl.TRIANGLES, 0, trafficBatch.mirrorVerts.length / TRAFFIC_FLOATS_PER_VERT);
        gl.bindVertexArray(this.quadVao);
      }
    }

    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    this.offscreenDirty = false;
  }

  render(camera) {
    if (!this.world || !this.terrain) return;

    const gl = this.gl;
    const { cssW, cssH, dpr, fbW, fbH } = this.resizeIfNeeded();

    const sunDir = this._currentSunDir();
    const lightCount = this._syncLightUniforms();
    const actors = this._getAnimatedActors();

    const frameAstro = this.continuousMode
      ? this._cachedAstro
      : {
          ...evalAstronomical72h(this.clockHour),
          dawnAmount: this.dawnAmount,
          duskAmount: this.duskAmount,
          blueHourAmount: this.blueHourAmount,
          nightAmount: this.nightAmount,
          moonBridgeGlow: this.moonBridgeGlow,
          lightTrailGain: Math.min(1, this.duskAmount * 0.55 + this.nightAmount * 1.0 + this.dawnAmount * 0.3),
        };
    const trafficBatch = this.traffic.buildFrameBatches(this.simTime, frameAstro, {
      timelapseTrails: this.timelapseTrails,
      continuous: this.continuousMode,
    });

    this._renderOffscreen(sunDir, lightCount, actors, trafficBatch);

    const c = this.world.canvas;
    const tw = this.terrain.width;
    const th = this.terrain.height;

    const sceneCamPos = [c.originX, c.originY];
    const sceneCamScale = [2.0 / tw, 2.0 / th];
    const sceneCamOffset = [-1.0, -1.0];

    gl.bindFramebuffer(gl.FRAMEBUFFER, this.fboScene.fbo);
    gl.viewport(0, 0, tw, th);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.bindVertexArray(this.quadVao);
    gl.enable(gl.BLEND);
    gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

    // ---- PASS 1b: Organic Cutaway Slab Drop-Shadow ----
    const pSlab = this.progSlab;
    gl.useProgram(pSlab.program);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.terrain.islandClip);
    gl.uniform1i(pSlab.u.u_island_clip, 0);
    gl.uniform2f(pSlab.u.u_cam_pos, sceneCamPos[0], sceneCamPos[1]);
    gl.uniform2f(pSlab.u.u_cam_scale, sceneCamScale[0], sceneCamScale[1]);
    gl.uniform2f(pSlab.u.u_cam_offset, sceneCamOffset[0], sceneCamOffset[1]);
    gl.uniform2f(pSlab.u.u_size, tw, th);
    gl.uniform2f(pSlab.u.u_anchor, 0, 0);
    gl.uniform2f(pSlab.u.u_origin, c.originX, c.originY);
    gl.uniform2f(pSlab.u.u_axis_x, 1, 0);
    gl.uniform2f(pSlab.u.u_axis_y, 0, 1);
    gl.uniform4f(pSlab.u.u_uv_rect, 0, 0, 1, 1);
    gl.uniform2f(pSlab.u.u_canvas_size, tw, th);
    gl.uniform1f(pSlab.u.u_cliff_h, c.cliffHeight);
    gl.uniform1f(pSlab.u.u_dusk_amount, this.duskAmount);
    gl.uniform1f(pSlab.u.u_night_amount, this.nightAmount);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

    // ---- PASS 2a: River Bed ----
    const pGrade = this.progGrade;
    this._bindGradeCommon(pGrade, sceneCamPos, sceneCamScale, sceneCamOffset, sunDir, lightCount);
    this._drawGradedQuad(pGrade, {
      texDay: this.terrain.riverBed,
      texNorm: this.blackTex,
      texEmit: this.blackTex,
      hasNormal: false,
      hasEmit: false,
      width: tw,
      height: th,
      anchorX: 0,
      anchorY: 0,
      worldX: c.originX,
      worldY: c.originY,
      finish: 'ground',
    });

    // ---- PASS 3: Baietan / Shajichong / Lizhiwan Water Reflection & Ripples ----
    const pWater = this.progWater;
    gl.useProgram(pWater.program);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.terrain.riverMask);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.fboMirror.tex);
    gl.uniform1i(pWater.u.u_river_mask, 0);
    gl.uniform1i(pWater.u.u_reflection_tex, 1);
    gl.uniform2f(pWater.u.u_cam_pos, sceneCamPos[0], sceneCamPos[1]);
    gl.uniform2f(pWater.u.u_cam_scale, sceneCamScale[0], sceneCamScale[1]);
    gl.uniform2f(pWater.u.u_cam_offset, sceneCamOffset[0], sceneCamOffset[1]);
    gl.uniform2f(pWater.u.u_size, tw, th);
    gl.uniform2f(pWater.u.u_anchor, 0, 0);
    gl.uniform2f(pWater.u.u_origin, c.originX, c.originY);
    gl.uniform2f(pWater.u.u_axis_x, 1, 0);
    gl.uniform2f(pWater.u.u_axis_y, 0, 1);
    gl.uniform4f(pWater.u.u_uv_rect, 0, 0, 1, 1);
    gl.uniform2f(pWater.u.u_canvas_size, tw, th);
    gl.uniform1f(pWater.u.u_time_sec, this.timeSec);
    gl.uniform1f(pWater.u.u_dawn_amount, this.dawnAmount);
    gl.uniform1f(pWater.u.u_dusk_amount, this.duskAmount);
    gl.uniform1f(pWater.u.u_blue_hour_amount, this.blueHourAmount);
    gl.uniform1f(pWater.u.u_night_amount, this.nightAmount);
    gl.uniform1i(pWater.u.u_water_shimmer_count, this.shimmerCount);
    if (this.shimmerCount > 0) {
      gl.uniform4fv(pWater.u.u_water_shimmer_anchors, this.shimmerVec4);
      gl.uniform3fv(pWater.u.u_water_shimmer_colors, this.shimmerCol3);
    }
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

    // Subtle animated wakes behind Water Bus S06 & Baietan Night Cruises on water surface
    const wakeVerts = buildWakeVerts(actors, this.timeSec, this.nightAmount);
    if (wakeVerts) {
      const pTraf = this.progTraffic;
      gl.useProgram(pTraf.program);
      gl.uniform1i(pTraf.u.u_check_facades, 0);
      gl.uniform4f(pTraf.u.u_bridge_rect, 0, 0, 0, 0);
      gl.uniform2f(pTraf.u.u_cam_pos, sceneCamPos[0], sceneCamPos[1]);
      gl.uniform2f(pTraf.u.u_cam_scale, sceneCamScale[0], sceneCamScale[1]);
      gl.uniform2f(pTraf.u.u_cam_offset, sceneCamOffset[0], sceneCamOffset[1]);
      gl.bindVertexArray(this.wakeVao);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.wakeVbo);
      gl.bufferData(gl.ARRAY_BUFFER, wakeVerts, gl.DYNAMIC_DRAW);
      gl.drawArrays(gl.TRIANGLES, 0, wakeVerts.length / TRAFFIC_FLOATS_PER_VERT);
      gl.bindVertexArray(this.quadVao);
    }

    // ---- PASS 2b: Ground Plate + Cutaway Plinth ----
    this._bindGradeCommon(pGrade, sceneCamPos, sceneCamScale, sceneCamOffset, sunDir, lightCount);
    this._drawGradedQuad(pGrade, {
      texDay: this.terrain.groundDay,
      texNorm: this.terrain.groundNormal,
      texEmit: this.blackTex,
      hasNormal: this.terrain.hasNormal,
      hasEmit: false,
      width: tw,
      height: th,
      anchorX: 0,
      anchorY: 0,
      worldX: c.originX,
      worldY: c.originY,
      finish: 'ground',
    });

    // ---- PASS 4: Clipped Cast Shadows ----
    const pShadow = this.progShadow;
    gl.useProgram(pShadow.program);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.fboShadow.tex);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.terrain.islandClip);
    gl.uniform1i(pShadow.u.u_shadow_tex, 0);
    gl.uniform1i(pShadow.u.u_island_clip_tex, 1);
    gl.uniform2f(pShadow.u.u_cam_pos, sceneCamPos[0], sceneCamPos[1]);
    gl.uniform2f(pShadow.u.u_cam_scale, sceneCamScale[0], sceneCamScale[1]);
    gl.uniform2f(pShadow.u.u_cam_offset, sceneCamOffset[0], sceneCamOffset[1]);
    gl.uniform2f(pShadow.u.u_size, tw, th);
    gl.uniform2f(pShadow.u.u_anchor, 0, 0);
    gl.uniform2f(pShadow.u.u_origin, c.originX, c.originY);
    gl.uniform2f(pShadow.u.u_axis_x, 1, 0);
    gl.uniform2f(pShadow.u.u_axis_y, 0, 1);
    gl.uniform4f(pShadow.u.u_uv_rect, 0, 0, 1, 1);
    gl.uniform1f(pShadow.u.u_dusk_amount, this.duskAmount);
    gl.uniform1f(pShadow.u.u_night_amount, this.nightAmount);
    let shadowStrength = 1.0;
    if (this.continuousMode) {
      const nbT = Math.max(0, Math.min(1, (this.nightAmount - 0.32) / (0.75 - 0.32)));
      const nightShadowBlend = nbT * nbT * (3 - 2 * nbT);
      const elevT = Math.max(0, Math.min(1, (this.astroSunElev ?? 0.5) / 0.09));
      const sunHorizonFade = elevT * elevT * (3 - 2 * elevT);
      shadowStrength = sunHorizonFade * (1 - nightShadowBlend) + nightShadowBlend;
    }
    gl.uniform1f(pShadow.u.u_shadow_strength, shadowStrength);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

    // ---- PASS 2c: Depth-sorted city fabric, landmarks, ferries, traffic & pedestrians ----
    const drawList = [];

    for (const band of this.world.fabricBands || []) {
      const sp = this.fabricSprites.get(band.id);
      if (!sp) continue;
      drawList.push({
        ...sp,
        id: band.id,
        worldX: band.worldX,
        worldY: band.worldY,
        anchorX: band.anchorX,
        anchorY: band.anchorY,
        sortY: band.sortY,
        finish: 'architectural',
        specialFx: 0,
        hover: false,
        flipX: false,
      });
    }

    for (const lm of this.world.landmarks) {
      const sp = this.sprites.get(lm.id);
      if (!sp) continue;
      drawList.push({
        ...sp,
        id: lm.id,
        worldX: lm.worldX,
        worldY: lm.worldY,
        sortY: lm.sortY,
        finish: lm.finish,
        specialFx: lm.specialFx,
        hover: lm.id === this.hoveredId || lm.id === this.selectedId,
        flipX: false,
      });
    }

    for (const a of actors) {
      drawList.push({
        ...a.sprite,
        id: a.id,
        worldX: a.worldX,
        worldY: a.worldY,
        sortY: a.sortY,
        finish: a.finish,
        specialFx: 0,
        hover: false,
        flipX: a.flipX,
      });
    }

    drawList.sort((a, b) => a.sortY - b.sortY);

    const tItems = trafficBatch.items || [];
    const hasTraffic = tItems.length > 0 && trafficBatch.sceneVerts && trafficBatch.sceneVerts.length > 0;
    if (hasTraffic) {
      gl.bindBuffer(gl.ARRAY_BUFFER, this.trafficVbo);
      gl.bufferData(gl.ARRAY_BUFFER, trafficBatch.sceneVerts, gl.DYNAMIC_DRAW);
    }

    const pTraf = this.progTraffic;
    if (hasTraffic) {
      const bridge = drawList.find((item) => item.id === 'renmin_bridge' && item.hasNormal);
      gl.useProgram(pTraf.program);
      gl.activeTexture(gl.TEXTURE3);
      gl.bindTexture(gl.TEXTURE_2D, bridge?.texNorm || this.blackTex);
      gl.uniform1i(pTraf.u.u_bridge_normal, 3);
      gl.activeTexture(gl.TEXTURE4);
      gl.bindTexture(gl.TEXTURE_2D, this.terrain.facadeDepth || this.blackTex);
      gl.uniform1i(pTraf.u.u_facade_depth, 4);
      gl.uniform2f(pTraf.u.u_origin, c.originX, c.originY);
      gl.uniform1i(pTraf.u.u_check_facades, this.terrain.facadeDepth ? 1 : 0);
      if (bridge) {
        gl.uniform4f(pTraf.u.u_bridge_rect, bridge.worldX - bridge.anchorX,
          bridge.worldY - bridge.anchorY, bridge.width, bridge.height);
      } else {
        gl.uniform4f(pTraf.u.u_bridge_rect, 0, 0, 0, 0);
      }
    }

    let ti = 0;
    let gradeBound = false;

    const flushTrafficUpTo = (maxSortY) => {
      if (!hasTraffic || ti >= tItems.length || tItems[ti].sortY > maxSortY) return;
      const startVert = tItems[ti].offsetVerts;
      let vertCount = 0;
      while (ti < tItems.length && tItems[ti].sortY <= maxSortY) {
        vertCount += tItems[ti].countVerts;
        ti++;
      }
      if (vertCount > 0) {
        gl.useProgram(pTraf.program);
        gl.uniform2f(pTraf.u.u_cam_pos, sceneCamPos[0], sceneCamPos[1]);
        gl.uniform2f(pTraf.u.u_cam_scale, sceneCamScale[0], sceneCamScale[1]);
        gl.uniform2f(pTraf.u.u_cam_offset, sceneCamOffset[0], sceneCamOffset[1]);
        gl.bindVertexArray(this.trafficVao);
        gl.drawArrays(gl.TRIANGLES, startVert, vertCount);
        gl.bindVertexArray(this.quadVao);
        gradeBound = false;
      }
    };

    for (const item of drawList) {
      flushTrafficUpTo(item.sortY);
      if (!gradeBound) {
        this._bindGradeCommon(pGrade, sceneCamPos, sceneCamScale, sceneCamOffset, sunDir, lightCount);
        gradeBound = true;
      }
      this._drawGradedQuad(pGrade, {
        ...item,
        axisX: [item.flipX ? -1.0 : 1.0, 0.0],
        axisY: [0.0, 1.0],
      });
    }
    flushTrafficUpTo(Infinity);

    // ---- PASS 5: Atmosphere Overlay ----
    const pAtmos = this.progAtmos;
    gl.useProgram(pAtmos.program);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.terrain.islandClip);
    gl.uniform1i(pAtmos.u.u_island_clip_tex, 0);
    gl.uniform2f(pAtmos.u.u_cam_pos, sceneCamPos[0], sceneCamPos[1]);
    gl.uniform2f(pAtmos.u.u_cam_scale, sceneCamScale[0], sceneCamScale[1]);
    gl.uniform2f(pAtmos.u.u_cam_offset, sceneCamOffset[0], sceneCamOffset[1]);
    gl.uniform2f(pAtmos.u.u_size, tw, th);
    gl.uniform2f(pAtmos.u.u_anchor, 0, 0);
    gl.uniform2f(pAtmos.u.u_origin, c.originX, c.originY);
    gl.uniform2f(pAtmos.u.u_axis_x, 1, 0);
    gl.uniform2f(pAtmos.u.u_axis_y, 0, 1);
    gl.uniform4f(pAtmos.u.u_uv_rect, 0, 0, 1, 1);
    gl.uniform2f(pAtmos.u.u_canvas_size, tw, th);
    gl.uniform2f(pAtmos.u.u_canvas_center, c.originX + tw * 0.5, c.originY + th * 0.5);
    gl.uniform1f(pAtmos.u.u_time_sec, this.timeSec);
    gl.uniform1f(pAtmos.u.u_dusk_amount, this.duskAmount);
    gl.uniform1f(pAtmos.u.u_night_amount, this.nightAmount);
    gl.uniform3f(pAtmos.u.u_sun_dir, sunDir[0], sunDir[1], sunDir[2]);
    gl.uniform1i(pAtmos.u.u_point_light_count, lightCount);
    if (lightCount > 0) {
      gl.uniform4fv(pAtmos.u.u_point_lights, this.lightVec4);
      gl.uniform3fv(pAtmos.u.u_point_light_colors, this.lightCol3);
    }
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

    // =========================================================================
    // FINAL VIEWPORT PASS: Paper Backdrop + Crisp Scene Blit
    // =========================================================================
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, fbW, fbH);
    gl.bindVertexArray(this.quadVao);

    let renderCamX = camera.x;
    let renderCamY = camera.y;
    const physZoom = camera.zoom * dpr;
    if (!camera.isDragging && !camera.target && !this.smoothGlide && physZoom >= 0.5) {
      const snappedOriginX = Math.round((c.originX - camera.x) * physZoom + fbW * 0.5);
      const snappedOriginY = Math.round((c.originY - camera.y) * physZoom + fbH * 0.5);
      renderCamX = c.originX - (snappedOriginX - fbW * 0.5) / physZoom;
      renderCamY = c.originY - (snappedOriginY - fbH * 0.5) / physZoom;
    }

    const camPos = [renderCamX, renderCamY];
    const camScale = [(2.0 * camera.zoom) / cssW, (-2.0 * camera.zoom) / cssH];
    const camOffset = [0.0, 0.0];

    gl.disable(gl.BLEND);
    const pPaper = this.progPaper;
    gl.useProgram(pPaper.program);
    gl.uniform1f(pPaper.u.u_dawn_amount, this.dawnAmount);
    gl.uniform1f(pPaper.u.u_dusk_amount, this.duskAmount);
    gl.uniform1f(pPaper.u.u_blue_hour_amount, this.blueHourAmount);
    gl.uniform1f(pPaper.u.u_night_amount, this.nightAmount);
    gl.uniform1f(pPaper.u.u_moon_phase, this.moonPhase);
    gl.uniform1f(pPaper.u.u_time_sec, this.timeSec);
    gl.uniform2f(pPaper.u.u_viewport_size, cssW, cssH);
    gl.uniform1f(pPaper.u.u_pixel_scale, Math.max(1.0, Math.min(4.0, physZoom)));
    gl.uniform2f(pPaper.u.u_cam_pos, renderCamX, renderCamY);
    gl.uniform1f(pPaper.u.u_cam_zoom, camera.zoom);
    gl.uniform2f(pPaper.u.u_axis_center, this.world.axisCenter.x, this.world.axisCenter.y);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    const pBlit = this.progBlit;
    gl.useProgram(pBlit.program);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.fboScene.tex);
    gl.uniform1i(pBlit.u.u_scene_tex, 0);
    gl.uniform2f(pBlit.u.u_scene_size, tw, th);
    gl.uniform2f(pBlit.u.u_cam_pos, camPos[0], camPos[1]);
    gl.uniform2f(pBlit.u.u_cam_scale, camScale[0], camScale[1]);
    gl.uniform2f(pBlit.u.u_cam_offset, camOffset[0], camOffset[1]);
    gl.uniform2f(pBlit.u.u_size, tw, th);
    gl.uniform2f(pBlit.u.u_anchor, 0, 0);
    gl.uniform2f(pBlit.u.u_origin, c.originX, c.originY);
    gl.uniform2f(pBlit.u.u_axis_x, 1, 0);
    gl.uniform2f(pBlit.u.u_axis_y, 0, 1);
    gl.uniform4f(pBlit.u.u_uv_rect, 0, 0, 1, 1);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }

  pickLandmark(worldX, worldY) {
    if (!this.world) return null;
    const list = this.world.landmarks;
    for (let i = list.length - 1; i >= 0; i--) {
      const lm = list[i];
      const sp = this.sprites.get(lm.id);
      if (!sp) continue;
      const lx = Math.floor(worldX - lm.worldX + sp.anchorX);
      const ly = Math.floor(worldY - lm.worldY + sp.anchorY);
      if (lx < 0 || ly < 0 || lx >= sp.width || ly >= sp.height) continue;
      if (sp.alphaData) {
        if (sp.alphaData[ly * sp.width + lx] > 20) return lm;
      } else {
        return lm;
      }
    }
    return null;
  }
}
