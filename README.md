<p align="center"><img src="assets/banner.svg" alt="Neural Deep Net Sound Studio" width="100%"></p>

# Neural Deep Net Sound Studio

**Original, royalty-free music and sound design from pure code.** Grand piano, e-piano, 808s, neon pads, plucks, brass, boom-bap/trap/cyber/space drum kits, a real turntable scratch model, robot/mech transformation stings, lasers, warp jumps, rain and deep-space ambience. Everything is rendered to WAV/MP3 by a pure-Python synth engine (numpy + scipy). No samples, no GPU and no third-party audio are involved.

It ships as a **Claude skill**: you say "make me a cyberpunk lofi beat with scratches for my reel" and Claude writes the track spec, renders it, checks the mix and hands back the MP3.

Created and maintained by **[Neural Deep Network Ltd](https://neuraldeep.net)** · Malta / Dublin.

## 🎧 Demos

▶ **[Listen in the browser](https://neuraldeepnet.github.io/ndn-sound-studio/)**, or open the files in [`examples/`](examples/):

| Track | Vibe | |
|---|---|---|
| [Neon Rain](examples/neon_rain.mp3) | Cyberpunk lofi hip-hop: dusty piano, rain, chirp and transformer scratches | 88 BPM · A minor |
| [Turntable Session](examples/turntable_session.mp3) | Golden-era boom bap: piano loop, horn stabs, full 8-technique scratch routine, tape stop | 92 BPM · C minor |
| [Midnight Keys](examples/midnight_keys.mp3) | Piano trap: grand piano topline, sliding 808s, 1/32 hat rolls | 140 BPM · C# minor |
| [Neo-Tokyo Drive](examples/neo_tokyo_drive.mp3) | Cyberpunk synthwave: sidechained plucks, neon pads, reese, hirajoshi lead | 112 BPM · F# |
| [Mech Uprising](examples/mech_uprising.mp3) | Robot-transformation trailer beat: servos, clanks, impact drop, brass, glitch | 140 BPM · E phrygian |
| [Orbital Drift](examples/orbital_drift.mp3) | Deep-space ambient: shimmer pads, glass bells, telemetry, warp into a soft pulse | 72 BPM · D dorian |

<p align="center"><img src="examples/neon_rain.png" alt="Neon Rain spectrogram card" width="90%"></p>

## Install

**Claude app (claude.ai, desktop, mobile):** download [`dist/ndn-sound-studio.skill`](dist/ndn-sound-studio.skill) and add it from your skills settings, or choose *Save skill* when it appears in a chat.

**Claude Code**
```bash
/plugin marketplace add NeuralDEEPnet/ndn-sound-studio
/plugin install ndn-sound-studio@neuraldeep-sound
```
Or copy `skills/ndn-sound-studio/` into `~/.claude/skills/`.

**Plain Python (no Claude needed)**
```bash
pip install -r requirements.txt          # numpy scipy matplotlib (+ ffmpeg for MP3)
cd skills/ndn-sound-studio/scripts
python render.py --list
python render.py --preset neon_rain_boombap -o out/ --stems
python oneshot.py fx transform --seed 3 -o out/
python oneshot.py fx scratch --param style=transformer --param bpm=95 -o out/
python make_pack.py --theme cyberpunk --zip -o packs/
```

## 🔌 Bring your own API — synthesize anything you can describe

Connect your own text-to-audio key and the studio turns prompts into sounds it can mix, loop, pitch and pack, next to its built-in synths.

```bash
export ELEVENLABS_API_KEY=...        # or STABILITY_API_KEY, REPLICATE_API_TOKEN, FAL_KEY, HF_TOKEN
python generate.py --providers                                   # what's connected
python generate.py "heavy robot arm unfolding, hydraulic hiss" --seconds 4 -n 3
python generate.py "dark cyberpunk lofi with rain" --kind music --seconds 30
python generate.py "glass harp note" --as-instrument --root C5   # a playable sampler
python make_pack.py --theme mech --ai "piston hiss" --ai "robot footstep"
```

In a track spec:

```json
{"type": "neural", "prompt": "metal door slams in a huge hangar", "seconds": 3, "at": [[5, 0]]},
{"type": "melody", "instrument": "sampler", "params": {"prompt": "glass harp note", "root": "C5"}, "generate": {"density": 0.3}},
{"type": "sample", "file": "my_vocal_chop.wav", "at": [[3, 2]]}
```

- **Any API, no code:** describe the request in `ndnsound.providers.json` (URL, headers with `${ENV_KEYS}`, body template with `{prompt}` `{seconds}` `{ms}` `{seed}`, optional async polling). Raw audio, audio URLs and base64 responses are all handled. See [`examples/providers.example.json`](examples/providers.example.json).
- **Keys stay secret:** they're read only from environment variables, never from specs, CLI flags or files.
- **Pay once:** results are cached by prompt, so re-renders don't call the API again.
- **Always works:** with no key, the offline `synth` provider maps the prompt onto the built-in engine.
- **Your own files:** anything ffmpeg can read can go into a track as a `sample`, or across the keyboard with the `sampler`.

AI-generated layers follow the licence terms of the provider you use.

## What's inside

| Module | Sounds |
|---|---|
| `instruments.py` | `piano` (inharmonic partials, 1–3 detuned strings, two-stage decay, hammer knock, soundboard), `epiano`, `bell`, `pad` (neon / space / warm), `pluck`, `lead`, `808`, `reese`, `sub`, `brass`, `vox` (formant choir) |
| `drums.py` | kick, snare, clap, hats, open hat, rim, toms, crash, shaker, glitch perc, in four kits: **boombap · trap · cyber · space** |
| `fx.py` | **scratch** (baby, chirp, transformer, flare, tear, stab, crab, scribble on a turntable model), **mech transform** (servos, gear ratchets, metal clanks, hydraulics, lock impact), robot blips, lasers (zap, blaster, charge, beam), riser/downlifter, impact, warp jump, telemetry, space ambience, neon rain, glitch, tape stop |
| `song.py` | JSON track spec → arranged, auto gain-staged, sidechained, reverb/delay-bussed, mastered stereo mix and stems. Includes voice-led chords, arps, and a motif melody generator that lands chord tones on strong beats |
| `neural.py` | Bring-your-own-API generation: ElevenLabs, Stability, Replicate, fal, Hugging Face, any custom HTTP API, or the offline `synth` fallback, with caching, decoding and the `sampler` |
| `export.py` | WAV/MP3 with Neural Deep Net tags, plus the neon spectrogram card |

Write your own tracks with the spec format in [`skills/ndn-sound-studio/references/spec-format.md`](skills/ndn-sound-studio/references/spec-format.md). Genre recipes are in [`sound-cookbook.md`](skills/ndn-sound-studio/references/sound-cookbook.md).

```json
{
  "title": "My Beat", "bpm": 88, "swing": 0.18, "key": "A", "scale": "minor", "bars": 8,
  "progression": ["Am9", "Fmaj7", "Dm9", "E7"],
  "tracks": [
    {"type": "chords", "instrument": "piano", "reverb": 0.35},
    {"type": "drums", "kit": "boombap", "pattern": {"kick": "x.....x...x.....", "snare": "....x.......x...", "hat": "x.x.x.x.x.x.x.x."}},
    {"type": "bass", "instrument": "sub", "octave": 2, "pattern": "x.....x...x....."},
    {"type": "fx", "fx": "scratch", "params": {"style": "chirp"}, "at": [[4, 2]]}
  ],
  "master": {"lofi": 0.4, "vinyl": 0.3}
}
```

## How we test it

An AudioSet audio classifier (MIT AST) gives an outside opinion on whether sounds read as what they claim to be. In our runs it labelled the scratches *Scratching (performance technique)*, the rain *Rain / Raindrop*, the impact *Explosion / Bang* and one mech transform *Mechanisms / Ratchet / Gears*, and it heard *Piano / Keyboard* in the lofi mix. Test prompts with graders live in `skills/ndn-sound-studio/evals/`.

## Originality & licence

All audio is generated by this code, so what you render is yours to use. We don't recreate copyrighted songs, famous samples or franchise sound effects, and "transformation" sounds here are our own mechanical design. Code is under the MIT licence.

---
<sub>designed by Neural Deep Net · <a href="https://neuraldeep.net">neuraldeep.net</a></sub>
