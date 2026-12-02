# Sound cookbook — genre recipes

Use these as starting points when a brief names a vibe rather than parameters. Each row maps to a preset you can copy.

| Vibe | BPM | Swing | Key / scale | Kit | Core instruments | Master | Preset |
|---|---|---|---|---|---|---|---|
| Lofi / cyberpunk hip-hop | 80–92 | 0.15–0.22 | minor, dorian | boombap | piano or epiano chords (m9, maj7), sub bass, bell topline, rain | lofi 0.3–0.5, vinyl 0.2–0.4 | neon_rain_boombap |
| Golden-era boom bap | 88–96 | 0.2–0.25 | minor | boombap | piano stabs, horn stabs, 808 low, scratch routine | lofi 0.2, vinyl 0.2, tape_stop | turntable_session |
| Piano trap | 130–150 (half-time) | 0 | minor | trap | sustained piano + generated piano topline, 808 with `notes` slides, 1/32 hat rolls | glue 1.4 | midnight_keys_trap |
| Cyberpunk synthwave | 100–118 | 0 | hirajoshi, minor, phrygian | cyber | neon pads (sidechain 0.5–0.6), pluck arp updown + delay, reese, lead | glue 1.4 | neo_tokyo_drive |
| Mech / robot trailer | 130–150 | 0 | phrygian, harmonic_minor | cyber | transform sting intro, impact on the drop, reese, brass stabs, robot blips | glitch 0.2–0.3, glue 1.6 | mech_uprising |
| Liquid drum & bass | 170–176 | 0 | minor | trap (tight) | two-step breaks, reese, rhodes stabs, space pad, choir topline | glue 1.5 | liquid_circuit_dnb |
| Phonk | 130–145 | 0 | phrygian | trap | cowbell melody (`cowbell`), heavily distorted 808 (`distort` 3), crushed "yeah" vox stabs, rolling hats | lofi 0.3, glue 2.0 | drift_phonk |
| Synthwave / outrun | 95–110 | 0 | minor | cyber | 8th-note octave bass (`notes: [0,12]`), gated-reverb snare (reverb 0.35), neon pads, up-arp, lead | glue 1.5 | night_drive_2087 |
| Sci-fi trailer | 80–100 | 0 | harmonic_minor | space | brass braams (octave 2, drive 2.5), war toms, riser → impact, choir (`vox`), telemetry, warp out | shimmer, glue 1.6 | starfall_protocol |
| Chillhop jazz | 78–90 | 0.22–0.28 | dorian | boombap | rhodes ii–V–I (m9, 13, 7b9, maj9), `upright` bass walking (`notes: [0,7,12,7]`), piano solo, breakbeat tear scratch | lofi 0.4, vinyl 0.35, tape_stop | late_night_jazz_bytes |
| Deep space ambient | 60–80 | 0 | dorian, lydian, whole_tone | space (late, soft) | space ambience bed, epiano/pad, bells with long delay, warp into the pulse | reverb 4–5 s, shimmer | orbital_drift |

## Arrangement moves that make it feel produced
- **Intro without drums** (bars 1–2 or 1–4), then drop the kit with an `impact` on bar 1 of the drop and a `riser` with `end_on` right before it.
- **Every 4th bar a fill** (`fill` + `fill_every`), and a scratch, laser or robot-blip ear-candy on beat 2–3 of the last bar of a phrase.
- **Sidechain** pads and arps to the kick (0.4–0.6) for cyberpunk/synthwave pump; keep it ≤0.2 on piano.
- **Pan** hats/percs a little (built in), arps -0.2, bells +0.3, keep kick/bass/snare centre.
- **End** with `tape_stop` (hip-hop) or a long reverb tail (`tail`: 4–6) for space.

## Chord progressions that work
- Sad lofi: `Am9 Fmaj7 Dm9 E7` · `Dm9 G7 Cmaj7 Am7` · `Fmaj7 Em7 Dm7 Cmaj7`
- Boom bap: `Cm9 Abmaj7 Fm9 G7` · `Am7 Dm7 Am7 E7`
- Trap piano: `C#m Amaj7 E B` · `Am F C G`
- Cyberpunk: `F#m Dmaj7 Bm7 C#m` · `Em C D Bm` (phrygian colour: add `Fmaj7` over E)
- Space: `Dm9 Bbmaj7 Fmaj7 Cadd9` · `Cmaj7 D/C Cmaj7 Bm7` (lydian float)

## Scratching vocabulary
baby (plain back-and-forth) · chirp (fader closes at the end of each stroke) · transformer (slow strokes, fast fader taps — the robotic stutter) · flare (fader clicks off mid-stroke) · tear (stroke broken in two) · stab (fast push, fader only on the push) · crab (four-finger fader ripple) · scribble (tiny fast tremolo). Sources: `ahh` (formant vocal), `fresh` (two-syllable vox), `yeah` (hype shout), `horn`, `stab`, `breakbeat` (kick–snare chop).

## Originality rules
Everything is synthesized, so output is original and royalty-free — keep it that way. Do not try to recreate a specific copyrighted song, riff, hook, famous sample, or a franchise's signature sound effect (e.g. a particular film's robot-transformation sound or a studio's logo sting). "Transformers-style" means *our own* mechanical transformation design: servos, gears, clanks, hydraulics, a heavy lock. Describe the vibe; never name the franchise in titles or tags.
