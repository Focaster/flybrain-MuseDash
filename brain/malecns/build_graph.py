"""Filter the raw MaleCNS segment graph down to the 166,700 annotated neurons.

The published flat-connectome file is segment-level: it also contains fragments,
glia and other non-neuronal bodies (151.9M rows / 311.8M synapses). A neural
simulation needs the neuron-only graph, so both endpoints are restricted to rows
with a non-null superclass - the same filter that yields the "166,700 neurons"
figure quoted for the dataset.

Outputs (both indexed 0..N-1, so the simulator can use them directly):
  malecns/graph.parquet    pre, post, weight
  malecns/neurons.parquet  bodyId, type, superclass, side, soma x/y/z
"""
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.feather as fe

HERE = Path(__file__).resolve().parent
RAW = HERE / "connectome-weights-male-cns-v1.0-minconf-0.5.feather"
ANN = HERE / "body-annotations-male-cns-v1.0-minconf-0.5.feather"

t0 = time.time()
ann = pd.read_feather(ANN)
neurons = ann[ann["superclass"].notna()].copy()
neurons = neurons.sort_values("bodyId").reset_index(drop=True)
neurons["index"] = np.arange(len(neurons), dtype=np.int32)
print(f"neurons: {len(neurons):,}  ({time.time()-t0:.0f}s)")

body2idx = pd.Series(neurons["index"].to_numpy(), index=neurons["bodyId"].to_numpy())

# somaLocation is a 3-vector per neuron (already in the table)
loc = neurons["somaLocation"]
xyz = np.full((len(neurons), 3), np.nan, dtype=np.float32)
for i, v in enumerate(loc):
    if v is not None and len(v) == 3:
        xyz[i] = v
print(f"neurons with soma coordinates: {int(np.isfinite(xyz[:, 0]).sum()):,}")

neurons[["index", "bodyId", "type", "superclass", "class", "somaSide",
         "dimorphism", "fruDsx", "statusLabel"]].assign(
    x=xyz[:, 0], y=xyz[:, 1], z=xyz[:, 2]
).to_parquet(HERE / "neurons.parquet", index=False)

# --- edges ----------------------------------------------------------------
t1 = time.time()
tbl = fe.read_table(RAW, columns=["body_pre", "body_post", "weight"])
pre = tbl["body_pre"].to_numpy()
post = tbl["body_post"].to_numpy()
w = tbl["weight"].to_numpy()
print(f"raw edges: {len(pre):,}  ({time.time()-t1:.0f}s)")

t2 = time.time()
mask = np.isin(pre, neurons["bodyId"].to_numpy()) & np.isin(post, neurons["bodyId"].to_numpy())
print(f"neuron-only edges: {int(mask.sum()):,}  ({time.time()-t2:.0f}s)")

pre_i = body2idx.reindex(pre[mask]).to_numpy(dtype=np.int32)
post_i = body2idx.reindex(post[mask]).to_numpy(dtype=np.int32)
w_f = w[mask].astype(np.int32)

pd.DataFrame({
    "pre": pre_i, "post": post_i, "weight": w_f,
}).to_parquet(HERE / "graph.parquet", index=False)

print(f"saved graph: {len(pre_i):,} connections, "
      f"{int(w_f.sum()):,} synapses, {len(neurons):,} neurons")
print(f"total {time.time()-t0:.0f}s")
