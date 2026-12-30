/**
 * Main entry point for the Guangzhou Baietan–Shamian–Yongqingfang Paper Diorama.
 */

import { loadWorldData } from './world_data.js';
import {
  generateFallbackTerrain,
  generateFallbackLandmark,
  generateWaterBusSprite,
  generateCruiseBoatSprite,
} from './fallback_art.js';
import { DioramaCamera } from './camera.js';
import { DioramaRenderer } from './renderer.js';
import { attachMusic } from './music.js';

const TIME_MODES = ['day', 'dusk', 'night'];

function loadImageOptional(url) {
  if (!url) return Promise.resolve(null);
  return new Promise((resolve) => {
    const img = new Image();
    img.decoding = 'async';
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = url;
  });
}

async function boot() {
  const canvas = document.getElementById('diorama-canvas');
  const credits = document.querySelector('.credits');
  document.addEventListener('pointerdown', (event) => {
    if (credits.open && !credits.contains(event.target)) credits.open = false;
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && credits.open) {
      credits.open = false;
      credits.querySelector('summary').focus();
    }
  });

  const popoverEl = document.getElementById('landmark-popover');
  const popoverTitleEl = document.getElementById('popover-title');
  const popoverTagEl = document.getElementById('popover-tag');
  const popoverCaptionEl = document.getElementById('popover-caption');
  const popoverCloseBtn = document.getElementById('popover-close');
  const stationDotsEl = document.getElementById('station-dots');
  const timeBtns = [...document.querySelectorAll('.time-toggle .pill-btn[data-time]')];
  const timelapseBtn = document.getElementById('btn-timelapse');
  const timelapseClockEl = document.getElementById('timelapse-clock');
  const zoomBtn = document.getElementById('btn-zoom-step');
  const resetBtn = document.getElementById('btn-reset');
  const pauseBtn = document.getElementById('btn-pause');
  const iconPause = document.getElementById('icon-pause');
  const iconPlay = document.getElementById('icon-play');
  const titleBadgeEl = document.querySelector('.title-badge');
  const controlPillEl = document.querySelector('.control-pill');
  const music = attachMusic(document.getElementById('btn-music'), document.getElementById('music-level'));

  const world = await loadWorldData();

  const titleMain = document.querySelector('.title-main');
  if (titleMain && world.title?.zh) titleMain.textContent = world.title.zh;

  const renderer = new DioramaRenderer(canvas);
  renderer.setWorld(world);

  let paused = false;
  let timelapseActive = true;
  const TIMELAPSE_HOURS_PER_SEC = 24 / 48; // Same period as the independently started music.
  let unwrappedClockHour = 6.0;
  let activeStationIndex = 0;
  let selectedLandmark = null;
  let readyResolve = null;
  let isReady = false;
  const readyPromise = new Promise((r) => { readyResolve = r; });

  const assetStatus = {
    terrainReal: false,
    canvasSize: [world.canvas.width, world.canvas.height],
    landmarksReal: [],
    landmarksFallback: [],
    fabricBandCount: 0,
    fabricBuildingCount: 0,
  };

  renderer.setDynamicSprite('ferry_s06', generateWaterBusSprite());
  renderer.setDynamicSprite('cruise_gold', generateCruiseBoatSprite('gold'));
  renderer.setDynamicSprite('cruise_cyan', generateCruiseBoatSprite('cyan'));

  async function loadTerrain() {
    const p = world.plates;
    const [day, norm, bed, mask, clip, facadeDepth] = await Promise.all([
      loadImageOptional(p.groundDay),
      loadImageOptional(p.groundNormal),
      loadImageOptional(p.riverBed),
      loadImageOptional(p.riverMask),
      loadImageOptional(p.islandClip),
      loadImageOptional(world.facadeDepth),
    ]);
    if (day && bed && mask && clip) {
      const w = day.naturalWidth || day.width;
      const h = day.naturalHeight || day.height;
      assetStatus.terrainReal = true;
      assetStatus.canvasSize = [w, h];
      renderer.setTerrainPlates({
        groundDay: day,
        groundNormal: norm,
        riverBed: bed,
        riverMask: mask,
        islandClip: clip,
        facadeDepth,
        width: w,
        height: h,
        isFallback: false,
      });
    } else {
      assetStatus.terrainReal = false;
      const fb = generateFallbackTerrain(world.canvas);
      renderer.setTerrainPlates({ ...fb, isFallback: true });
    }
  }

  async function loadLandmarks() {
    await Promise.all(
      world.landmarks.map(async (lm) => {
        const [day, norm, emit] = await Promise.all([
          loadImageOptional(lm.files.day),
          loadImageOptional(lm.files.normal),
          loadImageOptional(lm.files.emit),
        ]);
        if (day) {
          assetStatus.landmarksReal.push(lm.id);
          renderer.setSprite(lm.id, {
            day,
            normal: norm,
            emit,
            width: day.naturalWidth || day.width,
            height: day.naturalHeight || day.height,
            anchorX: lm.anchorX ?? Math.floor((day.naturalWidth || day.width) * 0.5),
            anchorY: lm.anchorY ?? ((day.naturalHeight || day.height) - 8),
            isFallback: false,
          });
        } else {
          assetStatus.landmarksFallback.push(lm.id);
          renderer.setSprite(lm.id, generateFallbackLandmark(lm));
        }
      })
    );
  }

  async function loadFabricBands() {
    const bands = world.fabricBands || [];
    if (bands.length === 0) return;
    let loadedBands = 0;
    let loadedBuildings = 0;
    await Promise.all(
      bands.map(async (band) => {
        const [day, norm, emit] = await Promise.all([
          loadImageOptional(band.files.day),
          loadImageOptional(band.files.normal),
          loadImageOptional(band.files.emit),
        ]);
        if (day) {
          loadedBands++;
          loadedBuildings += band.buildingCount || 0;
          renderer.setFabricBand(band.id, {
            day,
            normal: norm,
            emit,
            width: band.width || day.naturalWidth || day.width,
            height: band.height || day.naturalHeight || day.height,
            anchorX: band.anchorX,
            anchorY: band.anchorY,
          });
        }
      })
    );
    assetStatus.fabricBandCount = loadedBands;
    assetStatus.fabricBuildingCount = loadedBuildings || (loadedBands > 0 ? world.fabricBuildingCount : 0);
  }

  function updatePopoverPosition() {
    if (!selectedLandmark || popoverEl.hidden) return;
    const sp = camera.worldToScreen(
      selectedLandmark.worldX,
      selectedLandmark.worldY - Math.min((selectedLandmark.heightPx || 36) * 0.55, 68)
    );
    const pad = 16;
    const pw = popoverEl.offsetWidth || 236;
    const ph = popoverEl.offsetHeight || 80;
    let left = sp.x - pw * 0.5;
    let top = sp.y - ph - 14;
    left = Math.max(pad, Math.min(window.innerWidth - pw - pad, left));
    top = Math.max(64, Math.min(window.innerHeight - ph - 82, top));
    popoverEl.style.left = `${Math.round(left)}px`;
    popoverEl.style.top = `${Math.round(top)}px`;
  }

  function openPopover(lm) {
    selectedLandmark = lm || null;
    renderer.selectedId = lm ? lm.id : null;
    if (!lm) {
      popoverEl.hidden = true;
      return;
    }
    popoverTitleEl.textContent = lm.nameZh;
    popoverTagEl.textContent = lm.tagZh || '';
    popoverTagEl.hidden = !lm.tagZh;
    popoverCaptionEl.textContent = lm.caption || '';
    popoverEl.hidden = false;
    updatePopoverPosition();
  }

  function updateZoomLabel() {
    const z = camera.zoom;
    const overviewZ = camera.computeOverviewZoom();
    if (Math.abs(z - overviewZ) < 0.04 && z < 0.95) {
      zoomBtn.textContent = '全景';
    } else {
      const rounded = Math.abs(z - Math.round(z)) < 0.06 ? `${Math.round(z)}×` : `${z.toFixed(1)}×`;
      zoomBtn.textContent = rounded;
    }
  }

  let clockForceHidden = false;

  function syncTimelapseUI(clockLabel = null, forceActiveBtn = false) {
    const active = timelapseActive || forceActiveBtn;
    if (timelapseBtn) {
      timelapseBtn.classList.toggle('is-active', active);
      timelapseBtn.setAttribute('aria-pressed', String(active));
    }
    if (timelapseClockEl) {
      timelapseClockEl.hidden = clockForceHidden;
      if (clockLabel) timelapseClockEl.textContent = clockLabel;
    }
  }

  function setTimeOfDay(mode, instant = false) {
    if (!TIME_MODES.includes(mode)) return;
    timelapseActive = false;
    renderer.setTimeOfDay(mode, instant);
    document.documentElement.setAttribute('data-theme', mode);
    for (const btn of timeBtns) {
      const active = btn.dataset.time === mode;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-checked', String(active));
    }
    syncTimelapseUI(renderer._cachedAstro?.clockLabel || null, false);
  }

  function setTimelapseActive(enable, startHour = null) {
    timelapseActive = !!enable;
    if (timelapseActive) {
      setPaused(false);
      document.documentElement.classList.remove('no-theme-transition');
      if (typeof startHour === 'number' && Number.isFinite(startHour)) {
        unwrappedClockHour = startHour;
      } else if (!renderer.continuousMode) {
        const targetMod = ((renderer.clockHour % 24) + 24) % 24;
        const curMod = ((unwrappedClockHour % 24) + 24) % 24;
        let delta = targetMod - curMod;
        if (delta < 0) delta += 24;
        unwrappedClockHour += delta;
      }
      for (const btn of timeBtns) {
        btn.classList.remove('is-active');
        btn.setAttribute('aria-checked', 'false');
      }
      const astro = renderer.setContinuousHour(unwrappedClockHour, {
        timelapseTrails: true,
        deterministicSimTime: true,
      });
      document.documentElement.setAttribute('data-theme', astro.uiTheme);
      syncTimelapseUI(astro.clockLabel, true);
    } else {
      setTimeOfDay(renderer.mode, false);
    }
  }

  function cycleTimeOfDay() {
    const idx = (TIME_MODES.indexOf(renderer.mode) + 1) % TIME_MODES.length;
    setTimeOfDay(TIME_MODES[idx], false);
  }

  function setPaused(next) {
    paused = !!next;
    music.setPaused(paused);
    iconPause.hidden = paused;
    iconPlay.hidden = !paused;
  }

  const stationButtons = [];
  function setStation(index, instant = false) {
    const st = world.stations[index];
    if (!st) return;
    activeStationIndex = index;
    for (let i = 0; i < stationButtons.length; i++) {
      stationButtons[i].classList.toggle('is-active', i === index);
    }
    const targetZoom = index === 0 ? camera.computeOverviewZoom() : st.zoom;
    camera.focus(st.worldX, st.worldY, targetZoom, instant);
  }

  world.stations.forEach((st, idx) => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'station-dot' + (idx === 0 ? ' is-active' : '');
    btn.dataset.label = `${st.key} · ${st.label}`;
    btn.setAttribute('aria-label', st.label);
    btn.addEventListener('click', () => {
      openPopover(null);
      setStation(idx, false);
    });
    stationDotsEl.appendChild(btn);
    stationButtons.push(btn);
  });

  const camera = new DioramaCamera(canvas, {
    center: world.cameraDefaults.center,
    bounds: world.cameraDefaults.bounds,
    minZoom: world.cameraDefaults.minZoom,
    maxZoom: world.cameraDefaults.maxZoom,
    zoomPresets: world.cameraDefaults.zoomPresets,
    overviewSpan: world.cameraDefaults.overviewSpan,
    defaultZoom: world.cameraDefaults.zoom,
    onClick: (wx, wy) => {
      const hit = renderer.pickLandmark(wx, wy);
      if (hit) {
        openPopover(selectedLandmark && selectedLandmark.id === hit.id ? null : hit);
      } else {
        openPopover(null);
      }
    },
    onHover: (wx, wy) => {
      const hit = renderer.pickLandmark(wx, wy);
      renderer.hoveredId = hit ? hit.id : null;
      canvas.classList.toggle('is-hovering', !!hit);
    },
    onCycleLight: cycleTimeOfDay,
    onStation: (idx) => {
      if (idx >= 0 && idx < world.stations.length) {
        openPopover(null);
        setStation(idx, false);
      }
    },
    onTogglePause: () => setPaused(!paused),
    onToggleTimelapse: () => setTimelapseActive(!timelapseActive),
    onEscape: () => openPopover(null),
    onChange: () => {
      updateZoomLabel();
      updatePopoverPosition();
    },
  });

  for (const btn of timeBtns) {
    btn.addEventListener('click', () => setTimeOfDay(btn.dataset.time, false));
  }
  if (timelapseBtn) {
    timelapseBtn.addEventListener('click', () => setTimelapseActive(!timelapseActive));
  }
  zoomBtn.addEventListener('click', () => camera.cycleZoomPreset());
  resetBtn.addEventListener('click', () => {
    openPopover(null);
    activeStationIndex = 0;
    for (let i = 0; i < stationButtons.length; i++) {
      stationButtons[i].classList.toggle('is-active', i === 0);
    }
    camera.resetOverview(false);
  });
  pauseBtn.addEventListener('click', () => setPaused(!paused));
  popoverCloseBtn.addEventListener('click', () => openPopover(null));
  window.addEventListener('resize', () => updatePopoverPosition());

  await Promise.all([loadTerrain(), loadLandmarks(), loadFabricBands()]);
  camera.resetOverview(true);
  updateZoomLabel();

  // Start continuous 48s day/night showcase at 06:00 sunrise
  setTimelapseActive(true, 6.0);

  let lastFrameTime = performance.now();
  let renderedFrames = 0;
  document.addEventListener('visibilitychange', () => {
    lastFrameTime = performance.now();
  });

  function frame(now) {
    const stamp = Math.max(now, lastFrameTime);
    // Zero background catch-up jump on tab visibility resume
    const elapsed = document.hidden ? 0 : (stamp - lastFrameTime) / 1000;
    const dt = Math.min(0.05, elapsed);
    lastFrameTime = stamp;

    if (!paused) {
      if (timelapseActive) {
        unwrappedClockHour += elapsed * TIMELAPSE_HOURS_PER_SEC;
        const astro = renderer.setContinuousHour(unwrappedClockHour, {
          timelapseTrails: true,
          deterministicSimTime: true,
        });
        document.documentElement.setAttribute('data-theme', astro.uiTheme);
        syncTimelapseUI(astro.clockLabel, true);
      } else {
        renderer.timeSec += dt;
        renderer.simTime += dt;
      }
    }
    renderer.updateLighting(dt);
    camera.update(dt);
    renderer.render(camera);

    renderedFrames++;
    if (!isReady && renderedFrames >= 2) {
      isReady = true;
      document.getElementById('viewer-status').hidden = true;
      readyResolve?.();
      requestAnimationFrame(music.start);
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  const api = {
    setTimeOfDay(mode, opts = {}) {
      const instant = opts.instant !== false;
      renderer.smoothGlide = false;
      setTimeOfDay(mode, instant);
      if (!opts.deferRender) renderer.render(camera);
    },
    setTimelapseHour(hour, opts = {}) {
      timelapseActive = false;
      setPaused(true);
      document.documentElement.classList.add('no-theme-transition');
      const hVal = Number(hour) || 0;
      unwrappedClockHour = hVal;
      const timelapseTrails = opts.timelapseTrails !== false;
      const showClock = opts.showClock !== false;
      const smoothGlide = opts.smoothGlide !== undefined ? !!opts.smoothGlide : renderer.smoothGlide;
      const astro = renderer.setContinuousHour(hVal, {
        timelapseTrails,
        smoothGlide,
        deterministicSimTime: true,
      });
      document.documentElement.setAttribute('data-theme', astro.uiTheme);
      for (const btn of timeBtns) {
        btn.classList.remove('is-active');
        btn.setAttribute('aria-checked', 'false');
      }
      if (timelapseBtn) {
        timelapseBtn.classList.toggle('is-active', showClock);
        timelapseBtn.setAttribute('aria-pressed', String(showClock));
      }
      clockForceHidden = !showClock;
      syncTimelapseUI(astro.clockLabel, showClock);
      if (!opts.deferRender) renderer.render(camera);
      return astro;
    },
    setUiVisible(visibleOrOpts) {
      if (typeof visibleOrOpts === 'boolean') {
        const show = visibleOrOpts;
        if (controlPillEl) controlPillEl.hidden = !show;
        if (titleBadgeEl) titleBadgeEl.hidden = !show;
        clockForceHidden = !show;
        if (timelapseClockEl) timelapseClockEl.hidden = !show;
      } else if (visibleOrOpts && typeof visibleOrOpts === 'object') {
        if (controlPillEl && visibleOrOpts.pill !== undefined) controlPillEl.hidden = !visibleOrOpts.pill;
        if (titleBadgeEl && visibleOrOpts.badge !== undefined) titleBadgeEl.hidden = !visibleOrOpts.badge;
        if (timelapseClockEl && visibleOrOpts.clock !== undefined) {
          clockForceHidden = !visibleOrOpts.clock;
          timelapseClockEl.hidden = clockForceHidden;
        }
      }
    },
    renderNow() {
      renderer.render(camera);
    },
    toggleTimelapse(enable) {
      const next = enable === undefined ? !timelapseActive : !!enable;
      renderer.smoothGlide = false;
      setTimelapseActive(next);
      return timelapseActive;
    },
    focusCamera(x, y, zoom = camera.zoom, opts = {}) {
      const instant = opts.instant !== false;
      if (opts.smoothGlide !== undefined) renderer.smoothGlide = !!opts.smoothGlide;
      camera.focus(x, y, zoom, instant);
      updateZoomLabel();
      updatePopoverPosition();
      if (!opts.deferRender) renderer.render(camera);
    },
    focusLandmark(id, opts = {}) {
      const lm = world.landmarks.find((l) => l.id === id);
      if (!lm) return false;
      const zoom = opts.zoom ?? 2.0;
      const instant = opts.instant !== false;
      camera.focus(lm.worldX, lm.worldY - Math.min((lm.heightPx || 36) * 0.4, 48), zoom, instant);
      if (opts.openPopover !== false) openPopover(lm);
      updateZoomLabel();
      updatePopoverPosition();
      renderer.render(camera);
      return true;
    },
    openPopover(id) {
      if (!id) {
        openPopover(null);
      } else {
        const lm = world.landmarks.find((l) => l.id === id);
        if (lm) openPopover(lm);
      }
    },
    setStation(idx, opts = {}) {
      setStation(idx, opts.instant !== false);
      renderer.render(camera);
    },
    setPaused(flag) {
      setPaused(flag);
    },
    setTime(seconds) {
      renderer.timeSec = Number(seconds) || 0;
      renderer.simTime = Number(seconds) || 0;
      renderer.offscreenDirty = true;
      renderer.render(camera);
    },
    resetOverview(opts = {}) {
      openPopover(null);
      camera.resetOverview(opts.instant !== false);
      updateZoomLabel();
      renderer.render(camera);
    },
    waitReady() {
      return readyPromise;
    },
    getState() {
      return {
        mode: renderer.mode,
        clockHour: renderer.clockHour,
        clockLabel: renderer._cachedAstro?.clockLabel || null,
        timelapseActive,
        timelapseHoursPerSec: TIMELAPSE_HOURS_PER_SEC,
        dawnAmount: renderer.dawnAmount,
        duskAmount: renderer.duskAmount,
        blueHourAmount: renderer.blueHourAmount,
        nightAmount: renderer.nightAmount,
        moonBridgeGlow: renderer.moonBridgeGlow,
        sunDir: renderer._currentSunDir(),
        shadowSweep: renderer.astroShadowSweep,
        simTime: renderer.simTime,
        timeSec: renderer.timeSec,
        paused,
        musicEnabled: music.isEnabled(),
        audioState: music.getAudioState(),
        camera: { x: camera.x, y: camera.y, zoom: camera.zoom },
        selectedLandmark: selectedLandmark?.id || null,
        activeStationIndex,
        fabricBandCount: assetStatus.fabricBandCount,
        fabricBuildingCount: assetStatus.fabricBuildingCount,
        trafficLoaded: renderer.traffic.loaded,
        vehicleCount: renderer.traffic.activeVehicleCount,
        pedestrianCount: renderer.traffic.activePedestrianCount,
        trafficStats: renderer.traffic.stats,
        assetStatus,
      };
    },
    listLandmarks() {
      return world.landmarks.map((l) => ({
        id: l.id,
        nameZh: l.nameZh,
        tagZh: l.tagZh,
        worldX: l.worldX,
        worldY: l.worldY,
      }));
    },
  };

  window.__BAIETAN_DIORAMA__ = api;
  window.__GZ_DIORAMA__ = api;
}

boot().catch((err) => {
  const status = document.getElementById('viewer-status');
  status.textContent = err.message.includes('WebGL2')
    ? '当前浏览器无法使用 WebGL 2。请开启图形加速或换用支持 WebGL 2 的浏览器。'
    : '地图载入失败，请刷新页面或重新下载完整的展示文件。';
  console.error('[Baietan Diorama] Boot failed:', err);
});
