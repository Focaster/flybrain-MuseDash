"""Closed-loop client: the game (clone or the real Muse Dash adapter) is the TCP
server on 8765 and sends visible notes every frame; this client encodes them
into ALPN stimulation (encoding.py), steps the brain, decodes DN activity
(decoder.py) and answers with immediate press/release events.

  --source   clone (Godot) | real (the muse dash adapter)
  --ablation none | swap | rewire | rewire_swap | randdecoder | silence |
             shuf_time | swap_out

The control thresholds below (hysteresis / chord alignment / mash cadence)
were tuned on a closed-loop tutorial trace; the validation thresholds stored in
decoder_artifacts.npz are a record, not what this client uses.
"""
import argparse
import json
import socket
import sys
import time
from collections import deque
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from brain import Brain  # noqa: E402
from decoder import Decoder, features_from_history, load_decoder  # noqa: E402
from encoding import CHANNELS, drive_channels  # noqa: E402

DT = 2.0
GAIN = 0.62
MIN_SYNAPSES = 5
REWIRE_SEED = 12345

# closed-loop control, tuned on the tutorial trace (see README: honest limits)
HI = np.array([0.3, 0.3], dtype=np.float32)   # press above this probability
LO = np.array([0.2, 0.2], dtype=np.float32)   # release below
ALIGN_NEAR, ALIGN_MAX = 0.2, 2               # chord alignment
MASH_HI, MASH_LO = 0.5, 0.3                   # mash-mode hysteresis
MASH_PERIOD_MS, MASH_ON_MS = 50.0, 20.0       # mash cadence
AIRBORNE_MS = 460.0   # Muse Dash: cannot jump again while airborne; a ground press dives back

ABLATIONS = ("none", "swap", "rewire", "rewire_swap", "randdecoder",
             "silence", "shuf_time", "swap_out")


def parse_args():
    ap = argparse.ArgumentParser(description="Closed-loop fly-brain client")
    ap.add_argument("--source", choices=("clone", "real"), default="clone")
    ap.add_argument("--ablation", choices=ABLATIONS, default="none")
    ap.add_argument("--record", default=None,
                    help="save per-frame t / drive / dn / prob / want / mash to this .npz")
    ap.add_argument("--record-brain", default=None,
                    help="save whole-brain spike bitmask per frame to this .npy (np.packbits)")
    ap.add_argument("--serve", type=int, default=0, metavar="PORT",
                    help="serve the 3D brain page live over SSE on 127.0.0.1:PORT")
    ap.add_argument("--baseline", choices=("none", "drive"), default="none",
                    help="drive = no-brain control: decode the 8 stimulus channels directly")
    ap.add_argument("--decoder-tag", default="",
                    help="load decoder_model_<tag>.pt / decoder_artifacts_<tag>.npz (e.g. rewire)")
    ap.add_argument("--airborne", action="store_true",
                    help="real source only: apply the Muse Dash airborne-state rule (dive then jump); "
                         "A/B 2026-12-21 showed no gain -> off by default")
    ap.add_argument("--plasticity", action="store_true",
                    help="three-factor plasticity on KC->MBON, driven by clone JUDGE feedback")
    ap.add_argument("--eta", type=float, default=0.01, help="plasticity learning rate")
    ap.add_argument("--trace-decay", type=float, default=0.99,
                    help="eligibility trace decay per 2ms substep")
    ap.add_argument("--plastic-load", default=None, help="load a KC->MBON weight snapshot (.npz)")
    ap.add_argument("--plastic-save", default=None, help="save the KC->MBON weight snapshot on exit")
    ap.add_argument("--random-reward", action="store_true",
                    help="control: draw DA (+1/0/-1) randomly instead of from the grade")
    ap.add_argument("--explore-sigma", type=float, default=0.0,
                    help="Gaussian noise sd on the 3 decoder probabilities before thresholds")
    ap.add_argument("--rpe", action="store_true",
                    help="plasticity: scale DA by the advantage r - running mean reward")
    ap.add_argument("--rpe-alpha", type=float, default=0.05,
                    help="EMA rate for the running reward baseline used by --rpe")
    return ap.parse_args()


def connect(host="127.0.0.1", port=8765, timeout=60.0):
    """Retry until the game (or the real-game adapter) is listening."""
    deadline = time.time() + timeout
    while True:
        try:
            sock = socket.create_connection((host, port), timeout=5)
            break
        except OSError:
            if time.time() > deadline:
                raise
            time.sleep(0.5)
    sock.settimeout(0.5)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return sock


def build_groups(brain, swap=False):
    """Per-side ALPN sub-groups (tap/hold/rapid/release) as device tensors so
    brain.step() skips the per-frame numpy -> CUDA conversion (28.9 -> 10.5 ms)."""
    groups = {"ground": [torch.as_tensor(np.asarray(x), device=brain.device, dtype=torch.long)
                         for x in np.array_split(np.asarray(brain.alpn_l), CHANNELS)],
              "air": [torch.as_tensor(np.asarray(x), device=brain.device, dtype=torch.long)
                      for x in np.array_split(np.asarray(brain.alpn_r), CHANNELS)]}
    if swap:
        groups["ground"], groups["air"] = groups["air"], groups["ground"]
    return groups


class _DriveBrain:
    """No-brain stand-in: the 'DN' output is the 8 stimulus channel rates themselves.

    Used with decoder_model_nobrain.pt / decoder_artifacts_nobrain.npz (see
    tools/no_brain_baseline.py): dn=0..7, pca_mean=0, pca_comp=I/340, so the
    existing decoder path sees (stimulus channel / 340) as its 'PCA' rows.
    """

    device = "cpu"

    def __init__(self):
        self.alpn_l = np.arange(4)
        self.alpn_r = np.arange(4, 8)
        self.dn = np.arange(8)
        self.n = 8

    def step(self, drive, n_steps):
        out = np.zeros(8, dtype=np.float32)
        for k, hz in drive.items():
            out[int(k)] = float(hz)
        return out


def main():
    args = parse_args()
    ablation, real = args.ablation, args.source == "real"
    baseline = args.baseline == "drive"
    t0 = time.time()
    if args.plasticity and (real or baseline):
        raise SystemExit("--plasticity needs the clone (it consumes clone JUDGE feedback)")
    if ablation != "none":
        print(f"ABLATION MODE: {ablation}", flush=True)

    if baseline:
        if args.serve:
            raise SystemExit("--serve is for the brain loop; the no-brain baseline has nothing to stream")
        b = _DriveBrain()
        device = b.device
        model, art = load_decoder(HERE / "decoder_model_nobrain.pt",
                                  HERE / "decoder_artifacts_nobrain.npz", device)
        print(f"no-brain baseline decoder loaded ({time.time()-t0:.0f}s)", flush=True)
    else:
        b = Brain(dt=DT, device="cuda", gain=GAIN, min_synapses=MIN_SYNAPSES,
                  rewire_seed=REWIRE_SEED if ablation in ("rewire", "rewire_swap") else None,
                  rewire_mode="edge_swap" if ablation == "rewire_swap" else "perm",
                  plasticity=args.plasticity, eta=args.eta,
                  trace_decay=args.trace_decay)
        device = b.device
        if args.plasticity and args.plastic_load:
            snap = np.load(args.plastic_load)
            if not np.array_equal(snap["pre"], b.plastic_pre.cpu().numpy()):
                raise SystemExit("plastic weight snapshot does not match this connectome")
            b.set_plastic_weights(snap["values"])
            print(f"plastic weights loaded from {args.plastic_load}", flush=True)
        model, art = load_decoder(HERE / f"decoder_model{'_' + args.decoder_tag if args.decoder_tag else ''}.pt",
                                  HERE / f"decoder_artifacts{'_' + args.decoder_tag if args.decoder_tag else ''}.npz",
                                  device)
    pca_mean = art["pca_mean"].astype(np.float32)
    pca_comp = art["pca_components"].astype(np.float32)
    W, D = int(art["W"]), int(art["D"])
    if ablation == "randdecoder":
        torch.manual_seed(0)
        model = Decoder(int(pca_comp.shape[0]) * (W + D)).to(device)
        model.eval()
    print(f"brain + decoder loaded ({time.time()-t0:.0f}s) W={W} D={D}", flush=True)

    groups = build_groups(b, swap=ablation == "swap")
    channels = groups["ground"] + groups["air"]      # 8 ALPN channels, for --record
    dn = b.dn
    rec = ({"t": [], "drive": [], "dn": [], "prob": [], "want": [], "mash": []}
           if args.record else None)
    brain_rec = [] if args.record_brain else None
    live = None
    pts_mask = None
    if args.serve:
        sys.path.insert(0, str(HERE.parent / "tools"))
        from live_server import LiveServer  # noqa: E402
        web_dir = HERE.parent.parent / "docs" / "visualization" / "brain3d"
        static_meta = json.loads((web_dir / "meta.json").read_text(encoding="utf-8"))
        live = LiveServer(args.serve, web_dir, static_meta)
        live.start()
        pts_mask = np.isfinite(b.neur[["x", "y", "z"]].to_numpy(np.float64)).all(axis=1)
        print(f"live: {int(pts_mask.sum()):,} of {len(pts_mask):,} neurons have soma coordinates",
              flush=True)

    sock = connect()
    print("connected to", args.source, flush=True)
    if not real:
        # The clone's first state is at t = 16.67 ms.  Advance the brain through
        # the silent first interval so its clock matches the training grid
        # (frame j is at j * 16.67 ms).  The real-game adapter interpolates the
        # game clock from near 0, so there we step by message time delta.
        b.step({}, 8)

    buf = ""
    last_t = None
    step_accum = 0.0
    hist = deque(maxlen=W)
    dn_pool = deque(maxlen=120)
    rng = np.random.default_rng(0)
    prev = [False, False]
    prob_prev = np.zeros(3, dtype=np.float32)
    mash_on = False
    mash_t0 = 0.0
    deferred = 0
    airborne_until = -1.0
    dives = 0
    frames = 0
    presses = 0
    last_log = time.time()
    ts_start = time.time()
    busy = 0.0
    plastic_w0 = b.plastic_weights().astype(np.float64) if args.plasticity else None
    reward_counts = [0, 0, 0]      # positive / zero / negative dopamine events
    reward_rng = np.random.default_rng(0)
    explore_rng = np.random.default_rng(0)
    reward_baseline = 0.0
    reward_da_sum = 0.0
    trace = open(HERE / "loop_trace.txt", "w", encoding="utf-8")
    try:
        while True:
            try:
                chunk = sock.recv(65536)
            except socket.timeout:
                continue
            except ConnectionResetError:
                break
            if not chunk:
                break
            buf += chunk.decode("utf-8", "replace")
            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                if not line.strip():
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue
                t = float(msg.get("t", 0.0))
                notes = msg.get("notes", [])
                tb = time.perf_counter()
                drive = {}
                for n in notes:
                    kind = n.get("kind", "tap")
                    if kind == "trap":
                        continue
                    lane = n.get("lane")
                    if lane not in groups:
                        continue
                    hit = float(n["hit_at"])
                    dur = float(n.get("duration", 0.0))
                    for ch, hz in drive_channels(t, hit, kind, dur):
                        grp = groups[lane][ch]
                        if hz > drive.get(grp, 0.0):
                            drive[grp] = hz
                if rec is not None:
                    rec["drive"].append(
                        np.array([drive.get(g, 0.0) for g in channels], dtype=np.float32))
                if real:
                    # advance the brain by the game-time delta (2 ms per substep)
                    dt_ms = 16.0 if last_t is None else max(0.0, min(60.0, t - last_t))
                    step_accum += dt_ms
                    n_steps = max(1, min(30, int(round(step_accum / 2.0))))
                    step_accum -= n_steps * 2.0
                else:
                    # client frame i is training frame i+1 (first message at 16.67 ms)
                    n_steps = 9 if (frames + 1) % 3 == 2 else 8
                last_t = t
                counts = b.step(drive, n_steps)
                if args.plasticity:
                    for fb in msg.get("feedback", []):
                        if fb.get("kind") == "judge":
                            da = (1.0, 0.0, -1.0)[int(fb.get("grade", 2))]
                        elif fb.get("kind") == "rapid_end":
                            da = 0.5 if fb.get("complete") else -0.5
                            # rapid hits are per-note partial credit; the judgement
                            # that matters is whether the standoff was completed.
                        else:
                            continue
                        if args.random_reward:
                            da = float(reward_rng.choice([1.0, 0.0, -1.0]))
                        reward_counts[0 if da > 0 else (2 if da < 0 else 1)] += 1
                        advantage = da
                        if args.rpe:
                            advantage = da - reward_baseline
                            reward_baseline += args.rpe_alpha * (da - reward_baseline)
                        reward_da_sum += advantage
                        b.reward(advantage)
                if brain_rec is not None:
                    brain_rec.append(np.packbits(counts > 0))
                live_frame = None
                if live is not None and frames % 2 == 0 and live.hub.subscribers():
                    sel = counts[pts_mask] > 0
                    live_frame = (int(sel.sum()), np.packbits(sel, bitorder="little"))
                if ablation == "silence":
                    counts = np.zeros_like(counts)   # no brain signal reaches the decoder
                if rec is not None:
                    rec["dn"].append(counts[dn].astype(np.int16))
                pc = ((counts[dn].astype(np.float32) - pca_mean) @ pca_comp.T).astype(np.float32)
                if ablation == "shuf_time":
                    # destroy the temporal alignment: feed a random recent frame
                    dn_pool.append(pc)
                    pc = dn_pool[int(rng.integers(0, len(dn_pool)))]
                hist.appendleft(pc)
                x = torch.from_numpy(features_from_history(hist, W, D)).float().unsqueeze(0).to(device)
                with torch.no_grad():
                    prob = torch.sigmoid(model(x))[0].cpu().numpy()
                prob_raw = prob
                prob = 0.5 * (prob_raw + prob_prev)   # 2-frame smoothing (trace-tuned)
                prob_prev = prob_raw
                if ablation == "swap_out":
                    # ablation: exchange the decoded ground/air commands
                    prob = prob[[1, 0, 2]]
                if args.explore_sigma > 0:
                    # force the deterministic threshold policy to try nearby actions
                    prob = np.clip(prob + explore_rng.normal(0.0, args.explore_sigma, 3),
                                   0.0, 1.0).astype(np.float32)
                want = [bool(prob[l] >= (LO[l] if prev[l] else HI[l])) for l in (0, 1)]
                if not mash_on and prob[2] >= MASH_HI:
                    mash_on = True
                    mash_t0 = t
                elif mash_on and prob[2] < MASH_LO:
                    mash_on = False
                if mash_on:
                    # mash is a motor primitive decoded from the brain's "mash mode"
                    # head: turn it into the game's fast press cadence
                    phase = (t - mash_t0) % MASH_PERIOD_MS
                    want = [False, phase < MASH_ON_MS]
                if not mash_on and want[1] and not prev[1] and not prev[0]:
                    # chord alignment: hold the air press while the ground lane is
                    # close to its threshold, so both presses land in one frame
                    # (ground is applied first, before the character takes off)
                    if ALIGN_NEAR <= prob[0] < HI[0] and deferred < ALIGN_MAX:
                        want[1] = False
                        deferred += 1
                    else:
                        deferred = 0
                else:
                    deferred = 0
                # Muse Dash: a jump leaves the character airborne for ~0.46 s and
                # it cannot jump again until it lands.  A ground press dives back
                # down early.  Only the real game has this rule (the clone does not).
                if real and args.airborne and not mash_on:
                    if want[1] and not prev[1] and t < airborne_until:
                        want[1] = False
                        want[0] = True            # dive back to the ground ...
                        airborne_until = t        # ... then jump on the next frame
                        dives += 1
                    if want[1] and not prev[1]:
                        airborne_until = t + AIRBORNE_MS
                    elif want[0] and not prev[0]:
                        airborne_until = t
                if rec is not None:
                    rec["t"].append(np.float32(t))
                    rec["prob"].append(prob.astype(np.float32))
                    rec["want"].append(np.array(want, dtype=np.uint8))
                    rec["mash"].append(np.uint8(mash_on))
                if live_frame is not None:
                    live.publish_frame(t, prob, live_frame[0], live_frame[1])
                trace.write(f"{t:.0f} {prob[0]:.3f} {prob[1]:.3f} {int(want[0])} {int(want[1])} "
                            f"{prob[2]:.3f} {int(mash_on)}\n")
                if frames % 20 == 0:
                    trace.flush()
                events = []
                for lane in range(2):
                    if want[lane] != prev[lane]:
                        ev = {"lane": lane,
                              "action": "press" if want[lane] else "release"}
                        if real:
                            ev["at"] = round(t, 1)
                        events.append(ev)
                        if want[lane]:
                            presses += 1
                if events:
                    sock.sendall((json.dumps({"events": events}) + "\n").encode())
                prev = want
                busy += time.perf_counter() - tb
                frames += 1

            now = time.time()
            if now - last_log > 5.0:
                last_log = now
                print(f"frames={frames} fps={frames/(now-ts_start):.1f} "
                      f"busy={busy/max(1,frames)*1000:.1f}ms presses={presses} "
                      f"last_t={-1 if last_t is None else last_t:.0f}", flush=True)
    finally:
        trace.close()
    if live is not None:
        live.stop()
    if rec is not None:
        np.savez_compressed(args.record,
                            t=np.asarray(rec["t"], dtype=np.float32),
                            drive=np.asarray(rec["drive"], dtype=np.float32),
                            dn=np.asarray(rec["dn"], dtype=np.int16),
                            prob=np.asarray(rec["prob"], dtype=np.float32),
                            want=np.asarray(rec["want"], dtype=np.uint8),
                            mash=np.asarray(rec["mash"], dtype=np.uint8))
        print(f"recorded {len(rec['t'])} frames -> {args.record}", flush=True)
    if brain_rec is not None:
        np.save(args.record_brain, np.stack(brain_rec))
        print(f"recorded whole-brain bitmask {len(brain_rec)} x {len(brain_rec[0]) * 8} "
              f"-> {args.record_brain}", flush=True)
    if args.plasticity:
        d = b.plastic_weights().astype(np.float64) - plastic_w0
        print(f"learning: rewards={reward_counts[0]}/{reward_counts[1]}/{reward_counts[2]} "
              f"(pos/zero/neg) da_sum={reward_da_sum:.1f} "
              f"|dw|_1={np.abs(d).sum():.1f} changed={int((d != 0).sum())} "
              f"w_mean={b.plastic_weights().mean():.3f}", flush=True)
        if args.plastic_save:
            np.savez(args.plastic_save, values=b.plastic_weights(),
                     pre=b.plastic_pre.cpu().numpy(), post=b.plastic_post.cpu().numpy())
            print(f"plastic weights -> {args.plastic_save}", flush=True)
    print(f"done: frames={frames} presses={presses} dives={dives} elapsed={time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
