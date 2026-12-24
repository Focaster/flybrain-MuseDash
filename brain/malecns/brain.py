"""Loadable whole-CNS brain: sensory rates in, descending-neuron rates out.

Wraps Eon Systems' TorchModel (same equations as Shiu et al.) around the
MaleCNS graph. Keeps all state on the GPU so a caller can step the brain in a
loop. The connectome is frozen by default; `plasticity=True` adds an optional
three-factor rule on one synapse class (eligible from per-substep spikes,
update on a scalar dopamine signal).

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
    PLASTIC_TARGETS = ("kc_mbon", "mbon_dn")

    def __init__(self, dt=0.5, device="cuda", gain=1.0, min_synapses=1, rewire_seed=None,
                 rewire_mode="perm", rewire_rounds=4, plasticity=False, eta=0.01,
                 trace_decay=0.99, plastic_target="kc_mbon"):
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
        self.plasticity = bool(plasticity)
        self.eta = float(eta)
        self.trace_decay = float(trace_decay)
        self.plastic_target = plastic_target
        self.plastic_updates = 0
        self.plastic_da_sum = 0.0
        if self.plasticity:
            self._init_plasticity()
        print(f"brain ready on {self.device}: {n:,} neurons, dt={dt} ms, "
              f"ALPN L/R={len(self.alpn_l)}/{len(self.alpn_r)}, "
              f"DN={len(self.dn)} ({time.time()-t0:.0f}s)", flush=True)

    def _init_plasticity(self):
        """Index the chosen synapse class and allocate its eligibility trace.

        The CSR matrix is (post, pre): row r lists all inputs to neuron r.
        Only edges existing in the --min_synapses graph take part.  KC->MBON
        is the conditioned-response target; MBON->DN is the output-side target.
        """
        if self.plastic_target not in self.PLASTIC_TARGETS:
            raise ValueError(f"unknown plastic_target {self.plastic_target!r}")
        cls = self.neur["class"].fillna("").to_numpy()
        sup = self.neur["superclass"].fillna("").to_numpy()
        is_kc = torch.as_tensor(cls == "Kenyon_Cell", device=self.device)
        is_mbon = torch.as_tensor(cls == "MBON", device=self.device)
        is_dn = torch.as_tensor(sup == "descending_neuron", device=self.device)
        if self.plastic_target == "kc_mbon":
            pre_mask, post_mask = is_kc, is_mbon
        else:
            pre_mask, post_mask = is_mbon, is_dn
        w = self.model.weights
        crow, col = w.crow_indices(), w.col_indices()
        rows = torch.repeat_interleave(
            torch.arange(self.n, device=self.device), crow[1:] - crow[:-1])
        sel = post_mask[rows] & pre_mask[col]
        self.plastic_idx = sel.nonzero(as_tuple=False).squeeze(1)
        self.plastic_pre = col[sel]
        self.plastic_post = rows[sel]
        self.elig = torch.zeros(self.plastic_idx.numel(), device=self.device)
        self.plastic_w0 = w.values()[self.plastic_idx].detach().clone()
        self.plastic_sign = torch.sign(self.plastic_w0)
        mag = self.plastic_w0.abs()
        self.plastic_lo = torch.where(self.plastic_w0 < 0, -mag * 4.0, mag * 0.05)
        self.plastic_hi = torch.where(self.plastic_w0 < 0, -mag * 0.05, mag * 4.0)
        print(f"three-factor plasticity: {self.plastic_idx.numel():,} {self.plastic_target} edges, "
              f"{int((self.plastic_w0 > 0).sum())} excitatory / "
              f"{int((self.plastic_w0 < 0).sum())} inhibitory, "
              f"eta={self.eta}, decay={self.trace_decay}", flush=True)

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
                if self.plasticity:
                    sp = spikes[0] > 0
                    self.elig.mul_(self.trace_decay).add_(
                        sp[self.plastic_pre].to(self.elig.dtype)
                        * sp[self.plastic_post].to(self.elig.dtype))
        self.state = (cond, delay, spikes, v, refrac)
        return counts.cpu().numpy()

    def reward(self, da):
        """Deliver scalar dopamine: dW = eta * da * eligibility * sign(w0).

        The eligibility trace is always decaying; a reward only reads it.  The
        input target is all-excitatory so sign(w0)==+1 there; MBON->DN also has
        inhibitory edges.  Positive dopamine strengthens an edge in its current
        direction (excitatory more positive, inhibitory more negative), and the
        bounds on |w| keep its sign and stop runaway changes.
        """
        if not self.plasticity:
            raise RuntimeError("reward() needs Brain(..., plasticity=True)")
        self.plastic_updates += 1
        self.plastic_da_sum += float(da)
        if da == 0.0:
            return
        with torch.no_grad():
            vals = self.model.weights.values()
            vals[self.plastic_idx] += self.eta * float(da) * self.elig * self.plastic_sign
            # advanced indexing returns a copy, so clamp before the write-back
            vals[self.plastic_idx] = vals[self.plastic_idx].clamp(
                self.plastic_lo, self.plastic_hi)

    def plastic_weights(self):
        """Current target weight vector as a numpy copy (for snapshots)."""
        return self.model.weights.values()[self.plastic_idx].detach().cpu().numpy().copy()

    def set_plastic_weights(self, values):
        """Restore a snapshot made by plastic_weights() (board order is fixed)."""
        values = np.asarray(values, dtype=np.float32)
        if values.shape != (self.plastic_idx.numel(),):
            raise ValueError(f"plastic weight snapshot has {values.shape}, expected "
                             f"({self.plastic_idx.numel()},)")
        with torch.no_grad():
            vals = self.model.weights.values()
            vals[self.plastic_idx] = torch.as_tensor(values, device=self.device).clamp(
                self.plastic_lo, self.plastic_hi)
