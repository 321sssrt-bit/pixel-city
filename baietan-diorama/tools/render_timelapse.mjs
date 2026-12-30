#!/usr/bin/env node
/**
 * Deterministic 30.0-second (900 frames @ 30fps) 72-hour (3 day/night cycles)
 * timelapse renderer for Pixel City: Guangzhou Baietan – Shamian – Yongqingfang,
 * muxed with the dedicated 30-second edit of 《西关叹茶》.
 *
 * Uses headless Google Chrome (ANGLE EGL hardware WebGL2) over Node 24 built-in
 * CDP WebSocket, serves `baietan-diorama/dist/index.html` via `serve.mjs`, pipes
 * 1280x720 PNG frames directly to ffmpeg (libx264 yuv420p + AAC 192k 48kHz stereo),
 * and optionally saves verification keyframes to `/tmp/baietan_timelapse_frames`.
 *
 * Usage:
 *   node baietan-diorama/tools/render_timelapse.mjs
 *   node baietan-diorama/tools/render_timelapse.mjs --preview-only
 *   node baietan-diorama/tools/render_timelapse.mjs [--out baietan-diorama/proof/baietan_72h_timelapse_30s.mp4]
 *                                                   [--kf-dir /tmp/baietan_timelapse_frames]
 *                                                   [--port 4191] [--frames 900] [--fps 30]
 */

import { spawn } from 'node:child_process';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const DIORAMA_DIR = path.resolve(__dirname, '..');
const REPO_ROOT = path.resolve(DIORAMA_DIR, '..');

function parseArgs(argv) {
  const opts = {
    out: path.join(DIORAMA_DIR, 'proof', 'baietan_72h_timelapse_30s.mp4'),
    kfDir: '/tmp/baietan_timelapse_frames',
    port: 4191,
    cdpPort: 9239,
    frames: 900,
    fps: 30,
    startHour: 6.0,
    spanHours: 72.0,
    ffmpeg: 'ffmpeg',
    previewOnly: false,
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--out' && argv[i + 1]) opts.out = path.resolve(argv[++i]);
    else if (a === '--kf-dir' && argv[i + 1]) opts.kfDir = path.resolve(argv[++i]);
    else if (a === '--port' && argv[i + 1]) opts.port = Number(argv[++i]);
    else if (a === '--cdp-port' && argv[i + 1]) opts.cdpPort = Number(argv[++i]);
    else if (a === '--frames' && argv[i + 1]) opts.frames = Number(argv[++i]);
    else if (a === '--fps' && argv[i + 1]) opts.fps = Number(argv[++i]);
    else if (a === '--start-hour' && argv[i + 1]) opts.startHour = Number(argv[++i]);
    else if (a === '--span-hours' && argv[i + 1]) opts.spanHours = Number(argv[++i]);
    else if (a === '--ffmpeg' && argv[i + 1]) opts.ffmpeg = argv[++i];
    else if (a === '--preview-only') opts.previewOnly = true;
  }
  return opts;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitForHttp(url, timeoutMs = 15000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url);
      if (res.ok) return res;
    } catch {}
    await sleep(120);
  }
  throw new Error(`Timed out waiting for ${url}`);
}

class CDPClient {
  constructor(ws) {
    this.ws = ws;
    this.id = 0;
    this.pending = new Map();
    this.listeners = new Map();
    ws.addEventListener('message', (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.id !== undefined) {
        const p = this.pending.get(msg.id);
        if (p) {
          this.pending.delete(msg.id);
          if (msg.error) p.reject(new Error(`CDP ${msg.error.code}: ${msg.error.message}`));
          else p.resolve(msg.result);
        }
      } else if (msg.method) {
        const list = this.listeners.get(msg.method) || [];
        for (const fn of list) fn(msg.params);
      }
    });
  }

  on(method, fn) {
    if (!this.listeners.has(method)) this.listeners.set(method, []);
    this.listeners.get(method).push(fn);
  }

  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`CDP timeout on ${method}`));
      }, 30000);
      this.pending.set(id, {
        resolve: (v) => { clearTimeout(timer); resolve(v); },
        reject: (e) => { clearTimeout(timer); reject(e); },
      });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }

  async evalAsync(expression) {
    const res = await this.send('Runtime.evaluate', {
      expression,
      awaitPromise: true,
      returnByValue: true,
    });
    if (res.exceptionDetails) {
      throw new Error(`JS exception: ${JSON.stringify(res.exceptionDetails)}`);
    }
    return res.result?.value;
  }

  close() {
    try { this.ws.close(); } catch {}
  }
}

function smootherstep(t) {
  const c = Math.max(0, Math.min(1, t));
  return c * c * c * (c * (c * 6 - 15) + 10);
}

function lerp(a, b, t) {
  return a + (b - a) * t;
}

// Camera choreography decoupled from the linear 72h simulation clock.
// Integer zoom at close-up holds (2x, 3x) keeps the 2:1 pixel art razor-crisp;
// overview zoom 0.70 frames the full 1792x1152 Baietan-Shamian-Yongqingfang island.
const SHOTS = [
  // Day 1 (06:00 -> 01:40): Full Baietan three-river confluence overview
  { from: 0.0,  to: 8.2,  x: 0,    y: 10,   zoom: 0.70 },
  // Day 2 morning/midday (06:28 -> 13:40): Shamian European cluster, White Swan, Lourdes, Renmin Bridge & Canton Customs
  { from: 10.2, to: 13.2, x: 245,  y: 145,  zoom: 2.0  },
  // Day 2 sunset -> 19:00 Moon Bridge glow -> night (17:31 -> 00:00): Yongqingfang Qilou, Opera Museum & Moon Bridge
  { from: 14.8, to: 17.5, x: 272,  y: -245, zoom: 3.0  },
  // Day 3 dawn -> daylight -> sunset/blue hour (05:02 -> 19:26): Baietan MixC, GBA Art Center & Water Bus S06 crossing
  { from: 19.6, to: 25.6, x: -318, y: 96,   zoom: 2.0  },
  // Day 3 night pullback -> Day 4 dawn (00:14 -> 06:00): Full Baietan overview closing the 72h loop
  { from: 27.6, to: 30.0, x: 0,    y: 10,   zoom: 0.70 },
];

function sampleCamera(sec) {
  const i = SHOTS.findIndex((s) => s.to >= sec);
  if (i < 0) return { ...SHOTS.at(-1), isHold: true };
  const b = SHOTS[i];
  if (i === 0 || sec >= b.from) return { ...b, isHold: true };
  const a = SHOTS[i - 1];
  const u = smootherstep((sec - a.to) / (b.from - a.to));
  // Match projected anchor interpolation to zoom rate so landmarks stay steady during push-ins
  const zoom = lerp(a.zoom, b.zoom, u);
  const w = (u * b.zoom) / zoom;
  return { x: lerp(a.x, b.x, w), y: lerp(a.y, b.y, w), zoom, isHold: false };
}

function writePipe(stream, buf) {
  return new Promise((resolve, reject) => {
    const onErr = (e) => reject(e);
    stream.once('error', onErr);
    const ok = stream.write(buf);
    stream.removeListener('error', onErr);
    if (ok) resolve();
    else stream.once('drain', resolve);
  });
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const durationSec = opts.frames / opts.fps;
  const chromeProfile = `/tmp/baietan-chrome-timelapse-${process.pid}`;
  const filmEdit = durationSec === 30;
  const audioPath = path.join(DIORAMA_DIR, 'audio', filmEdit ? 'xiguan-tea-30s.wav' : 'xiguan-tea-48s.wav');

  await fs.access(path.join(DIORAMA_DIR, 'dist', 'index.html'));
  await fs.access(audioPath);
  if (!opts.previewOnly) {
    await fs.mkdir(path.dirname(opts.out), { recursive: true });
  }
  if (opts.kfDir) {
    await fs.mkdir(opts.kfDir, { recursive: true });
  }
  await fs.rm(chromeProfile, { recursive: true, force: true });

  const scale = opts.frames / 900;
  const fIdx = (n) => Math.min(opts.frames - 1, Math.round(n * scale));
  const keyframeSpecs = new Map([
    [fIdx(60),  'KF_t02s_overview_day.png'],
    [fIdx(180), 'KF_t06s_overview_night.png'],
    [fIdx(240), 'KF_t08s_overview_midnight.png'],
    [fIdx(390), 'KF_t13s_shamian_renmin.png'],
    [fIdx(480), 'KF_t16s_yongqingfang_moonbridge.png'],
    [fIdx(540), 'KF_t18s_night_glide.png'],
    [fIdx(690), 'KF_t23s_baietan_art_s06.png'],
    [fIdx(840), 'KF_t28s_pullback_overview.png'],
  ]);

  const serverProc = spawn('node', [path.join(DIORAMA_DIR, 'tools', 'serve.mjs'), '--port', String(opts.port)], {
    cwd: REPO_ROOT,
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  let serverLog = '';
  serverProc.stdout.on('data', (d) => { serverLog += d.toString(); });
  serverProc.stderr.on('data', (d) => { serverLog += d.toString(); });

  await waitForHttp(`http://127.0.0.1:${opts.port}/dist/index.html`);
  console.log(`[timelapse] static server ready on http://127.0.0.1:${opts.port}/dist/index.html`);

  const chromeArgs = [
    '--headless=new',
    `--remote-debugging-port=${opts.cdpPort}`,
    '--no-sandbox',
    '--disable-dev-shm-usage',
    '--no-proxy-server',
    '--password-store=basic',
    '--use-mock-keychain',
    '--disable-vulkan',
    '--disable-features=Vulkan',
    '--window-size=1280,720',
    '--use-gl=angle',
    '--use-angle=gl-egl',
    '--enable-webgl',
    '--ignore-gpu-blocklist',
    `--user-data-dir=${chromeProfile}`,
    'about:blank',
  ];
  const chromeEnv = { ...process.env, DBUS_SESSION_BUS_ADDRESS: '' };
  for (const k of ['http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'all_proxy']) {
    delete chromeEnv[k];
  }
  const chromeProc = spawn('google-chrome', chromeArgs, {
    stdio: ['ignore', 'pipe', 'pipe'],
    env: chromeEnv,
  });
  let chromeErr = '';
  chromeProc.stderr.on('data', (d) => { chromeErr += d.toString(); });

  let ffmpegProc = null;
  let ffmpegLog = '';
  let ffmpegDone = Promise.resolve();

  if (!opts.previewOnly) {
    const fadeInDur = Math.min(0.3, durationSec * 0.2);
    const fadeOutDur = Math.min(1.8, durationSec * 0.3);
    const fadeOutStart = Math.max(0, durationSec - fadeOutDur);
    const afFilter = `afade=t=in:st=0:d=${fadeInDur.toFixed(3)},afade=t=out:st=${fadeOutStart.toFixed(3)}:d=${fadeOutDur.toFixed(3)}`;

    const ffmpegArgs = [
      '-y',
      '-f', 'image2pipe',
      '-vcodec', 'png',
      '-r', String(opts.fps),
      '-i', '-',
      ...(!filmEdit ? ['-stream_loop', '-1'] : []),
      '-i', audioPath,
      '-map', '0:v:0',
      '-map', '1:a:0',
      '-t', durationSec.toFixed(3),
      // The film edit already has its own opening and ending.
      ...(!filmEdit ? ['-af', afFilter] : []),
      '-ar', '48000',
      '-ac', '2',
      '-c:a', 'aac',
      '-b:a', '192k',
      '-metadata:s:a:0', 'handler_name=西关叹茶',
      '-metadata', 'title=广州 · 白鹅潭｜西关叹茶',
      '-c:v', 'libx264',
      '-preset', 'slow',
      '-b:v', '6500k',
      '-maxrate', '10500k',
      '-bufsize', '16000k',
      '-pix_fmt', 'yuv420p',
      '-movflags', '+faststart',
      '-shortest',
      opts.out,
    ];
    ffmpegProc = spawn(opts.ffmpeg, ffmpegArgs, {
      stdio: ['pipe', 'pipe', 'pipe'],
    });
    ffmpegProc.stderr.on('data', (d) => { ffmpegLog += d.toString(); });
    ffmpegDone = new Promise((resolve, reject) => {
      ffmpegProc.on('close', (code) => {
        if (code === 0) resolve();
        else reject(new Error(`ffmpeg exited with code ${code}: ${ffmpegLog.slice(-1200)}`));
      });
      ffmpegProc.on('error', reject);
    });
  }

  let cdp = null;
  const consoleErrors = [];
  const pageExceptions = [];
  const networkErrors = [];

  try {
    const listRes = await waitForHttp(`http://127.0.0.1:${opts.cdpPort}/json/list`);
    const targets = await listRes.json();
    const pageTarget = targets.find((t) => t.type === 'page') || targets[0];
    if (!pageTarget?.webSocketDebuggerUrl) {
      throw new Error('No Chrome page target found');
    }

    const ws = new WebSocket(pageTarget.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => {
      ws.addEventListener('open', resolve, { once: true });
      ws.addEventListener('error', (e) => reject(new Error(`WS error: ${e.message || e}`)), { once: true });
    });

    cdp = new CDPClient(ws);
    cdp.on('Runtime.consoleAPICalled', (p) => {
      if (p.type === 'error' || p.type === 'assert') {
        const text = (p.args || []).map((a) => a.value ?? a.description ?? a.type).join(' ');
        consoleErrors.push(text);
      }
    });
    cdp.on('Runtime.exceptionThrown', (p) => {
      pageExceptions.push(p.exceptionDetails?.text || JSON.stringify(p.exceptionDetails));
    });
    cdp.on('Network.loadingFailed', (p) => {
      networkErrors.push(`${p.errorText} (${p.type})`);
    });
    cdp.on('Network.responseReceived', (p) => {
      if (p.response?.status >= 400 && !p.response?.url?.endsWith('/favicon.ico')) {
        networkErrors.push(`HTTP ${p.response.status} ${p.response.url}`);
      }
    });

    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    await cdp.send('Network.enable');
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: 1280,
      height: 720,
      deviceScaleFactor: 1,
      mobile: false,
    });

    const loadDone = new Promise((resolve) => cdp.on('Page.loadEventFired', resolve));
    await cdp.send('Page.navigate', { url: `http://127.0.0.1:${opts.port}/dist/index.html` });
    await Promise.race([loadDone, sleep(15000)]);

    const initState = await cdp.evalAsync(`(async () => {
      const deadline = Date.now() + 20000;
      while (!window.__BAIETAN_DIORAMA__ && Date.now() < deadline) {
        await new Promise((r) => setTimeout(r, 100));
      }
      const api = window.__BAIETAN_DIORAMA__;
      if (!api) throw new Error('window.__BAIETAN_DIORAMA__ not found');
      await api.waitReady();
      api.setPaused(true);
      api.openPopover(null);
      if (typeof api.setUiVisible === 'function') {
        api.setUiVisible({ pill: false, badge: true, clock: true });
      }
      api.setTimelapseHour(${opts.startHour}, {
        timelapseTrails: true,
        showClock: true,
        smoothGlide: false,
      });
      await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
      return api.getState();
    })()`);

    console.log('[timelapse] INITIAL_STATE:', JSON.stringify({
      clockLabel: initState?.clockLabel,
      camera: initState?.camera,
      trafficLoaded: initState?.trafficLoaded,
      vehicleCount: initState?.vehicleCount,
      pedestrianCount: initState?.pedestrianCount,
      fabricBandCount: initState?.fabricBandCount,
      fabricBuildingCount: initState?.fabricBuildingCount,
      terrainReal: initState?.assetStatus?.terrainReal,
      landmarksRealCount: initState?.assetStatus?.landmarksReal?.length,
      landmarksFallbackCount: initState?.assetStatus?.landmarksFallback?.length,
    }));

    const as = initState?.assetStatus || {};
    if (!as.terrainReal || as.landmarksReal?.length !== 23 || as.landmarksFallback?.length > 0 || !initState.trafficLoaded) {
      throw new Error(`Pre-render asset/traffic check failed: ${JSON.stringify(initState)}`);
    }

    if (opts.previewOnly) {
      const previewFrames = [60, 180, 390, 480, 690, 840];
      for (const f of previewFrames) {
        const sec = (30 * f) / 900;
        const hour = opts.startHour + (f * opts.spanHours) / 900;
        const cam = sampleCamera(sec);
        const frameMeta = await cdp.evalAsync(`(() => {
          const api = window.__BAIETAN_DIORAMA__;
          api.setUiVisible({ pill: false, badge: true, clock: true });
          api.focusCamera(${cam.x.toFixed(3)}, ${cam.y.toFixed(3)}, ${cam.zoom.toFixed(4)}, { instant: true, smoothGlide: ${!cam.isHold}, deferRender: true });
          api.setTimelapseHour(${hour.toFixed(5)}, { timelapseTrails: true, showClock: true, smoothGlide: ${!cam.isHold}, deferRender: true });
          api.renderNow();
          return api.getState();
        })()`);
        const { data } = await cdp.send('Page.captureScreenshot', { format: 'png' });
        const name = keyframeSpecs.get(f) || `preview_f${f}.png`;
        await fs.writeFile(path.join(opts.kfDir, name), Buffer.from(data, 'base64'));
        console.log(`[preview] Saved ${name} (t=${sec.toFixed(1)}s, hr=${hour.toFixed(2)}/${frameMeta.clockLabel}, cam=${cam.x.toFixed(0)},${cam.y.toFixed(0)}@${cam.zoom.toFixed(2)}x, veh=${frameMeta.vehicleCount}, ped=${frameMeta.pedestrianCount}, moonGlow=${frameMeta.moonBridgeGlow?.toFixed(2)})`);
      }
      return;
    }

    const t0 = Date.now();
    for (let f = 0; f < opts.frames; f++) {
      const sec = (30 * f) / opts.frames;
      const hour = opts.startHour + (f * opts.spanHours) / opts.frames;
      const cam = sampleCamera(sec);

      const frameMeta = await cdp.evalAsync(`(() => {
        const api = window.__BAIETAN_DIORAMA__;
        api.setUiVisible({ pill: false, badge: true, clock: true });
        api.focusCamera(${cam.x.toFixed(3)}, ${cam.y.toFixed(3)}, ${cam.zoom.toFixed(4)}, { instant: true, smoothGlide: ${!cam.isHold}, deferRender: true });
        api.setTimelapseHour(${hour.toFixed(5)}, { timelapseTrails: true, showClock: true, smoothGlide: ${!cam.isHold}, deferRender: true });
        api.renderNow();
        ${keyframeSpecs.has(f) ? 'return api.getState();' : 'return null;'}
      })()`);

      const { data } = await cdp.send('Page.captureScreenshot', { format: 'png' });
      const buf = Buffer.from(data, 'base64');
      await writePipe(ffmpegProc.stdin, buf);

      const kfName = keyframeSpecs.get(f);
      if (kfName && opts.kfDir) {
        await fs.writeFile(path.join(opts.kfDir, kfName), buf);
        console.log(`[timelapse] Saved ${kfName} (f=${f}/${opts.frames}, hr=${hour.toFixed(2)}/${frameMeta?.clockLabel}, cam=${cam.x.toFixed(0)},${cam.y.toFixed(0)}@${cam.zoom.toFixed(2)}x, veh=${frameMeta?.vehicleCount}, ped=${frameMeta?.pedestrianCount})`);
      }

      if ((f + 1) % 100 === 0 || f === opts.frames - 1) {
        const elapsed = ((Date.now() - t0) / 1000).toFixed(1);
        const fpsEff = ((f + 1) / Math.max(0.1, (Date.now() - t0) / 1000)).toFixed(1);
        console.log(`[timelapse] progress ${f + 1}/${opts.frames} frames (${elapsed}s, ${fpsEff} fps)`);
      }
    }

    ffmpegProc.stdin.end();
    await ffmpegDone;

    const st = await fs.stat(opts.out);
    console.log(`[timelapse] DONE: ${opts.out} (${(st.size / (1024 * 1024)).toFixed(2)} MB)`);
    console.log('CONSOLE_ERRORS:', JSON.stringify(consoleErrors));
    console.log('PAGE_EXCEPTIONS:', JSON.stringify(pageExceptions));
    console.log('NETWORK_ERRORS:', JSON.stringify(networkErrors));

    if (consoleErrors.length || pageExceptions.length || networkErrors.length) {
      throw new Error('Runtime errors recorded during timelapse capture');
    }
  } catch (err) {
    try { ffmpegProc?.stdin?.destroy(); } catch {}
    console.error('SERVER_LOG:', serverLog.slice(-1000));
    console.error('CHROME_STDERR:', chromeErr.slice(-1500));
    throw err;
  } finally {
    if (cdp) cdp.close();
    for (const proc of [chromeProc, serverProc]) {
      try { if (!proc.killed) proc.kill('SIGTERM'); } catch {}
    }
    await sleep(300);
    for (const proc of [chromeProc, serverProc]) {
      try { if (proc.exitCode === null) proc.kill('SIGKILL'); } catch {}
    }
    await fs.rm(chromeProfile, { recursive: true, force: true }).catch(() => {});
  }
}

main().catch((err) => {
  console.error('TIMELAPSE_FAILED:', err);
  process.exit(1);
});
