#!/usr/bin/env python3
"""Render a 16:9 showcase replay of one real Muse Dash run.

The four inputs all come from the same run:

  --record      brain_clone_loop.py --record          (t / drive / dn / prob / want / mash)
  --brain-bits  brain_clone_loop.py --record-brain    (np.packbits(counts > 0), all 166,700 neurons)
  --neurons     brain/malecns/neurons.parquet          (soma positions for the 3D point cloud)
  --game-video  a 1920x1080 capture of the real game   (ffmpeg gdigrab of the client area)

The game panel is real footage of the same run; every number and curve beside it is
read from the recorded brain-loop trace.  No value is synthesised and no data from
another run is mixed in.  The record and the video are aligned with --time-offset
(the video time at which the record's t=0 falls).  The record's early countdown
frames have a non-monotonic clock (time-to-hit jitters around music start), so the
lookup is restricted to the monotonic suffix or the frame right before it.

Output is H.264 at 2560x1440.  Audio is not recorded by this pipeline; the v1.9
showcase was muxed afterwards from a WASAPI-loopback recording of the same run
(see docs/evidence/showcase_recording.md).

Example (from the repository root; these were the v1.8 silent render arguments):

  python brain/tools/render_showcase.py \
      --record ../.tmp/v18/real_v18_take2/record.npz \
      --brain-bits ../.tmp/v18/real_v18_take2/brain_bits.npy \
      --neurons brain/malecns/neurons.parquet \
      --game-video ../.tmp/v18/real_v18_take2/game.mp4 \
      --time-offset 10.199 --start 10.2 --end 128.0 \
      --out docs/visualization/showcase/real_game_showcase.mp4

For v1.9 use --time-offset 9.459 --start 9.459 --end 130.0 on the
.tmp/v19/real_v19_audio files, then mux audio.wav with ffmpeg.

Add `--outro-image <1920x1080 result screenshot> --outro-seconds 3` to hold the
clean result screen (captured after dismissing the achievement popups) on the
game panel for a few seconds after the recording ends.  The other panels keep
the last recorded frame; only the game panel and its footer change to the
post-run screenshot.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 2560, 1440
GAME_W, GAME_H = 1232, 693
BRAIN_W, BRAIN_H = 1224, 693
GAME_X, GAME_Y = 40, 126
BRAIN_X, BRAIN_Y = 1296, 126
CARD_Y, CARD_H = 842, 558
CARD_W = 603
CARD_X = (40, 665, 1290, 1915)

BG = (11, 18, 32)
PANEL = (17, 26, 46)
BRAIN_BG = (6, 11, 22)
EDGE = (34, 48, 72)
TEXT = (230, 237, 247)
DIM = (139, 152, 172)
GROUND = (251, 191, 36)
AIR = (56, 189, 248)
MASH = (192, 132, 252)
HOT = (255, 187, 76)
REGION_COLORS = (
    (77, 141, 255),
    (154, 123, 255),
    (39, 199, 224),
    (240, 125, 181),
    (107, 122, 144),
)
STIM_LABELS = (
    "地面 tap",
    "地面 hold",
    "地面 rapid",
    "地面 rel",
    "空中 tap",
    "空中 hold",
    "空中 rapid",
    "空中 rel",
)

# 3D viewer camera (docs/visualization/brain3d/app.js: theta/phi/radius/fov/near/far).
CAM_THETA = 0.72
CAM_PHI = 0.30
CAM_RADIUS = 2.3
CAM_FOV = 0.9
CAM_NEAR, CAM_FAR = 0.01, 100.0
COORD_SCALE = 32767.0


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """Pick a Chinese-capable font from the Windows install."""
    win = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    names = ("msyhbd.ttc", "msyh.ttc", "simhei.ttf") if bold else ("msyh.ttc", "simhei.ttf")
    for name in names:
        path = win / name
        if path.exists():
            return ImageFont.truetype(str(path), size)
    raise FileNotFoundError(
        "No Chinese font (msyh.ttc / simhei.ttf) found in %s; install Microsoft YaHei" % win
    )


def _signed_dt(rec: dict) -> tuple[int, int]:
    """Return (first monotonic index, number of non-positive dt steps before it).

    The loop records one pre-song countdown prefix whose t values bounce between
    successive notes.  It is not a timeline we can align; we only need the suffix.
    """
    t = rec["t"]
    neg = np.flatnonzero(np.diff(t.astype(np.float64)) <= 0.0)
    mono0 = int(neg[-1] + 1) if len(neg) else 0
    return mono0, int(len(neg))


def _index_for_video_time(video_s: float, t: np.ndarray, mono0: int, offset: float) -> int:
    """Map video seconds to a record frame, without using the jittery countdown."""
    rt = (video_s - offset) * 1000.0
    idx = int(np.searchsorted(t[mono0:], rt, side="right") - 1) + mono0
    return max(mono0, min(idx, len(t) - 1))


def _project(points_q: np.ndarray, view_w: int, view_h: int) -> tuple[np.ndarray, np.ndarray]:
    """Perspective projection of int16 normalized coordinates; returns pixel x/y."""
    pts = points_q.astype(np.float32) / COORD_SCALE
    theta, phi, radius = CAM_THETA, CAM_PHI, CAM_RADIUS
    eye = np.array(
        [
            radius * np.cos(phi) * np.sin(theta),
            radius * np.sin(phi),
            radius * np.cos(phi) * np.cos(theta),
        ],
        dtype=np.float32,
    )
    z = eye / np.linalg.norm(eye)
    x = np.cross(np.array([0.0, 1.0, 0.0], dtype=np.float32), z)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)

    view = np.eye(4, dtype=np.float32)
    view[:3, 0] = x
    view[:3, 1] = y
    view[:3, 2] = z
    view[:3, 3] = (-x @ eye, -y @ eye, -z @ eye)

    f = 1.0 / np.tan(CAM_FOV / 2.0)
    aspect = view_w / view_h
    proj = np.zeros((4, 4), dtype=np.float32)
    proj[0, 0] = f / aspect
    proj[1, 1] = f
    proj[2, 2] = (CAM_FAR + CAM_NEAR) / (CAM_NEAR - CAM_FAR)
    proj[2, 3] = 2.0 * CAM_FAR * CAM_NEAR / (CAM_NEAR - CAM_FAR)
    proj[3, 2] = -1.0

    homo = np.c_[pts, np.ones(len(pts), dtype=np.float32)]
    clip = (proj @ view @ homo.T).T
    ndc = clip[:, :3] / clip[:, 3:4]
    # A small zoom leaves room for the panel heading while filling the viewport.
    ndc[:, 0] *= 1.12
    ndc[:, 1] = ndc[:, 1] * 1.12 + 0.02
    sx = ((ndc[:, 0] + 1.0) * 0.5 * view_w).round().astype(np.int32)
    sy = ((1.0 - ndc[:, 1]) * 0.5 * view_h).round().astype(np.int32)
    return sx, sy


def build_brain_base(
    sx: np.ndarray,
    sy: np.ndarray,
    regions: np.ndarray,
    fonts: dict,
) -> Image.Image:
    """Static 3D point cloud + panel heading (active points are added per frame)."""
    im = Image.new("RGB", (BRAIN_W, BRAIN_H), BRAIN_BG)
    d = ImageDraw.Draw(im)
    # Darker halos make the 1-px scatter feel like a point cloud instead of noise.
    for i, rgb in enumerate(REGION_COLORS):
        sel = (regions == i) & (sx >= 0) & (sx < BRAIN_W) & (sy >= 0) & (sy < BRAIN_H)
        px = sx[sel].tolist()
        py = sy[sel].tolist()
        for x, y in zip(px, py):
            d.point((x, y), fill=tuple(int(c * 0.66) for c in rgb))
    d.text((22, 12), "3D 全脑 · 139,662 个有坐标的神经元", font=fonts["h3"], fill=TEXT)
    d.text((24, 48), "颜色 = 脑区 · 亮黄 = 本帧有 spike · 其余 27,038 个没有 soma 坐标", font=fonts["tiny"], fill=DIM)
    # region key
    d.text((24, BRAIN_H - 30), "脑区配色：视叶 · 中央脑 · VNC · 上升/下行 · 其他", font=fonts["tiny"], fill=DIM)
    return im


def apply_brain_active(im: Image.Image, active: np.ndarray, sx: np.ndarray, sy: np.ndarray) -> Image.Image:
    """Return a copy of the point-cloud image with this frame's spiking points lit."""
    # active is a boolean mask of the same length as sx/sy (only points with coords).
    if not active.any():
        return im
    arr = np.array(im, dtype=np.uint8)
    xs = sx[active]
    ys = sy[active]
    inside = (xs >= 0) & (xs < BRAIN_W) & (ys >= 0) & (ys < BRAIN_H)
    arr[ys[inside], xs[inside]] = HOT
    return Image.fromarray(arr)


def draw_base(fonts: dict, run_label: str = "", score_label: str = "") -> Image.Image:
    """Static background: heading, panel frames and all text that never changes."""
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)

    d.text((40, 14), "果蝇全脑在环 · Muse Dash 真游戏", font=fonts["title"], fill=TEXT)
    d.text(
        (43, 78),
        "166,700 神经元 · 连接组冻结 · 60 fps · 音符 → ALPN 刺激 → 全脑 → 1,314 DN → 解码器 → 手柄 → 游戏",
        font=fonts["sub"],
        fill=DIM,
    )

    d.rounded_rectangle((1296, 126, 2520, 819), 18, fill=BRAIN_BG, outline=EDGE, width=2)
    for x in CARD_X:
        d.rounded_rectangle((x, CARD_Y, x + CARD_W, CARD_Y + CARD_H), 18, fill=PANEL, outline=EDGE, width=2)

    # --- card 0: 8 stimulus channels ------------------------------------------
    x = CARD_X[0]
    d.text((x + 20, CARD_Y + 14), "① 音符 → 8 路 ALPN 电刺激", font=fonts["h2"], fill=TEXT)
    d.text((x + 20, CARD_Y + 50), "320 ms 爬坡 → 340 Hz · 左侧地面 / 右侧空中", font=fonts["small"], fill=DIM)
    for r in range(8):
        yy = CARD_Y + 98 + r * 50
        d.text((x + 20, yy), STIM_LABELS[r], font=fonts["body"], fill=GROUND if r < 4 else AIR)
        d.rounded_rectangle((x + 120, yy + 6, x + 512, yy + 25), 6, fill=(22, 34, 55))
    d.text((x + 20, CARD_Y + 520), "刺激频率（Hz）· 空格子的同侧四组 ALPN 各 85–86 个神经元", font=fonts["tiny"], fill=DIM)

    # --- card 1: DN raster -----------------------------------------------------
    x = CARD_X[1]
    d.text((x + 20, CARD_Y + 14), "② 下行神经元 DN · 全体 1,314 个", font=fonts["h2"], fill=TEXT)
    d.text((x + 20, CARD_Y + 50), "最活跃的 80 个 · 每格 = 该帧 spike 次数 · 越亮越响", font=fonts["small"], fill=DIM)
    d.text((x + 20, CARD_Y + 432), "↑ 行 = 全程累计 spike 排名 · 横轴 = 最近 90 帧 →", font=fonts["tiny"], fill=DIM)

    # --- card 2: decoder probability curves -----------------------------------
    x = CARD_X[2]
    d.text((x + 20, CARD_Y + 14), "③ 训练好的读出层 · 3 个动作概率", font=fonts["h2"], fill=TEXT)
    d.text((x + 20, CARD_Y + 50), "16 帧 PCA(128) + 8 帧差分 → MLP(128) → sigmoid", font=fonts["small"], fill=DIM)
    top, bot = CARD_Y + 122, CARD_Y + 432
    for p in (0.0, 0.25, 0.5, 0.75, 1.0):
        yy = int(round(bot - p * (bot - top)))
        if p in (0.0, 1.0):
            d.line((x + 20, yy, x + 583, yy), fill=EDGE, width=1)
        else:
            for gx in range(x + 20, x + 583, 8):
                d.line((gx, yy, gx + 2, yy), fill=(28, 42, 66), width=1)
        tick = "1" if p == 1.0 else ("0" if p == 0.0 else ("%.2f" % p)[1:])
        d.text((x + 24, yy - 16), tick, font=fonts["tiny"], fill=DIM)
    d.text((x + 20, CARD_Y + 444), "横轴同样是最新 90 帧；颜色 = ground / air / mash", font=fonts["tiny"], fill=DIM)
    d.text((x + 20, CARD_Y + 484), "按下 ≥0.3 / 松开 <0.2 · mash ≥0.5 / <0.3", font=fonts["tiny"], fill=DIM)
    d.text((x + 20, CARD_Y + 524), "只训练读出层；连接组权重固定，未见这一局", font=fonts["tiny"], fill=DIM)

    # --- card 3: virtual controller -------------------------------------------
    x = CARD_X[3]
    d.text((x + 20, CARD_Y + 14), "④ 虚拟手柄 · 真游戏收到的按键", font=fonts["h2"], fill=TEXT)
    d.text((x + 20, CARD_Y + 50), "Python → vgamepad → Xbox 360 手柄 → Muse Dash", font=fonts["small"], fill=DIM)
    d.text((x + 20, CARD_Y + 292), "最近 2 秒按键带（120 帧）", font=fonts["small"], fill=TEXT)
    d.text((x + 20, CARD_Y + 346), "A 地面", font=fonts["body"], fill=GROUND)
    d.text((x + 20, CARD_Y + 384), "↑ 空中", font=fonts["body"], fill=AIR)
    for yy in (CARD_Y + 340, CARD_Y + 378):
        d.rounded_rectangle((x + 118, yy, x + 583, yy + 22), 5, fill=(22, 34, 55))

    # Footer: run identity (static because this script renders one named run).
    if run_label:
        d.text((40, 1407), run_label, font=fonts["tiny"], fill=DIM)
    if score_label:
        d.text((2518, 1407), score_label, font=fonts["tiny"], fill=DIM, anchor="ra")
    return im


def draw_prob_curves(d: ImageDraw.ImageDraw, x: int, i: int, prob: np.ndarray, mono0: int, fonts: dict) -> None:
    """Legend + the three probability traces for the latest 90 frames."""
    top, bot = CARD_Y + 122, CARD_Y + 432
    cols = 90
    idxs = np.clip(np.arange(i - cols + 1, i + 1), 0, len(prob) - 1)
    valid = np.arange(i - cols + 1, i + 1) >= mono0
    y = CARD_Y + 80
    for k, (name, col, val) in enumerate(zip(("ground", "air", "mash"), (GROUND, AIR, MASH), prob[i])):
        lx = x + 20 + k * 188
        d.rectangle((lx, y + 2, lx + 16, y + 18), fill=col)
        d.text((lx + 22, y - 3), "%s %.2f" % (name, float(val)), font=fonts["body"], fill=col)

    xs = x + 20 + np.arange(cols) * (563.0 / (cols - 1))
    for k, col in enumerate((GROUND, AIR, MASH)):
        yy = bot - prob[idxs, k].astype(np.float64) * (bot - top)
        pts = [(float(xs[j]), float(yy[j])) for j in range(cols) if valid[j]]
        if len(pts) > 1:
            d.line(pts, fill=col, width=3, joint="curve")


def draw_dn_raster(d: ImageDraw.ImageDraw, im: Image.Image, x: int, i: int, dn: np.ndarray,
                   top80: np.ndarray, mono0: int) -> None:
    """80 most active DN x last 90 frames heat-map, drawn directly into the card."""
    cols = 90
    idxs = np.clip(np.arange(i - cols + 1, i + 1), 0, len(dn) - 1)
    block = dn[np.ix_(idxs, top80)].T.astype(np.int16)  # (80, 90)
    block[:, np.arange(i - cols + 1, i + 1) < mono0] = 0
    # 0 = background, then 1/2/3+ spikes: amber -> yellow -> near white.
    pal = np.array(
        [[12, 20, 36], [78, 46, 18], [170, 105, 30], [255, 192, 84], [255, 236, 184]],
        dtype=np.uint8,
    )
    tile = pal[np.clip(block, 0, 4)].astype(np.uint8)
    tile_im = Image.fromarray(tile).resize((563, 320), Image.Resampling.NEAREST)
    im.paste(tile_im, (x + 20, CARD_Y + 92))


def draw_stim(d: ImageDraw.ImageDraw, x: int, row: np.ndarray, fonts: dict) -> None:
    """Eight rate bars, scaled to the 340 Hz ceiling."""
    for k in range(8):
        yy = CARD_Y + 98 + k * 50
        value = float(row[k])
        w = int(round(max(0.0, min(340.0, value)) / 340.0 * 392.0))
        if w > 0:
            col = GROUND if k < 4 else AIR
            d.rounded_rectangle((x + 120, yy + 6, x + 120 + w, yy + 25), 6, fill=col)
        d.text((x + 590, yy + 2), "%3.0f" % value, font=fonts["small"], fill=TEXT, anchor="ra")


def draw_controller(d: ImageDraw.ImageDraw, x: int, i: int, want: np.ndarray, mash: np.ndarray, fonts: dict) -> None:
    """Xbox buttons + a two-second press strip + the rapid (mash) indicator."""
    # big buttons
    for cx, cy, label, cap, col, on in (
        (x + 104, CARD_Y + 186, "A", "地面", GROUND, bool(want[i, 0])),
        (x + 258, CARD_Y + 186, "↑", "空中", AIR, bool(want[i, 1])),
    ):
        r = 60
        fill = col if on else (24, 36, 58)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill, outline=col if on else (62, 84, 114), width=4)
        d.text((cx, cy - 2), label, font=fonts["btn"], fill=BG if on else TEXT, anchor="mm")
        d.text((cx, cy + r + 10), cap, font=fonts["small"], fill=col, anchor="ma")

    # last two seconds: 120 frames as 4.4 px columns
    strip_x0, strip_w = x + 118, 465
    start = i - 119
    for k in range(120):
        j = start + k
        if j < 0:
            continue
        gx = strip_x0 + (k * strip_w) // 120
        gx2 = strip_x0 + ((k + 1) * strip_w) // 120
        for lane, yy in ((0, CARD_Y + 340), (1, CARD_Y + 378)):
            if want[j, lane]:
                d.rectangle((gx, yy, gx2, yy + 22), fill=GROUND if lane == 0 else AIR)

    # rapid square wave indicator
    active = bool(mash[i])
    d.rounded_rectangle(
        (x + 20, CARD_Y + 432, x + 583, CARD_Y + 510),
        12,
        fill=(68, 43, 101) if active else (21, 32, 53),
        outline=MASH if active else EDGE,
        width=2,
    )
    d.text((x + 38, CARD_Y + 442), "连打 rapid", font=fonts["body"], fill=MASH)
    d.text(
        (x + 38, CARD_Y + 472),
        ("开 · A 键 20 ms 按 / 30 ms 松，50 ms 循环" if active else "关 · 这一帧没有 rapid 需求"),
        font=fonts["small"],
        fill=TEXT if active else DIM,
    )


def draw_header_time(d: ImageDraw.ImageDraw, v: float, fonts: dict) -> None:
    d.text((2520, 8), "%6.1f s" % v, font=fonts["time"], fill=TEXT, anchor="ra")
    d.text((2520, 78), "同一局记录 · 同步回放", font=fonts["small"], fill=DIM, anchor="ra")


def make_frame(
    k: int,
    video: np.ndarray,
    rec: dict,
    bits: np.ndarray,
    precomputed: dict,
    fonts: dict,
    args: argparse.Namespace,
    mono0: int,
    idxs: np.ndarray,
) -> Image.Image:
    """One 2560x1440 frame. video is the 1232x693 RGB frame for the same slot."""
    i = int(idxs[k])
    out = precomputed["base"].copy()
    out.paste(Image.fromarray(video), (GAME_X, GAME_Y))
    d = ImageDraw.Draw(out)
    # draw time outside the game edge but above the panel border
    draw_header_time(d, args.start + k / args.fps, fonts)

    # 3D: copy the static scatter then light the current spikes.
    brain = precomputed["brain_base"].copy()
    row_bits = np.unpackbits(bits[i])[: precomputed["n_neurons"]]
    brain = apply_brain_active(
        brain, row_bits[precomputed["coord_mask"]].astype(bool), precomputed["sx"], precomputed["sy"]
    )
    out.paste(brain, (BRAIN_X, BRAIN_Y))
    n_active = int(row_bits.sum())
    d.text((2520, 782), "活跃 %5d / 166,700" % n_active, font=fonts["small"], fill=HOT, anchor="ra")

    draw_stim(d, CARD_X[0], rec["drive"][i], fonts)
    draw_dn_raster(d, out, CARD_X[1], i, rec["dn"], precomputed["top80"], mono0)
    dn_now = rec["dn"][i]
    d.text(
        (CARD_X[1] + 20, CARD_Y + 516),
        "本帧有 spike 的 DN：%d / 1,314 · 共 %d 个 spike" % (int((dn_now > 0).sum()), int(dn_now.sum())),
        font=fonts["small"],
        fill=TEXT,
    )
    draw_prob_curves(d, CARD_X[2], i, rec["prob"], mono0, fonts)
    draw_controller(d, CARD_X[3], i, rec["want"], rec["mash"], fonts)
    return out


def load_fonts() -> dict:
    return {
        "title": _font(46, bold=True),
        "sub": _font(23),
        "h2": _font(27, bold=True),
        "h3": _font(28, bold=True),
        "body": _font(21),
        "small": _font(18),
        "tiny": _font(15),
        "time": _font(50, bold=True),
        "btn": _font(56, bold=True),
    }


def _open_reader(video: Path, start: float, end: float, fps: int) -> subprocess.Popen:
    cmd = [
        "ffmpeg", "-v", "error", "-ss", str(start), "-t", str(end - start), "-i", str(video),
        "-vf", "fps=%d,scale=%d:%d" % (fps, GAME_W, GAME_H),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE)


def _open_writer(out: Path, fps: int, encoder: str, crf: int) -> subprocess.Popen:
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", "%dx%d" % (W, H), "-r", str(fps), "-i", "-",
        "-an", "-c:v", encoder,
    ]
    if encoder == "libx264":
        cmd += ["-preset", "medium", "-crf", str(crf)]
    else:
        cmd += ["-preset", "p4", "-rc", "vbr", "-cq", "19", "-b:v", "0"]
    cmd += ["-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--record", required=True, type=Path)
    ap.add_argument("--brain-bits", required=True, type=Path)
    ap.add_argument("--neurons", required=True, type=Path)
    ap.add_argument("--game-video", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--start", type=float, default=10.2, help="video time (seconds) to start the clip")
    ap.add_argument("--end", type=float, default=128.0, help="video time (seconds) to end the clip")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--time-offset", type=float, default=10.199,
                    help="video seconds minus record seconds (from the first JUDGE timestamp)")
    ap.add_argument("--encoder", default="libx264", choices=("libx264", "h264_nvenc"))
    ap.add_argument("--crf", type=int, default=17, help="libx264 quality (lower = larger/better)")
    ap.add_argument("--run-label", default="同一局 · 真游戏 · Muse Dash")
    ap.add_argument("--score-label", default="")
    ap.add_argument("--outro-image", type=Path, default=None,
                    help="optional clean result screenshot to show in the game panel after the clip")
    ap.add_argument("--outro-seconds", type=float, default=3.0)
    ap.add_argument("--preview-at", type=float, default=None,
                    help="only render the frame at this video time to --out (png)")
    args = ap.parse_args(argv)

    rec_npz = np.load(args.record)
    rec = {k: rec_npz[k] for k in ("t", "drive", "dn", "prob", "want", "mash")}
    bits = np.load(args.brain_bits, mmap_mode="r")
    if len(rec["t"]) != len(bits):
        raise SystemExit("record/brain-bits length mismatch: %d vs %d" % (len(rec["t"]), len(bits)))
    if bits.shape[1] < (166700 + 7) // 8:
        raise SystemExit("brain-bits row is only %d bytes, expected 20,838 packed bytes" % bits.shape[1])
    mono0, n_neg = _signed_dt(rec)
    print("record: %d frames, t %.1f..%.1f ms; monotonic from %d (%d jittery early steps)"
          % (len(rec["t"]), rec["t"][0], rec["t"][-1], mono0, n_neg), flush=True)

    neurons = args.neurons
    import pandas as pd

    df = pd.read_parquet(neurons, columns=["x", "y", "z", "superclass"])
    coord_mask = np.isfinite(df[["x", "y", "z"]].to_numpy(dtype=np.float64)).all(axis=1)
    n_coord = int(coord_mask.sum())
    if n_coord != 139662:
        raise SystemExit("expected 139,662 soma-coordinate neurons, got %d" % n_coord)
    xyz = df[["x", "y", "z"]].to_numpy(dtype=np.float64)[coord_mask]
    # Center and scale exactly as build_brain3d.py quantizes the browser viewer's points.
    centre = (xyz.min(axis=0) + xyz.max(axis=0)) / 2.0
    span = float((xyz.max(axis=0) - xyz.min(axis=0)).max() / 2.0)
    q = np.rint((xyz - centre) / span * COORD_SCALE).astype(np.int16)
    sx, sy = _project(q, BRAIN_W, BRAIN_H)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from build_brain3d import region_of

    sup = df.loc[coord_mask, "superclass"].fillna("NA")
    regions = np.fromiter((region_of(s) for s in sup), dtype=np.uint8, count=n_coord)
    top80 = np.argsort(-rec["dn"].sum(axis=0))[:80].astype(np.int32)

    fonts = load_fonts()
    base = draw_base(fonts, args.run_label, args.score_label)
    brain_base = build_brain_base(sx, sy, regions, fonts)
    precomputed = {
        "base": base, "brain_base": brain_base, "sx": sx, "sy": sy,
        "coord_mask": coord_mask, "top80": top80, "n_neurons": 166700,
    }
    del df, xyz, q

    if args.preview_at is not None:
        i = _index_for_video_time(args.preview_at, rec["t"], mono0, args.time_offset)
        r = _open_reader(args.game_video, args.preview_at, args.preview_at + 1.0, 60)
        raw = r.stdout.read(GAME_W * GAME_H * 3 * 60)
        r.stdout.close()
        r.wait()
        if not raw:
            raise SystemExit("could not decode game frame at %.2f" % args.preview_at)
        video = np.frombuffer(raw[: GAME_W * GAME_H * 3], np.uint8).reshape(GAME_H, GAME_W, 3)
        args.start = args.preview_at
        img = make_frame(0, video, rec, bits, precomputed, fonts, args,
                         mono0, np.array([i], dtype=np.int32))
        img.save(args.out)
        print("preview saved:", args.out, "record frame", i, "video_time", args.preview_at)
        return 0

    n = int(round((args.end - args.start) * args.fps))
    print("render %d frames (%.1f..%.1f s @ %d fps) -> %s" % (n, args.start, args.end, args.fps, args.out), flush=True)
    vs = args.start + np.arange(n) / args.fps
    idxs = np.searchsorted(rec["t"][mono0:], (vs - args.time_offset) * 1000.0, side="right") - 1 + mono0
    idxs = np.maximum(mono0, np.minimum(idxs, len(rec["t"]) - 1)).astype(np.int32)

    outro = None
    if args.outro_image is not None:
        outro = Image.open(args.outro_image).convert("RGB").resize((GAME_W, GAME_H), Image.Resampling.LANCZOS)
        outro_n = int(round(args.outro_seconds * args.fps))
    else:
        outro_n = 0

    rd = _open_reader(args.game_video, args.start, args.end, args.fps)
    wr = _open_writer(args.out, args.fps, args.encoder, args.crf)
    t0 = time.time()
    for k in range(n):
        raw = rd.stdout.read(GAME_W * GAME_H * 3)
        if len(raw) != GAME_W * GAME_H * 3:
            print("video decoder ended early at frame %d/%d" % (k, n), file=sys.stderr)
            rd.kill()
            wr.stdin.close()
            wr.wait()
            return 2
        video = np.frombuffer(raw, np.uint8).reshape(GAME_H, GAME_W, 3)
        frame = make_frame(k, video, rec, bits, precomputed, fonts, args, mono0, idxs)
        wr.stdin.write(frame.tobytes())
        if k % 300 == 0:
            print("  %d/%d  %.1f s" % (k, n, time.time() - t0), flush=True)
    rd.stdout.close()
    rd.wait()
    for _ in range(outro_n):
        still = frame.copy()
        still.paste(outro, (GAME_X, GAME_Y))
        wr.stdin.write(still.tobytes())
    wr.stdin.close()
    rc = wr.wait()
    print("done: %d frames (+%d outro) in %.0f s, ffmpeg exit %d" % (n, outro_n, time.time() - t0, rc), flush=True)
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
