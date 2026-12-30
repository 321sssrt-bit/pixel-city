// Dual-scene Web Audio crossfade engine for Guangzhou New Central Axis & Baietan.
// Architecture:
//   masterGain (volume slider + mute/pause)
//     <- slot['gz'].gain      <- looping AudioBufferSourceNode (48s)
//     <- slot['baietan'].gain <- looping AudioBufferSourceNode (48s)
//
// Guarantees:
// - Lazy decode & per-scene AudioBuffer caching (never decoded twice).
// - Smooth 0.8s click-free crossfade on scene switch while audible.
// - Rapid A -> B -> A switches reverse smoothly from live gain without popping or
//   spawning duplicate sources (stop is scheduled via cancelable timer after ramp).
// - Muted scene switching stays silent; unmuting fades in active track over 0.35s.

const PERIOD = 48.0;
const CROSSFADE_SEC = 0.8;
const FADE_IN_UNMUTE_SEC = 0.35;
const PAUSE_FADE_SEC = 0.04;

export function attachDualMusic(button, level, trackMap, initialSceneId = 'gz') {
  const sceneIds = Object.keys(trackMap);
  let activeSceneId = sceneIds.includes(initialSceneId) ? initialSceneId : sceneIds[0];
  let enabled = false;
  let paused = false;
  let context = null;
  let masterGain = null;
  let endingSources = 0;
  let revision = 0;
  let crossfadeCount = 0;
  let lastTransitionKind = 'idle';

  const decodedCache = new Map();
  const decodedReady = new Set();
  const slots = {};

  for (const id of sceneIds) {
    slots[id] = {
      id,
      gainNode: null,
      source: null,
      startTime: 0,
      loopEnd: PERIOD,
      cursor: 0,
      targetGain: 0,
      stopTimer: null,
    };
  }

  const audible = () => enabled && !paused && !document.hidden;
  const volume = () => (Number(level.value) / 100) ** 1.5;

  function activeTrackMeta() {
    return trackMap[activeSceneId] || { title: '配乐', uri: '' };
  }

  function reflectButton(errorTitle = null) {
    const title = activeTrackMeta().title;
    button.classList.toggle('is-active', enabled);
    button.setAttribute('aria-pressed', String(enabled));
    button.setAttribute('aria-label', `配乐《${title}》`);
    button.title = errorTitle || `${enabled ? '关闭' : '开启'}配乐《${title}》(M)`;
  }

  function ensureGraph() {
    if (context) return;
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    context = new AudioCtx();
    masterGain = context.createGain();
    masterGain.gain.setValueAtTime(volume(), context.currentTime);
    masterGain.connect(context.destination);

    for (const id of sceneIds) {
      const g = context.createGain();
      g.gain.value = 0;
      g.connect(masterGain);
      slots[id].gainNode = g;
    }
  }

  function clearSlotStopTimer(slot) {
    if (slot.stopTimer !== null) {
      clearTimeout(slot.stopTimer);
      slot.stopTimer = null;
    }
  }

  function saveSlotCursor(slot, now) {
    if (!slot.source) return;
    const elapsed = Math.max(0, now - slot.startTime);
    const loopLen = slot.loopEnd || PERIOD;
    slot.cursor = (slot.cursor + elapsed) % loopLen;
  }

  function suspendIfIdle() {
    if (!audible() && !endingSources && !sceneIds.some(id => slots[id].source)) {
      void context.suspend();
    }
  }

  function stopAfterFade(slot, end) {
    // A wall-clock timer can run ahead of the audio clock, or late in a background tab.
    const remaining = end - context.currentTime;
    if (remaining > 0 && context.state === 'running') {
      slot.stopTimer = setTimeout(() => stopAfterFade(slot, end), Math.ceil(remaining * 1000));
      return;
    }
    slot.stopTimer = null;
    saveSlotCursor(slot, Math.min(end, context.currentTime));
    const src = slot.source;
    slot.source = null;
    // Suspending before the last audio quantum delays 'ended' until the next resume.
    endingSources++;
    src.onended = () => {
      src.disconnect();
      endingSources--;
      suspendIfIdle();
    };
    src.stop();
  }

  function loadTrackBuffer(sceneId) {
    if (decodedCache.has(sceneId)) return decodedCache.get(sceneId);
    const meta = trackMap[sceneId];
    if (!meta?.uri) {
      return Promise.reject(new Error(`Missing audio track URI for ${sceneId}`));
    }
    const promise = (async () => {
      const response = await fetch(meta.uri);
      if (!response.ok) throw new Error(`Music load failed (${sceneId})`);
      const arrayBuf = await response.arrayBuffer();
      const audioBuf = await context.decodeAudioData(arrayBuf);
      decodedReady.add(sceneId);
      return audioBuf;
    })().catch((err) => {
      decodedCache.delete(sceneId);
      decodedReady.delete(sceneId);
      throw err;
    });
    decodedCache.set(sceneId, promise);
    return promise;
  }

  function startSlotSource(slot, buffer, now) {
    clearSlotStopTimer(slot);
    if (slot.source) return;
    const src = context.createBufferSource();
    src.buffer = buffer;
    src.loop = true;
    src.loopStart = 0;
    const loopEnd = Math.min(PERIOD, buffer.duration);
    src.loopEnd = loopEnd;
    src.connect(slot.gainNode);
    const offset = slot.cursor % loopEnd;
    src.start(now, offset);
    slot.source = src;
    slot.startTime = now;
    slot.loopEnd = loopEnd;
  }

  function rampSlot(slot, target, durationSec, now, current = slot.gainNode.gain.value) {
    clearSlotStopTimer(slot);
    const param = slot.gainNode.gain;
    const end = now + durationSec;
    // Anchor even a settled gain at 'now'. Otherwise Web Audio can interpolate
    // from the end of an earlier fade and jump on the first frame of this one.
    param.cancelScheduledValues(now);
    param.setValueAtTime(current, now);
    param.linearRampToValueAtTime(target, end);
    slot.targetGain = target;
    if (target === 0) {
      slot.stopTimer = setTimeout(() => stopAfterFade(slot, end), durationSec * 1000);
    }
  }

  function fadeOutAllAndSuspend() {
    if (!context) return;
    const now = context.currentTime;
    for (const id of sceneIds) {
      const slot = slots[id];
      if (slot.source) rampSlot(slot, 0, PAUSE_FADE_SEC, now);
    }
    suspendIfIdle();
  }

  async function sync(reason = 'sync') {
    const req = ++revision;
    if (!audible()) {
      fadeOutAllAndSuspend();
      lastTransitionKind = 'muted_or_paused';
      return;
    }

    const targetId = activeSceneId;
    try {
      ensureGraph();
      const resumePromise = context.resume();
      const bufferPromise = loadTrackBuffer(targetId);
      const [, buffer] = await Promise.all([resumePromise, bufferPromise]);
      if (req !== revision || !audible() || activeSceneId !== targetId) return;

      const now = context.currentTime;
      const inSlot = slots[targetId];
      const otherPlaying = sceneIds
        .filter((id) => id !== targetId && !!slots[id].source)
        .map((id) => slots[id]);

      const isCrossfade = reason === 'switch' && otherPlaying.length > 0;
      const fadeInDur = isCrossfade ? CROSSFADE_SEC : FADE_IN_UNMUTE_SEC;

      for (const outSlot of otherPlaying) {
        rampSlot(outSlot, 0, isCrossfade ? CROSSFADE_SEC : PAUSE_FADE_SEC, now);
      }

      // A new voice starts at silence even if the previous audio quantum hasn't completed.
      const startGain = inSlot.source ? inSlot.gainNode.gain.value : 0;
      if (!inSlot.source) startSlotSource(inSlot, buffer, now);
      rampSlot(inSlot, 1, fadeInDur, now, startGain);

      if (isCrossfade) {
        crossfadeCount++;
        lastTransitionKind = 'crossfade';
      } else {
        lastTransitionKind = 'fade_in';
      }
    } catch {
      if (req !== revision) return;
      enabled = false;
      reflectButton('配乐暂时无法播放，点击重试');
      fadeOutAllAndSuspend();
    }
  }

  function setEnabled(next) {
    const want = !!next;
    if (enabled === want) return enabled;
    enabled = want;
    reflectButton();
    void sync(want ? 'unmute' : 'mute');
    return enabled;
  }

  function switchScene(nextSceneId) {
    if (!trackMap[nextSceneId] || nextSceneId === activeSceneId) return;
    activeSceneId = nextSceneId;
    reflectButton();
    if (!audible()) {
      // Muted/paused: silently update selected track without creating AudioContext or playing
      lastTransitionKind = 'silent_switch';
      return;
    }
    void sync('switch');
  }

  function setVolumePercent(pct) {
    const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
    level.value = String(clamped);
    if (masterGain && context) {
      masterGain.gain.setTargetAtTime(volume(), context.currentTime, 0.012);
    }
  }

  button.addEventListener('click', () => {
    setEnabled(!enabled);
  });

  level.addEventListener('input', () => {
    if (masterGain && context) {
      masterGain.gain.setTargetAtTime(volume(), context.currentTime, 0.012);
    }
  });

  document.addEventListener('visibilitychange', () => {
    void sync('visibility');
  });

  window.addEventListener('keydown', (e) => {
    if (e.code !== 'KeyM' || e.repeat || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
    if (e.target.matches?.('textarea,select,[contenteditable],input:not([type=range])')) return;
    button.click();
  });

  reflectButton();

  return {
    switchScene,
    setEnabled,
    setVolumePercent,
    setPaused(value) {
      const next = !!value;
      if (paused === next) return;
      paused = next;
      void sync('pause');
    },
    isEnabled() {
      return enabled;
    },
    getAudioState() {
      const slotStates = {};
      for (const id of sceneIds) {
        const s = slots[id];
        slotStates[id] = {
          playing: !!s.source,
          gain: s.gainNode ? Number(s.gainNode.gain.value.toFixed(4)) : 0,
          targetGain: s.targetGain,
          cursorSec: Number(s.cursor.toFixed(2)),
        };
      }
      const activeSources = sceneIds.filter((id) => !!slots[id].source).length;
      return {
        enabled,
        paused,
        audible: audible(),
        activeSceneId,
        activeTrack: activeSceneId,
        activeTrackTitle: activeTrackMeta().title,
        activeSources,
        volume: Number(volume().toFixed(4)),
        masterGain: masterGain ? Number(masterGain.gain.value.toFixed(4)) : 0,
        contextState: context ? context.state : 'uninitialized',
        crossfadeDurationSec: CROSSFADE_SEC,
        fadeInUnmuteSec: FADE_IN_UNMUTE_SEC,
        crossfadeCount,
        lastTransitionKind,
        decodedTracks: [...decodedReady],
        slots: slotStates,
      };
    },
  };
}
