# flybrain-musedash

[中文](README.md) | **English**

**A frozen fruit-fly whole-central-nervous-system connectome (MaleCNS v1.0: 166,700 neurons, ~25.6 million connections) runs in a 60 fps closed loop and drives a two-lane rhythm game — both a Godot clone and the real Steam game *Muse Dash* have been cleared.**

**The most important result is negative:** a "no-brain baseline" that never reads neural activity scores better (clone 85.9% vs. brain-in-the-loop 74.6–81.7%; real game 97.35% S). After randomly rewiring the connectome and **retraining** the readout, performance comes right back (0% → 85.9%). So what this project shows is that "a real connectome can drive a game in a 60 fps loop" — **not** that "the fly is playing" or that "this connectome is irreplaceable".

> A personal, AI-assisted (vibe-coded) exploration log. Not peer-reviewed.
> **Start here:** [One-page overview (中文)](docs/showcase.md) · [Story for non-coders (中文)](docs/story.md) · [Docs index](docs/README.md) · [Video plan (中文)](docs/video_plan.md) · [Technical report (v0.1–v0.5)](docs/closed_loop_report.md) · [All evidence](docs/evidence/)
>
> Most of the detailed docs are in Chinese; this README is a complete English version of the front page.

## Numbers at a glance (mostly 1–6 runs; learning curves 30 each; v1.3–1.6 are offline multi-seed)

| Experiment | Result |
|---|---|
| Clone · intact brain · 4 runs | **4/4 cleared**, accuracy 74.6–81.7 % |
| Clone · 7 ablations (no retraining) | 0–36 %, all fail |
| Clone · **no-brain baseline** | **85.9 % × 3** (deterministic) → better than brain-in-the-loop |
| Clone · randomly rewired brain + **retrained** decoder | **85.9 % × 3** (0 % without retraining) |
| Real Muse Dash · Easy 1★ | v0.7 three runs 80.88 / 88.24 / 90.59 %; v0.9 mean 90.39 %; v0.12 best **95.88 % S** |
| Real Muse Dash · Hard 3★ | v0.8 best **90.00 % S**; v0.9 mean 89.42 % |
| Real Muse Dash · **no-brain baseline** (Easy) | **97.35 % S**, combo 64 → better than brain-in-the-loop |
| Real Muse Dash · ablations (v0.7) | swap 26.76 % D; randdecoder / rewire fail mid-song (0 presses) |
| Current default config v0.12 | Hard 3 runs 85.22 / 89.57 / 88.48 (mean 87.76); Easy 95.88 (1 run, airborne on, dives=4) |
| Learning attempt v1.1 · clone tutorial | Three-factor plasticity on 33,496 KC→MBON edges: swap 6 runs 31.72 % vs no-plasticity 29.58 % → did not learn; 1/3 normal clears (no-plasticity 5/5) |
| Learning extended v1.2 · clone tutorial | swap 30-episode chain 30.66 ± 4.28 (slope −0.06/episode); plus σ=0.1 exploration noise + RPE, 30 episodes 30.78 ± 3.33 (slope +0.03) → still no learning, 0/60 cleared |
| Replication v1.3 · offline, no threshold leakage | 10 seeds × 10 new held-out charts (782 notes): brain 90.68 ± 0.81 % vs no-brain 96.93 ± 0.07 %; paired difference −6.25 pp (95% CI −6.85…−5.65, p 2×10⁻⁹) → 0/10 seeds favour brain; Stage1 30 seeds: paired−cs_only +1.99 pp (CI 1.57–2.40) |
| Stage1.5 readout v1.4 · offline, 30 seeds | 97-D MBON vectors, balanced leave-one-pair-out nearest centroid: paired 84.3 % vs cs_only 67.7 %, unpaired 76.3 %; paired−cs_only +16.7 pp (CI 5.4–27.9, p .0052). Both controls also beat their ~50 % permutation null → only “paired is more separable than controls” |
| Stage1.6 readout v1.5 · offline, 30 seeds | 1,314-D DN vectors, balanced leave-one-pair-out nearest centroid: paired 65.7 % vs cs_only 69.3 %, unpaired 76.0 %; paired−cs_only −3.7 pp (CI −20.4…+13.1, p .658) → **no paired advantage; negative**; the KC→MBON line stops here |
| v1.6 Stage1.6R · new target MBON→DN, offline 30 seeds | Three-factor plasticity on 151 edges (72 positive / 79 negative, sign preserved): paired DN readout 72.3 % vs cs_only 69.3 %, unpaired 70.7 %; paired−cs_only +3.0 pp (p .709) → **negative**; single-DN scan and single-channel minimal loop are negative too |

(The v0.7 three-run numbers and the "after fix" numbers of v0.8–0.12 are separated by the hold/rapid duration bug fix; details in the evidence.)

## How it works

```
      Godot clone / real Muse Dash + mod
         │ every frame: {"t": ms, "notes":[{id,lane,kind,hit_at,duration}]}
         ▼
  brain_clone_loop.py
    ├─ Input encoding: 343 ALPN neurons per side, split into 4 groups (tap/hold/rapid/release)
    │    tap: −320..0 ms ramp up to 340 Hz; hold: sustained until dur−100 ms + release pulse
    │    rapid: 20 ms on / 30 ms off
    ├─ Whole brain: MaleCNS LIF, dt=2 ms, 60 fps (8/8/9 steps per frame), gain=0.62, min_synapses=5
    ├─ Readout (trained): 60 Hz spike counts of 1,314 DNs → PCA(128)
    │    → 16-frame window + 8 differences (3,072 dims) → MLP(128) → ground / air / mash
    │    Behaviour cloning: a rule bot's key presses are the labels; 4 random training charts,
    │    the tutorial chart is only used for testing
    ├─ Post-processing: 2-frame smoothing; hysteresis 0.30 press / 0.20 release;
    │    chord alignment; mash → 50 ms period
    ▼
  immediately returns {"events":[{lane, action}]} → virtual Xbox controller (real game) / game input (clone)
```

In the default configuration the connectome never changes (v1.1 plasticity is opt-in, see below); what we train is the readout, and the input encoding is designed by us.
**The brain has no camera or eyes:** the game sends the note timetable as data, and we translate that
into ALPN stimulation. (More detail: [closed_loop_report.md](docs/closed_loop_report.md))

## Three real-game bugs (v0.8–v0.12)

| Version | Bug | Fix / effect |
|---|---|---|
| v0.8 | `long_ptick` is not an end time (≈ hit−1.075 s) → hold/rapid `dur` was always 0 | hold: merge `isLongPressStart…isLongPressEnd` (tail − head); rapid: `longPressCount×50 ms` (inferred) → Hard 85.00→90.00 % S, Easy 90.59→91.18 % S |
| v0.10 | `isBossNote` overwrote `isMul` → boss rapid was treated as a tap | read the native `mul` flag from the message → idx268/276 went from MISS/GREAT to Perfect |
| v0.11–12 | 0.46 s airborne, no double jump | added a state machine (want to jump while airborne → dive with ground key, jump next frame); A/B: 87.18 vs 87.76 → no gain, **off by default** (`--airborne` opt-in) |

Full records: [duration_fix](docs/evidence/duration_fix.md) · [boss_mul_fix](docs/evidence/boss_mul_fix.md) · [airborne_fix](docs/evidence/airborne_fix.md) · [wrapup_validation](docs/evidence/wrapup_validation.md)

## Learning attempt (v1.1–v1.5; game learning is still a negative result)

After v1.0, the `learning` branch added **optional** three-factor plasticity on just 33,496 KC→MBON
edges: eligibility `e ← 0.99·e + pre·post`, a weight update only when DA arrives
(`w += η·da·e`, η=0.01, clamped to 0.05–4×w0); DA comes from clone Perfect/Great/Miss (+1/0/−1)
and rapid completion (±0.5).

- **Stage 1 (conditioning without a game)**: in v1.1's 3 seeds paired |Δw|₁ = 10,248, cs_only = 0,
  unpaired = 3,979; the MBON spike-count change was +0.63 ± 1.28 % (not significant then).
  **v1.3 extended this to 30 seeds**: paired +1.67 ± 1.01 %, cs_only −0.31 %, unpaired +0.72 %;
  paired−cs_only = +1.99 pp (95% CI 1.57–2.40, p 1.1×10⁻¹⁰) → a real but small behavioural-readout signal for pairing.
- **Stage 2 (clone tutorial, swapped input)**: 6 plasticity runs 31.72 ± 3.39 vs 29.58 ± 5.45 no-plasticity (all failed);
  random-DA control 33.0; normal input + plasticity 1/3 cleared vs 5/5 no-plasticity → **it did not learn**.
- **v1.2 longer run + exploration**: 30 chained swap episodes 30.66 ± 4.28 (slope −0.057/episode, t −0.62, 0/30 cleared);
  another 30 with σ=0.1 exploration noise + RPE (α=0.05) gave 30.78 ± 3.33 (slope +0.029, t 0.41, 0/30 cleared),
  vs 29.58 ± 5.45 no-plasticity → **still did not learn** (all 60 had 16 Miss).
- **v1.3 replication**: thresholds are now selected on validation chart `random_3` only, and 10 readout
  seeds × 10 new held-out charts (782 notes) were evaluated: brain 90.68 ± 0.81 % vs no-brain
  96.93 ± 0.07 %; paired per-seed difference −6.25 pp (95% CI −6.85…−5.65), with brain better in
  0/10 seeds and 0/10 charts → "no-brain is better" is neither threshold leakage nor a lucky seed.
  This is an **offline note-level** metric, not the game-result accuracy; see [replication_v13.md](docs/evidence/replication_v13.md).
- **Stage 1.5 (v1.4, offline, 30 seeds)**: the 5+5 Stage1 probes are kept as 97-D MBON count
  vectors and classified by a fixed Euclidean nearest centroid. Balanced leave-one-pair-out
  accuracy: paired 84.3 %, cs_only 67.7 %, unpaired 76.3 %; paired−cs_only +16.7 pp
  (95% CI 5.4–27.9, p .0052) → pairing leaves a readable extra difference in the brain state.
  But both controls also beat their label-permutation null (p .001) → repeating a probe drifts
  the state as well; this is not DN using the signal and not game learning.
  Details: [stage1_readout.md](docs/evidence/stage1_readout.md) (Chinese).
- **Stage 1.6 (v1.5, offline, 30 seeds)**: the same Stage1 probes are kept as 1,314-D DN spike
  count vectors and read with the same balanced leave-one-pair-out nearest centroid: paired
  65.7 %, cs_only 69.3 %, unpaired 76.0 %; paired−cs_only −3.7 pp (95% CI −20.4…+13.1, p .658).
  None of the four readouts shows a paired advantage; all three conditions beat their own
  permutation null → repeated probing drifts the state, but **no paired-specific difference is
  readable at DN**. Per the pre-stated stopping rule, the KC→MBON plasticity line stops.
  Details: [stage1_dn_readout.md](docs/evidence/stage1_dn_readout.md) (Chinese).
- **v1.6 · new target MBON→DN (151 edges, 72 positive / 79 negative, sign preserved)**: 30 seeds.
  Weights do change (paired |Δw|₁ 6.67 vs cs_only 0), but the paired DN readout is 72.3 % vs
  cs_only 69.3 % and unpaired 70.7 % → paired−cs_only +3.0 pp (p .709), **negative**.
  A scan of all 1,314 DNs (maxT permutation p .903 / .298; BH<.05 = 0) and a single-channel →
  single-DN minimal operant-vs-random loop (DN change difference +1.7 pp, p .624) also show no
  learning. Details: [stage1_mbon_dn_readout.md](docs/evidence/stage1_mbon_dn_readout.md) (Chinese).
- Off by default (`--plasticity` opt-in; `--plastic-load/--plastic-save` continue a snapshot across runs).
  Details: [learning.md](docs/evidence/learning.md) · raw logs: [docs/evidence/learning/](docs/evidence/learning/).

## Visualization

![real-game showcase poster](docs/visualization/showcase/real_game_showcase_poster.png)

**v1.9 · same-run real-game showcase (with original sound)** — [real_game_showcase.mp4](docs/visualization/showcase/real_game_showcase.mp4)
(2560×1440 · 30 fps · 123.5 s · 48 kHz stereo). Real Muse Dash on the left; the same run's whole-brain
recording top right; the same frame's ALPN stimulus / DN / readout probabilities / controller below.
This is Heart Message (Hard): 95.22 % S on the result screen (174 P / 16 G / 6 M; log 200 P / 66 G / 4 M).
It is a showcase run, not part of the earlier averages or significance claims.
Data [real_game_record.npz](docs/visualization/showcase/real_game_record.npz) ·
notes [showcase_recording.md](docs/evidence/showcase_recording.md).

![dashboard preview](docs/visualization/dashboard_preview.gif)

(40.5 s / 1600×900 / 30 fps video: [dashboard.mp4](docs/visualization/dashboard.mp4) · still: [dashboard_still.png](docs/visualization/dashboard_still.png))

Left: the two-lane game; top right: 8 stimulus channels; middle right: 80 most active DNs; bottom right: the decoder's three probabilities.
From an 81.3 % cleared run (57P/8G/12M). Data / re-render commands: [docs/visualization/README.md](docs/visualization/README.md).

![3D brain point cloud](docs/visualization/brain3d/preview.png)

`docs/visualization/brain3d/` is a native WebGL page (no external dependencies): a 3D point cloud of
**139,662 neurons with coordinates**, coloured by brain region, lighting up firing neurons at 30 fps;
drag / zoom / timeline / 0.25–4× speed. Locally:

```bash
python -m http.server 8000 -d docs/visualization/brain3d     # → http://localhost:8000/
```

**Live version** (SSE, 30 Hz): `python brain/malecns/brain_clone_loop.py --serve 8770` → `http://127.0.0.1:8770/?live=1`.

## Repository layout

```
README.md           Chinese front page (this English version: README.en.md)
brain/malecns/      brain.py (MaleCNS LIF wrapper) · encoding.py (notes → ALPN) · decoder.py (readout)
                    train_decoder.py · brain_clone_loop.py (closed-loop client) · stage1_conditioning.py · stage1_readout.py
                    stage1_single_dn.py · stage1_reflex.py · replicate_eval.py
                    probe_*.py · fetch.py/build_graph.py
                    decoder_model*.pt / decoder_artifacts*.npz (main model + no-brain / rewired controls)
brain/tools/        render_dashboard.py · render_showcase.py · build_brain3d.py · live_server.py · no_brain_baseline.py
brain/tests/        test_core.py (8 CPU-only unit tests) · test_plasticity.py (8 plasticity tests, needs data)
                    · test_stage1_readout.py (5 Stage1.5–1.6 readout checks) · test_stage1_single_dn.py (3 single-DN scan checks)
clone/              Godot 4.7 two-lane rhythm game (scripts/ · charts/ · 33 headless tests in tests/)
musedash-mod/       MelonLoader mod (ReadNotesMod) · brain_adapter.py · prebuilt/ReadNotesMod.dll
docs/               index: docs/README.md · story.md · video_plan.md · closed_loop_report.md
                    evidence/ (experiments + raw logs) · images/ · visualization/
```

**Reading order for the code**: `brain_clone_loop.py` → `encoding.py` → `brain.py` → `decoder.py` → `train_decoder.py`.

## Quick start (clone, no Muse Dash needed)

Requires Python 3.11+, CUDA torch, Godot 4.7; about 3 GB of disk.

```bash
pip install -r requirements.txt

# 1) MaleCNS v1.0 data (CC BY 4.0, ~1.06 GB)
cd brain/malecns && python fetch.py && python build_graph.py && cd ../..

# 2) Eon fly-brain code (GPL-2.0, not distributed here)
#    https://github.com/philshiu/Drosophila_brain_model → brain/eon/fly-brain-main/
#    (brain.py imports brain/eon/fly-brain-main/code/run_pytorch.py)

# 3) Let Godot build its class cache once (~1 min)
Godot_v4.7.2-stable_win64_console.exe --headless --path clone --editor --quit-after 120
# 4) Start the clone (the clock waits until the brain connects)
Godot_v4.7.2-stable_win64_console.exe --headless --path clone --quit-after 12000 -- --brain --headless-run
# 5) In another terminal: the brain client
python brain/malecns/brain_clone_loop.py
```

You should see `RESULT {... "reason":"cleared"}`.
**Self-tests**: `python brain/tests/test_core.py -v` (8 CPU tests, no data/GPU needed);
Godot: `Godot... --headless --path clone --script res://tests/test_core.gd --quit-after 300` (33 checks).
**Controls**: `--ablation=swap|rewire|…`; `--baseline=drive` (no-brain); `--decoder-tag=rewire`.
**Retrain**: `python brain/malecns/train_decoder.py` (~2–3 min; overwrites the main decoder files).

## Real Muse Dash (optional)

Requires Muse Dash 6.9.0 (Steam) + MelonLoader 0.7.3 + .NET 6 SDK. Steps, build and pitfalls:
[musedash-mod/README.md](musedash-mod/README.md). Briefly:

```bash
python musedash-mod/brain_adapter.py --trigger=start.trig --timeout=480   # talks to 8766, listens on 8765
python brain/malecns/brain_clone_loop.py --source=real                    # another terminal
# write start.trig → the adapter presses A via a virtual Xbox controller to start the song
```

The script filters out `cfg_type=7` blue Music notes. `--airborne` is off by default (A/B showed no gain; see above).
Other real-game switches: `--source=real --baseline=drive`, `--ablation=swap`.

## Honest limitations (summary)

- **Not "a fly learned to play"**: the connectome is frozen by default; what is trained is the input encoding and the readout (behaviour-cloned from a rule bot); v1.1–v1.6 plasticity did not learn either.
- **Not "the connectome is necessary"**: the no-brain baseline is better; retraining after rewiring recovers (see [controls.md](docs/evidence/controls.md)).
- ⚠️ Small real-game samples (1–4 runs); the learning curves have 30 runs each but are single-seed chains; Poisson noise. v1.3 adds a 10-seed × 11-chart offline readout replication and a 30-seed Stage1 with CIs; closed-loop and real-game results still have no significance tests.
- ⚠️ v1.0's closed-loop thresholds and chord-alignment parameters were tuned on the tutorial trace (mild test-set leakage); v1.3 selects thresholds on validation only, but only for the offline evaluation. The readout was trained on only 4 random charts.
- ⚠️ The clone is a lab bench with its own rules (judging / HP / scoring are custom) and differs from real Muse Dash; judge windows were never cross-checked.
- ⚠️ Real game: one song only (Heart Message), two difficulties; the rapid `dur = lp_cnt×50 ms` is inferred.
- ⚠️ The result screen's PERFECT/GREAT/MISS counts do not match the `[JUDGE]` logs (we cite them separately: screen for accuracy/score, logs for distribution).
- ⚠️ v0.1's 4/4 is 4 runs; after the v0.2 cleanup another 3 runs gave 2 clears, 1 fail (same 16 misses, HP 0/1.6/7.6) → the clear rate is not 100%.
- ⚠️ v1.1–v1.2's KC→MBON three-factor plasticity changed weights but did not learn (swap 6 runs 31.72 vs 29.58 no-plasticity; normal 1/3 cleared); v1.2 30 runs 30.66 and exploration σ0.1+RPE 30.78 → still no learning; off by default.
- ⚠️ v1.4 Stage1.5 only shows the paired MBON state is more separable than both controls; the controls also beat their permutation null (repeated-probe drift), and this is offline linear readability, not DN usage or game learning.
- ⚠️ v1.5 Stage1.6 DN readout is **negative**: paired 65.7 % is not above cs_only 69.3 % or unpaired 76.0 %. Only one fixed nearest-centroid readout was tested — this does not prove DN cannot use the signal — but the KC→MBON line stops under the pre-stated criterion.
- ⚠️ v1.6 changed the target to MBON→DN (151 edges) and also tested a single-DN scan and a single-channel minimal loop — all negative. This only rejects the specific rule, target, task and budget we tested, not "biological plasticity" in general.
- ⚠️ Full limitations and corrections: [docs/evidence/](docs/evidence/) and the "honest limitations" section of [closed_loop_report.md](docs/closed_loop_report.md).

## Data, licences and credits

- **MaleCNS v1.0** (FlyEM / HHMI Janelia) — **CC BY 4.0**, <https://male-cns.janelia.org/>; fetched by `brain/malecns/fetch.py`, not vendored in this repo.
- **Eon Systems Drosophila_brain_model** — **GPL-2.0**, <https://github.com/philshiu/Drosophila_brain_model>; not redistributed here.
- **Muse Dash** — (c) PeroPeroGames; no game assets in this repo; `musedash-mod/` only reads a local install and drives a virtual gamepad.
- Original code in this repo: **MIT** (see [LICENSE](LICENSE)).
- The dev-only `clone/addons/godot_ai` editor MCP plugin was removed from the repo; it is unrelated to the game.

## Version history

The public repo starts at **v1.0** (a single initial commit). v0.1–v0.12 below are local development records (old history not uploaded).

`v0.1` snapshot → `v0.2` cleanup → `v0.3` dashboard → `v0.4` 3D point cloud → `v0.5` live SSE → `v0.6` controls (negative result) → `v0.7` real-game reruns / ablations / Hard → `v0.8` duration fix + real no-brain baseline → `v0.9` 3+3 post-fix runs → `v0.10` boss Mul fix → `v0.11` airborne rule → `v0.12` A/B, default off + Easy → **`v1.0` docs / repo cleanup + story + video plan** → **`v1.1` (`learning` branch) learning attempt: KC→MBON three-factor plasticity, negative result** → **`v1.2` 30-episode curves + exploration/RPE: still no learning** → **`v1.3` leak-free multi-seed replication + Stage1 30 seeds** → **`v1.4` Stage1.5: paired MBON state is more separable (controls also drift; still not game learning)** → **`v1.5` Stage1.6: DN readout negative, the KC→MBON line stops** → **`v1.6` new target MBON→DN + single-DN scan + single-channel minimal loop: all negative, learning line paused** → **`v1.7` repository cleanup: deleted 164 zero-byte logs, restored the missing evidence log, fixed lint and doc typos** → **`v1.8` same-run real-game showcase: screen + whole brain + readout + controller composed frame by frame** → **`v1.9` re-recording with original sound: same Hard chart, 95.22 % S, WASAPI-loopback audio track muxed in**.

(This repo is an AI-assisted vibe-coded personal log; trust the numbers and limits written in the docs.)
