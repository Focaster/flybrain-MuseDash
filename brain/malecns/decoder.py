"""DN activity -> button decoder, shared by training and the closed loop.

Features are causal: a row only looks at DN frames up to that frame
(W-frame window, newest first, plus D short-lag first differences on the
128 PCA components).  The network is trained by behaviour cloning.
"""
import numpy as np
import torch
import torch.nn as nn

W = 16
D = 8


class Decoder(nn.Module):
    def __init__(self, din):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(din, 128), nn.ReLU(),
                                 nn.Dropout(0.1), nn.Linear(128, 3))

    def forward(self, x):
        return self.net(x)


def window_features(pcs, W, D=D):
    """(n, d) PCA rows -> (n, (W+D)*d); row i only uses rows <= i."""
    n = len(pcs)
    d = pcs.shape[1]
    X = np.zeros((n, (W + D) * d), dtype=np.float32)
    for k in range(W):
        if k == 0:
            X[:, :d] = pcs
        elif k < n:
            X[:, k * d:(k + 1) * d] = np.vstack(
                [np.zeros((k, d), dtype=np.float32), pcs[:-k]])
    d1 = np.zeros_like(pcs)
    d1[1:] = pcs[1:] - pcs[:-1]
    for k in range(D):
        if k < n:
            X[:, (W + k) * d:(W + k + 1) * d] = (
                d1 if k == 0 else np.vstack(
                    [np.zeros((k, d), dtype=np.float32), d1[:-k]]))
    return X


def features_from_history(hist, W=W, D=D):
    """Online feature row from a newest-first history (at most W PCA rows).

    Before the history is full it treats missing frames as zeros (like the
    original closed-loop client; the first training note is at t=2.68 s, long
    after the window fills).
    """
    rows = list(hist)[:W]
    d = rows[0].shape[0]
    zeros = np.zeros(d, dtype=np.float32)
    feats = [rows[k] if k < len(rows) else zeros for k in range(W)]
    for k in range(D):
        a = rows[k] if k < len(rows) else zeros
        b = rows[k + 1] if k + 1 < len(rows) else zeros
        feats.append(a - b)
    return np.concatenate(feats).astype(np.float32)


def load_decoder(model_path, artifacts_path, device):
    """Return (eval-mode Decoder on `device`, artifacts dict with pca_*/W/D)."""
    art = np.load(artifacts_path)
    ckpt = torch.load(model_path, map_location="cpu")
    model = Decoder(int(ckpt["din"]))
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    return model.to(device), art
