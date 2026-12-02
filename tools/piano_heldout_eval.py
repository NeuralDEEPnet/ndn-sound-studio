import sys, numpy as np, json
eng = sys.argv[1]; sys.path.insert(0, eng)
from ndnsound import instruments as ins, core
sys.path.insert(0,'/home/claude/evaltools')
from piano_search import probs, L
def mix(notes, length):
    buf = np.zeros(core.n_samples(length) + 44100 * 3)
    for m, t0, d, v in notes:
        x = ins.piano(m, d, v); i = core.n_samples(t0); buf[i:i + len(x)] += x[: len(buf) - i]
    return core.soft_limit(core.to_stereo(buf), -1, 1.05)
rng = np.random.default_rng(42)
tests = {
 "Eb_ballad": [(m, i*0.5, 0.8, 0.65) for i, m in enumerate([63,67,70,75,74,70,67,65,63,62,63,67])] + [(m,0,3,0.5) for m in (51,58,67)] + [(m,3,3,0.5) for m in (48,55,63)],
 "fast_run": [(60+[0,2,4,5,7,9,11,12][i%8]+12*(i//8%2), i*0.15, 0.2, 0.8) for i in range(40)],
 "bass_octaves": [(36+[0,5,7,3][i%4], i*0.8, 0.7, 0.75) for i in range(8)] + [(36+[0,5,7,3][i%4]+12, i*0.8, 0.7, 0.6) for i in range(8)],
 "chords_comp": sum([[(m,i*1.5,1.3,0.6) for m in core.parse_chord(c,3)] for i,c in enumerate(["Dm7","G7","Cmaj7","A7","Dm7","G7"])],[]),
 "single_G4": [(67,0,4,0.7)],
}
out = {k: round(float(probs(mix(v, 8))[L["Piano"]]), 3) for k, v in tests.items()}
print(json.dumps(out))
