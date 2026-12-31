"""Simulated headsets (benchmarks/headsets.py): the recorded visits they repeat, the app's rules, what is measured. The
server is the real one (edge.server) over HTTP, with a scripted model: no weights, no GPU."""
import asyncio
import csv
import dataclasses
import io
import itertools
import json
import random
import shutil
import time
import urllib.request
from pathlib import Path

import pytest

from benchmarks import headsets as hs
from live_edge import ScriptedModel, live, sketch_png

QUEST = Path(__file__).resolve().parents[1] / "benchmarks" / "results" / "quest"
SESSION = "20261213_153943_wifi"  # the Quest 2 of 13 December, GT 1030, --batch 8


# ----------------------------------------------------------------------------- recorded visits
def test_a_recorded_session_becomes_a_visit():
    tour = hs.read_tour(QUEST / SESSION)
    assert [k.object for k in tour.looks] == [
        "cylinder_01", "chair_01", "box_01", "microwave_01", "table_01", "roundtable_01", "bench_01", "laptop_01", "lamp_01",
        "monitor_01", "bookcase_01", "trashcan_01"]  # events.jsonl, in the order the app asked for them
    assert [round(k.at_s, 1) for k in tour.looks] == [0.0, 0.0, 3.4, 5.4, 5.5, 15.1, 20.3, 20.8, 21.2, 21.6, 21.7, 23.5]
    assert tour.session == SESSION and tour.gpu == "NVIDIA GeForce GT 1030" and tour.model == "meshinpainting"
    assert tour.network_s == pytest.approx(0.060, abs=0.002)
    assert tour.span_s == pytest.approx(23.5, abs=0.05)
    box = tour.looks[2]  # what the headset measured then (ondemand_events.csv), and the server (edge_requests.csv)
    assert box.first_s == pytest.approx(0.11, abs=0.02) and box.mesh_s == pytest.approx(0.99, abs=0.01)
    assert box.tokens == 43 and box.arrived_s - box.at_s == pytest.approx(0.03, abs=0.03)


@pytest.mark.parametrize("session, why", [
    ("20261203_162048_wifi", "one object at a time: most waited long before being asked for"),
    ("20261214_110459_wifi", "three objects only"),
    ("20261204_152416_device", "no Edge: the headset alone")])
def test_sessions_that_say_nothing_about_when_objects_were_seen_are_left_out(session, why):
    assert hs.read_tour(QUEST / session) is None, why


def test_a_session_among_simulated_headsets_is_not_a_visit_to_repeat(tmp_path):
    folder = tmp_path / SESSION
    shutil.copytree(QUEST / SESSION, folder)
    session = json.loads((folder / "session.json").read_text("utf-8"))
    (folder / "session.json").write_text(json.dumps({**session, "simulated": {"headsets": 3}}), "utf-8")
    assert hs.read_tour(folder) is None


def _tour(name="t", at=(0.0, 1.0, 2.0), gpu="A", network_s=0.0, objects=None):
    names = objects or [f"obj_{i}" for i in range(len(at))]
    return hs.Tour(name, gpu, "m", network_s, tuple(hs.Look(o, t) for o, t in zip(names, at)))


def test_the_visits_of_the_same_gpu_are_preferred_when_there_are_enough():
    a, b = [_tour(f"a{i}", gpu="A") for i in range(3)], [_tour(f"b{i}", gpu="B") for i in range(2)]
    assert hs.tours_for(a + b, "A") == a  # who looks around does it faster with a faster Edge
    assert hs.tours_for(a + b, "B") == a + b  # two are not enough
    assert hs.tours_for(a + b, "C") == a + b


# ----------------------------------------------------------------------------- from room to room
def test_a_headset_goes_from_room_to_room_and_is_already_in_one_at_the_start():
    tours = [_tour(f"t{i}") for i in range(4)]
    plan = list(itertools.islice(hs.rooms(1, tours, room_s=100, seed=0), 40))
    start, end, _ = plan[0]
    assert start < 0 < end
    assert all(b[0] == a[1] for a, b in zip(plan, plan[1:]))  # one room after the other
    stays = [end - start for start, end, _ in plan]
    assert min(stays) >= 50 and max(stays) <= 150 and 85 < sum(stays) / len(stays) < 115
    for i in range(0, 40, 4):  # every visit once before any comes again
        assert {t.session for _, _, t in plan[i:i + 4]} == {"t0", "t1", "t2", "t3"}


def test_each_headset_has_its_own_walk_always_the_same():
    tours = [_tour(f"t{i}") for i in range(4)]
    walk = lambda number, seed: list(itertools.islice(hs.rooms(number, tours, 100, seed), 6))  # noqa: E731
    assert walk(1, 0) == walk(1, 0)
    assert walk(1, 0) != walk(2, 0) and walk(1, 0) != walk(1, 1)


def test_headsets_that_come_in_together_start_at_zero():
    tours = [_tour()]
    assert [next(hs.rooms(n, tours, 100, 0, together=True))[0] for n in (1, 2, 3)] == [0.0, 0.0, 0.0]


def test_the_walks_are_those_of_the_measures_already_made():
    """Whoever is alone in every room walks as on 29 December, to the millisecond: the measures stay comparable."""
    folder = QUEST.parent / "visori_rtx3090_20261229" / "headsets"
    meta = json.loads((folder / "results.json").read_text("utf-8"))["meta"]
    tours = [hs.read_tour(QUEST / name) for name in meta["tours"]]
    with (folder / "requests.csv").open(encoding="utf-8", newline="") as f:
        measured = {(int(r["headset"]), int(r["room"]), r["object"]): float(r["seen_s"]) for r in csv.DictReader(f) if r["run"] == "60"}
    assert len(measured) > 1000
    for number in range(1, 61):
        for room, (start, _, tour) in enumerate(itertools.islice(hs.rooms(number, tours, meta["room_s"], meta["seed"]), 8), 1):
            for look in tour.looks:
                if (key := (number, room, look.object)) in measured:
                    assert measured.pop(key) == pytest.approx(start + look.at_s, abs=0.0011)
    assert not measured


def test_people_who_visit_the_rooms_together():
    tours = [_tour(f"t{i}", at=(0.0, 50.0 + 10 * i)) for i in range(4)]
    walk = lambda number: list(itertools.islice(hs.rooms(number, tours, 40, 0, per_room=3), 12))  # noqa: E731
    group, others = [walk(n) for n in (1, 2, 3)], [walk(n) for n in (4, 5, 6)]
    for visits in zip(*group):  # one room: they come and go together, each looks around in a way of their own
        assert len({(start, end) for start, end, _ in visits}) == 1
        assert len({tour.session for _, _, tour in visits}) == 3
        assert all(end - start >= tour.span_s for start, end, tour in visits)  # nobody is taken away before the end
    assert [v[:2] for v in others[0]] == [v[:2] for v in others[1]] != [v[:2] for v in group[0]]
    crowd = [next(hs.rooms(n, tours, 40, 0, per_room=6))[2].session for n in range(1, 7)]
    assert set(crowd) == {"t0", "t1", "t2", "t3"}  # more people than recorded visits: some look around in the same way


def test_nobody_leaves_before_having_seen_the_room():
    plan = itertools.islice(hs.rooms(1, [_tour(at=(0.0, 23.0))], room_s=10, seed=0), 5)
    assert all(end - start >= 23.0 for start, end, _ in plan)


# ----------------------------------------------------------------------------- the first piece
def test_the_first_piece_is_the_apps():
    """Same instant as StripDecoder, which decides what the app shows first; without importing torch."""
    from mesh_wrappers.ondevice import BOS, SEP, StripDecoder

    rng = random.Random(0)
    coords = lambda n: [rng.randrange(3, 131) for _ in range(n)]  # noqa: E731
    for tokens in (coords(30), [BOS] + coords(12), coords(9) + [SEP] + coords(9), coords(8)):
        decoder, piece = StripDecoder(), hs.FirstPiece()
        app = [i for i, t in enumerate(tokens) if decoder.add(t)][:1]
        assert [i for i, t in enumerate(tokens) if piece.add([t])] == app
    piece = hs.FirstPiece()
    assert [piece.add(coords(4)), piece.add(coords(4)), piece.add(coords(4)), piece.add(coords(4))] == [False, False, True, False]


# ----------------------------------------------------------------------------- a headset and the real server
def _connect(base, objects):
    return hs.connect(base, {o: sketch_png(n) for n, o in enumerate(objects)})


def _visit(model, tour):
    """One headset that repeats a visit, and the server's log of it."""
    async def go(base):
        async with _connect(base, [k.object for k in tour.looks]) as edge:
            return await hs.repeat(edge, tour)

    with live(model) as base:
        rows = asyncio.run(go(base))
        log = list(csv.DictReader(io.StringIO(urllib.request.urlopen(f"{base}/requests").read().decode("utf-8"))))
    return rows, log


def test_a_headset_asks_for_each_object_when_it_was_seen():
    rows, log = _visit(ScriptedModel(places=8, passes=4, pass_s=0.05), _tour(at=(0.0, 0.6, 1.4), network_s=0.1))
    assert [r["object_id"] for r in log] == ["obj_0", "obj_1", "obj_2"]
    arrived = [float(r["t_epoch"]) - float(log[0]["t_epoch"]) for r in log]
    assert arrived == pytest.approx([0.0, 0.6, 1.4], abs=0.25)
    assert {r["user_agent"] for r in log} == {"sim-headset/01"}
    assert [r["seen_s"] for r in rows] == [0.0, 0.6, 1.4]
    for r in rows:
        assert r["outcome"] == "done" and r["tokens"] == 20 and r["triangles"] == 12 and r["waited_s"] < 0.5
        # nine coordinates after two passes, the mesh after four, and the network's 0.1 s
        assert 0.19 < r["first_s"] < 1 and 0.29 < r["mesh_s"] < 1.5 and r["mesh_s"] - r["first_s"] > 0.05


def test_no_more_requests_open_than_the_server_says_and_the_wait_starts_at_the_view():
    model = ScriptedModel(places=2, passes=4, pass_s=0.1)
    rows, _ = _visit(model, _tour(at=(0.0, 0.0, 0.0)))
    assert model.most_open == 2
    assert [r["waited_s"] > 0.3 for r in rows] == [False, False, True]
    assert rows[2]["mesh_s"] > 0.75  # the others' 0.4 s and its own


def test_leaving_the_room_drops_the_meshes_that_are_missing():
    model = ScriptedModel(places=1, passes=30, pass_s=0.05)

    async def go(base):
        async with _connect(base, ["a", "b", "c"]) as edge:
            headset = hs.Headset(1, edge, hs.Clock())
            slow = _tour(at=(0.0, 0.0, 5.0), objects=["a", "b", "c"])
            await asyncio.wait_for(headset.run(iter([(0.0, 0.5, slow), (0.5, 0.9, _tour(at=(0.2,), objects=["a"]))])), 10)
            return headset.rows

    with live(model) as base:
        rows = asyncio.run(go(base))
    assert [(r["room"], r["object"], r["outcome"]) for r in rows] == [(1, "a", "left"), (1, "b", "left"), (2, "a", "left")]
    assert rows[0]["first_s"] is not None and rows[0]["mesh_s"] is None  # c would have been seen after the wearer had left
    assert model.dropped >= 1  # the server stopped making it


def test_how_long_a_mesh_stands_still_after_its_first_piece():
    """From piece to piece, as its wearer sees it: not the wait before the first one, nor the end of the whole mesh."""
    rows, _ = _visit(ScriptedModel(places=1, passes=5, pass_s=0.05, pause=(3, 0.6)), _tour(at=(0.0, 0.0)))
    assert [0.6 < r["still_s"] < 0.95 for r in rows] == [True, True] and rows[1]["first_s"] > 0.9


def test_a_mesh_left_while_it_stands_still():
    model = ScriptedModel(places=1, passes=5, pass_s=0.05, pause=(3, 3.0))

    async def go(base):
        async with _connect(base, ["a", "b"]) as edge:
            headset = hs.Headset(1, edge, hs.Clock())
            await headset.run(iter([(0.0, 1.0, _tour(at=(0.0, 0.0), objects=["a", "b"]))]))
            return headset.rows

    with live(model) as base:
        a, b = asyncio.run(go(base))
    assert a["outcome"] == b["outcome"] == "left" and 0.5 < a["still_s"] < 0.9
    assert b["first_s"] is None and b["still_s"] is None  # it never had a piece that could stand still


def test_a_server_error_is_asked_again_and_a_time_out_is_not(monkeypatch):
    monkeypatch.setattr(hs, "RETRY_S", 0.2)
    model = ScriptedModel(places=1, passes=2, pass_s=0.05, fail={0: 503, 1: 503, 2: 504})
    rows, _ = _visit(model, _tour(at=(0.0, 1.5)))
    assert model.requests == 4  # obj_0 three times, 0.2 and 0.4 s apart; obj_1 once
    by_object = {r["object"]: r for r in rows}
    assert by_object["obj_0"]["outcome"] == "failed" and by_object["obj_0"]["status"] == 504
    assert by_object["obj_1"]["outcome"] == "done" and by_object["obj_1"]["mesh_s"] < 1


def test_a_mesh_that_has_come_counts_even_if_its_wearer_leaves_at_that_moment(monkeypatch):
    """The connection is still being closed when the headset goes to another room, or the measure ends."""
    async def ask(self, row, network_s):
        row.update(outcome="done", first_s=0.1, mesh_s=0.1, still_s=0.0, grew_s=0.1)
        await asyncio.sleep(10)
        return False

    monkeypatch.setattr(hs.Headset, "_ask", ask)

    async def go(base):
        async with _connect(base, ["a"]) as edge:
            headset = hs.Headset(1, edge, hs.Clock())
            await headset.run([(0.0, 0.3, _tour(at=(0.0,), objects=["a"]))])
            return headset.rows

    with live(ScriptedModel()) as base:
        row, = asyncio.run(go(base))
    assert row["outcome"] == "done" and "left_s" not in row


def test_health_is_asked_only_with_no_request_open(monkeypatch):
    monkeypatch.setattr(hs, "HEALTH_EVERY_S", 0.1)
    model = ScriptedModel(places=1, passes=5, pass_s=0.1)
    _visit(model, _tour(at=(0.0, 1.2)))
    assert model.health_busy == 0 and model.health_idle >= 3


def test_a_server_that_sends_meshes_whole():
    from edge.reconstruction import MockBackend

    rows, _ = _visit(MockBackend(0.1), _tour(at=(0.0,)))
    assert rows[0]["outcome"] == "done" and rows[0]["triangles"] == 12
    assert rows[0]["first_s"] == rows[0]["mesh_s"] > 0.1


# ----------------------------------------------------------------------------- the measure
def test_only_the_objects_seen_in_the_window_are_measured_and_they_are_followed_to_the_end():
    model = ScriptedModel(places=2, passes=5, pass_s=0.04)  # 0.2 s each, two at a time

    async def go(base):
        async with _connect(base, ["a", "b", "c"]) as edge:
            tours = [_tour(at=(0.0, 0.1, 0.2), objects=["a", "b", "c"])]
            return await hs.measure(edge, 3, tours, room_s=1.0, seed=0, warm_s=0.5, window_s=1.5)

    with live(model) as base:
        result = asyncio.run(go(base))
    rows, measured = result["rows"], [r for r in result["rows"] if r["measured"]]
    assert result["headsets"] == 3 and {r["headset"] for r in rows} == {1, 2, 3}
    assert len(measured) >= 6 and all(0.5 <= r["seen_s"] < 2.0 for r in measured)
    assert all(r["measured"] for r in rows if 0.5 <= r["seen_s"] < 2.0) and any(r["seen_s"] < 0.5 for r in rows)
    assert {r["outcome"] for r in measured} <= {"done", "left"}
    assert result["window_s"] == 1.5 and 0 < result["generating"] <= 2 and result["waiting"] >= 0  # /health meanwhile
    assert 0 < result["client_cpu"] < 6  # share of a core: the headsets themselves must not be what is slow
    assert 0 < result["server_cpu"] < 6  # its own, as it says: whether the GPU or the program is what holds it back
    assert result["late_s"] < hs.LATE_S


def test_a_measure_says_when_its_own_headsets_are_late():
    """Too many for this PC: they ask late and read late, and the Edge would look slow for it."""
    async def busy():
        while True:
            time.sleep(0.15)  # as work that does not let the others go on
            await asyncio.sleep(0.05)

    async def go(base):
        async with _connect(base, ["a"]) as edge:
            work = asyncio.create_task(busy())
            try:
                return await hs.measure(edge, 1, [_tour(at=(0.0,), objects=["a"])], room_s=1.0, warm_s=0.2, window_s=1.5)
            finally:
                work.cancel()

    with live(ScriptedModel(places=2, passes=2, pass_s=0.02)) as base:
        assert asyncio.run(go(base))["late_s"] > hs.LATE_S


def _measure(model, count, objects="abc", times=1, **options):
    """``count`` headsets, so many measures one after the other with the same server."""
    tours = [_tour(f"t{i}", at=(0.0, 0.1, 0.2), objects=[objects[(i + j) % 3] for j in range(3)]) for i in range(3)]

    async def go(base):
        async with _connect(base, objects) as edge:
            return [await hs.measure(edge, count, tours, room_s=0.8, seed=0, warm_s=0.2, window_s=1.2, **options) for _ in range(times)]

    with live(model) as base:
        return [r["rows"] for r in asyncio.run(go(base))]


def test_people_in_the_same_room_have_one_mesh_made():
    model = ScriptedModel(places=8, passes=3, pass_s=0.03)
    rows, = _measure(model, 4, per_room=2)
    done = [r for r in rows if r["outcome"] == "done"]
    objects = lambda rows: len({((r["headset"] - 1) // 2, r["room"], r["object"]) for r in rows})  # noqa: E731
    assert objects(done) <= model.requests <= objects(rows) < 0.6 * len(rows)
    assert 0.4 < sum(r["shared"] for r in done) / len(done) < 0.6


def test_each_headset_has_connections_of_its_own(monkeypatch):
    """As a real one. In common, every request looked through all those left open: 240 headsets were over a second late."""
    made, make = [], hs.connections
    monkeypatch.setattr(hs, "connections", lambda: made.append(make()) or made[-1])
    _measure(ScriptedModel(places=8, passes=3, pass_s=0.03), 3)
    assert len(made) == 4 and all(c.is_closed for c in made)  # the measure has its own too


def test_a_room_is_another_one_for_whoever_is_not_there():
    """Every room of the simulation has the same drawings, and stands for one with objects of its own: also in the next measure."""
    model = ScriptedModel(places=8, passes=3, pass_s=0.03)
    rows = sum(_measure(model, 2, times=2), [])
    assert not any(r.get("shared") for r in rows) and sum(r["outcome"] == "done" for r in rows) <= model.requests <= len(rows)


def _row(first_s, mesh_s, outcome="done", measured=True):
    return {"first_s": first_s, "mesh_s": mesh_s, "outcome": outcome, "measured": measured}


def test_the_figures_of_a_measure():
    rows = [_row(0.1, 5.0)] * 7 + [_row(0.2, 12.0), _row(2.0, 8.0), _row(0.3, None, "left"), _row(9.0, 99.0, measured=False)]
    f = hs.figures(rows, window_s=30)
    assert (f["objects"], f["done"], f["left"], f["failed"]) == (10, 9, 1, 0)
    assert f["first_s"] == {"median": 0.1, "p95": 2.0}
    assert f["mesh_s"] == {"median": 5.0, "p95": None}  # more than 5% never came: there is no such wait
    assert f["in_time"] == {"first": 0.9, "10": 0.8, "20": 0.9, "30": 0.9}  # the first piece within 1 s; the whole mesh within so many
    assert f["per_minute"] == 18


def test_the_figures_say_how_long_the_meshes_stood_still():
    rows = [{**_row(0.1, 5.0), "still_s": s} for s in (0.1, 0.1, 3.0)] + [{**_row(None, None, "left"), "still_s": None}]
    assert hs.figures(rows, window_s=30)["still_s"] == {"median": 0.1, "p95": 3.0}  # of those that had begun to grow


def test_a_mesh_the_server_refused_never_came():
    f = hs.figures([_row(None, None, "failed"), _row(0.1, 5.0)], window_s=60)
    assert f["failed"] == 1 and f["in_time"]["10"] == 0.5 and f["mesh_s"] == {"median": 5.0, "p95": None}


def test_the_edge_holds_as_many_headsets_as_before_the_first_that_is_too_many():
    assert hs.holds([(1, 0.99), (2, 0.96), (3, 0.90), (4, 0.97)]) == 2  # a lucky 4 does not count
    assert hs.holds([(1, 0.50), (2, 0.99)]) == 0
    assert hs.holds([(4, 0.95), (2, 1.0)]) == 4


def test_a_limit_never_missed_is_not_the_most_the_edge_can_hold():
    assert [hs.at_least(n, tried=6) for n in (0, 2, 6)] == ["0", "2", "almeno 6"]
    assert hs.at_least(6, tried=6, said="at least") == "at least 6"


def test_a_repeated_visit_is_compared_with_the_recorded_one_object_by_object():
    looks = (hs.Look("a", 0.0, first_s=0.10, mesh_s=5.0, arrived_s=0.03, tokens=40),
             hs.Look("b", 2.0, first_s=0.20, mesh_s=9.0, arrived_s=2.05, tokens=300),
             hs.Look("c", 2.0, first_s=0.30, mesh_s=8.0, arrived_s=2.03, tokens=80))
    rows = [{"object": "a", "seen_s": 0.0, "arrived_s": 100.0, "first_s": 0.12, "mesh_s": 4.5, "tokens": 40, "outcome": "done"},
            {"object": "b", "seen_s": 2.0, "arrived_s": 102.1, "first_s": 0.18, "mesh_s": 9.5, "tokens": 300, "outcome": "done"},
            {"object": "c", "seen_s": 2.0, "arrived_s": 102.0, "first_s": 0.31, "mesh_s": 6.0, "tokens": 81, "outcome": "done"}]
    c = hs.compare(hs.Tour("s", "g", "m", 0.06, looks), rows)
    assert c["arrival_error_s"] == pytest.approx(0.08)  # b: 2.02 s after a recorded, 2.10 repeated
    assert c["same_tokens"] == 2
    assert c["first_s"] == (0.20, 0.18) and c["mesh_s"] == (8.0, 6.0)  # medians, recorded and repeated
    assert c["room_s"] == (11.0, 11.5)  # when the last mesh was there
    assert c["mesh_error_s"] == pytest.approx(0.5)  # per object, median of |difference|: 0.5, 0.5, 2.0


# ----------------------------------------------------------------------------- the commands
def _short_visits(monkeypatch, **kw):
    """Visits of half a second to three objects of the real scene, instead of the recorded ones."""
    names = ["box_01", "chair_01", "lamp_01"]
    looks = tuple(hs.Look(o, t, first_s=0.05, mesh_s=0.1, arrived_s=t, tokens=20) for o, t in zip(names, (0.0, 0.2, 0.5)))
    monkeypatch.setattr(hs, "recorded_tours", lambda: [
        hs.Tour("short", "Test GPU", "scripted", 0.0, looks, places=2), hs.Tour("other", "Test GPU", "meshpad", 0.0, looks, places=2),
        hs.Tour("five", "Test GPU", "scripted", 0.0, looks, places=5)])


def test_the_waits_as_the_headsets_grow(tmp_path, monkeypatch):
    _short_visits(monkeypatch)
    with live(ScriptedModel(places=2, passes=2, pass_s=0.02)) as base:
        assert hs.main(["--url", base, "--headsets", "1", "3", "--room-s", "1", "--warm-s", "0.2", "--window-s", "1.5",
                        "--out", str(tmp_path)]) == 0
    result = json.loads((tmp_path / "results.json").read_text("utf-8"))
    assert [r["headsets"] for r in result["runs"]] == [1, 3]
    assert result["runs"][1]["figures"]["objects"] > result["runs"][0]["figures"]["objects"] > 0
    assert result["meta"]["server"]["device_name"] == "Test GPU" and result["meta"]["tours"] == ["short", "other", "five"]
    assert result["holds"] == {"first": 3, "10": 3, "20": 3, "30": 3}  # 0.04 s each; what is asked of the Edge, one by one
    rows = list(csv.DictReader((tmp_path / "requests.csv").open(encoding="utf-8")))
    assert {r["run"] for r in rows} == {"1", "3"} and {r["object"] for r in rows} <= {"box_01", "chair_01", "lamp_01"}
    said = (tmp_path / "summary.md").read_text("utf-8").splitlines()
    assert "| Visori che l'Edge regge | **almeno 3** | **almeno 3** | **almeno 3** | **almeno 3** |" in said
    assert [line.split("|")[1].strip() for line in said if line.startswith(("| 1 ", "| 3 "))] == ["1", "3"]
    assert not any("in ritardo sui loro tempi" in line for line in said)
    runs = [{**r, "rows": [], "late_s": late} for r, late in zip(result["runs"], (0.004, 0.8))]
    hs.write_measure(tmp_path, result["meta"], runs)
    warned = [line for line in (tmp_path / "summary.md").read_text("utf-8").splitlines() if "in ritardo sui loro tempi" in line]
    assert len(warned) == 1 and "con 3 visori (0,8 s)" in warned[0] and "con 1" not in warned[0]
    hs.write_measure(tmp_path, result["meta"], [{k: v for k, v in r.items() if k != "late_s"} for r in runs])  # those made before


def test_the_waits_with_more_people_in_every_room(tmp_path, monkeypatch):
    _short_visits(monkeypatch)
    with live(ScriptedModel(places=4, passes=2, pass_s=0.02)) as base:
        assert hs.main(["--url", base, "--headsets", "2", "4", "--per-room", "2", "--room-s", "1", "--warm-s", "0.2", "--window-s", "1.5",
                        "--out", str(tmp_path)]) == 0
    result = json.loads((tmp_path / "results.json").read_text("utf-8"))
    assert result["meta"]["per_room"] == 2 and 0.3 < result["runs"][1]["figures"]["shared"] < 0.7
    rows = list(csv.DictReader((tmp_path / "requests.csv").open(encoding="utf-8")))
    assert {r["shared"] for r in rows if r["outcome"] == "done"} == {"True", "False"}
    said = (tmp_path / "summary.md").read_text("utf-8")
    assert "2 persone" in said and "| Già chieste da un altro |" in said and "una volta per tutte" in said
    alone = {**result["meta"], "server": {**result["meta"]["server"], "share": False}}
    hs.write_measure(tmp_path, alone, [{**r, "rows": []} for r in result["runs"]])
    said = (tmp_path / "summary.md").read_text("utf-8")
    assert "2 persone" in said and "una volta per tutte" not in said and "una mesh a testa" in said  # a server with --no-share


def test_a_simulated_headset_is_checked_against_the_recorded_sessions(tmp_path, monkeypatch):
    _short_visits(monkeypatch)
    with live(ScriptedModel(places=2, passes=4, pass_s=0.02)) as base:
        assert hs.main(["--url", base, "--check", "--out", str(tmp_path)]) == 0
    checks = json.loads((tmp_path / "check.json").read_text("utf-8"))["sessions"]
    assert [c["session"] for c in checks] == ["short"]  # the same model and as many objects at a time
    assert len(checks[0]["objects"]) == 3 and checks[0]["same_tokens"] == 3  # found in the server's log, compared
    assert "short" in (tmp_path / "check.md").read_text("utf-8")


def test_the_other_headsets_of_a_session_work_until_told_to_stop(tmp_path):
    """quest.py session --simulated N: a process of its own, stopped by closing its input (or with quest.py)."""
    import subprocess
    import sys
    import time

    with live(ScriptedModel(places=8, passes=6, pass_s=0.02)) as base:
        p = subprocess.Popen([sys.executable, "-m", "benchmarks.headsets", "--url", base, "--headsets", "2", "--until-stopped",
                              "--together", "--out", str(tmp_path)], cwd=hs.ROOT, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            log, deadline = tmp_path / "simulated.csv", time.time() + 30
            while time.time() < deadline and p.poll() is None and (not log.exists() or len(log.read_text("utf-8").splitlines()) < 4):
                time.sleep(0.1)
            assert p.poll() is None, p.stdout.read()
            p.stdin.close()
            assert p.wait(10) == 0
        finally:
            p.kill()
    rows = list(csv.DictReader(log.open(encoding="utf-8")))
    assert {r["headset"] for r in rows} == {"1", "2"} and rows[0]["outcome"] == "done"
    assert abs(float(rows[0]["seen_epoch"]) - time.time()) < 60 and float(rows[0]["mesh_s"]) > float(rows[0]["first_s"]) > 0


def test_the_network_is_not_counted_twice():
    """A server reached through a tunnel (the lab's PC): the recorded trip has the tunnel in it, and a simulated headset's
    requests go through it for real."""
    async def go(base):
        async with _connect(base, ["obj_0"]) as edge:
            assert 0 < edge.path_s < 0.1  # measured on connecting
            tour = _tour(at=(0.0,), network_s=0.6)
            return [(await hs.repeat(e, tour))[0]["first_s"] for e in (edge, dataclasses.replace(edge, path_s=0.6))]

    with live(ScriptedModel(places=1, passes=4, pass_s=0.05)) as base:
        near, far = asyncio.run(go(base))
    assert near > 0.65 and far < 0.4  # the pieces take 0.1 s
