"""Neural Deep Net Sound Studio — DSP core.

Everything is numpy float arrays at 44.1 kHz. Mono signals are 1-D, stereo
signals are shape (n, 2). Nothing here needs a GPU or any sample library:
every sound is synthesized from scratch, so all output is original and
royalty-free.
"""
from __future__ import annotations

import re
import numpy as np
from scipy import signal as sps

SR = 44100
rng_default = np.random.default_rng(7)

# --------------------------------------------------------------------------
# Notes, scales, chords
# --------------------------------------------------------------------------
NOTE_INDEX = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

SCALES = {
    "major": [0, 2, 4, 5, 7, 9, 11],
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "dorian": [0, 2, 3, 5, 7, 9, 10],
    "phrygian": [0, 1, 3, 5, 7, 8, 10],
    "lydian": [0, 2, 4, 6, 7, 9, 11],
    "mixolydian": [0, 2, 4, 5, 7, 9, 10],
    "harmonic_minor": [0, 2, 3, 5, 7, 8, 11],
    "pentatonic_minor": [0, 3, 5, 7, 10],
    "pentatonic_major": [0, 2, 4, 7, 9],
    "blues": [0, 3, 5, 6, 7, 10],
    "hirajoshi": [0, 2, 3, 7, 8],          # cyberpunk / Neo-Tokyo colour
    "whole_tone": [0, 2, 4, 6, 8, 10],     # space / dream colour
}

CHORD_QUALITIES = {
    "": [0, 4, 7], "maj": [0, 4, 7], "m": [0, 3, 7], "min": [0, 3, 7],
    "7": [0, 4, 7, 10], "maj7": [0, 4, 7, 11], "m7": [0, 3, 7, 10],
    "m9": [0, 3, 7, 10, 14], "maj9": [0, 4, 7, 11, 14], "9": [0, 4, 7, 10, 14],
    "m11": [0, 3, 7, 10, 14, 17], "add9": [0, 4, 7, 14], "madd9": [0, 3, 7, 14],
    "sus2": [0, 2, 7], "sus4": [0, 5, 7], "dim": [0, 3, 6], "dim7": [0, 3, 6, 9],
    "m7b5": [0, 3, 6, 10], "aug": [0, 4, 8], "6": [0, 4, 7, 9], "m6": [0, 3, 7, 9],
    "5": [0, 7, 12], "13": [0, 4, 7, 10, 14, 21], "7b9": [0, 4, 7, 10, 13], "7#9": [0, 4, 7, 10, 15],
    "maj13": [0, 4, 7, 11, 14, 21], "m6/9": [0, 3, 7, 9, 14], "7sus4": [0, 5, 7, 10], "m13": [0, 3, 7, 10, 14, 21],
}


def note_to_midi(note) -> int:
    """'C4' -> 60, 'F#3' -> 54, 'Eb5' -> 75. Ints pass through."""
    if isinstance(note, (int, np.integer)):
        return int(note)
    m = re.fullmatch(r"([A-Ga-g])([#b]*)(-?\d+)", str(note).strip())
    if not m:
        raise ValueError(f"Bad note name: {note!r}")
    base = NOTE_INDEX[m.group(1).upper()]
    acc = m.group(2).count("#") - m.group(2).count("b")
    return 12 * (int(m.group(3)) + 1) + base + acc


def midi_to_hz(m) -> float:
    return 440.0 * 2.0 ** ((np.asarray(m, dtype=float) - 69) / 12)


def parse_chord(name: str, octave: int = 4):
    """'Am7' -> list of midi notes (root in given octave). Supports slash bass 'C/E'."""
    name = name.strip()
    bass = None
    if "/" in name:
        name, bass = name.split("/", 1)
    m = re.fullmatch(r"([A-Ga-g])([#b]?)(.*)", name)
    if not m:
        raise ValueError(f"Bad chord: {name!r}")
    root = NOTE_INDEX[m.group(1).upper()] + (1 if m.group(2) == "#" else -1 if m.group(2) == "b" else 0)
    qual = m.group(3)
    if qual not in CHORD_QUALITIES:
        raise ValueError(f"Unknown chord quality {qual!r} in {name!r}. Known: {sorted(CHORD_QUALITIES)}")
    rootm = 12 * (octave + 1) + root
    notes = [rootm + i for i in CHORD_QUALITIES[qual]]
    if bass:
        b = NOTE_INDEX[bass[0].upper()] + (1 if bass[1:2] == "#" else -1 if bass[1:2] == "b" else 0)
        notes = [12 * octave + b] + notes
    return notes


def scale_notes(key: str, scale: str, low: int = 48, high: int = 84):
    root = note_to_midi(key + "0") % 12 if not key[-1].isdigit() else note_to_midi(key) % 12
    steps = SCALES[scale]
    return [m for m in range(low, high + 1) if (m - root) % 12 in steps]


# --------------------------------------------------------------------------
# Time / envelopes
# --------------------------------------------------------------------------
def n_samples(seconds: float) -> int:
    return max(1, int(round(seconds * SR)))


def tvec(seconds: float):
    return np.arange(n_samples(seconds)) / SR


def adsr(n: int, a=0.005, d=0.1, s=0.7, r=0.2, gate=None):
    """ADSR envelope of n samples. gate = seconds the key is held (default n - r)."""
    a_n, d_n, r_n = n_samples(a), n_samples(d), n_samples(r)
    g_n = n - r_n if gate is None else min(n, n_samples(gate))
    env = np.zeros(n)
    seg = np.concatenate([
        np.linspace(0, 1, a_n, endpoint=False),
        1 - (1 - s) * (1 - np.exp(-5 * np.arange(d_n) / d_n)),
    ])
    held = np.full(max(0, g_n - len(seg)), s)
    on = np.concatenate([seg, held])[:g_n]
    env[: len(on)] = on
    last = on[-1] if len(on) else 0.0
    rel_len = n - len(on)
    if rel_len > 0:
        env[len(on):] = last * np.exp(-6 * np.arange(rel_len) / max(1, r_n))
    return env


def exp_decay(n: int, seconds: float):
    return np.exp(-np.arange(n) / (seconds * SR) * 6.9)  # -60 dB at `seconds`


def fade(x, fin=0.002, fout=0.01):
    x = x.copy()
    a, b = min(len(x), n_samples(fin)), min(len(x), n_samples(fout))
    if a:
        x[:a] *= np.linspace(0, 1, a)[:, None] if x.ndim == 2 else np.linspace(0, 1, a)
    if b:
        x[-b:] *= np.linspace(1, 0, b)[:, None] if x.ndim == 2 else np.linspace(1, 0, b)
    return x


# --------------------------------------------------------------------------
# Oscillators (band-limited with polyBLEP)
# --------------------------------------------------------------------------
def _phase(freq, n):
    f = np.broadcast_to(np.asarray(freq, dtype=float), (n,))
    dt = f / SR
    ph = np.cumsum(dt) % 1.0
    return ph, np.clip(dt, 1e-9, 0.5)


def _polyblep(p, dt):
    out = np.zeros_like(p)
    m = p < dt
    x = p[m] / dt[m]
    out[m] = x + x - x * x - 1
    m2 = p > 1 - dt
    x = (p[m2] - 1) / dt[m2]
    out[m2] = x * x + x + x + 1
    return out


def sine(freq, n, phase0=0.0):
    f = np.broadcast_to(np.asarray(freq, dtype=float), (n,))
    return np.sin(2 * np.pi * (np.cumsum(f) / SR + phase0))


def saw(freq, n):
    p, dt = _phase(freq, n)
    return 2 * p - 1 - _polyblep(p, dt)


def square(freq, n, pw=0.5):
    p, dt = _phase(freq, n)
    pw = np.broadcast_to(np.asarray(pw, dtype=float), (n,))
    s = np.where(p < pw, 1.0, -1.0)
    s += _polyblep(p, dt)
    s -= _polyblep((p - pw) % 1.0, dt)
    return s


def triangle(freq, n):
    p, _ = _phase(freq, n)
    return 1 - 4 * np.abs(p - 0.5)


def supersaw(freq, n, voices=7, detune=0.18, rng=None):
    rng = rng or rng_default
    out = np.zeros(n)
    spread = np.linspace(-1, 1, voices)
    for s in spread:
        cents = s * detune * 100
        p0 = rng.random()
        f = np.broadcast_to(np.asarray(freq, float), (n,)) * 2 ** (cents / 1200)
        ph = (np.cumsum(f / SR) + p0) % 1.0
        out += 2 * ph - 1 - _polyblep(ph, np.clip(f / SR, 1e-9, 0.5))
    return out / np.sqrt(voices)


def noise(n, rng=None, color="white"):
    rng = rng or rng_default
    w = rng.standard_normal(n)
    if color == "pink":
        b, a = [0.049922035, -0.095993537, 0.050612699, -0.004408786], [1, -2.494956002, 2.017265875, -0.522189400]
        w = sps.lfilter(b, a, w) * 6
    elif color == "brown":
        w = sps.lfilter([1], [1, -0.995], w) * 0.08
    return w


# --------------------------------------------------------------------------
# Filters
# --------------------------------------------------------------------------
def _biquad(kind, f0, q):
    f0 = float(np.clip(f0, 10, SR * 0.45))
    w0 = 2 * np.pi * f0 / SR
    alpha = np.sin(w0) / (2 * q)
    c = np.cos(w0)
    if kind == "lp":
        b = [(1 - c) / 2, 1 - c, (1 - c) / 2]
    elif kind == "hp":
        b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]
    elif kind == "bp":
        b = [alpha, 0, -alpha]
    else:
        raise ValueError(kind)
    a = [1 + alpha, -2 * c, 1 - alpha]
    return np.array(b) / a[0], np.array(a) / a[0]


def filt(x, kind="lp", cutoff=1000.0, q=0.707, block=128):
    """Resonant biquad. `cutoff` may be a scalar or a per-sample array (sweeps)."""
    x = np.asarray(x, dtype=float)
    if x.ndim == 2:
        return np.stack([filt(x[:, c], kind, cutoff, q, block) for c in range(2)], axis=1)
    if np.isscalar(cutoff):
        b, a = _biquad(kind, cutoff, q)
        return sps.lfilter(b, a, x)
    cutoff = np.broadcast_to(cutoff, x.shape)
    out = np.empty_like(x)
    zi = np.zeros(2)
    for i in range(0, len(x), block):
        b, a = _biquad(kind, cutoff[i], q)
        out[i:i + block], zi = sps.lfilter(b, a, x[i:i + block], zi=zi)
    return out


def eq_shelf_cut(x, low_cut=30.0, high_cut=None):
    y = filt(x, "hp", low_cut, 0.707)
    if high_cut:
        y = filt(y, "lp", high_cut, 0.707)
    return y


# --------------------------------------------------------------------------
# Effects
# --------------------------------------------------------------------------
def to_stereo(x, pan=0.0):
    """Equal-power pan, pan in [-1, 1]."""
    if x.ndim == 2:
        return x
    ang = (pan + 1) * np.pi / 4
    return np.stack([x * np.cos(ang), x * np.sin(ang)], axis=1)


def drive(x, amount=2.0):
    return np.tanh(x * amount) / np.tanh(amount)


def bitcrush(x, bits=8, downsample=4):
    q = 2 ** (bits - 1)
    y = np.round(x * q) / q
    if downsample > 1:
        idx = (np.arange(len(y)) // downsample) * downsample
        y = y[idx]
    return y


def make_ir(seconds=2.5, damp=6000.0, predelay=0.02, rng=None, shimmer=False):
    rng = rng or np.random.default_rng(11)
    n = n_samples(seconds)
    t = np.arange(n) / SR
    env = np.exp(-t / seconds * 6.9)
    ir = rng.standard_normal((n, 2)) * env[:, None]
    ir = filt(ir, "lp", np.linspace(damp, damp * 0.25, n), 0.5, block=1024)
    if shimmer:  # octave-up sparkle in the tail (space pads)
        sh = sine(1760, n) * rng.standard_normal(n) * env * 0.05
        ir += filt(sh, "hp", 3000)[:, None]
    pd = n_samples(predelay)
    ir = np.vstack([np.zeros((pd, 2)), ir])
    return ir / np.sqrt(np.sum(ir ** 2) / 2)


def reverb(x, mix=0.25, seconds=2.5, damp=6000.0, predelay=0.02, shimmer=False, wet_only=False):
    st = to_stereo(x)
    ir = make_ir(seconds, damp, predelay, shimmer=shimmer)
    wet = np.stack([sps.fftconvolve(st[:, c], ir[:, c])[: len(st)] for c in range(2)], axis=1)
    if wet_only:
        return wet * mix
    return st * (1 - mix * 0.5) + wet * mix


def delay(x, time=0.375, feedback=0.4, mix=0.3, pingpong=True, tone=5000.0, taps=8):
    st = to_stereo(x)
    n = len(st)
    d = n_samples(time)
    wet = np.zeros_like(st)
    echo = st.copy()
    for k in range(1, taps + 1):
        echo = filt(echo, "lp", tone, 0.6) * feedback
        if k * d >= n:
            break
        shifted = np.zeros_like(st)
        shifted[k * d:] = echo[: n - k * d]
        if pingpong and k % 2:
            shifted = shifted[:, ::-1]
        wet += shifted
    return st + wet * mix / max(feedback, 1e-3) * feedback


def chorus(x, depth_ms=4.0, rate=0.6, mix=0.5):
    st = to_stereo(x)
    n = len(st)
    t = np.arange(n) / SR
    out = st.copy()
    for c, ph in enumerate([0, np.pi / 2]):
        dly = (depth_ms * (1 + np.sin(2 * np.pi * rate * t + ph)) / 2 + 8) / 1000 * SR
        idx = np.arange(n) - dly
        out[:, c] = st[:, c] * (1 - mix) + np.interp(idx, np.arange(n), st[:, c], left=0) * mix
    return out


def wow_flutter(x, wow=0.002, flutter=0.0004, rate=0.5):
    st = to_stereo(x)
    n = len(st)
    t = np.arange(n) / SR
    dly = (wow * (1 + np.sin(2 * np.pi * rate * t)) + flutter * (1 + np.sin(2 * np.pi * 7.3 * t))) * SR
    idx = np.arange(n) - dly
    return np.stack([np.interp(idx, np.arange(n), st[:, c], left=0) for c in range(2)], axis=1)


def vinyl_crackle(n, amount=0.3, rng=None):
    rng = rng or np.random.default_rng(3)
    pops = (rng.random(n) < 0.0004 * amount * 4) * rng.standard_normal(n) * 0.6
    pops = filt(pops, "hp", 1200)
    hiss = filt(rng.standard_normal(n) * 0.012 * amount, "bp", 4000, 0.4)
    rumble = filt(rng.standard_normal(n), "lp", 60) * 0.02 * amount
    mono = pops * amount + hiss + rumble
    return np.stack([mono, np.roll(mono, 37)], axis=1)


def sidechain(x, hits_sec, depth=0.6, release=0.18):
    """Duck x (stereo) on every time in hits_sec — the classic pumping pad."""
    n = len(x)
    env = np.ones(n)
    r = n_samples(release)
    curve = 1 - depth * np.exp(-np.arange(r) / (r / 4))
    for h in hits_sec:
        i = n_samples(h)
        if i >= n:
            continue
        seg = curve[: n - i]
        env[i:i + len(seg)] = np.minimum(env[i:i + len(seg)], seg)
    return x * env[:, None] if x.ndim == 2 else x * env


def gate_pattern(x, bpm, pattern="x.x.xx.x", steps_per_beat=4, smooth=0.004):
    """Trance-gate / stutter: multiply by a rhythmic on/off mask."""
    n = len(x)
    step = 60 / bpm / steps_per_beat
    t = np.arange(n) / SR
    idx = (t / step).astype(int) % len(pattern)
    mask = np.array([1.0 if c != "." else 0.0 for c in pattern])[idx]
    k = max(1, n_samples(smooth))
    mask = np.convolve(mask, np.ones(k) / k, mode="same")
    return x * mask[:, None] if x.ndim == 2 else x * mask


def soft_limit(x, ceiling_db=-1.0, drive_amt=1.2):
    peak = np.max(np.abs(x)) or 1.0
    y = x / peak
    y = np.tanh(y * drive_amt) / np.tanh(drive_amt)
    return y / (np.max(np.abs(y)) or 1.0) * 10 ** (ceiling_db / 20)


def place(buf, clip, start_sec, gain=1.0):
    """Mix a clip (mono or stereo) into a stereo buffer at start_sec, growing it if needed."""
    clip = to_stereo(clip) * gain
    i = n_samples(start_sec) if start_sec > 0 else 0
    end = i + len(clip)
    if end > len(buf):
        buf = np.vstack([buf, np.zeros((end - len(buf), 2))])
    buf[i:end] += clip
    return buf
