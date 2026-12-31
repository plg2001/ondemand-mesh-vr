"""One mesh for everybody who asks for the same object (edge/sharing.py): the real server over HTTP, with a scripted model,
then with the tiny MeshInPainting package and its real decoder passes."""
import asyncio
import csv
import io
import json
import time

import httpx
import numpy as np
import pytest

from edge import server, sharing
from edge.reconstruction import Reconstruction, unit_box
from live_edge import ScriptedModel, live, sketch_png

BOX, CHAIR = sketch_png(1), sketch_png(2)


class Answer:
    """A streamed request, as its client sees it: the lines, and when each one came after the request."""

    def __init__(self):
        self.lines, self.at = [], []

    @property
    def ids(self) -> list[int]:
        return [t for line in self.lines for t in line.get("t", [])]

    @property
    def done(self) -> dict:
        return self.lines[-1]["done"]


async def ask(client, base, png=BOX, after=0.0, leave=None, **params) -> Answer:
    """leave: hangs up after so many lines."""
    await asyncio.sleep(after)
    answer, t0 = Answer(), time.perf_counter()
    async with client.stream("POST", f"{base}/reconstruct", content=png,
                             params={"format": "sketch", "object_id": "box_01", "stream": 1, **params}) as r:
        assert r.status_code == 200, await r.aread()
        async for text in r.aiter_lines():
            answer.lines.append(json.loads(text))
            answer.at.append(time.perf_counter() - t0)
            if len(answer.lines) == leave:
                break
    return answer


def play(model, scenario, **options):
    """scenario(client, base) with the live server; what it returns, the requests in the server's log and /health."""
    async def go(base):
        async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
            async with asyncio.timeout(20):  # a request that is never told the end is told every second to wait: httpx is content
                found = await scenario(client, base)
            await asyncio.sleep(0.1)  # who hung up is written in the log now
            log = list(csv.DictReader(io.StringIO((await client.get(f"{base}/requests")).text)))
            return found, log, (await client.get(f"{base}/health")).json()

    with live(model, **options) as base:
        return asyncio.run(go(base))


def together(*requests):
    """The same moment for all of them."""
    async def scenario(client, base):
        return await asyncio.gather(*(ask(client, base, **r) for r in requests))
    return scenario


# ----------------------------------------------------------------------------- who asks, and when
def test_two_headsets_that_ask_for_the_same_object_get_one_mesh():
    model = ScriptedModel(places=8, passes=6, pass_s=0.05)
    (a, b), log, health = play(model, together({}, {}))
    assert model.requests == 1
    assert a.ids == b.ids == [3 + i for i in range(6) for _ in range(5)]
    assert a.done["triangles"] == b.done["triangles"] == 12 and a.done["tokens"] == b.done["tokens"] == 30
    first, second = log if log[1]["made_for"] else reversed(log)
    assert first["made_for"] == "" and second["made_for"] == first["request_id"] != second["request_id"]
    assert [r["status"] for r in log] == ["ok", "ok"] and health["share"] is True


def test_who_asks_halfway_gets_the_pieces_made_so_far_at_once():
    model = ScriptedModel(places=8, passes=10, pass_s=0.1)
    (a, b), _, _ = play(model, together({}, {"after": 0.45}))
    assert model.requests == 1 and a.ids == b.ids
    assert len(b.lines[0]["t"]) in (15, 20, 25) and b.at[0] < 0.08  # four passes in a line, without waiting for the next
    assert all(len(line["t"]) == 5 for line in b.lines[1:-1])  # then pass by pass, as the other
    assert 0.4 < b.at[-1] < 0.75 < a.at[-1]


def test_who_asks_later_gets_it_whole_at_once():
    model = ScriptedModel(places=8, passes=5, pass_s=0.1)

    async def scenario(client, base):
        a = await ask(client, base)
        b = await ask(client, base)
        whole = await client.post(f"{base}/reconstruct?format=sketch&object_id=box_01", content=BOX)
        return a, b, whole

    (a, b, whole), log, _ = play(model, scenario)
    assert model.requests == 1
    assert [list(line) for line in b.lines] == [["t"], ["done"]] and b.ids == a.ids and b.at[-1] < 0.1
    assert whole.headers["content-type"] == "model/gltf-binary" and int(whole.headers["X-Triangles"]) == 12
    assert [r["made_for"] for r in log] == ["", log[0]["request_id"], log[0]["request_id"]]


def test_the_pieces_are_there_also_when_the_first_did_not_want_them():
    """A client that waits for the .glb, then one that follows the mesh while it grows."""
    model = ScriptedModel(places=8, passes=6, pass_s=0.1)

    async def scenario(client, base):
        whole = asyncio.create_task(client.post(f"{base}/reconstruct?format=sketch&object_id=box_01", content=BOX))
        b = await ask(client, base, after=0.25)
        return await whole, b

    (whole, b), _, _ = play(model, scenario)
    assert model.requests == 1 and whole.status_code == 200 and len(b.ids) == 30 and len(b.lines) > 3


# ----------------------------------------------------------------------------- who leaves
def test_the_mesh_goes_on_for_the_others_when_who_asked_first_leaves():
    model = ScriptedModel(places=8, passes=8, pass_s=0.1)
    (a, b), log, _ = play(model, together({"leave": 1}, {"after": 0.05}))
    assert model.requests == 1 and model.dropped == 0
    assert len(a.ids) == 5 and len(b.ids) == 40 and "done" in b.lines[-1]
    left, stayed = log
    assert left["status"] == "error 499" and "left after" in left["detail"] and left["made_for"] == ""
    assert stayed["status"] == "ok" and stayed["made_for"] == left["request_id"]


def test_when_everybody_has_left_the_model_stops_and_the_next_one_starts_again():
    model = ScriptedModel(places=8, passes=20, pass_s=0.05)

    async def scenario(client, base):
        await asyncio.gather(ask(client, base, leave=2), ask(client, base, leave=4))
        return await ask(client, base, after=0.3)

    c, log, _ = play(model, scenario)
    assert model.dropped == 1 and model.requests == 2 and len(c.ids) == 100
    assert [r["status"] for r in log] == ["error 499", "error 499", "ok"] and log[2]["made_for"] == ""


def test_one_that_is_still_stopping_leaves_the_new_one_its_place():
    """The model notices only at its next pass that nobody wants a mesh, and somebody may have asked for it again by then."""
    model = ScriptedModel(places=8, passes=3, pass_s=0.5)

    async def scenario(client, base):
        await ask(client, base, leave=1)  # noticed by the model half a second later
        return await asyncio.gather(ask(client, base, after=0.15), ask(client, base, after=0.9))

    (b, c), log, _ = play(model, scenario)
    assert model.dropped == 1 and model.requests == 2 and b.ids == c.ids and len(b.ids) == 15
    assert [r["status"] for r in log] == ["error 499", "ok", "ok"] and [bool(r["made_for"]) for r in log] == [False, False, True]


def test_an_error_is_everybodys_and_who_asks_again_has_it_made_again():
    model = ScriptedModel(places=8, passes=4, pass_s=0.05, fail={0: 503})

    async def scenario(client, base):
        both = await asyncio.gather(ask(client, base), ask(client, base))
        return *both, await ask(client, base)

    (a, b, c), log, _ = play(model, scenario)
    assert a.lines[-1]["status"] == b.lines[-1]["status"] == 503 and "done" in c.lines[-1]
    assert model.requests == 2 and [r["status"] for r in log] == ["error 503", "error 503", "ok"]


# ----------------------------------------------------------------------------- what is the same object
def test_it_is_the_drawing_that_counts_not_the_name():
    model = ScriptedModel(places=8, passes=3, pass_s=0.05)
    play(model, together({"object_id": "chair_01"}, {"object_id": "chair_02"}))
    assert model.requests == 1
    play(model, together({"png": BOX}, {"png": CHAIR}))
    assert model.requests == 3


@pytest.mark.parametrize("one, other, meshes", [
    ({"room": "1"}, {"room": "1"}, 1), ({"room": "1"}, {"room": "2"}, 2), ({}, {"room": "1"}, 2), ({}, {"seed": 1}, 2)])
def test_rooms_said_to_be_different_have_their_own_meshes(one, other, meshes):
    """benchmarks/headsets.py: all its rooms have the same twelve drawings, and stand for rooms with other objects."""
    model = ScriptedModel(places=8, passes=3, pass_s=0.05)
    play(model, together(one, other))
    assert model.requests == meshes


def test_without_sharing_every_request_has_its_own_mesh():
    model = ScriptedModel(places=8, passes=3, pass_s=0.05)
    _, log, health = play(model, together({}, {}), share=False)
    assert model.requests == 2 and [r["made_for"] for r in log] == ["", ""] and health["share"] is False


@pytest.mark.parametrize("options, shares", [([], True), (["--no-share"], False), (["--encode-on-request"], False)])
def test_the_options_that_measure_a_request_at_a_time_turn_it_off(options, shares):
    assert server.shares(server.parse_args(options)) is shares


def test_only_the_last_meshes_are_kept(monkeypatch):
    monkeypatch.setattr(sharing, "KEPT", 2)
    model = ScriptedModel(places=8, passes=1, pass_s=0.01)

    async def scenario(client, base):
        for number, made in ((1, 1), (2, 2), (1, 2), (3, 3), (1, 3), (2, 4)):  # 1 was asked for again, so 2 went first
            await ask(client, base, png=sketch_png(number))
            assert model.requests == made, number

    play(model, scenario)


# ----------------------------------------------------------------------------- what a request tells and costs
def test_the_first_line_says_whose_the_pieces_are():
    """MeshPad samples: a sequence that does not decode is made again from another seed. Who comes then gets the last start only."""
    class Sampled(ScriptedModel):
        def reconstruct_sketch(self, strokes, seed=0, on_tokens=None, on_start=None):
            self.requests += 1
            for seed in (4, 5):
                on_start({"seed": seed})
                for i in range(4):
                    time.sleep(0.05)
                    on_tokens([10 * seed + i])
            time.sleep(0.2)
            info = {"tokens": 4, "decode_steps": 4, "raw_triangles": 12, "centre": [0.0] * 3, "scale": 1.0}
            return Reconstruction(unit_box(), {"preprocess": 0.0, "inference": 1.0, "postprocess": 0.0}, info)

    model = Sampled(places=8)
    (a, b), _, _ = play(model, together({}, {"after": 0.33}))
    assert model.requests == 1
    assert [line["start"]["seed"] for line in a.lines if "start" in line] == [4, 5]
    assert b.lines[0] == {"start": {"seed": 5}} and b.ids == [50, 51, 52, 53]


def test_who_follows_holds_none_of_the_servers_threads(monkeypatch):
    monkeypatch.setattr(server, "REQUEST_THREADS", 2)
    model = ScriptedModel(places=8, passes=5, pass_s=0.1)
    answers, _, _ = play(model, together(*[{}] * 12, {"png": CHAIR, "after": 0.1}))
    assert model.requests == 2 and max(a.at[-1] for a in answers) < 0.9  # thirteen requests, two threads, half a second


def test_a_requests_times_are_its_own():
    """The log and the headers: how long this client waited, not how long the mesh took for whoever asked first; what the GPU did
    is counted once."""
    class Timed(ScriptedModel):
        def reconstruct_sketch(self, *args, **options):
            rec = super().reconstruct_sketch(*args, **options)
            rec.info.update(encoder_s=0.0, prefill_s=0.1, decode_s=0.5, paused_s=0.2, pauses=3)
            return rec

    model = Timed(places=8, passes=6, pass_s=0.1)

    async def scenario(client, base):
        a, b = await asyncio.gather(ask(client, base), ask(client, base, after=0.35))
        return a, b, await ask(client, base)

    (a, b, c), log, health = play(model, scenario)
    first, halfway, later = log
    assert float(first["server_ms"]) > 580 and 150 < float(halfway["server_ms"]) < 400 and float(later["server_ms"]) < 50
    assert (first["decode_ms"], first["prefill_ms"], first["paused_ms"], first["pauses"]) == ("500.0", "100.0", "200.0", "3")
    for r in (halfway, later):
        assert r["decode_ms"] == r["prefill_ms"] == r["encoder_ms"] == r["paused_ms"] == r["pauses"] == ""
        assert (r["tokens"], r["decode_steps"], r["triangles"]) == ("30", "6", "12")
    assert 150 < float(first["first_triangle_ms"]) and float(halfway["first_triangle_ms"]) == float(later["first_triangle_ms"]) == 0
    assert a.done["shared"] is False and b.done["shared"] is c.done["shared"] is True
    assert b.done["paused_ms"] == 0 and abs(b.done["server_ms"] - float(halfway["server_ms"])) < 1
    assert health["typical_s"] == pytest.approx(0.6, abs=0.1)  # how long a mesh takes, for the headset's estimates


def test_the_accuracy_is_measured_once_per_object(monkeypatch, tmp_path):
    seen = []

    def metrics(mesh, reference):
        seen.append(len(reference))
        time.sleep(0.2)
        return {"fscore@0.01": 0.5 + len(reference) / 100, "precision": 1.0, "recall": 1.0, "chamfer_l2": 0.0}

    monkeypatch.setattr(server, "quality_metrics", metrics)
    model = ScriptedModel(places=8, passes=3, pass_s=0.05)
    references = {"box_01": np.zeros((7, 3)), "box_02": np.zeros((8, 3))}
    answers, log, _ = play(model, together({}, {}, {"object_id": "box_02"}), references=references, save_meshes=tmp_path)
    assert model.requests == 1 and sorted(seen) == [7, 8]
    assert [a.done["fscore"] for a in answers] == [0.57, 0.57, 0.58]
    assert len({r["mesh_file"] for r in log}) == len(list(tmp_path.glob("*.glb"))) == 3  # each request has its own file


# ----------------------------------------------------------------------------- the real decoder
def test_the_tokens_are_the_ones_of_a_request_alone(tmp_path):
    """The tiny package: whoever asks at the start, halfway and at the end, or after another has left, gets the tokens that the
    engine makes for one request."""
    from edge.reconstruction import PassesBackend
    from test_passes import _fake_encode, _sketch_png, _tiny_package

    _tiny_package(tmp_path)
    png, other = _sketch_png(45), _sketch_png(60)

    async def scenario(client, base):
        alone = [await ask(client, base, png=p, room="alone") for p in (png, other)]
        first = asyncio.create_task(ask(client, base, png=png, leave=3))
        crowd = [asyncio.create_task(ask(client, base, png=p, after=0.01 * i)) for i in range(4) for p in (png, other)]
        answers = await asyncio.gather(*crowd)
        await first
        return alone, answers, [await ask(client, base, png=p) for p in (png, other)]

    backend = PassesBackend(2, device="cpu", folder=tmp_path, encode=_fake_encode(), warm_up=False)
    try:
        ((a, b), answers, late), log, _ = play(backend, scenario)
    finally:
        backend.close()
    assert len(a.ids) > 20 and a.ids != b.ids
    for i, answer in enumerate([*answers, *late]):
        want = (a, b)[i % 2]
        assert answer.ids == want.ids
        assert {k: answer.done[k] for k in ("tokens", "triangles", "raw_triangles", "centre", "scale")} == \
            {k: want.done[k] for k in ("tokens", "triangles", "raw_triangles", "centre", "scale")}
    assert sum(r["status"] == "ok" and not r["made_for"] for r in log) <= 4  # alone twice, then once for each sketch
