"""Stage 1.5: can a downstream linear readout tell pre- from post-conditioning?

Input is the vector variant of the Stage 1 protocol:
``stage1_conditioning.py --record-vectors`` gives, for each seed and mode,
five pre-training and five post-training probes, each a 97-dimensional MBON
spike-count vector.

Primary endpoint: balanced leave-one-(pre, post)-pair-out nearest-centroid
accuracy on the raw 97-D MBON vector.  Each held-out pair is scored against
centroids fitted on the other four pairs (4 + 4 training probes), so the two
training classes have equal size.  The same score is computed for cs_only
(no dopamine) and unpaired (dopamine 500 ms late), so drift from simply
repeating the probes is shared by the controls.

``acc_mbon`` is the original leave-one-probe-out variant, kept as a robustness
check.  Leaving one probe out trains on 4 vs 5 probes per class; in 97-D that
imbalance gives a below-chance null (about 37 % in a Poisson simulation), so
its absolute accuracy must NOT be compared with 50 %.  Its paired contrasts
with the controls are still meaningful, and every metric gets an empirical
label-permutation null from ``--n-perm`` shuffles within each seed row.

Secondary readouts: total MBON spike count alone (rate-only) and the vectors
divided by their total count (pattern-only, removing overall gain).
The classifier is fixed Euclidean nearest centroid; no training on labels
from the conditioning protocol and no hyper-parameter search.

``--vector dn`` runs the identical analysis on the 1,314-dimensional DN count
vectors (Stage 1.6: does the pairing difference reach the output population?).
The four DN metrics are the same quantities with ``dn`` in their names.

    python brain/malecns/stage1_readout.py --input <vectors.json> --out <summary.json>
"""
import argparse
import gzip
import json
import sys
from pathlib import Path

import numpy as np
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from stage1_conditioning import mean_ci, paired_contrast  # noqa: E402

METRICS = ("acc_mbon", "acc_rate", "acc_pattern", "acc_mbon_pairout")
DN_METRICS = ("acc_dn", "acc_dn_rate", "acc_dn_pattern", "acc_dn_pairout")
VECTOR_DIMS = {"mbon": 97, "dn": 1314}
MODES = ("paired", "cs_only", "unpaired")


def metric_names(vector):
    if vector == "mbon":
        return METRICS
    if vector == "dn":
        return DN_METRICS
    raise ValueError(f"unknown vector {vector!r}")


def nearest_centroid_loocv(X, y):
    """Euclidean nearest-centroid classifier, leaving one probe out at a time."""
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=int)
    n = len(y)
    correct = 0
    for i in range(n):
        keep = np.ones(n, dtype=bool)
        keep[i] = False
        c0 = X[keep & (y == 0)].mean(axis=0)
        c1 = X[keep & (y == 1)].mean(axis=0)
        d0 = ((X[i] - c0) ** 2).sum()
        d1 = ((X[i] - c1) ** 2).sum()
        correct += int(y[i]) == int(d1 < d0)
    return correct / n


def pair_out_accuracy(pre, post):
    """Leave one (pre, post) probe pair out: train on 4+4, test both held-out."""
    n = len(pre)
    correct = 0
    for k in range(n):
        train_pre = np.delete(pre, k, axis=0)
        train_post = np.delete(post, k, axis=0)
        c0 = train_pre.mean(axis=0)
        c1 = train_post.mean(axis=0)
        d0 = ((pre[k] - c0) ** 2).sum()
        d1 = ((pre[k] - c1) ** 2).sum()
        correct += int(d1 >= d0)      # true label 0
        d0 = ((post[k] - c0) ** 2).sum()
        d1 = ((post[k] - c1) ** 2).sum()
        correct += int(d1 < d0)       # true label 1
    return correct / (2 * n)


def evaluate_row(row, vector="mbon"):
    dim = VECTOR_DIMS[vector]
    pre = np.asarray(row[f"pre_{vector}_vec"], dtype=float)
    post = np.asarray(row[f"post_{vector}_vec"], dtype=float)
    if pre.shape != (5, dim) or post.shape != (5, dim):
        raise ValueError(
            f"expected 5 x {dim} {vector} probe vectors, got {pre.shape} / {post.shape}")
    X = np.vstack([pre, post])
    y = np.array([0] * 5 + [1] * 5)
    total = X.sum(axis=1, keepdims=True)
    pattern = np.divide(X, total, out=np.zeros_like(X), where=total > 0)
    names = metric_names(vector)
    return {
        "mode": row["mode"],
        "seed": row["seed"],
        names[0]: nearest_centroid_loocv(X, y),
        names[1]: nearest_centroid_loocv(total, y),
        names[2]: nearest_centroid_loocv(pattern, y),
        names[3]: pair_out_accuracy(pre, post),
    }


def permutation_null(rows, n_perm=1000, seed=0, vector="mbon"):
    """Empirical null for each metric: shuffle the 5/5 labels within a seed row.

    This is what calibrates ``acc_mbon`` (unbalanced LOOCV): its null mean is
    not 0.5.  Two-sided comparisons stay against the observed mean accuracy;
    the p-value counts permutations at least that large.
    """
    rng = np.random.default_rng(seed)
    labels = np.array([0] * 5 + [1] * 5)
    names = metric_names(vector)

    def scores(X):
        total = X.sum(axis=1, keepdims=True)
        pattern = np.divide(X, total, out=np.zeros_like(X), where=total > 0)
        return {
            names[0]: nearest_centroid_loocv(X, labels),
            names[1]: nearest_centroid_loocv(total, labels),
            names[2]: nearest_centroid_loocv(pattern, labels),
            names[3]: pair_out_accuracy(X[:5], X[5:]),
        }

    out = {}
    for m in MODES:
        mm = [r for r in rows if r["mode"] == m]
        mats = [np.vstack([np.asarray(r[f"pre_{vector}_vec"], float),
                           np.asarray(r[f"post_{vector}_vec"], float)]).astype(float)
                for r in mm]
        scored = [evaluate_row(r, vector) for r in mm]
        obs = {k: float(np.mean([r[k] for r in scored])) for k in names}
        null = {k: np.zeros(n_perm) for k in names}
        for i in range(n_perm):
            for X in mats:
                s = scores(X[rng.permutation(10)])
                for k in names:
                    null[k][i] += s[k] / len(mats)
        out[m] = {}
        for k in names:
            p = float((1 + (null[k] >= obs[k]).sum()) / (n_perm + 1))
            out[m][k] = {
                "observed_mean": obs[k],
                "null_mean": float(null[k].mean()),
                "null_sd": float(null[k].std()),
                "n_perm": int(n_perm),
                "perm_p": p,
            }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="stage1_conditioning.py --record-vectors output")
    ap.add_argument("--out", required=True)
    ap.add_argument("--n-perm", type=int, default=1000,
                    help="label permutations per mode for the empirical null")
    ap.add_argument("--vector", choices=("mbon", "dn"), default="mbon",
                    help="which population's probe vectors to analyze")
    args = ap.parse_args()
    src = Path(args.input)
    text = gzip.decompress(src.read_bytes()).decode("utf-8") if src.suffix == ".gz" \
        else src.read_text(encoding="utf-8")
    raw = json.loads(text)
    metrics = metric_names(args.vector)
    rows = [evaluate_row(r, args.vector) for r in raw["rows"]]

    summary = {}
    for m in MODES:
        mm = [r for r in rows if r["mode"] == m]
        summary[m] = {k: mean_ci([r[k] for r in mm]) for k in metrics}

    contrasts = {k: {} for k in metrics}
    for k in metrics:
        for a, b in (("paired", "cs_only"), ("paired", "unpaired"), ("unpaired", "cs_only")):
            c = paired_contrast(rows, a, b, k)
            va = {r["seed"]: r[k] for r in rows if r["mode"] == a}
            vb = {r["seed"]: r[k] for r in rows if r["mode"] == b}
            d = np.array([va[s] - vb[s] for s in sorted(set(va) & set(vb))], dtype=float)
            c["seeds_positive"] = int((d > 0).sum())
            c["wilcoxon_p"] = float(stats.wilcoxon(d).pvalue) if np.any(d) else None
            contrasts[k][f"{a}_minus_{b}"] = c

    perm_null = permutation_null(raw["rows"], n_perm=args.n_perm, vector=args.vector)

    out = {
        "config": {
            "source": str(Path(args.input).name),
            "n_seeds": len({r["seed"] for r in rows}),
            "probes_per_class": 5, "features": VECTOR_DIMS[args.vector],
            "vector": args.vector,
            "primary": f"{metrics[3]} (balanced leave-one-pair-out nearest centroid on raw "
                       f"{VECTOR_DIMS[args.vector]}-D {args.vector.upper()} vector)",
            "null": f"label permutation within each seed row, {args.n_perm} permutations per mode",
            "stage1_trials": raw.get("config", {}).get("trials"),
            "stage1_eta": raw.get("config", {}).get("eta"),
            "stage1_decay": raw.get("config", {}).get("decay"),
        },
        "rows": rows,
        "summary": summary,
        "contrasts": contrasts,
        "permutation_null": perm_null,
    }
    Path(args.out).write_text(json.dumps(out, indent=2), encoding="utf-8")
    for m in MODES:
        s = summary[m][metrics[3]]
        print(f"{m:8s} {metrics[3]}={s['mean']:.3f} +- {s['sd']:.3f} "
              f"CI={s['ci95'][0]:.3f}..{s['ci95'][1]:.3f} "
              f"null={perm_null[m][metrics[3]]['null_mean']:.3f} "
              f"p={perm_null[m][metrics[3]]['perm_p']:.4f}", flush=True)
    for k in metrics:
        c = contrasts[k]
        p1 = c["paired_minus_cs_only"]["p"]
        p2 = c["paired_minus_unpaired"]["p"]
        p1 = "n/a" if p1 is None else f"{p1:.3g}"
        p2 = "n/a" if p2 is None else f"{p2:.3g}"
        print(f"{k}: paired-csonly {c['paired_minus_cs_only']['mean']:+.3f} "
              f"p={p1}; paired-unpaired "
              f"{c['paired_minus_unpaired']['mean']:+.3f} "
              f"p={p2}", flush=True)
    print(f"wrote {args.out}", flush=True)


if __name__ == "__main__":
    main()
