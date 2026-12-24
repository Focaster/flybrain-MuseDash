"""Stage 1.8: minimal single-channel -> single-DN closed-loop reflex task.

One ALPN channel is the cue (left tap group, 340 Hz for 200 ms).  The only
output unit is global DN 1210, the DN with the largest net MBON->DN input
(three synapses, sum |w| = 184 after gain).  After 3 cue presentations and 5
CS-only probes, a per-seed threshold is set to the median of those 5 probe
counts.  Each of 20 trials is scored as a hit when the DN fires at least the
threshold count during the cue:

  operant : a hit delivers dopamine +1 (the output controls the reward)
  random  : dopamine +1 with p=.5, independently of the DN (same timing)

Five CS-only probes after training measure the response.  This is a much
smaller task than Muse Dash: one channel in, one neuron out, one bit of
feedback.  A positive result would call for reaching the game; a negative
one says this single-synapse-class route did not make even this simplest
loop learn.

    python brain/malecns/stage1_reflex.py --seeds 0 1 2 --out /tmp/reflex.json
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from brain import Brain  # noqa: E402
from stage1_conditioning import mean_ci, paired_contrast  # noqa: E402

CS_STEPS = 100
REST_STEPS = 300
HABITUATION = 3
PRE_PROBES = 5
POST_PROBES = 5
DN_GLOBAL = 1210
MODES = ("operant", "random")
METRICS = ("dn_change_pct", "post_mean", "hit_rate_change", "post_hit_rate",
           "dw_abs_sum", "train_hit_rate")


def run_one(mode, seed, trials=20, eta=0.01, decay=0.99, device="cuda",
            dn_global=DN_GLOBAL):
    torch.manual_seed(seed)
    b = Brain(dt=2.0, device=device, gain=0.62, min_synapses=5,
              plasticity=True, eta=eta, trace_decay=decay,
              plastic_target="mbon_dn")
    dn_pos = int(np.where(b.dn == dn_global)[0][0])
    g0 = torch.as_tensor(np.array_split(b.alpn_l, 4)[0], device=b.device)

    def cue():
        c = b.step({g0: 340.0}, CS_STEPS)
        return int(c[dn_global])

    def cue_rest():
        c = cue()
        b.step({}, REST_STEPS)
        return c

    habituation = [cue_rest() for _ in range(HABITUATION)]
    pre = [cue_rest() for _ in range(PRE_PROBES)]
    threshold = float(np.median(pre))
    pre_hits = [int(c >= threshold) for c in pre]

    w0 = b.plastic_weights()
    rng = np.random.default_rng(seed ^ 0xA17E)
    counts, hits, da_values = [], [], []
    for _ in range(trials):
        c = cue()
        hit = int(c >= threshold)
        counts.append(c)
        hits.append(hit)
        if mode == "operant":
            da = 1.0 if hit else 0.0
        elif mode == "random":
            da = float(rng.random() < 0.5)
        else:
            raise ValueError(mode)
        da_values.append(da)
        if da:
            b.reward(da)
        b.step({}, REST_STEPS)

    post = [cue_rest() for _ in range(POST_PROBES)]
    post_hits = [int(c >= threshold) for c in post]
    w1 = b.plastic_weights()
    d = w1.astype(np.float64) - w0.astype(np.float64)
    pre_mean = float(np.mean(pre))
    post_mean = float(np.mean(post))
    out = {
        "mode": mode, "seed": seed, "trials": trials, "eta": eta, "decay": decay,
        "plastic_target": "mbon_dn", "dn_global": int(dn_global), "dn_position": dn_pos,
        "threshold": threshold, "habituation": habituation,
        "pre_counts": pre, "post_counts": post, "train_counts": counts,
        "pre_mean": pre_mean, "post_mean": post_mean,
        "dn_change_pct": 100.0 * (post_mean / pre_mean - 1.0),
        "pre_hits": pre_hits, "post_hits": post_hits,
        "pre_hit_rate": float(np.mean(pre_hits)), "post_hit_rate": float(np.mean(post_hits)),
        "hit_rate_change": float(np.mean(post_hits) - np.mean(pre_hits)),
        "train_hit_rate": float(np.mean(hits)),
        "first_half_hit_rate": float(np.mean(hits[: trials // 2])),
        "second_half_hit_rate": float(np.mean(hits[trials // 2:])),
        "reward_count": int(np.sum(da_values)),
        "dw_abs_sum": float(np.abs(d).sum()), "dw_mean": float(d.mean()),
        "changed_edges": int((d != 0).sum()),
        "plastic_updates": int(b.plastic_updates), "da_sum": float(b.plastic_da_sum),
    }
    print(f"{mode:7s} seed={seed} DN@{dn_global} thr={threshold:.1f} "
          f"pre={pre_mean:.1f} post={post_mean:.1f} ({out['dn_change_pct']:+.1f}%) "
          f"hits {out['pre_hit_rate']:.2f}->{out['post_hit_rate']:.2f} "
          f"train={out['train_hit_rate']:.2f} rewards={out['reward_count']} "
          f"|dw|={out['dw_abs_sum']:.1f}", flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--trials", type=int, default=20)
    ap.add_argument("--eta", type=float, default=0.01)
    ap.add_argument("--decay", type=float, default=0.99)
    ap.add_argument("--dn-global", type=int, default=DN_GLOBAL)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--out", default=str(HERE / "stage1_reflex.json"))
    args = ap.parse_args()
    t0 = time.time()
    rows = [run_one(m, s, args.trials, args.eta, args.decay, args.device,
                    args.dn_global)
            for s in args.seeds for m in MODES]
    summary = {m: {k: mean_ci([r[k] for r in rows if r["mode"] == m]) for k in METRICS}
               for m in MODES}
    contrasts = {k: {f"{a}_minus_{b}": paired_contrast(rows, a, b, k) for b in ("random",)}
                 for a in ("operant",) for k in METRICS}
    out = {"config": {"seeds": args.seeds, "trials": args.trials, "eta": args.eta,
                      "decay": args.decay, "dn_global": args.dn_global,
                      "plastic_target": "mbon_dn",
                      "cue": "left tap ALPN group, 340Hz, 200ms",
                      "threshold": "median of 5 pre-training cues per seed",
                      "habituation": HABITUATION, "pre_probes": PRE_PROBES,
                      "post_probes": POST_PROBES, "random_p": 0.5},
           "rows": rows, "summary": summary, "contrasts": contrasts,
           "elapsed_s": round(time.time() - t0, 1)}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    print(json.dumps(contrasts, indent=2), flush=True)
    print(f"wrote {args.out} ({time.time()-t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
