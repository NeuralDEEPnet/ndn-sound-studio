#!/usr/bin/env python3
"""Build a themed, royalty-free sample pack: drum one-shots, FX, 4-bar loops (stems),
a full demo track, a spectrogram card and a README — zipped and ready to share.

  python make_pack.py --theme cyberpunk -o packs/
  python make_pack.py --theme space --zip
Themes: cyberpunk, space, mech, boombap, trap
"""
import argparse
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np  # noqa: E402
from ndnsound import drums as dr, fx, song, export, core, instruments as ins  # noqa: E402

THEMES = {
    "cyberpunk": {"kit": "cyber", "preset": "neo_tokyo_drive",
                  "fx": [("laser", {"kind": "zap"}), ("laser", {"kind": "charge"}), ("laser", {"kind": "beam"}),
                         ("robot_blips", {}), ("riser", {"seconds": 4}), ("impact", {}), ("neon_rain", {"seconds": 12})],
                  "keys": [("pluck", "F#4"), ("lead", "F#4"), ("pad", "F#3"), ("reese", "F#1")]},
    "space": {"kit": "space", "preset": "orbital_drift",
              "fx": [("warp", {}), ("ui_beep", {"kind": "confirm"}), ("ui_beep", {"kind": "select"}), ("ui_beep", {"kind": "back"}),
                     ("ui_beep", {"kind": "error"}), ("ui_beep", {"kind": "ping"}), ("telemetry", {"seconds": 6}), ("riser", {"seconds": 5}), ("downlifter", {"seconds": 3}),
                     ("laser", {"kind": "beam"}), ("space_ambience", {"seconds": 20, "key": "D"})],
              "keys": [("bell", "D5"), ("epiano", "D4"), ("pad", "D3"), ("sub", "D1")]},
    "mech": {"kit": "cyber", "preset": "mech_uprising",
             "fx": [("transform", {"seed": 3, "direction": "up"}), ("transform", {"seed": 9, "direction": "down"}),
                    ("transform", {"seed": 5, "seconds": 1.6, "heavy": 0.6}), ("robot_blips", {}), ("impact", {}),
                    ("laser", {"kind": "blaster"}), ("riser", {"seconds": 3})],
             "keys": [("brass", "E3"), ("reese", "E1"), ("lead", "E4")]},
    "boombap": {"kit": "boombap", "preset": "turntable_session",
                "fx": [("scratch", {"style": s, "bpm": 92, "beats": 2}) for s in ("baby", "chirp", "transformer", "flare", "tear", "crab")]
                + [("scratch_routine", {"bpm": 92})],
                "keys": [("piano", "C4"), ("brass", "C4"), ("vox", "D4"), ("808", "C1")]},
    "trap": {"kit": "trap", "preset": "midnight_keys_trap",
             "fx": [("riser", {"seconds": 3}), ("impact", {}), ("scratch", {"style": "transformer", "bpm": 140, "beats": 2})],
             "keys": [("piano", "C#4"), ("808", "C#1"), ("bell", "C#5")]},
}
LANES = ["kick", "snare", "clap", "hat", "ohat", "rim", "tomhi", "tomlo", "crash", "shaker", "perc"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--theme", required=True, choices=sorted(THEMES))
    ap.add_argument("-o", "--out", default="packs")
    ap.add_argument("--zip", action="store_true")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--ai", action="append", default=[], metavar="PROMPT",
                    help="add a sound generated from this prompt via your connected API (repeatable)")
    ap.add_argument("--ai-seconds", type=float, default=3.0)
    ap.add_argument("--provider", default="auto")
    build_pack(ap.parse_args())


def build_pack(a):
    """a: namespace with theme, out, zip, seed, ai, ai_seconds, provider. Returns summary dict."""
    th = THEMES[a.theme]
    root = os.path.join(a.out, f"NDN_{a.theme}_pack")
    shutil.rmtree(root, ignore_errors=True)
    files = []

    for lane in LANES:
        x = core.soft_limit(core.to_stereo(dr.voice(lane, th["kit"], 1.0)), -1.0, 1.05)
        files.append(export.write_wav(os.path.join(root, "drums", f"NDN_{a.theme}_{lane}.wav"), x))
    for i, (name, params) in enumerate(th["fx"]):
        p = dict(params)
        if "seed" not in p and name not in ("ui_beep", "neon_rain", "space_ambience", "telemetry", "riser", "downlifter", "scratch_routine", "robot_blips"):
            p["seed"] = a.seed + i
        x = core.soft_limit(fx.FX[name](**p), -1.0, 1.05)
        tag = "_".join(str(v) for k, v in params.items() if k in ("kind", "style", "direction")) or str(i)
        files.append(export.write_wav(os.path.join(root, "fx", f"NDN_{a.theme}_{name}_{tag}.wav"), x))
    for inst, note in th["keys"]:
        m = core.note_to_midi(note)
        x = core.soft_limit(core.to_stereo(ins.INSTRUMENTS[inst](m, 1.5, 0.85)), -1.0, 1.05)
        files.append(export.write_wav(os.path.join(root, "oneshots", f"NDN_{a.theme}_{inst}_{note.replace('#', 's')}.wav"), x))

    prov = None
    if a.ai:
        from ndnsound import neural
        prov = neural.pick_provider(a.provider)
        for i, prompt in enumerate(a.ai):
            x = core.soft_limit(neural.generate(prompt, a.ai_seconds, prov, seed=a.seed + i), -1.0, 1.05)
            name = "".join(c.lower() if c.isalnum() else "_" for c in prompt).strip("_")[:40]
            files.append(export.write_wav(os.path.join(root, "ai", f"NDN_{a.theme}_ai_{name}.wav"), x))
        print(f"  + {len(a.ai)} AI sounds via {prov}")

    spec = json.load(open(os.path.join(HERE, "..", "presets", f"{th['preset']}.json")))
    spec["seed"] = spec.get("seed", 0) + a.seed
    full, _ = song.render_song(spec, verbose=False)
    demo = export.write_wav(os.path.join(root, f"NDN_{a.theme}_demo_{spec['bpm']}bpm.wav"), full)
    files.append(demo)
    # MP3 preview lives NEXT TO the pack, so the pack itself stays WAV-only (game engines, DAWs)
    mp3 = export.to_mp3(demo, spec["title"] + " (demo)", spec.get("genre", ""))
    if mp3:
        shutil.move(mp3, os.path.join(a.out, os.path.basename(mp3)))
    export.spectrogram_card(full, os.path.join(root, "cover.png"), f"{a.theme} pack", f"{spec['bpm']} BPM · {spec.get('key')} {spec.get('scale')} · royalty-free")

    loop_spec = dict(spec, bars=4, loop=True)
    for t in loop_spec["tracks"]:
        t["from_bar"], t["to_bar"] = 1, 4
    _, stems = song.render_song(loop_spec, stems=True, verbose=False)
    loop_len = core.n_samples(4 * 4 * 60 / spec["bpm"])
    for k, v in stems.items():
        if np.max(np.abs(v)) < 1e-4:
            continue
        files.append(export.write_wav(os.path.join(root, "loops", f"NDN_{a.theme}_{k}_{spec['bpm']}bpm_4bar.wav"), v[:loop_len], fade_edges=False))

    with open(os.path.join(root, "README.txt"), "w") as f:
        f.write(f"NEURAL DEEP NET SOUND STUDIO — {a.theme.upper()} PACK\n")
        f.write("designed by Neural Deep Net · neuraldeep.net\n\n")
        f.write(f"Tempo {spec['bpm']} BPM · Key {spec.get('key')} {spec.get('scale')}\n")
        f.write("All sounds are synthesized from scratch by the NDN Sound Studio engine —\n")
        f.write("no third-party samples. Royalty-free for your productions.\n")
        if a.ai and prov != "synth":
            f.write("Files in ai/ were generated through a connected text-to-audio API; their\n")
            f.write("usage rights follow that provider's terms.\n")
        f.write("\n")
        for p in files:
            f.write(os.path.relpath(p, root) + "\n")
    print(f"✓ {len(files)} files in {root}")
    z = None
    if a.zip:
        z = shutil.make_archive(root, "zip", root)
        print("✓ zip:", z)
    return {"folder": root, "zip": z, "files": files, "cover": os.path.join(root, "cover.png"),
            "bpm": spec["bpm"], "key": f"{spec.get('key')} {spec.get('scale')}"}


if __name__ == "__main__":
    main()
