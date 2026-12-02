#!/usr/bin/env python3
"""Synthesize your own sounds from a text prompt through YOUR connected API.

  python generate.py --providers                       # which APIs are connected
  python generate.py "heavy robot arm unfolding, hydraulic hiss, metal lock" --seconds 4 -n 3
  python generate.py "dusty jazz piano chord stab" --provider stability --seconds 3
  python generate.py "dark cyberpunk lofi beat with rain" --kind music --seconds 30 --provider elevenlabs
  python generate.py "glass harp note" --as-instrument --root C5     # playable sampler preset

Keys come from the environment (ELEVENLABS_API_KEY, STABILITY_API_KEY, REPLICATE_API_TOKEN,
FAL_KEY, HF_TOKEN) or a custom providers file — never from the command line, so they never
end up in shell history, specs or the repo. With no key, the offline 'synth' provider maps
the prompt onto the built-in engine so it always works.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ndnsound import neural, export, core  # noqa: E402


def slug(s, n=48):
    return "".join(c.lower() if c.isalnum() else "_" for c in s).strip("_")[:n]


def main():
    ap = argparse.ArgumentParser(description="NDN Sound Studio — bring-your-own-API sound generation")
    ap.add_argument("prompt", nargs="?")
    ap.add_argument("--providers", action="store_true", help="list providers and whether they are connected")
    ap.add_argument("--provider", default="auto")
    ap.add_argument("--kind", default="sfx", choices=["sfx", "music"])
    ap.add_argument("--seconds", type=float, default=4.0)
    ap.add_argument("-n", "--variations", type=int, default=1)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--model", help="model id for replicate / fal / huggingface / stability")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--as-instrument", action="store_true", help="also write a sampler track snippet")
    ap.add_argument("--root", default="C4", help="note the generated sound plays at (for --as-instrument)")
    ap.add_argument("-o", "--out", default="out")
    a = ap.parse_args()

    if a.providers or not a.prompt:
        ready = neural.available()
        print("Provider       connected   how to connect")
        for name, ok in ready.items():
            env = neural.PROVIDERS.get(name, (None, None))[1]
            how = "built in, offline" if name == "synth" else f"export {env}=..." if env else "custom providers file"
            print(f"  {name:12s} {'yes' if ok else 'no ':3s}         {how}")
        print(f"\nauto picks: {neural.pick_provider()}")
        return

    name = neural.pick_provider(a.provider)
    opts = {"model": a.model} if a.model else {}
    os.makedirs(a.out, exist_ok=True)
    made = []
    for i in range(a.variations):
        seed = a.seed + i
        print(f"▶ {name}: '{a.prompt}' ({a.kind}, {a.seconds}s, seed {seed})")
        try:
            x = neural.generate(a.prompt, a.seconds, name, kind=a.kind, seed=seed,
                                cache=not a.no_cache, **opts)
        except neural.ProviderError as e:
            print(f"✗ {e}")
            sys.exit(1)
        x = core.soft_limit(x, -1.0, 1.05)
        path = export.write_wav(os.path.join(a.out, f"NDN_ai_{slug(a.prompt)}_{name}_{seed}.wav"), x)
        print("  ", path, export.stats(x))
        made.append(path)
    meta = {"prompt": a.prompt, "provider": name, "kind": a.kind, "seconds": a.seconds, "files": made,
            "note": "AI-generated layer — check the provider's licence terms before commercial release."}
    if a.as_instrument:
        meta["sampler_track"] = {"type": "melody", "instrument": "sampler",
                                 "params": {"file": os.path.abspath(made[0]), "root": a.root},
                                 "generate": {"range": ["C4", "C5"], "density": 0.35}}
        print("Sampler track you can paste into a spec:\n" + json.dumps(meta["sampler_track"], indent=1))
    json.dump(meta, open(os.path.join(a.out, f"NDN_ai_{slug(a.prompt)}.json"), "w"), indent=2)


if __name__ == "__main__":
    main()
