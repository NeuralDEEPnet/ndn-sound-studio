#!/usr/bin/env python3
"""Render a track spec (JSON) or a built-in preset to WAV (+ MP3, stems, spectrogram card).

  python render.py --list
  python render.py --preset neon_rain_boombap -o out/
  python render.py my_track.json -o out/ --stems
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ndnsound import song, export  # noqa: E402

PRESET_DIR = os.path.join(HERE, "..", "presets")


def slug(s):
    return "".join(c.lower() if c.isalnum() else "_" for c in s).strip("_")


def main():
    ap = argparse.ArgumentParser(description="Neural Deep Net Sound Studio renderer")
    ap.add_argument("spec", nargs="?", help="path to a track spec JSON")
    ap.add_argument("--preset", help="name of a preset in presets/")
    ap.add_argument("--list", action="store_true", help="list presets")
    ap.add_argument("-o", "--out", default="out", help="output folder")
    ap.add_argument("--stems", action="store_true", help="also export one WAV per track")
    ap.add_argument("--no-mp3", action="store_true")
    ap.add_argument("--no-card", action="store_true", help="skip the spectrogram PNG")
    ap.add_argument("--seed", type=int, help="override the spec seed (new variation)")
    ap.add_argument("--bpm", type=float, help="override tempo")
    a = ap.parse_args()

    if a.list:
        for f in sorted(os.listdir(PRESET_DIR)):
            if f.endswith(".json"):
                d = json.load(open(os.path.join(PRESET_DIR, f)))
                print(f"{f[:-5]:28s} {d.get('bpm')} bpm  {d.get('key', '')} {d.get('scale', '')}  — {d.get('description', '')}")
        return
    path = a.spec or os.path.join(PRESET_DIR, f"{a.preset}.json")
    spec = json.load(open(path))
    os.environ.setdefault("NDNSOUND_SPEC_DIR", os.path.dirname(os.path.abspath(path)))
    if a.seed is not None:
        spec["seed"] = a.seed
    if a.bpm:
        spec["bpm"] = a.bpm
    title = spec.get("title", "untitled")
    name = slug(title) + (f"_s{a.seed}" if a.seed is not None else "")
    os.makedirs(a.out, exist_ok=True)
    print(f"▶ Rendering '{title}' — {spec['bpm']} bpm, {spec.get('bars', 8)} bars")
    t0 = time.time()
    mix, stems = song.render_song(spec, stems=a.stems)
    wav = export.write_wav(os.path.join(a.out, f"{name}.wav"), mix, fade_edges=not spec.get("loop"))
    files = [wav]
    if not a.no_mp3:
        mp3 = export.to_mp3(wav, title, spec.get("genre", "Electronic"))
        if mp3:
            files.append(mp3)
    if a.stems:
        for k, v in stems.items():
            files.append(export.write_wav(os.path.join(a.out, f"{name}_stems", f"{slug(k)}.wav"), v, fade_edges=not spec.get("loop")))
    if not a.no_card:
        sub = f"{spec['bpm']} BPM · {spec.get('key', '')} {spec.get('scale', '')} · {spec.get('genre', '')}"
        files.append(export.spectrogram_card(mix, os.path.join(a.out, f"{name}.png"), title, sub))
    st = export.stats(mix)
    print(f"✓ done in {time.time() - t0:.1f}s  {st}")
    for f in files:
        print("  ", f)
    json.dump({"title": title, "files": files, "stats": st}, open(os.path.join(a.out, f"{name}.json"), "w"), indent=2)


if __name__ == "__main__":
    main()
