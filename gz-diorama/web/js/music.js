// One loop per 48-second H5 day. Manual light changes leave the phrase intact.
const PERIOD = 48;

export function attachMusic(button, level) {
  let enabled = false, paused = false;
  let context, decoded, voice;
  let cursor = 0, revision = 0;
  const audible = () => enabled && !paused && !document.hidden;
  const volume = () => (Number(level.value) / 100) ** 1.5;

  function reflect() {
    button.classList.toggle('is-active', enabled);
    button.setAttribute('aria-pressed', String(enabled));
    button.title = (enabled ? '关闭' : '开启') + '配乐《珠江跳格》(M)';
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
      // Save the playhead before the short release so pausing doesn't
      // advance the music, even if playback resumes during the release.
      const { start, gain, source } = voice;
      const now = context.currentTime;
      cursor = (cursor + now - start) % PERIOD;
      voice = null;
      gain.gain.setTargetAtTime(0, now, .005);
      source.onended = () => {
        gain.disconnect();
        if (!audible()) void context.suspend();
      };
      source.stop(now + .035);
      return;
    }

    try {
      // Unlock from a user gesture before awaiting the MP3, including file://.
      context ??= new AudioContext();
      const ready = context.resume();
      decoded ??= loadTrack();
      const [, buffer] = await Promise.all([ready, decoded]);
      if (request !== revision || voice) return;

      const source = context.createBufferSource();
      source.buffer = buffer;
      source.loop = true;
      source.loopEnd = PERIOD;
      const gain = context.createGain();
      source.connect(gain).connect(context.destination);
      const start = context.currentTime;
      gain.gain.setValueAtTime(0, start);
      gain.gain.setTargetAtTime(volume(), start, .008);
      source.start(start, cursor);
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
    voice?.gain.gain.setTargetAtTime(volume(), context.currentTime, .012);
  });
  document.addEventListener('visibilitychange', sync);
  window.addEventListener('keydown', e => {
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
  };
}
