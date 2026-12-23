#!/usr/bin/env python3
"""Render a --record closed-loop run as a synchronized dashboard.

Inputs:
  --record     the .npz written by brain_clone_loop.py --record
  --clone-log  the clone's stdout (JUDGE lines) — grade popups and counts
  --chart      the chart JSON — the note lane

Outputs (in --out-dir):
  dashboard_still.png
  dashboard.mp4          1600x900, --video-fps (default 30)
  dashboard_preview.gif  low-res preview of --gif-start .. --gif-end seconds

Usage (from the repo root):
  python brain/tools/render_dashboard.py \
      --record docs/visualization/tutorial_record.npz \
      --clone-log docs/visualization/tutorial_clone_out.txt \
      --chart clone/charts/tutorial_easy.json \
      --out-dir docs/visualization
"""
import argparse
import json
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FFMpegWriter
from matplotlib.patches import Rectangle

BG = "#0b1220"
PANEL = "#111a2e"
TEXT = "#e6edf7"
DIM = "#8b98ac"
GROUND_C = "#fbbf24"
AIR_C = "#38bdf8"
MASH_C = "#c084fc"
GRADE_C = ("#34d399", "#60a5fa", "#f87171")   # PERFECT / GREAT / MISS
GRADE_NAME = ("PERFECT", "GREAT", "MISS")

# lane geometry (axis y units)
LANE_C = {"ground": 0.51, "air": 1.49}
LANE_BAND = {"ground": (0.08, 0.95), "air": (1.05, 1.92)}
LANE_COL = {"ground": GROUND_C, "air": AIR_C}
WAIT_BEFORE_MS, WAIT_AFTER_MS = 900.0, 2600.0

# display-only mirror of the closed-loop thresholds in brain_clone_loop.py
PRESS_HI = 0.3
MASH_HI = 0.5

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def load_judges(path):
    """JUDGE lines from the clone's stdout; grade >= 0 are real judgements."""
    out = []
    for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.startswith("JUDGE "):
            continue
        try:
            j = json.loads(line[len("JUDGE "):])
        except json.JSONDecodeError:
            continue
        if j.get("grade", -1) >= 0:
            out.append(j)
    out.sort(key=lambda j: j["at_ms"])
    return out


class Dashboard:
    def __init__(self, record, clone_log, chart):
        z = np.load(record)
        self.t = z["t"].astype(np.float64)
        self.drive = z["drive"].astype(np.float32)
        self.dn = z["dn"].astype(np.float32)
        self.prob = z["prob"].astype(np.float32)
        self.want = z["want"].astype(bool)
        self.n = len(self.t)
        for name in ("drive", "dn", "prob", "want"):
            if len(z[name]) != self.n:
                raise ValueError(f"{name} has {len(z[name])} frames, t has {self.n}")
        self.notes = json.loads(Path(chart).read_text(encoding="utf-8")).get("notes", [])
        self.judges = load_judges(clone_log)
        self.judge_at = np.array([j["at_ms"] for j in self.judges], dtype=np.float64)
        self.judge_grade = np.array([j["grade"] for j in self.judges], dtype=np.int8)
        self.dn_top = np.argsort(-self.dn.mean(axis=0))[:80]
        self.fig = plt.figure(figsize=(16, 9), dpi=100, facecolor=BG)
        self._build()

    def _build(self):
        fig = self.fig
        fig.text(0.032, 0.953, "果蝇全脑在环 · Muse Dash（克隆版）", fontsize=24,
                 weight="bold", color=TEXT, va="center")
        fig.text(0.032, 0.912,
                 "166,700 神经元 · 连接组冻结 · 60 fps · 每帧：音符 → ALPN 刺激 → 全脑 → "
                 "1,314 个下行神经元 → 训练出的解码器 → 按键",
                 fontsize=12.5, color=DIM, va="center")
        self.time_text = fig.text(0.968, 0.953, "", ha="right", va="center",
                                  fontsize=23, color=TEXT)
        self.stat_text = fig.text(0.968, 0.912, "", ha="right", va="center",
                                  fontsize=12.5, color=DIM)
        self.ax_lane = fig.add_axes([0.032, 0.10, 0.56, 0.775])
        self.ax_stim = fig.add_axes([0.635, 0.675, 0.335, 0.185])
        self.ax_dn = fig.add_axes([0.635, 0.405, 0.335, 0.195])
        self.ax_prob = fig.add_axes([0.635, 0.105, 0.335, 0.21])
        fig.text(0.032, 0.028,
                 "音符轨道：橙=ground  蓝=air   判定线右侧是即将到来的音符   "
                 "（按住 hold / rapid 时用 hatched 块标出）",
                 fontsize=10.5, color=DIM)
        fig.text(0.968, 0.028, "brain_clone_loop.py --record → brain/tools/render_dashboard.py",
                 ha="right", fontsize=10.5, color=DIM)

    @staticmethod
    def _clean(ax):
        for s in ax.spines.values():
            s.set_visible(False)
        ax.tick_params(colors=DIM, labelsize=7.5, length=0)

    def draw(self, i):
        now = float(self.t[i])
        self.time_text.set_text(f"{now / 1000:.1f} s")
        done = self.judge_at <= now
        p = int((done & (self.judge_grade == 0)).sum())
        g = int((done & (self.judge_grade == 1)).sum())
        m = int((done & (self.judge_grade == 2)).sum())
        self.stat_text.set_text(f"PERFECT {p} · GREAT {g} · MISS {m}")

        self._draw_lane(i, now)
        self._draw_stim(i)
        self._draw_dn(i)
        self._draw_prob(i)

    def _draw_lane(self, i, now):
        ax = self.ax_lane
        ax.clear()
        ax.set_facecolor(PANEL)
        x0, x1 = now - WAIT_BEFORE_MS, now + WAIT_AFTER_MS
        ax.set_xlim(x0, x1)
        ax.set_ylim(0.02, 2.0)
        for lane in ("ground", "air"):
            lo, hi = LANE_BAND[lane]
            col = LANE_COL[lane]
            ax.add_patch(Rectangle((x0, lo), x1 - x0, hi - lo, facecolor=col,
                                   alpha=0.10, edgecolor="none", zorder=0))
            ax.text(x0 + 25, (lo + hi) / 2, lane.upper(), color=col, fontsize=15,
                    weight="bold", va="center", alpha=0.9, zorder=8,
                    bbox=dict(facecolor=PANEL, edgecolor="none", alpha=0.78, pad=2))

        for n in self.notes:
            kind = n.get("kind", "tap")
            if kind in ("trap", "gear"):
                continue
            hit = float(n["t"])
            dur = float(n.get("dur", 0.0))
            w = 140.0 if kind == "tap" else dur
            if hit + w < x0 or hit > x1:
                continue
            lane = n["lane"]
            col = LANE_COL[lane]
            cy = LANE_C[lane]
            hh = 0.52 if kind == "tap" else 0.44
            if kind == "tap":
                fc, alpha, hatch = col, 0.95, None
            elif kind == "hold":
                fc, alpha, hatch = col, 0.82, None
            else:   # rapid
                fc, alpha, hatch = "#f8fafc", 0.25, "////"
            ax.add_patch(Rectangle((hit, cy - hh / 2), w, hh, facecolor=fc, alpha=alpha,
                                   edgecolor=col, linewidth=1.2, hatch=hatch, zorder=3))
            if kind != "tap" and w >= 350:
                ax.text(hit + w / 2, cy, kind.upper(), ha="center", va="center",
                        fontsize=8.5, color="#0b1220" if kind == "hold" else col,
                        weight="bold", zorder=4)

        # judgement line + current press state
        ax.axvline(now, color=TEXT, lw=2.2, alpha=0.85, zorder=5)
        for li, lane in enumerate(("ground", "air")):
            if self.want[i, li]:
                lo, hi = LANE_BAND[lane]
                ax.add_patch(Rectangle((now - 45, lo), 90, hi - lo, facecolor=LANE_COL[lane],
                                       alpha=0.26, edgecolor="none", zorder=1))
            ax.plot([now], [LANE_C[lane]], marker="o", ms=8,
                    color=LANE_COL[lane] if self.want[i, li] else "#334155",
                    zorder=6)

        # recent grades
        for j in self.judges:
            age = now - j["at_ms"]
            if 0.0 <= age <= 420.0:
                li = int(j.get("lane", 0))
                if li not in (0, 1):
                    continue
                grade = int(j["grade"])
                cy = LANE_C["ground" if li == 0 else "air"]
                ax.text(now + 70, cy + 0.30, GRADE_NAME[grade], color=GRADE_C[grade],
                        fontsize=17, weight="bold", va="center",
                        alpha=max(0.15, 1.0 - age / 420.0), zorder=7)

        ax.set_xticks([now - 800, now, now + 800, now + 1600, now + 2400])
        ax.set_xticklabels(["-0.8", "0", "+0.8", "+1.6", "+2.4"], fontsize=8.5)
        ax.set_yticks([])
        self._clean(ax)

    def _draw_stim(self, i):
        ax = self.ax_stim
        ax.clear()
        ax.set_facecolor(PANEL)
        vals = self.drive[i]
        cols = [GROUND_C] * 4 + [AIR_C] * 4
        ax.barh(np.arange(8), vals, color=cols, height=0.68, alpha=0.9)
        ax.set_yticks(range(8))
        ax.set_yticklabels(["G·tap", "G·hold", "G·rapid", "G·release",
                            "A·tap", "A·hold", "A·rapid", "A·release"], fontsize=7.5)
        for k, lab in enumerate(ax.get_yticklabels()):
            lab.set_color(GROUND_C if k < 4 else AIR_C)
        ax.invert_yaxis()
        ax.set_xlim(0, 340)
        ax.set_xticks([0, 170, 340])
        ax.set_xticklabels(["0", "170", "340 Hz"], fontsize=7.5)
        ax.set_title("ALPN 刺激 — 我们编码给大脑的输入", loc="left", color=TEXT,
                     fontsize=11.5, pad=7)
        self._clean(ax)

    def _draw_dn(self, i):
        ax = self.ax_dn
        ax.clear()
        ax.set_facecolor(PANEL)
        w = min(90, i + 1)
        seg = self.dn[i - w + 1:i + 1, self.dn_top].T   # (80, w), newest at right
        right = self.t[i] / 1000
        left = self.t[i - w + 1] / 1000 if w > 1 else right - 0.02
        ax.imshow(seg, aspect="auto", cmap="inferno", vmin=0, vmax=3,
                  extent=(left, right, 80, 0))
        ax.set_xlim(right - 1.5, right)
        ax.set_yticks([])
        ax.set_title("下行神经元 DN — 1,314 个中活动最强的 80 个（尖峰数/帧）", loc="left",
                     color=TEXT, fontsize=11.5, pad=7)
        ax.text(0.995, 0.94, f"{int(self.dn[i].sum())} spikes/frame", transform=ax.transAxes,
                ha="right", va="top", fontsize=8.5, color=TEXT)
        self._clean(ax)

    def _draw_prob(self, i):
        ax = self.ax_prob
        ax.clear()
        ax.set_facecolor(PANEL)
        j0 = max(0, i - 90)
        xs = self.t[j0:i + 1] / 1000.0
        for k, (name, col) in enumerate((("ground", GROUND_C), ("air", AIR_C), ("mash", MASH_C))):
            ax.plot(xs, self.prob[j0:i + 1, k], color=col, lw=1.8, label=name)
        ax.axhline(PRESS_HI, color=DIM, lw=1.0, ls="--")
        ax.axhline(MASH_HI, color=MASH_C, lw=1.0, ls=":", alpha=0.8)
        ax.set_ylim(0, 1)
        ax.set_xlim(xs[0], xs[-1] if len(xs) > 1 else xs[0] + 0.01)
        ax.set_yticks([0, 0.5, 1])
        ax.set_title("解码器输出 — 训练出的读出层读 DN 活动", loc="left", color=TEXT,
                     fontsize=11.5, pad=7)
        ax.legend(loc="upper right", fontsize=7.5, ncol=3, frameon=False,
                  labelcolor=TEXT, handlelength=1.4, columnspacing=0.8)
        self._clean(ax)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--record", required=True)
    ap.add_argument("--clone-log", required=True)
    ap.add_argument("--chart", required=True)
    ap.add_argument("--out-dir", default="docs/visualization")
    ap.add_argument("--still-time", type=float, default=20.0)
    ap.add_argument("--video-fps", type=int, default=30)
    ap.add_argument("--gif-start", type=float, default=12.0)
    ap.add_argument("--gif-end", type=float, default=20.0)
    ap.add_argument("--gif-fps", type=int, default=10)
    ap.add_argument("--no-video", action="store_true")
    args = ap.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    d = Dashboard(args.record, args.clone_log, args.chart)

    i = int(np.abs(d.t / 1000.0 - args.still_time).argmin())
    d.draw(i)
    d.fig.savefig(out / "dashboard_still.png", dpi=100, facecolor=BG)
    print(f"still: frame {i} at t={d.t[i]/1000:.2f}s -> {out/'dashboard_still.png'}", flush=True)

    if not args.no_video:
        step = max(1, int(round(60.0 / args.video_fps)))
        writer = FFMpegWriter(fps=args.video_fps, codec="libx264",
                              extra_args=["-pix_fmt", "yuv420p", "-crf", "20", "-preset", "fast"])
        with writer.saving(d.fig, str(out / "dashboard.mp4"), dpi=100):
            for k in range(0, d.n, step):
                d.draw(k)
                writer.grab_frame()
        print(f"video: {out/'dashboard.mp4'}", flush=True)

    from PIL import Image
    sel = [k for k in range(d.n)
           if args.gif_start <= d.t[k] / 1000.0 <= args.gif_end]
    step = max(1, int(round(60.0 / args.gif_fps)))
    sel = sel[::step]
    frames = []
    for k in sel:
        d.draw(k)
        d.fig.canvas.draw()
        arr = np.asarray(d.fig.canvas.buffer_rgba())
        frames.append(Image.fromarray(arr).convert("RGB").resize((800, 450), Image.LANCZOS))
    if frames:
        frames[0].save(out / "dashboard_preview.gif", save_all=True, append_images=frames[1:],
                       duration=int(1000 / args.gif_fps), loop=0, optimize=True)
        print(f"gif: {len(frames)} frames -> {out/'dashboard_preview.gif'}", flush=True)


if __name__ == "__main__":
    main()
