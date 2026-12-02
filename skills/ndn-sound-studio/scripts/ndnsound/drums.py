"""Drum synthesis. Four kits share the same voices with different tuning:
boombap (dusty 90s hip-hop), trap (808 era), cyber (industrial cyberpunk), space (airy, soft).
"""
from __future__ import annotations

import numpy as np
from .core import SR, n_samples, exp_decay, sine, square, noise, filt, drive, bitcrush

KITS = ["boombap", "trap", "cyber", "space"]
_cache: dict = {}


def _rng(seed):
    return np.random.default_rng(seed)


def kick(style="boombap", vel=1.0):
    p = {"boombap": (130, 52, 0.32, 28, 0.25, 2.0),
         "trap": (160, 45, 0.9, 32, 0.15, 1.4),
         "cyber": (220, 48, 0.42, 40, 0.35, 3.5),
         "space": (110, 42, 0.6, 18, 0.05, 1.2)}[style]
    f_hi, f_lo, length, sweep, click_amt, dr = p
    n = n_samples(length)
    t = np.arange(n) / SR
    f = f_lo + (f_hi - f_lo) * np.exp(-t * sweep)
    body = sine(f, n) * exp_decay(n, length)
    cn = n_samples(0.008)
    click = filt(noise(cn, _rng(1)), "hp", 2500) * np.linspace(1, 0, cn) * click_amt
    body[:cn] += click
    out = drive(body, dr)
    if style == "boombap":
        out = filt(out, "lp", 5000)
    return out * vel * 0.9


def snare(style="boombap", vel=1.0):
    p = {"boombap": (185, 0.22, 0.55, 1800, 0.8),
         "trap": (200, 0.18, 0.5, 2500, 0.6),
         "cyber": (240, 0.25, 0.75, 1500, 0.9),
         "space": (170, 0.35, 0.35, 3000, 0.5)}[style]
    f0, length, noise_amt, bp, tone_amt = p
    n = n_samples(length)
    t = np.arange(n) / SR
    tone = (sine(f0 * (1 + 0.5 * np.exp(-t * 60)), n) + 0.5 * sine(f0 * 1.78, n)) * np.exp(-t * 28) * tone_amt
    nz = filt(noise(n, _rng(2)), "bp", bp, 0.6) + 0.4 * filt(noise(n, _rng(3)), "hp", 5000)
    nz *= exp_decay(n, length) * noise_amt * 2
    out = drive(tone + nz, 1.6)
    if style == "boombap":
        out = bitcrush(out, 12, 2)
    if style == "cyber":
        out = drive(out, 3)
    return out * vel * 0.75


def clap(style="boombap", vel=1.0):
    n = n_samples(0.35 if style != "space" else 0.6)
    rng = _rng(4)
    env = np.zeros(n)
    for i, off in enumerate([0, 0.011, 0.022, 0.031]):
        s = n_samples(off)
        k = np.arange(n - s)
        env[s:] = np.maximum(env[s:], np.exp(-k / (0.006 * SR)) * (0.8 if i < 3 else 1.0))
    tail_start = n_samples(0.031)
    env[tail_start:] = np.maximum(env[tail_start:], np.exp(-np.arange(n - tail_start) / (0.09 * SR)) * 0.6)
    out = filt(noise(n, rng), "bp", 1300 if style != "cyber" else 1000, 1.2) * env
    return drive(out * 2.2, 1.4) * vel * 0.7


_HAT_FREQS = [205.3, 304.4, 369.6, 522.7, 540.0, 800.0]  # classic metallic ratios


def hat(open_=False, style="boombap", vel=1.0):
    length = (0.45 if open_ else 0.06) * (1.4 if style == "space" else 1.0)
    n = n_samples(length)
    metal = sum(square(f * (1.0 if style != "cyber" else 1.37), n) for f in _HAT_FREQS) / 6
    mix = metal * 0.6 + noise(n, _rng(5)) * 0.4
    out = filt(filt(mix, "bp", 10000, 0.8), "hp", 7000) * exp_decay(n, length)
    if style == "boombap":
        out = bitcrush(out, 10, 2)
    return out * vel * (0.45 if open_ else 0.4)


def rim(style="boombap", vel=1.0):
    n = n_samples(0.05)
    t = np.arange(n) / SR
    out = (sine(1700, n) + 0.6 * sine(820, n)) * np.exp(-t * 90) + filt(noise(n, _rng(6)), "hp", 3000) * np.exp(-t * 200) * 0.5
    return out * vel * 0.4


def tom(pitch=110, vel=1.0):
    n = n_samples(0.4)
    t = np.arange(n) / SR
    f = pitch * (1 + 0.6 * np.exp(-t * 25))
    return drive(sine(f, n) * exp_decay(n, 0.4), 1.5) * vel * 0.6


def crash(style="boombap", vel=1.0):
    n = n_samples(2.2)
    metal = sum(square(f * 1.7, n) for f in _HAT_FREQS) / 6
    out = filt(metal * 0.5 + noise(n, _rng(7)) * 0.5, "hp", 4500) * exp_decay(n, 2.2)
    return out * vel * 0.35


def shaker(vel=1.0):
    n = n_samples(0.09)
    t = np.arange(n) / SR
    env = np.clip(t / 0.02, 0, 1) * np.exp(-t * 40)
    return filt(noise(n, _rng(8)), "hp", 6000) * env * vel * 0.3


def perc(style="cyber", vel=1.0):
    """Glitchy metallic blip — use for cyberpunk fills and transformer clanks."""
    n = n_samples(0.12)
    t = np.arange(n) / SR
    out = sine(900 * (1 + np.exp(-t * 80)), n + 0) * np.exp(-t * 40)
    out += sine(2330, n) * np.exp(-t * 70) * 0.5
    return bitcrush(out, 6, 3) * vel * 0.45


def voice(name: str, style: str, vel: float = 1.0):
    """Look up a drum voice by lane name used in patterns."""
    key = (name, style, round(vel, 2))
    if key in _cache:
        return _cache[key]
    table = {
        "kick": lambda: kick(style, vel), "snare": lambda: snare(style, vel),
        "clap": lambda: clap(style, vel), "hat": lambda: hat(False, style, vel),
        "ohat": lambda: hat(True, style, vel), "rim": lambda: rim(style, vel),
        "tom": lambda: tom(110, vel), "tomhi": lambda: tom(165, vel), "tomlo": lambda: tom(80, vel),
        "crash": lambda: crash(style, vel), "shaker": lambda: shaker(vel), "perc": lambda: perc(style, vel),
    }
    if name not in table:
        raise ValueError(f"Unknown drum lane {name!r}. Lanes: {sorted(table)}")
    _cache[key] = table[name]()
    return _cache[key]
