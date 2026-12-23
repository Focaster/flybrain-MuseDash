#!/usr/bin/env python3
"""No-brain control: train the same decoder on the stimulus channels only.

For each frame the input is the 8 encoding-channel rates we would inject into
ALPN (ground/air x tap/hold/rapid/release, 0..340 Hz) -- no brain simulation at
all.  Same causal window (W=16) + 8 first differences, same hidden size, same
labels, same train/validation/test charts, same optimisation as the DN decoder.

Run from the repo root:
  python brain/tools/no_brain_baseline.py
Saves brain/malecns/decoder_model_nobrain.pt (192 -> 128 -> 3 MLP).
"""
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

HERE = Path(__file__).resolve().parent
MALECNS = HERE.parent / "malecns"
sys.path.insert(0, str(MALECNS))
import train_decoder as T  # noqa: E402
from decoder import D, W, Decoder, window_features  # noqa: E402
from encoding import RAMP_MS, TYPES, drive_channels  # noqa: E402
from encoding import FRAME_MS as FRAME  # noqa: E402


def drive_matrix(notes, n_frames):
    """(n_frames, 8) channel rates: lane*4 + channel (tap/hold/rapid/release)."""
    out = np.zeros((n_frames, 8), dtype=np.float32)
    for n in notes:
        hit, dur, kind = n["t"], n["dur"], n["kind"]
        last = hit + (dur if kind != "tap" else 0.0)
        base = 0 if n["lane"] == "ground" else 4
        for i in range(max(0, T.frame_of(hit - RAMP_MS)), min(n_frames, T.frame_of(last) + 1)):
            for ch, hz in drive_channels(i * FRAME, hit, kind, dur):
                k = base + ch
                if hz > out[i, k]:
                    out[i, k] = hz
    return out


def main():
    t0 = time.time()
    lane_id = {"ground": 0, "air": 1}
    charts = [T.load_chart(T.CHART, T.TUTORIAL_NAME)] + [T.gen_chart(s) for s in (1, 2, 3, 4, 5)]
    data = {}
    for name, notes in charts:
        end_ms = max(n["t"] + n["dur"] for n in notes) + 1000.0
        n_frames = int(end_ms / FRAME) + 1
        d = drive_matrix(notes, n_frames)
        y = T.build_labels(notes, n_frames)
        data[name] = (notes, d / 340.0, y)
        print(f"drive {name}: notes={len(notes)} frames={n_frames} "
              f"active_channels={(d > 0).any(0).sum()}/8", flush=True)

    train_names = ["random_1", "random_2", "random_4", "random_5"]
    val_name = "random_3"
    train_sets = [(data[n][0], window_features(data[n][1], W), data[n][2]) for n in train_names]
    val = (data[val_name][0], window_features(data[val_name][1], W), data[val_name][2])
    tut = (data[T.TUTORIAL_NAME][0], window_features(data[T.TUTORIAL_NAME][1], W),
           data[T.TUTORIAL_NAME][2])

    Xtr = torch.from_numpy(np.concatenate([s[1] for s in train_sets], axis=0))
    Ytr = torch.from_numpy(np.concatenate([s[2] for s in train_sets], axis=0))
    Xva = torch.from_numpy(val[1]); Yva = val[2]
    Xtu = torch.from_numpy(tut[1]); Ytu = tut[2]
    print(f"features: {Xtr.shape} (8 channels x {W}+{D} frames -> {Xtr.shape[1]} dims)")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    torch.manual_seed(0)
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

    torch.save({"state_dict": model.state_dict(), "din": int(Xtr.shape[1])},
               MALECNS / "decoder_model_nobrain.pt")
    # stand-in artefacts so the existing brain_clone_loop path can load it:
    # dn = 0..7, pca_mean = 0, pca_comp = I/340 -> "PC" == stimulus channel / 340
    np.savez(MALECNS / "decoder_artifacts_nobrain.npz",
             pca_mean=np.zeros(8, dtype=np.float32),
             pca_components=(np.eye(8, dtype=np.float32) / 340.0),
             thresholds=np.array(th, dtype=np.float32),
             W=np.array(W), D=np.array(D))
    print("saved decoder_model_nobrain.pt + decoder_artifacts_nobrain.npz", flush=True)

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
            grade, delta, extra = T.grade_note_abs(n, lp, 0, onsets, mash=pred[:, 2])
            rows.append((n["kind"], grade, delta, extra))
        print("  grades:", dict(Counter(r[1] for r in rows)), "n=", len(rows))
        for kind in TYPES:
            sub = [r for r in rows if r[0] == kind]
            if sub:
                print(f"   {kind}: {dict(Counter(r[1] for r in sub))}")
                ex = [r[3] for r in sub if r[3]]
                if ex[:4]:
                    print("     ", ex[:4])
    print("thresholds", th)
    print(f"done in {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
