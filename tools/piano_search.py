"""Classifier-guided search over a physically-inspired piano model."""
import sys, json, time
sys.path.insert(0, '../skills/ndn-sound-studio/scripts')
import numpy as np, torch
from scipy.signal import resample_poly
from ndnsound.core import SR, n_samples, midi_to_hz, noise, filt, exp_decay, reverb, to_stereo, soft_limit
from transformers import ASTFeatureExtractor, ASTForAudioClassification

M = "MIT/ast-finetuned-audioset-10-10-0.4593"
fe = ASTFeatureExtractor.from_pretrained(M); model = ASTForAudioClassification.from_pretrained(M).eval()
L = model.config.label2id
POS = [L["Piano"], L["Keyboard (musical)"]]
NEG = [L["Guitar"], L["Plucked string instrument"], L["Acoustic guitar"], L["Clang"], L["Harp"], L["Mallet percussion"], L["Marimba, xylophone"], L["Vibraphone"], L["Bell"]]

def probs(x):
    m = x.mean(1) if x.ndim == 2 else x
    m = m / (np.abs(m).max() or 1)
    m = resample_poly(m[: SR * 10], 16000, SR)
    with torch.no_grad():
        return torch.sigmoid(model(**fe(m, sampling_rate=16000, return_tensors="pt")).logits[0]).numpy()

def piano(midi, dur, vel, P):
    f0 = float(midi_to_hz(midi)); rel = P["rel"]
    base = float(np.clip(12 * 2 ** (-(midi - 36) / 20), 0.9, 16)) * P["sus"]
    total = min(dur, base) + rel + 0.05; n = n_samples(total); t = np.arange(n) / SR
    B = 4e-5 * 2 ** ((midi - 48) / 14) * P["B"]
    strings = 3 if midi > 52 else 2 if midi > 33 else 1
    det = {1: [0.0], 2: [-0.25, 0.25], 3: [-0.45, 0.05, 0.4]}[strings]
    out = np.zeros(n); rng = np.random.default_rng(midi)
    tilt = P["tilt"] - 0.7 * vel
    fc = P["fc0"] + P["fcv"] * vel
    for k in range(1, int(min(60, SR * 0.4 / f0)) + 1):
        fk = f0 * k * np.sqrt(1 + B * k * k)
        if fk > SR * 0.42: break
        amp = (P["comb_floor"] + abs(np.sin(np.pi * k * P["strike"]))) / k ** tilt
        amp *= 1 / (1 + (fk / fc) ** 2)
        if amp < 1e-5: continue
        t1 = base * P["prompt"] / (1 + P["ds"] * (k - 1) * (1 + fk / 4000)); t2 = t1 * P["t2m"]
        part = np.zeros(n)
        for j, c in enumerate(det):
            env = (1 - P["ar"]) * np.exp(-t / (t1 * (1 + 0.15 * j)) * 6.9) + P["ar"] * np.exp(-t / t2 * 6.9)
            part += np.sin(2 * np.pi * fk * 2 ** (c * P["det"] / 1200) * t + rng.random() * 6.28) * env
        # bright attack transient on upper partials
        if fk > 1200:
            part += np.sin(2 * np.pi * fk * t) * np.exp(-t / P["atk_t"]) * P["atk"] * len(det)
        out += part * amp / len(det)
    g = n_samples(min(dur, total))
    if g < n: out[g:] *= np.exp(-np.arange(n - g) / (rel * SR) * 6.9)
    a = n_samples(P["att_ms"] / 1000 * (1.5 - vel)); out[:a] *= np.linspace(0, 1, a) ** 0.7
    hn = n_samples(0.08)
    knock = filt(noise(hn, rng), "bp", 900 + 1800 * vel, 0.8) * exp_decay(hn, 0.035) * 0.35 * vel * P["knock"]
    thump = filt(noise(hn, rng), "lp", 160) * exp_decay(hn, 0.06) * 0.5 * vel * P["thump"]
    out[:hn] += knock + thump
    bn = n_samples(P["body_len"])
    body = filt(filt(noise(bn, np.random.default_rng(99)), "lp", P["body_lp"]), "hp", 80) * exp_decay(bn, P["body_len"])
    body /= np.sqrt(np.sum(body ** 2))
    out = out * (1 - P["body"]) + np.convolve(out, body)[:n] * P["body"] * 1.5
    return out

def mix(notes, P, length):
    buf = np.zeros(n_samples(length) + SR * 3)
    for m, t0, d, v in notes:
        x = piano(m, d, v, P); i = n_samples(t0); buf[i:i + len(x)] += x[: len(buf) - i]
    x = to_stereo(buf)
    if P["room"] > 0: x = reverb(x, P["room"], 1.6, damp=5000)
    return soft_limit(x, -1, 1.05)

def clips(P):
    yield mix([(60, 0, 3.5, 0.75)], P, 4)
    yield mix([(48, 0, 3.5, 0.7)], P, 4)
    yield mix([(m, 0, 3, 0.7) for m in (45, 57, 64, 72)], P, 4)
    mel = [60, 64, 67, 72, 71, 67, 64, 62, 60, 59, 60, 64, 67, 65, 64, 62]
    notes = [(m, i * 0.4, 0.55, 0.7 + 0.15 * (i % 4 == 0)) for i, m in enumerate(mel)]
    notes += [(m, 0, 3.1, 0.55) for m in (48, 55, 64)] + [(m, 3.2, 3.1, 0.55) for m in (45, 52, 60)]
    yield mix(notes, P, 7)
    yield mix([(m, 0, 2.5, 0.85) for m in (69, 72, 76, 79)], P, 3)

def score(P):
    ps = [probs(c) for c in clips(P)]
    pos = np.mean([p[POS[0]] + 0.5 * p[POS[1]] for p in ps])
    neg = np.mean([max(p[i] for i in NEG) for p in ps])
    return float(pos - 0.6 * neg), [round(float(p[POS[0]]), 3) for p in ps]

SPACE = {"sus": (0.6, 3.0), "tilt": (1.1, 2.5), "fc0": (700, 3500), "fcv": (1500, 9000), "B": (0, 2.5),
         "strike": (0.07, 0.2), "comb_floor": (0.05, 0.6), "prompt": (0.15, 0.6), "ds": (0.15, 1.0), "t2m": (2, 7),
         "ar": (0.1, 0.5), "det": (0, 2.5), "atk": (0, 0.4), "atk_t": (0.005, 0.06), "att_ms": (0.5, 6),
         "knock": (0, 3), "thump": (0, 3), "body": (0, 0.6), "body_len": (0.04, 0.3), "body_lp": (800, 5000),
         "room": (0, 0.35), "rel": (0.08, 0.4)}
BASE = {"sus": 1, "tilt": 1.7, "fc0": 1500, "fcv": 4500, "B": 1, "strike": 0.118, "comb_floor": 0.25, "prompt": 0.28,
        "ds": 0.55, "t2m": 3, "ar": 0.25, "det": 1, "atk": 0, "atk_t": 0.02, "att_ms": 2.5, "knock": 1, "thump": 1,
        "body": 0.25, "body_len": 0.09, "body_lp": 1800, "room": 0, "rel": 0.12}

if __name__ == "__main__":
    rng = np.random.default_rng(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
    iters = int(sys.argv[2]) if len(sys.argv) > 2 else 120
    import os
    start = json.load(open("./piano_best.json"))["P"] if os.path.exists("./piano_best.json") else BASE
    s0 = score(start); best = (s0[0], start, s0[1]); log = open("./piano_search.log", "a")
    print("BASE", best[0], best[2], file=log, flush=True)
    for it in range(iters):
        if it < iters * float(os.environ.get("EXPLORE", "0.5")):
            P = {k: float(rng.uniform(*v)) for k, v in SPACE.items()}
        else:  # local refinement around best
            P = {k: float(np.clip(best[1][k] + rng.normal(0, float(os.environ.get("SIGMA", "0.12"))) * (v[1] - v[0]), *v)) for k, v in SPACE.items()}
        try:
            s, pp = score(P)
        except Exception as e:
            print("err", e, file=log, flush=True); continue
        if s > best[0]:
            best = (s, P, pp); json.dump({"score": s, "piano": pp, "P": P}, open("./piano_best.json", "w"), indent=1)
        print(it, round(s, 3), pp, "best", round(best[0], 3), file=log, flush=True)
