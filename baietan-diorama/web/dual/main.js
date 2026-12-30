/**
 * Dual-Scene Guangzhou Paper Diorama Orchestrator
 * (`广州 · 新中轴` ⇄ `广州 · 西关` in-page hot switch with smooth visual & audio crossfade).
 */

import { DioramaCamera } from '../js/camera.js';
import { DioramaRenderer as GzDioramaRenderer } from '../../../gz-diorama/web/js/renderer.js';
import {
  generateFallbackTerrain as gzFallbackTerrain,
  generateFallbackLandmark as gzFallbackLandmark,
  generateCruiseBoatSprite as gzCruiseBoatSprite,
  generateTramSprite as gzTramSprite,
} from '../../../gz-diorama/web/js/fallback_art.js';
import { DioramaRenderer as BaietanDioramaRenderer } from '../js/renderer.js';
import {
  generateFallbackTerrain as baietanFallbackTerrain,
  generateFallbackLandmark as baietanFallbackLandmark,
  generateWaterBusSprite as baietanWaterBusSprite,
  generateCruiseBoatSprite as baietanCruiseBoatSprite,
} from '../js/fallback_art.js';
import { attachDualMusic } from '../js/scene_music.js';

const TIME_MODES = ['day', 'dusk', 'night'];
const TIMELAPSE_HOURS_PER_SEC = 24 / 48; // Exact 0.5 hr/s = 48s per 24h day
const VISUAL_FADE_HALF_MS = 125;         // 125ms out + 125ms in = ~250ms transition

const SCENE_CONFIG = {
  gz: {
    id: 'gz',
    dataScriptId: 'city-data',
    trackElementId: 'track-gz',
    pageTitle: '广州 · 新中轴',
    canvasAriaLabel: '广州新中轴微缩像素地图',
    RendererClass: GzDioramaRenderer,
    hasDistrictMarkers: true,
    useTallPopoverSide: true,
    installDynamicSprites(renderer) {
      renderer.setDynamicSprite('boat_gold', gzCruiseBoatSprite('gold'));
      renderer.setDynamicSprite('boat_cyan', gzCruiseBoatSprite('cyan'));
      renderer.setDynamicSprite('tram', gzTramSprite());
    },
    makeFallbackTerrain(world) {
      return gzFallbackTerrain(world.canvas, world.grid);
    },
    makeFallbackLandmark(lm) {
      return gzFallbackLandmark(lm);
    },
  },
  baietan: {
    id: 'baietan',
    dataScriptId: 'city-data-baietan',
    trackElementId: 'track-baietan',
    pageTitle: '广州 · 西关',
    canvasAriaLabel: '广州西关微缩像素地图',
    RendererClass: BaietanDioramaRenderer,
    hasDistrictMarkers: false,
    useTallPopoverSide: false,
    installDynamicSprites(renderer) {
      renderer.setDynamicSprite('ferry_s06', baietanWaterBusSprite());
      renderer.setDynamicSprite('cruise_gold', baietanCruiseBoatSprite('gold'));
      renderer.setDynamicSprite('cruise_cyan', baietanCruiseBoatSprite('cyan'));
    },
    makeFallbackTerrain(world) {
      return baietanFallbackTerrain(world.canvas);
    },
    makeFallbackLandmark(lm) {
      return baietanFallbackLandmark(lm);
    },
  },
};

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

async function readScene(scriptId) {
  const el = document.getElementById(scriptId);
  if (el?.dataset.src) {
    const response = await fetch(el.dataset.src, { priority: 'high' });
    if (!response.ok) throw new Error(`Map request failed (${response.status})`);
    return response.json();
  }
  if (!el?.textContent) throw new Error(`Missing scene JSON #${scriptId}`);
  return JSON.parse(el.textContent);
}

function waitMs(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function boot() {
  // Double-clicking the whole hosted folder should also work without a server.
  if (location.protocol === 'file:' && document.getElementById('city-data')?.dataset.src) {
    location.replace('./offline.html' + location.search + location.hash);
    return;
  }
  const canvas = document.getElementById('diorama-canvas');
  const credits = document.querySelector('.credits');
  document.addEventListener('pointerdown', (event) => {
    if (credits?.open && !credits.contains(event.target)) credits.open = false;
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && credits?.open) {
      credits.open = false;
      credits.querySelector('summary')?.focus();
    }
  });

  const switcherEl = document.querySelector('.scene-switcher');
  const sceneStatus = document.getElementById('scene-status');
  const sceneTabBtns = [...document.querySelectorAll('.scene-tab[data-scene]')];
  const districtMarkersEl = document.getElementById('district-markers');
  const popoverEl = document.getElementById('landmark-popover');
  const popoverTitleEl = document.getElementById('popover-title');
  const popoverMetaEl = document.getElementById('popover-meta');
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
  const controlPillEl = document.querySelector('.control-pill');

  // The same player accepts local URLs and offline data URIs.
  const trackMap = {};
  for (const cfg of Object.values(SCENE_CONFIG)) {
    const trackEl = document.getElementById(cfg.trackElementId);
    trackMap[cfg.id] = {
      title: trackEl?.dataset.title || cfg.pageTitle,
      uri: trackEl?.dataset.track || '',
    };
  }

  // A shared link opens the requested district without first decoding the other map.
  const linkedScene = () => ['#xiguan', '#baietan'].includes(location.hash) ? 'baietan' : 'gz';
  let activeSceneId = linkedScene();
  let requestedSceneId = activeSceneId;
  function syncHash() {
    if (linkedScene() === activeSceneId || !/^https?:$/.test(location.protocol)) return;
    const url = new URL(location.href);
    url.hash = activeSceneId === 'baietan' ? 'xiguan' : '';
    history.replaceState(history.state, '', url);
  }
  const music = attachDualMusic(
    document.getElementById('btn-music'),
    document.getElementById('music-level'),
    trackMap,
    activeSceneId
  );

  // Lazy-created, cached WebGL2 scene sessions (max 2 sessions total -> zero texture leak on switch)
  const sessions = new Map();
  const sessionPromises = new Map();
  const sessionCreateCounts = { gz: 0, baietan: 0 };

  let activeSession = null;
  let switchRevision = 0;

  // Shared cross-scene temporal & UI state
  let paused = false;
  let timelapseActive = true;
  let continuousLighting = true;
  let lockedTimelapseTrails = true;
  let manualMode = 'day';
  let unwrappedClockHour = 6.0;
  let sharedTimeSec = 0.0;
  let sharedSimTime = 0.0;
  let activeStationIndex = 0;
  let selectedLandmark = null;
  let clockForceHidden = false;
  let stationButtons = [];
  let districtNodes = [];

  let readyResolve = null;
  let isReady = false;
  const readyPromise = new Promise((r) => { readyResolve = r; });

  async function ensureSession(sceneId) {
    if (sessions.has(sceneId)) return sessions.get(sceneId);
    if (sessionPromises.has(sceneId)) return sessionPromises.get(sceneId);

    const cfg = SCENE_CONFIG[sceneId];
    if (!cfg) throw new Error(`Unknown scene id: ${sceneId}`);

    const task = (async () => {
      const world = await readScene(cfg.dataScriptId);
      const renderer = new cfg.RendererClass(canvas);
      renderer.setWorld(world);
      cfg.installDynamicSprites(renderer);

      const assetStatus = {
        terrainReal: false,
        canvasSize: [world.canvas.width, world.canvas.height],
        landmarksReal: [],
        landmarksFallback: [],
        fabricBandCount: 0,
        fabricBuildingCount: 0,
      };

      const loadTerrain = async () => {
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
          const fb = cfg.makeFallbackTerrain(world);
          renderer.setTerrainPlates({ ...fb, isFallback: true });
        }
      };

      const loadLandmarks = async () => {
        await Promise.all(
          world.landmarks.map(async (lm) => {
            const [day, norm, emit] = await Promise.all([
              loadImageOptional(lm.files?.day),
              loadImageOptional(lm.files?.normal),
              loadImageOptional(lm.files?.emit),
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
              renderer.setSprite(lm.id, cfg.makeFallbackLandmark(lm));
            }
          })
        );
      };

      const loadFabricBands = async () => {
        const bands = world.fabricBands || [];
        if (bands.length === 0) return;
        let loadedBands = 0;
        let loadedBuildings = 0;
        await Promise.all(
          bands.map(async (band) => {
            const [day, norm, emit] = await Promise.all([
              loadImageOptional(band.files?.day),
              loadImageOptional(band.files?.normal),
              loadImageOptional(band.files?.emit),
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
      };

      await Promise.all([loadTerrain(), loadLandmarks(), loadFabricBands()]);

      sessionCreateCounts[sceneId]++;
      const session = { id: sceneId, cfg, world, renderer, assetStatus };
      sessions.set(sceneId, session);
      return session;
    })();

    sessionPromises.set(sceneId, task);
    try {
      return await task;
    } finally {
      // Only completed sessions are cached. A failed request must be retryable.
      sessionPromises.delete(sceneId);
    }
  }

  syncSwitcherUI(activeSceneId);
  document.getElementById('viewer-status').textContent = `正在载入${SCENE_CONFIG[activeSceneId].pageTitle}…`;
  activeSession = await ensureSession(activeSceneId);

  function updateDistrictMarkers() {
    if (!districtMarkersEl || !activeSession?.cfg.hasDistrictMarkers) return;
    const w = camera.viewportWidth;
    const h = camera.viewportHeight;
    const padX = 56;
    const padY = 44;
    for (const item of districtNodes) {
      const sp = camera.worldToScreen(item.data.worldX, item.data.worldY);
      if (sp.x >= -14 && sp.x <= w + 14 && sp.y >= padY && sp.y <= h - padY) {
        const clampedX = Math.max(padX, Math.min(w - padX, sp.x));
        item.el.style.left = `${Math.round(clampedX)}px`;
        item.el.style.top = `${Math.round(sp.y)}px`;
        item.el.style.opacity = '1';
      } else {
        item.el.style.opacity = '0';
      }
    }
  }

  function rebuildDistrictMarkers(session) {
    if (!districtMarkersEl) return;
    districtMarkersEl.textContent = '';
    districtNodes = [];
    if (!session.cfg.hasDistrictMarkers || !session.world.plannedDistricts?.length) {
      districtMarkersEl.hidden = true;
      return;
    }
    districtMarkersEl.hidden = false;
    districtNodes = session.world.plannedDistricts.map((d) => {
      const el = document.createElement('span');
      el.className = 'district-marker';
      el.textContent = d.nameZh;
      districtMarkersEl.appendChild(el);
      return { data: d, el };
    });
    updateDistrictMarkers();
  }

  function updatePopoverPosition() {
    if (!selectedLandmark || popoverEl.hidden) return;
    const useTall = activeSession?.cfg.useTallPopoverSide && (selectedLandmark.heightPx || 0) >= 90;
    const sp = camera.worldToScreen(
      selectedLandmark.worldX,
      selectedLandmark.worldY - Math.min((selectedLandmark.heightPx || 36) * 0.54, useTall ? 82 : 68)
    );
    const pad = 16;
    const pw = popoverEl.offsetWidth || 242;
    const ph = popoverEl.offsetHeight || 84;
    let left;
    let top;
    if (useTall) {
      const preferRight = sp.x + 36 + pw + pad <= window.innerWidth;
      left = preferRight ? sp.x + 34 : sp.x - pw - 34;
      top = sp.y - ph * 0.5;
    } else {
      left = sp.x - pw * 0.5;
      top = sp.y - ph - 15;
    }
    left = Math.max(pad, Math.min(window.innerWidth - pw - pad, left));
    top = Math.max(66, Math.min(window.innerHeight - ph - 84, top));
    popoverEl.style.left = `${Math.round(left)}px`;
    popoverEl.style.top = `${Math.round(top)}px`;
  }

  function openPopover(lm) {
    selectedLandmark = lm || null;
    if (activeSession) activeSession.renderer.selectedId = lm ? lm.id : null;
    if (!lm) {
      popoverEl.hidden = true;
      return;
    }
    popoverTitleEl.textContent = lm.nameZh;
    const metaText = lm.heightReal || lm.tagZh || '';
    popoverMetaEl.textContent = metaText;
    popoverMetaEl.hidden = !metaText;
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

  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
  }

  function applyLightingToSession(session, instant = false) {
    const r = session.renderer;
    r.timeSec = sharedTimeSec;
    r.simTime = sharedSimTime;
    if (timelapseActive || continuousLighting) {
      const astro = r.setContinuousHour(unwrappedClockHour, {
        timelapseTrails: timelapseActive ? true : lockedTimelapseTrails,
        deterministicSimTime: true,
      });
      applyTheme(astro.uiTheme);
      syncTimelapseUI(astro.clockLabel, timelapseActive);
    } else {
      r.setTimeOfDay(manualMode, instant);
      applyTheme(manualMode);
      syncTimelapseUI(r._cachedAstro?.clockLabel || null, false);
    }
    r.offscreenDirty = true;
    r.lastMirrorUpdate = -1;
  }

  function setTimeOfDay(mode, instant = false) {
    if (!TIME_MODES.includes(mode)) return;
    timelapseActive = false;
    continuousLighting = false;
    manualMode = mode;
    const r = activeSession.renderer;
    r.setTimeOfDay(mode, instant);
    applyTheme(mode);
    for (const btn of timeBtns) {
      const active = btn.dataset.time === mode;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-checked', String(active));
    }
    syncTimelapseUI(r._cachedAstro?.clockLabel || null, false);
  }

  function setTimelapseActive(enable, startHour = null) {
    timelapseActive = !!enable;
    const r = activeSession.renderer;
    if (timelapseActive) {
      continuousLighting = true;
      lockedTimelapseTrails = true;
      setPaused(false);
      document.documentElement.classList.remove('no-theme-transition');
      if (typeof startHour === 'number' && Number.isFinite(startHour)) {
        unwrappedClockHour = startHour;
      } else if (!r.continuousMode) {
        const targetMod = ((r.clockHour % 24) + 24) % 24;
        const curMod = ((unwrappedClockHour % 24) + 24) % 24;
        let delta = targetMod - curMod;
        if (delta < 0) delta += 24;
        unwrappedClockHour += delta;
      }
      for (const btn of timeBtns) {
        btn.classList.remove('is-active');
        btn.setAttribute('aria-checked', 'false');
      }
      const astro = r.setContinuousHour(unwrappedClockHour, {
        timelapseTrails: true,
        deterministicSimTime: true,
      });
      applyTheme(astro.uiTheme);
      syncTimelapseUI(astro.clockLabel, true);
    } else {
      setTimeOfDay(r.mode || manualMode, false);
    }
  }

  function cycleTimeOfDay() {
    const curMode = activeSession.renderer.mode || manualMode;
    const idx = (TIME_MODES.indexOf(curMode) + 1) % TIME_MODES.length;
    setTimeOfDay(TIME_MODES[idx], false);
  }

  function setPaused(next) {
    paused = !!next;
    music.setPaused(paused);
    iconPause.hidden = paused;
    iconPlay.hidden = !paused;
  }

  function setStation(index, instant = false) {
    const st = activeSession.world.stations[index];
    if (!st) return;
    activeStationIndex = index;
    for (let i = 0; i < stationButtons.length; i++) {
      stationButtons[i].classList.toggle('is-active', i === index);
    }
    const targetZoom = index === 0 ? camera.computeOverviewZoom() : st.zoom;
    camera.focus(st.worldX, st.worldY, targetZoom, instant);
  }

  function rebuildStationDots(session) {
    stationDotsEl.textContent = '';
    stationButtons = [];
    activeStationIndex = 0;
    session.world.stations.forEach((st, idx) => {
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
  }

  function syncSwitcherUI(sceneId) {
    for (const btn of sceneTabBtns) {
      const active = btn.dataset.scene === sceneId;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-selected', String(active));
    }
    const cfg = SCENE_CONFIG[sceneId];
    if (cfg) {
      document.title = cfg.pageTitle;
      canvas.setAttribute('aria-label', cfg.canvasAriaLabel);
    }
  }

  function configureCameraForWorld(world, instant = true) {
    const cd = world.cameraDefaults;
    camera.centerDefault = cd.center;
    camera.bounds = cd.bounds;
    camera.minZoom = cd.minZoom ?? 0.50;
    camera.maxZoom = cd.maxZoom ?? 4.0;
    camera.zoomPresets = cd.zoomPresets || [1, 2, 3, 4];
    camera.overviewSpan = cd.overviewSpan || { width: 1520, height: 880 };
    camera.defaultOverviewZoom = cd.zoom ?? null;
    camera.vx = 0;
    camera.vy = 0;
    camera.target = null;
    camera.resetOverview(instant);
  }

  const camera = new DioramaCamera(canvas, {
    center: activeSession.world.cameraDefaults.center,
    bounds: activeSession.world.cameraDefaults.bounds,
    minZoom: activeSession.world.cameraDefaults.minZoom,
    maxZoom: activeSession.world.cameraDefaults.maxZoom,
    zoomPresets: activeSession.world.cameraDefaults.zoomPresets,
    overviewSpan: activeSession.world.cameraDefaults.overviewSpan,
    defaultZoom: activeSession.world.cameraDefaults.zoom,
    onClick: (wx, wy) => {
      const hit = activeSession.renderer.pickLandmark(wx, wy);
      if (hit) {
        openPopover(selectedLandmark && selectedLandmark.id === hit.id ? null : hit);
      } else {
        openPopover(null);
      }
    },
    onHover: (wx, wy) => {
      const hit = activeSession.renderer.pickLandmark(wx, wy);
      activeSession.renderer.hoveredId = hit ? hit.id : null;
      canvas.classList.toggle('is-hovering', !!hit);
    },
    onCycleLight: cycleTimeOfDay,
    onStation: (idx) => {
      if (idx >= 0 && idx < activeSession.world.stations.length) {
        openPopover(null);
        setStation(idx, false);
      }
    },
    onTogglePause: () => setPaused(!paused),
    onToggleTimelapse: () => setTimelapseActive(!timelapseActive),
    onEscape: () => openPopover(null),
    onChange: () => {
      updateZoomLabel();
      updateDistrictMarkers();
      updatePopoverPosition();
    },
  });

  async function switchScene(targetId, opts = {}) {
    if (targetId === 'xiguan') targetId = 'baietan';
    if (!Object.hasOwn(SCENE_CONFIG, targetId)) {
      throw new Error(`Unknown scene id: ${targetId}`);
    }
    const instant = !!opts.instant;
    const req = ++switchRevision;

    requestedSceneId = targetId;
    sceneStatus.hidden = true;
    canvas.classList.remove('is-switching');
    if (targetId === activeSceneId && activeSession) {
      syncHash();
      return {
        activeScene: activeSceneId,
        title: activeSession.cfg.pageTitle,
        landmarkCount: activeSession.world.landmarks.length,
        audioState: music.getAudioState(),
      };
    }

    // Leave the current map, controls and soundtrack live while the other map loads.
    const superseded = () => ({ activeScene: activeSceneId, superseded: true, audioState: music.getAudioState() });
    const loading = setTimeout(() => {
      if (req !== switchRevision) return;
      sceneStatus.textContent = `正在载入${SCENE_CONFIG[targetId].pageTitle}…`;
      sceneStatus.hidden = false;
    }, 250);
    let nextSession;
    try {
      nextSession = await ensureSession(targetId);
    } catch (error) {
      if (req !== switchRevision) return superseded();
      requestedSceneId = activeSceneId;
      syncHash();
      sceneStatus.textContent = '片区载入失败，请再点一次重试';
      sceneStatus.hidden = false;
      console.warn('Scene switch failed', error);
      return { activeScene: activeSceneId, failed: true };
    } finally {
      clearTimeout(loading);
    }
    if (req !== switchRevision) return superseded();
    sceneStatus.hidden = true;
    openPopover(null);
    if (activeSession) {
      activeSession.renderer.hoveredId = null;
      sharedTimeSec = activeSession.renderer.timeSec;
      sharedSimTime = activeSession.renderer.simTime;
    }
    canvas.classList.remove('is-hovering');

    if (!instant) {
      canvas.classList.add('is-switching');
      await waitMs(VISUAL_FADE_HALF_MS);
      if (req !== switchRevision) return superseded();
    }

    activeSceneId = targetId;
    activeSession = nextSession;
    syncSwitcherUI(targetId);
    syncHash();
    music.switchScene(targetId);

    // Sync lighting, clock, station dots, district labels, and camera overview
    applyLightingToSession(activeSession, true);
    configureCameraForWorld(activeSession.world, true);
    rebuildStationDots(activeSession);
    rebuildDistrictMarkers(activeSession);
    updateZoomLabel();
    activeSession.renderer.render(camera);

    if (!instant) {
      requestAnimationFrame(() => {
        if (req === switchRevision) {
          canvas.classList.remove('is-switching');
        }
      });
    } else {
      canvas.classList.remove('is-switching');
    }

    return {
      activeScene: activeSceneId,
      title: activeSession.cfg.pageTitle,
      landmarkCount: activeSession.world.landmarks.length,
      audioState: music.getAudioState(),
    };
  }

  for (const btn of sceneTabBtns) {
    btn.addEventListener('click', () => {
      void switchScene(btn.dataset.scene);
    });
  }

  window.addEventListener('hashchange', () => {
    void switchScene(linkedScene());
  });
  if (linkedScene() !== activeSceneId) void switchScene(linkedScene());

  // Keyboard shortcut `C` toggles between Guangzhou New Central Axis and Xiguan.
  window.addEventListener('keydown', (e) => {
    if (e.code !== 'KeyC' || e.repeat || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
    if (e.target.closest?.('.map-credit')) return;
    if (e.target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;
    e.preventDefault();
    const nextId = requestedSceneId === 'gz' ? 'baietan' : 'gz';
    void switchScene(nextId);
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
  window.addEventListener('resize', () => {
    updateDistrictMarkers();
    updatePopoverPosition();
  });

  configureCameraForWorld(activeSession.world, true);
  rebuildStationDots(activeSession);
  rebuildDistrictMarkers(activeSession);
  updateZoomLabel();
  setTimelapseActive(true, 6.0);

  let lastFrameTime = performance.now();
  let renderedFrames = 0;
  document.addEventListener('visibilitychange', () => {
    lastFrameTime = performance.now();
  });

  function frame(now) {
    const stamp = Math.max(now, lastFrameTime);
    const elapsed = document.hidden ? 0 : (stamp - lastFrameTime) / 1000;
    const dt = Math.min(0.05, elapsed);
    lastFrameTime = stamp;

    const r = activeSession.renderer;
    if (!paused) {
      if (timelapseActive) {
        unwrappedClockHour += elapsed * TIMELAPSE_HOURS_PER_SEC;
        const astro = r.setContinuousHour(unwrappedClockHour, {
          timelapseTrails: true,
          deterministicSimTime: true,
        });
        sharedTimeSec = r.timeSec;
        sharedSimTime = r.simTime;
        applyTheme(astro.uiTheme);
        syncTimelapseUI(astro.clockLabel, true);
      } else {
        r.timeSec += dt;
        r.simTime += dt;
        sharedTimeSec = r.timeSec;
        sharedSimTime = r.simTime;
      }
    }
    r.updateLighting(dt);
    camera.update(dt);
    r.render(camera);

    renderedFrames++;
    if (!isReady && renderedFrames >= 2) {
      isReady = true;
      document.getElementById('viewer-status').hidden = true;
      readyResolve?.();
      // Let the map paint before starting the audio graph or downloading the track.
      requestAnimationFrame(music.start);
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  const api = {
    switchScene,
    getActiveScene() {
      return activeSceneId;
    },
    listScenes() {
      return Object.keys(SCENE_CONFIG);
    },
    getAudioState() {
      return music.getAudioState();
    },
    setMusicEnabled(flag) {
      return music.setEnabled(flag);
    },
    setMusicVolume(pct) {
      music.setVolumePercent(pct);
    },
    getResourceStats() {
      return {
        activeScene: activeSceneId,
        cachedSessions: [...sessions.keys()],
        sessionCreateCounts: { ...sessionCreateCounts },
      };
    },
    setTimeOfDay(mode, opts = {}) {
      const instant = opts.instant !== false;
      activeSession.renderer.smoothGlide = false;
      setTimeOfDay(mode, instant);
      if (!opts.deferRender) activeSession.renderer.render(camera);
    },
    setTimelapseHour(hour, opts = {}) {
      timelapseActive = false;
      continuousLighting = true;
      setPaused(true);
      document.documentElement.classList.add('no-theme-transition');
      const hVal = Number(hour) || 0;
      unwrappedClockHour = hVal;
      const timelapseTrails = opts.timelapseTrails !== false;
      lockedTimelapseTrails = timelapseTrails;
      const showClock = opts.showClock !== false;
      const r = activeSession.renderer;
      const smoothGlide = opts.smoothGlide !== undefined ? !!opts.smoothGlide : r.smoothGlide;
      const astro = r.setContinuousHour(hVal, {
        timelapseTrails,
        smoothGlide,
        deterministicSimTime: true,
      });
      sharedTimeSec = r.timeSec;
      sharedSimTime = r.simTime;
      applyTheme(astro.uiTheme);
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
      if (!opts.deferRender) r.render(camera);
      return astro;
    },
    setUiVisible(visibleOrOpts) {
      if (typeof visibleOrOpts === 'boolean') {
        const show = visibleOrOpts;
        if (controlPillEl) controlPillEl.hidden = !show;
        if (switcherEl) switcherEl.hidden = !show;
        if (districtMarkersEl && activeSession.cfg.hasDistrictMarkers) districtMarkersEl.hidden = !show;
        clockForceHidden = !show;
        if (timelapseClockEl) timelapseClockEl.hidden = !show;
      } else if (visibleOrOpts && typeof visibleOrOpts === 'object') {
        if (controlPillEl && visibleOrOpts.pill !== undefined) controlPillEl.hidden = !visibleOrOpts.pill;
        if (switcherEl && visibleOrOpts.switcher !== undefined) switcherEl.hidden = !visibleOrOpts.switcher;
        if (timelapseClockEl && visibleOrOpts.clock !== undefined) {
          clockForceHidden = !visibleOrOpts.clock;
          timelapseClockEl.hidden = clockForceHidden;
        }
        if (districtMarkersEl && visibleOrOpts.markers !== undefined) {
          districtMarkersEl.hidden = !visibleOrOpts.markers || !activeSession.cfg.hasDistrictMarkers;
        }
      }
    },
    renderNow() {
      activeSession.renderer.render(camera);
    },
    toggleTimelapse(enable) {
      const next = enable === undefined ? !timelapseActive : !!enable;
      activeSession.renderer.smoothGlide = false;
      setTimelapseActive(next);
      return timelapseActive;
    },
    focusCamera(x, y, zoom = camera.zoom, opts = {}) {
      const instant = opts.instant !== false;
      if (opts.smoothGlide !== undefined) activeSession.renderer.smoothGlide = !!opts.smoothGlide;
      camera.focus(x, y, zoom, instant);
      updateZoomLabel();
      updateDistrictMarkers();
      updatePopoverPosition();
      if (!opts.deferRender) activeSession.renderer.render(camera);
    },
    focusLandmark(id, opts = {}) {
      const lm = activeSession.world.landmarks.find((l) => l.id === id);
      if (!lm) return false;
      const zoom = opts.zoom ?? 2.0;
      const instant = opts.instant !== false;
      camera.focus(lm.worldX, lm.worldY - Math.min((lm.heightPx || 36) * 0.4, 52), zoom, instant);
      if (opts.openPopover !== false) openPopover(lm);
      updateZoomLabel();
      updateDistrictMarkers();
      updatePopoverPosition();
      activeSession.renderer.render(camera);
      return true;
    },
    openPopover(id) {
      if (!id) {
        openPopover(null);
      } else {
        const lm = activeSession.world.landmarks.find((l) => l.id === id);
        if (lm) openPopover(lm);
      }
    },
    setStation(idx, opts = {}) {
      setStation(idx, opts.instant !== false);
      activeSession.renderer.render(camera);
    },
    setPaused(flag) {
      setPaused(flag);
    },
    setTime(seconds) {
      const s = Number(seconds) || 0;
      sharedTimeSec = s;
      sharedSimTime = s;
      activeSession.renderer.timeSec = s;
      activeSession.renderer.simTime = s;
      activeSession.renderer.offscreenDirty = true;
      activeSession.renderer.render(camera);
    },
    resetOverview(opts = {}) {
      openPopover(null);
      camera.resetOverview(opts.instant !== false);
      updateZoomLabel();
      updateDistrictMarkers();
      activeSession.renderer.render(camera);
    },
    waitReady() {
      return readyPromise;
    },
    getState() {
      const r = activeSession.renderer;
      return {
        activeScene: activeSceneId,
        mode: r.mode,
        clockHour: r.clockHour,
        clockLabel: r._cachedAstro?.clockLabel || null,
        timelapseActive,
        timelapseHoursPerSec: TIMELAPSE_HOURS_PER_SEC,
        dawnAmount: r.dawnAmount,
        duskAmount: r.duskAmount,
        blueHourAmount: r.blueHourAmount,
        nightAmount: r.nightAmount,
        sunDir: r._currentSunDir(),
        shadowSweep: r.astroShadowSweep,
        simTime: r.simTime,
        timeSec: r.timeSec,
        paused,
        musicEnabled: music.isEnabled(),
        audioState: music.getAudioState(),
        camera: { x: camera.x, y: camera.y, zoom: camera.zoom },
        selectedLandmark: selectedLandmark?.id || null,
        activeStationIndex,
        fabricBandCount: activeSession.assetStatus.fabricBandCount,
        fabricBuildingCount: activeSession.assetStatus.fabricBuildingCount,
        trafficLoaded: r.traffic.loaded,
        vehicleCount: r.traffic.activeVehicleCount,
        pedestrianCount: r.traffic.activePedestrianCount,
        trafficStats: r.traffic.stats,
        assetStatus: activeSession.assetStatus,
      };
    },
    listLandmarks() {
      return activeSession.world.landmarks.map((l) => ({
        id: l.id,
        nameZh: l.nameZh,
        meta: l.heightReal || l.tagZh || '',
        worldX: l.worldX,
        worldY: l.worldY,
      }));
    },
  };

  window.__DUAL_DIORAMA__ = api;
  window.__GZ_DIORAMA__ = api;
  window.__BAIETAN_DIORAMA__ = api;
}

boot().catch((err) => {
  const status = document.getElementById('viewer-status');
  if (err.message.includes('WebGL2')) {
    status.textContent = '当前浏览器无法使用 WebGL 2。请开启图形加速或换用支持 WebGL 2 的浏览器。';
  } else if (document.getElementById('city-data')?.dataset.src) {
    status.textContent = '地图载入失败。';
    const retry = document.createElement('button');
    retry.className = 'pill-btn is-active';
    retry.textContent = '重新载入';
    retry.addEventListener('click', () => location.reload());
    status.append(retry);
  } else {
    status.textContent = '地图载入失败，请重新下载完整的展示文件。';
  }
  console.error('[Dual Diorama] Boot failed:', err);
});
