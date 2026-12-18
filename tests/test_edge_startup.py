"""The edge server answers while it loads (edge/startup.py): HTTP 503 "starting" with the phase, then the real app on the
same listening socket. The headset's loading screen reads these answers."""
import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from edge.startup import StartupStatus


def _get(url: str):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def test_health_says_starting_with_the_phase_and_waiters_keep_waiting():
    status = StartupStatus("127.0.0.1", 0, backend="model", model="meshinpainting", device="cuda").start()
    try:
        base = "http://127.0.0.1:%d" % status.sock.getsockname()[1]
        code, body = _get(base + "/health")
        assert code == 503  # whoever waits for a 200 (quest.py, EdgeControl, the benchmarks) keeps waiting
        assert body["status"] == "starting" and body["phase"] == "loading_model"
        assert body["label"] == "MeshInPainting" and body["device"] == "cuda" and body["elapsed_s"] >= 0
        status.note("[edge] MeshInPainting package not found: writing it once in x (about a minute)")
        code, body = _get(base + "/health")
        assert body["phase"] == "writing_package" and body["detail"].startswith("MeshInPainting package not found")
        status.set("references", "reference clouds of 'demo_room'")
        assert _get(base + "/health")[1]["phase"] == "references"
        assert _get(base + "/reconstruct")[0] == 503
    finally:
        status.close()


def test_a_port_already_taken_is_found_at_once():
    first = StartupStatus("127.0.0.1", 0)
    try:
        with pytest.raises(OSError):
            StartupStatus("127.0.0.1", first.sock.getsockname()[1])
    finally:
        first.close()


def test_the_app_takes_over_the_same_socket():
    import uvicorn
    from edge.reconstruction import MockBackend
    from edge.server import create_app

    status = StartupStatus("127.0.0.1", 0, backend="mock").start()
    port = status.sock.getsockname()[1]
    assert _get(f"http://127.0.0.1:{port}/health")[0] == 503
    server = uvicorn.Server(uvicorn.Config(create_app(MockBackend()), log_level="warning", access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [status.handover()]}, daemon=True)
    thread.start()
    try:
        deadline = time.time() + 20
        while not server.started and time.time() < deadline:
            time.sleep(0.05)
        code, body = _get(f"http://127.0.0.1:{port}/health")
        assert code == 200 and body["status"] == "ok" and body["backend"] == "mock"
    finally:
        server.should_exit = True
        thread.join(timeout=10)
