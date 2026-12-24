#!/usr/bin/env python3
"""Multi-seed, multi-chart replication of the DN readout evaluation.

The original train_decoder.py seeds the readout implicitly and selects the
closed-loop thresholds on the tutorial trace (the test chart).  This script
separates those two roles:

* readout seeds 0..9 are trained independently for both conditions
  (brain: 1,314 DN rates -> PCA128 -> MLP; no-brain: 8 drive channels -> MLP)
  on the same four training charts;
* every seed picks its three per-head thresholds on random_3 (validation) by
  frame F1, never on a test chart;
* the test set is the tutorial chart plus ten new generator seeds 101..110
  that were not used in any earlier run.

It reports the note-level grade counts from train_decoder.grade_note_abs
(the offline grading rule used by the original decoder evaluation), the
derived weighted accuracy, and the spread across seeds and charts.  This is
an offline replication: it does not replace the closed-loop game scores.

Run from the repo root:
  python -B brain/malecns/replicate_eval.py --out docs/evidence/learning/replicate_eval.json
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from scipy import stats
from sklearn.decomposition import PCA

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))

import no_brain_baseline as NB  # noqa: E402
import train_decoder as T  # noqa: E402
from decoder import D, Decoder, W, window_features  # noqa: E402


SEEDS = list(range(10))
HELDOUT_SEEDS = list(range(101, 111))
TRAIN_NAMES = ["random_1", "random_2", "random_4", "random_5"]
VAL_NAME = "random_3"

def load_or_simulate(b, charts, t0, cache):
    """Return {name: (notes, act, target)}; same cache layout as train_decoder."""
    cache.mkdir(parents=True, exist_ok=True)
    data = {}
    for name, notes in charts:
        end_ms = max(n["t"] + n["dur"] for n in notes) + 1000.0
        cf = cache / f"{name}_60hz_h100.npz"
        if cf.exists():
            with np.load(cf) as z:
                act, target = z["act"], z["target"]
        else:
            act = T.simulate(b, notes, end_ms)
            target = T.build_labels(notes, len(act))
            np.savez_compressed(cf, act=act, target=target)
        data[name] = (notes, act, target)
        print(f"sim {name}: notes={len(notes)} frames={len(act)} "
              f"elapsed={time.time()-t0:.0f}s", flush=True)
    return data


def train_and_predict(Xtr, Ytr, Xva, Yva, tests, seed, device):
    """40-epoch readout clone; thresholds by validation F1; predictions for tests."""
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    model = Decoder(Xtr.shape[1]).to(device)
    posw = (Ytr.shape[0] - Ytr.sum(0)) / (Ytr.sum(0) + 1.0)
    lossf = nn.BCEWithLogitsLoss(pos_weight=posw.to(device))
    opt = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-4)
    xt, yt = Xtr.to(device), Ytr.to(device)
    for epoch in range(40):
        perm = torch.randperm(len(xt), device=device)
        for s in range(0, len(xt), 256):
            idx = perm[s:s + 256]
            opt.zero_grad()
            loss = lossf(model(xt[idx]), yt[idx])
            loss.backward()
            opt.step()
    model.eval()
    with torch.no_grad():
        lv = model(Xva.to(device)).cpu().numpy()
        lt = {name: model(x.to(device)).cpu().numpy() for name, x in tests.items()}
    th, val_f1 = [], []
    for li in range(3):
        best = (0.5, -1.0)
        for t in np.linspace(0.05, 0.95, 19):
            pr = (lv[:, li] > t).astype(int)
            yy = Yva[:, li]
            tp = int(((pr == 1) & (yy == 1)).sum())
            fp = int(((pr == 1) & (yy == 0)).sum())
            fn = int(((pr == 0) & (yy == 1)).sum())
            f1 = 2 * tp / max(1, 2 * tp + fp + fn)
            if f1 > best[1]:
                best = (float(t), float(f1))
        th.append(best[0])
        val_f1.append(best[1])
    preds = {name: np.stack([(a[:, li] > th[li]).astype(int)
                             for li in range(3)], axis=1)
             for name, a in lt.items()}
    return th, val_f1, preds


def chart_grades(notes, pred):
    lane_id = {"ground": 0, "air": 1}
    rows = []
    for n in notes:
        lp = pred[:, lane_id[n["lane"]]]
        onsets = [i for i in range(1, len(lp)) if lp[i] and not lp[i - 1]]
        grade, _delta, _extra = T.grade_note_abs(n, lp, 0, onsets, mash=pred[:, 2])
        rows.append(grade)
    p, g, m = (rows.count(x) for x in ("PERFECT", "GREAT", "MISS"))
    return {"n": len(rows), "perfect": p, "great": g, "miss": m,
            "weighted_accuracy_pct": round(100.0 * (p + 0.7 * g) / len(rows), 3)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "docs" / "evidence" / "learning" /
                                         "replicate_eval.json"))
    ap.add_argument("--cache", default=str(HERE / ".simcache"),
                    help="simulation cache dir (must be writable from Python)")
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()
    t0 = time.time()

    b = T.Brain(dt=T.DT, device="cuda", gain=0.62, min_synapses=5)
    charts = ([T.load_chart(T.CHART, T.TUTORIAL_NAME)]
              + [T.gen_chart(s) for s in (1, 2, 3, 4, 5)]
              + [T.gen_chart(s) for s in HELDOUT_SEEDS])
    data = load_or_simulate(b, charts, t0, Path(args.cache))
    del b
    torch.cuda.empty_cache()
    test_names = [T.TUTORIAL_NAME] + [f"random_{s}" for s in HELDOUT_SEEDS]

    # DN features: PCA fit on the four training charts only (as train_decoder).
    all_act = np.concatenate([data[n][1] for n in TRAIN_NAMES], axis=0)
    mean_act = all_act.mean(0)
    pca = PCA(n_components=128, random_state=0).fit(all_act - mean_act)
    print(f"PCA done ({time.time()-t0:.0f}s), var explained="
          f"{pca.explained_variance_ratio_.sum():.3f}", flush=True)

    def brain_x(name):
        act = data[name][1]
        return window_features(((act - mean_act) @ pca.components_.T).astype(np.float32), W)

    Xb = {n: torch.from_numpy(brain_x(n)) for n in TRAIN_NAMES + [VAL_NAME] + test_names}
    Xn = {}
    for n in TRAIN_NAMES + [VAL_NAME] + test_names:
        notes, act, _target = data[n]
        d = NB.drive_matrix(notes, len(act)) / 340.0
        Xn[n] = torch.from_numpy(window_features(d, W))
    Y = {n: torch.from_numpy(data[n][2]) for n in data}

    def cat(xs, names):
        return torch.cat([xs[n] for n in names], axis=0)

    result = {
        "protocol": {
            "script": "brain/malecns/replicate_eval.py",
            "readout_seeds": SEEDS,
            "heldout_generator_seeds": HELDOUT_SEEDS,
            "test_charts": test_names,
            "train_charts": TRAIN_NAMES,
            "validation_chart": VAL_NAME,
            "thresholds": "per-head frame-F1 maximizer on random_3 only (19-point grid)",
            "epochs": 40, "batch_size": 256, "lr": 1e-3, "weight_decay": 1e-4,
            "weighted_accuracy": "(perfect + 0.7*great) / n (train_decoder.grade_note_abs)",
            "note": "Offline note-level replication; the brain noise seed stays 11 as in "
                    "train_decoder.simulate, so seeds vary readout init + training only.",
        },
        "conditions": {},
    }
    for cond in ("brain", "nobrain"):
        X = Xb if cond == "brain" else Xn
        Xtr, Ytr = cat(X, TRAIN_NAMES), cat(Y, TRAIN_NAMES)
        Xva, Yva = X[VAL_NAME], Y[VAL_NAME].numpy()
        runs = []
        for si, seed in enumerate(SEEDS):
            th, val_f1, preds = train_and_predict(
                Xtr, Ytr, Xva, Yva, {n: X[n] for n in test_names}, seed, args.device)
            by_chart = {n: chart_grades(data[n][0], preds[n]) for n in test_names}
            held = [by_chart[n]["weighted_accuracy_pct"] for n in test_names[1:]]
            runs.append({"seed": seed, "thresholds": th, "val_f1": val_f1,
                         "charts": by_chart,
                         "heldout_mean_weighted": round(float(np.mean(held)), 4),
                         "tutorial_weighted": by_chart[T.TUTORIAL_NAME]["weighted_accuracy_pct"]})
            print(f"{cond} seed {seed}: heldout mean="
                  f"{np.mean(held):.2f}% tutorial={by_chart[T.TUTORIAL_NAME]['weighted_accuracy_pct']:.2f}% "
                  f"th={th} ({time.time()-t0:.0f}s)", flush=True)
        scores = [r["heldout_mean_weighted"] for r in runs]
        result["conditions"][cond] = {
            "runs": runs,
            "heldout_seed_mean": round(float(np.mean(scores)), 3),
            "heldout_seed_sd": round(float(np.std(scores, ddof=1)), 3),
            "heldout_seed_min": round(float(np.min(scores)), 3),
            "heldout_seed_max": round(float(np.max(scores)), 3),
            "tutorial_seed_mean": round(float(np.mean(
                [r["tutorial_weighted"] for r in runs])), 3),
        }

    # Paired comparisons (same seeds, same charts).
    b_runs = result["conditions"]["brain"]["runs"]
    n_runs = result["conditions"]["nobrain"]["runs"]
    sd_diff = [b["heldout_mean_weighted"] - n["heldout_mean_weighted"]
               for b, n in zip(b_runs, n_runs)]
    tcrit = stats.t.ppf(0.975, len(sd_diff) - 1)
    ci = [float(np.mean(sd_diff) - tcrit * np.std(sd_diff, ddof=1) / np.sqrt(len(sd_diff))),
          float(np.mean(sd_diff) + tcrit * np.std(sd_diff, ddof=1) / np.sqrt(len(sd_diff)))]
    tt = stats.ttest_rel([r["heldout_mean_weighted"] for r in b_runs],
                         [r["heldout_mean_weighted"] for r in n_runs])

    per_chart = {}
    for n in test_names[1:]:
        bs = [r["charts"][n]["weighted_accuracy_pct"] for r in b_runs]
        ns = [r["charts"][n]["weighted_accuracy_pct"] for r in n_runs]
        per_chart[n] = {"brain_mean": round(float(np.mean(bs)), 2),
                        "brain_sd": round(float(np.std(bs, ddof=1)), 2),
                        "nobrain_mean": round(float(np.mean(ns)), 2),
                        "nobrain_sd": round(float(np.std(ns, ddof=1)), 2),
                        "diff": round(float(np.mean(bs) - np.mean(ns)), 2)}
    chart_diffs = [v["diff"] for v in per_chart.values()]
    result["comparison"] = {
        "paired_seed_diff_mean": round(float(np.mean(sd_diff)), 3),
        "paired_seed_diff_sd": round(float(np.std(sd_diff, ddof=1)), 3),
        "paired_seed_diff_ci95": [round(x, 3) for x in ci],
        "paired_seed_t": float(tt.statistic), "paired_seed_p": float(tt.pvalue),
        "brain_better_seeds": int(sum(d > 0 for d in sd_diff)),
        "per_chart": per_chart,
        "per_chart_diff_mean": round(float(np.mean(chart_diffs)), 3),
        "per_chart_diff_sd": round(float(np.std(chart_diffs, ddof=1)), 3),
        "per_chart_brain_better": int(sum(d > 0 for d in chart_diffs)),
    }
    result["elapsed_s"] = round(time.time() - t0, 1)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"saved {out}", flush=True)
    print(json.dumps({k: result["conditions"][k]["heldout_seed_mean"]
                      for k in ("brain", "nobrain")}, ensure_ascii=False), flush=True)
    print(json.dumps(result["comparison"]["paired_seed_diff_mean"], ensure_ascii=False), flush=True)
    print(f"done in {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
