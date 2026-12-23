"""Phase 3 adapter: bridge the Muse Dash mod to the fly-brain server.

  mod (TCP 8766, client)  ->  this script  ->  brain server (TCP 8765, we listen)
  brain events -> virtual Xbox gamepad (A = ground, D-pad Up = air)

Run after the game is up; start brain_server.py afterwards; then start a stage.
"""
import json
import os
import select
import socket
import sys
import time

import vgamepad as vg

MOD_PORT = 8766
BRAIN_PORT = 8765
GROUND_BTN = vg.XUSB_BUTTON.XUSB_GAMEPAD_A
AIR_BTN = vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_UP


class Clock:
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


def build_vis(notes, judged, now_ms):
    """Raw game notes -> the 'visible notes' list the brain loop consumes.

    Holds arrive as a run of MusicData sub-notes (lp_start ... lp_end, one
    every ~100 ms).  Collapse a complete run into a single hold whose duration
    is the last tick minus the head tick.  Holds and rapids stay in the list
    for their whole duration even after their first [JUDGE] event, otherwise
    the sustained drive would be cut off.
    """
    vis = []
    holds = {}
    for idx, n in notes.items():
        kind = n.get("kind", "tap")
        if kind == "hold":
            holds.setdefault(n.get("lane", "ground"), []).append((float(n["hit_ms"]), idx, n))
            continue
        if idx in judged:
            continue
        hit = float(n["hit_ms"])
        dur = float(n.get("_dur", 0.0))
        # isBossNote overwrites isMul in the mod's kind string: boss rapid notes
        # arrive as kind "boss" + mul=true.  Drive them exactly like a rapid
        # (rapid-channel pulses + mash head); otherwise they fall back to the
        # tap channel and are never recognised as a mash.
        if n.get("mul"):
            kind = "rapid"
        sustained = kind == "rapid" and now_ms <= hit + dur + 100.0
        if hit - now_ms < -120.0 and not sustained:
            continue
        if hit - now_ms > 1470.0:
            continue
        vis.append({"id": idx, "lane": n.get("lane", "ground"), "kind": kind,
                    "hit_at": hit, "duration": dur, "hits": 1})

    for lane, items in holds.items():
        items.sort(key=lambda x: x[0])
        group = None
        for hit, idx, n in items:
            if n.get("lp_start"):
                group = {"id": idx, "hit": hit, "last": hit}
            elif group is None:
                continue
            group["last"] = hit
            if n.get("lp_end"):
                dur = group["last"] - group["hit"]
                if group["hit"] - now_ms <= 1470.0 and now_ms <= group["hit"] + dur + 100.0:
                    vis.append({"id": group["id"], "lane": lane, "kind": "hold",
                                "hit_at": group["hit"], "duration": dur, "hits": 1})
                group = None
    return vis


def main() -> None:
    trigger = None
    timeout = 420.0
    for a in sys.argv[1:]:
        if a.startswith("--trigger="):
            trigger = a.split("=", 1)[1]
        elif a.startswith("--timeout="):
            timeout = float(a.split("=", 1)[1])
    mod = socket.create_connection(("127.0.0.1", MOD_PORT), timeout=10)
    mod.setblocking(False)
    print("connected to mod", flush=True)

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", BRAIN_PORT))
    srv.listen(1)
    srv.setblocking(False)
    print(f"listening for brain on {BRAIN_PORT}", flush=True)

    pad = vg.VX360Gamepad()
    clock = Clock()
    notes = {}
    skipped_music = 0
    kinds = {}
    judged = set()
    pending = []
    mod_buf = ""
    brain_buf = ""
    brain_sock = None
    last_state = 0.0
    last_log = time.monotonic()
    t_start = time.monotonic()
    brain_events = 0
    stage_seen = False
    stop = False

    while not stop and time.monotonic() - t_start < timeout:
        read = [mod]
        if brain_sock:
            read.append(brain_sock)
        try:
            ready, _, _ = select.select(read, [], [], 0.005)
        except (OSError, ValueError):
            break

        for s in ready:
            if s is mod:
                try:
                    chunk = mod.recv(65536)
                except BlockingIOError:
                    chunk = b""
                if not chunk:
                    print("mod closed", flush=True)
                    stop = True
                    break
                mod_buf += chunk.decode("utf-8", "replace")
                while "\n" in mod_buf:
                    line, mod_buf = mod_buf.split("\n", 1)
                    if not line.strip():
                        continue
                    try:
                        msg = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    ev = msg.get("ev")
                    if ev == "clock":
                        clock.update(float(msg["t"]))
                    elif ev == "chart":
                        notes.clear()
                        judged.clear()
                        pending.clear()
                        stage_seen = True
                        print("stage start", flush=True)
                    elif ev == "note":
                        if not stage_seen:
                            continue   # stale message from an earlier stage
                        # cfg_type 7 / Music are the blue touch notes: they are
                        # auto-collected and must not be fed to the brain as
                        # buttons to press (the clone chart has no such notes)
                        if str(msg.get("cfg_type", "")) == "7":
                            skipped_music += 1
                            continue
                        # NOTE: long_ptick is NOT an end time (it is ~head_s - 1.075 s).
                        # Duration sources (v0.8): holds are collapsed in build_vis()
                        # from lp_start..lp_end (last tick - head tick); a rapid's
                        # lp_cnt is the number of hits the game expects -> at our
                        # 50 ms pulse cadence dur = lp_cnt * 50 ms.
                        hit_ms = float(msg.get("hit_ms", 0.0))
                        kind = msg.get("kind", "tap")
                        dur = 0.0
                        # isBossNote overwrites isMul in the mod's kind string: a boss
                        # rapid arrives as kind "boss" + mul=true -> same duration rule.
                        if kind == "rapid" or (kind == "boss" and msg.get("mul")):
                            dur = float(msg.get("lp_cnt", 0) or 0) * 50.0
                        msg["_dur"] = dur
                        notes[msg["idx"]] = msg
                        kinds[kind] = kinds.get(kind, 0) + 1
                        if len(notes) <= 40 or kind != "tap":
                            print("note", msg.get("idx"), "kind", kind, "lane", msg.get("lane"),
                                  "hit", hit_ms, "dur", round(dur), "long_ptick",
                                  msg.get("long_ptick"), "long_num", msg.get("long_num"),
                                  "cfg", msg.get("cfg_type"), msg.get("cfg_bms"),
                                  "double", msg.get("double"), "jump", msg.get("jump"),
                                  "music_skipped", skipped_music, flush=True)
                    elif ev == "judge":
                        if not stage_seen:
                            continue   # stale message from an earlier stage
                        judged.add(msg["idx"])
                    elif ev == "stage_end":
                        if not stage_seen:
                            continue   # stale message from an earlier stage
                        print("stage end; kinds=", kinds, flush=True)
                        stop = True
                        break
            elif brain_sock and s is brain_sock:
                try:
                    chunk = brain_sock.recv(65536)
                except BlockingIOError:
                    chunk = b""
                if not chunk:
                    print("brain closed", flush=True)
                    brain_sock = None
                    continue
                brain_buf += chunk.decode("utf-8", "replace")
                while "\n" in brain_buf:
                    line, brain_buf = brain_buf.split("\n", 1)
                    if not line.strip():
                        continue
                    try:
                        msg = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    for e in msg.get("events", []):
                        at = float(e.get("at", clock.now() if clock.now() is not None else 0.0))
                        pending.append((at, e["action"], int(e["lane"])))
                        brain_events += 1

        if brain_sock is None:
            try:
                brain_sock, _ = srv.accept()
                brain_sock.setblocking(False)
                brain_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                print("brain connected", flush=True)
            except BlockingIOError:
                pass

        if trigger and brain_sock is not None and os.path.exists(trigger):
            # file-based start trigger: press A with our own virtual pad once
            # the brain client is connected (game must be on the difficulty panel)
            try:
                os.remove(trigger)
            except OSError:
                pass
            pad.press_button(button=vg.XUSB_BUTTON.XUSB_GAMEPAD_A)
            pad.update()
            time.sleep(0.1)
            pad.release_button(button=vg.XUSB_BUTTON.XUSB_GAMEPAD_A)
            pad.update()
            print("trigger: pressed A", flush=True)

        now_ms = clock.now()
        if brain_sock and now_ms is not None and time.monotonic() - last_state >= 0.012:
            last_state = time.monotonic()
            vis = build_vis(notes, judged, now_ms)
            try:
                brain_sock.sendall((json.dumps({"t": round(now_ms, 1), "notes": vis}) + "\n").encode())
            except OSError as e:
                print("send brain failed:", e, flush=True)
                brain_sock = None

        if now_ms is not None and pending:
            pending.sort(key=lambda e: e[0])
            while pending and pending[0][0] <= now_ms:
                _, action, lane = pending.pop(0)
                btn = GROUND_BTN if lane == 0 else AIR_BTN
                if action == "press":
                    pad.press_button(button=btn)
                else:
                    pad.release_button(button=btn)
                pad.update()

        t = time.monotonic()
        if t - last_log > 5.0:
            last_log = t
            print(f"t={now_ms if now_ms is None else round(now_ms)} notes={len(notes)} "
                  f"judged={len(judged)} brain_events={brain_events} pending={len(pending)} "
                  f"music_skipped={skipped_music}",
                  flush=True)

    pad.reset()
    pad.update()
    for s in (mod, brain_sock, srv):
        if s is not None:
            try:
                s.close()
            except OSError:
                pass
    print(f"done: notes={len(notes)} judged={len(judged)} brain_events={brain_events} kinds={kinds}")


if __name__ == "__main__":
    main()
