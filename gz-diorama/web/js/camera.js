/**
 * Smooth pointer-drag, inertia, cursor-anchored zoom, touch pinch,
 * and keyboard camera controller for the Guangzhou Paper Diorama.
 */

export const DEFAULT_ZOOM_PRESETS = [1, 2, 3, 4];

export class DioramaCamera {
  constructor(canvas, options = {}) {
    this.canvas = canvas;
    this.centerDefault = options.center || { x: 0, y: 0 };
    this.bounds = options.bounds || { minX: -1280, maxX: 1280, minY: -820, maxY: 820 };
    this.minZoom = options.minZoom ?? 0.55;
    this.maxZoom = options.maxZoom ?? 4.0;
    this.zoomPresets = options.zoomPresets || DEFAULT_ZOOM_PRESETS;
    this.overviewSpan = options.overviewSpan || { width: 1560, height: 920 };
    this.defaultOverviewZoom = options.defaultZoom ?? null;

    this.x = this.centerDefault.x;
    this.y = this.centerDefault.y;
    this.zoom = 1.0;

    // Velocity in world px/sec for gentle drag inertia
    this.vx = 0;
    this.vy = 0;

    // Smooth animated target
    this.target = null; // { x, y, zoom }

    // Pointer / touch tracking
    this.pointers = new Map();
    this.isDragging = false;
    this.dragMoved = false;
    this.dragStart = null;
    this.lastPos = null;
    this.lastTime = 0;
    this.pinchStartDist = 0;
    this.pinchStartZoom = 1;

    // Active WASD/arrow keys
    this.keys = new Set();

    // Callbacks
    this.onClick = options.onClick || null;
    this.onHover = options.onHover || null;
    this.onCycleLight = options.onCycleLight || null;
    this.onStation = options.onStation || null;
    this.onTogglePause = options.onTogglePause || null;
    this.onToggleTimelapse = options.onToggleTimelapse || null;
    this.onEscape = options.onEscape || null;
    this.onChange = options.onChange || null;

    this._bindEvents();
  }

  get viewportWidth() {
    return this.canvas.clientWidth || window.innerWidth || 1280;
  }

  get viewportHeight() {
    return this.canvas.clientHeight || window.innerHeight || 720;
  }

  computeOverviewZoom() {
    const w = this.viewportWidth;
    const h = this.viewportHeight;
    const fitW = (w * 0.90) / Math.max(this.overviewSpan.width, 640);
    const fitH = (h * 0.86) / Math.max(this.overviewSpan.height, 420);
    const fit = Math.min(fitW, fitH);
    const rounded = Math.round(fit * 20) / 20;
    return Math.max(this.minZoom, Math.min(2.0, rounded));
  }

  resetOverview(instant = false) {
    const z = this.computeOverviewZoom();
    this.focus(this.centerDefault.x, this.centerDefault.y, z, instant);
  }

  focus(x, y, zoom = this.zoom, instant = false) {
    const clampedZoom = Math.max(this.minZoom, Math.min(this.maxZoom, zoom));
    const cx = Math.max(this.bounds.minX, Math.min(this.bounds.maxX, x));
    const cy = Math.max(this.bounds.minY, Math.min(this.bounds.maxY, y));
    this.vx = 0;
    this.vy = 0;
    if (instant) {
      this.x = cx;
      this.y = cy;
      this.zoom = clampedZoom;
      this.target = null;
      this.onChange?.();
    } else {
      this.target = { x: cx, y: cy, zoom: clampedZoom };
    }
  }

  cycleZoomPreset() {
    const cur = this.zoom;
    const overviewZ = this.computeOverviewZoom();
    const steps = overviewZ < this.zoomPresets[0] - 0.1
      ? [overviewZ, ...this.zoomPresets]
      : [...this.zoomPresets];
    let next = steps[0];
    for (const p of steps) {
      if (p > cur + 0.12) {
        next = p;
        break;
      }
    }
    this.focus(this.x, this.y, next, false);
    return next;
  }

  screenToWorld(clientX, clientY) {
    const rect = this.canvas.getBoundingClientRect();
    const sx = clientX - rect.left;
    const sy = clientY - rect.top;
    return {
      x: this.x + (sx - rect.width * 0.5) / this.zoom,
      y: this.y + (sy - rect.height * 0.5) / this.zoom,
    };
  }

  worldToScreen(wx, wy) {
    const w = this.viewportWidth;
    const h = this.viewportHeight;
    return {
      x: (wx - this.x) * this.zoom + w * 0.5,
      y: (wy - this.y) * this.zoom + h * 0.5,
    };
  }

  update(dt) {
    const safeDt = Math.min(dt, 0.05);
    let moved = false;

    // 1. Keyboard panning
    const panSpeed = 480 / Math.max(this.zoom, 0.55);
    let kx = 0;
    let ky = 0;
    if (this.keys.has('ArrowLeft') || this.keys.has('KeyA')) kx -= 1;
    if (this.keys.has('ArrowRight') || this.keys.has('KeyD')) kx += 1;
    if (this.keys.has('ArrowUp') || this.keys.has('KeyW')) ky -= 1;
    if (this.keys.has('ArrowDown') || this.keys.has('KeyS')) ky += 1;
    if (kx !== 0 || ky !== 0) {
      this.target = null;
      const len = Math.hypot(kx, ky);
      this.x += (kx / len) * panSpeed * safeDt;
      this.y += (ky / len) * panSpeed * safeDt;
      moved = true;
    }

    // 2. Smooth flight target
    if (this.target) {
      const k = 1 - Math.exp(-8.5 * safeDt);
      this.x += (this.target.x - this.x) * k;
      this.y += (this.target.y - this.y) * k;
      this.zoom += (this.target.zoom - this.zoom) * k;
      moved = true;
      if (
        Math.abs(this.target.x - this.x) < 0.15 &&
        Math.abs(this.target.y - this.y) < 0.15 &&
        Math.abs(this.target.zoom - this.zoom) < 0.004
      ) {
        this.x = this.target.x;
        this.y = this.target.y;
        this.zoom = this.target.zoom;
        this.target = null;
      }
    } else if (!this.isDragging && (Math.abs(this.vx) > 0.5 || Math.abs(this.vy) > 0.5)) {
      // 3. Gentle exponential drag inertia
      this.x += this.vx * safeDt;
      this.y += this.vy * safeDt;
      const damp = Math.exp(-7.5 * safeDt);
      this.vx *= damp;
      this.vy *= damp;
      moved = true;
    }

    // Soft world bounds clamping
    const clampedX = Math.max(this.bounds.minX, Math.min(this.bounds.maxX, this.x));
    const clampedY = Math.max(this.bounds.minY, Math.min(this.bounds.maxY, this.y));
    if (clampedX !== this.x) {
      this.x = clampedX;
      this.vx *= 0.2;
    }
    if (clampedY !== this.y) {
      this.y = clampedY;
      this.vy *= 0.2;
    }

    if (moved) {
      this.onChange?.();
    }
  }

  _bindEvents() {
    const c = this.canvas;

    c.addEventListener('pointerdown', (e) => {
      if (e.button !== 0 && e.pointerType === 'mouse') return;
      c.setPointerCapture(e.pointerId);
      this.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      this.target = null;
      this.vx = 0;
      this.vy = 0;

      if (this.pointers.size === 1) {
        this.isDragging = true;
        this.dragMoved = false;
        this.dragStart = { x: e.clientX, y: e.clientY };
        this.lastPos = { x: e.clientX, y: e.clientY };
        this.lastTime = performance.now();
        c.classList.add('is-dragging');
      } else if (this.pointers.size === 2) {
        const pts = [...this.pointers.values()];
        this.pinchStartDist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
        this.pinchStartZoom = this.zoom;
        this.dragMoved = true;
      }
    });

    c.addEventListener('pointermove', (e) => {
      if (this.pointers.has(e.pointerId)) {
        this.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      }

      if (this.pointers.size === 2) {
        const pts = [...this.pointers.values()];
        const dist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
        if (this.pinchStartDist > 8) {
          const midX = (pts[0].x + pts[1].x) * 0.5;
          const midY = (pts[0].y + pts[1].y) * 0.5;
          const before = this.screenToWorld(midX, midY);
          this.zoom = Math.max(this.minZoom, Math.min(this.maxZoom, this.pinchStartZoom * (dist / this.pinchStartDist)));
          const after = this.screenToWorld(midX, midY);
          this.x += before.x - after.x;
          this.y += before.y - after.y;
          this.onChange?.();
        }
        return;
      }

      if (this.isDragging && this.lastPos) {
        const dx = e.clientX - this.lastPos.x;
        const dy = e.clientY - this.lastPos.y;
        const totalDist = Math.hypot(e.clientX - this.dragStart.x, e.clientY - this.dragStart.y);
        if (totalDist > 4) this.dragMoved = true;

        this.x -= dx / this.zoom;
        this.y -= dy / this.zoom;

        const now = performance.now();
        const dt = Math.max(0.008, (now - this.lastTime) / 1000);
        const instVx = -(dx / this.zoom) / dt;
        const instVy = -(dy / this.zoom) / dt;
        this.vx = this.vx * 0.55 + instVx * 0.45;
        this.vy = this.vy * 0.55 + instVy * 0.45;

        this.lastPos = { x: e.clientX, y: e.clientY };
        this.lastTime = now;
        this.onChange?.();
      } else if (e.pointerType === 'mouse' && this.onHover) {
        const wp = this.screenToWorld(e.clientX, e.clientY);
        this.onHover(wp.x, wp.y);
      }
    });

    const endPointer = (e) => {
      if (this.pointers.has(e.pointerId)) {
        this.pointers.delete(e.pointerId);
      }
      if (this.pointers.size === 1) {
        // Hand off smoothly to the remaining finger after a 2-finger pinch (zero pan jump!)
        const [rem] = this.pointers.values();
        this.isDragging = true;
        this.dragMoved = true;
        this.lastPos = { x: rem.x, y: rem.y };
        this.lastTime = performance.now();
        this.vx = 0;
        this.vy = 0;
      } else if (this.pointers.size === 0) {
        const wasClick = this.isDragging && !this.dragMoved;
        this.isDragging = false;
        this.lastPos = null;
        c.classList.remove('is-dragging');
        if (wasClick && this.onClick) {
          const wp = this.screenToWorld(e.clientX, e.clientY);
          this.onClick(wp.x, wp.y, e.clientX, e.clientY);
        }
      }
    };

    c.addEventListener('pointerup', endPointer);
    c.addEventListener('pointercancel', endPointer);
    // Prevent iOS Safari native pinch gesture from interfering with WebGL pinch-zoom
    c.addEventListener('gesturestart', (e) => e.preventDefault(), { passive: false });
    c.addEventListener('gesturechange', (e) => e.preventDefault(), { passive: false });

    // Cursor-anchored scroll wheel zoom with crisp pixel-friendly increments
    c.addEventListener('wheel', (e) => {
      e.preventDefault();
      this.target = null;
      const before = this.screenToWorld(e.clientX, e.clientY);
      const factor = Math.exp(-e.deltaY * 0.0016);
      let nextZoom = Math.max(this.minZoom, Math.min(this.maxZoom, this.zoom * factor));
      for (const preset of this.zoomPresets) {
        if (Math.abs(nextZoom - preset) < 0.045) {
          nextZoom = preset;
          break;
        }
      }
      this.zoom = nextZoom;
      const after = this.screenToWorld(e.clientX, e.clientY);
      this.x += before.x - after.x;
      this.y += before.y - after.y;
      this.onChange?.();
    }, { passive: false });

    // Keyboard navigation
    window.addEventListener('keydown', (e) => {
      if (e.target.closest?.('.map-credit')) return;
      if (e.target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;
      if (e.code === 'Space' && e.target.matches?.('button:focus-visible')) return;
      this.keys.add(e.code);

      if (e.code === 'KeyL') {
        e.preventDefault();
        this.onCycleLight?.();
      } else if (e.code === 'KeyR') {
        e.preventDefault();
        this.resetOverview(false);
      } else if (e.code === 'KeyT') {
        e.preventDefault();
        this.onToggleTimelapse?.();
      } else if (e.code === 'Space') {
        e.preventDefault();
        this.onTogglePause?.();
      } else if (e.code === 'Escape') {
        this.onEscape?.();
      } else if (e.code >= 'Digit1' && e.code <= 'Digit5') {
        const idx = Number(e.code.slice(5)) - 1;
        this.onStation?.(idx);
      }
    });

    window.addEventListener('keyup', (e) => {
      this.keys.delete(e.code);
    });
  }
}
