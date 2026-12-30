// 48-second 16-bit Cantonese loop《西关叹茶》.
// Muted by default; unlocks Web Audio on click/M key without breaking manual lighting.
const PERIOD = 48.0;

export function attachMusic(button, level) {
  let enabled = false;
  let paused = false;
  let context = null;
  let decoded = null;
  let voice = null;
  let cursor = 0;
  let revision = 0;

  const audible = () => enabled && !paused && !document.hidden;
  const volume = () => (Number(level.value) / 100) ** 1.5;

  function reflect() {
    button.classList.toggle('is-active', enabled);
    button.setAttribute('aria-pressed', String(enabled));
    button.title = (enabled ? '关闭' : '开启') + button.getAttribute('aria-label') + '(M)';
  }

  async function loadTrack() {
    const response = await fetch(button.dataset.track);
    if (!response.ok) throw new Error('Music load failed');
    return context.decodeAudioData(await response.arrayBuffer());
  }

  async function sync() {
    const request = ++revision;
    if (!audible()) {
      if (!voice) {
        if (context) void context.suspend();
        return;
      }
      const { start, gain, source } = voice;
      const now = context.currentTime;
      cursor = (cursor + now - start) % PERIOD;
      voice = null;
      gain.gain.setTargetAtTime(0, now, 0.006);
      source.onended = () => {
        gain.disconnect();
        if (!audible()) void context.suspend();
      };
      source.stop(now + 0.04);
      return;
    }

    try {
      context ??= new AudioContext();
      const ready = context.resume();
      decoded ??= loadTrack();
      const [, buffer] = await Promise.all([ready, decoded]);
      if (request !== revision || voice) return;

      const source = context.createBufferSource();
      source.buffer = buffer;
      source.loop = true;
      // Guard against MP3 trailing encoder padding while staying strictly within buffer.duration
      source.loopStart = 0;
      source.loopEnd = Math.min(PERIOD, buffer.duration);

      const gain = context.createGain();
      source.connect(gain).connect(context.destination);
      const start = context.currentTime;
      gain.gain.setValueAtTime(0, start);
      gain.gain.setTargetAtTime(volume(), start, 0.01);
      source.start(start, cursor % source.loopEnd);
      voice = { source, gain, start };
    } catch {
      if (request !== revision) return;
      decoded = null;
      enabled = false;
      reflect();
      button.title = '配乐暂时无法播放，点击重试';
      if (context) void context.suspend();
    }
  }

  button.addEventListener('click', () => {
    enabled = !enabled;
    reflect();
    sync();
  });

  level.addEventListener('input', () => {
    if (voice && context) {
      voice.gain.gain.setTargetAtTime(volume(), context.currentTime, 0.012);
    }
  });

  document.addEventListener('visibilitychange', sync);
  window.addEventListener('keydown', (e) => {
    if (e.code !== 'KeyM' || e.repeat || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
    if (e.target.matches?.('textarea,select,[contenteditable],input:not([type=range])')) return;
    button.click();
  });

  return {
    setPaused(value) {
      if (paused === value) return;
      paused = value;
      sync();
    },
    isEnabled() {
      return enabled;
    },
  };
}
