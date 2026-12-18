"""What the edge server is doing while it starts, for the clients that already ask (the headset's loading screen).

Loading a model takes from seconds to minutes (the first time on a PC MeshInPainting also writes its package), and the
FastAPI app exists only afterwards: until then nobody would answer, and the headset could not tell a server that is
loading from one that is off. StartupStatus binds the server's port at once and answers GET /health with HTTP 503 and
{"status": "starting", "phase", "detail", "elapsed_s", ...}; every other path gets a plain 503. 503 keeps every client
that only waits for a 200 (quest.py, EdgeControl, the benchmarks) waiting as before. When the app is ready the same
listening socket is handed to uvicorn (``handover``): no moment without a listener, connections made meanwhile wait in
its backlog.

What it loads is told as steps, each a technical line (file, size, parameters, device, precision) with its time:
``begin(phase, text, total)`` starts one (the one in progress is finished), ``advance(done, text)`` counts it (layers,
CUDA graphs), ``fact`` adds a fixed fact (torch, the GPU). The body lists the finished steps, the one in progress with
done / total, and the facts; ``summary()`` is the same record for /health once the app answers (a headset that connects
later still sees what was loaded). Phases of the server: "torch", "package" or "writing_package" (the on-device package
written the first time), "encoder", "decoder", "speculator", "cache", "graphs", "warmup", "weights" (other backends),
"references", "api"; "loading_model" before the first step (with the backend's log line, if any).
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
        self.done: Optional[int] = None  # the step in progress counted (layers, graphs), when it can be
        self.total: Optional[int] = None
        self.phase_started = self.started
        self.steps: list[dict] = []  # the finished steps: phase, text, seconds
        self.facts: dict = {}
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
            now = time.time()
            return {"status": "starting", "phase": self.phase, "detail": self.detail, "done": self.done or 0,
                    "total": self.total or 0, "phase_s": round(now - self.phase_started, 1), "steps": list(self.steps),
                    "facts": dict(self.facts), **self.info, "elapsed_s": round(now - self.started, 1),
                    "server_time": now}

    def begin(self, phase: str, text: str = "", total: Optional[int] = None) -> None:
        """A new step: the one in progress is finished, with its time."""
        with self._lock:
            now = time.time()
            self._finish(now)
            self.phase, self.detail, self.phase_started = phase, text, now
            self.done, self.total = (0, int(total)) if total else (None, None)

    def advance(self, done: Optional[int] = None, text: Optional[str] = None) -> None:
        """The step in progress: how far it is (of its total) and, when given, its text with what is known now."""
        with self._lock:
            if done is not None:
                self.done = int(done)
            if text is not None:
                self.detail = text

    def fact(self, key: str, value) -> None:
        with self._lock:
            self.facts[key] = value

    def summary(self) -> dict:
        """The record of the start for /health once the app answers: the steps (the one in progress as finished now),
        the facts and the seconds since the process took the port."""
        with self._lock:
            now = time.time()
            steps = list(self.steps)
            if self.detail:
                steps.append({"phase": self.phase, "text": self.detail, "s": round(now - self.phase_started, 2)})
            return {"steps": steps, "facts": dict(self.facts), "startup_s": round(now - self.started, 1)}

    def _finish(self, now: float) -> None:
        if self.detail:  # a step nobody described (the first, when no log line came) is not listed
            self.steps.append({"phase": self.phase, "text": self.detail, "s": round(now - self.phase_started, 2)})

    def set(self, phase: str, detail: str = "") -> None:
        self.begin(phase, detail)

    def note(self, message: str) -> None:
        """A line of the backend's log while it loads: the text of the first step, before any step of its own (the
        steps say what they load themselves)."""
        text = message.replace("[edge] ", "").strip()
        with self._lock:
            if self.phase == "loading_model" and not self.steps:
                self.detail = text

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
