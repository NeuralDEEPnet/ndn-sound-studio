"""Song renderer: turns a JSON 'track spec' into a mixed stereo master (and stems).
See references/spec-format.md for the full schema.
"""
from __future__ import annotations

import copy
import numpy as np
from scipy import signal as sps

from .core import (SR, n_samples, note_to_midi, parse_chord, scale_notes, to_stereo, filt,
                   make_ir, delay, chorus, sidechain, gate_pattern, wow_flutter, vinyl_crackle,
                   bitcrush, soft_limit, place, drive)
from . import instruments as ins
from . import drums as dr
from . import fx as fxm

STEP_VEL = {"x": 0.85, "X": 1.0, "g": 0.45, "o": 0.7}

# Auto gain-staging: every track is first levelled to a role loudness (RMS of its
# active part, dBFS) so mixes balance no matter how hot a synth voice is.
# A track's own "gain" is then a relative tweak on top (1.0 = sit at target).
ROLE_RMS_DB = {"drums": -17.0, "bass": -19.0, "chords": -21.0, "arp": -25.0,
               "melody": -22.0, "fx": -21.0, "ambience": -31.0}


def active_rms(x, floor_db=-50.0):
    mono = np.abs(x).max(axis=1) if x.ndim == 2 else np.abs(x)
    if not np.any(mono):
        return 0.0
    k = n_samples(0.05)
    env = np.sqrt(np.convolve(mono ** 2, np.ones(k) / k, mode="same"))
    thr = env.max() * 10 ** (floor_db / 20)
    act = x[env > thr]
    return float(np.sqrt(np.mean(act ** 2))) if len(act) else 0.0


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def parse_pattern(p: str, steps=16):
    """'x..x|X.g.' -> list of bars, each a list of 16 velocities (0 = rest)."""
    bars = []
    for chunk in str(p).replace(" ", "").split("|"):
        if not chunk:
            continue
        vals = [STEP_VEL.get(c, 0.0) for c in chunk]
        st = 32 if len(vals) > 16 else steps  # 32-char bars = 1/32 grid (trap hat rolls)
        reps = int(np.ceil(st / len(vals)))
        bars.append((vals * reps)[:st])
    return bars or [[0.0] * steps]


class Clock:
    def __init__(self, bpm, swing=0.0, beats_per_bar=4):
        self.bpm, self.swing, self.bpb = bpm, swing, beats_per_bar
        self.beat = 60.0 / bpm
        self.step = self.beat / 4
        self.bar = self.beat * beats_per_bar

    def at(self, bar, step=0):
        """Time (s) of 16th `step` in 0-indexed `bar`, with swing on off-16ths."""
        t = bar * self.bar + step * self.step
        if float(step).is_integer() and int(step) % 2 == 1:
            t += self.swing * self.step
        return t


def voice_lead(chords_pcs, octave=4):
    """Choose inversions that move as little as possible — smooth piano voicings."""
    out, center = [], 12 * (octave + 1) + 4
    for notes in chords_pcs:
        voiced = []
        for m in notes:
            pc = m % 12
            cands = [pc + 12 * o for o in range(2, 8)]
            voiced.append(min(cands, key=lambda c: abs(c - center)))
        voiced = sorted(set(voiced))
        out.append(voiced)
        center = int(np.mean(voiced))
    return out


def chord_schedule(track, spec):
    prog = track.get("progression") or spec.get("progression")
    if not prog:
        return None
    bpc = track.get("bars_per_chord", spec.get("bars_per_chord", 1))
    return prog, bpc


def chord_at_bar(prog, bpc, bar):
    return prog[(bar // bpc) % len(prog)] if bpc >= 1 else prog[(bar * int(1 / bpc)) % len(prog)]


# --------------------------------------------------------------------------
# Track renderers — each returns (stereo buffer, kick_times or None)
# --------------------------------------------------------------------------
def render_drums(tr, spec, clk, bars, first_bar):
    kit = tr.get("kit", spec.get("kit", "boombap"))
    buf = np.zeros((n_samples(clk.bar * bars + 3), 2))
    kicks = []
    humanize = tr.get("humanize", 0.006)
    rng = np.random.default_rng(spec.get("seed", 0) + 17)
    pans = {"hat": 0.25, "ohat": 0.3, "rim": -0.2, "perc": -0.35, "shaker": 0.4, "tomhi": -0.3, "tomlo": 0.3}
    for lane, pat in tr["pattern"].items():
        pbars = parse_pattern(pat)
        for b in range(bars):
            vals = pbars[(b + first_bar) % len(pbars)]
            fill = tr.get("fill", {})
            if fill and (b + first_bar + 1) % tr.get("fill_every", 4) == 0 and lane in fill:
                vals = parse_pattern(fill[lane])[0]
            for s, v in enumerate(vals):
                if v <= 0:
                    continue
                pos = s * 16 / len(vals)
                t = clk.at(b, pos) + rng.normal(0, humanize) * (lane != "kick")
                vel = v * (1 - rng.uniform(0, 0.08))
                hit = dr.voice(lane, kit, round(vel, 1))
                buf = place(buf, to_stereo(hit, pans.get(lane, 0.0)), max(0, t))
                if lane == "kick":
                    kicks.append(clk.at(b + first_bar, pos))
    return buf, kicks


def _play_notes(buf, inst, notes, kw):
    fn = ins.INSTRUMENTS[inst]
    for midi, t, dur, vel in notes:
        buf = place(buf, fn(midi, dur, vel, **kw), t)
    return buf


def render_chords(tr, spec, clk, bars, first_bar):
    prog, bpc = chord_schedule(tr, spec)
    inst = tr.get("instrument", "piano")
    octave = tr.get("octave", 4)
    rhythm = tr.get("rhythm", "sustain")
    vel = tr.get("vel", 0.7)
    kw = tr.get("params", {})
    rng = np.random.default_rng(spec.get("seed", 0) + 5)
    voiced = voice_lead([parse_chord(c, octave) for c in prog], octave)
    vmap = dict(zip(range(len(prog)), voiced))
    buf = np.zeros((n_samples(clk.bar * bars + 4), 2))
    notes = []
    for b in range(bars):
        gb = b + first_bar
        idx = (gb // bpc) % len(prog)
        chord = vmap[idx]
        bass_note = None
        if tr.get("voicing", "spread") == "spread":
            bass_note = parse_chord(prog[idx].split("/")[0], octave - 1)[0]
        if rhythm == "sustain":
            if gb % bpc != 0 and b != 0:
                continue
            dur = clk.bar * bpc - 0.02
            for i, m in enumerate(chord):  # gentle roll like a real pianist
                notes.append((m, b * clk.bar + i * 0.012, dur, vel * rng.uniform(0.9, 1.0)))
            if bass_note:
                notes.append((bass_note, b * clk.bar, dur, vel * 0.9))
        else:
            pat = parse_pattern(rhythm.split(":", 1)[-1])[0]
            onsets = [s for s, v in enumerate(pat) if v > 0]
            for k, s in enumerate(onsets):
                nxt = onsets[k + 1] if k + 1 < len(onsets) else 16
                dur = (nxt - s) * clk.step * 0.92
                for m in chord:
                    notes.append((m, clk.at(b, s), dur, vel * pat[s]))
                if bass_note and s == onsets[0]:
                    notes.append((bass_note, clk.at(b, s), dur, vel * 0.85))
    return _play_notes(buf, inst, notes, kw), None


def render_bass(tr, spec, clk, bars, first_bar):
    sched = chord_schedule(tr, spec)
    inst = tr.get("instrument", "808")
    octave = tr.get("octave", 1)
    pbars = parse_pattern(tr.get("pattern", "x..............."))
    buf = np.zeros((n_samples(clk.bar * bars + 3), 2))
    notes = []
    custom = tr.get("notes")  # optional per-step semitone offsets, e.g. [0,0,7,12]
    for b in range(bars):
        gb = b + first_bar
        root = parse_chord(chord_at_bar(*sched, gb).split("/")[0], octave)[0] if sched else note_to_midi(spec.get("key", "C") + str(octave))
        vals = pbars[gb % len(pbars)]
        onsets = [s for s, v in enumerate(vals) if v > 0]
        for k, s in enumerate(onsets):
            nxt = onsets[k + 1] if k + 1 < len(onsets) else 16
            off = custom[k % len(custom)] if custom else 0
            notes.append((root + off, clk.at(b, s), (nxt - s) * clk.step * 0.95, vals[s]))
    return _play_notes(buf, inst, notes, tr.get("params", {})), None


def render_arp(tr, spec, clk, bars, first_bar):
    prog, bpc = chord_schedule(tr, spec)
    inst = tr.get("instrument", "pluck")
    octave = tr.get("octave", 4)
    rate = tr.get("rate", 16)
    mode = tr.get("mode", "up")
    octs = tr.get("octaves", 2)
    vel = tr.get("vel", 0.75)
    rng = np.random.default_rng(spec.get("seed", 0) + 9)
    steps_per_bar = rate
    step_len = clk.bar / steps_per_bar
    buf = np.zeros((n_samples(clk.bar * bars + 2), 2))
    notes = []
    for b in range(bars):
        chord = parse_chord(chord_at_bar(prog, bpc, b + first_bar), octave)
        pool = sorted({m + 12 * o for m in chord for o in range(octs)})
        if mode == "down":
            pool = pool[::-1]
        elif mode == "updown":
            pool = pool + pool[-2:0:-1]
        for s in range(steps_per_bar):
            m = rng.choice(pool) if mode == "random" else pool[(b * steps_per_bar + s) % len(pool)]
            t = b * clk.bar + s * step_len + (clk.swing * step_len if s % 2 else 0)
            accent = 1.0 if s % 4 == 0 else 0.8
            notes.append((int(m), t, step_len * 0.9, vel * accent))
    return _play_notes(buf, inst, notes, tr.get("params", {})), None


def generate_melody(gen, spec, clk, bars, first_bar):
    """'Neural' motif generator: builds a motif on the scale, favouring chord tones on
    strong beats and small steps, then repeats it with call-and-response variation."""
    rng = np.random.default_rng(gen.get("seed", spec.get("seed", 0)))
    lo, hi = (note_to_midi(x) for x in gen.get("range", ["A4", "A5"]))
    pool = scale_notes(spec.get("key", "C"), spec.get("scale", "minor"), lo, hi)
    density = gen.get("density", 0.45)
    motif_bars = gen.get("motif_bars", 2)
    sched = chord_schedule(gen, spec)
    weights = [1.0 if s % 4 == 0 else 0.65 if s % 2 == 0 else 0.3 for s in range(16)]
    motif = []
    cur = len(pool) // 2
    for b in range(motif_bars):
        for s in range(16):
            if rng.random() < density * weights[s] * 1.4:
                if s % 4 == 0 and sched:
                    tones = {m % 12 for m in parse_chord(chord_at_bar(*sched, b + first_bar))}
                    near = [i for i, m in enumerate(pool) if m % 12 in tones]
                    if near:
                        cur = min(near, key=lambda i: abs(i - cur) + rng.random() * 0.5)
                else:
                    cur = int(np.clip(cur + rng.choice([-2, -1, -1, 0, 1, 1, 2, 3, -3]), 0, len(pool) - 1))
                motif.append([b, s, cur])
    notes = []
    for rep in range(int(np.ceil(bars / motif_bars))):
        for k, (b, s, i) in enumerate(motif):
            bb = rep * motif_bars + b
            if bb >= bars:
                continue
            j = i
            if rep % 2 == 1 and rng.random() < 0.3:  # response: vary some notes
                j = int(np.clip(i + rng.choice([-1, 1, 2]), 0, len(pool) - 1))
            nxt = motif[k + 1] if k + 1 < len(motif) else [motif_bars, 0, 0]
            dur_steps = max(1, (nxt[0] - b) * 16 + nxt[1] - s)
            notes.append((pool[j], clk.at(bb, s), min(dur_steps, 8) * clk.step * 0.95,
                          0.7 + 0.25 * (s % 4 == 0)))
    return notes


def render_melody(tr, spec, clk, bars, first_bar):
    inst = tr.get("instrument", "lead")
    buf = np.zeros((n_samples(clk.bar * bars + 3), 2))
    if "generate" in tr:
        notes = generate_melody(tr["generate"], spec, clk, bars, first_bar)
    else:
        notes = [(note_to_midi(n[0]), n[1] * clk.beat, n[2] * clk.beat, n[3] if len(n) > 3 else 0.8)
                 for n in tr["notes"]]
    return _play_notes(buf, inst, notes, tr.get("params", {})), None


def render_fx(tr, spec, clk, bars, first_bar):
    name = tr.get("fx", tr.get("name"))
    params = dict(tr.get("params", {}))
    if name in ("scratch", "scratch_routine", "glitch_scratch"):
        params.setdefault("bpm", spec["bpm"])
    if name in ("space_ambience", "neon_rain", "rain", "telemetry", "riser") and "seconds" not in params:
        params["seconds"] = clk.bar * bars
    if name == "space_ambience":
        params.setdefault("key", spec.get("key", "D"))
    clip = fxm.FX[name](**params)
    buf = np.zeros((n_samples(clk.bar * bars + 3), 2))
    hits = tr.get("at", [[0, 0]])
    if isinstance(hits[0], (int, float)):
        hits = [hits]
    for bar_beat in hits:
        t = (bar_beat[0] - 1) * clk.bar + (bar_beat[1] if len(bar_beat) > 1 else 0) * clk.beat
        t -= first_bar * clk.bar
        if tr.get("end_on", False):  # risers: finish exactly at the given time
            t -= len(clip) / SR
        if t + len(clip) / SR < 0:
            continue
        if t < 0:
            clip = clip[n_samples(-t):]
            t = 0
        buf = place(buf, clip, t)
    return buf, None


def render_audio(tr, spec, clk, bars, first_bar):
    """Place external audio: a user's own file ("file") or a sound generated from a
    text prompt by a connected API ("prompt" + optional "provider", "seconds", "kind")."""
    from . import neural
    if tr.get("file"):
        clip = neural.load_sample(tr["file"])
    else:
        secs = tr.get("seconds", clk.bar * bars if tr.get("kind") == "music" else 4.0)
        clip = neural.generate(tr["prompt"], secs, tr.get("provider", spec.get("provider", "auto")),
                               kind=tr.get("kind", "sfx"), seed=tr.get("seed", 0), **tr.get("options", {}))
    if tr.get("semitones"):
        clip = neural.pitch_shift(clip, tr["semitones"])
    if tr.get("fit_bars"):  # time-stretch-free fit: loop or trim to exactly N bars
        L = n_samples(clk.bar * tr["fit_bars"])
        clip = np.vstack([clip] * int(np.ceil(L / len(clip))))[:L] if len(clip) < L else clip[:L]
    buf = np.zeros((n_samples(clk.bar * bars + 3), 2))
    hits = tr.get("at", [[first_bar + 1, 0]])
    if isinstance(hits[0], (int, float)):
        hits = [hits]
    if tr.get("repeat_every"):  # e.g. a 1-bar AI loop repeated through the section
        hits = [[first_bar + 1 + k * tr["repeat_every"], 0] for k in range(int(np.ceil(bars / tr["repeat_every"])))]
    for bb in hits:
        t = (bb[0] - 1 - first_bar) * clk.bar + (bb[1] if len(bb) > 1 else 0) * clk.beat
        if tr.get("end_on"):
            t -= len(clip) / SR
        if t < 0:
            if t + len(clip) / SR <= 0:
                continue
            buf = place(buf, clip[n_samples(-t):], 0)
        else:
            buf = place(buf, clip, t)
    return buf, None


RENDERERS = {
    "audio": render_audio, "neural": render_audio, "sample": render_audio,
    "drums": render_drums, "chords": render_chords, "bass": render_bass,
             "arp": render_arp, "melody": render_melody, "fx": render_fx, "ambience": render_fx}


# --------------------------------------------------------------------------
# Mixer
# --------------------------------------------------------------------------
def render_song(spec: dict, stems: bool = False, verbose: bool = True):
    spec = copy.deepcopy(spec)
    clk = Clock(spec["bpm"], spec.get("swing", 0.0))
    total_bars = spec.get("bars", 8)
    length = n_samples(clk.bar * total_bars + spec.get("tail", 2.5))
    master = np.zeros((length, 2))
    rev_bus = np.zeros((length, 2))
    dly_bus = np.zeros((length, 2))
    kick_times = []
    stem_out = {}
    rendered = []

    # pass 1: drums first so other tracks can sidechain to the kick
    order = sorted(range(len(spec["tracks"])), key=lambda i: spec["tracks"][i]["type"] != "drums")
    for i in order:
        tr = spec["tracks"][i]
        if tr.get("mute"):
            continue
        fb = max(1, tr.get("from_bar", 1)) - 1
        tb = min(total_bars, tr.get("to_bar", total_bars))
        bars = tb - fb
        if bars <= 0:
            continue
        if verbose:
            print(f"  · {tr.get('name', tr['type'])}: {tr['type']} bars {fb + 1}-{tb}")
        buf, kicks = RENDERERS[tr["type"]](tr, spec, clk, bars, fb)
        if kicks:
            kick_times += kicks
        rendered.append((i, tr, buf, fb))

    for i, tr, buf, fb in rendered:
        if spec.get("auto_gain", True) and tr.get("auto_gain", True):
            role = tr.get("role") or ("ambience" if tr["type"] == "ambience" else
                                      "fx" if tr["type"] in ("audio", "neural", "sample") else tr["type"])
            r = active_rms(buf)
            if r > 0:
                buf = buf * (10 ** (ROLE_RMS_DB[role] / 20) / r)
        # per-track processing
        if "lp" in tr:
            buf = filt(buf, "lp", tr["lp"], 0.8)
        if "hp" in tr:
            buf = filt(buf, "hp", tr["hp"], 0.7)
        if tr.get("drive"):
            buf = drive(buf, tr["drive"])
        if tr.get("chorus"):
            buf = chorus(buf, mix=tr["chorus"])
        if tr.get("crush"):
            buf = bitcrush(buf, int(tr["crush"]), 2)
        if tr.get("gate"):
            buf = gate_pattern(buf, spec["bpm"], tr["gate"])
        pan = tr.get("pan", 0.0)
        if pan:
            ang = (pan + 1) * np.pi / 4
            buf = buf * np.array([np.cos(ang), np.sin(ang)]) * np.sqrt(2)
        buf = buf * tr.get("gain", 1.0)
        # place into song timeline
        track = np.zeros((length, 2))
        start = n_samples(fb * clk.bar) if fb else 0
        seg = buf[: max(0, length - start)]
        track[start:start + len(seg)] = seg
        if tr.get("sidechain") and kick_times:
            track = sidechain(track, kick_times, depth=tr["sidechain"])
        master += track
        if tr.get("reverb"):
            rev_bus += track * tr["reverb"]
        if tr.get("delay"):
            dly_bus += track * tr["delay"]
        if stems:
            stem_out[f"{i:02d}_{tr.get('name', tr['type'])}"] = track

    m = spec.get("master", {})
    if np.any(rev_bus):
        ir = make_ir(m.get("reverb_seconds", 2.4), m.get("reverb_damp", 6000), 0.02,
                     shimmer=m.get("shimmer", False))
        wet = np.stack([sps.fftconvolve(rev_bus[:, c], ir[:, c])[:length] for c in range(2)], axis=1)
        master += wet * 0.5
    if np.any(dly_bus):
        dtime = m.get("delay_time", 0.75) * clk.beat
        master += delay(dly_bus, dtime, m.get("delay_feedback", 0.45), 1.0)[:length] - dly_bus

    # seamless loop: fold the ring-out tail back onto the start (game/menu loops)
    if spec.get("loop"):
        L = n_samples(clk.bar * total_bars)
        def wrap(x):
            head, tail = x[:L].copy(), x[L:]
            head[:min(L, len(tail))] += tail[:L]
            return head
        master = wrap(master)
        stem_out = {k: wrap(v) for k, v in stem_out.items()}

    # master chain
    master = filt(master, "hp", 28, 0.7)
    if m.get("lofi"):
        lf = m["lofi"]
        master = filt(master, "lp", 14000 - 8000 * lf, 0.6)
        master = wow_flutter(master, wow=0.0015 * lf, flutter=0.0003 * lf)
        master = bitcrush(master, int(16 - 5 * lf), 1)
    if m.get("vinyl"):
        master += vinyl_crackle(len(master), m["vinyl"]) * np.max(np.abs(master)) * 0.6
    if m.get("glitch"):
        master = fxm.glitch(master, spec["bpm"], spec.get("seed", 0), m["glitch"])
    if m.get("tape_stop") and not spec.get("loop"):
        master = fxm.tape_stop(master, m.get("tape_stop_seconds", 1.0))
    pre_peak = float(np.max(np.abs(master)) or 1.0)
    master = soft_limit(master, m.get("limit_db", -1.0), m.get("glue", 1.3))
    ceil = 10 ** (m.get("limit_db", -1.0) / 20)
    for k in stem_out:  # stems share the master's gain so they re-sum to the mix
        stem_out[k] = stem_out[k] / pre_peak * ceil
    return master, stem_out
