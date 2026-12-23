"""Step 1: does the type-coded stimulation produce sustained / repeated
DN activity?  Single note, left side; hold -> sustained 0..400 ms,
rapid -> 40 ms on / 40 ms off pulses 0..400 ms, tap -> ramp only.
Prints mean DN firing rate per 80 ms bin (DN spike counts per frame summed
over all 1314 DN, averaged over 5 frames)."""
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from brain import Brain  # noqa: E402

DT, STEPS = 2.0, 8
FRAME = 16
TYPES = ("tap", "hold", "rapid")


def main():
    b = Brain(dt=DT, device="cuda", gain=0.62, min_synapses=5)
    groups = np.array_split(np.asarray(b.alpn_l), 3)
    dn = b.dn
    frames = np.arange(-320, 640, FRAME)
    out = {}
    for ti, kind in enumerate(TYPES):
        torch.manual_seed(1234)
        torch.cuda.manual_seed_all(1234)
        b.state = b.model.state_init()
        b.rates.zero_()
        rates = np.zeros(len(frames), dtype=np.float32)
        grp = groups[ti]
        for i, t in enumerate(frames):
            drive = {}
            if -320 <= t <= 0:
                drive[tuple(grp)] = 340.0 * (1.0 - (0 - t) / 320.0)
            elif kind == "hold" and 0 < t <= 400:
                drive[tuple(grp)] = 340.0
            elif kind == "rapid" and 0 < t <= 400 and (t % 80) < 40:
                drive[tuple(grp)] = 340.0
            counts = b.step(drive, STEPS)
            rates[i] = counts[dn].sum()
        out[kind] = rates

    bins = frames.reshape(-1, 5).mean(axis=1)  # 12 bins of 80 ms
    print("bin_mid_ms " + " ".join(f"{kind:>8}" for kind in TYPES))
    for j, t in enumerate(bins):
        print(f"{t:8.0f} " + " ".join(f"{out[k][5*j:5*j+5].mean():8.1f}" for k in TYPES))
    # simple scores
    hold = out["hold"][20:]   # t >= 0
    tap = out["tap"][20:]
    rapid = out["rapid"][20:]
    print("post 0..400 ms mean DN spikes/frame: "
          f"tap={tap[:25].mean():.1f} hold={hold[:25].mean():.1f} rapid={rapid[:25].mean():.1f}")
    print("pre -320..0 ms mean: tap={:.1f} hold={:.1f} rapid={:.1f}".format(
        out['tap'][:20].mean(), out['hold'][:20].mean(), out['rapid'][:20].mean()))


if __name__ == "__main__":
    main()
