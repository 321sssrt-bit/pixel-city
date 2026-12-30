#!/usr/bin/env node
/**
 * Deterministic 30.0-second (900 frames @ 30fps) 72-hour Day/Sunset/Blue-Hour/Night/Dawn
 * timelapse renderer for Pixel City: Guangzhou New Central Axis.
 *
 * Uses NVIDIA GB10 ANGLE EGL hardware WebGL2 in headless Google Chrome via built-in Node 24
 * CDP WebSocket, pipes 1280x720 PNG frames and the seamless music loop into ffmpeg,
 * and saves verification keyframes for visual QA inspection.
 *
 * Usage:
 *   node gz-diorama/tools/render_timelapse.mjs [--out gz-diorama/proof/guangzhou_72h_timelapse_30s.mp4]
 *                                              [--kf-dir gz-diorama/proof/timelapse_final]
 *                                              [--brain-dir /abs/path/to/brain]
 *                                              [--port 4189] [--frames 900] [--fps 30]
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
    out: path.join(DIORAMA_DIR, 'proof', 'guangzhou_72h_timelapse_30s.mp4'),
    kfDir: path.join(DIORAMA_DIR, 'proof', 'timelapse_final'),
    brainDir: '',
    port: 4189,
    cdpPort: 9237,
    frames: 900,
    fps: 30,
    startHour: 6.0,
    spanHours: 72.0,
    ffmpeg: 'ffmpeg',
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--out' && argv[i + 1]) opts.out = path.resolve(argv[++i]);
    else if (a === '--kf-dir' && argv[i + 1]) opts.kfDir = path.resolve(argv[++i]);
    else if (a === '--brain-dir' && argv[i + 1]) opts.brainDir = path.resolve(argv[++i]);
    else if (a === '--port' && argv[i + 1]) opts.port = Number(argv[++i]);
    else if (a === '--cdp-port' && argv[i + 1]) opts.cdpPort = Number(argv[++i]);
    else if (a === '--frames' && argv[i + 1]) opts.frames = Number(argv[++i]);
    else if (a === '--fps' && argv[i + 1]) opts.fps = Number(argv[++i]);
    else if (a === '--ffmpeg' && argv[i + 1]) opts.ffmpeg = argv[++i];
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

// Lock the camera while each rush builds and releases. Only the camera eases,
// the city clock always advances 72 hours in 900 frames. Integer zoom at the
// stops keeps the diorama's native pixel grid crisp.
const SHOTS = [
  { from: 0,     to: 8.35, x: 40,   y: 20,   zoom: .71 }, // First day from above
  { from: 10.7,  to: 12.1, x: 319,  y: -152, zoom: 3 },   // Tianhe commuters and plazas
  { from: 15.0,  to: 17.2, x: -85,  y: 31,   zoom: 2 },   // CBD evening exodus
  { from: 20.25, to: 22.3, x: -90,  y: 215,  zoom: 3 },   // Liede queue and recovery
  { from: 24.65, to: 27.6, x: -251, y: 147,  zoom: 2 },   // River, both bridges and Canton Tower
  { from: 29.8,  to: 30,   x: 40,   y: 20,   zoom: .71 },
];

function sampleCamera(sec) {
  const i = SHOTS.findIndex(s => s.to >= sec);
  if (i < 0) return { ...SHOTS.at(-1), isHold: true };
  const b = SHOTS[i];
  if (i === 0 || sec >= b.from) return { ...b, isHold: true };
  const a = SHOTS[i - 1];
  const u = smootherstep((sec - a.to) / (b.from - a.to));
  // Interpolate the projected anchor at the same pace as the zoom. A plain
  // world-space lerp makes landmarks rush past as the lens pushes in.
  const zoom = lerp(a.zoom, b.zoom, u);
  const w = u * b.zoom / zoom;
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
  const chromeProfile = `/tmp/gz-chrome-timelapse-${process.pid}`;
  await fs.mkdir(path.dirname(opts.out), { recursive: true });
  await fs.mkdir(opts.kfDir, { recursive: true });
  if (opts.brainDir) await fs.mkdir(opts.brainDir, { recursive: true });
  await fs.rm(chromeProfile, { recursive: true, force: true });

  // Solar-arc, quiet-midnight & Astra checklist keyframes
  const scale = opts.frames / 900;
  const fIdx = (n) => Math.min(opts.frames - 1, Math.round(n * scale));
  const keyframeSpecs = new Map([
    [fIdx(18),  { name: 'F018_morning_east_sun.png',     brain: true }],
    [fIdx(31),  { name: 'F031_morning_commute.png' }],
    [fIdx(78),  { name: 'F078_noon_zenith.png',          brain: true }],
    [fIdx(148), { name: 'F148_sunset_west_sun.png',      brain: true }],
    [fIdx(157), { name: 'F157_bluehour_overview.png',    brain: false }],
    [fIdx(190), { name: 'F190_night_overview.png',       brain: false }],
    [fIdx(262), { name: 'F262_midnight_quiet.png',       brain: true }],
    [fIdx(331), { name: 'F331_tianhe_crowds.png' }],
    [fIdx(490), { name: 'F490_night_cbd_trails.png',     brain: true }],
    [fIdx(499), { name: 'F499_linjiang_tunnel.png' }],
    [fIdx(631), { name: 'F631_liede_queue.png' }],
    [fIdx(756), { name: 'F756_evening_outbound.png' }],
    [fIdx(790), { name: 'F790_night_bridges_canton.png', brain: true }],
    [fIdx(825), { name: 'F825_midnight_step.png',        brain: false }],
    [fIdx(899), { name: 'F899_final_dawn.png',           brain: false }],
  ]);

  const serverProc = spawn('node', [path.join(DIORAMA_DIR, 'tools', 'serve.mjs'), '--port', String(opts.port)], {
    cwd: REPO_ROOT,
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  let serverLog = '';
  serverProc.stdout.on('data', (d) => { serverLog += d.toString(); });
  serverProc.stderr.on('data', (d) => { serverLog += d.toString(); });

  await waitForHttp(`http://127.0.0.1:${opts.port}/`);
  console.log(`[timelapse] static server ready on http://127.0.0.1:${opts.port}/`);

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

  // Give moving pixel silhouettes and the fine lines of light extra headroom.
  const ffmpegArgs = [
    '-y',
    '-f', 'image2pipe',
    '-vcodec', 'png',
    '-r', String(opts.fps),
    '-i', '-',
    '-stream_loop', '-1', '-i', path.join(DIORAMA_DIR, 'assets/music/pearl-river-30s.wav'),
    '-map', '0:v:0', '-map', '1:a:0',
    '-t', String(opts.frames / opts.fps),
    '-c:a', 'aac', '-b:a', '224k',
    '-metadata:s:a:0', 'handler_name=珠江跳格',
    '-c:v', 'libx264',
    '-preset', 'slow',
    '-b:v', '6500k',
    '-maxrate', '10500k',
    '-bufsize', '16000k',
    '-pix_fmt', 'yuv420p',
    '-movflags', '+faststart',
    opts.out,
  ];
  const ffmpegProc = spawn(opts.ffmpeg, ffmpegArgs, {
    stdio: ['pipe', 'pipe', 'pipe'],
  });
  let ffmpegLog = '';
  ffmpegProc.stderr.on('data', (d) => { ffmpegLog += d.toString(); });
  const ffmpegDone = new Promise((resolve, reject) => {
    ffmpegProc.on('close', (code) => {
      if (code === 0) resolve();
      else reject(new Error(`ffmpeg exited with code ${code}: ${ffmpegLog.slice(-1000)}`));
    });
    ffmpegProc.on('error', reject);
  });

  let cdp = null;
  const consoleErrors = [];
  const pageExceptions = [];
  const networkErrors = [];

  try {
    const listRes = await waitForHttp(`http://127.0.0.1:${opts.cdpPort}/json/list`);
    const targets = await listRes.json();
    const pageTarget = targets.find((t) => t.type === 'page') || targets[0];
    if (!pageTarget?.webSocketDebuggerUrl) {
      throw new Error(`No Chrome page target found`);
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
    await cdp.send('Page.navigate', { url: `http://127.0.0.1:${opts.port}/` });
    await Promise.race([loadDone, sleep(15000)]);

    const initState = await cdp.evalAsync(`(async () => {
      const deadline = Date.now() + 20000;
      while (!window.__GZ_DIORAMA__ && Date.now() < deadline) {
        await new Promise((r) => setTimeout(r, 100));
      }
      if (!window.__GZ_DIORAMA__) throw new Error('window.__GZ_DIORAMA__ not found');
      await window.__GZ_DIORAMA__.waitReady();
      window.__GZ_DIORAMA__.setPaused(true);
      window.__GZ_DIORAMA__.openPopover(null);
      if (typeof window.__GZ_DIORAMA__.setUiVisible === 'function') {
        window.__GZ_DIORAMA__.setUiVisible({ pill: false, badge: true, clock: true });
      }
      window.__GZ_DIORAMA__.setTimelapseHour(${opts.startHour}, {
        timelapseTrails: true,
        showClock: true,
        smoothGlide: true,
      });
      await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
      return window.__GZ_DIORAMA__.getState();
    })()`);

    console.log('[timelapse] INITIAL_STATE:', JSON.stringify(initState));
    const as = initState?.assetStatus || {};
    if (!as.terrainReal || as.landmarksReal?.length !== 44 || initState.trafficLoaded === false) {
      throw new Error(`Pre-render asset/traffic check failed: ${JSON.stringify(initState)}`);
    }

    const t0 = Date.now();
    for (let f = 0; f < opts.frames; f++) {
      const sec = 30 * f / opts.frames;
      const hour = opts.startHour + (f / opts.frames) * opts.spanHours;
      const cam = sampleCamera(sec);

      const frameMeta = await cdp.evalAsync(`(() => {
        const api = window.__GZ_DIORAMA__;
        if (typeof api.setUiVisible === 'function') {
          api.setUiVisible({ pill: false, badge: true, clock: true });
        }
        api.focusCamera(${cam.x.toFixed(3)}, ${cam.y.toFixed(3)}, ${cam.zoom.toFixed(4)}, { instant: true, smoothGlide: ${!cam.isHold}, deferRender: true });
        api.setTimelapseHour(${hour.toFixed(5)}, { timelapseTrails: true, showClock: true, smoothGlide: ${!cam.isHold}, deferRender: true });
        if (typeof api.renderNow === 'function') api.renderNow();
        ${keyframeSpecs.has(f) ? 'return api.getState();' : 'return null;'}
      })()`);

      const { data } = await cdp.send('Page.captureScreenshot', { format: 'png' });
      const buf = Buffer.from(data, 'base64');
      await writePipe(ffmpegProc.stdin, buf);

      const kf = keyframeSpecs.get(f);
      if (kf) {
        await fs.writeFile(path.join(opts.kfDir, kf.name), buf);
        if (opts.brainDir && kf.brain) {
          await fs.writeFile(path.join(opts.brainDir, kf.name), buf);
        }
        console.log(`[timelapse] Saved ${kf.name} (f=${f}/${opts.frames}, hr=${hour.toFixed(2)}, cam=${cam.x.toFixed(0)},${cam.y.toFixed(0)}@${cam.zoom.toFixed(2)}x, veh=${frameMeta?.vehicleCount}, ped=${frameMeta?.pedestrianCount})`);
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
    try { ffmpegProc.stdin.destroy(); } catch {}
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
