"""Loadable whole-CNS brain: sensory rates in, descending-neuron rates out.

Wraps Eon Systems' TorchModel (same equations as Shiu et al.) around the
MaleCNS graph. Keeps all state on the GPU so a caller can step the brain in a
loop; the connectome itself is fixed and never trained.

Sensory groups are ALPN (antennal-lobe projection neurons) because they are the
lateralised population closest to the antennae: somaSide is annotated for them,
while ORNs themselves have no side annotation in this release.
"""
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd
import pyarrow  # noqa: F401  (must precede torch)
import torch

HERE = Path(__file__).resolve().parent
FLY = HERE.parent
sys.path.insert(0, str(FLY / "eon" / "fly-brain-main" / "code"))

import run_pytorch as rp  # noqa: E402

INHIBITORY = {"gaba", "glutamate", "glycine"}


def _idx(neur, mask, side=None):
    m = mask if side is None else (mask & (neur["somaSide"] == side))
    return neur.loc[m, "index"].to_numpy()


class Brain:
    def __init__(self, dt=0.5, device="cuda", gain=1.0, min_synapses=1, rewire_seed=None,
                 rewire_mode="perm", rewire_rounds=4):
        self.dt = dt
        self.gain = gain
        self.min_synapses = min_synapses
        self.device = device if torch.cuda.is_available() else "cpu"
        t0 = time.time()

        g = pd.read_parquet(HERE / "graph.parquet")
        self.neur = pd.read_parquet(HERE / "neurons.parquet")
        nt = pd.read_feather(HERE / "body-neurotransmitters-male-cns-v1.0.feather")
        nt = nt[["body", "consensus_nt"]].drop_duplicates("body").set_index("body")

        n = len(self.neur)
        self.n = n
        inh = nt["consensus_nt"].reindex(self.neur["bodyId"].to_numpy())
        sign = np.where(inh.fillna("").str.lower().isin(INHIBITORY).to_numpy(), -1.0, 1.0)
        sign = sign.astype(np.float32)

        pre = g["pre"].to_numpy(np.int32)
        post = g["post"].to_numpy(np.int32)
        weight = g["weight"].to_numpy(np.float32)
        if min_synapses > 1:
            keep = weight >= min_synapses
            pre, post, weight = pre[keep], post[keep], weight[keep]
        if rewire_seed is not None:
            # ablation controls.  "perm": random target permutation (out-degree
            # and weight multiset preserved).  "edge_swap": degree-preserving
            # double-edge swaps (in/out degrees and per-edge weights preserved).
            rng = np.random.default_rng(rewire_seed)
            if rewire_mode == "perm":
                perm = rng.permutation(len(post))
                post = post[perm]
                weight = weight[perm]
            elif rewire_mode == "edge_swap":
                post = post.copy()
                n_edges = len(post)
                for _ in range(rewire_rounds):
                    perm = rng.permutation(n_edges)
                    a, b = perm[0::2], perm[1::2]
                    m = post[a] != post[b]
                    pa, pb = post[a[m]].copy(), post[b[m]].copy()
                    post[a[m]] = pb
                    post[b[m]] = pa
        w = weight * sign[pre] * gain
        idx = torch.from_numpy(np.vstack([post, pre]).astype(np.int64))
        weights = torch.sparse_coo_tensor(idx, torch.from_numpy(w), (n, n))
        weights = weights.to(torch.float32).coalesce().to_sparse_csr().to(self.device)

        alpn = self.neur["class"].fillna("") == "ALPN"
        self.alpn_l = _idx(self.neur, alpn, "L")
        self.alpn_r = _idx(self.neur, alpn, "R")
        self.dn = self.neur.loc[self.neur["superclass"] == "descending_neuron", "index"].to_numpy()

        self.model = rp.TorchModel(1, n, dt, rp.MODEL_PARAMS, weights,
                                   exc_indices=[], device=self.device)
        self.rates = torch.zeros(1, n, device=self.device)
        self.state = self.model.state_init()
        print(f"brain ready on {self.device}: {n:,} neurons, dt={dt} ms, "
              f"ALPN L/R={len(self.alpn_l)}/{len(self.alpn_r)}, "
              f"DN={len(self.dn)} ({time.time()-t0:.0f}s)", flush=True)

    def step(self, drive, n_steps):
        """drive: {neuron_index_or_array: rate_hz}. Returns per-neuron spike counts."""
        self.rates.zero_()
        for key, hz in drive.items():
            self.rates[0, torch.as_tensor(key, device=self.device, dtype=torch.long)] = hz

        counts = torch.zeros(self.n, device=self.device)
        cond, delay, spikes, v, refrac = self.state
        with torch.no_grad():
            for _ in range(n_steps):
                cond, delay, spikes, v, refrac = self.model(
                    self.rates, cond, delay, spikes, v, refrac)
                counts += (spikes[0] > 0).to(counts.dtype)
        self.state = (cond, delay, spikes, v, refrac)
        return counts.cpu().numpy()
