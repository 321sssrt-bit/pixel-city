#!/usr/bin/env python3
"""Generate《鹅潭夜泊》(Baietan Evening Mooring) — an original 48.000s seamless loop.

Musical grounding:
- Guangzhou Liwan / Xiguan Cantonese silk-and-bamboo ("五架头" spirit: expressive
  gaohu lead, dual-course hammered yangqin ripples, warm plucked pipa/qinqin
  counter-voice, airy bamboo flute/xiao echoes, soft muyu woodblock & chime)
  blended with warm evening Baietan river Lo-Fi pad and sub-bass.
- Key: D major pentatonic (D E F# A B) with subtle Cantonese passing inflections.
- Meter & tempo: 4/4, 80 BPM, 16 bars = exact 48.000 s (2,116,800 samples @ 44.1 kHz).
- Seamless wrap: Renders 3 continuous cycles through tempo-synced stereo delay
  and a 2.4 s damped stereo plate reverb, then slices the exact middle 48.000 s
  cycle on sample-aligned bar boundaries.

Outputs:
- baietan-diorama/audio/etan_yebo_loop.wav (44.1 kHz, 16-bit stereo PCM, exact 48.000 s)
- baietan-diorama/audio/etan_yebo_loop.mp3 (160 kbps CBR MP3 via ffmpeg/libmp3lame)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import wave

import numpy as np

SR = 44100
BPM = 80.0
BEATS_PER_BAR = 4
BARS = 16
TOTAL_BEATS = BARS * BEATS_PER_BAR  # 64 beats
BEAT_SEC = 60.0 / BPM               # 0.750 s
BAR_SEC = BEAT_SEC * BEATS_PER_BAR  # 3.000 s
LOOP_SEC = BARS * BAR_SEC           # 48.000 s exact
LOOP_SAMPLES = int(round(LOOP_SEC * SR))  # 2,116,800 samples exact

ROOT = Path(__file__).resolve().parents[1]
AUDIO_DIR = ROOT / "audio"
WAV_PATH = AUDIO_DIR / "etan_yebo_loop.wav"
MP3_PATH = AUDIO_DIR / "etan_yebo_loop.mp3"

NOTE_OFFSETS = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3,
    "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8,
    "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11,
}


def note_freq(name: str) -> float:
    """Convert scientific pitch notation (e.g. 'F#5', 'D2') to Hz (A4 = 440)."""
    if len(name) >= 3 and name[1] in "#b":
        pitch, octave = name[:2], int(name[2:])
    else:
        pitch, octave = name[0], int(name[1:])
    midi = (octave + 1) * 12 + NOTE_OFFSETS[pitch]
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def pan_gains(pan: float) -> tuple[float, float]:
    """Constant-power stereo pan law (-1 = left, 0 = center, +1 = right)."""
    angle = (max(-1.0, min(1.0, pan)) + 1.0) * (math.pi * 0.25)
    return math.cos(angle), math.sin(angle)


def add_mono_to_stereo(bus: np.ndarray, sig: np.ndarray, start_sample: int, pan: float = 0.0, gain: float = 1.0) -> None:
    """Mix a mono note/event into a circular stereo loop buffer with wrap-around."""
    n = len(sig)
    if n == 0:
        return
    gl, gr = pan_gains(pan)
    gl *= gain
    gr *= gain
    total = bus.shape[0]
    pos = start_sample % total
    rem = n
    src = 0
    while rem > 0:
        chunk = min(rem, total - pos)
        seg = sig[src:src + chunk]
        bus[pos:pos + chunk, 0] += seg * gl
        bus[pos:pos + chunk, 1] += seg * gr
        pos = (pos + chunk) % total
        src += chunk
        rem -= chunk


def fft_eq_periodic(stereo: np.ndarray, response_fn) -> np.ndarray:
    """Apply exact circular zero-phase spectral shaping to a periodic stereo loop."""
    n = stereo.shape[0]
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    resp = response_fn(freqs).astype(np.float64)
    out = np.empty_like(stereo)
    for ch in range(2):
        spec = np.fft.rfft(stereo[:, ch])
        spec *= resp
        out[:, ch] = np.fft.irfft(spec, n=n)
    return out


def butterworth_mag(freqs: np.ndarray, cutoff: float, order: int = 2, highpass: bool = False) -> np.ndarray:
    eps = 1e-12
    ratio = freqs / max(cutoff, eps)
    if highpass:
        # Avoid division by zero at DC
        inv = np.where(freqs > eps, cutoff / np.maximum(freqs, eps), 1e12)
        return np.where(freqs > eps, 1.0 / np.sqrt(1.0 + inv ** (2 * order)), 0.0)
    return 1.0 / np.sqrt(1.0 + ratio ** (2 * order))


def karplus_strong_string(
    freq: float,
    dur_sec: float,
    rng: np.random.Generator,
    damping: float = 0.997,
    brightness: float = 0.55,
    pluck_pos: float = 0.22,
    mallet_click: float = 0.0,
) -> np.ndarray:
    """Vectorized period-block Karplus-Strong physical string model with fractional delay."""
    n_samples = int(round(dur_sec * SR))
    if n_samples <= 0:
        return np.zeros(0, dtype=np.float64)

    period_f = SR / freq
    p_int = max(4, int(math.floor(period_f)))
    frac = period_f - p_int

    # Excitation burst: soft filtered noise shaped by pluck position comb
    exc = rng.standard_normal(p_int)
    # Warm low-pass smoothing on excitation (2-pass moving average)
    for _ in range(2):
        exc = 0.25 * np.roll(exc, 1) + 0.5 * exc + 0.25 * np.roll(exc, -1)
    # Pluck position comb filter (simulates plucking along string length)
    comb_delay = max(1, int(round(p_int * pluck_pos)))
    if comb_delay < p_int:
        exc = exc - 0.65 * np.roll(exc, comb_delay)
    # Optional soft bamboo mallet impulse (yangqin character)
    if mallet_click > 0.0:
        t_m = np.arange(p_int, dtype=np.float64) / SR
        mallet = (
            0.70 * np.sin(2.0 * math.pi * 2400.0 * t_m) * np.exp(-t_m / 0.0020)
            + 0.45 * np.sin(2.0 * math.pi * 4100.0 * t_m) * np.exp(-t_m / 0.0012)
        )
        exc = exc + mallet_click * mallet
    exc -= np.mean(exc)
    peak = np.max(np.abs(exc)) + 1e-9
    exc /= peak

    out = np.zeros(n_samples + p_int + 2, dtype=np.float64)
    out[:p_int] = exc

    # Block recurrence: each block of length p_int depends only on previous p_int + 1 samples
    # Linear interpolation for fractional period + 1-zero damping filter
    a = brightness
    b = 1.0 - brightness
    pos = p_int
    while pos < n_samples:
        end = min(pos + p_int, n_samples)
        m = end - pos
        src0 = out[pos - p_int:pos - p_int + m]
        # Previous sample for fractional delay & low-pass filter
        idx_prev = pos - p_int - 1
        if idx_prev >= 0:
            src1 = out[idx_prev:idx_prev + m]
        else:
            src1 = np.concatenate(([0.0], out[0:m - 1]))
        idx_prev2 = pos - p_int - 2
        if idx_prev2 >= 0:
            src2 = out[idx_prev2:idx_prev2 + m]
        else:
            pad = -idx_prev2
            src2 = np.concatenate((np.zeros(pad), out[0:max(0, m - pad)]))

        # Fractional delay interpolation
        delayed = (1.0 - frac) * src0 + frac * src1
        delayed_prev = (1.0 - frac) * src1 + frac * src2
        # Damped low-pass reflection
        out[pos:end] = damping * (a * delayed + b * delayed_prev)
        pos = end

    sig = out[:n_samples]
    # Soft 2 ms attack ramp to prevent harsh digital impulse & smooth 45 ms release
    att = min(int(0.0025 * SR), n_samples)
    if att > 0:
        sig[:att] *= np.linspace(0.0, 1.0, att)
    rel = min(int(0.055 * SR), n_samples)
    if rel > 0:
        sig[-rel:] *= np.linspace(1.0, 0.0, rel) ** 1.5
    return sig


def synth_yangqin_note(freq: float, dur_sec: float, vel: float, rng: np.random.Generator) -> np.ndarray:
    """Dual-course hammered dulcimer (扬琴): paired unison strings with crystalline shimmer."""
    # Higher pitches decay slightly faster like real steel/phosphor-bronze courses
    damp = max(0.9960, min(0.9989, 0.9993 - 0.0000018 * freq))
    s1 = karplus_strong_string(freq * 1.00055, dur_sec, rng, damping=damp, brightness=0.68, pluck_pos=0.16, mallet_click=0.48)
    s2 = karplus_strong_string(freq * 0.99945, dur_sec, rng, damping=damp, brightness=0.64, pluck_pos=0.19, mallet_click=0.36)
    sig = 0.52 * s1 + 0.48 * s2
    # Add delicate bell-like upper partial sparkle characteristic of struck steel courses
    t = np.arange(len(sig), dtype=np.float64) / SR
    shimmer = (
        0.16 * np.sin(2.0 * math.pi * freq * t) * np.exp(-t / 0.65)
        + 0.11 * np.sin(2.0 * math.pi * (2.0 * freq) * t + 0.4) * np.exp(-t / 0.28)
        + 0.06 * np.sin(2.0 * math.pi * (3.003 * freq) * t) * np.exp(-t / 0.12)
    )
    att = min(int(0.002 * SR), len(sig))
    shimmer[:att] *= np.linspace(0.0, 1.0, att)
    return (sig + shimmer) * vel


def synth_pipa_note(freq: float, dur_sec: float, vel: float, rng: np.random.Generator) -> np.ndarray:
    """Warm plucked lute (琵琶/秦琴): pear-wood body tone and crisp finger pluck."""
    damp = max(0.9952, min(0.9984, 0.9988 - 0.0000022 * freq))
    sig = karplus_strong_string(freq, dur_sec, rng, damping=damp, brightness=0.56, pluck_pos=0.26, mallet_click=0.16)
    # Pear-wood body resonance + slight nail pluck transient
    t = np.arange(len(sig), dtype=np.float64) / SR
    body = (
        0.22 * np.sin(2.0 * math.pi * 340.0 * t) * np.exp(-t / 0.055)
        + 0.12 * np.sin(2.0 * math.pi * 760.0 * t) * np.exp(-t / 0.028)
        + 0.14 * np.sin(2.0 * math.pi * freq * t) * np.exp(-t / 0.42)
    )
    att = min(int(0.0018 * SR), len(sig))
    body[:att] *= np.linspace(0.0, 1.0, att)
    return (sig + body) * vel


def synth_gaohu_note(
    freq: float,
    dur_sec: float,
    vel: float,
    rng: np.random.Generator,
    glide_from: float | None = None,
    glide_ms: float = 95.0,
    vib_depth_cents: float = 17.0,
) -> np.ndarray:
    """Expressive Cantonese bowed gaohu (高胡) with silk-string harmonics, portamento, and delayed vibrato."""
    n = int(round(dur_sec * SR))
    if n <= 0:
        return np.zeros(0, dtype=np.float64)
    t = np.arange(n, dtype=np.float64) / SR

    # Pitch trajectory: Cantonese smooth singing slide into target pitch
    f_curve = np.full(n, freq, dtype=np.float64)
    if glide_from is not None and glide_from > 0:
        g_sec = min(glide_ms / 1000.0, dur_sec * 0.45)
        g_n = max(1, int(round(g_sec * SR)))
        u = np.linspace(0.0, 1.0, g_n)
        ease = 1.0 - (1.0 - u) ** 2.4
        f_curve[:g_n] = glide_from * ((freq / glide_from) ** ease)

    # Delayed expressive Cantonese vibrato (blooms naturally after ~150 ms)
    vib_delay = 0.15
    vib_env = np.clip((t - vib_delay) / 0.26, 0.0, 1.0) ** 1.3
    rel_t = max(0.08, min(0.22, dur_sec * 0.28))
    vib_env *= np.clip((dur_sec - t) / rel_t, 0.0, 1.0)
    vib_hz = 5.35
    vib_ratio = 2.0 ** ((vib_depth_cents / 1200.0) * vib_env * np.sin(2.0 * math.pi * vib_hz * t))
    f_inst = f_curve * vib_ratio

    # Integrate instantaneous frequency to phase
    phase = 2.0 * math.pi * np.cumsum(f_inst) / SR

    # Authentic Cantonese gaohu snakeskin + hardwood soundbox formants (nasal-sweet singing resonance)
    def formant_gain(fh: np.ndarray) -> np.ndarray:
        f1 = 0.85 * np.exp(-0.5 * ((fh - 620.0) / 220.0) ** 2)
        f2 = 1.35 * np.exp(-0.5 * ((fh - 1420.0) / 380.0) ** 2)
        f3 = 0.95 * np.exp(-0.5 * ((fh - 2680.0) / 560.0) ** 2)
        f4 = 0.45 * np.exp(-0.5 * ((fh - 3950.0) / 680.0) ** 2)
        rolloff = 1.0 / (1.0 + (fh / 4500.0) ** 3.4)
        return (0.20 + f1 + f2 + f3 + f4) * rolloff

    sig = np.zeros(n, dtype=np.float64)
    # Bowed string rich odd/even harmonic structure (higher harmonics slightly brighten with bow swell)
    bow_swell = 0.78 + 0.28 * np.sin(math.pi * np.clip(t / max(dur_sec, 1e-6), 0.0, 1.0))
    harm_weights = [1.0, 0.88, 0.68, 0.46, 0.34, 0.24, 0.17, 0.12, 0.085, 0.06, 0.042]
    for k, w in enumerate(harm_weights, start=1):
        fk = f_inst * k
        if np.min(fk) > 10500.0:
            break
        fg = formant_gain(fk)
        # Upper harmonics bloom slightly more during middle of bow stroke
        dyn = 1.0 if k <= 2 else (0.72 + 0.28 * bow_swell)
        sig += (w * fg * dyn) * np.sin(k * phase + (0.21 * k))

    # Bow envelope: organic silk-bow bite + expressive swell + natural tapered release
    att_s = min(0.065, dur_sec * 0.25)
    rel_s = min(0.15, dur_sec * 0.32)
    env = np.ones(n, dtype=np.float64)
    att_n = max(1, int(round(att_s * SR)))
    rel_n = max(1, int(round(rel_s * SR)))
    env[:att_n] = np.sin(np.linspace(0.0, math.pi * 0.5, att_n)) ** 1.15
    env[-rel_n:] *= np.sin(np.linspace(math.pi * 0.5, 0.0, rel_n)) ** 1.5
    env *= bow_swell

    # Subtle horsehair/rosin friction texture (slightly more audible on bow catch, soft in sustain)
    noise = rng.standard_normal(n)
    spec = np.fft.rfft(noise)
    nf = np.fft.rfftfreq(n, 1.0 / SR)
    bp = np.exp(-0.5 * ((nf - 2700.0) / 850.0) ** 2)
    rosin = np.fft.irfft(spec * bp, n=n)
    rosin /= (np.std(rosin) + 1e-9)
    rosin_env = 0.024 + 0.036 * np.exp(-t / 0.055)

    out = (sig + rosin_env * rosin) * env
    rms = np.sqrt(np.mean(out ** 2)) + 1e-9
    out = out * (0.26 / max(rms, 0.16))
    return out * vel


def synth_flute_note(
    freq: float,
    dur_sec: float,
    vel: float,
    rng: np.random.Generator,
    glide_from: float | None = None,
) -> np.ndarray:
    """Airy bamboo flute / xiao (竹笛/箫): pure harmonic core + embouchure breath."""
    n = int(round(dur_sec * SR))
    if n <= 0:
        return np.zeros(0, dtype=np.float64)
    t = np.arange(n, dtype=np.float64) / SR

    f_curve = np.full(n, freq, dtype=np.float64)
    if glide_from is not None and glide_from > 0:
        g_n = max(1, int(round(min(0.065, dur_sec * 0.3) * SR)))
        u = np.linspace(0.0, 1.0, g_n)
        f_curve[:g_n] = glide_from * ((freq / glide_from) ** (1.0 - (1.0 - u) ** 2.0))

    vib_env = np.clip((t - 0.18) / 0.25, 0.0, 1.0)
    f_inst = f_curve * (2.0 ** ((10.0 / 1200.0) * vib_env * np.sin(2.0 * math.pi * 4.7 * t)))
    phase = 2.0 * math.pi * np.cumsum(f_inst) / SR

    # Pure airy tone
    tone = 1.0 * np.sin(phase) + 0.26 * np.sin(2.0 * phase + 0.2) + 0.075 * np.sin(3.0 * phase)

    # Embouchure breath air around fundamental and upper breath band
    noise = rng.standard_normal(n)
    spec = np.fft.rfft(noise)
    nf = np.fft.rfftfreq(n, 1.0 / SR)
    bp = (
        0.7 * np.exp(-0.5 * ((nf - freq) / (0.28 * freq)) ** 2)
        + 0.45 * np.exp(-0.5 * ((nf - 2600.0) / 900.0) ** 2)
    )
    breath = np.fft.irfft(spec * bp, n=n)
    breath /= (np.std(breath) + 1e-9)

    att_n = max(1, int(round(min(0.11, dur_sec * 0.32) * SR)))
    rel_n = max(1, int(round(min(0.18, dur_sec * 0.38) * SR)))
    env = np.ones(n, dtype=np.float64)
    env[:att_n] = np.sin(np.linspace(0.0, math.pi * 0.5, att_n)) ** 1.4
    env[-rel_n:] *= np.sin(np.linspace(math.pi * 0.5, 0.0, rel_n)) ** 1.6

    # Slightly stronger breath puff right on onset
    puff = 1.0 + 0.85 * np.exp(-t / 0.065)
    sig = (tone + 0.075 * puff * breath) * env
    return sig * (0.34 * vel)


def synth_bass_note(freq: float, dur_sec: float, vel: float) -> np.ndarray:
    """Warm plucked-to-sustained low bass (大阮/Lo-Fi warm low floor)."""
    n = int(round(dur_sec * SR))
    t = np.arange(n, dtype=np.float64) / SR
    # Fundamental + audible 2nd harmonic for small speakers + warm soft 3rd
    tone = (
        1.00 * np.sin(2.0 * math.pi * freq * t)
        + 0.34 * np.sin(2.0 * math.pi * 2.0 * freq * t) * np.exp(-t / 1.4)
        + 0.11 * np.sin(2.0 * math.pi * 3.0 * freq * t) * np.exp(-t / 0.55)
    )
    att_n = max(1, int(round(0.018 * SR)))
    rel_n = max(1, int(round(min(0.18, dur_sec * 0.25) * SR)))
    env = np.exp(-t / max(dur_sec * 0.85, 0.6))
    env[:att_n] *= np.linspace(0.0, 1.0, att_n)
    env[-rel_n:] *= np.linspace(1.0, 0.0, rel_n)
    return tone * env * (0.48 * vel)


def synth_muyu(vel: float, pitch_scale: float = 1.0, rng: np.random.Generator | None = None) -> np.ndarray:
    """Warm hollow wooden muyu / woodblock pulse (木鱼)."""
    dur = 0.14
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    # Subtle downward pitch transient of struck wood cavity
    f1 = 540.0 * pitch_scale * (1.0 + 0.035 * np.exp(-t / 0.006))
    f2 = 1045.0 * pitch_scale * (1.0 + 0.045 * np.exp(-t / 0.005))
    p1 = 2.0 * math.pi * np.cumsum(f1) / SR
    p2 = 2.0 * math.pi * np.cumsum(f2) / SR
    wood = 0.78 * np.sin(p1) * np.exp(-t / 0.032) + 0.32 * np.sin(p2) * np.exp(-t / 0.016)
    if rng is not None:
        knock = rng.standard_normal(n) * np.exp(-t / 0.0025)
        knock = 0.25 * np.roll(knock, 1) + 0.5 * knock + 0.25 * np.roll(knock, -1)
        wood += 0.14 * knock
    att = int(0.0012 * SR)
    wood[:att] *= np.linspace(0.0, 1.0, att)
    return wood * (0.36 * vel)


def synth_chime(freq: float, vel: float) -> np.ndarray:
    """Delicate bronze pengling chime (碰铃) marking section breathing points."""
    dur = 2.2
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    sig = (
        0.72 * np.sin(2.0 * math.pi * freq * t) * np.exp(-t / 0.72)
        + 0.28 * np.sin(2.0 * math.pi * (freq * 2.006) * t) * np.exp(-t / 0.34)
        + 0.12 * np.sin(2.0 * math.pi * (freq * 2.756) * t) * np.exp(-t / 0.18)
    )
    att = int(0.004 * SR)
    sig[:att] *= np.linspace(0.0, 1.0, att)
    return sig * (0.20 * vel)


def build_warm_pad(chords: list[list[str]]) -> np.ndarray:
    """Build seamlessly periodic warm Lo-Fi electric/river pad synced to 48.000 s."""
    bus = np.zeros((LOOP_SAMPLES, 2), dtype=np.float64)
    bar_samples = int(round(BAR_SEC * SR))
    fade = int(round(0.32 * SR))  # 320 ms smooth overlap between chords

    for bar_idx, notes in enumerate(chords):
        dur_samples = bar_samples + fade
        t = np.arange(dur_samples, dtype=np.float64) / SR
        env = np.ones(dur_samples, dtype=np.float64)
        env[:fade] = np.sin(np.linspace(0.0, math.pi * 0.5, fade)) ** 2
        env[-fade:] *= np.sin(np.linspace(math.pi * 0.5, 0.0, fade)) ** 2

        bar_start = bar_idx * bar_samples - (fade // 2)
        # Global phase-aligned time for gentle shimmer so voices never click
        for v_idx, n_name in enumerate(notes):
            f = note_freq(n_name)
            # Subtle warm Rhodes-like harmonic blend (mostly fundamental + gentle 2nd)
            # Tiny stereo detuning for gentle enveloping warmth
            s_l = np.sin(2.0 * math.pi * (f * 0.9994) * t) + 0.16 * np.sin(2.0 * math.pi * 2.0 * f * t)
            s_r = np.sin(2.0 * math.pi * (f * 1.0006) * t + 0.35) + 0.16 * np.sin(2.0 * math.pi * 2.0 * f * t + 0.25)
            w = (0.14 if v_idx == 0 else 0.10) * env
            start = bar_start % LOOP_SAMPLES
            rem = dur_samples
            src = 0
            while rem > 0:
                chunk = min(rem, LOOP_SAMPLES - start)
                bus[start:start + chunk, 0] += s_l[src:src + chunk] * w[src:src + chunk]
                bus[start:start + chunk, 1] += s_r[src:src + chunk] * w[src:src + chunk]
                start = (start + chunk) % LOOP_SAMPLES
                src += chunk
                rem -= chunk

    # Phase-locked breathing LFO (exact integer cycles per 48.0 s -> zero loop seam!)
    t_loop = np.arange(LOOP_SAMPLES, dtype=np.float64) / SR
    lfo_l = 0.86 + 0.14 * np.sin(2.0 * math.pi * (2.0 / LOOP_SEC) * t_loop)
    lfo_r = 0.86 + 0.14 * np.sin(2.0 * math.pi * (2.0 / LOOP_SEC) * t_loop + 0.45)
    bus[:, 0] *= lfo_l
    bus[:, 1] *= lfo_r

    # Warm Lo-Fi low-pass (< 920 Hz) and gentle sub-cut (> 110 Hz) so bass stays clear
    bus = fft_eq_periodic(
        bus,
        lambda f: butterworth_mag(f, 920.0, order=2, highpass=False)
        * butterworth_mag(f, 115.0, order=2, highpass=True),
    )
    return bus


def build_river_air(rng: np.random.Generator) -> np.ndarray:
    """Whisper-quiet periodic river breeze texture (strictly loop-periodic via FFT)."""
    freqs = np.fft.rfftfreq(LOOP_SAMPLES, 1.0 / SR)
    # Pink-ish gentle river-air band (240 Hz - 950 Hz)
    band = np.exp(-0.5 * ((freqs - 460.0) / 260.0) ** 2) * butterworth_mag(freqs, 180.0, 2, highpass=True)
    band[0] = 0.0

    # Mostly correlated L/R with slight gentle air width for clean mono fold-down
    base_phase = rng.uniform(0.0, 2.0 * math.pi, size=len(freqs))
    diff_phase = rng.uniform(-0.45, 0.45, size=len(freqs))
    mag = band * rng.uniform(0.75, 1.25, size=len(freqs))

    air_l = np.fft.irfft(mag * np.exp(1j * base_phase), n=LOOP_SAMPLES)
    air_r = np.fft.irfft(mag * np.exp(1j * (base_phase + diff_phase)), n=LOOP_SAMPLES)

    air = np.column_stack((air_l, air_r))
    air /= (np.std(air) + 1e-9)

    # Gentle wave-swell modulation locked to 3 cycles per 48 s
    t = np.arange(LOOP_SAMPLES, dtype=np.float64) / SR
    swell = 0.72 + 0.28 * np.sin(2.0 * math.pi * (3.0 / LOOP_SEC) * t)
    air *= swell[:, None]
    # Keep whisper-quiet (~-37 dBFS RMS)
    return air * 0.013


def build_plate_reverb_ir(rng: np.random.Generator, rt60: float = 2.35) -> np.ndarray:
    """Build a lush, smooth stereo plate reverb IR with damped highs and high mono coherence."""
    ir_len = int(round(2.5 * SR))
    t = np.arange(ir_len, dtype=np.float64) / SR

    # Base exponential decay envelope
    tau = rt60 / 6.907755  # ln(1000)
    decay = np.exp(-t / tau)
    # Pre-delay 18 ms + smooth early bloom
    predelay = int(round(0.018 * SR))
    env = np.zeros(ir_len, dtype=np.float64)
    env[predelay:] = decay[:ir_len - predelay]
    fade_in = int(round(0.025 * SR))
    env[predelay:predelay + fade_in] *= np.linspace(0.0, 1.0, fade_in)

    # Shared core + decorrelated side noise (keeps mono fold-down lush without phase hollowing)
    mid_n = rng.standard_normal(ir_len)
    side_n = rng.standard_normal(ir_len)
    ir_l = (0.82 * mid_n + 0.42 * side_n) * env
    ir_r = (0.82 * mid_n - 0.42 * side_n) * env

    # Add crisp early wooden-pavilion reflections (20-85 ms)
    early_taps = [
        (0.021, 0.42, 0.35),
        (0.034, 0.28, 0.39),
        (0.049, 0.31, 0.24),
        (0.067, 0.21, 0.26),
        (0.083, 0.16, 0.14),
    ]
    for dt, gl, gr in early_taps:
        idx = int(round(dt * SR))
        ir_l[idx] += gl
        ir_r[idx] += gr

    # Warm plate frequency damping (low-pass tail < 3.6 kHz, high-pass > 140 Hz)
    ir = np.column_stack((ir_l, ir_r))
    freqs = np.fft.rfftfreq(ir_len, 1.0 / SR)
    resp = butterworth_mag(freqs, 3400.0, order=2, highpass=False) * butterworth_mag(freqs, 145.0, order=2, highpass=True)
    for ch in range(2):
        ir[:, ch] = np.fft.irfft(np.fft.rfft(ir[:, ch]) * resp, n=ir_len)

    # Also apply a slightly faster decay to upper band (> 1.6 kHz) for natural warm tail
    hi_resp = butterworth_mag(freqs, 1600.0, order=2, highpass=True)
    lo_resp = 1.0 - hi_resp
    fast_decay = np.exp(-t / (tau * 0.48))
    for ch in range(2):
        sp = np.fft.rfft(ir[:, ch])
        lo = np.fft.irfft(sp * lo_resp, n=ir_len)
        hi = np.fft.irfft(sp * hi_resp, n=ir_len) * fast_decay
        ir[:, ch] = lo + hi

    # Normalize IR energy cleanly
    energy = math.sqrt(np.sum(ir[:, 0] ** 2) + np.sum(ir[:, 1] ** 2)) + 1e-9
    ir /= energy
    return ir


def convolve_3cycle_middle(dry_1cycle: np.ndarray, ir: np.ndarray) -> np.ndarray:
    """Render 3 continuous cycles through stereo IR and slice the exact middle 48.000 s cycle."""
    n = dry_1cycle.shape[0]
    dry_3 = np.concatenate((dry_1cycle, dry_1cycle, dry_1cycle), axis=0)
    m = dry_3.shape[0]
    ir_len = ir.shape[0]
    fft_n = 1 << (m + ir_len - 1).bit_length()

    wet_3 = np.empty_like(dry_3)
    for ch in range(2):
        sp_sig = np.fft.rfft(dry_3[:, ch], n=fft_n)
        sp_ir = np.fft.rfft(ir[:, ch], n=fft_n)
        conv = np.fft.irfft(sp_sig * sp_ir, n=fft_n)
        wet_3[:, ch] = conv[:m]

    # Exact middle cycle [N : 2*N]: tails from Cycle 1 wrap seamlessly into Bar 1
    return wet_3[n:2 * n]


def stereo_delay_3cycle_middle(dry_1cycle: np.ndarray, delay_l_sec: float, delay_r_sec: float, fb: float = 0.28) -> np.ndarray:
    """Tempo-synced warm stereo echo rendered across 3 cycles, returning exact middle cycle."""
    n = dry_1cycle.shape[0]
    # Low-pass the delay send first for warm tape/water-echo character (< 2.1 kHz)
    warm_send = fft_eq_periodic(
        dry_1cycle,
        lambda f: butterworth_mag(f, 2100.0, 2, highpass=False) * butterworth_mag(f, 220.0, 2, highpass=True),
    )
    dl = int(round(delay_l_sec * SR))
    dr = int(round(delay_r_sec * SR))

    # Build a 4-tap decaying echo IR on L/R and convolve across 3 cycles
    ir_len = int(round(3.6 * SR))
    ir = np.zeros((ir_len, 2), dtype=np.float64)
    g = 1.0
    for tap in range(1, 6):
        g *= fb
        # Gentle ping-pong cross-tap
        il = tap * dl
        ir_idx = tap * dr
        if il < ir_len:
            ir[il, 0] += g
        if ir_idx < ir_len:
            ir[ir_idx, 1] += g * 0.92
    return convolve_3cycle_middle(warm_send, ir)


def dbfs(val: float) -> float:
    return 20.0 * math.log10(max(val, 1e-12))


def measure_bus(name: str, buf: np.ndarray) -> dict:
    peak = float(np.max(np.abs(buf)))
    rms_l = float(np.sqrt(np.mean(buf[:, 0] ** 2)))
    rms_r = float(np.sqrt(np.mean(buf[:, 1] ** 2)))
    rms = math.sqrt(0.5 * (rms_l ** 2 + rms_r ** 2))
    return {
        "name": name,
        "peak_dbfs": round(dbfs(peak), 2),
        "rms_dbfs": round(dbfs(rms), 2),
    }


def compose_score() -> dict:
    """Original 16-bar score for《鹅潭夜泊》(D major pentatonic, 4/4, 80 BPM)."""
    # 16 bars of warm pentatonic / suspended Cantonese evening chords
    chords = [
        # Section A (Bars 1-4): 潭水初静
        ["D3", "A3", "E4", "F#4"],   # Bar 1: Dmaj9
        ["B2", "F#3", "A3", "D4"],   # Bar 2: Bm7
        ["G2", "D3", "E3", "B3"],    # Bar 3: G6
        ["A2", "E3", "B3", "D4"],    # Bar 4: A6sus4
        # Section A' (Bars 5-8): 骑楼灯影
        ["D3", "A3", "E4", "F#4"],   # Bar 5: Dmaj9
        ["F#2", "C#3", "E3", "A3"],  # Bar 6: F#m7
        ["G2", "D3", "A3", "B3"],    # Bar 7: Gmaj9
        ["A2", "E3", "B3", "E4"],    # Bar 8: Aadd9
        # Section B (Bars 9-12): 叠月泛舟
        ["B2", "F#3", "A3", "D4"],   # Bar 9: Bm9
        ["G2", "D3", "F#3", "B3"],   # Bar 10: Gmaj7
        ["E2", "B2", "D3", "F#3"],   # Bar 11: Em9
        ["A2", "E3", "G3", "D4"],    # Bar 12: A7sus4
        # Section A'' (Bars 13-16): 鹅潭夜泊 -> seamless lead into Bar 1
        ["D3", "A3", "E4", "F#4"],   # Bar 13: Dmaj9
        ["B2", "F#3", "A3", "D4"],   # Bar 14: Bm7
        ["G2", "D3", "A3", "B3"],    # Bar 15: Gadd9
        ["A2", "E3", "B3", "D4"],    # Bar 16: A6sus4
    ]

    # Bass line: (start_beat, dur_beats, note, vel)
    bass_roots = [
        ("D2", "A2"), ("B1", "F#2"), ("G1", "D2"), ("A1", "E2"),
        ("D2", "A2"), ("F#2", "C#2"), ("G1", "D2"), ("A1", "E2"),
        ("B1", "F#2"), ("G1", "D2"), ("E2", "B1"), ("A1", "E2"),
        ("D2", "A2"), ("B1", "F#2"), ("G1", "D2"), ("A1", "E2"),
    ]
    bass_notes = []
    for bar_i, (r1, r5) in enumerate(bass_roots):
        b = bar_i * 4.0
        bass_notes.append((b + 0.0, 2.4, r1, 0.88))
        bass_notes.append((b + 2.5, 1.4, r5, 0.62))

    # Gaohu expressive bowed melody: (start_beat, dur_beats, note, vel, glide_from)
    gaohu_notes = [
        # Section A (Bars 1-4)
        (0.0,  1.0,  "F#5", 0.82, "E5"),
        (1.0,  0.5,  "E5",  0.74, None),
        (1.5,  0.5,  "D5",  0.72, None),
        (2.0,  1.35, "A4",  0.78, "B4"),
        (3.5,  0.5,  "B4",  0.70, None),

        (4.0,  1.5,  "D5",  0.84, "B4"),
        (5.5,  0.5,  "E5",  0.76, None),
        (6.0,  1.0,  "F#5", 0.85, "E5"),
        (7.0,  0.5,  "E5",  0.74, None),
        (7.5,  0.5,  "D5",  0.72, None),

        (8.0,  1.0,  "B4",  0.80, "A4"),
        (9.0,  0.75, "D5",  0.80, None),
        (9.75, 0.25, "E5",  0.70, None),
        (10.0, 1.0,  "D5",  0.78, "E5"),
        (11.0, 0.95, "B4",  0.72, None),

        (12.0, 2.1,  "A4",  0.75, "B4"),  # Rest beats 14.1-16.0

        # Section A' (Bars 5-8)
        (16.0, 0.5,  "A4",  0.74, None),
        (16.5, 0.5,  "B4",  0.78, None),
        (17.0, 1.0,  "D5",  0.84, "B4"),
        (18.0, 1.0,  "F#5", 0.88, "E5"),
        (19.0, 0.5,  "A5",  0.82, "F#5"),
        (19.5, 0.5,  "F#5", 0.78, None),

        (20.0, 1.5,  "E5",  0.84, "F#5"),
        (21.5, 0.5,  "F#5", 0.78, None),
        (22.0, 0.75, "E5",  0.76, None),
        (22.75, 0.25, "D5", 0.68, None),
        (23.0, 0.5,  "C#5", 0.68, None),  # Subtle warm passing tone
        (23.5, 0.5,  "B4",  0.72, None),

        (24.0, 1.0,  "D5",  0.82, "B4"),
        (25.0, 0.5,  "B4",  0.74, None),
        (25.5, 0.5,  "A4",  0.72, None),
        (26.0, 1.0,  "B4",  0.78, "A4"),
        (27.0, 1.0,  "D5",  0.80, None),

        (28.0, 2.2,  "E5",  0.78, "D5"),  # Rest beats 30.2-32.0 (flute answers)

        # Section B (Bars 9-12): Flute leads bars 9-10, gaohu responds warmly bars 10.75-12
        (39.0, 0.5,  "B4",  0.72, None),
        (39.5, 0.5,  "D5",  0.76, None),

        (40.0, 1.0,  "E5",  0.84, "D5"),
        (41.0, 0.5,  "F#5", 0.80, None),
        (41.5, 0.5,  "G5",  0.75, "F#5"),  # Subtle Cantonese passing inflection
        (42.0, 1.0,  "F#5", 0.82, "G5"),
        (43.0, 0.5,  "E5",  0.74, None),
        (43.5, 0.5,  "D5",  0.72, None),

        (44.0, 1.0,  "B4",  0.78, "D5"),
        (45.0, 1.6,  "A4",  0.72, None),  # Rest beats 46.6-48.0 (flute leads back)

        # Section A'' (Bars 13-16): Serene reprise & river mooring
        (48.0, 1.0,  "F#5", 0.84, "E5"),
        (49.0, 1.0,  "A5",  0.86, "F#5"),
        (50.0, 0.5,  "F#5", 0.78, None),
        (50.5, 0.5,  "E5",  0.74, None),
        (51.0, 1.0,  "D5",  0.80, None),

        (52.0, 1.0,  "B4",  0.78, "A4"),
        (53.0, 1.0,  "D5",  0.82, "B4"),
        (54.0, 1.0,  "E5",  0.80, "D5"),
        (55.0, 0.5,  "D5",  0.74, None),
        (55.5, 0.5,  "B4",  0.70, None),

        (56.0, 1.0,  "A4",  0.76, None),
        (57.0, 1.0,  "B4",  0.80, "A4"),
        (58.0, 1.5,  "D5",  0.82, "B4"),
        (59.5, 0.5,  "E5",  0.72, None),

        (60.0, 1.8,  "D5",  0.74, "E5"),  # Rest beats 61.8-64.0 for seamless pickup into Bar 1
    ]

    # Bamboo Flute / Xiao airy echoes & Section B lead: (start_beat, dur_beats, note, vel, glide_from)
    flute_notes = [
        # Soft breath echo at end of Section A (Bar 4)
        (14.5, 0.75, "D5",  0.55, None),
        (15.25, 0.75, "E5", 0.52, "D5"),

        # Echo at end of Section A' (Bar 8)
        (30.0, 0.75, "A5",  0.62, "F#5"),
        (30.75, 0.5, "F#5", 0.58, None),
        (31.25, 0.75, "E5", 0.56, None),

        # Section B lead (Bars 9-10: 叠月泛舟)
        (32.0, 1.5,  "F#5", 0.80, "E5"),
        (33.5, 0.5,  "A5",  0.76, None),
        (34.0, 1.0,  "B5",  0.78, "A5"),
        (35.0, 0.5,  "A5",  0.72, None),
        (35.5, 0.5,  "F#5", 0.70, None),

        (36.0, 0.5,  "G5",  0.68, None),
        (36.5, 0.5,  "F#5", 0.72, None),
        (37.0, 1.0,  "E5",  0.74, None),
        (38.0, 1.4,  "D5",  0.68, "E5"),

        # Tender bridge back into Section A'' (Bar 12)
        (46.5, 0.75, "D5",  0.62, "B4"),
        (47.25, 0.75, "E5", 0.65, None),

        # Soft harmony halo in Bar 15-16
        (58.0, 1.8,  "F#5", 0.54, "E5"),
        (61.5, 1.5,  "A4",  0.48, "B4"),
    ]

    # Yangqin flowing water-ripple arpeggios: 8th-note Lingnan patterns with tasteful rests
    yangqin_patterns = [
        # Bar 1 Dmaj9
        [(0.0, "D4", 0.62), (0.5, "A4", 0.55), (1.0, "D5", 0.60), (1.5, "E5", 0.52),
         (2.0, "F#5", 0.56), (2.5, "E5", 0.48), (3.0, "D5", 0.52), (3.5, "A4", 0.46)],
        # Bar 2 Bm7
        [(0.0, "B3", 0.60), (0.5, "F#4", 0.52), (1.0, "B4", 0.56), (1.5, "D5", 0.52),
         (2.0, "E5", 0.54), (2.5, "D5", 0.48), (3.0, "B4", 0.50), (3.5, "F#4", 0.45)],
        # Bar 3 G6
        [(0.0, "G3", 0.60), (0.5, "D4", 0.52), (1.0, "G4", 0.50), (1.5, "B4", 0.56),
         (2.0, "D5", 0.55), (2.5, "B4", 0.48), (3.0, "A4", 0.50), (3.5, "E4", 0.44)],
        # Bar 4 A6sus4 (sparkling ripple during gaohu breath)
        [(0.0, "A3", 0.58), (0.5, "E4", 0.52), (1.0, "A4", 0.54), (1.5, "B4", 0.52),
         (2.0, "E5", 0.62), (2.5, "D5", 0.58), (3.0, "B4", 0.55), (3.5, "A4", 0.52)],

        # Bar 5 Dmaj9
        [(0.0, "D4", 0.62), (0.5, "A4", 0.54), (1.0, "E5", 0.58), (1.5, "F#5", 0.56),
         (2.0, "A5", 0.52), (2.5, "F#5", 0.48), (3.0, "E5", 0.52), (3.5, "D5", 0.48)],
        # Bar 6 F#m7
        [(0.0, "F#3", 0.58), (0.5, "C#4", 0.50), (1.0, "A4", 0.56), (1.5, "B4", 0.52),
         (2.0, "C#5", 0.52), (2.5, "A4", 0.48), (3.0, "F#4", 0.50), (3.5, "E4", 0.45)],
        # Bar 7 Gmaj9
        [(0.0, "G3", 0.60), (0.5, "D4", 0.52), (1.0, "A4", 0.56), (1.5, "B4", 0.54),
         (2.0, "D5", 0.58), (2.5, "E5", 0.50), (3.0, "B4", 0.52), (3.5, "A4", 0.46)],
        # Bar 8 Aadd9 (delicate grace flourish)
        [(0.0, "A3", 0.58), (0.5, "E4", 0.52), (1.0, "B4", 0.56), (1.5, "E5", 0.55),
         (2.0, "F#5", 0.54), (2.5, "E5", 0.50), (3.0, "D5", 0.52), (3.5, "B4", 0.48)],

        # Bar 9 Bm9 (lighter spacious ripples under flute)
        [(0.0, "B3", 0.56), (0.5, "F#4", 0.50), (1.0, "D5", 0.54), (2.0, "E5", 0.52),
         (2.5, "D5", 0.46), (3.0, "B4", 0.50), (3.5, "A4", 0.46)],
        # Bar 10 Gmaj7
        [(0.0, "G3", 0.56), (0.5, "D4", 0.50), (1.0, "F#4", 0.52), (1.5, "B4", 0.54),
         (2.0, "D5", 0.54), (2.5, "B4", 0.48), (3.0, "A4", 0.48), (3.5, "F#4", 0.44)],
        # Bar 11 Em9
        [(0.0, "E3", 0.56), (0.5, "B3", 0.50), (1.0, "F#4", 0.54), (1.5, "A4", 0.52),
         (2.0, "B4", 0.56), (2.5, "D5", 0.50), (3.0, "B4", 0.50), (3.5, "A4", 0.46)],
        # Bar 12 A7sus4
        [(0.0, "A3", 0.56), (0.5, "E4", 0.52), (1.0, "G4", 0.48), (1.5, "A4", 0.52),
         (2.0, "D5", 0.56), (2.5, "B4", 0.50), (3.0, "A4", 0.52), (3.5, "E4", 0.46)],

        # Bar 13 Dmaj9 (luminous reprise)
        [(0.0, "D4", 0.62), (0.5, "A4", 0.54), (1.0, "D5", 0.58), (1.5, "F#5", 0.56),
         (2.0, "E5", 0.54), (2.5, "D5", 0.50), (3.0, "A4", 0.52), (3.5, "F#4", 0.46)],
        # Bar 14 Bm7
        [(0.0, "B3", 0.58), (0.5, "F#4", 0.52), (1.0, "A4", 0.54), (1.5, "D5", 0.54),
         (2.0, "F#5", 0.52), (2.5, "D5", 0.48), (3.0, "B4", 0.50), (3.5, "A4", 0.46)],
        # Bar 15 Gadd9
        [(0.0, "G3", 0.58), (0.5, "D4", 0.52), (1.0, "A4", 0.55), (1.5, "B4", 0.54),
         (2.0, "D5", 0.56), (2.5, "A4", 0.48), (3.0, "B4", 0.50), (3.5, "D5", 0.48)],
        # Bar 16 A6sus4 -> gentle ascending pentatonic ripple leading straight into Bar 1 F#5!
        [(0.0, "A3", 0.56), (0.5, "E4", 0.50), (1.0, "B4", 0.52), (1.5, "D5", 0.50),
         (2.5, "A4", 0.50), (3.0, "B4", 0.54), (3.5, "D5", 0.58), (3.75, "E5", 0.56)],
    ]
    yangqin_notes = []
    for bar_i, pat in enumerate(yangqin_patterns):
        b0 = bar_i * 4.0
        for off, note, vel in pat:
            yangqin_notes.append((b0 + off, 1.9, note, vel))

    # Pipa / Qinqin warm plucked counter-motifs (sparse, intimate off-beat punctuation)
    pipa_bars = [
        [(0.0, "D3", 0.72), (1.5, "A3", 0.58), (3.0, "F#4", 0.62)],
        [(0.0, "B3", 0.68), (2.0, "F#4", 0.56), (3.5, "A4", 0.52)],
        [(0.0, "G3", 0.70), (1.5, "B3", 0.58), (3.0, "D4", 0.60)],
        [(0.0, "A3", 0.68), (1.5, "E4", 0.58), (2.5, "D4", 0.54), (3.25, "B3", 0.50)],

        [(0.0, "D3", 0.72), (1.5, "F#4", 0.60), (3.0, "A4", 0.58)],
        [(0.0, "F#3", 0.68), (1.5, "A3", 0.58), (3.0, "E4", 0.56)],
        [(0.0, "G3", 0.70), (1.5, "D4", 0.60), (2.5, "B3", 0.54)],
        [(0.0, "A3", 0.68), (2.0, "E4", 0.60), (3.5, "A4", 0.54)],

        [(0.0, "B3", 0.68), (1.5, "F#4", 0.58), (3.0, "A4", 0.55)],
        [(0.0, "G3", 0.68), (2.0, "B3", 0.58), (3.0, "D4", 0.56)],
        [(0.0, "E3", 0.70), (1.5, "B3", 0.58), (3.0, "F#4", 0.56)],
        [(0.0, "A3", 0.68), (1.5, "D4", 0.56), (2.5, "E4", 0.54), (3.5, "A3", 0.52)],

        [(0.0, "D3", 0.72), (1.5, "A3", 0.60), (3.0, "D4", 0.60)],
        [(0.0, "B3", 0.68), (1.5, "F#4", 0.58), (3.0, "A4", 0.56)],
        [(0.0, "G3", 0.70), (1.5, "D4", 0.58), (3.0, "B3", 0.56)],
        [(0.0, "A3", 0.68), (1.5, "E4", 0.56), (3.0, "A3", 0.52)],
    ]
    pipa_notes = []
    for bar_i, pat in enumerate(pipa_bars):
        b0 = bar_i * 4.0
        for off, note, vel in pat:
            pipa_notes.append((b0 + off, 1.45, note, vel))

    return {
        "chords": chords,
        "bass": bass_notes,
        "gaohu": gaohu_notes,
        "flute": flute_notes,
        "yangqin": yangqin_notes,
        "pipa": pipa_notes,
    }


def render_loop() -> dict:
    rng = np.random.default_rng(20260418)  # Deterministic render
    score = compose_score()

    bus_gaohu = np.zeros((LOOP_SAMPLES, 2), dtype=np.float64)
    bus_yangqin = np.zeros((LOOP_SAMPLES, 2), dtype=np.float64)
    bus_pipa = np.zeros((LOOP_SAMPLES, 2), dtype=np.float64)
    bus_flute = np.zeros((LOOP_SAMPLES, 2), dtype=np.float64)
    bus_rhythm = np.zeros((LOOP_SAMPLES, 2), dtype=np.float64)  # Bass + Muyu + Chime

    # 1. Gaohu (center-slightly-right, +0.08)
    for start_b, dur_b, note, vel, glide_from in score["gaohu"]:
        f = note_freq(note)
        gf = note_freq(glide_from) if glide_from else None
        sig = synth_gaohu_note(f, dur_b * BEAT_SEC, vel, rng, glide_from=gf)
        add_mono_to_stereo(bus_gaohu, sig, int(round(start_b * BEAT_SEC * SR)), pan=0.08, gain=0.64)

    # 2. Yangqin (pitch-mapped stereo spread -0.34 to +0.34, sparkling foreground ripple)
    for start_b, dur_b, note, vel in score["yangqin"]:
        f = note_freq(note)
        # Subtle human micro-timing (±4 ms) except at beat 0.0 / 63.75 boundary
        jitter = 0.0 if start_b in (0.0, 63.75) else float(rng.uniform(-0.004, 0.004))
        sig = synth_yangqin_note(f, dur_b * BEAT_SEC, vel, rng)
        pan = max(-0.34, min(0.34, (math.log2(f / 440.0)) * 0.26))
        add_mono_to_stereo(bus_yangqin, sig, int(round((start_b * BEAT_SEC + jitter) * SR)), pan=pan, gain=0.78)

    # 3. Pipa / Qinqin (warm left pocket -0.30, rich plucked counter-voice)
    for start_b, dur_b, note, vel in score["pipa"]:
        f = note_freq(note)
        sig = synth_pipa_note(f, dur_b * BEAT_SEC, vel, rng)
        add_mono_to_stereo(bus_pipa, sig, int(round(start_b * BEAT_SEC * SR)), pan=-0.30, gain=0.82)

    # 4. Bamboo Flute / Xiao (airy right pocket +0.26)
    for start_b, dur_b, note, vel, glide_from in score["flute"]:
        f = note_freq(note)
        gf = note_freq(glide_from) if glide_from else None
        sig = synth_flute_note(f, dur_b * BEAT_SEC, vel, rng, glide_from=gf)
        add_mono_to_stereo(bus_flute, sig, int(round(start_b * BEAT_SEC * SR)), pan=0.26, gain=0.66)

    # 5. Warm Bass + Muyu Woodblock + Pengling Chime
    for start_b, dur_b, note, vel in score["bass"]:
        sig = synth_bass_note(note_freq(note), dur_b * BEAT_SEC, vel)
        add_mono_to_stereo(bus_rhythm, sig, int(round(start_b * BEAT_SEC * SR)), pan=0.0, gain=0.52)

    for bar_i in range(BARS):
        b0 = bar_i * 4.0
        # Soft Lo-Fi woodblock pulse on beats 2 and 4, with gentle syncopation on even bars
        m1 = synth_muyu(0.52, pitch_scale=1.0, rng=rng)
        m2 = synth_muyu(0.42, pitch_scale=1.14, rng=rng)
        add_mono_to_stereo(bus_rhythm, m1, int(round((b0 + 1.0) * BEAT_SEC * SR)), pan=-0.12, gain=0.62)
        add_mono_to_stereo(bus_rhythm, m2, int(round((b0 + 3.0) * BEAT_SEC * SR)), pan=-0.08, gain=0.58)
        if bar_i % 2 == 1:
            m3 = synth_muyu(0.28, pitch_scale=0.92, rng=rng)
            add_mono_to_stereo(bus_rhythm, m3, int(round((b0 + 3.5) * BEAT_SEC * SR)), pan=-0.15, gain=0.55)
        # Delicate pengling bronze chime at section downbeats (bars 1, 5, 9, 13)
        if bar_i in (0, 4, 8, 12):
            chime_f = note_freq("D6" if bar_i in (0, 12) else "A5")
            ch = synth_chime(chime_f, 0.52)
            add_mono_to_stereo(bus_rhythm, ch, int(round(b0 * BEAT_SEC * SR)), pan=0.18, gain=0.56)

    # 6. Warm Evening Pad + Subtle River Breeze (supportive backdrop, leaves air for 五架头)
    bus_pad = build_warm_pad(score["chords"]) * 0.36 + build_river_air(rng) * 0.85

    # Frequency carving per bus so every instrument has its own clean space
    bus_gaohu = fft_eq_periodic(
        bus_gaohu,
        lambda f: butterworth_mag(f, 240.0, 2, highpass=True) * butterworth_mag(f, 5200.0, 2, highpass=False),
    )
    bus_yangqin = fft_eq_periodic(
        bus_yangqin,
        lambda f: butterworth_mag(f, 220.0, 2, highpass=True) * butterworth_mag(f, 7500.0, 2, highpass=False),
    )
    bus_pipa = fft_eq_periodic(
        bus_pipa,
        lambda f: butterworth_mag(f, 150.0, 2, highpass=True) * butterworth_mag(f, 4200.0, 2, highpass=False),
    )
    bus_flute = fft_eq_periodic(
        bus_flute,
        lambda f: butterworth_mag(f, 320.0, 2, highpass=True) * butterworth_mag(f, 5400.0, 2, highpass=False),
    )
    bus_rhythm = fft_eq_periodic(
        bus_rhythm,
        lambda f: butterworth_mag(f, 36.0, 2, highpass=True) * butterworth_mag(f, 5200.0, 2, highpass=False),
    )

    # Measure individual sub-buses (verify >= 6 dB headroom on every bus)
    sub_buses = [
        ("gaohu", bus_gaohu),
        ("yangqin", bus_yangqin),
        ("pipa", bus_pipa),
        ("flute", bus_flute),
        ("rhythm_bass", bus_rhythm),
        ("pad_river", bus_pad),
    ]
    # Enforce >= 6.5 dB headroom on any sub-bus automatically just in case
    bus_stats = []
    for name, b in sub_buses:
        pk = float(np.max(np.abs(b)))
        max_allowed = 10.0 ** (-6.5 / 20.0)
        if pk > max_allowed:
            b *= max_allowed / pk
        bus_stats.append(measure_bus(name, b))

    # Build tempo-synced stereo delay & stereo plate reverb across 3 continuous cycles
    delay_send = 0.28 * bus_yangqin + 0.24 * bus_pipa + 0.26 * bus_flute + 0.14 * bus_gaohu
    wet_delay = stereo_delay_3cycle_middle(
        delay_send,
        delay_l_sec=BEAT_SEC * 0.75,   # dotted eighth (0.5625 s)
        delay_r_sec=BEAT_SEC * 1.00,   # quarter note (0.750 s)
        fb=0.30,
    )

    reverb_send = (
        0.48 * bus_gaohu
        + 0.42 * bus_yangqin
        + 0.34 * bus_pipa
        + 0.56 * bus_flute
        + 0.22 * bus_pad
        + 0.12 * bus_rhythm
        + 0.28 * wet_delay
    )
    ir = build_plate_reverb_ir(rng, rt60=2.35)
    wet_reverb = convolve_3cycle_middle(reverb_send, ir) * 0.42

    # Sum dry sub-buses + seamless wrapped wet returns
    master = (
        bus_gaohu
        + bus_yangqin
        + bus_pipa
        + bus_flute
        + bus_rhythm
        + bus_pad
        + wet_delay * 0.32
        + wet_reverb
    )

    # Master polish: DC/subsonic filter (< 30 Hz) + gentle warm Lo-Fi top sheen roll-off
    def master_eq(f: np.ndarray) -> np.ndarray:
        hp = butterworth_mag(f, 30.0, order=2, highpass=True)
        # Gentle -1.8 dB high-shelf warmth above 6 kHz
        shelf = 1.0 - 0.18 / (1.0 + (6200.0 / np.maximum(f, 1.0)) ** 2.5)
        return hp * shelf

    master = fft_eq_periodic(master, master_eq)
    master -= np.mean(master, axis=0, keepdims=True)

    # Transparent soft-knee peak shaping + normalize peak to -1.75 dBFS (~0.8175)
    # First normalize RMS comfortably, then apply gentle soft saturation only above 0.72
    pre_peak = float(np.max(np.abs(master))) + 1e-9
    master *= 0.86 / pre_peak
    # Soft-knee limiter above threshold 0.70 (preserves dynamics while preventing spikes)
    thr = 0.70
    mag = np.abs(master)
    over = np.maximum(0.0, mag - thr)
    shaped = np.where(mag > thr, thr + 0.14 * np.tanh(over / 0.14), mag)
    master = np.sign(master) * shaped

    # Final exact peak calibration to -1.70 dBFS (within -1.5 to -2.0 dBFS target)
    target_peak = 10.0 ** (-1.70 / 20.0)
    master *= target_peak / (float(np.max(np.abs(master))) + 1e-9)

    # Safety verification of loop seam discontinuity
    seam_jump = float(np.max(np.abs(master[0] - master[-1])))
    head_rms = float(np.sqrt(np.mean(master[:882] ** 2)))   # first 20 ms
    tail_rms = float(np.sqrt(np.mean(master[-882:] ** 2)))  # last 20 ms

    # Mono fold-down check
    mono = 0.5 * (master[:, 0] + master[:, 1])
    stereo_rms = float(np.sqrt(0.5 * (np.mean(master[:, 0] ** 2) + np.mean(master[:, 1] ** 2))))
    mono_rms = float(np.sqrt(np.mean(mono ** 2)))
    corr = float(np.corrcoef(master[:, 0], master[:, 1])[0, 1])

    # Write 16-bit PCM WAV (exact 2,116,800 frames = 48.000 s)
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(np.round(master * 32767.0), -32768, 32767).astype("<i2")
    with wave.open(str(WAV_PATH), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    # Encode clean 160 kbps CBR MP3 via ffmpeg / libmp3lame
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(WAV_PATH),
        "-c:a", "libmp3lame",
        "-b:a", "160k",
        "-ar", str(SR),
        "-id3v2_version", "3",
        "-metadata", "title=鹅潭夜泊",
        "-metadata", "artist=Baietan Pixel City",
        str(MP3_PATH),
    ]
    subprocess.run(cmd, check=True)

    # Verify MP3 header & decoded PCM length
    mp3_bytes = MP3_PATH.read_bytes()
    header_ok = len(mp3_bytes) > 4 and (
        mp3_bytes.startswith(b"ID3") or mp3_bytes[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")
    )
    dec_proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(MP3_PATH), "-f", "s16le", "-acodec", "pcm_s16le", "-"],
        capture_output=True,
        check=True,
    )
    dec_frames = len(dec_proc.stdout) // 4  # 2 ch * 2 bytes
    dec_samples = np.frombuffer(dec_proc.stdout, dtype="<i2").reshape(-1, 2).astype(np.float64) / 32768.0
    dec_peak = float(np.max(np.abs(dec_samples)))
    dec_rms = float(np.sqrt(np.mean(dec_samples ** 2)))

    # Measure integrated LUFS via ffmpeg ebur128 on MP3
    ebur = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(MP3_PATH), "-af", "ebur128", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
    )
    lufs_summary = [line.strip() for line in ebur.stderr.splitlines() if "I:" in line or "LRA:" in line][-4:]

    report = {
        "wav_path": str(WAV_PATH),
        "mp3_path": str(MP3_PATH),
        "sample_rate": SR,
        "wav_frames": LOOP_SAMPLES,
        "wav_duration_s": round(LOOP_SAMPLES / SR, 6),
        "wav_bytes": WAV_PATH.stat().st_size,
        "mp3_bytes": len(mp3_bytes),
        "mp3_header_ok": header_ok,
        "mp3_decoded_frames": dec_frames,
        "mp3_decoded_duration_s": round(dec_frames / SR, 6),
        "mp3_padding_frames": dec_frames - LOOP_SAMPLES,
        "mp3_peak_dbfs": round(dbfs(dec_peak), 2),
        "mp3_rms_dbfs": round(dbfs(dec_rms), 2),
        "master_wav_peak_dbfs": round(dbfs(float(np.max(np.abs(master)))), 2),
        "master_wav_rms_dbfs": round(dbfs(stereo_rms), 2),
        "mono_rms_dbfs": round(dbfs(mono_rms), 2),
        "mono_loss_db": round(dbfs(mono_rms) - dbfs(stereo_rms), 2),
        "stereo_correlation": round(corr, 4),
        "seam_jump_dbfs": round(dbfs(seam_jump), 2),
        "head_20ms_rms_dbfs": round(dbfs(head_rms), 2),
        "tail_20ms_rms_dbfs": round(dbfs(tail_rms), 2),
        "sub_buses": bus_stats,
        "ebur128": lufs_summary,
    }
    return report


if __name__ == "__main__":
    info = render_loop()
    print(json.dumps(info, ensure_ascii=False, indent=2))
