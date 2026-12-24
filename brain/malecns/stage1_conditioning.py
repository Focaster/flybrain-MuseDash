"""Stage 1: isolated three-factor conditioning test (no game).

A single ALPN channel is the CS (340 Hz for 200 ms).  A paired trial ends with
a scalar dopamine reward of +1 -- the only factor that can change weights.
Controls: the same CS with no reward, and the same reward delivered 500 ms
after the CS ends (eligibility should have mostly decayed).

Before and after training, CS-only probes measure the MBON response, the DN
response and the weights of the chosen plastic target (KC->MBON by default;
--plastic-target mbon_dn targets the output side).  Repeat with several torch
seeds; the printed JSON is the evidence file.

    python brain/malecns/stage1_conditioning.py --out docs/evidence/learning/stage1_conditioning.json
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from brain import Brain  # noqa: E402

CS_STEPS = 100          # 100 x 2 ms = 200 ms at 340 Hz, left tap ALPN group
REST_STEPS = 300        # 600 ms between trials
PRE_PROBES = 5
HABITUATION = 3
MODES = ("paired", "cs_only", "unpaired")


def run_one(mode, seed, trials, eta, decay, device="cuda", record_vectors=False,
            record_dn_vectors=False, plastic_target="kc_mbon"):
    torch.manual_seed(seed)
    b = Brain(dt=2.0, device=device, gain=0.62, min_synapses=5,
              plasticity=True, eta=eta, trace_decay=decay,
              plastic_target=plastic_target)
    g0 = torch.as_tensor(np.array_split(b.alpn_l, 4)[0], device=b.device)
    mb = (b.neur["class"].fillna("") == "MBON").to_numpy()

    def cs():
        c = b.step({g0: 340.0}, CS_STEPS)
        return (int(c[mb].sum()), int(c[b.dn].sum()),
                c[mb].astype(np.int32).tolist(), c[b.dn].astype(np.int32).tolist())

    for _ in range(HABITUATION):
        cs()
        b.step({}, REST_STEPS)
    pre = [cs() for _ in range(PRE_PROBES)]
    w0 = b.plastic_weights()
    for _ in range(trials):
        cs()
        if mode == "paired":
            b.reward(1.0)
            b.step({}, REST_STEPS)
        elif mode == "cs_only":
            b.step({}, REST_STEPS)
        elif mode == "unpaired":
            b.step({}, 250)      # 500 ms after CS end
            b.reward(1.0)
            b.step({}, 50)
        else:
            raise ValueError(mode)
    # probe calls have no reward, so they cannot change weights
    post = [cs() for _ in range(PRE_PROBES)]
    w1 = b.plastic_weights()
    d = w1.astype(np.float64) - w0.astype(np.float64)
    pre_mb = float(np.mean([x[0] for x in pre]))
    post_mb = float(np.mean([x[0] for x in post]))
    out = {
        "mode": mode, "seed": seed, "trials": trials, "eta": eta, "decay": decay,
        "plastic_target": plastic_target,
        "pre_mbon": [x[0] for x in pre], "post_mbon": [x[0] for x in post],
        "pre_dn": [x[1] for x in pre], "post_dn": [x[1] for x in post],
        "pre_mbon_mean": pre_mb, "post_mbon_mean": post_mb,
        "mbon_change_pct": 100.0 * (post_mb / pre_mb - 1.0),
        "dw_abs_sum": float(np.abs(d).sum()), "dw_mean": float(d.mean()),
        "changed_edges": int((d != 0).sum()),
        "reward_updates": int(b.plastic_updates), "da_sum": float(b.plastic_da_sum),
    }
    if record_vectors:
        out["pre_mbon_vec"] = [x[2] for x in pre]
        out["post_mbon_vec"] = [x[2] for x in post]
    if record_dn_vectors:
        out["pre_dn_vec"] = [x[3] for x in pre]
        out["post_dn_vec"] = [x[3] for x in post]
    print(f"{mode:8s} seed={seed} MBON {pre_mb:.0f}->{post_mb:.0f} "
          f"({out['mbon_change_pct']:+.2f}%) |dw|_1={out['dw_abs_sum']:.1f}", flush=True)
    return out


def mean_ci(values):
    n = len(values)
    mean = float(np.mean(values))
    sd = float(np.std(values, ddof=1)) if n > 1 else 0.0
    half = float(stats.t.ppf(0.975, n - 1) * sd / np.sqrt(n)) if n > 1 else 0.0
    return {"n": n, "mean": mean, "sd": sd, "ci95": [mean - half, mean + half]}


def paired_contrast(rows, a, b, key):
    """Paired (same seed) difference a - b across seeds, with two-sided t CI."""
    va = {r["seed"]: r[key] for r in rows if r["mode"] == a}
    vb = {r["seed"]: r[key] for r in rows if r["mode"] == b}
    seeds = sorted(set(va) & set(vb))
    d = np.array([va[s] - vb[s] for s in seeds], dtype=float)
    m = mean_ci(d)
    if m["sd"] == 0:
        m.update({"t": None, "p": None})
    else:
        tt = stats.ttest_rel([va[s] for s in seeds], [vb[s] for s in seeds])
        m.update({"t": float(tt.statistic), "p": float(tt.pvalue)})
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--trials", type=int, default=20)
    ap.add_argument("--eta", type=float, default=0.01)
    ap.add_argument("--decay", type=float, default=0.99)
    ap.add_argument("--out", default=str(HERE / "stage1_conditioning.json"))
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--record-vectors", action="store_true",
                    help="also save the 97-dimensional MBON count vectors for Stage 1.5 readout")
    ap.add_argument("--record-dn-vectors", action="store_true",
                    help="also save the 1,314-dimensional DN count vectors for Stage 1.6 readout")
    ap.add_argument("--plastic-target", choices=("kc_mbon", "mbon_dn"), default="kc_mbon",
                    help="synapse class that receives the three-factor update")
    args = ap.parse_args()
    t0 = time.time()
    rows = [run_one(m, s, args.trials, args.eta, args.decay, args.device,
                    record_vectors=args.record_vectors,
                    record_dn_vectors=args.record_dn_vectors,
                    plastic_target=args.plastic_target)
            for s in args.seeds for m in MODES]
    summary = {}
    for m in MODES:
        rr = [r for r in rows if r["mode"] == m]
        summary[m] = {
            "mbon_change_pct_mean": float(np.mean([r["mbon_change_pct"] for r in rr])),
            "mbon_change_pct_sd": float(np.std([r["mbon_change_pct"] for r in rr], ddof=1))
                                  if len(rr) > 1 else 0.0,
            "dw_abs_sum_mean": float(np.mean([r["dw_abs_sum"] for r in rr])),
        }
        if len(rr) > 1:
            summary[m]["mbon_change_pct"] = mean_ci([r["mbon_change_pct"] for r in rr])
            summary[m]["dw_abs_sum"] = mean_ci([r["dw_abs_sum"] for r in rr])
    contrasts = {}
    for key in ("mbon_change_pct", "dw_abs_sum"):
        contrasts[key] = {
            "paired_minus_cs_only": paired_contrast(rows, "paired", "cs_only", key),
            "paired_minus_unpaired": paired_contrast(rows, "paired", "unpaired", key),
        }
    out = {"config": {"seeds": args.seeds, "trials": args.trials, "eta": args.eta,
                      "decay": args.decay, "cs": "left tap ALPN group, 340Hz, 200ms",
                      "rest_ms": 600, "pre_probes": PRE_PROBES,
                      "habituation": HABITUATION,
                      "plastic_target": args.plastic_target},
           "rows": rows, "summary": summary, "contrasts": contrasts,
           "elapsed_s": round(time.time() - t0, 1)}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    print(json.dumps(contrasts, indent=2), flush=True)
    print(f"wrote {args.out} ({time.time()-t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
