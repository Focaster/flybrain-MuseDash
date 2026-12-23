"""Phase 2 test bot: read notes from the mod (TCP 8766) and press a virtual
Xbox controller button at each note's hit time.

Default mapping follows the game's controller layout:
  ground -> A   (right-side face button)
  air    -> D-pad Up (left-side button)
Use --ground/--air to choose other buttons.

Usage: python input_bot.py [--secs N] [--port 8766] [--lead MS]
"""
import argparse
import json
import socket
import time

import vgamepad as vg

BUTTONS = {
    "ground": vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
    "air": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_UP,
}


class Clock:
    """Interpolates the game song clock from the mod's clock events."""

    def __init__(self) -> None:
        self.t = None
        self.stamp = None

    def update(self, t_ms: float) -> None:
        self.t = t_ms
        self.stamp = time.monotonic()

    def now(self):
        if self.t is None:
            return None
        return self.t + (time.monotonic() - self.stamp) * 1000.0


class Pad:
    def __init__(self, mapping) -> None:
        self.pad = vg.VX360Gamepad()
        self.mapping = mapping
        self.held = set()

    def set(self, lane: str, down: bool) -> None:
        btn = self.mapping[lane]
        if down:
            if lane in self.held:
                return
            self.pad.press_button(button=btn)
            self.held.add(lane)
        else:
            if lane not in self.held:
                return
            self.pad.release_button(button=btn)
            self.held.discard(lane)
        self.pad.update()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=float, default=300.0)
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--lead", type=float, default=0.0, help="press this many ms early")
    ap.add_argument("--ground", default="ground")
    ap.add_argument("--air", default="air")
    args = ap.parse_args()

    mapping = dict(BUTTONS)
    pad = Pad(mapping)
    print("virtual gamepad ready", flush=True)

    sock = socket.create_connection(("127.0.0.1", args.port), timeout=10)
    sock.setblocking(False)

    clock = Clock()
    notes = {}
    pending = []       # (time_ms, action, lane, idx)
    judged = []
    buf = ""
    t0 = time.monotonic()
    last_log = t0
    trace = open("bot_trace.txt", "w", encoding="utf-8")
    stop = False

    while time.monotonic() - t0 < args.secs and not stop:
        try:
            chunk = sock.recv(65536)
            if chunk:
                buf += chunk.decode("utf-8", "replace")
        except BlockingIOError:
            pass
        if buf:
            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                if not line.strip():
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue
                ev = msg.get("ev")
                if ev == "clock":
                    clock.update(float(msg["t"]))
                elif ev == "note":
                    notes[msg["idx"]] = msg
                    trace.write(f"note idx={msg.get('idx')} lane={msg.get('lane')} kind={msg.get('kind')} "
                                f"hit={msg.get('hit_ms')} long_ptick={msg.get('long_ptick')} "
                                f"cfg_type={msg.get('cfg_type')} cfg_bms={msg.get('cfg_bms')} "
                                f"jump={msg.get('jump')} double={msg.get('double')}\n")
                    trace.flush()
                    hit = float(msg["hit_ms"])
                    lane = "ground" if msg.get("lane") == "ground" else "air"
                    kind = msg.get("kind")
                    if kind == "rapid":
                        t = hit
                        while t < hit + 1200.0:
                            pending.append((t, "down", lane, msg["idx"]))
                            pending.append((t + 20.0, "up", lane, msg["idx"]))
                            t += 60.0
                    elif kind == "hold":
                        try:
                            end = float(msg.get("long_ptick", "0")) * 1000.0
                        except ValueError:
                            end = 0.0
                        if end <= hit:
                            end = hit + 400.0
                        pending.append((hit, "down", lane, msg["idx"]))
                        pending.append((end, "up", lane, msg["idx"]))
                    else:
                        pending.append((hit, "down", lane, msg["idx"]))
                        pending.append((hit + 45.0, "up", lane, msg["idx"]))
                    if msg.get("double"):
                        other = "air" if lane == "ground" else "ground"
                        pending.append((hit, "down", other, msg["idx"]))
                        pending.append((hit + 45.0, "up", other, msg["idx"]))
                elif ev == "judge":
                    judged.append((msg.get("idx"), msg.get("result")))
                    trace.write(f"judge idx={msg.get('idx')} result={msg.get('result')} "
                                f"b={msg.get('b1')},{msg.get('b2')},{msg.get('b3')}\n")
                    trace.flush()
                elif ev == "stage_end":
                    stop = True
                    print("stage end received", flush=True)
        now = clock.now()
        if now is not None:
            pending.sort(key=lambda e: e[0])
            while pending and pending[0][0] <= now - args.lead:
                _, action, lane, idx = pending.pop(0)
                pad.set(lane, action == "down")
        t = time.monotonic()
        if t - last_log > 4.0:
            last_log = t
            print(f"t={now if now is None else round(now)} notes={len(notes)} "
                  f"pending={len(pending)} judged={len(judged)}", flush=True)

    for lane in list(pad.held):
        pad.set(lane, False)
    print(f"done: notes={len(notes)} judged={len(judged)}")
    if judged:
        counts = {}
        for _, r in judged:
            counts[r] = counts.get(r, 0) + 1
        print("judge result counts:", counts)
    time.sleep(1.0)


if __name__ == "__main__":
    main()
