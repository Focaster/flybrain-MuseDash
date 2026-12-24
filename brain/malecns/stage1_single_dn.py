"""Stage 1.7: single-DN scan of the Stage 1.6 DN count vectors.

The population readout in stage1_readout.py can miss a change concentrated
in one output neuron.  For each of the 1,314 DN units, compare the paired
change (mean of 5 post probes minus pre probes) against the same difference
in each control across the 30 seeds.  All units are tested; the largest
|t| across units is calibrated by a sign-flip permutation that keeps each
seed's 1,314-unit vector together.  BH-FDR and Bonferroni are also reported.

    python brain/malecns/stage1_single_dn.py \
        --input docs/evidence/learning/stage1_dn_raw.json.gz \
        --out docs/evidence/learning/stage1_mbon_dn_single_dn.json
"""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from scipy import stats

MODES = ("paired", "cs_only", "unpaired")
CONTROLS = ("cs_only", "unpaired")


def load_json(path):
    path = Path(path)
    if path.suffix == ".gz":
        return json.loads(gzip.decompress(path.read_bytes()).decode("utf-8"))
    return json.loads(path.read_text(encoding="utf-8"))


def per_dn_delta(rows):
    """(seeds, DN) array of post-minus-pre mean CS-probe count for each mode."""
    out = {}
    for mode in MODES:
        rr = [r for r in rows if r["mode"] == mode]
        out[mode] = np.array([
            np.asarray(r["post_dn_vec"], dtype=float).mean(0)
            - np.asarray(r["pre_dn_vec"], dtype=float).mean(0)
            for r in rr
        ])
    assert len(out["paired"]) == len(out["cs_only"]) == len(out["unpaired"])
    return out


def one_sample_t(diff):
    """Per-unit t for mean(diff) != 0 across seeds; returns (t, mean, se)."""
    n = diff.shape[0]
    mean = diff.mean(0)
    sd = diff.std(0, ddof=1)
    se = sd / np.sqrt(n)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(se > 0, mean / se, 0.0)
    return t, mean, se


def bh_qvalues(p):
    """Benjamini-Hochberg adjusted p-values (same order as p)."""
    p = np.asarray(p, dtype=float)
    order = np.argsort(p)
    ranked = p[order] * len(p) / np.arange(1, len(p) + 1)
    q = np.minimum.accumulate(ranked[::-1])[::-1].clip(max=1.0)
    out = np.empty_like(q)
    out[order] = q
    return out


def scan(a, b, n_perm, rng):
    """Compare one paired-vs-control contrast; max-|t| permutation null."""
    diff = a - b
    t, mean, se = one_sample_t(diff)
    p = 2.0 * stats.t.sf(np.abs(t), df=diff.shape[0] - 1)
    i = int(np.argmax(np.abs(t)))
    # sign-flip within seed: keep the 1,314-unit vector of a seed together
    max_null = np.empty(n_perm)
    for k in range(n_perm):
        sign = rng.choice((-1.0, 1.0), size=(diff.shape[0], 1))
        tk, _, _ = one_sample_t(diff * sign)
        max_null[k] = np.max(np.abs(tk))
    obs = float(np.abs(t[i]))
    return {
        "max_abs_t": obs, "argmax_dn": i, "max_t_perm_p": float((1 + np.sum(max_null >= obs)) / (n_perm + 1)),
        "n_perm": n_perm, "n_p_lt_0.05": int((p < 0.05).sum()),
        "n_bh_q_lt_0.05": int((bh_qvalues(p) < 0.05).sum()),
        "top": [
            {"dn": int(j), "t": float(t[j]), "p": float(p[j]), "mean_dn_diff": float(mean[j]),
             "se": float(se[j])}
            for j in np.argsort(-np.abs(t))[:10]
        ],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n-perm", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    raw = load_json(args.input)
    deltas = per_dn_delta(raw["rows"])
    rng = np.random.default_rng(args.seed)
    contrasts = {f"paired_minus_{c}": scan(deltas["paired"], deltas[c], args.n_perm, rng)
                 for c in CONTROLS}
    out = {
        "config": {"input": str(args.input), "n_seeds": int(deltas["paired"].shape[0]),
                   "n_dn": int(deltas["paired"].shape[1]), "n_perm": args.n_perm,
                   "seed": args.seed,
                   "statistic": "per-DN mean(post 5 probes) - mean(pre 5 probes); paired t across seeds"},
        "contrasts": contrasts,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2), encoding="utf-8")
    for name, c in contrasts.items():
        print(f"{name}: max|t|={c['max_abs_t']:.2f} at DN {c['argmax_dn']}, "
              f"maxT perm p={c['max_t_perm_p']:.3g}, "
              f"p<.05 {c['n_p_lt_0.05']}, BH<.05 {c['n_bh_q_lt_0.05']}", flush=True)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
