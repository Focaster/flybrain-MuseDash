"""Train the DN -> action decoder (behaviour cloning) for the Muse Dash loop.

Generates training charts with rule-bot labels, simulates the brain, fits a
PCA + causal-window MLP with three heads (ground / air / mash), then evaluates
on the held-out tutorial chart.
"""
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from brain import Brain  # noqa: E402
from decoder import D, Decoder, W, window_features  # noqa: E402
from encoding import CHANNELS, RAMP_MS, TYPES, drive_channels  # noqa: E402
from encoding import FRAME_MS as FRAME  # noqa: E402

DT = 2.0
PERFECT_MS, GREAT_MS, HOLD_GRACE = 45.0, 90.0, 60.0
CHART = str(Path(__file__).resolve().parents[2] / "clone" / "charts" / "tutorial_easy.json")
TUTORIAL_NAME = "tutorial"


def frame_of(ms):
    return int(round(ms / FRAME))


def steps_for_frame(i):
    # 8+8+9 substeps of 2 ms = 50 ms per 3 frames = 60 Hz on average
    return 9 if i % 3 == 2 else 8


def load_chart(path, name):
    d = json.load(open(path, encoding="utf-8"))
    notes = []
    for n in d["notes"]:
        if n.get("kind") == "trap":
            continue
        notes.append({"t": float(n["t"]), "lane": n["lane"],
                      "kind": n.get("kind", "tap"), "dur": float(n.get("dur", 0.0))})
    return name, notes


def gen_chart(seed, duration=40000.0):
    rng = random.Random(seed)
    notes = []
    t = 3000.0
    while t < duration:
        lane = rng.choice(["ground", "air"])
        r = rng.random()
        if r < 0.70:
            kind, dur = "tap", 0.0
        elif r < 0.85:
            kind, dur = "hold", 480.0
        else:
            kind, dur = "rapid", rng.choice([800.0, 1200.0])
        notes.append({"t": t, "lane": lane, "kind": kind, "dur": dur})
        if rng.random() < 0.25:
            other = "air" if lane == "ground" else "ground"
            notes.append({"t": t, "lane": other, "kind": "tap", "dur": 0.0})
        if kind == "tap":
            t += rng.choice([250.0, 350.0, 500.0, 750.0])
        elif kind == "hold" and rng.random() < 0.5:
            # the tutorial places a chord only 20 ms after a hold ends
            t += dur + rng.choice([20.0, 50.0, 100.0])
        else:
            t += dur + rng.choice([200.0, 300.0, 400.0])
    return f"random_{seed}", notes


def build_labels(notes, n_frames):
    target = np.zeros((n_frames, 3), dtype=np.float32)   # ground, air, mash
    idx = np.arange(n_frames) * FRAME
    lane_id = {"ground": 0, "air": 1}
    for n in notes:
        li = lane_id[n["lane"]]
        hit = n["t"]
        if n["kind"] == "tap":
            target[(idx >= hit) & (idx < hit + 45.0), li] = 1
        elif n["kind"] == "hold":
            target[(idx >= hit) & (idx < hit + n["dur"]), li] = 1
        elif n["kind"] == "rapid":
            # dedicated "mash mode" head: the client turns it into a 50 ms
            # press cadence (a motor primitive), rather than training the
            # network's fast pulse output directly
            target[(idx >= hit) & (idx < hit + n["dur"]), 2] = 1
    return target


def simulate(b, notes, end_ms):
    n_frames = int(end_ms / FRAME) + 1
    groups = {"ground": np.array_split(np.asarray(b.alpn_l), CHANNELS),
              "air": np.array_split(np.asarray(b.alpn_r), CHANNELS)}
    drives = [dict() for _ in range(n_frames)]
    for n in notes:
        hit, dur, kind = n["t"], n["dur"], n["kind"]
        last = hit + (dur if kind != "tap" else 0.0)
        for i in range(max(0, frame_of(hit - RAMP_MS)), min(n_frames, frame_of(last) + 1)):
            for ch, hz in drive_channels(i * FRAME, hit, kind, dur):
                grp = tuple(groups[n["lane"]][ch])
                if hz > drives[i].get(grp, 0.0):
                    drives[i][grp] = hz
    torch.manual_seed(11)
    torch.cuda.manual_seed_all(11)
    b.state = b.model.state_init()
    b.rates.zero_()
    dn = b.dn
    act = np.zeros((n_frames, len(dn)), dtype=np.float32)
    for i in range(n_frames):
        act[i] = b.step(drives[i], steps_for_frame(i))[dn]
    return act


def grade_note_abs(n, lane_pred, offset, onsets, mash=None):
    if n["kind"] == "rapid" and mash is not None:
        a = max(0, int(round(n["t"] / FRAME)) - offset)
        e = max(0, int(round((n["t"] + n["dur"]) / FRAME)) - offset)
        frac = float(mash[a:e].mean()) if e > a else 0.0
        return ("GREAT" if frac >= 0.8 else "MISS"), None, f" mash={frac:.2f}"
    # onset times are relative to the evaluated window; add the frame offset
    win_ms = [((o + offset) * FRAME) for o in onsets]
    cand = [ms for ms in win_ms if abs(ms - n["t"]) <= 160.0]
    if not cand:
        return "MISS", None, ""
    # choose the onset closest to hit; also convert back to relative index for hold/rapid checks
    best_ms = min(cand, key=lambda ms: abs(ms - n["t"]))
    delta = best_ms - n["t"]
    if abs(delta) <= PERFECT_MS:
        grade = "PERFECT"
    elif abs(delta) <= GREAT_MS:
        grade = "GREAT"
    else:
        grade = "MISS"
    extra = ""
    rel_onsets = [o for o in onsets if abs((o + offset) * FRAME - n["t"]) <= 160.0]
    if n["kind"] == "hold" and rel_onsets:
        a = int(round(n["t"] / FRAME)) - offset
        e = int(round((n["t"] + n["dur"]) / FRAME)) - offset
        a, e = max(0, a), max(0, e)
        held = lane_pred[a:e]
        frac = float(held.mean()) if len(held) else 0.0
        rel = next((i for i in range(e, len(lane_pred)) if not lane_pred[i]), None)
        rel_d = ((rel + offset) * FRAME - (n["t"] + n["dur"])) if rel is not None else None
        extra = f" held={frac:.2f} rel={None if rel_d is None else round(rel_d)}"
        if frac < 0.8 or rel_d is None or abs(rel_d) > HOLD_GRACE:
            grade = "MISS" if grade != "PERFECT" else "GREAT"
    return grade, delta, extra


def main():
    t0 = time.time()
    lane_id = {"ground": 0, "air": 1}
    rewire = "--rewire" in sys.argv[1:]      # control: train on a rewired brain
    suffix = "_rewire" if rewire else ""
    b = Brain(dt=DT, device="cuda", gain=0.62, min_synapses=5,
              rewire_seed=12345 if rewire else None, rewire_mode="perm")

    charts = [load_chart(CHART, TUTORIAL_NAME)] + [gen_chart(s) for s in (1, 2, 3, 4, 5)]
    cache_dir = HERE / ".simcache"
    cache_dir.mkdir(exist_ok=True)
    data = {}
    for name, notes in charts:
        end_ms = max(n["t"] + n["dur"] for n in notes) + 1000.0
        cf = cache_dir / f"{name}_60hz_h100{suffix}.npz"
        if cf.exists():
            z = np.load(cf)
            act, target = z["act"], z["target"]
        else:
            act = simulate(b, notes, end_ms)
            target = build_labels(notes, len(act))
            np.savez_compressed(cf, act=act, target=target)
        data[name] = (notes, act, target)
        print(f"sim {name}: notes={len(notes)} frames={len(act)} "
              f"meanDN={act.sum(1).mean():.1f} elapsed={time.time()-t0:.0f}s", flush=True)

    # PCA on random charts only (unsupervised)
    train_names = ["random_1", "random_2", "random_4", "random_5"]
    val_name = "random_3"
    all_act = np.concatenate([data[n][1] for n in train_names], axis=0)
    mean_act = all_act.mean(0)
    from sklearn.decomposition import PCA
    pca = PCA(n_components=128, random_state=0).fit(all_act - mean_act)
    print(f"PCA done ({time.time()-t0:.0f}s), var explained={pca.explained_variance_ratio_.sum():.3f}")

    def pcs_of(act):
        return ((act - mean_act) @ pca.components_.T).astype(np.float32)

    def make_xy(name):
        notes, act, target = data[name]
        return notes, window_features(pcs_of(act), W), target

    train_sets = [make_xy(n) for n in train_names]
    val = make_xy(val_name)
    tut = make_xy(TUTORIAL_NAME)

    Xtr = torch.from_numpy(np.concatenate([t[1] for t in train_sets], axis=0))
    Ytr = torch.from_numpy(np.concatenate([t[2] for t in train_sets], axis=0))
    Xva = torch.from_numpy(val[1]); Yva = val[2]
    Xtu = torch.from_numpy(tut[1]); Ytu = tut[2]

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = Decoder(Xtr.shape[1]).to(device)
    posw = (Ytr.shape[0] - Ytr.sum(0)) / (Ytr.sum(0) + 1.0)
    lossf = nn.BCEWithLogitsLoss(pos_weight=posw.to(device))
    opt = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-4)
    Xtr_d, Ytr_d = Xtr.to(device), Ytr.to(device)
    bs = 256
    for epoch in range(40):
        perm = torch.randperm(len(Xtr_d), device=device)
        tot = 0.0
        for s in range(0, len(Xtr_d), bs):
            idx = perm[s:s + bs]
            opt.zero_grad()
            loss = lossf(model(Xtr_d[idx]), Ytr_d[idx])
            loss.backward()
            opt.step()
            tot += loss.item() * len(idx)
        if epoch % 10 == 9:
            print(f"epoch {epoch+1} loss={tot/len(Xtr_d):.4f}", flush=True)

    model.eval()
    with torch.no_grad():
        lv = model(Xva.to(device)).cpu().numpy()
        lt = model(Xtu.to(device)).cpu().numpy()
    # per-head threshold on validation (max frame F1)
    th = []
    for li in range(3):
        best = (0.5, -1)
        for t in np.linspace(0.05, 0.95, 19):
            pr = (lv[:, li] > t).astype(int)
            yy = Yva[:, li]
            tp = int(((pr == 1) & (yy == 1)).sum())
            fp = int(((pr == 1) & (yy == 0)).sum())
            fn = int(((pr == 0) & (yy == 1)).sum())
            f1 = 2 * tp / max(1, 2 * tp + fp + fn)
            if f1 > best[1]:
                best = (float(t), f1)
        th.append(best[0])
        print(f"val threshold {('ground','air','mash')[li]} = {best[0]:.2f} (F1={best[1]:.2f})")
    pred_tut = np.stack([(lt[:, li] > th[li]).astype(int) for li in range(3)], axis=1)
    pred_val = np.stack([(lv[:, li] > th[li]).astype(int) for li in range(3)], axis=1)
    # artifacts for the real-time closed-loop client
    np.savez(HERE / f"decoder_artifacts{suffix}.npz",
             pca_mean=mean_act.astype(np.float32),
             pca_components=pca.components_.astype(np.float32),
             thresholds=np.array(th, dtype=np.float32),
             W=np.array(W), D=np.array(D))
    torch.save({"state_dict": model.state_dict(), "din": int(Xtr.shape[1])},
               HERE / f"decoder_model{suffix}.pt")
    print(f"saved decoder_artifacts{suffix}.npz + decoder_model{suffix}.pt", flush=True)
    for nm, notes, pred, yt in (("validation", val[0], pred_val, Yva),
                                ("tutorial", tut[0], pred_tut, Ytu)):
        print(f"=== {nm}")
        for li, lname in enumerate(("ground", "air", "mash")):
            tp = int(((pred[:, li] == 1) & (yt[:, li] == 1)).sum())
            fp = int(((pred[:, li] == 1) & (yt[:, li] == 0)).sum())
            fn = int(((pred[:, li] == 0) & (yt[:, li] == 1)).sum())
            print(f"  frame {lname}: P={tp/max(1,tp+fp):.2f} R={tp/max(1,tp+fn):.2f}")
        rows = []
        for n in notes:
            li = lane_id[n["lane"]]
            lp = pred[:, li]
            onsets = [i for i in range(1, len(lp)) if lp[i] and not lp[i - 1]]
            grade, delta, extra = grade_note_abs(n, lp, 0, onsets, mash=pred[:, 2])
            rows.append((n["kind"], grade, delta, extra))
        print("  grades:", dict(Counter(r[1] for r in rows)), "n=", len(rows))
        for kind in TYPES:
            sub = [r for r in rows if r[0] == kind]
            if sub:
                print(f"   {kind}: {dict(Counter(r[1] for r in sub))}")
                ex = [r[3] for r in sub if r[3]]
                if ex[:4]:
                    print("     ", ex[:4])
    print(f"done in {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
