<p align="center"><img src="assets/banner.svg" alt="Neural Deep Net Sound Studio" width="100%"></p>

# Neural Deep Net Sound Studio

**Original, royalty-free music and sound design from pure code.** Grand piano, e-piano, 808s, neon pads, plucks, brass, boom-bap/trap/cyber/space drum kits, a real turntable scratch model, robot/mech transformation stings, lasers, warp jumps, rain and deep-space ambience. Everything is rendered to WAV/MP3 by a pure-Python synth engine (numpy + scipy). No samples, no GPU and no third-party audio are involved.

It ships as a **Claude skill**: you say "make me a cyberpunk lofi beat with scratches for my reel" and Claude writes the track spec, renders it, checks the mix and hands back the MP3.

Created and maintained by **[Neural Deep Network Ltd](https://neuraldeep.net)** · Malta / Dublin.

## 🎹 Live studio in your browser

**[Open the live studio →](https://neuraldeepnet.github.io/ndn-sound-studio/studio/)** It has a grand piano and 6 more instruments you can play from your computer keyboard, 16 drum and FX pads (including a fresh mech transformation on every hit), a 16-step beat machine with chord progressions and swing, and a scratch turntable you drag by hand, with a crossfader and auto baby/chirp/transformer/flare moves. It also records your session. It runs on plain Web Audio, with no install and no samples.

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
| [Liquid Circuit](examples/liquid_circuit.mp3) | Liquid drum & bass: two-step breaks, rolling reese, rhodes, choir | 174 BPM · F minor |
| [Drift Phonk](examples/drift_phonk.mp3) | Phonk: cowbell melody, crushed 808s, vox stabs, rolling hats | 140 BPM · C# phrygian |
| [Night Drive 2087](examples/night_drive_2087.mp3) | Outrun synthwave: octave bass, gated snare, neon lead & arps | 100 BPM · A minor |
| [Starfall Protocol](examples/starfall_protocol.mp3) | Sci-fi trailer: braams, war drums, riser → impact, choir | 90 BPM · D harmonic minor |
| [Late Night Jazz Bytes](examples/late_night_jazz_bytes.mp3) | Chillhop jazz: rhodes ii–V–I, upright bass, piano solo, vinyl | 84 BPM · C dorian |

<p align="center"><img src="examples/neon_rain.png" alt="Neon Rain spectrogram card" width="90%"></p>

## 🤖 MCP server: use the studio from any AI app

```bash
pip install -r requirements.txt "mcp"
claude mcp add ndn-sound-studio -- python /path/to/ndn-sound-studio/skills/ndn-sound-studio/scripts/mcp_server.py
# or, for any client that speaks streamable HTTP:
python skills/ndn-sound-studio/scripts/mcp_server.py --http 8765     # http://127.0.0.1:8765/mcp
```

Tools: `list_presets` · `get_preset` · `spec_format` · `sound_cookbook` · `render_track` · `render_sound` · `list_providers` · `generate_sound` · `make_sample_pack` · `view_card`. Renders land in `~/NDN Sound Studio` (or `$NDNSOUND_OUT`), and `return_audio: true` sends the MP3 straight back to the chat.

Claude Desktop / Cursor config:
```json
{"mcpServers": {"ndn-sound-studio": {"command": "python", "args": ["/path/to/skills/ndn-sound-studio/scripts/mcp_server.py"],
  "env": {"ELEVENLABS_API_KEY": "optional — your own key for generate_sound"}}}}
```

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
| `instruments.py` | `piano` (physical model tuned by a classifier-guided search: inharmonic partials, beating unison strings, two-stage decay, felt hammer, convolved soundboard, room), `upright`, `cowbell`, `epiano`, `bell`, `pad` (neon / space / warm), `pluck`, `lead`, `808`, `reese`, `sub`, `brass`, `vox` (formant choir) |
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

## How we tuned the piano

The grand piano is a physical model with 22 parameters: string inharmonicity, hammer hardness and strike position, unison detune, prompt and aftersound decay, soundboard body and room. We searched that space with the AudioSet audio classifier (MIT AST) as the judge, scoring how strongly it hears *Piano* and how little it hears *guitar / plucked string / mallet*. On held-out music the search never saw, the share of "piano" went from 0.3–30% to 69–81% (ballad 0.03 → 0.81, fast runs 0.30 → 0.69, bass octaves 0.003 → 0.78, jazz comping 0.006 → 0.77). The winning settings match real pianos: a darker felt hammer, long two-stage decay, real beating between strings, and a heavy wooden soundboard.

## How we test it

An AudioSet audio classifier (MIT AST) gives an outside opinion on whether sounds read as what they claim to be. In our runs it labelled the scratches *Scratching (performance technique)*, the rain *Rain / Raindrop*, the impact *Explosion / Bang* and one mech transform *Mechanisms / Ratchet / Gears*, and it heard *Piano / Keyboard* in the lofi mix. Test prompts with graders live in `skills/ndn-sound-studio/evals/`.

## Originality & licence

All audio is generated by this code, so what you render is yours to use. We don't recreate copyrighted songs, famous samples or franchise sound effects, and "transformation" sounds here are our own mechanical design. Code is under the MIT licence.

---
<sub>designed by Neural Deep Net · <a href="https://neuraldeep.net">neuraldeep.net</a></sub>
