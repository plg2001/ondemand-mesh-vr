"""The real Edge server (edge.server, over HTTP) around a scripted model, for the tests of its clients and of its queue."""
import contextlib
import io
import threading
import time

import uvicorn
from PIL import Image

from edge.reconstruction import Reconstruction, ReconstructionError, unit_box
from edge.server import create_app


class ScriptedModel:
    """Generates as MeshInPainting with --batch: ``places`` objects at a time, the others wait; every pass takes pass_s
    and gives five coordinates of each. ``fail``: {object number, in order of request: HTTP status}; ``pause``: (after so many
    passes, seconds) every object stands still, as when others have their turn."""

    input_kind, batching, streams = "sketch", True, True

    def __init__(self, places=2, passes=4, pass_s=0.05, fail=None, pause=(0, 0.0)):
        self.max_batch, self.passes, self.pass_s, self.fail, self.pause = places, passes, pass_s, dict(fail or {}), pause
        self._rows, self._lock = threading.Semaphore(places), threading.Lock()
        self.requests = self.open = self.most_open = self.running = self.dropped = 0
        self.health_idle = self.health_busy = 0

    def describe(self):
        return {"backend": "model", "model": "scripted", "model_display": "Scripted", "device_name": "Test GPU",
                "input": self.input_kind, "max_batch": self.max_batch}

    def state(self):
        if self.open:
            self.health_busy += 1
        else:
            self.health_idle += 1
        return {"generating": self.running, "waiting": self.open - self.running, "preparing": 0}

    def reconstruct_sketch(self, strokes, seed=0, on_tokens=None, on_start=None):
        with self._lock:
            number, self.requests = self.requests, self.requests + 1
            self.open += 1
            self.most_open = max(self.most_open, self.open)
        t0 = time.perf_counter()
        try:
            if number in self.fail:
                raise ReconstructionError("scripted failure", self.fail[number])
            with self._rows:
                queue_s = time.perf_counter() - t0
                with self._lock:
                    self.running += 1
                try:
                    for i in range(self.passes):
                        time.sleep(self.pass_s)
                        if on_tokens is not None and on_tokens([3 + i] * 5) is False:
                            self.dropped += 1
                            raise ReconstructionError("nobody listens any more", 499)
                        if i + 1 == self.pause[0]:
                            time.sleep(self.pause[1])
                finally:
                    with self._lock:
                        self.running -= 1
        finally:
            with self._lock:
                self.open -= 1
        info = {"tokens": 5 * self.passes, "decode_steps": self.passes, "raw_triangles": 12, "centre": [0.0, 0.0, 0.0],
                "scale": 1.0, "truncated": False, "batch_mean": 1.0, "batch_max": 1, "queue_ms": queue_s * 1e3,
                "first_triangle_s": queue_s + 2 * self.pass_s}
        return Reconstruction(unit_box(), {"preprocess": 0.0, "inference": self.passes * self.pass_s * 1e3,
                                           "postprocess": 0.0}, info)


@contextlib.contextmanager
def live(backend, **options):
    """The server's address while it runs."""
    server = uvicorn.Server(uvicorn.Config(create_app(backend, **{"log_csv": None, "verbose": False, **options}),
                                           host="127.0.0.1", port=0, log_level="warning", access_log=False))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.time() + 20
        while not server.started and time.time() < deadline:
            time.sleep(0.01)
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def sketch_png(number: int = 0) -> bytes:
    """A square drawn on white, as an image file; with another number another drawing, hence another object."""
    image = Image.new("L", (224, 224), 255)
    for i in range(60, 165):
        for x, y in ((i, 60), (i, 164), (60, i), (164, i)):
            image.putpixel((x, y), 0)
    for i in range(number):
        image.putpixel((70 + i % 80, 80 + i // 80), 0)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()
