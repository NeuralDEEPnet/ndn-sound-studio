"""Sound-design FX: DJ scratches, mech transformations, lasers, risers, impacts,
space ambience, neon rain, glitches. Functions return STEREO arrays (n, 2)
unless noted. Every sound is original synthesis (no samples, no franchise audio).
"""
from __future__ import annotations

import numpy as np
from .core import (SR, n_samples, exp_decay, sine, saw, square, noise, filt, drive,
                   to_stereo, reverb, place, bitcrush, midi_to_hz, note_to_midi, adsr)
from . import instruments as ins


# --------------------------------------------------------------------------
# DJ scratching — a turntable model
# --------------------------------------------------------------------------
def scratch_source(kind="ahh"):
    """The 'record' being scratched. All original: a formant 'ahh', a horn stab,
    a 'fresh' two-syllable vox, or a synth stab."""
    if kind == "ahh":
        return ins.vox(note_to_midi("D4"), 0.7, 0.9, vowel="ah")
    if kind == "fresh":
        a = ins.vox(note_to_midi("F4"), 0.18, 0.9, vowel="eh")
        b = ins.vox(note_to_midi("C4"), 0.35, 0.9, vowel="oh")
        return np.concatenate([a[: n_samples(0.2)], b])
    if kind == "horn":
        return sum(ins.brass(m, 0.5, 0.95) for m in (57, 61, 64, 69))
    if kind == "stab":
        return sum(ins.lead(m, 0.4, 0.9) for m in (57, 60, 64))
    if kind == "yeah":  # eh -> ah glide, the classic hype shout (synthesized)
        a = ins.vox(note_to_midi("G4"), 0.12, 0.95, vowel="eh")[: n_samples(0.12)]
        b = ins.vox(note_to_midi("E4"), 0.45, 0.95, vowel="ah")
        k = n_samples(0.03)
        return np.concatenate([a[:-k], a[-k:] * np.linspace(1, 0, k) + b[:k] * np.linspace(0, 1, k), b[k:]])
    if kind == "breakbeat":  # kick + snare chop
        from . import drums as dr
        k, s = dr.kick("boombap"), dr.snare("boombap")
        out = np.zeros(n_samples(0.6))
        out[:len(k)] += k
        out[n_samples(0.28):n_samples(0.28) + len(s)] += s[: len(out) - n_samples(0.28)]
        return out
    raise ValueError(f"source must be ahh, fresh, horn, stab, yeah or breakbeat — got {kind!r}")


_STYLES = ("baby", "chirp", "transformer", "flare", "tear", "stab", "crab", "scribble")


def scratch(style="baby", bpm=90, beats=2, source="ahh", seed=0, intensity=1.0):
    """Synthesize a scratch phrase. The hand moves the record (position curve)
    while the crossfader gates the sound — exactly like a real turntable.

    style: baby | chirp | transformer | flare | tear | stab | crab | scribble
    """
    if style not in _STYLES:
        raise ValueError(f"style must be one of {_STYLES}")
    src = scratch_source(source) if isinstance(source, str) else np.asarray(source)
    src_len = len(src) / SR
    beat = 60 / bpm
    total = beat * beats
    n = n_samples(total)
    t = np.arange(n) / SR
    rng = np.random.default_rng(seed)

    # stroke period (one forward + one back) per style
    period = {"baby": beat / 2, "chirp": beat / 2, "transformer": beat, "flare": beat,
              "tear": beat, "stab": beat / 2, "crab": beat, "scribble": beat / 8}[style]
    depth = min(src_len * 0.85, {"scribble": 0.04, "stab": 0.25}.get(style, 0.45)) * intensity
    phase = (t / period) % 1.0
    if style == "tear":  # forward stroke broken in two with a hesitation
        fwd = np.where(phase < 0.5, np.interp(phase, [0, 0.2, 0.28, 0.5], [0, 0.55, 0.6, 1.0]), 0)
        pos = np.where(phase < 0.5, fwd, 1 - (phase - 0.5) * 2)
    elif style == "stab":  # fast push, slow pull back
        pos = np.where(phase < 0.25, np.sin(phase / 0.25 * np.pi / 2), np.cos((phase - 0.25) / 0.75 * np.pi / 2))
    else:
        pos = (1 - np.cos(2 * np.pi * phase)) / 2
    pos = pos * depth + 0.01
    if style == "scribble":
        pos += 0.002 * np.sin(2 * np.pi * 34 * t)

    # crossfader gate
    fader = np.ones(n)
    if style == "chirp":
        fader = ((phase < 0.32) | ((phase > 0.5) & (phase < 0.82))).astype(float)
    elif style == "transformer":
        fader = (((t / (beat / 8)) % 1.0) < 0.45).astype(float)
    elif style == "flare":
        fader = 1.0 - (((phase > 0.22) & (phase < 0.3)) | ((phase > 0.72) & (phase < 0.8)))
    elif style == "crab":  # four fingers rippling the fader per stroke
        fader = (((t / (beat / 16)) % 1.0) < 0.5).astype(float)
    elif style == "stab":
        fader = (phase < 0.25).astype(float)
    k = n_samples(0.0015)
    fader = np.convolve(fader, np.ones(k) / k, mode="same")

    speed = np.gradient(pos) * SR  # record speed in 'seconds of record per second'
    out = np.interp(pos * SR, np.arange(len(src)), src, right=0)
    pressure = np.clip(np.abs(speed) / 1.0, 0, 1.2)
    out *= 0.25 + 0.75 * pressure
    # slow parts of the stroke lose top end like real vinyl
    out = filt(out, "lp", 800 + 9000 * np.clip(np.abs(speed), 0, 1), 0.7, block=64)
    stylus = filt(noise(n, rng), "bp", 3500, 0.5) * np.abs(speed) * 0.03
    out = (out + stylus) * fader
    out = filt(out, "hp", 120)
    return to_stereo(out * 1.6, pan=rng.uniform(-0.15, 0.15))


def scratch_routine(bpm=90, styles=("baby", "chirp", "transformer", "flare"), beats_each=2, source="ahh"):
    """Chain several scratch techniques — a DJ showcase phrase."""
    buf = np.zeros((1, 2))
    beat = 60 / bpm
    for i, s in enumerate(styles):
        buf = place(buf, scratch(s, bpm, beats_each, source, seed=i), i * beats_each * beat)
    return buf


# --------------------------------------------------------------------------
# Mech transformation (robot vehicle morph) — original sound design
# --------------------------------------------------------------------------
def _clank(base, length, rng):
    """Metal impact: a dense cluster of inharmonic plate modes plus a gritty strike."""
    n = n_samples(length)
    t = np.arange(n) / SR
    ratios = np.sort(np.concatenate([[1.0, 1.41, 2.2], rng.uniform(2.5, 18, 13)]))
    out = np.zeros(n)
    for i, r in enumerate(ratios):
        f = base * r
        if f > SR * 0.45:
            continue
        out += np.sin(2 * np.pi * f * t + rng.random() * 6) * np.exp(-t * rng.uniform(6, 30) * (1 + r / 8)) * rng.uniform(0.3, 1.0) / (1 + 0.15 * i)
    tn = min(n, n_samples(0.03))
    strike = filt(noise(tn, rng), "bp", rng.uniform(2500, 5000), 0.7) * np.exp(-np.arange(tn) / (0.006 * SR)) * 2.5
    out[:tn] += strike
    return drive(out * 0.6, 3.0)


def _servo(length, f_start, f_end, rng):
    n = n_samples(length)
    t = np.arange(n) / SR
    f = np.geomspace(f_start, f_end, n)
    whine = square(f, n, 0.3) * 0.5 + saw(f * 2.01, n) * 0.3
    ratchet = 0.55 + 0.45 * (((t * rng.uniform(35, 60)) % 1.0) < 0.5)
    out = filt(whine * ratchet, "bp", np.clip(f * 3, 600, 6000), 1.5, block=64)
    env = np.clip(t / 0.03, 0, 1) * np.clip((length - t) / 0.06, 0, 1)
    return drive(out * env, 2.5)


def _hiss(length, rng):
    n = n_samples(length)
    t = np.arange(n) / SR
    return filt(noise(n, rng), "bp", 4500, 0.7) * np.exp(-t / length * 4) * np.clip(t / 0.01, 0, 1)


def mech_transform(seconds=3.0, seed=1, direction="up", heavy=1.0):
    """A full 'robot transforms' sting: servo whines, gear ratchets, metal clanks,
    hydraulic hisses, then a heavy locking impact. direction 'up' rises in pitch
    (vehicle -> robot), 'down' falls (robot -> vehicle). Vary `seed` for new takes."""
    rng = np.random.default_rng(seed)
    buf = np.zeros((n_samples(seconds + 1.5), 2))
    events = int(16 + 10 * heavy)
    for i in range(events):
        at = (i / events) * seconds * 0.85 + rng.uniform(0, 0.08)
        prog = i / events
        kind = rng.choice(["servo", "clank", "clank", "clank", "hiss", "ratchet", "ratchet"])
        pan = rng.uniform(-0.8, 0.8)
        if kind == "servo":
            lo = 250 + 500 * (prog if direction == "up" else 1 - prog)
            hi = lo * rng.uniform(1.6, 2.6)
            a, b = (lo, hi) if (direction == "up") ^ (rng.random() < 0.25) else (hi, lo)
            clip = _servo(rng.uniform(0.2, 0.45), a, b, rng) * 0.22
            grit = filt(noise(len(clip), rng), "bp", 2500, 1.0) * np.abs(clip) * 1.5
            clip = clip + grit
        elif kind == "clank":
            clip = _clank(rng.uniform(140, 520), rng.uniform(0.25, 0.6), rng) * 0.4
        elif kind == "hiss":
            clip = _hiss(rng.uniform(0.15, 0.35), rng) * 0.25
        else:  # gear ratchet: accelerating click train
            m = n_samples(0.35)
            clicks = np.zeros(m)
            tick = _clank(1800, 0.0045, rng)
            pos = 0.0
            gap = 0.04
            while pos < 0.35:
                j = n_samples(pos)
                if j < m - len(tick):
                    clicks[j:j + len(tick)] += tick
                pos += gap
                gap = max(gap * 0.86, 0.008)
            clip = clicks * 0.3
        buf = place(buf, to_stereo(clip, pan), at)
    # whoosh of moving mass under everything
    wn = n_samples(seconds)
    sweep = np.geomspace(300, 3000, wn) if direction == "up" else np.geomspace(3000, 300, wn)
    whoosh = filt(noise(wn, rng), "bp", sweep, 1.2, block=256) * np.sin(np.linspace(0, np.pi, wn)) * 0.25
    buf = place(buf, to_stereo(whoosh), 0)
    # final lock: sub drop + big clank + hiss
    lock_at = seconds * 0.9
    ln = n_samples(1.4)
    lt = np.arange(ln) / SR
    boom = sine(35 + 60 * np.exp(-lt * 9), ln) * np.exp(-lt * 2.5) * 0.9 * heavy
    lock = boom.copy()
    lc = _clank(110, 1.0, rng)
    lock[:len(lc)] += lc * 0.6
    buf = place(buf, to_stereo(drive(lock, 1.5)), lock_at)
    buf = place(buf, to_stereo(_hiss(0.6, rng) * 0.4, 0.3), lock_at + 0.05)
    return reverb(buf, mix=0.25, seconds=1.6, damp=5000, predelay=0.01)


def robot_voice_blips(seconds=1.5, seed=2):
    """Computer 'thinking' chatter — random-pitch square blips, bitcrushed."""
    rng = np.random.default_rng(seed)
    buf = np.zeros((n_samples(seconds), 2))
    t = 0.0
    while t < seconds - 0.1:
        d = rng.uniform(0.03, 0.09)
        n = n_samples(d)
        clip = square(rng.choice([440, 660, 880, 990, 1320, 1760]), n, 0.25) * np.hanning(n) * 0.2
        buf = place(buf, to_stereo(bitcrush(clip, 5, 2), rng.uniform(-0.5, 0.5)), t)
        t += d + rng.uniform(0.0, 0.05)
    return buf


# --------------------------------------------------------------------------
# Sci-fi one-shots
# --------------------------------------------------------------------------
def laser(kind="zap", seed=0):
    """kind: zap (classic pew), blaster (noisy), charge (rising charge-up), beam (sustained)."""
    rng = np.random.default_rng(seed)
    if kind == "zap":
        n = n_samples(0.3)
        t = np.arange(n) / SR
        f = 200 + 3800 * np.exp(-t * 22)
        out = np.sin(2 * np.pi * np.cumsum(f) / SR + 2 * np.sin(2 * np.pi * f * 0.5 * t)) * np.exp(-t * 10)
    elif kind == "blaster":
        n = n_samples(0.4)
        t = np.arange(n) / SR
        f = 120 + 2400 * np.exp(-t * 30)
        out = drive(saw(f, n) + filt(noise(n, rng), "bp", f * 2, 2, block=64) * 1.5, 3) * np.exp(-t * 9)
    elif kind == "charge":
        n = n_samples(1.2)
        t = np.arange(n) / SR
        f = np.geomspace(150, 2400, n)
        out = square(f, n, 0.25) * (t / 1.2) ** 2 * (0.6 + 0.4 * np.sin(2 * np.pi * (10 + 30 * t) * t))
        out = filt(out, "lp", 6000)
    elif kind == "beam":
        n = n_samples(1.5)
        t = np.arange(n) / SR
        out = sum(saw(f, n) for f in (440, 443, 881)) / 3 * (1 + 0.5 * np.sin(2 * np.pi * 13 * t))
        out = filt(out, "bp", 1800, 2) * adsr(n, 0.02, 0.1, 0.9, 0.3)
    else:
        raise ValueError(kind)
    return reverb(to_stereo(out * 0.6), 0.2, 1.0)


def riser(seconds=4.0, seed=0):
    rng = np.random.default_rng(seed)
    n = n_samples(seconds)
    t = np.arange(n) / SR
    ramp = (t / seconds) ** 2
    nz = filt(noise(n, rng), "bp", 300 * (30 ** (t / seconds)), 1.5, block=256) * ramp
    tone = saw(110 * 2 ** (2 * t / seconds), n) * ramp * 0.25
    tone = filt(tone, "lp", 400 + 6000 * ramp, 1.0, block=256)
    st = np.stack([nz + tone, np.roll(nz, 200) + tone], axis=1) * 0.5
    return reverb(st, 0.3, 2.0)


def downlifter(seconds=2.0, seed=0):
    return riser(seconds, seed)[::-1].copy()


def impact(seed=0, size=1.0):
    """Cinematic hit: sub boom + noise crack + metal ring, big reverb."""
    rng = np.random.default_rng(seed)
    n = n_samples(2.5)
    t = np.arange(n) / SR
    boom = sine(30 + 70 * np.exp(-t * 7), n) * np.exp(-t * 1.8)
    crack = filt(noise(n, rng), "lp", 6000) * np.exp(-t * 18) * 0.7
    ring = _clank(180, 2.5, rng)[:n] * 0.25
    return reverb(to_stereo(drive((boom + crack + ring) * size, 1.6)), 0.35, 3.0, damp=4000)


def warp_jump(seconds=3.0, seed=0):
    """Spaceship jump to hyperspace: doppler whine up, whoosh, boom."""
    rng = np.random.default_rng(seed)
    n = n_samples(seconds)
    t = np.arange(n) / SR
    k = t / seconds
    whine = sine(200 * 30 ** (k ** 3), n) * k ** 2 * 0.3
    whoosh = filt(noise(n, rng), "bp", 200 * 40 ** k, 1.3, block=256) * np.sin(np.pi * k) * 0.6
    st = np.stack([whine + whoosh, whine + np.roll(whoosh, 300)], axis=1)
    return place(st, impact(seed, 0.8), seconds * 0.92)


def telemetry(seconds=4.0, seed=0):
    """Distant mission-control beeps and radio static bursts."""
    rng = np.random.default_rng(seed)
    buf = np.zeros((n_samples(seconds), 2))
    t = 0.2
    while t < seconds - 0.3:
        if rng.random() < 0.7:
            d = rng.choice([0.06, 0.12, 0.2])
            nn = n_samples(d)
            b = sine(rng.choice([1200, 1500, 1800, 2400]), nn) * np.hanning(nn) * 0.12
            buf = place(buf, to_stereo(b, rng.uniform(-0.7, 0.7)), t)
        else:
            nn = n_samples(rng.uniform(0.2, 0.5))
            s = filt(noise(nn, rng), "bp", 2200, 0.8) * np.hanning(nn) * 0.07
            buf = place(buf, to_stereo(bitcrush(s, 6, 4), rng.uniform(-0.7, 0.7)), t)
        t += rng.uniform(0.25, 0.9)
    return reverb(buf, 0.4, 2.5, shimmer=True)


def space_ambience(seconds=20.0, key="D", seed=0):
    """Deep-space bed: slow drone pads (root + fifth), solar wind, telemetry, shimmer."""
    rng = np.random.default_rng(seed)
    root = note_to_midi(key + "2")
    n = n_samples(seconds)
    t = np.arange(n) / SR
    buf = np.zeros((n, 2))
    for m, pan in ((root, -0.3), (root + 7, 0.3), (root + 12, 0.0), (root + 19, -0.5), (root + 26, 0.5)):
        buf = place(buf, to_stereo(ins.pad(m, seconds - 2.5, 0.6, color="space"), pan), 0)
    buf = buf[:n]
    wind = filt(noise(n, rng, "pink"), "bp", 400 + 300 * np.sin(2 * np.pi * 0.05 * t), 0.6, block=512) * 0.12
    buf += np.stack([wind, np.roll(wind, 2000)], axis=1)
    buf = place(buf, telemetry(seconds * 0.9, seed) * 0.6, seconds * 0.05)[:n]
    return reverb(buf, 0.45, 5.0, damp=3500, predelay=0.05, shimmer=True)


def neon_rain(seconds=10.0, seed=0, intensity=1.0):
    """Cyberpunk city rain: thousands of ringing droplets in three size bands,
    a hissing sheet of water, gutter drips and a far-off traffic hum."""
    rng = np.random.default_rng(seed)
    n = n_samples(seconds)
    t = np.arange(n) / SR
    swell = 0.8 + 0.2 * np.sin(2 * np.pi * 0.07 * t + rng.random() * 6)
    chans = []
    for c in range(2):
        r = np.random.default_rng(seed * 10 + c)
        x = np.zeros(n)
        for rate, fc, q, g in ((1800, 6500, 2.5, 0.5), (500, 3200, 4.0, 0.7), (90, 1400, 6.0, 0.9)):
            imp = (r.random(n) < rate * intensity / SR) * r.standard_normal(n)
            x += filt(imp, "bp", fc * r.uniform(0.9, 1.1), q) * g
        sheet = filt(filt(r.standard_normal(n), "hp", 900), "lp", 9000) * 0.05 * intensity
        x = (x + sheet) * swell
        chans.append(x)
    # gutter drips: occasional pitched plinks
    drips = np.zeros(n)
    for _ in range(int(seconds * 1.5)):
        i = rng.integers(0, max(1, n - SR // 4))
        m = n_samples(0.12)
        tt = np.arange(m) / SR
        f = rng.uniform(900, 1700) * (1 + 0.5 * np.exp(-tt * 60))
        drips[i:i + m] += sine(f, m) * np.exp(-tt * 45) * rng.uniform(0.1, 0.25)
    hum = filt(noise(n, rng, "brown"), "lp", 90) * 0.05
    st = np.stack([chans[0] + drips + hum, chans[1] + np.roll(drips, 900) + hum], axis=1)
    return st / (np.max(np.abs(st)) or 1) * 0.8


def glitch(x, bpm, seed=0, amount=0.3):
    """Stutter-repeat random 1/16 or 1/32 slices of a stereo buffer (in place copy)."""
    rng = np.random.default_rng(seed)
    y = x.copy()
    step = n_samples(60 / bpm / 4)
    for i in range(0, len(y) - step * 2, step):
        if rng.random() < amount * 0.25:
            sl = n_samples(60 / bpm / rng.choice([8, 16]))
            piece = y[i:i + sl].copy()
            reps = step * 2 // max(1, sl)
            seg = np.tile(piece, (reps, 1))[: step * 2]
            if rng.random() < 0.5:
                seg = bitcrush(seg, 6, 3)
            y[i:i + len(seg)] = seg
    return y


def tape_stop(x, seconds=0.8):
    """Turntable power-off slowdown on the last `seconds` of a stereo buffer."""
    n = n_samples(seconds)
    if n >= len(x):
        return x
    head, tail = x[:-n], x[-n:]
    speed = np.linspace(1, 0, n) ** 1.5
    pos = np.cumsum(speed)
    out = np.stack([np.interp(pos, np.arange(n), tail[:, c]) for c in range(2)], axis=1)
    return np.vstack([head, out * np.linspace(1, 0.3, n)[:, None]])


def ui_beep(kind="confirm", seed=0):
    """Game/UI sounds: confirm, select, back, hover, error, alert, ping."""
    seqs = {"confirm": [(880, .06), (1320, .09)], "select": [(1200, .05)], "back": [(990, .05), (660, .08)],
            "hover": [(1800, .025)], "error": [(220, .12), (185, .16)], "alert": [(1000, .12), (750, .12)] * 2,
            "ping": [(2400, .4)]}
    if kind not in seqs:
        raise ValueError(f"kind must be one of {sorted(seqs)}")
    parts = []
    for f, d in seqs[kind]:
        n = n_samples(d)
        t = np.arange(n) / SR
        wave = sine(f, n) + 0.25 * square(f, n, 0.25) * (kind in ("error", "alert"))
        decay = 6 if kind == "ping" else 25
        parts.append(wave * np.exp(-t * decay) * np.clip(t / 0.003, 0, 1))
    x = np.concatenate(parts) * 0.5
    return reverb(to_stereo(x), 0.15, 0.8)


FX = {
    "ui_beep": ui_beep, "beep": ui_beep,
    "scratch": scratch, "scratch_routine": scratch_routine, "transform": mech_transform,
    "mech_transform": mech_transform, "robot_blips": robot_voice_blips, "laser": laser,
    "riser": riser, "downlifter": downlifter, "impact": impact, "warp": warp_jump,
    "warp_jump": warp_jump, "telemetry": telemetry, "space_ambience": space_ambience,
    "neon_rain": neon_rain, "rain": neon_rain,
}
