#!/usr/bin/env python3
"""Render single sounds.

  python oneshot.py drum kick --kit trap
  python oneshot.py note piano C4 --dur 3 --vel 0.9
  python oneshot.py chord epiano Am9 --dur 2
  python oneshot.py fx transform --seed 4 --param direction=down
  python oneshot.py fx scratch --param style=transformer --param bpm=95
  python oneshot.py fx laser --param kind=blaster
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np  # noqa: E402
from ndnsound import instruments as ins, drums as dr, fx, export, core  # noqa: E402


def parse_val(v):
    for cast in (int, float):
        try:
            return cast(v)
        except ValueError:
            pass
    return {"true": True, "false": False}.get(v.lower(), v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["drum", "note", "chord", "fx"])
    ap.add_argument("name", help="drum lane / instrument / fx name")
    ap.add_argument("arg", nargs="?", help="note (C4) or chord (Am9)")
    ap.add_argument("--kit", default="boombap", choices=dr.KITS)
    ap.add_argument("--dur", type=float, default=1.5)
    ap.add_argument("--vel", type=float, default=0.85)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--param", action="append", default=[], help="key=value for fx")
    ap.add_argument("--reverb", type=float, default=0.0)
    ap.add_argument("-o", "--out", default="out")
    a = ap.parse_args()

    if a.kind == "drum":
        x = dr.voice(a.name, a.kit, a.vel)
        label = f"{a.kit}_{a.name}"
    elif a.kind == "note":
        x = ins.INSTRUMENTS[a.name](core.note_to_midi(a.arg), a.dur, a.vel)
        label = f"{a.name}_{a.arg}"
    elif a.kind == "chord":
        notes = core.parse_chord(a.arg, 4)
        parts = [ins.INSTRUMENTS[a.name](m, a.dur, a.vel) for m in notes]
        L = max(len(p) for p in parts)
        x = sum(np.pad(p, (0, L - len(p))) for p in parts)
        label = f"{a.name}_{a.arg}"
    else:
        params = dict(kv.split("=", 1) for kv in a.param)
        params = {k: parse_val(v) for k, v in params.items()}
        if a.seed is not None:
            params["seed"] = a.seed
        x = fx.FX[a.name](**params)
        label = "_".join([a.name] + [f"{v}" for v in params.values()])
    if a.reverb:
        x = core.reverb(x, a.reverb, 2.2)
    x = core.soft_limit(core.to_stereo(x) if np.ndim(x) == 1 else x, -1.0, 1.05)
    path = export.write_wav(os.path.join(a.out, f"{label}.wav".replace("#", "s").replace("/", "-")), x)
    print(path, export.stats(x))


if __name__ == "__main__":
    main()
