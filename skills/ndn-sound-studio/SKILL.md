---
name: ndn-sound-studio
description: Neural Deep Net Sound Studio — compose and render original, royalty-free music and sound design as WAV/MP3 with a built-in synth engine (grand piano, e-piano, 808s, pads, plucks, brass, boom-bap/trap/cyber/space drum kits, DJ scratches, robot/mech transformation stings, lasers, risers, warp jumps, rain and space ambience). Use whenever someone wants a beat, loop, instrumental, jingle, piano piece, sound effect, sample pack, game or video audio, or anything cyberpunk, sci-fi, space, robot, hip-hop, lofi, trap, DJ or scratch flavoured — even if they only say "make it sound cool", "I need audio for my reel" or "give me a sound for this".
---

# Neural Deep Net Sound Studio

A procedural studio: every sound is synthesized from scratch in numpy (no samples, no GPU), so the output is original and safe to publish. You direct it with a small JSON track spec or one-line CLI calls; the engine handles synthesis, arrangement, gain-staging, mixing and mastering.

Engine lives in `scripts/` (needs `numpy`, `scipy`, `matplotlib`; `ffmpeg` for MP3). Run everything from that folder, writing outputs to the working directory, never into the skill folder.

## Pick the mode

| The ask | Mode | Command |
|---|---|---|
| A beat, track, loop, instrumental, jingle, background music | **Track** | write a spec → `python render.py spec.json -o out/` |
| One sound: a kick, a laser, a transformation, a scratch, a piano chord | **One-shot** | `python oneshot.py fx transform --seed 3 -o out/` |
| A kit / sample pack / "sounds for my game" | **Pack** | `python make_pack.py --theme space --zip -o out/` |
| "Show me what it can do" | **Presets** | `python render.py --list`, then `--preset <name>` |
| A sound the synth can't make, described in words, or "use my ElevenLabs/Stability/… key" | **Your own API** | `python generate.py "prompt" --seconds 4 -n 3 -o out/` |
| Their own audio file in a track, or played as an instrument | **Sample** | `"type": "sample", "file": …` or `"instrument": "sampler"` |

Mixed asks (e.g. "a launch-video track with a robot transform at the start") are a Track with `fx` tracks inside it.

## Track workflow

1. **Read the brief for vibe, use and length.** Map the vibe with `references/sound-cookbook.md` (tempo, swing, scale, kit, instruments, master settings per genre). Where it'll be used matters: a 15–30 s reel wants the hook within 2 bars; a game or menu loop wants `"loop": true` (the engine folds the reverb tail back onto bar 1 so it repeats without a gap or click); a trailer wants a riser → impact → drop.
2. **Copy the closest preset** from `presets/` into the working directory and edit it — presets are balanced and tested, which is faster and safer than writing from blank. Full schema: `references/spec-format.md`.
3. **Arrange, don't loop.** Use `from_bar`/`to_bar` to build intro → drop → break → outro; add fills every 4 bars and ear-candy (scratch, laser, robot blips) at phrase ends. A flat 16-bar loop sounds like a demo, an arranged one sounds like a record.
4. **Bar count from duration:** `bars ≈ seconds × bpm / 240`. 30 s at 90 bpm ≈ 11–12 bars; round to a multiple of 4 when you can.
5. **Render:** `python render.py spec.json -o out/` (add `--stems` when the person produces or edits; `--seed N` for a fresh variation of melodies and humanizing). 16 bars render in roughly 5–25 s.
6. **Check before you hand it over.** The render prints `peak_dbfs`, `rms_dbfs`, `crest_db` and `clipped_samples`; then `Read` the spectrogram card PNG it writes. Look for: zero clipped samples, peak ≈ -1 dBFS, RMS roughly -12 to -19 dBFS, the intro/drop structure visible in the waveform, low end present but not a solid wall (bass + kick only), something happening above 5 kHz (hats, air). If a track is buried or too loud, change its `gain` (0.5–1.8; auto gain-staging already levels every track to its role) and re-render.
7. **Deliver:** send the MP3 (for listening) and the spectrogram card; send WAV/stems/spec when they'll produce with it. Say in one line what you made (tempo, key, structure) and offer one tweak ("darker", "more scratches", "60 s version").

## One-shots

```bash
python oneshot.py drum kick --kit trap            # kits: boombap trap cyber space
python oneshot.py note piano C3 --dur 4 --vel 0.7 --reverb 0.25
python oneshot.py chord epiano Fmaj7 --dur 3
python oneshot.py fx transform --seed 3 --param direction=up      # vehicle -> robot
python oneshot.py fx scratch --param style=transformer --param bpm=95 --param source=fresh
python oneshot.py fx laser --param kind=charge                     # zap blaster charge beam
python oneshot.py fx ui_beep --param kind=confirm                  # confirm select back hover error alert ping
python oneshot.py fx warp | impact | riser | robot_blips | telemetry | neon_rain | space_ambience
```
Make 3–4 seeds of any FX and let the person pick — variation is free and taste is theirs. Every WAV gets a tiny edge fade on export, so one-shots never click in a game engine.

**Packs** (`make_pack.py`, themes: cyberpunk, space, mech, boombap, trap) are WAV-only inside the folder (drums/, fx/, oneshots/, seamless 4-bar loops/), with the MP3 preview written next to the pack. Add anything the brief asks for that the theme lacks (extra UI beeps, longer menu loop via a `loop: true` spec) with `oneshot.py`/`render.py` into the same folder before zipping.

## Bring your own API (custom sounds from text)

People can connect their own text-to-audio API and describe any sound; the engine pulls it in and treats it like every other sound: placed in tracks, levelled by auto gain-staging, played chromatically through the `sampler`, or added to packs (`make_pack.py --ai "prompt"`).

1. **See what's connected:** `python generate.py --providers`. Built in: `elevenlabs` (ELEVENLABS_API_KEY; SFX up to 30 s, `--kind music` for songs), `stability` (STABILITY_API_KEY), `replicate` (REPLICATE_API_TOKEN, `--model owner/name`), `fal` (FAL_KEY, `--model`), `huggingface` (HF_TOKEN, `--model`), and `synth`, the offline fallback that maps the prompt onto the engine, so the workflow always runs.
2. **Any other API, with no code:** add it to `ndnsound.providers.json` (next to the spec, in the working folder, or `~/.ndnsound/`). Template fields `{prompt}` `{seconds}` `{seconds_int}` `{ms}` `{seed}` `{kind}`, keys as `${ENV_VAR}`, optional `form` instead of `json`, optional `poll` for async job APIs. Raw-audio, audio-URL and base64 responses are all detected. Example: `examples/providers.example.json` in the repo.
3. **Use it:** `generate.py` for one-offs and variations (`-n 3`); in a spec, `{"type": "neural", "prompt": "…", "seconds": 3, "at": [[5, 0]]}`, `"kind": "music"` + `"fit_bars": 8` for a bed, or `"repeat_every": 1` for a 1-bar loop. A melodic one-shot becomes an instrument with `{"instrument": "sampler", "params": {"prompt": "…", "root": "C5"}}` or `"params": {"file": "my_sound.wav", "root": "C4"}`.

Keys handling — this matters because keys are money and secrets: keys are read only from environment variables, never put in specs, command lines, chat replies, files or commits. If someone pastes a key into chat, don't echo it back; tell them to set it as an environment variable (or in their own untracked `.env`) and suggest rotating it. Results are cached by prompt (`~/.cache/ndnsound`), so re-rendering doesn't bill again; mention cost before running large batches. If a provider errors, show its message, and offer the `synth` fallback or another connected provider. AI layers follow the provider's licence terms; say which parts of a deliverable are AI-generated and by which provider, and don't prompt them for a copyrighted song or a franchise's signature sound either.

## Branding (Neural Deep Net)

Everything this studio makes is a Neural Deep Net piece: MP3s are tagged artist "Neural Deep Net", album "Neural Deep Net Sound Studio", comment "Designed by Neural Deep Net · neuraldeep.net"; cards and pack READMEs carry the same line. Keep file names prefixed `NDN_` for packs. If the person has an official logo file, place it on covers; don't invent a logo.

## Originality

Never recreate a specific copyrighted song, melody, famous sample, or a franchise's signature sound (a particular movie's robot-transformation sound, a studio sting). "Transformers-style", "Blade-Runner vibe" or "like DJ X" means our own design in that spirit — servos, gears and clanks; neon pads and rain; scratch techniques — and the franchise or artist name stays out of titles and tags. If someone asks for an exact copy, offer an original in the same mood instead.

## MCP server and live studio

- `scripts/mcp_server.py` exposes the studio to any MCP client (Claude Code/Desktop, Cursor, Codex, ChatGPT connectors): `list_presets`, `get_preset`, `spec_format`, `sound_cookbook`, `render_track`, `render_sound`, `list_providers`, `generate_sound`, `make_sample_pack`, `view_card`. Install: `claude mcp add ndn-sound-studio -- python <path>/scripts/mcp_server.py` (stdio) or `python mcp_server.py --http 8765`. Files land in `$NDNSOUND_OUT` (default `~/NDN Sound Studio`); `return_audio: true` attaches the MP3. When someone wants the studio in another AI app, point them here.
- The browser studio (`studio/index.html` in the repo, live at neuraldeepnet.github.io/ndn-sound-studio/studio/) is for playing by hand: keys, pads, step sequencer, scratch turntable, recording. Suggest it when someone wants to jam or perform rather than render.

## Going further

- **Custom sounds in code:** `from ndnsound import instruments, drums, fx, core, song, export` — every function returns numpy audio; `core.place()` mixes clips on a timeline, `core.reverb/delay/sidechain/gate_pattern/bitcrush` process them, `export.write_wav/to_mp3/spectrogram_card` deliver. Prefer extending a spec over hand-mixing.
- **Sharing:** the engine and presets are open source at github.com/NeuralDEEPnet/ndn-sound-studio.
