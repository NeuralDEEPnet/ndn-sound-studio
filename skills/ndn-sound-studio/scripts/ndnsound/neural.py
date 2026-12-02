"""Bring-your-own-API sound generation.

People connect their own text-to-audio API key and describe a sound in words. The
result comes back as engine audio that can be mixed into tracks, played as an
instrument (sampler) or dropped into a pack.

Built-in providers (key read from the environment, never from specs or files you share):

    elevenlabs   ELEVENLABS_API_KEY    sound effects (0.5-30 s) and music (kind="music", 3 s+)
    stability    STABILITY_API_KEY     Stable Audio 2.x text-to-audio
    replicate    REPLICATE_API_TOKEN   any Replicate audio model (default meta/musicgen)
    fal          FAL_KEY               any fal.ai audio model (default fal-ai/stable-audio)
    huggingface  HF_TOKEN              Hugging Face inference text-to-audio models
    synth        (no key)              offline fallback: maps the prompt onto the NDN synth engine

Any other HTTP API can be added without code in a providers file
($NDNSOUND_PROVIDERS, ./ndnsound.providers.json or ~/.ndnsound/providers.json):

    {"my-api": {"url": "https://example.com/v1/generate",
                "headers": {"Authorization": "Bearer ${MY_API_KEY}"},
                "json": {"prompt": "{prompt}", "duration": "{seconds}"}}}

The response may be raw audio, JSON with a URL to the audio, or JSON with base64 audio;
all three are detected automatically. Results are cached by prompt, so re-rendering a
track never pays for the same sound twice.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

import numpy as np

from .core import SR, to_stereo, note_to_midi

CACHE_DIR = os.environ.get("NDNSOUND_CACHE", os.path.join(os.path.expanduser("~"), ".cache", "ndnsound"))
UA = "NDN-Sound-Studio/1.1 (+https://github.com/NeuralDEEPnet/ndn-sound-studio)"


class ProviderError(RuntimeError):
    pass


# --------------------------------------------------------------------------
# HTTP + decoding helpers
# --------------------------------------------------------------------------
def _http(url, method="POST", headers=None, body=None, timeout=180):
    req = urllib.request.Request(url, data=body, method=method, headers={"User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(), r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        detail = e.read()[:400].decode("utf-8", "replace")
        raise ProviderError(f"{method} {url.split('?')[0]} -> HTTP {e.code}: {detail}") from None
    except urllib.error.URLError as e:
        raise ProviderError(f"Could not reach {url.split('?')[0]}: {e.reason}") from None


def _multipart(fields):
    boundary = "ndn" + hashlib.md5(str(time.time()).encode()).hexdigest()
    out = b""
    for k, v in fields.items():
        out += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
    out += f"--{boundary}--\r\n".encode()
    return out, f"multipart/form-data; boundary={boundary}"


def decode_audio(data: bytes):
    """Any audio bytes (mp3, wav, ogg, flac...) -> stereo float array at 44.1 kHz."""
    if not shutil.which("ffmpeg"):
        if data[:4] == b"RIFF":
            from scipy.io import wavfile
            import io
            sr, x = wavfile.read(io.BytesIO(data))
            x = x.astype(float) / (np.iinfo(x.dtype).max if x.dtype.kind == "i" else 1.0)
            if sr != SR:
                from scipy.signal import resample_poly
                x = resample_poly(x, SR, sr, axis=0)
            return to_stereo(x) if x.ndim == 1 else x[:, :2]
        raise ProviderError("ffmpeg is needed to decode compressed audio (install ffmpeg)")
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(data)
        src = f.name
    try:
        p = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                           capture_output=True, check=True)
    except subprocess.CalledProcessError as e:
        raise ProviderError(f"Response was not decodable audio: {e.stderr[:200]!r}") from None
    finally:
        os.unlink(src)
    x = np.frombuffer(p.stdout, dtype=np.float32).reshape(-1, 2).astype(float)
    if not len(x):
        raise ProviderError("Provider returned empty audio")
    return x


def _find_audio(obj):
    """Walk a JSON response for base64 audio or an audio URL."""
    urls, b64 = [], []

    def walk(o, key=""):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, k)
        elif isinstance(o, list):
            for v in o:
                walk(v, key)
        elif isinstance(o, str):
            if o.startswith("http"):
                urls.append((key, o))
            elif o.startswith("data:audio"):
                b64.append(o.split(",", 1)[1])
            elif key.lower() in ("audio", "audio_base64", "b64", "data", "audio_data") and len(o) > 200:
                b64.append(o)

    walk(obj)
    if b64:
        return base64.b64decode(b64[0])
    audio_ext = re.compile(r"\.(wav|mp3|flac|ogg|m4a|aac|opus)(\?|$)", re.I)
    ranked = sorted(urls, key=lambda kv: (not audio_ext.search(kv[1]), "url" not in kv[0].lower() and "audio" not in kv[0].lower()))
    if ranked:
        data, _ = _http(ranked[0][1], "GET")
        return data
    raise ProviderError(f"No audio found in response: {json.dumps(obj)[:300]}")


def _audio_from_response(data, ctype):
    if ctype.startswith("audio/") or ctype.startswith("application/octet-stream") or data[:4] in (b"RIFF", b"ID3\x03", b"ID3\x04", b"OggS", b"fLaC") or data[:2] == b"\xff\xfb":
        return data
    try:
        return _find_audio(json.loads(data))
    except json.JSONDecodeError:
        raise ProviderError(f"Unexpected response ({ctype}): {data[:200]!r}") from None


def _key(env):
    v = os.environ.get(env)
    if not v:
        raise ProviderError(f"Set {env} in your environment to use this provider")
    return v


# --------------------------------------------------------------------------
# Built-in providers. Each returns raw audio bytes.
# --------------------------------------------------------------------------
def _elevenlabs(prompt, seconds, kind="sfx", seed=0, **o):
    h = {"xi-api-key": _key("ELEVENLABS_API_KEY"), "Content-Type": "application/json"}
    if kind == "music":
        body = {"prompt": prompt, "music_length_ms": int(max(3, seconds) * 1000),
                "force_instrumental": o.get("instrumental", True)}
        url = "https://api.elevenlabs.io/v1/music"
    else:
        body = {"text": prompt, "duration_seconds": float(np.clip(seconds, 0.5, 30)),
                "prompt_influence": o.get("prompt_influence", 0.4)}
        if o.get("loop"):
            body["loop"] = True
        url = "https://api.elevenlabs.io/v1/sound-generation"
    data, ct = _http(url, headers=h, body=json.dumps(body).encode())
    return _audio_from_response(data, ct)


def _stability(prompt, seconds, kind="sfx", seed=0, **o):
    fields = {"prompt": prompt, "duration": int(np.clip(round(seconds), 1, 190)), "output_format": "wav",
              "model": o.get("model", "stable-audio-2.5")}
    if seed:
        fields["seed"] = seed
    body, ctype = _multipart(fields)
    h = {"Authorization": f"Bearer {_key('STABILITY_API_KEY')}", "Accept": "audio/*", "Content-Type": ctype}
    data, ct = _http("https://api.stability.ai/v2beta/audio/stable-audio-2/text-to-audio", headers=h, body=body)
    return _audio_from_response(data, ct)


def _replicate(prompt, seconds, kind="sfx", seed=0, **o):
    model = o.get("model", "meta/musicgen")
    inp = {"prompt": prompt, "duration": int(max(1, round(seconds))), **o.get("input", {})}
    h = {"Authorization": f"Bearer {_key('REPLICATE_API_TOKEN')}", "Content-Type": "application/json", "Prefer": "wait"}
    data, _ = _http(f"https://api.replicate.com/v1/models/{model}/predictions", headers=h,
                    body=json.dumps({"input": inp}).encode(), timeout=300)
    pred = json.loads(data)
    deadline = time.time() + 600
    while pred.get("status") not in ("succeeded", "failed", "canceled") and time.time() < deadline:
        time.sleep(3)
        data, _ = _http(pred["urls"]["get"], "GET", headers=h)
        pred = json.loads(data)
    if pred.get("status") != "succeeded":
        raise ProviderError(f"Replicate prediction {pred.get('status')}: {pred.get('error')}")
    return _find_audio({"output": pred["output"]})


def _fal(prompt, seconds, kind="sfx", seed=0, **o):
    model = o.get("model", "fal-ai/stable-audio")
    inp = {"prompt": prompt, "seconds_total": int(max(1, round(seconds))), **o.get("input", {})}
    h = {"Authorization": f"Key {_key('FAL_KEY')}", "Content-Type": "application/json"}
    data, ct = _http(f"https://fal.run/{model}", headers=h, body=json.dumps(inp).encode(), timeout=300)
    return _audio_from_response(data, ct)


def _huggingface(prompt, seconds, kind="sfx", seed=0, **o):
    model = o.get("model", "facebook/musicgen-small")
    h = {"Authorization": f"Bearer {_key('HF_TOKEN')}", "Content-Type": "application/json"}
    body = {"inputs": prompt, "parameters": {"max_new_tokens": int(seconds * 50), **o.get("parameters", {})}}
    data, ct = _http(f"https://router.huggingface.co/hf-inference/models/{model}", headers=h,
                     body=json.dumps(body).encode(), timeout=300)
    return _audio_from_response(data, ct)


# keyword -> engine sound, for the offline 'synth' provider
_SYNTH_MAP = [
    (r"transform|mech|robot arm|servo|gears?|unfold", lambda s, sd: _fx("mech_transform", seconds=max(1.5, s * 0.85), seed=sd)),
    (r"scratch|turntable|dj", lambda s, sd: _fx("scratch", style="transformer", beats=max(1, int(s * 1.5)), seed=sd)),
    (r"laser|blaster|zap|pew", lambda s, sd: _fx("laser", kind="blaster" if "blast" in _p else "zap", seed=sd)),
    (r"charge|power.?up", lambda s, sd: _fx("laser", kind="charge", seed=sd)),
    (r"warp|hyperspace|jump", lambda s, sd: _fx("warp_jump", seconds=s, seed=sd)),
    (r"rain|storm|drizzle", lambda s, sd: _fx("neon_rain", seconds=s, seed=sd)),
    (r"space|cosmic|nebula|drone|ambien", lambda s, sd: _fx("space_ambience", seconds=max(4, s), seed=sd)),
    (r"beep|ui|click|menu|notification", lambda s, sd: _fx("ui_beep", kind="confirm")),
    (r"riser|build.?up|swell", lambda s, sd: _fx("riser", seconds=s, seed=sd)),
    (r"impact|hit|boom|explosion|slam", lambda s, sd: _fx("impact", seed=sd)),
    (r"radio|telemetry|signal|computer", lambda s, sd: _fx("telemetry", seconds=s, seed=sd)),
]
_p = ""


def _fx(name, **kw):
    from . import fx
    return fx.FX[name](**kw)


def _synth(prompt, seconds, kind="sfx", seed=0, **o):
    """Offline fallback — no key, no network. Returns engine audio (not bytes)."""
    global _p
    _p = prompt.lower()
    for pat, make in _SYNTH_MAP:
        if re.search(pat, _p):
            return make(seconds, seed)
    return _fx("riser", seconds=seconds, seed=seed)


PROVIDERS = {"elevenlabs": (_elevenlabs, "ELEVENLABS_API_KEY"), "stability": (_stability, "STABILITY_API_KEY"),
             "replicate": (_replicate, "REPLICATE_API_TOKEN"), "fal": (_fal, "FAL_KEY"),
             "huggingface": (_huggingface, "HF_TOKEN"), "synth": (_synth, None)}


# --------------------------------------------------------------------------
# Custom HTTP providers from a JSON file
# --------------------------------------------------------------------------
def _provider_files():
    spec_dir = os.environ.get("NDNSOUND_SPEC_DIR")
    return [p for p in (os.environ.get("NDNSOUND_PROVIDERS"), "ndnsound.providers.json",
                        os.path.join(spec_dir, "ndnsound.providers.json") if spec_dir else None,
                        os.path.join(os.path.expanduser("~"), ".ndnsound", "providers.json")) if p and os.path.exists(p)]


def custom_providers():
    out = {}
    for path in reversed(_provider_files()):
        out.update({k: v for k, v in json.load(open(path)).items() if isinstance(v, dict) and not k.startswith("_")})
    return out


def _subst(obj, ctx):
    """Fill {prompt}/{seconds}/{seed}/{kind} and ${ENV_VAR} in a request template."""
    if isinstance(obj, dict):
        return {k: _subst(v, ctx) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_subst(v, ctx) for v in obj]
    if isinstance(obj, str):
        full = re.fullmatch(r"\{(\w+)\}", obj)
        if full and full.group(1) in ctx:  # keep numbers numeric
            return ctx[full.group(1)]
        s = re.sub(r"\$\{(\w+)\}", lambda m: _key(m.group(1)), obj)
        return re.sub(r"\{(\w+)\}", lambda m: str(ctx.get(m.group(1), m.group(0))), s)
    return obj


def _custom(cfg, prompt, seconds, kind="sfx", seed=0, **o):
    ctx = {"prompt": prompt, "seconds": seconds, "seconds_int": int(round(seconds)),
           "ms": int(seconds * 1000), "seed": seed, "kind": kind, **o}
    c = _subst(cfg, ctx)
    headers = dict(c.get("headers", {}))
    if "json" in c:
        body = json.dumps(c["json"]).encode()
        headers.setdefault("Content-Type", "application/json")
    elif "form" in c:
        body, headers["Content-Type"] = _multipart(c["form"])
    else:
        body = None
    data, ct = _http(c["url"], c.get("method", "POST"), headers, body, timeout=c.get("timeout", 300))
    if c.get("poll"):  # async APIs: {"poll": {"url": "{id_url}", "json_key": "status", "done": "succeeded"}}
        resp = json.loads(data)
        p = c["poll"]
        status_url = _dig(resp, p["url_path"]) if "url_path" in p else p["url"].format(**resp)
        deadline = time.time() + p.get("timeout", 600)
        while _dig(resp, p.get("status_path", "status")) not in p.get("done", ["succeeded", "completed", "COMPLETED"]):
            if time.time() > deadline:
                raise ProviderError("Timed out waiting for the custom provider")
            time.sleep(p.get("every", 3))
            data, ct = _http(status_url, "GET", headers)
            resp = json.loads(data)
        return _find_audio(resp)
    return _audio_from_response(data, ct)


def _dig(obj, path):
    for part in str(path).split("."):
        obj = obj[int(part)] if isinstance(obj, list) else obj.get(part) if isinstance(obj, dict) else None
    return obj


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------
def available():
    """{provider: ready?} — which providers can run right now."""
    out = {name: (env is None or bool(os.environ.get(env))) for name, (_, env) in PROVIDERS.items()}
    for name, cfg in custom_providers().items():
        envs = re.findall(r"\$\{(\w+)\}", json.dumps(cfg))
        out[name] = all(os.environ.get(e) for e in envs)
    return out


def pick_provider(preferred=None):
    if preferred and preferred != "auto":
        return preferred
    ready = available()
    for name in list(custom_providers()) + ["elevenlabs", "stability", "fal", "replicate", "huggingface"]:
        if ready.get(name):
            return name
    return "synth"


def generate(prompt: str, seconds: float = 4.0, provider: str = "auto", kind: str = "sfx",
             seed: int = 0, trim: bool = True, cache: bool = True, **opts):
    """Text -> stereo float audio at 44.1 kHz. kind: 'sfx' or 'music'."""
    name = pick_provider(provider)
    tag = json.dumps([name, prompt, round(seconds, 2), kind, seed, opts], sort_keys=True)
    key = hashlib.sha1(tag.encode()).hexdigest()[:16]
    path = os.path.join(CACHE_DIR, f"{key}.npy")
    if cache and os.path.exists(path):
        return np.load(path)
    customs = custom_providers()
    if name in customs:
        audio = decode_audio(_custom(customs[name], prompt, seconds, kind, seed, **opts))
    elif name in PROVIDERS:
        res = PROVIDERS[name][0](prompt, seconds, kind=kind, seed=seed, **opts)
        audio = res if isinstance(res, np.ndarray) else decode_audio(res)
        audio = to_stereo(audio) if audio.ndim == 1 else audio
    else:
        raise ProviderError(f"Unknown provider {name!r}. Known: {sorted(available())}")
    if trim:  # drop leading silence so it lands on the beat
        env = np.abs(audio).max(axis=1)
        on = np.argmax(env > env.max() * 0.02) if env.max() > 0 else 0
        audio = audio[max(0, on - int(0.003 * SR)):]
    if cache:
        os.makedirs(CACHE_DIR, exist_ok=True)
        np.save(path, audio)
    return audio


def load_sample(path: str):
    """A user's own audio file (any format ffmpeg reads) -> stereo float array.
    Relative paths resolve against the spec's folder."""
    spec_dir = os.environ.get("NDNSOUND_SPEC_DIR")
    if not os.path.isabs(path) and spec_dir and not os.path.exists(path):
        path = os.path.join(spec_dir, path)
    with open(path, "rb") as f:
        return decode_audio(f.read())


def pitch_shift(x, semitones: float):
    """Resample-based repitch (changes length, like a classic sampler)."""
    ratio = 2 ** (semitones / 12)
    n = int(len(x) / ratio)
    idx = np.arange(n) * ratio
    return np.stack([np.interp(idx, np.arange(len(x)), x[:, c]) for c in range(2)], axis=1)


def root_midi(root):
    return note_to_midi(root) if isinstance(root, str) else int(root)
