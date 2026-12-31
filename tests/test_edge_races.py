"""The edge server with --model meshanything --batch N (edge.reconstruction.RacesBackend): the clouds of several requests in the
same decoder passes, each object in several samples. Behind HTTP as the headset uses it: MeshAnything V2's own wrapper (its
frame, its grid) over the tiny decoder of tests/test_row_decoder.py, whose rows write either what its random weights choose or
the sequences that the test has written."""
import base64
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
import torch

from mesh_wrappers import ondevice as od
from mesh_wrappers import row_decoder
from mesh_wrappers.meshanything_v2 import MeshAnythingV2Wrapper
from mesh_wrappers.pieces import strip_triangles, strips_of
from mesh_wrappers.row_decoder import Parts
from test_edge_prepare import glb_triangles, stream, until_prepared
from test_race_passes import Scripted
from test_row_decoder import CAPACITIES, COND, HIDDEN, reference, tiny_parts
from test_surface import board

pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from edge import reconstruction as rec  # noqa: E402
from edge import server  # noqa: E402

SAMPLES, LIMIT = 3, 60


def shape(k):
    """A board 1 long: the k-th by its thickness."""
    return board(size=(1.0, 0.05 + 0.01 * k, 0.4), seed=k)[0]


def written(seed, triangles, ends=True):
    """A sequence of so many triangles, a strip each: 10 tokens a triangle."""
    corners = np.random.default_rng(seed).integers(0, 128, (triangles, 3, 3))
    return [od.BOS, *strips_of(corners), *([od.EOS] if ends else [])]


class Tiny(MeshAnythingV2Wrapper):
    """MeshAnything V2 with an encoder of its own: what the decoder starts from depends on the board and on the sample, and
    says which they are."""

    native_points = 64

    def __init__(self, script):
        super().__init__(device="cpu", precision="fp32")
        self.script, self.encoded, self.attn_backend = script, [], "sdpa"

    def conditions(self, xyz, normals):
        self.encoded.append(threading.current_thread().name)
        clouds = xyz if xyz.ndim == 3 else xyz[None]
        k = round((float(np.abs(clouds[0][:, 1]).max()) / 0.9995 - 0.05) / 0.01)
        made = torch.randn(len(clouds), COND, HIDDEN, generator=torch.Generator().manual_seed(k))
        made[:, 0, 0] = torch.tensor([k + i / 100 for i in range(len(clouds))])
        return made

    def covers(self, sent):
        assert sent.shape[1] == 3 and np.abs(sent).max() == pytest.approx(0.9995, abs=1e-4)  # the client's points, normalised
        whole = [(tokens, cover) for samples in self.script.values() for tokens, cover in samples]
        # of a sequence still being written: its share of what it will cover
        return lambda ids: max((cover * len(ids) / len(t) for t, cover in whole if t[:len(ids)] == ids), default=len(ids) / LIMIT)


class Written(Scripted):
    """The tiny decoder, but a row writes the sequence that its condition says (ends: {condition: tokens})."""

    def _choose(self, row, token, n):
        return self.ends[self.who[row]][n - 1]


@pytest.fixture
def room(tmp_path, monkeypatch):
    """Backends of a script, {board: [(tokens, what they cover), ...]}; without it the random weights write."""
    made = []

    def make(script=None, positions=16 * 72, max_batch=3, **options):
        specs, meta = tiny_parts()
        if script:
            ends = {round(k + i / 100, 3): tokens for k, samples in script.items() for i, (tokens, _) in enumerate(samples)}
            monkeypatch.setattr(row_decoder, "RowDecoder", lambda *a, **kw: Written(*a, ends=ends, **kw))
        options = {"samples": SAMPLES, "max_new_tokens": LIMIT, "warm_up": False, "log": lambda *a: None, **options}
        made.append(rec.RacesBackend(max_batch, device="cpu", wrapper=Tiny(script or {}), parts=Parts(specs, meta),
                                     positions=positions, capacities=CAPACITIES, **options))
        return made[-1]

    yield make
    for backend in made:
        backend.close()


def serve(backend, **options):
    return TestClient(server.create_app(backend, log_csv=None, verbose=False, **options))


def same(a, b):
    """The same triangles, in any order: a triangle is known by its centre."""
    a, b = (np.asarray(t, np.float64).reshape(-1, 3, 3).mean(1) for t in (a, b))
    return len(a) == len(b) and np.linalg.norm(a[:, None] - b[None], axis=2).min(1).max() < 1e-3


def post(client, xyz):
    r = client.post("/reconstruct?format=xyz&object_id=a", content=rec.encode_points(xyz))
    assert r.status_code == 200, r.text
    return r


# --------------------------------------------------------------------------------------------------- the meshes
def test_requests_share_the_passes_and_get_the_meshes_they_get_alone(room, tmp_path):
    backend = room()
    alone = reference(tmp_path, *tiny_parts())
    with serve(backend, share=False) as client:
        health = client.get("/health").json()
        assert (health["input"], health["max_batch"], health["samples"], health["engine"]) == ("points", 3, SAMPLES, "rows")
        assert health["stream"] is True and health["points"] == "surface" and health["positions"] == 16 * 72
        one = [post(client, shape(k)) for k in range(3)]
        with ThreadPoolExecutor(3) as pool:
            together = list(pool.map(lambda k: post(client, shape(k)), range(3)))
        rows = [x.split(",") for x in client.get("/requests").text.splitlines()]
    for k, (a, b) in enumerate(zip(one, together)):
        assert a.content == b.content
        # random weights never end: at the limit the samples cover the same, and the first is taken
        cloud = rec.prepare_cloud(backend.wrapper, shape(k), None, 0, SAMPLES)
        cond = backend.wrapper.conditions(cloud.xyz, cloud.normals)[0]
        tokens = alone.sample_tokens(cond, seed=None, max_new_tokens=LIMIT).tokens
        assert len(glb_triangles(a.content)) == len(rec.triangles_to_mesh(strip_triangles(tokens)).faces) > 0
    most = [float(r[rows[0].index("batch_max")]) for r in rows[1:]]
    assert most[:3] == [1, 1, 1] and max(most[3:]) >= 2


RACES = {0: [(written(1, 3), 1.0), (written(2, 4), 1.0), (written(3, 8, ends=False), 0.4)],      # the first ends first
         1: [(written(4, 8, ends=False), 0.4), (written(5, 2), 0.5), (written(6, 4), 0.98)],     # the third is the first good one
         2: [(written(7, 3), 0.6), (written(8, 5), 0.97), (written(9, 8, ends=False), 0.4)]}     # the one shown had ended, badly


@pytest.mark.parametrize("k, winner", [(0, 0), (1, 2), (2, 1)])
def test_the_first_good_sample_is_the_mesh(room, k, winner):
    """Who follows sees the first sample's tokens; when another one wins, its mesh comes with the last line."""
    with serve(room(RACES)) as client:
        lines = stream(client, shape(k))
        glb = post(client, shape(k)).content
    start, done = lines[0]["start"], lines[-1]["done"]
    shown, best = RACES[k][0][0], RACES[k][winner][0]
    told = [t for x in lines if "t" in x for t in x["t"]]
    assert told == shown[:len(told)] and len(told) == min(len(shown), len(best))
    assert (done["tokens"], done["steps"], done["truncated"]) == (len(best), len(best) - 1, False)
    mine = (strip_triangles(best) - np.asarray(start["centre"])) * start["scale"]
    assert same(glb_triangles(glb), mine)
    if winner:
        assert done["raw_triangles"] == 0 and base64.b64decode(done["glb"]) == glb
    else:
        assert done["raw_triangles"] == len(mine) and "glb" not in done


def test_a_cloud_with_its_own_normals_is_one_sample(room):
    xyz, normals, _ = board(size=(1.0, 0.05, 0.4))
    made = room({0: [(written(1, 3), 0.2)]}).reconstruct(xyz, normals)  # whatever it covers: there is no other
    assert (made.info["samples"], made.info["normals_source"], made.info["tokens"]) == (1, "client", 32)
    assert len(made.mesh.faces) == 3 and not made.info["truncated"]


# --------------------------------------------------------------------------------------------------- the encoder
def test_the_scene_is_encoded_once_before_anyone_asks(room):
    backend = room(RACES)
    backend.prefetch([rec.encode_points(shape(k)) for k in (0, 1)])
    state = until_prepared(backend)
    assert (state["conditions"], state["preparing_total"], state["generating"], state["waiting"]) == (2, 2, 0, 0)
    assert "2 point clouds" in state["preparing_text"] and "3 x 64 surface points" in state["preparing_text"]
    assert backend.wrapper.encoded == ["scene-prefetch"] * 2
    assert backend.reconstruct(shape(1)).info["encoder_s"] == 0.0 and len(backend.wrapper.encoded) == 2
    backend.reconstruct(shape(2))                       # not of the scene: when it is asked for
    backend.reconstruct(shape(2))
    assert len(backend.wrapper.encoded) == 3


def test_encoding_at_every_request_when_it_is_what_one_measures(room):
    backend = room(RACES, keep=False)
    for _ in range(2):
        backend.reconstruct(shape(0))
    assert len(backend.wrapper.encoded) == 2 and backend.state()["conditions"] == 0


# --------------------------------------------------------------------------------------------------- who leaves, who is late
def test_a_client_that_leaves_frees_its_place(room):
    backend, heard = room(RACES, max_batch=1), []

    def leave(ids):
        heard.extend(ids)
        return len(heard) < 6

    with pytest.raises(rec.ReconstructionError) as e:
        backend.reconstruct(shape(0), on_tokens=leave)
    assert e.value.status_code == 499 and len(heard) == 6
    assert len(backend.reconstruct(shape(1)).mesh.faces) == 4 and backend.state()["generating"] == 0


def test_when_the_time_is_over_the_best_sample_is_the_answer(room, monkeypatch):
    """Not an error after 300 s of work: the mesh as it is."""
    endless = {0: [(written(i, 8, ends=False), cover) for i, cover in enumerate((0.3, 0.9, 0.5))]}
    backend = room(endless, time_budget_s=1.5)          # a little before its end: 0.5 s
    decoder, step = backend.engine.decoder, backend.engine.decoder.step
    monkeypatch.setattr(decoder, "step", lambda *a: (time.sleep(0.01), step(*a))[1])
    t0 = time.perf_counter()
    with serve(backend) as client:
        done = stream(client, shape(0))[-1]["done"]
    assert done["truncated"] and 11 <= done["tokens"] < LIMIT and time.perf_counter() - t0 < 1.5
    whole = strip_triangles(endless[0][1][0][:done["tokens"]])
    assert len(glb_triangles(base64.b64decode(done["glb"]))) == len(whole)


def test_sketches_are_not_its_input(room):
    with serve(room()) as client:
        assert client.post("/reconstruct?format=sketch&object_id=a", content=b"x").status_code == 400


# --------------------------------------------------------------------------------------------------- the memory
def test_as_many_objects_as_the_memory_has_rows(room):
    lines = []
    script = {k: [(written(10 * k + i, 2 + i), 0.96) for i in range(3)] for k in range(4)}
    backend = room(script, positions=72, max_batch=8, log=lines.append)  # 4 rows of 16 positions, 3 of 24, 1 of 40
    assert backend.max_batch == 4 and any("holds 4 objects" in x for x in lines)
    with serve(backend) as client, ThreadPoolExecutor(4) as pool:
        made = list(pool.map(lambda k: post(client, shape(k)).content, range(4)))
    place = rec.prepare_cloud(backend.wrapper, shape(0), None, 0, 3).normalizer
    for k, glb in enumerate(made):                      # fewer rows than samples: each has the mesh of one of its own
        mine = [place.invert(strip_triangles(t).reshape(-1, 3) * backend.wrapper.output_scale) for t, _ in script[k]]
        assert any(same(glb_triangles(glb), m) for m in mine)


# --------------------------------------------------------------------------------------------------- the command line
def test_the_option_chooses_the_backend(monkeypatch):
    made = []

    class Stub:
        def __init__(self, *args, **options):
            made.append((type(self).__name__, args, options))

    for name in ("ModelBackend", "PassesBackend", "BatchedSketchBackend", "RacesBackend"):
        monkeypatch.setattr(server, name, type(name, (Stub,), {}))
    parse = lambda *argv: server.parse_args(["--backend", "model", *argv])  # noqa: E731
    server.make_backend(parse("--model", "mav2", "--batch", "6", "--samples", "5", "--time-budget-s", "90", "--raw-points"))
    name, args, options = made.pop()
    assert name == "RacesBackend" and args[:3] == (6, "auto", 90)
    assert (options["samples"], options["raw_points"], options["keep"]) == (5, True, True)
    server.make_backend(parse("--model", "meshanything"))
    assert made.pop()[0] == "ModelBackend"              # one object at a time, in the authors' own loop
    for model in ("fastmesh", "treemeshgpt", "meshinpainting_pc"):
        with pytest.raises(RuntimeError, match="--batch"):
            server.make_backend(parse("--model", model, "--batch", "2"))
    assert not made
