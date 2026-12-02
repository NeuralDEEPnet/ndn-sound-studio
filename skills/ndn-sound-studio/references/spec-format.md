# Track spec format

A track is one JSON file. `render.py my_track.json -o out/` turns it into a mixed, mastered WAV + MP3 + spectrogram card (and stems with `--stems`). Start from the nearest preset in `presets/` instead of a blank file — they are tested and balanced.

## Top level

| key | type | meaning |
|---|---|---|
| `title` | str | Track title (used in filenames, MP3 tags, card) |
| `genre` | str | Free text for tags/card |
| `bpm` | number | Tempo |
| `swing` | 0–0.5 | Delays every off-16th by this fraction of a 16th. 0.15–0.25 = boom-bap/lofi feel; 0 = electronic |
| `key`, `scale` | str | Used by the melody generator. Scales: major, minor, dorian, phrygian, lydian, mixolydian, harmonic_minor, pentatonic_minor, pentatonic_major, blues, hirajoshi, whole_tone |
| `bars` | int | Song length in 4/4 bars |
| `seed` | int | Global randomness (humanize, melodies). Change it for a new variation |
| `progression` | [chord] | Default chord list shared by chords/bass/arp/melody tracks |
| `bars_per_chord` | int | How long each chord lasts |
| `tracks` | [track] | See below |
| `master` | object | See below |
| `tail` | seconds | Silence/ring-out after the last bar (default 2.5) |
| `auto_gain` | bool | Auto gain-staging (default true). Leave on |
| `loop` | bool | Seamless loop: length is exactly `bars`, the ring-out tail is folded onto the start, no edge fades, no tape stop. Use for game/menu music and sample-pack loops |

Chord names: root `A–G` + optional `#`/`b` + quality, optional slash bass. Qualities: `"" m 7 maj7 m7 9 m9 maj9 m11 m13 13 maj13 7b9 7#9 7sus4 add9 madd9 m6/9 sus2 sus4 dim dim7 m7b5 aug 6 m6 5`. Examples: `Am9`, `Fmaj7`, `C#m`, `G7`, `C/E`.

## Patterns

Step strings, one character per 16th note (16 per bar), `|` separates bars that cycle:
`x` hit · `X` accent · `g` ghost · `o` medium · `.` rest. A 32-character bar switches that bar to a 1/32 grid (trap hat rolls).

```
"kick":  "x.....x...x.....|x.....x..x..x..."
"hat":   "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x.x.x.x.x.xxxxxxxx"
```

## Track types

Every track accepts: `name`, `gain` (relative, 1.0 = auto-levelled target), `pan` (-1…1), `from_bar`/`to_bar` (1-indexed, inclusive — use these to arrange intros, drops, breakdowns), `reverb` and `delay` (send amounts 0–1), `sidechain` (0–1 duck on every kick), `lp`/`hp` (Hz), `drive`, `chorus` (0–1), `crush` (bits), `gate` (step pattern, e.g. `"x.x.xx.x"`), `mute`, `params` (passed to the instrument/FX).

| type | key fields |
|---|---|
| `drums` | `kit`: boombap · trap · cyber · space. `pattern`: {lane: steps}. Lanes: kick snare clap hat ohat rim tom tomhi tomlo crash shaker perc. Optional `fill` {lane: steps} played every `fill_every` bars (default 4). `humanize` seconds (default 0.006) |
| `chords` | `instrument`, `octave` (default 4), `rhythm`: `"sustain"` or a step pattern (`"x.....x...x....."`, prefix `stabs:` optional), `vel`, `voicing`: `spread` (adds bass root an octave down, default) or `close`. Voices are auto voice-led |
| `bass` | `instrument` (808, sub, reese), `octave` (default 1), `pattern`, optional `notes`: semitone offsets cycled per hit, e.g. `[0,0,7,12]` |
| `arp` | `instrument` (pluck, bell…), `rate` 8/16/32 per bar, `mode` up · down · updown · random, `octaves`, `octave`, `vel` |
| `melody` | `instrument` + either `notes`: `[[note, start_beat, dur_beats, vel?], …]` (beats counted from the track's `from_bar`) or `generate`: {`range`: [low, high], `density` 0–1, `motif_bars`, `seed`} — the motif generator lands chord tones on strong beats and answers its own phrase |
| `fx` | `fx`: name (below), `params`, `at`: list of `[bar, beat]` (1-indexed bar, 0-indexed beat). `end_on: true` makes the sound END at that time (risers, charge-ups, warp) |
| `ambience` | `fx`: neon_rain · space_ambience · telemetry. Spans the track's bars automatically |
| `neural` (alias `audio`) | A sound from a connected text-to-audio API: `prompt`, `provider` (default auto, or top-level `provider`), `seconds`, `kind` sfx · music, `seed`, `options` (e.g. `{"model": "…"}`). Placement: `at`, `end_on`, `repeat_every` (bars), `fit_bars` (loop/trim to N bars), `semitones` (repitch). Auto-levelled as `fx` unless `role` says otherwise (e.g. `"role": "ambience"`) |
| `sample` | The person's own file: `file` (any format ffmpeg reads; relative to the spec), same placement fields as `neural` |

Instruments: `sampler` (params: `file` or `prompt` + `provider`/`seconds`/`seed`, `root` note the sound plays at, `oneshot`, `release` — pitches any sound across the keyboard), `piano` (params: bright, pedal), `epiano`/`rhodes` (tremolo), `bell`, `pad` (color: neon · space · warm), `pluck` (reso), `lead` (vibrato), `808` (distort), `reese`, `sub`, `upright`/`bass` (jazz upright), `cowbell` (phonk, decay), `brass`/`horn`, `vox`/`choir` (vowel: ah · oo · eh · oh).

FX names and params:
- `scratch` — style: baby · chirp · transformer · flare · tear · stab · crab · scribble; bpm; beats; source: ahh · fresh · yeah · horn · stab · breakbeat; seed; intensity
- `scratch_routine` — bpm, styles [list], beats_each, source
- `transform` / `mech_transform` — seconds, seed, direction up (vehicle→robot) · down, heavy 0–1.5
- `robot_blips` — seconds, seed
- `laser` — kind: zap · blaster · charge · beam
- `riser`, `downlifter` — seconds · `impact` — size · `warp` — seconds
- `telemetry`, `space_ambience` (key), `neon_rain` (intensity) — seconds
- `ui_beep` — kind: confirm · select · back · hover · error · alert · ping

## Master

| key | default | meaning |
|---|---|---|
| `reverb_seconds`, `reverb_damp`, `shimmer` | 2.4, 6000, false | Shared reverb bus (shimmer = octave sparkle, space) |
| `delay_time`, `delay_feedback` | 0.75 beats, 0.45 | Ping-pong delay bus |
| `lofi` | 0 | 0–1: tape wow, low-pass, mild crush |
| `vinyl` | 0 | 0–1: crackle, hiss, rumble |
| `glitch` | 0 | 0–1: random stutter repeats |
| `tape_stop`, `tape_stop_seconds` | false, 1.0 | Turntable power-down ending |
| `glue` | 1.3 | Bus saturation; 1.6–2.0 = louder, more aggressive |
| `limit_db` | -1.0 | Final peak ceiling |
