"""What the edge server is doing while it starts, for the clients that already ask (the headset's loading screen).

Loading a model takes from seconds to minutes (the first time on a PC MeshInPainting also writes its package), and the
FastAPI app exists only afterwards: until then nobody would answer, and the headset could not tell a server that is
loading from one that is off. StartupStatus binds the server's port at once and answers GET /health with HTTP 503 and
{"status": "starting", "phase", "detail", "elapsed_s", ...}; every other path gets a plain 503. 503 keeps every client
that only waits for a 200 (quest.py, EdgeControl, the benchmarks) waiting as before. When the app is ready the same
listening socket is handed to uvicorn (``handover``): no moment without a listener, connections made meanwhile wait in
its backlog.

Phases: "loading_model" (the backend, i.e. the weights), "writing_package" (the on-device package written once, from
the backend's own log line), "references" (the scene's reference clouds for the accuracy), "starting_api".
"""
from __future__ import annotations

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Optional

DISPLAY = {"meshinpainting": "MeshInPainting", "mip": "MeshInPainting", "meshpad": "MeshPad",
           "meshanything": "MeshAnything V2", "fastmesh": "FastMesh", "treemeshgpt": "TreeMeshGPT",
           "meshinpainting_pc": "MeshInPainting (points)", "mip_pc": "MeshInPainting (points)"}


class StartupStatus:
    def __init__(self, host: str, port: int, *, backend: str = "", model: str = "", device: str = ""):
        self.started = time.time()
        self.phase, self.detail = "loading_model", ""
        label = backend if backend in ("mock", "classical") else DISPLAY.get(model.lower(), model)
        self.info = {"backend": backend, "model": model, "label": label, "device": device}
        self._lock = threading.Lock()
        family = socket.AF_INET6 if ":" in host else socket.AF_INET
        self.sock = socket.socket(family, socket.SOCK_STREAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows: never share the port with another server
                self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind((host, port))
            self.sock.listen(128)
        except OSError:
            self.sock.close()
            raise
        self._http: Optional[HTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def body(self) -> dict:
        with self._lock:
            return {"status": "starting", "phase": self.phase, "detail": self.detail, **self.info,
                    "elapsed_s": round(time.time() - self.started, 1), "server_time": time.time()}

    def set(self, phase: str, detail: str = "") -> None:
        with self._lock:
            self.phase, self.detail = phase, detail

    def note(self, message: str) -> None:
        """A line of the backend's log while it loads: the detail shown to the user; the package line names its phase."""
        text = message.replace("[edge] ", "").strip()
        with self._lock:
            self.detail = text
            if "package not found" in text:
                self.phase = "writing_package"

    def start(self) -> "StartupStatus":
        status = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                data = json.dumps(status.body() if self.path.split("?")[0] == "/health"
                                  else {"detail": "the edge server is starting"}).encode("utf-8")
                self.send_response(503)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Retry-After", "1")
                self.end_headers()
                self.wfile.write(data)

            do_POST = do_GET

            def log_message(self, *args):  # quiet: the headset asks once a second
                pass

        self._http = HTTPServer(self.sock.getsockname()[:2], Handler, bind_and_activate=False)
        self._http.socket.close()
        self._http.socket = self.sock
        self._thread = threading.Thread(target=self._http.serve_forever, kwargs={"poll_interval": 0.2},
                                        name="startup-status", daemon=True)
        self._thread.start()
        return self

    def handover(self) -> socket.socket:
        """Stops answering and gives the listening socket (still open) to whoever serves next."""
        if self._http is not None:
            self._http.shutdown()  # waits for the serving loop to end; the socket stays open
            self._thread.join(timeout=5)
            self._http = None
        return self.sock

    def close(self) -> None:
        self.handover()
        self.sock.close()
