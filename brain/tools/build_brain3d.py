#!/usr/bin/env python3
"""Build the browser data for the 3D brain point-cloud viewer.

Inputs:
  --record      brain_clone_loop.py --record  (.npz: t / prob / want / ...)
  --brain-bits  brain_clone_loop.py --record-brain  (.npy: np.packbits(counts>0))
  --neurons     brain/malecns/neurons.parquet  (soma x/y/z + superclass)

Outputs (in --out-dir):
  points.bin    int16 little-endian (n,3)  -> q/32767 in [-1,1]; same scale for all axes
  regions.bin   uint8 (n,)                 -> index into meta["regions"]
  activity.bin.gz  uint8 (frames, ceil(n/8))  -> little-endian bitpacked "spiked this frame"
  meta.json     times / prob / want / active / regions / summary

Usage (from the repo root):
  python brain/tools/build_brain3d.py \
      --record  <record.npz> --brain-bits <brain_bits.npy> \
      --neurons brain/malecns/neurons.parquet \
      --out-dir docs/visualization/brain3d
"""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd

REGION_RULES = [
    ("optic lobe", "#4d8dff", lambda s: s.startswith("ol_") or s.startswith("visual_")),
    ("central brain", "#9a7bff", lambda s: s.startswith("cb_")),
    ("VNC", "#27c7e0", lambda s: s.startswith("vnc_")),
    ("ascending / descending", "#f07db5",
     lambda s: any(k in s for k in ("ascending", "descending", "efferent"))),
    ("other", "#6b7a90", lambda s: True),
]


def region_of(superclass):
    for i, (_, _, rule) in enumerate(REGION_RULES):
        if rule(superclass):
            return i
    return len(REGION_RULES) - 1


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--record", required=True)
    ap.add_argument("--brain-bits", required=True)
    ap.add_argument("--neurons", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--frame-step", type=int, default=2, help="take every Nth 60Hz frame -> 30 fps")
    ap.add_argument("--result-json", default=None,
                    help="optional RESULT line of the clone run (stored in meta)")
    args = ap.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    z = np.load(args.record)
    t = z["t"].astype(np.float32)
    idx = np.arange(0, len(t), args.frame_step)
    times = t[idx].astype(np.float32)

    df = pd.read_parquet(args.neurons)
    xyz = df[["x", "y", "z"]].to_numpy(np.float64)
    mask = np.isfinite(xyz).all(axis=1)
    pts = xyz[mask]
    n_pts, n_all = len(pts), len(df)
    centre = (pts.min(0) + pts.max(0)) / 2.0
    scale = float((pts.max(0) - pts.min(0)).max() / 2.0)
    q = np.rint((pts - centre) / scale * 32767).astype("<i2")
    q.tofile(out / "points.bin")

    sup = df.loc[mask, "superclass"].fillna("NA")
    reg = np.array([region_of(s) for s in sup], dtype=np.uint8)
    reg.tofile(out / "regions.bin")

    bits = np.load(args.brain_bits, mmap_mode="r")
    if bits.shape[0] != len(t):
        raise ValueError(f"brain bits has {bits.shape[0]} frames, record has {len(t)}")
    packed = np.zeros((len(idx), (n_pts + 7) // 8), dtype=np.uint8)
    active = np.zeros(len(idx), dtype=np.int32)
    for s in range(0, len(idx), 64):
        sel = idx[s:s + 64]
        sub = np.unpackbits(np.asarray(bits[sel]), axis=1)[:, :n_all].astype(bool)
        sel_pts = sub[:, mask]
        packed[s:s + 64] = np.packbits(sel_pts, axis=1, bitorder="little")
        active[s:s + 64] = sel_pts.sum(axis=1)
    with gzip.open(out / "activity.bin.gz", "wb", compresslevel=6) as f:
        f.write(packed.tobytes())

    meta = {
        "title": "果蝇全脑 · 3D 点云",
        "subtitle": "MaleCNS v1.0 · 166,700 神经元 · 克隆版 Muse Dash 闭环 · 每帧尖峰活动",
        "n_points": n_pts,
        "n_neurons_total": n_all,
        "frames": len(idx),
        "fps": round(60.0 / args.frame_step, 3),
        "duration_s": round(float(times[-1]) / 1000.0, 2),
        "bytes_per_frame": int(packed.shape[1]),
        "activity_file": "activity.bin.gz",
        "times": [round(float(x), 1) for x in times],
        "prob": np.round(z["prob"][idx], 3).tolist(),
        "want": z["want"][idx].astype(int).tolist(),
        "active": active.tolist(),
        "regions": [{"name": n, "color": c} for n, c, _ in REGION_RULES],
        "coord_scale": 32767.0,
        "notes": {"coords": "int16 q; xyz = q / 32767 (same scale all axes, centred)",
                  "activity": "little-endian bit-packed; bit p of byte p>>3 is neuron p"},
    }
    if args.result_json:
        meta["result"] = json.loads(args.result_json)
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    print(f"points {n_pts}/{n_all} -> points.bin {q.nbytes/1e6:.2f} MB")
    print(f"activity {meta['frames']} frames x {packed.shape[1]} bytes -> "
          f"{packed.nbytes/1e6:.1f} MB; active mean {active.mean():.0f}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
