"""Representation probe: if we encode note type into the ALPN stimulation,
can a linear decoder recover lane / type / joint from DN spike counts?

Encoding tested (type-aware):
  - per side, the 343 ALPN neurons are split into 3 contiguous groups (tap/hold/rapid)
  - ramp -320..0 ms (same shape as the game uses); hold: sustained 0..400 ms;
    rapid: 40 ms on / 40 ms off pulses 0..400 ms
Control (type-blind): every type uses group 0 and the ramp only
(the current game encoding ignores note type).

Each trial reseeds the network state, so repeats differ by initial noise only.
"""
import sys
import time
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from brain import Brain  # noqa: E402

DT = 2.0
STEPS = 8
FRAME_MS = STEPS * DT          # 16 ms
START_MS = -320.0
END_MS = 640.0
TYPES = ("tap", "hold", "rapid")
LANES = ("left", "right")
REPEATS = 10


def main():
    t0 = time.time()
    brain = Brain(dt=DT, device="cuda", gain=0.62, min_synapses=5)
    alpn_l = np.asarray(brain.alpn_l)
    alpn_r = np.asarray(brain.alpn_r)
    l_groups = np.array_split(alpn_l, 3)
    r_groups = np.array_split(alpn_r, 3)
    dn = brain.dn
    n_frames = int((END_MS - START_MS) / FRAME_MS)

    def reset_seed(seed):
        torch.manual_seed(seed)
        if brain.device == "cuda":
            torch.cuda.manual_seed_all(seed)
        brain.state = brain.model.state_init()
        brain.rates.zero_()

    def run_trial(lane, kind, mode, seed):
        groups = l_groups if lane == "left" else r_groups
        gi = TYPES.index(kind) if mode in ("both", "channel") else 0
        temporal = mode in ("both", "temporal")
        grp = groups[gi]
        reset_seed(seed)
        frames = np.zeros((n_frames, len(dn)), dtype=np.float32)
        for i in range(n_frames):
            t = START_MS + i * FRAME_MS
            drive = {}
            if -320 <= t <= 0:
                drive[tuple(grp)] = 340.0 * (1.0 - (0 - t) / 320.0)
            elif temporal and kind == "hold" and 0 < t <= 400:
                drive[tuple(grp)] = 340.0
            elif temporal and kind == "rapid" and 0 < t <= 400:
                if (t % 80) < 40:
                    drive[tuple(grp)] = 340.0
            counts = brain.step(drive, STEPS)
            frames[i] = counts[dn]
        return frames

    def features(frames):
        # six 160 ms bins over the 60 frames -> 6 * len(DN)
        bins = frames.reshape(6, 10, frames.shape[1]).sum(axis=1)
        return bins.ravel().astype(np.float64)

    def loo_centroid_accuracy(X, y):
        classes = np.unique(y)
        correct = 0
        for i in range(len(y)):
            tr = np.arange(len(y)) != i
            dists = []
            for c in classes:
                m = tr & (y == c)
                cent = X[m].mean(axis=0)
                dists.append(float(((X[i] - cent) ** 2).sum()))
            correct += int(classes[int(np.argmin(dists))] == y[i])
        return correct / len(y)

    def loo_logistic_accuracy(X, y, C):
        from sklearn.model_selection import LeaveOneOut
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        from sklearn.linear_model import LogisticRegression
        from sklearn.multiclass import OneVsRestClassifier
        clf = make_pipeline(StandardScaler(),
                            OneVsRestClassifier(LogisticRegression(
                                C=C, max_iter=2000, solver="liblinear")))
        from sklearn.model_selection import cross_val_score
        return float(cross_val_score(clf, X, y, cv=LeaveOneOut()).mean())

    def probe(mode):
        X, lane_y, type_y, joint_y = [], [], [], []
        for lane in LANES:
            for kind in TYPES:
                for r in range(REPEATS):
                    # seed must NOT depend on type: otherwise the probe can read
                    # the noise fingerprint of the seed as if it were the type
                    seed = 1000 + r + (0 if lane == "left" else 100)
                    frames = run_trial(lane, kind, mode, seed)
                    X.append(features(frames))
                    lane_y.append(0 if lane == "left" else 1)
                    type_y.append(TYPES.index(kind))
                    joint_y.append((0 if lane == "left" else 1) * 3 + TYPES.index(kind))
        X = np.array(X)
        mu = X.mean(axis=0)
        sd = X.std(axis=0) + 1e-9
        Xs = (X - mu) / sd
        y_lane = np.array(lane_y)
        y_type = np.array(type_y)
        y_joint = np.array(joint_y)
        res = {
            "lane": loo_centroid_accuracy(Xs, y_lane),
            "type": loo_centroid_accuracy(Xs, y_type),
            "joint": loo_centroid_accuracy(Xs, y_joint),
        }
        # null: shuffle the type labels, same features -> chance level
        rng = np.random.default_rng(0)
        res["null_type"] = float(np.mean(
            [loo_centroid_accuracy(Xs, rng.permutation(y_type)) for _ in range(10)]))
        res["logit_type"] = loo_logistic_accuracy(Xs, y_type, 0.01)
        return res, len(Xs), Xs.shape[1]

    for mode in ("both", "channel", "temporal", "blind"):
        res, n, d = probe(mode)
        print(f"=== {mode}: n={n} dim={d}")
        print(f"    lane accuracy  = {res['lane']*100:5.1f}%  (chance 50.0%)")
        print(f"    type accuracy  = {res['type']*100:5.1f}%  (chance 33.3%)")
        print(f"    joint accuracy = {res['joint']*100:5.1f}%  (chance 16.7%)")
        print(f"    shuffled-type null = {res['null_type']*100:5.1f}%")
        print(f"    logistic type (C=0.01) = {res['logit_type']*100:5.1f}%")
        print(f"    elapsed {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
