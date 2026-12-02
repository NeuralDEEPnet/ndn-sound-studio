#!/usr/bin/env python3
"""Neural Deep Net Sound Studio — MCP server.

Lets Claude, ChatGPT, Cursor, Codex or any MCP client compose tracks, render one-shots,
generate sounds through your own API key and build sample packs.

  pip install numpy scipy matplotlib "mcp"         # + ffmpeg for MP3
  claude mcp add ndn-sound-studio -- python /path/to/scripts/mcp_server.py
  python mcp_server.py --http 8765                 # streamable HTTP instead of stdio

Files are written to $NDNSOUND_OUT (default ~/NDN Sound Studio). Tools return file paths,
loudness stats and, if asked, the MP3 itself as audio content.
"""
import contextlib
import json
import os
import sys
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:  # MCP Python SDK 2.x
    from mcp.server.mcpserver import MCPServer as _Server
    from mcp.server.mcpserver import Audio, Image
except ImportError:  # 1.x
    from mcp.server.fastmcp import FastMCP as _Server
    from mcp.server.fastmcp.utilities.types import Image
    Audio = None

from ndnsound import song, export, core, fx, drums, instruments as ins, neural  # noqa: E402
import make_pack  # noqa: E402

OUT = os.path.expanduser(os.environ.get("NDNSOUND_OUT", "~/NDN Sound Studio"))
PRESETS = os.path.join(HERE, "..", "presets")
REFS = os.path.join(HERE, "..", "references")

server = _Server(
    "ndn-sound-studio",
    instructions=(
        "Neural Deep Net Sound Studio: original, royalty-free music and sound design. "
        "For a track, call list_presets, take the closest preset with get_preset, edit it, then render_track. "
        "Read spec_format for the schema and sound_cookbook for genre recipes. "
        "Use render_sound for single drums/notes/chords/FX, generate_sound for prompts through the user's own "
        "text-to-audio API (list_providers shows what's connected), make_sample_pack for kits. "
        "Never put API keys in specs or arguments; keys come from the server's environment. "
        "Don't recreate copyrighted songs or franchise sound effects."),
)


@contextlib.contextmanager
def _quiet():
    """stdout is the MCP channel on stdio — route engine prints to stderr."""
    with contextlib.redirect_stdout(sys.stderr):
        yield


def _slug(s):
    return "".join(c.lower() if c.isalnum() else "_" for c in s).strip("_")[:48] or "untitled"


def _outdir(sub):
    d = os.path.join(OUT, sub)
    os.makedirs(d, exist_ok=True)
    return d


def _with_audio(result, mp3_path, include):
    if include and Audio and mp3_path and os.path.exists(mp3_path):
        return [json.dumps(result, indent=1), Audio(path=mp3_path)]
    return result


@server.tool()
def list_presets() -> list:
    """List built-in track presets (name, tempo, key, vibe). Start new tracks from the closest one."""
    out = []
    for f in sorted(os.listdir(PRESETS)):
        if f.endswith(".json"):
            d = json.load(open(os.path.join(PRESETS, f)))
            out.append({"name": f[:-5], "title": d.get("title"), "bpm": d.get("bpm"),
                        "key": f"{d.get('key')} {d.get('scale')}", "genre": d.get("genre"), "description": d.get("description")})
    return out


@server.tool()
def get_preset(name: str) -> dict:
    """Return a preset's full track spec so it can be edited and passed to render_track."""
    return json.load(open(os.path.join(PRESETS, f"{name}.json")))


@server.tool()
def spec_format() -> str:
    """The track-spec schema: tracks, patterns, instruments, FX, master settings."""
    return open(os.path.join(REFS, "spec-format.md")).read()


@server.tool()
def sound_cookbook() -> str:
    """Genre recipes: tempo, swing, scales, kits, progressions, arrangement moves."""
    return open(os.path.join(REFS, "sound-cookbook.md")).read()


@server.tool()
def render_track(spec: dict | None = None, preset: str | None = None, seed: int | None = None,
                 bpm: float | None = None, stems: bool = False, return_audio: bool = False) -> object:
    """Render a full track to WAV + MP3 + spectrogram card. Pass a `spec` (see spec_format) or a `preset`
    name. `seed` gives a fresh variation; `stems` also writes one WAV per track; `return_audio` attaches the MP3."""
    if spec is None:
        if not preset:
            raise ValueError("Pass a spec or a preset name")
        spec = get_preset(preset)
    if seed is not None:
        spec["seed"] = seed
    if bpm:
        spec["bpm"] = bpm
    title = spec.get("title", "untitled")
    d = _outdir("tracks")
    name = f"{_slug(title)}_{time.strftime('%Y%m%d-%H%M%S')}"
    t0 = time.time()
    with _quiet():
        mix, st = song.render_song(spec, stems=stems, verbose=False)
        wav = export.write_wav(os.path.join(d, f"{name}.wav"), mix, fade_edges=not spec.get("loop"))
        mp3 = export.to_mp3(wav, title, spec.get("genre", "Electronic"))
        card = export.spectrogram_card(mix, os.path.join(d, f"{name}.png"), title,
                                       f"{spec['bpm']} BPM · {spec.get('key', '')} {spec.get('scale', '')}")
        stem_files = [export.write_wav(os.path.join(d, f"{name}_stems", f"{_slug(k)}.wav"), v,
                                       fade_edges=not spec.get("loop")) for k, v in st.items()]
    json.dump(spec, open(os.path.join(d, f"{name}.spec.json"), "w"), indent=1)
    res = {"title": title, "wav": wav, "mp3": mp3, "card": card, "spec": os.path.join(d, f"{name}.spec.json"),
           "stems": stem_files, "stats": export.stats(mix), "render_seconds": round(time.time() - t0, 1)}
    return _with_audio(res, mp3, return_audio)


@server.tool()
def render_sound(kind: str, name: str, note: str | None = None, kit: str = "boombap", seconds: float = 1.5,
                 velocity: float = 0.85, params: dict | None = None, seed: int | None = None,
                 reverb: float = 0.0, return_audio: bool = False) -> object:
    """Render one sound to WAV/MP3.
    kind='drum'  name: kick snare clap hat ohat rim tom tomhi tomlo crash shaker perc   (kit: boombap trap cyber space)
    kind='note'  name: an instrument (piano epiano bell pad pluck lead 808 reese sub brass vox sampler), note: 'C4'
    kind='chord' name: an instrument, note: a chord name like 'Am9'
    kind='fx'    name: scratch scratch_routine transform robot_blips laser riser downlifter impact warp telemetry
                 space_ambience neon_rain ui_beep — with `params`, e.g. {"style": "chirp"} or {"kind": "charge"}"""
    params = dict(params or {})
    with _quiet():
        if kind == "drum":
            x = drums.voice(name, kit, velocity)
            label = f"{kit}_{name}"
        elif kind == "note":
            x = ins.INSTRUMENTS[name](core.note_to_midi(note), seconds, velocity, **params)
            label = f"{name}_{note}"
        elif kind == "chord":
            parts = [ins.INSTRUMENTS[name](m, seconds, velocity, **params) for m in core.parse_chord(note, 4)]
            L = max(len(p) for p in parts)
            import numpy as np
            x = sum(np.pad(p, (0, L - len(p))) for p in parts)
            label = f"{name}_{note}"
        elif kind == "fx":
            if seed is not None:
                params["seed"] = seed
            x = fx.FX[name](**params)
            label = "_".join([name] + [str(v) for v in params.values()])
        else:
            raise ValueError("kind must be drum, note, chord or fx")
        if reverb:
            x = core.reverb(x, reverb, 2.2)
        x = core.soft_limit(core.to_stereo(x) if x.ndim == 1 else x, -1.0, 1.05)
        wav = export.write_wav(os.path.join(_outdir("sounds"), f"NDN_{_slug(label)}.wav"), x)
        mp3 = export.to_mp3(wav, label)
    return _with_audio({"wav": wav, "mp3": mp3, "stats": export.stats(x)}, mp3, return_audio)


@server.tool()
def list_providers() -> dict:
    """Which text-to-audio APIs are connected (keys present in the server environment) and which one 'auto' picks."""
    return {"providers": neural.available(), "auto": neural.pick_provider(),
            "how_to_connect": "Set ELEVENLABS_API_KEY / STABILITY_API_KEY / REPLICATE_API_TOKEN / FAL_KEY / HF_TOKEN in the "
                              "server's environment, or add any HTTP API to ndnsound.providers.json. 'synth' is the offline fallback."}


@server.tool()
def generate_sound(prompt: str, seconds: float = 4.0, provider: str = "auto", kind: str = "sfx",
                   variations: int = 1, seed: int = 0, model: str | None = None, return_audio: bool = False) -> object:
    """Synthesize a sound from a text description through the user's own connected API
    (ElevenLabs, Stability, Replicate, fal, Hugging Face, any custom API) or the offline engine.
    kind 'music' asks music-capable providers for a song/bed. Results are cached by prompt."""
    name = neural.pick_provider(provider)
    files, last_mp3 = [], None
    with _quiet():
        for i in range(max(1, min(variations, 8))):
            x = neural.generate(prompt, seconds, name, kind=kind, seed=seed + i, **({"model": model} if model else {}))
            x = core.soft_limit(x, -1.0, 1.05)
            wav = export.write_wav(os.path.join(_outdir("ai"), f"NDN_ai_{_slug(prompt)}_{name}_{seed + i}.wav"), x)
            last_mp3 = export.to_mp3(wav, prompt)
            files.append({"wav": wav, "mp3": last_mp3, "stats": export.stats(x)})
    res = {"provider": name, "prompt": prompt, "files": files,
           "note": "AI layer from your provider — its licence terms apply." if name != "synth" else
                   "Offline engine approximation (no API connected)."}
    return _with_audio(res, last_mp3, return_audio)


@server.tool()
def make_sample_pack(theme: str, ai_prompts: list[str] | None = None, seed: int = 0, zip: bool = True) -> dict:
    """Build a themed, royalty-free WAV sample pack (drums, FX, one-shots, seamless 4-bar loops, demo, cover).
    theme: cyberpunk, space, mech, boombap, trap. ai_prompts adds sounds from the connected API."""
    a = types.SimpleNamespace(theme=theme, out=_outdir("packs"), zip=zip, seed=seed, ai=ai_prompts or [],
                              ai_seconds=3.0, provider="auto")
    with _quiet():
        return make_pack.build_pack(a)


@server.tool()
def view_card(path: str) -> object:
    """Return a spectrogram card PNG (from render_track) as an image so the structure can be checked visually."""
    return Image(path=path)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--http":
        server.run("streamable-http", port=int(sys.argv[2]))  # local only (127.0.0.1) by default
    else:
        server.run()
