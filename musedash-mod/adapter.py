"""Phase 1 read-side check: connect to the Muse Dash mod (127.0.0.1:8766) and
print the live note stream the game spawns.

Usage: python adapter.py [port]
"""
import json
import socket
import sys
import time

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
HOST = "127.0.0.1"


def main() -> None:
    sock = socket.create_connection((HOST, PORT), timeout=10)
    sock.settimeout(1.0)
    print(f"connected {HOST}:{PORT}", flush=True)
    buf = ""
    notes = 0
    last_kind = ""
    kinds = {}
    lanes = {}
    t0 = time.time()
    while True:
        try:
            chunk = sock.recv(65536)
        except socket.timeout:
            if time.time() - t0 > 180:
                print(f"timeout; notes={notes}", flush=True)
                break
            continue
        if not chunk:
            print("connection closed", flush=True)
            break
        buf += chunk.decode("utf-8", "replace")
        while "\n" in buf:
            line, buf = buf.split("\n", 1)
            if not line.strip():
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                print("bad json:", line[:80], flush=True)
                continue
            ev = msg.get("ev")
            if ev == "note":
                notes += 1
                kinds[msg.get("kind", "?")] = kinds.get(msg.get("kind", "?"), 0) + 1
                lanes[msg.get("lane", "?")] = lanes.get(msg.get("lane", "?"), 0) + 1
                print(f"note #{notes} {msg.get('lane')} {msg.get('kind')} "
                      f"hit={msg.get('hit_ms')} now={msg.get('now_ms')} "
                      f"long_ptick={msg.get('long_ptick')} uid={msg.get('uid')}", flush=True)
            elif ev == "chart":
                print(f"chart raw={msg.get('raw')} sorted={msg.get('sorted')}", flush=True)
            elif ev == "clock" and notes == 0 and last_kind != "clock":
                last_kind = "clock"
                print(f"clock t={msg.get('t')}", flush=True)
        if notes and notes % 50 == 0:
            print(f"--- {notes} notes, kinds={kinds} lanes={lanes}", flush=True)


if __name__ == "__main__":
    main()
