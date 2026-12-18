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
        status.begin("writing_package", "export spec_long package · addition.pth -> safetensors (fp16)")
        code, body = _get(base + "/health")
        assert body["phase"] == "writing_package" and body["detail"].startswith("export spec_long package")
        status.set("references", "reference clouds of 'demo_room'")
        assert _get(base + "/health")[1]["phase"] == "references"
        assert _get(base + "/reconstruct")[0] == 503
    finally:
        status.close()


def test_health_lists_what_was_loaded_with_its_time():
    status = StartupStatus("127.0.0.1", 0, backend="model", model="meshinpainting", device="cuda").start()
    try:
        base = "http://127.0.0.1:%d" % status.sock.getsockname()[1]
        status.note("[edge] loading MeshInPainting's pass engine on cuda...")  # a log line names the first step only
        status.begin("torch", "import torch 2.7.1")
        status.note("[edge] some other log line")  # not over the step's own text
        status.fact("gpu", "NVIDIA GeForce GT 1030 2.0 GB")
        status.begin("decoder", "decoder.safetensors 288 MB · cuda fp32", total=30)
        status.advance(12)
        code, body = _get(base + "/health")
        assert code == 503 and body["phase"] == "decoder" and body["detail"] == "decoder.safetensors 288 MB · cuda fp32"
        assert (body["done"], body["total"]) == (12, 30) and body["phase_s"] >= 0
        assert [s["phase"] for s in body["steps"]] == ["loading_model", "torch"]
        assert body["steps"][1]["text"] == "import torch 2.7.1" and body["steps"][1]["s"] >= 0
        assert body["facts"] == {"gpu": "NVIDIA GeForce GT 1030 2.0 GB"}
        status.advance(30, "decoder.safetensors 288 MB · cuda fp32 (604 MB)")
        summary = status.summary()  # for /health once the app answers: the step in progress counts as done
        assert [s["phase"] for s in summary["steps"]] == ["loading_model", "torch", "decoder"]
        assert summary["steps"][2]["text"].endswith("(604 MB)") and summary["startup_s"] >= 0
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
    status.begin("api", "uvicorn")
    app = create_app(MockBackend(), startup=status.summary())
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [status.handover()]}, daemon=True)
    thread.start()
    try:
        deadline = time.time() + 20
        while not server.started and time.time() < deadline:
            time.sleep(0.05)
        code, body = _get(f"http://127.0.0.1:{port}/health")
        assert code == 200 and body["status"] == "ok" and body["backend"] == "mock"
        assert [s["phase"] for s in body["steps"]] == ["api"]  # a headset that comes later still sees what was loaded
    finally:
        server.should_exit = True
        thread.join(timeout=10)
