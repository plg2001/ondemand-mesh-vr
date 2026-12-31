"""The pass engine (models/mesh_wrappers/passes.py): MeshInPainting's decoder with a fixed-size key/value cache, several
sequences per decoder pass, CUDA graphs. Every sequence must get exactly the tokens MeshInPaintingReference gives it
alone (the reference is checked against her own classes in tests/test_ondevice_meshinpainting.py). A tiny ShapeLlama
package with random weights is written here without her code, so these tests need no clone and no weights."""
import json
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from mesh_wrappers import ondevice as od
from mesh_wrappers import ondevice_meshinpainting as mip

COND_LEN, HIDDEN = 5, 64
PREFIX = COND_LEN + len(od.COND_IDS) + 1  # condition, [bos, eos], bos


def _tiny_package(tmp_path, layers=3, hidden=HIDDEN, heads=4, kv_heads=2, ffn=96, cond_len=COND_LEN, seed=0,
                  limit=120):
    """A ShapeLlama-shaped package with random fp16-exact values and IBM's speculator (label_pad), as the exporter
    writes MeshInPainting spec_long; the "&" separator made likelier so that strips (one-token steps) occur."""
    g = torch.Generator().manual_seed(seed)
    r = lambda *shape: (torch.randn(*shape, generator=g) * 0.2).half().float()  # noqa: E731
    hd = hidden // heads
    sd = {"transformer.model.embed_tokens.weight": r(od.VOCAB, hidden),
          "transformer.token_embed_positions.weight": r(16, hidden),
          "transformer.model.norm.weight": 1 + r(hidden), "transformer.lm_head.weight": r(od.VOCAB, hidden)}
    sd["transformer.lm_head.weight"][od.SEP] = sd["transformer.lm_head.weight"][65] * 1.01
    dims = {"q": (hidden, hidden), "k": (kv_heads * hd, hidden), "v": (kv_heads * hd, hidden), "o": (hidden, hidden),
            "gate": (ffn, hidden), "up": (ffn, hidden), "down": (hidden, ffn)}
    for i in range(layers):
        p = f"transformer.model.layers.{i}."
        sd[p + "input_layernorm.weight"] = 1 + r(hidden)
        sd[p + "post_attention_layernorm.weight"] = 1 + r(hidden)
        for n, (o, k) in dims.items():
            part = "mlp" if n in ("gate", "up", "down") else "self_attn"
            sd[f"{p}{part}.{n}_proj.weight"] = r(o, k)
            sd[f"{p}{part}.{n}_proj.bias"] = r(o)
    cfg = SimpleNamespace(num_hidden_layers=layers, num_attention_heads=heads, num_key_value_heads=kv_heads,
                          hidden_size=hidden, intermediate_size=ffn, rms_norm_eps=1e-6, max_position_embeddings=256)
    inv_freq = 1.0 / 10000 ** (torch.arange(0, hd, 2).float() / hd)
    specs, meta = mip.llama_decoder_parts(sd, "transformer.", cfg, inv_freq, cond_len, (layers - 2, layers - 1, layers))
    files = {"decoder": od.write_safetensors(tmp_path / "decoder.safetensors", specs, meta)}
    inner = 3 * hidden
    spec_sd = {}
    for i in range(2):
        spec_sd[f"emb.{i}.weight"] = r(od.VOCAB, inner)
        spec_sd[f"proj.{i}.weight"] = r(inner, inner) * 0.3
        spec_sd[f"head.{i}.weight"] = r(od.VOCAB, inner)
        spec_sd[f"ln.{i}.weight"] = 1 + r(inner)
        spec_sd[f"ln.{i}.bias"] = r(inner)
    s_specs, s_meta = od.speculator_parts(spec_sd)
    s_meta["inds"] = "label_pad"
    files["speculator"] = od.write_safetensors(tmp_path / "speculator.safetensors", s_specs, s_meta)
    man = mip.manifest(files, limit, "tiny", speculator_required=True)
    (tmp_path / od.MANIFEST).write_text(json.dumps(man), encoding="utf-8")
    return mip.MeshInPaintingReference(tmp_path, parts=("decoder", "speculator"))


def _conds(n, seed=1):
    g = torch.Generator().manual_seed(seed)
    return [torch.randn(COND_LEN, HIDDEN, generator=g) for _ in range(n)]


def test_tiny_package_exercises_strips(tmp_path):
    """The fixture is useful only if sequences contain specials (one-token passes), not just x, y, z triples."""
    ref = _tiny_package(tmp_path)
    toks = [t for c in _conds(3) for t in ref.sample_tokens(c, seed=None, max_new_tokens=120).tokens]
    assert any(t == od.SEP for t in toks)


def _pass_ends(tokens):
    """How many tokens there are after each pass: an x brings its y and z, a special token comes alone."""
    ends, at = [0], 0
    while at < len(tokens):
        at += 1 if tokens[at] in od.SPECIAL else 3
        ends.append(min(at, len(tokens)))
    return ends


def test_a_generation_resumes_from_the_tokens_of_another(tmp_path):
    """Phase 3: the headset goes on from the tokens the edge had sent when it disappeared. Whatever the pass it was at,
    and whatever the blocks the tokens are fed in, the sequence is the one generated without interruption."""
    ref = _tiny_package(tmp_path)
    for c in _conds(2, seed=5):
        whole = ref.sample_tokens(c, seed=None, max_new_tokens=120)
        ends = _pass_ends(whole.tokens)
        assert len(ends) == whole.steps + 2  # the start, the first choice (from the prefill), then one per pass
        for k, received in enumerate(ends):
            got = ref.sample_tokens(c, seed=None, max_new_tokens=120, resume=whole.tokens[:received],
                                    block=(1, 7, 64)[k % 3])
            assert got.tokens == whole.tokens, received
            assert got.truncated == whole.truncated and got.resumed == received
            if received and received < len(whole.tokens):
                assert got.steps == whole.steps - k  # only the passes that were missing


def test_a_resumed_generation_keeps_the_strips(tmp_path):
    ref = _tiny_package(tmp_path)
    c = _conds(1, seed=6)[0]
    whole = ref.generate(c, seed=None, max_new_tokens=120)
    got = ref.generate(c, seed=None, max_new_tokens=120, resume=whole.tokens[:_pass_ends(whole.tokens)[9]])
    assert (got.triangles is None and whole.triangles is None) or np.array_equal(got.triangles, whole.triangles)


def test_a_sampled_generation_resumes_too(tmp_path):
    """With the random numbers that come next: one was drawn for every pass. The bos this model is fed again is not one of
    its tokens: nothing is added before those of the other device."""
    ref = _tiny_package(tmp_path)
    c = _conds(1)[0]
    whole = ref.sample_tokens(c, seed=3, max_new_tokens=60)
    assert whole.tokens != ref.sample_tokens(c, seed=None, max_new_tokens=60).tokens
    for received in _pass_ends(whole.tokens)[1:-1]:
        got = ref.sample_tokens(c, seed=3, max_new_tokens=60, resume=whole.tokens[:received])
        assert got.tokens == whole.tokens and got.resumed == received


def test_single_sequence_matches_reference(tmp_path):
    from mesh_wrappers.passes import PassEngine

    ref = _tiny_package(tmp_path)
    engine = PassEngine(tmp_path, device="cpu", rows=1, capacity=256, graphs=False)
    for c in _conds(3):
        want = ref.sample_tokens(c, seed=None, max_new_tokens=120)
        got = engine.generate([c], max_new_tokens=120)[0]
        assert got.tokens == want.tokens
        assert got.steps == want.steps and got.truncated == want.truncated


def test_rows_joining_and_leaving_match_reference(tmp_path):
    """Two rows, three sequences joining before passes 0, 3 and 7 (the third waits for a free row) with different
    limits, so they leave at different passes and the last row moves into a freed one: each gets its own tokens."""
    from mesh_wrappers.passes import PassEngine

    ref = _tiny_package(tmp_path)
    conds, limits = _conds(3, seed=2), [40, 120, 70]
    want = [ref.sample_tokens(c, seed=None, max_new_tokens=m) for c, m in zip(conds, limits)]
    engine = PassEngine(tmp_path, device="cpu", rows=2, capacity=256, graphs=False)
    joins = {0: 0, 3: 1, 7: 2}  # pass -> sequence that may join from then on
    pending, done, k = [], {}, 0
    while len(done) < 3:
        if k in joins:
            pending.append(joins[k])
        while pending and len(engine) < engine.rows:
            i = pending.pop(0)
            finished = engine.join(i, conds[i], limits[i])
            if finished is not None:
                done[i] = finished
        for key, result in engine.step():
            done[key] = result
        k += 1
    for i in range(3):
        assert done[i].tokens == want[i].tokens and done[i].steps == want[i].steps
    assert max(d.rows_max for d in done.values()) == 2


def test_capacity_truncates_cleanly(tmp_path):
    from mesh_wrappers.passes import PassEngine

    ref = _tiny_package(tmp_path)
    c = _conds(1, seed=3)[0]
    want = ref.sample_tokens(c, seed=None, max_new_tokens=120).tokens
    engine = PassEngine(tmp_path, device="cpu", rows=1, capacity=PREFIX + 30, graphs=False)
    got = engine.generate([c], max_new_tokens=120)[0]
    assert got.truncated and 0 < len(got.tokens) < len(want)
    assert got.tokens == want[:len(got.tokens)]


def test_fit_rows():
    from mesh_wrappers.passes import fit_rows

    per = 46 * 2**10
    assert fit_rows(free_bytes=10 * 2**30, rows=8, capacity=2048, bytes_per_position=per) == 8
    assert fit_rows(free_bytes=600 * 2**20, rows=8, capacity=2048, bytes_per_position=per) == 4
    assert fit_rows(free_bytes=100 * 2**20, rows=8, capacity=2048, bytes_per_position=per) == 1


def test_complete_gives_the_reference_triangles(tmp_path):
    from mesh_wrappers.passes import PassEngine, complete

    ref = _tiny_package(tmp_path)
    c = _conds(1, seed=4)[0]
    want = ref.sample_tokens(c, seed=None, max_new_tokens=120)
    want_tri, want_error = od.detokenize(od.mesh_tokens([od.BOS] + want.tokens, 120))  # MeshInPaintingReference.generate
    got = PassEngine(tmp_path, device="cpu", rows=1, capacity=256, graphs=False).generate([c], max_new_tokens=120)[0]
    tri, error = complete(got)
    assert len(want_tri) > 0 and np.array_equal(tri, want_tri) and error == want_error


@pytest.mark.skipif(not torch.cuda.is_available(), reason="needs CUDA")
def test_graphs_give_the_eager_tokens(tmp_path):
    """Every pass replayed from a CUDA graph captured for its (rows, cache columns) bucket: the same tokens as the same
    passes launched one operation at a time, with rows joining and leaving."""
    from mesh_wrappers.passes import PassEngine

    _tiny_package(tmp_path)
    conds = _conds(5, seed=5)
    eager = PassEngine(tmp_path, device="cuda", rows=4, capacity=256, graphs=False).generate(conds, 120)
    engine = PassEngine(tmp_path, device="cuda", rows=4, capacity=256, graphs=True)
    assert engine.describe()["graphs"] > 0
    assert [r.tokens for r in engine.generate(conds, 120)] == [r.tokens for r in eager]


@pytest.mark.skipif(not torch.cuda.is_available(), reason="needs CUDA")
def test_graphs_share_their_work_memory(tmp_path):
    """Memory a graph keeps for itself is taken from the rows on a small GPU (a row is 90 MB): all it may keep are its
    few static inputs. Warm-up passes on a stream of their own left about 20 MB a graph, 320 MB with 16 graphs."""
    from mesh_wrappers.passes import PassEngine

    _tiny_package(tmp_path)
    options = dict(device="cuda", rows=4, capacity=1536, short=1536)
    engine = PassEngine(tmp_path, graphs=False, **options)
    engine.generate(_conds(1), 10)  # the default stream's own work memory is there from now on
    before = torch.cuda.memory_allocated()
    with_graphs = PassEngine(tmp_path, graphs=True, **options)
    grown = torch.cuda.memory_allocated() - before
    cache = sum(t.numel() * t.element_size() for t in (with_graphs.K, with_graphs.V))
    assert with_graphs.describe()["graphs"] == 15  # 1, 2 and 4 rows over 512, 1024, 1152, 1280 and 1536 positions
    assert grown - cache < 8 * 2**20


def test_worker_serves_threads_in_order(tmp_path):
    """PassWorker (the server's thread): at most engine.rows sequences at a time, the others wait in arrival order;
    each gets the reference's tokens."""
    from mesh_wrappers.passes import PassEngine, PassWorker

    ref = _tiny_package(tmp_path)
    conds, limits = _conds(3, seed=6), [40, 120, 70]
    want = [ref.sample_tokens(c, seed=None, max_new_tokens=m).tokens for c, m in zip(conds, limits)]
    worker = PassWorker(PassEngine(tmp_path, device="cpu", rows=2, capacity=256, graphs=False))
    try:
        futures = [worker.submit(c, max_new_tokens=m) for c, m in zip(conds, limits)]
        assert worker.waiting() >= 1
        done = [f.result(timeout=120) for f in futures]
        assert [d.result.tokens for d in done] == want
        first_end = min(d.t_join + d.result.prefill_s + d.result.decode_s for d in done[:2])
        assert done[2].t_join >= first_end - 1e-3  # the third waited for a free row
        assert max(d.result.rows_max for d in done) == 2
    finally:
        worker.close()
    assert worker.running == 0


def test_worker_budget_and_close(tmp_path):
    from mesh_wrappers.passes import BudgetExceeded, PassEngine, PassWorker

    _tiny_package(tmp_path)
    c = _conds(1, seed=7)[0]
    worker = PassWorker(PassEngine(tmp_path, device="cpu", rows=1, capacity=256, graphs=False))
    late = worker.submit(c, budget_s=1e-6, max_new_tokens=120)
    with pytest.raises(BudgetExceeded) as e:
        late.result(timeout=120)
    assert e.value.finished.result.truncated
    running = worker.submit(c, max_new_tokens=120)
    queued = worker.submit(c, max_new_tokens=120)
    worker.close()
    for f in (running, queued):
        with pytest.raises(RuntimeError):
            f.result(timeout=30)


# ----------------------------------------------------------------------------- the edge server (PassesBackend)
TETRA = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 0, 0], [0, 1, 0], [0, 0, 1]],
                  [[0, 0, 0], [0, 0, 1], [1, 0, 0]], [[1, 0, 0], [0, 1, 0], [0, 0, 1]]], dtype=np.float32) - 0.3


def _sketch_png(side: int) -> bytes:
    import io

    from PIL import Image, ImageDraw

    img = Image.new("L", (224, 224), 255)
    ImageDraw.Draw(img).rectangle([112 - side, 112 - side, 112 + side, 112 + side], outline=0, width=3)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _fake_encode(calls=None):
    """The tiny package has no image encoder: one fixed embedding per sketch."""
    def encode(strokes):
        if calls is not None:
            calls.append(1)
        g = torch.Generator().manual_seed(int(strokes.sum()))
        return torch.randn(COND_LEN, HIDDEN, generator=g)
    return encode


def test_server_generates_meshinpainting_requests_together(tmp_path, monkeypatch):
    """edge.server --model meshinpainting --batch N: sketch requests are generated in the same passes (X-Batch-Max),
    /health says which engine and how many requests the client may keep open."""
    import threading
    import time

    from fastapi.testclient import TestClient

    from edge.reconstruction import PassesBackend
    from edge.server import create_app
    from mesh_wrappers import passes

    _tiny_package(tmp_path)
    step = passes.PassEngine.step

    def slow_step(self):  # a few ms per pass: the three requests surely overlap
        time.sleep(0.005)
        return step(self)

    monkeypatch.setattr(passes.PassEngine, "step", slow_step)
    monkeypatch.setattr(passes, "detokenize", lambda toks: (TETRA, False))  # random weights draw no mesh
    backend = PassesBackend(3, device="cpu", folder=tmp_path, encode=_fake_encode(), warm_up=False)
    try:
        with TestClient(create_app(backend, log_csv=None, verbose=False)) as client:
            health = client.get("/health").json()
            assert (health["engine"], health["rows"], health["max_batch"], health["input"], health["model"]) == (
                "passes", 3, 6, "sketch", "meshinpainting")  # three in a pass, twice as many asked for: they take turns
            assert health["sizes"] == [512, 1024, 1152, 1280, 1536, 2048]  # benchmarks/edge_model.py computes the passes with them
            pngs = [_sketch_png(s) for s in (40, 60, 80)]
            replies = [None] * 3

            def send(i):
                replies[i] = client.post(f"/reconstruct?format=sketch&object_id=o{i}", content=pngs[i])

            threads = [threading.Thread(target=send, args=(i,)) for i in range(3)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            assert [r.status_code for r in replies] == [200] * 3, [r.text for r in replies]
            assert max(int(r.headers["X-Batch-Max"]) for r in replies) >= 2
            rows = client.get("/requests").text.splitlines()
            assert len(rows) == 4 and "batch_max" in rows[0]
    finally:
        backend.close()


def test_same_sketch_is_encoded_once(tmp_path, monkeypatch):
    """The scene's sketches encoded in the background at start (prefetch) and a request for one of them: the image
    encoder runs once (its output is kept per sketch)."""
    from edge.reconstruction import PassesBackend, decode_sketch
    from mesh_wrappers import passes

    _tiny_package(tmp_path)
    monkeypatch.setattr(passes, "detokenize", lambda toks: (TETRA, False))
    calls = []
    backend = PassesBackend(2, device="cpu", folder=tmp_path, encode=_fake_encode(calls), warm_up=False)
    try:
        png = _sketch_png(50)
        backend.prefetch([png])
        rec = backend.reconstruct_sketch(decode_sketch(png))
        assert len(rec.mesh.faces) > 0 and rec.info["tokens"] > 0
        assert len(calls) == 1 and backend.state()["conditions"] == 1
    finally:
        backend.close()


def test_server_picks_the_pass_engine_only_with_batch(monkeypatch):
    """MeshInPainting without --batch keeps today's backend; with --batch the pass engine; MeshPad's --batch as
    before (MeshAnything V2's: tests/test_edge_races.py); the others refuse --batch, and so does MeshInPainting's ss_ctrl (the
    engine runs the spec_long package)."""
    from edge import server

    made = []

    class Stub:
        def __init__(self, *args, **kwargs):
            made.append(type(self).__name__)

    for name in ("ModelBackend", "PassesBackend", "BatchedSketchBackend"):
        monkeypatch.setattr(server, name, type(name, (Stub,), {}))
    for argv in (["--model", "meshinpainting"], ["--model", "mip", "--batch", "4"], ["--model", "meshpad", "--batch", "4"]):
        server.make_backend(server.parse_args(["--backend", "model", *argv]))
    assert made == ["ModelBackend", "PassesBackend", "BatchedSketchBackend"]
    for argv in (["--model", "fastmesh", "--batch", "4"], ["--model", "meshinpainting", "--variant", "ss_ctrl",
                                                             "--batch", "2"]):
        with pytest.raises(RuntimeError):
            server.make_backend(server.parse_args(["--backend", "model", *argv]))


def test_encoded_sketch_does_not_wait_for_the_encoder(tmp_path):
    """While the background encodes another of the scene's sketches (seconds on the CPU), a sketch already encoded is
    answered at once."""
    import threading

    from edge.reconstruction import PassesBackend, decode_sketch

    _tiny_package(tmp_path)
    first, second = decode_sketch(_sketch_png(30)), decode_sketch(_sketch_png(40))
    started, release, fake = threading.Event(), threading.Event(), _fake_encode()

    def encode(strokes):
        if strokes.sum() == second.sum():  # the second sketch keeps the encoder busy until released
            started.set()
            release.wait(30)
        return fake(strokes)

    backend = PassesBackend(1, device="cpu", folder=tmp_path, encode=encode, warm_up=False)
    try:
        backend.prefetch([_sketch_png(30), _sketch_png(40)])
        assert started.wait(10)
        answer = []
        t = threading.Thread(target=lambda: answer.append(backend.condition(first)))
        t.start()
        t.join(2)
        assert len(answer) == 1 and answer[0][1] == 0.0  # not behind the encoder
    finally:
        release.set()
        backend.close()


class _UnfairLock:
    """A lock that always goes to the background thread when it asks again at once: locks promise no order."""

    def __init__(self):
        import threading

        self._lock = threading.Lock()

    def __enter__(self):
        import threading
        import time

        if threading.current_thread().name == "scene-prefetch":
            self._lock.acquire()
            return self
        while True:  # the other threads wake late
            time.sleep(0.03)
            if self._lock.acquire(False):
                return self

    def __exit__(self, *exc):
        self._lock.release()


def test_requests_go_before_the_background_encoding(tmp_path, monkeypatch):
    """A request for a sketch not yet encoded is encoded right after the one in progress, not behind the rest of the
    scene, even with a lock that would let the background thread through first."""
    import threading
    import time

    from edge.reconstruction import PassesBackend, decode_sketch
    from mesh_wrappers import passes

    _tiny_package(tmp_path)
    monkeypatch.setattr(passes, "detokenize", lambda toks: (TETRA, False))
    order, busy, fake = [], threading.Event(), _fake_encode()

    def slow_encode(strokes):
        order.append(int(strokes.sum()))
        busy.set()
        time.sleep(0.1)
        return fake(strokes)

    other = decode_sketch(_sketch_png(60))
    backend = PassesBackend(2, device="cpu", folder=tmp_path, encode=slow_encode, warm_up=False)
    backend._encoder_lock = _UnfairLock()
    try:
        backend.prefetch([_sketch_png(s) for s in (30, 40, 50, 55)])
        assert busy.wait(10)  # the scene's first sketch is being encoded
        backend.reconstruct_sketch(other)
        assert order.index(int(other.sum())) == 1
    finally:
        backend.close()


# ----------------------------------------------------------------------------- tokens while they are generated
def test_worker_hands_out_tokens_as_they_come(tmp_path):
    """submit(on_tokens=...): after the join and after every pass, the new tokens of each sequence, in order, all of
    them; the first delivery well before the sequence ends."""
    import time

    from mesh_wrappers.passes import PassEngine, PassWorker

    _tiny_package(tmp_path)
    conds = _conds(3, seed=8)
    worker = PassWorker(PassEngine(tmp_path, device="cpu", rows=2, capacity=256, graphs=False))
    try:
        got, first = [[] for _ in conds], [None] * len(conds)

        def listener(i):
            def on_tokens(ids):
                if first[i] is None:
                    first[i] = time.perf_counter()
                got[i].append(ids)
            return on_tokens

        futures = [worker.submit(c, max_new_tokens=100, on_tokens=listener(i)) for i, c in enumerate(conds)]
        done = [f.result(timeout=120) for f in futures]
        for i, d in enumerate(done):
            assert [t for ids in got[i] for t in ids] == d.result.tokens
            assert max(len(ids) for ids in got[i]) <= 6  # the join's two choices, then one a pass
        i = max(range(len(done)), key=lambda i: len(got[i]))
        d = done[i]
        assert len(got[i]) >= 10 and first[i] < d.t_join + d.result.prefill_s + d.result.decode_s / 2
    finally:
        worker.close()


def test_listener_gone_frees_the_row(tmp_path):
    """on_tokens returning False (the client left): the sequence leaves the engine, its future says Cancelled, and
    the engine goes on serving the others."""
    from mesh_wrappers.passes import Cancelled, PassEngine, PassWorker

    ref = _tiny_package(tmp_path)
    c = _conds(1, seed=9)[0]
    worker = PassWorker(PassEngine(tmp_path, device="cpu", rows=1, capacity=256, graphs=False))
    try:
        calls = []
        gone = worker.submit(c, max_new_tokens=120, on_tokens=lambda ids: calls.append(ids) or len(calls) < 2)
        with pytest.raises(Cancelled):
            gone.result(timeout=120)
        assert len(calls) == 2
        want = ref.sample_tokens(c, seed=None, max_new_tokens=60).tokens
        assert worker.submit(c, max_new_tokens=60).result(timeout=120).result.tokens == want
    finally:
        worker.close()


def _glb_triangles(glb: bytes) -> np.ndarray:
    import io

    import trimesh

    loaded = trimesh.load(io.BytesIO(glb), file_type="glb", process=False)
    mesh = loaded.dump(concatenate=True) if isinstance(loaded, trimesh.Scene) else loaded
    return np.asarray(mesh.triangles)


def _keys(triangles) -> set:
    return {tuple(sorted(tuple(np.round(v, 3) + 0.0) for v in t)) for t in np.asarray(triangles).reshape(-1, 3, 3)}


def test_server_streams_tokens_then_the_same_mesh(tmp_path):
    """POST /reconstruct?format=sketch&stream=1: NDJSON lines with the new tokens, then "done" with the transform to the
    object's frame: the triangles of the streamed tokens are the .glb's of the same request without stream."""
    from fastapi.testclient import TestClient

    from edge.reconstruction import PassesBackend
    from edge.server import create_app

    _tiny_package(tmp_path)
    backend = PassesBackend(2, device="cpu", folder=tmp_path, encode=_fake_encode(), warm_up=False)
    try:
        with TestClient(create_app(backend, log_csv=None, verbose=False, share=False)) as client:
            assert client.get("/health").json()["stream"] is True
            png = _sketch_png(45)
            plain = client.post("/reconstruct?format=sketch&object_id=a", content=png)
            assert plain.status_code == 200, plain.text
            streamed = client.post("/reconstruct?format=sketch&object_id=a&stream=1", content=png)
            assert streamed.status_code == 200 and streamed.headers["content-type"].startswith("application/x-ndjson")
            lines = [json.loads(x) for x in streamed.text.splitlines()]
            ids = [t for x in lines if "t" in x for t in x["t"]]
            assert sum("t" in x for x in lines) >= 3 and "done" in lines[-1]
            done = lines[-1]["done"]
            decoder = od.StripDecoder()
            for t in ids:
                decoder.add(t)
            raw = np.asarray(decoder.triangles, np.float64).reshape(-1, 3, 3)[: done["raw_triangles"]]
            mine = (raw - np.asarray(done["centre"])) * done["scale"]
            glb = _glb_triangles(plain.content)
            assert len(glb) == done["triangles"] == int(plain.headers["X-Triangles"])
            assert _keys(glb) <= _keys(mine)
            assert done["tokens"] == len(ids) and done["first_triangle_ms"] > 0
            rows = client.get("/requests").text.splitlines()
            assert len(rows) == 3 and "first_triangle_ms" in rows[0]
    finally:
        backend.close()


def test_server_hands_out_the_encoders_output(tmp_path):
    """Phase 3, POST /condition: what the headset needs to go on without the edge, computed once per sketch; in fp16, as
    the conditions exported for the headset. A server that cannot says so in /health and answers 400."""
    from fastapi.testclient import TestClient

    from edge.reconstruction import MockBackend, PassesBackend, decode_sketch
    from edge.server import create_app

    _tiny_package(tmp_path)
    calls = []
    backend = PassesBackend(1, device="cpu", folder=tmp_path, encode=_fake_encode(calls), warm_up=False)
    try:
        with TestClient(create_app(backend, log_csv=None, verbose=False)) as client:
            health = client.get("/health").json()
            assert health["condition"] is True
            # which weights: a headset that kept all its encodings from an earlier run asks for none, and must see it here
            assert health["weights"] == od.weights_id(backend.manifest)
            png = _sketch_png(45)
            r = client.post("/condition?object_id=a", content=png)
            assert r.status_code == 200, r.text
            want = _fake_encode()(decode_sketch(png)).numpy().astype("<f2")
            got = np.frombuffer(r.content, "<f2").reshape(int(r.headers["X-Rows"]), int(r.headers["X-Hidden"]))
            assert np.array_equal(got, want)
            assert r.headers["X-Package"] == json.loads((tmp_path / od.MANIFEST).read_text(encoding="utf-8"))["id"]
            again = client.post("/condition", content=png)
            assert again.status_code == 200 and len(calls) == 1
            assert float(again.headers["X-Encoder-Ms"]) >= 0 and again.headers["X-Encoder-Ms"] == r.headers["X-Encoder-Ms"]
            assert client.post("/condition", content=b"not an image").status_code == 400
            assert len(client.get("/requests").text.splitlines()) == 1  # not a reconstruction: no row
    finally:
        backend.close()
    with TestClient(create_app(MockBackend(0.0), log_csv=None, verbose=False)) as client:
        health = client.get("/health").json()
        assert health["condition"] is False and health["weights"] == ""
        assert client.post("/condition", content=_sketch_png(45)).status_code == 400


def test_server_stream_failures(tmp_path):
    """The time budget running out in the middle ends the stream with an error line (status 504); a server without
    streaming says so in /health and answers stream=1 with HTTP 400."""
    from fastapi.testclient import TestClient

    from edge.reconstruction import MockBackend, PassesBackend
    from edge.server import create_app

    _tiny_package(tmp_path)
    backend = PassesBackend(1, device="cpu", time_budget_s=1e-6, folder=tmp_path, encode=_fake_encode(), warm_up=False)
    try:
        with TestClient(create_app(backend, log_csv=None, verbose=False)) as client:
            r = client.post("/reconstruct?format=sketch&object_id=a&stream=1", content=_sketch_png(45))
            last = json.loads(r.text.splitlines()[-1])
            assert r.status_code == 200 and last["status"] == 504 and "budget" in last["error"]
    finally:
        backend.close()
    with TestClient(create_app(MockBackend(0.0), log_csv=None, verbose=False)) as client:
        assert client.get("/health").json()["stream"] is False
        assert client.post("/reconstruct?format=sketch&object_id=a&stream=1", content=_sketch_png(45)).status_code == 400


def test_requests_arriving_together_join_one_per_pass(tmp_path, monkeypatch):
    """Joining costs a prefill (about 0.2 s on the GT 1030): with several requests waiting, each one joins and the
    others that joined get their next pass at once, so the first object (the one looked at) shows its first piece
    without waiting for the others' prefills. Tokens unchanged."""
    from mesh_wrappers.passes import PassEngine, PassWorker

    ref = _tiny_package(tmp_path)
    conds = _conds(3, seed=10)
    want = [ref.sample_tokens(c, seed=None, max_new_tokens=60).tokens for c in conds]
    calls, join, step = [], PassEngine.join, PassEngine.step
    monkeypatch.setattr(PassEngine, "join", lambda self, *a, **k: calls.append("join") or join(self, *a, **k))
    monkeypatch.setattr(PassEngine, "step", lambda self: calls.append("step") or step(self))
    worker = PassWorker(PassEngine(tmp_path, device="cpu", rows=3, capacity=256, graphs=False))
    try:
        with worker._cv:  # the three requests arrive before the thread looks at the queue
            futures = [worker.submit(c, max_new_tokens=60) for c in conds]
        assert [f.result(timeout=120).result.tokens for f in futures] == want
        assert calls[:5] == ["join", "step", "join", "step", "join"]
    finally:
        worker.close()


# ----------------------------------------------------------------------------- short rows, and sequences that outgrow them
SHORT = PREFIX + 40  # positions of a short row: about 35 tokens


def _spy_set_aside(monkeypatch):
    from mesh_wrappers.passes import PassEngine

    keys, real = [], PassEngine._set_aside
    monkeypatch.setattr(PassEngine, "_set_aside", lambda self, k: keys.append(self._rows[k].key) or real(self, k))
    return keys


def _until_no_room(engine):
    for _ in range(60):
        if not engine.room():
            return
        engine.step()
    raise AssertionError("nothing was set aside")


@pytest.mark.parametrize("short, long_rows", [(SHORT, 1), (PREFIX + 72, 2)])
def test_sequences_longer_than_a_short_row_match_reference(tmp_path, monkeypatch, short, long_rows):
    """On a small GPU the rows are short, so that more of them fit: a sequence that fills its row is set aside, and goes
    on in a long one when the others have finished. Every sequence still gets its own tokens, whatever its length."""
    from mesh_wrappers.passes import PassEngine

    ref = _tiny_package(tmp_path)
    aside = _spy_set_aside(monkeypatch)
    conds, limits = _conds(7, seed=19), [120, 20, 110, 25, 120, 60, 120]
    want = [ref.sample_tokens(c, seed=None, max_new_tokens=m) for c, m in zip(conds, limits)]
    engine = PassEngine(tmp_path, device="cpu", rows=8, capacity=256, graphs=False, short=short)
    assert (engine.rows, engine.capacity, engine.long_rows) == (8, short, long_rows)  # the same memory
    results, joined = {}, 0
    while len(results) < 7:
        while joined < 7 and engine.room():
            finished = engine.join(joined, conds[joined], limits[joined])
            if finished is not None:
                results[joined] = finished
            joined += 1
        results.update(engine.step())
    for i, w in enumerate(want):
        assert results[i].tokens == w.tokens and results[i].steps == w.steps and results[i].truncated == w.truncated
    longer = {i for i, w in enumerate(want) if PREFIX + len(w.tokens) > short}
    assert len(longer) >= 4 and set(aside) == longer and len(aside) == len(longer)  # each of them once
    assert engine.room() == 8 and engine.capacity == short and len(engine) == 0


def test_no_one_joins_while_a_long_sequence_waits(tmp_path):
    """A sequence set aside is not overtaken for ever by new ones: nobody joins until it has finished. It can still be
    dropped (time budget, a client that left) with what it made."""
    from mesh_wrappers.passes import PassEngine

    ref = _tiny_package(tmp_path)
    conds = _conds(2, seed=30)
    want = [ref.sample_tokens(c, seed=None, max_new_tokens=120).tokens for c in conds]
    assert min(len(w) for w in want) > 60
    engine = PassEngine(tmp_path, device="cpu", rows=8, capacity=256, graphs=False, short=SHORT)
    engine.join("a", conds[0], 120)
    for _ in range(3):
        engine.step()
    engine.join("b", conds[1], 120)  # three passes behind
    _until_no_room(engine)
    assert len(engine) == 2 and engine.keys() == ["b", "a"]  # a waits for a long row, b still in its short one
    dropped = engine.drop("a")
    assert dropped.truncated and dropped.tokens == want[0][: len(dropped.tokens)] and len(dropped.tokens) > 20
    assert engine.room() == 7
    done = {}
    while len(engine):
        done.update(engine.step())
    assert done["b"].tokens == want[1] and engine.room() == 8
    engine.join("c", conds[0], 120)
    _until_no_room(engine)
    engine.reset()  # after a failed pass, whatever the rows were
    assert len(engine) == 0 and engine.room() == 8
    assert engine.generate([conds[1]], 120)[0].tokens == want[1]


def test_worker_hands_out_the_tokens_of_long_sequences(tmp_path):
    """The thread goes on with the sequences set aside and with the requests that waited for them; the listeners get
    every token, in order."""
    from mesh_wrappers.passes import PassEngine, PassWorker

    ref = _tiny_package(tmp_path)
    conds, limits = _conds(5, seed=16), [120, 30, 120, 25, 100]
    want = [ref.sample_tokens(c, seed=None, max_new_tokens=m).tokens for c, m in zip(conds, limits)]
    got = [[] for _ in conds]
    worker = PassWorker(PassEngine(tmp_path, device="cpu", rows=8, capacity=256, graphs=False, short=SHORT))
    try:
        futures = [worker.submit(c, max_new_tokens=m, on_tokens=got[i].extend) for i, (c, m) in enumerate(zip(conds, limits))]
        assert [f.result(timeout=120).result.tokens for f in futures] == want == got
    finally:
        worker.close()


@pytest.mark.skipif(not torch.cuda.is_available(), reason="needs CUDA")
def test_long_rows_replayed_from_graphs(tmp_path):
    from mesh_wrappers.passes import PassEngine

    _tiny_package(tmp_path)
    conds = _conds(6, seed=17)
    eager = PassEngine(tmp_path, device="cuda", rows=8, capacity=256, graphs=False, short=256).generate(conds, 120)
    engine = PassEngine(tmp_path, device="cuda", rows=8, capacity=256, graphs=True, short=SHORT)
    assert max(PREFIX + 1 + len(r.tokens) for r in eager) > SHORT
    assert [r.tokens for r in engine.generate(conds, 120)] == [r.tokens for r in eager]


def test_row_positions_follow_the_gpu():
    """Short rows on a GPU under 4 GB only, and only if together they make a long one for who needs it."""
    from mesh_wrappers.passes import CAPACITY, SHORT_ROW, lay_out_rows

    per, gb = 46 * 2**10, 2**30
    assert lay_out_rows(free_bytes=940 * 2**20, total_bytes=2 * gb, rows=8, capacity=CAPACITY, bytes_per_position=per) == (8, SHORT_ROW)
    assert lay_out_rows(440 * 2**20, 2 * gb, 8, CAPACITY, per) == (4, SHORT_ROW)  # 3 of 2048 positions
    assert lay_out_rows(6 * gb, 8 * gb, 8, CAPACITY, per) == (8, CAPACITY)
    assert lay_out_rows(940 * 2**20, 2 * gb, 1, CAPACITY, per) == (1, CAPACITY)
    assert lay_out_rows(200 * 2**20, 2 * gb, 8, CAPACITY, per) == (1, CAPACITY)


def test_a_long_sequence_does_not_make_the_pass_half_again_as_long(tmp_path):
    """A pass covers the cache as far as the longest sequence in it, for every object it carries, by sizes. Many objects end a
    little beyond 1024 positions: the next size is 1152 then, not 1536. Short rows, on a small GPU, have the sizes they had: the
    whole row is hardly longer."""
    from mesh_wrappers.passes import SHORT_ROW, PassEngine

    _tiny_package(tmp_path)
    engine = PassEngine(tmp_path, device="cpu", rows=2, graphs=False)
    assert engine.describe()["sizes"] == [512, 1024, 1152, 1280, 1536, 2048]
    assert [engine._columns(top) for top in (511, 512, 1023, 1024, 1090, 1151, 1152, 1280)] == [512, 1024, 1024, 1152, 1152, 1152, 1280, 1536]
    engine = PassEngine(tmp_path, device="cpu", rows=2, graphs=False, short=SHORT_ROW)
    assert engine.describe()["sizes"] == [512, 1024, 1280]
    engine._lay_out(True)  # for those that fill their row
    assert engine.capacity_buckets == (1536, 2048)


def test_only_a_big_gpu_has_memory_to_spare():
    """For the sequences paused: none under 4 GB, where the rows themselves hardly fit."""
    from mesh_wrappers.passes import spare_memory

    assert spare_memory(free_bytes=500 * 2**20, total_bytes=2 * 2**30) == 0
    assert spare_memory(16 * 2**30, 24 * 2**30) == 4 * 2**30


# ----------------------------------------------------------------------------- the start of a sketch's sequence, kept
def _record_passes(monkeypatch):
    """The number of tokens fed by every forward pass, and the order of joins, prepared starts and group passes."""
    from mesh_wrappers.passes import PassEngine

    fed, calls = [], []
    run, join, step, prepare = PassEngine._run, PassEngine.join, PassEngine.step, PassEngine.prepare
    monkeypatch.setattr(PassEngine, "_run", lambda self, h, *a: fed.append(h.shape[1]) or run(self, h, *a))
    monkeypatch.setattr(PassEngine, "join", lambda self, *a, **k: calls.append("join") or join(self, *a, **k))
    monkeypatch.setattr(PassEngine, "step", lambda self: calls.append("step") or step(self))
    monkeypatch.setattr(PassEngine, "prepare", lambda self, *a: calls.append("prepare") or prepare(self, *a))
    return fed, calls


def test_kept_start_gives_the_same_tokens(tmp_path, monkeypatch):
    """What a sequence's prefill and first step leave depends on its sketch only: kept, a sketch joins without any
    forward pass, whatever the row and the group, and gets the same tokens."""
    from mesh_wrappers.passes import SLOTS, PassEngine

    ref = _tiny_package(tmp_path)
    conds, limits = _conds(3, seed=11), [40, 120, 70]
    want = [ref.sample_tokens(c, seed=None, max_new_tokens=m) for c, m in zip(conds, limits)]
    fed, _ = _record_passes(monkeypatch)
    engine = PassEngine(tmp_path, device="cpu", rows=2, capacity=256, graphs=False)
    for i, c in enumerate(conds):
        assert not engine.knows(i)
        engine.prepare(i, c)
    assert len(engine) == 0 and all(engine.knows(i) for i in range(3)) and engine.describe()["starts"] == 3
    fed.clear()
    pending, done, k = [0], {}, 0
    while len(done) < 3:
        pending += {3: [1], 7: [2]}.get(k, [])
        while pending and len(engine) < engine.rows:
            i = pending.pop(0)
            finished = engine.join(i, conds[i], limits[i], start=i)
            if finished is not None:
                done[i] = finished
        for key, result in engine.step():
            done[key] = result
        k += 1
    for i in range(3):
        assert done[i].tokens == want[i].tokens and done[i].steps == want[i].steps
    assert fed and max(fed) == SLOTS  # passes of the group only: no prefill, no first step
    # fewer tokens than the start already has: generated as if it were not kept
    few = ref.sample_tokens(conds[1], seed=None, max_new_tokens=3)
    assert engine.join("few", conds[1], 3, start=1).tokens == few.tokens


def test_kept_starts_are_limited(tmp_path):
    from mesh_wrappers.passes import PassEngine

    _tiny_package(tmp_path)
    conds = _conds(3, seed=12)
    engine = PassEngine(tmp_path, device="cpu", rows=1, capacity=256, graphs=False, starts=2)
    for i in (0, 1):
        engine.prepare(i, conds[i])
    engine.join("again", conds[0], 60, start=0)  # used now: the last one to go
    engine.drop("again")
    engine.prepare(2, conds[2])
    assert [engine.knows(i) for i in range(3)] == [True, False, True]


def test_worker_joins_the_known_sketches_together(tmp_path, monkeypatch):
    """Sketches whose start is kept cost nothing to join: those waiting join all before the next pass. Starts are
    prepared only when no request is waiting or running."""
    from mesh_wrappers.passes import PassEngine, PassWorker

    ref = _tiny_package(tmp_path)
    conds = _conds(4, seed=13)
    want = [ref.sample_tokens(c, seed=None, max_new_tokens=60).tokens for c in conds]
    _, calls = _record_passes(monkeypatch)
    worker = PassWorker(PassEngine(tmp_path, device="cpu", rows=4, capacity=256, graphs=False))
    try:
        with worker._cv:  # all of them arrive before the thread looks
            prepared = [worker.prepare(i, conds[i]) for i in range(3)]
            first = worker.submit(conds[3], max_new_tokens=60, start=3)
        assert first.result(timeout=120).result.tokens == want[3]
        assert "prepare" not in calls[: len(calls) - calls[::-1].index("step")]  # the request went before them
        for p in prepared:
            p.result(timeout=120)
        calls.clear()
        with worker._cv:
            futures = [worker.submit(c, max_new_tokens=60, start=i) for i, c in enumerate(conds)]
        assert [f.result(timeout=120).result.tokens for f in futures] == want
        assert calls[:5] == ["join"] * 4 + ["step"]
    finally:
        worker.close()


def test_server_prepares_the_scene_sketches(tmp_path, monkeypatch):
    """After the prefetch a request for one of the scene's sketches needs neither the encoder nor a prefill."""
    import time

    from edge.reconstruction import PassesBackend, decode_sketch
    from mesh_wrappers import passes

    _tiny_package(tmp_path)
    monkeypatch.setattr(passes, "detokenize", lambda toks: (TETRA, False))
    fed, _ = _record_passes(monkeypatch)
    backend = PassesBackend(2, device="cpu", folder=tmp_path, encode=_fake_encode(), warm_up=False)
    try:
        pngs = [_sketch_png(s) for s in (30, 50)]
        assert backend.state()["preparing"] == 0
        backend.prefetch(pngs + [b"not an image"])
        assert backend.state()["preparing"] > 0
        until = time.time() + 30
        while backend.state()["preparing"] and time.time() < until:
            time.sleep(0.01)
        assert backend.state()["preparing"] == 0 and backend.state()["conditions"] == 2  # the bad one left out
        fed.clear()
        rec = backend.reconstruct_sketch(decode_sketch(pngs[1]))
        assert rec.info["tokens"] > 0 and max(fed) == passes.SLOTS
    finally:
        backend.close()


def test_backend_tells_each_step_of_its_load(tmp_path):
    """What the edge's loading screen shows (edge.startup.StartupStatus): every step of the pass engine's load as a
    technical line, the decoder counted layer by layer (no CUDA graphs on the CPU)."""
    from edge.reconstruction import PassesBackend
    from mesh_wrappers import passes

    class Recorder:
        def __init__(self):
            self.steps = []  # [phase, text, done, total]

        def begin(self, phase, text="", total=None):
            self.steps.append([phase, text, 0 if total else None, total])

        def advance(self, done=None, text=None):
            if done is not None:
                self.steps[-1][2] = done
            if text is not None:
                self.steps[-1][1] = text

    _tiny_package(tmp_path)
    recorder = Recorder()
    backend = PassesBackend(2, device="cpu", folder=tmp_path, encode=_fake_encode(), warm_up=False, progress=recorder)
    try:
        assert [s[0] for s in recorder.steps] == ["package", "decoder", "speculator", "cache"]
        package, decoder, speculator, cache = recorder.steps
        assert package[1].startswith("package meshinpainting") and "2 safetensors" in package[1]  # no encoder here
        layers = backend.engine.layers
        assert decoder[2:] == [layers, layers] and f"{layers} layers · cpu fp32" in decoder[1]
        assert decoder[1].startswith("decoder.safetensors") and speculator[1].startswith("speculator.safetensors")
        assert cache[1].startswith(f"KV cache {backend.engine.rows} rows × ") and cache[1].endswith("fp32")
    finally:
        backend.close()
    assert passes.size_text(302162672) == "288 MB" and passes.size_text(1267392272) == "1.18 GB"


@pytest.mark.parametrize("rows,graphs", [(3, (1, 2, 3)), (8, (1, 2, 4, 8)), (12, (1, 2, 4, 8, 12)), (64, (1, 2, 4, 8, 16, 32, 64))])
def test_a_pass_costs_as_the_objects_it_carries(rows, graphs):
    """The objects in a pass are rounded up to the next CUDA graph: with room for 64 (many headsets on a large GPU) nine
    must not cost as sixty-four."""
    from mesh_wrappers.passes import BATCH_BUCKETS, _buckets
    assert _buckets(rows, BATCH_BUCKETS) == graphs
