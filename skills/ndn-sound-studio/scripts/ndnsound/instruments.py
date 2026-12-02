"""Pitched instruments. Each takes (midi, held_seconds, vel) and returns a mono array
that includes its own release tail. Keep tails natural — the sequencer overlaps them.
"""
from __future__ import annotations

import numpy as np
from scipy import signal as sps
from .core import (SR, n_samples, midi_to_hz, adsr, exp_decay, sine, saw, square,
                   supersaw, noise, filt, drive, triangle)

_cache: dict = {}


def _cached(fn):
    def wrapper(midi, dur, vel=0.8, **kw):
        key = (fn.__name__, int(midi), round(float(dur), 3), round(float(vel), 2), tuple(sorted(kw.items())))
        if key not in _cache:
            _cache[key] = fn(midi, dur, vel, **kw)
        return _cache[key]
    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


# --------------------------------------------------------------------------
# Acoustic grand piano — physically-inspired additive model
# --------------------------------------------------------------------------
# Tuned by a classifier-guided search (AudioSet AST "Piano" score) over this physical
# model: darker hammer, long two-stage decay, real unison beating, heavy soundboard, a little room.
PIANO_PARAMS = {"sus": 2.1235, "tilt": 2.0154, "fc0": 2249.508, "fcv": 5466.5806, "B": 1.1538, "strike": 0.189, "comb_floor": 0.522, "prompt": 0.331, "ds": 0.1553, "t2m": 5.6346, "ar": 0.3348, "det": 1.7719, "atk": 0.0372, "atk_t": 0.0547, "att_ms": 2.7001, "knock": 0.6384, "thump": 0.8923, "body": 0.5845, "body_len": 0.258, "body_lp": 1341.8888, "room": 0.0404, "rel": 0.3809}
_ROOM_IR = None


@_cached
def piano(midi, dur, vel=0.8, bright=1.0, pedal=False):
    """Grand piano: inharmonic partials, 1-3 detuned strings per key with their own
    decays (beating, double decay), hammer-position comb, felt hammer low-pass,
    upper-partial attack sparkle, key knock and thump, a convolved wooden soundboard,
    a small room, and dampers. `bright` scales the hammer hardness, `pedal` lifts dampers."""
    global _ROOM_IR
    P = PIANO_PARAMS
    f0 = float(midi_to_hz(midi))
    rel = P["rel"] if not pedal else 1.6
    if midi >= 89:
        rel = 1.5  # top octave has no dampers
    base = float(np.clip(12 * 2 ** (-(midi - 36) / 20), 0.9, 16)) * P["sus"]
    total = min(dur, base) + rel + 0.05
    n = n_samples(total)
    t = np.arange(n) / SR
    B = 4e-5 * 2 ** ((midi - 48) / 14) * P["B"]
    strings = 3 if midi > 52 else 2 if midi > 33 else 1
    detunes = {1: [0.0], 2: [-0.25, 0.25], 3: [-0.45, 0.05, 0.4]}[strings]
    out = np.zeros(n)
    rng = np.random.default_rng(midi)
    tilt = P["tilt"] - 0.7 * vel * bright
    fc = P["fc0"] + P["fcv"] * vel * bright
    for k in range(1, int(min(60, SR * 0.4 / f0)) + 1):
        fk = f0 * k * np.sqrt(1 + B * k * k)
        if fk > SR * 0.42:
            break
        amp = (P["comb_floor"] + abs(np.sin(np.pi * k * P["strike"]))) / k ** tilt
        amp *= 1 / (1 + (fk / fc) ** 2)
        if amp < 1e-5:
            continue
        t1 = base * P["prompt"] / (1 + P["ds"] * (k - 1) * (1 + fk / 4000))
        t2 = t1 * P["t2m"]
        part = np.zeros(n)
        for j, c in enumerate(detunes):
            env = (1 - P["ar"]) * np.exp(-t / (t1 * (1 + 0.15 * j)) * 6.9) + P["ar"] * np.exp(-t / t2 * 6.9)
            part += np.sin(2 * np.pi * fk * 2 ** (c * P["det"] / 1200) * t + rng.random() * 6.28) * env
        if fk > 1200:
            part += np.sin(2 * np.pi * fk * t) * np.exp(-t / P["atk_t"]) * P["atk"] * len(detunes)
        out += part * amp / len(detunes)
    g = n_samples(min(dur, total))
    if g < n:
        out[g:] *= np.exp(-np.arange(n - g) / (rel * SR) * 6.9)
    a = n_samples(P["att_ms"] / 1000 * (1.5 - vel))
    out[:a] *= np.linspace(0, 1, a) ** 0.7
    hn = n_samples(0.08)
    knock = filt(noise(hn, rng), "bp", 900 + 1800 * vel, 0.8) * exp_decay(hn, 0.035) * 0.35 * vel * P["knock"]
    thump = filt(noise(hn, rng), "lp", 160) * exp_decay(hn, 0.06) * 0.5 * vel * P["thump"]
    out[:hn] += knock + thump
    bn = n_samples(P["body_len"])
    body = filt(filt(noise(bn, np.random.default_rng(99)), "lp", P["body_lp"]), "hp", 80) * exp_decay(bn, P["body_len"])
    body /= np.sqrt(np.sum(body ** 2))
    out = out * (1 - P["body"]) + sps.fftconvolve(out, body)[:n] * P["body"] * 1.5
    if P["room"] > 0:
        if _ROOM_IR is None:
            from .core import make_ir
            _ROOM_IR = make_ir(1.6, 5000, 0.02)[:, 0]
        out = out * (1 - P["room"] * 0.5) + sps.fftconvolve(out, _ROOM_IR)[:n] * P["room"]
    peak = np.max(np.abs(out)) or 1.0
    return out / peak * (0.35 + 0.65 * vel) * 0.55


# --------------------------------------------------------------------------
# Keys
# --------------------------------------------------------------------------
@_cached
def epiano(midi, dur, vel=0.8, tremolo=0.0):
    """Tine electric piano (FM). Velocity drives the bark."""
    f0 = float(midi_to_hz(midi))
    total = min(dur, 4.0) + 0.35
    n = n_samples(total)
    t = np.arange(n) / SR
    idx = (0.25 + 1.3 * vel ** 1.5) * np.exp(-t * 5.0) + 0.12
    mod = np.sin(2 * np.pi * f0 * t) * idx
    body = np.sin(2 * np.pi * f0 * t + mod)
    body = drive(body * (1 + vel), 1.2 + vel)                  # tine-pickup bark
    tine = np.sin(2 * np.pi * f0 * 7.0 * t) * np.exp(-t * 90) * 0.06 * vel
    hn = n_samples(0.02)
    tine[:hn] += filt(noise(hn), "bp", 2500, 1.0) * np.linspace(1, 0, hn) * 0.05 * vel
    env = adsr(n, 0.002, 1.8, 0.25, 0.3, gate=min(dur, total - 0.3)) * np.exp(-t * 0.35)
    out = (body + tine) * env
    if tremolo:
        out *= 1 - tremolo * (0.5 + 0.5 * np.sin(2 * np.pi * 4.5 * t))
    out = filt(out, "lp", 2500 + 3000 * vel, 0.6)
    return out * (0.3 + 0.7 * vel) * 0.45


@_cached
def bell(midi, dur, vel=0.8):
    """Glassy FM bell / music-box — space and cyberpunk sparkle."""
    f0 = float(midi_to_hz(midi))
    total = dur + 2.5
    n = n_samples(total)
    t = np.arange(n) / SR
    idx = 3.0 * np.exp(-t * 2.0) * vel
    out = np.sin(2 * np.pi * f0 * t + idx * np.sin(2 * np.pi * f0 * 3.5 * t))
    out += 0.3 * np.sin(2 * np.pi * f0 * 2.76 * t) * np.exp(-t * 3)
    return out * np.exp(-t * 1.6) * 0.3 * vel


# --------------------------------------------------------------------------
# Synths
# --------------------------------------------------------------------------
@_cached
def pad(midi, dur, vel=0.7, color="neon"):
    """Wide supersaw pad. color: neon (cyberpunk), space (dark, slow), warm (lofi)."""
    f0 = float(midi_to_hz(midi))
    rel = {"neon": 0.8, "space": 2.5, "warm": 1.0}[color]
    att = {"neon": 0.25, "space": 1.5, "warm": 0.4}[color]
    n = n_samples(dur + rel)
    t = np.arange(n) / SR
    rng = np.random.default_rng(midi + 100)
    osc = supersaw(f0, n, voices=7, detune={"neon": 0.22, "space": 0.12, "warm": 0.08}[color], rng=rng)
    osc += 0.5 * sine(f0 / 2, n)
    lfo = 0.5 + 0.5 * np.sin(2 * np.pi * (0.08 if color == "space" else 0.2) * t + rng.random() * 6)
    cut = {"neon": 1800 + 2200 * lfo, "space": 500 + 1400 * lfo, "warm": 900 + 600 * lfo}[color]
    out = filt(osc, "lp", cut, 1.1 if color == "neon" else 0.8, block=256)
    return out * adsr(n, att, 0.5, 0.85, rel, gate=dur) * 0.18 * (0.5 + 0.5 * vel)


@_cached
def pluck(midi, dur, vel=0.8, reso=4.0):
    """Snappy resonant saw pluck — the cyberpunk arpeggio sound."""
    f0 = float(midi_to_hz(midi))
    n = n_samples(min(dur, 0.6) + 0.25)
    t = np.arange(n) / SR
    osc = saw(f0, n) + 0.6 * square(f0 * 1.003, n, 0.3)
    cut = 300 + 7000 * vel * np.exp(-t * 18)
    out = filt(osc, "lp", cut, reso, block=64)
    return out * adsr(n, 0.001, 0.2, 0.3, 0.2, gate=min(dur, 0.6)) * 0.3


@_cached
def lead(midi, dur, vel=0.8, vibrato=0.25):
    """Neon lead: detuned saw + square, delayed vibrato, filter envelope."""
    f0 = float(midi_to_hz(midi))
    n = n_samples(dur + 0.25)
    t = np.arange(n) / SR
    vib = 1 + (vibrato * 0.01) * np.sin(2 * np.pi * 5.5 * t) * np.clip((t - 0.25) * 3, 0, 1)
    osc = saw(f0 * vib, n) + 0.7 * square(f0 * vib * 1.004, n, 0.4) + 0.4 * saw(f0 * vib / 2, n)
    cut = 900 + 5000 * vel * (0.35 + 0.65 * np.exp(-t * 4))
    out = filt(osc, "lp", cut, 2.0, block=64)
    return drive(out * adsr(n, 0.01, 0.3, 0.7, 0.2, gate=dur), 1.5) * 0.25


@_cached
def bass808(midi, dur, vel=0.9, distort=1.6):
    """Hip-hop / trap 808: sine with pitch dive, saturation, long tail."""
    f0 = float(midi_to_hz(midi))
    n = n_samples(min(dur + 0.15, 3.0))
    t = np.arange(n) / SR
    f = f0 * (1 + 1.6 * np.exp(-t * 45))
    out = sine(f, n)
    out = drive(out * (1 + distort), 1 + distort * 0.6)
    env = np.exp(-t / max(0.3, dur) * 2.2)
    rel = n_samples(0.05)
    env[-rel:] *= np.linspace(1, 0, rel)
    click = filt(noise(n_samples(0.006)), "lp", 4000) * 0.3
    out *= env
    out[:len(click)] += click
    return out * vel * 0.6


@_cached
def reese(midi, dur, vel=0.8):
    """Dark detuned reese bass — cyberpunk / drum-and-bass growl."""
    f0 = float(midi_to_hz(midi))
    n = n_samples(dur + 0.1)
    t = np.arange(n) / SR
    osc = saw(f0 * 0.994, n) + saw(f0 * 1.006, n) + 0.8 * sine(f0 / 2, n)
    out = filt(osc, "lp", 350 + 250 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.7 * t)), 1.4, block=128)
    return drive(out, 1.8) * adsr(n, 0.01, 0.2, 0.9, 0.1, gate=dur) * 0.35 * vel


@_cached
def sub(midi, dur, vel=0.8):
    """Clean sine sub bass."""
    f0 = float(midi_to_hz(midi))
    n = n_samples(dur + 0.08)
    return sine(f0, n) * adsr(n, 0.005, 0.1, 0.95, 0.08, gate=dur) * 0.5 * vel


@_cached
def brass(midi, dur, vel=0.9):
    """Horn stab — boom-bap sample-style brass hit."""
    f0 = float(midi_to_hz(midi))
    n = n_samples(dur + 0.2)
    t = np.arange(n) / SR
    scoop = 2 ** ((-40 * np.exp(-t * 25)) / 1200)              # players scoop into the note
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5.3 * t) * np.clip((t - 0.15) * 4, 0, 1)
    osc = sum(saw(f0 * scoop * vib * 2 ** (c / 1200), n) for c in (-7, -2, 0, 3, 8)) / 3
    cut = 400 + 3000 * vel * np.clip(t / 0.06, 0, 1) ** 1.5 * (0.6 + 0.4 * np.exp(-t * 3))
    out = filt(osc, "lp", cut, 0.9, block=64)
    out = filt(out, "bp", 1200, 0.5) * 0.6 + out * 0.4             # brassy formant
    out += filt(noise(n), "bp", 1500, 1.0) * np.exp(-t * 12) * 0.08 * vel
    return drive(out * adsr(n, 0.02, 0.15, 0.7, 0.15, gate=dur), 1.3) * 0.3


@_cached
def vox(midi, dur, vel=0.8, vowel="ah"):
    """Formant 'ahh / ooh' choir voice — original vocal stab for scratching and hooks."""
    formants = {"ah": [(730, 1.0, 80), (1090, 0.5, 90), (2440, 0.25, 120)],
                "oo": [(300, 1.0, 60), (870, 0.35, 80), (2240, 0.1, 100)],
                "eh": [(530, 1.0, 70), (1840, 0.5, 100), (2480, 0.3, 120)],
                "oh": [(570, 1.0, 70), (840, 0.45, 80), (2410, 0.15, 120)]}[vowel]
    f0 = float(midi_to_hz(midi))
    n = n_samples(dur + 0.15)
    t = np.arange(n) / SR
    vib = 1 + 0.006 * np.sin(2 * np.pi * 5.2 * t) * np.clip(t * 2, 0, 1)
    src = saw(f0 * vib, n) + 0.05 * noise(n)
    out = sum(filt(src, "bp", fc, fc / bw) * g for fc, g, bw in formants)
    return out * adsr(n, 0.04, 0.2, 0.85, 0.15, gate=dur) * 0.7 * vel


@_cached
def cowbell(midi, dur, vel=0.85, decay=0.35):
    """808-style cowbell, pitched — the phonk melody voice."""
    f = float(midi_to_hz(midi))
    n = n_samples(decay + 0.05)
    t = np.arange(n) / SR
    x = square(f, n, 0.5) + 0.8 * square(f * 1.48, n, 0.5)
    x = filt(filt(x, "bp", f * 2.2, 1.6), "hp", 400)
    env = np.exp(-t * 60) * 0.6 + np.exp(-t / decay * 4) * 0.4
    return drive(x * env, 1.6) * vel * 0.35


@_cached
def upright(midi, dur, vel=0.8):
    """Upright jazz bass: thumb pluck, woody body, short finger noise."""
    f0 = float(midi_to_hz(midi))
    n = n_samples(min(dur, 1.6) + 0.12)
    t = np.arange(n) / SR
    x = sum(np.sin(2 * np.pi * f0 * k * t) * np.exp(-t * (2.5 + 3.5 * k)) / k ** 1.4 for k in range(1, 9))
    pluck = filt(noise(n_samples(0.015)), "bp", 900, 1.0) * np.linspace(1, 0, n_samples(0.015)) * 0.3
    x[:len(pluck)] += pluck
    g = n_samples(min(dur, 1.6))
    if g < n:
        x[g:] *= np.exp(-np.arange(n - g) / (0.05 * SR))
    return filt(x, "lp", 1800) * vel * 0.7


# --------------------------------------------------------------------------
# Sampler — play ANY sound chromatically: your own file, or one generated from
# a text prompt through a connected API (see neural.py)
# --------------------------------------------------------------------------
_sources: dict = {}


def _sample_source(file=None, prompt=None, provider="auto", seconds=2.0, seed=0, kind="sfx"):
    key = (file, prompt, provider, seconds, seed, kind)
    if key not in _sources:
        from . import neural
        if file:
            x = neural.load_sample(file)
        elif prompt:
            x = neural.generate(prompt, seconds, provider, kind=kind, seed=seed)
        else:
            raise ValueError("sampler needs params.file or params.prompt")
        _sources[key] = x.mean(axis=1)
    return _sources[key]


@_cached
def sampler(midi, dur, vel=0.8, file=None, prompt=None, provider="auto", root="C4", seconds=2.0,
            seed=0, kind="sfx", release=0.15, oneshot=False):
    """Pitch a sample across the keyboard. root = the note the sample sounds at.
    oneshot=True plays the whole sample regardless of note length (drums, hits)."""
    from . import neural
    src = _sample_source(file, prompt, provider, seconds, seed, kind)
    x = neural.pitch_shift(np.stack([src, src], axis=1), midi - neural.root_midi(root))[:, 0]
    if not oneshot:
        g = n_samples(dur)
        r = n_samples(release)
        x = x[: g + r].copy()
        if len(x) > g:
            x[g:] *= np.linspace(1, 0, len(x) - g)
    a = min(len(x), n_samples(0.002))
    x[:a] *= np.linspace(0, 1, a)
    return x * vel


INSTRUMENTS = {
    "sampler": sampler, "cowbell": cowbell, "upright": upright, "bass": upright,
    "piano": piano, "epiano": epiano, "rhodes": epiano, "bell": bell, "pad": pad,
    "pluck": pluck, "lead": lead, "808": bass808, "bass808": bass808, "reese": reese,
    "sub": sub, "brass": brass, "horn": brass, "vox": vox, "choir": vox,
}
