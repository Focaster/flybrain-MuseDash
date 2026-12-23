"""Live SSE server for the 3D point-cloud page.

Started by brain_clone_loop.py --serve PORT. It serves the static brain3d page
(docs/visualization/brain3d) plus two dynamic endpoints:

  GET /live/meta   json: n_points / regions / subtitle ...
  GET /live        text/event-stream: one JSON frame per event
                   {"t": ms, "prob": [g,a,m], "active": int, "bits": base64}

`bits` is the little-endian bit-packed "spiked this frame" mask for the
139,662 neurons that have soma coordinates (17,458 bytes -> ~23 KB base64).
"""
import base64
import json
import queue
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class LiveHub:
    def __init__(self):
        self._subs = []
        self._lock = threading.Lock()

    def subscribe(self):
        q = queue.Queue(maxsize=4)
        with self._lock:
            self._subs.append(q)
        return q

    def unsubscribe(self, q):
        with self._lock:
            if q in self._subs:
                self._subs.remove(q)

    def subscribers(self):
        with self._lock:
            return len(self._subs)

    def publish(self, payload):
        with self._lock:
            subs = list(self._subs)
        for q in subs:
            try:
                q.put_nowait(payload)
            except queue.Full:
                # slow client: drop the oldest frame, keep the stream current
                try:
                    q.get_nowait()
                except queue.Empty:
                    pass
                try:
                    q.put_nowait(payload)
                except queue.Full:
                    pass


class LiveServer:
    def __init__(self, port, web_dir, static_meta):
        self.port = int(port)
        self.hub = LiveHub()
        self.meta = {k: static_meta[k] for k in
                     ("title", "subtitle", "n_points", "n_neurons_total", "regions",
                      "coord_scale") if k in static_meta}
        self.meta["live"] = True
        handler = _make_handler(Path(web_dir), self.hub, self.meta)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", self.port), handler)
        self.httpd.daemon_threads = True
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self.httpd.serve_forever,
                                        kwargs={"poll_interval": 0.2}, daemon=True)
        self._thread.start()
        print(f"live viewer: http://127.0.0.1:{self.port}/?live=1", flush=True)

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def publish_frame(self, t_ms, prob, active, packed):
        payload = json.dumps({
            "t": round(float(t_ms), 1),
            "prob": [round(float(x), 3) for x in prob],
            "active": int(active),
            "bits": base64.b64encode(packed.tobytes()).decode("ascii"),
        }, separators=(",", ":")).encode("utf-8")
        self.hub.publish(payload)


def _make_handler(web_dir, hub, live_meta):
    class Handler(SimpleHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(web_dir), **kwargs)

        def log_message(self, *args):
            pass

        def handle(self):
            try:
                super().handle()
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                pass   # a browser closed its keep-alive / SSE socket

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/live/meta":
                body = json.dumps(live_meta, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/live":
                self._serve_events()
                return
            super().do_GET()

        def _serve_events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            q = hub.subscribe()
            try:
                self.wfile.write(b": hello\n\n")
                self.wfile.flush()
                while True:
                    try:
                        payload = q.get(timeout=10.0)
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                        continue
                    self.wfile.write(b"data: " + payload + b"\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                hub.unsubscribe(q)

    return Handler
