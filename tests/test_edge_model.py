"""The Edge's queue computed pass by pass (benchmarks/edge_model.py): by hand on small cases, and against the real server
with a scripted model."""
import asyncio
import csv
import json

import pytest

from benchmarks import edge_model as em
from benchmarks import headsets as hs
from live_edge import ScriptedModel, live, sketch_png


def _tour(*looks, network_s=0.0):
    return hs.Tour("t", "GPU", "m", network_s, tuple(hs.Look(o, at) for o, at in looks))


def _serve(*walks, pass_s, passes, rows=8, places=8, join_s=0.0, **options):
    """walks: one list of rooms (start, end, visit) per headset. The objects' waits: {object: (first piece, whole mesh)}."""
    edge = em.EdgeModel(pass_s, passes, rows, places, join_s, **options)
    return {r["object"]: r for r in em.serve(edge, {n: walk for n, walk in enumerate(walks, 1)})}


def _waits(row):
    return pytest.approx((row["first_s"], row["mesh_s"]), abs=1e-6)


def test_an_object_alone_takes_its_passes_and_the_network():
    """Half the network there, a piece after every pass, half back."""
    rows = _serve([(0, 9, _tour(("a", 0.0), network_s=0.2))], pass_s={1: 0.1}, passes={"a": 10})
    assert rows["a"]["outcome"] == "done" and (0.3, 1.2) == _waits(rows["a"])


def test_an_object_joins_the_others_at_the_end_of_a_pass_and_makes_theirs_longer():
    rows = _serve([(0, 9, _tour(("a", 0.0)))], [(0, 9, _tour(("b", 0.25)))], pass_s={1: 0.1, 2: 0.15}, passes={"a": 10, "b": 4})
    assert (0.2, 0.65) == _waits(rows["b"])  # joins at 0.3; four passes of two
    assert (0.1, 1.2) == _waits(rows["a"])  # three passes alone, four of two, three alone


def test_joining_takes_time_too():
    rows = _serve([(0, 9, _tour(("a", 0.0), ("b", 0.0)))], pass_s={2: 0.1}, passes={"a": 2, "b": 2}, join_s=0.01)
    assert (0.12, 0.22) == _waits(rows["a"]) and (0.12, 0.22) == _waits(rows["b"])


def test_a_pass_costs_as_the_next_size_measured():
    rows = _serve([(0, 9, _tour(("a", 0.0), ("b", 0.0), ("c", 0.0)))], pass_s={1: 0.1, 4: 0.2}, passes={"a": 2, "b": 2, "c": 2})
    assert all((0.2, 0.4) == _waits(r) for r in rows.values())


LONG = {"a": 1000, "b": 30}  # tokens: 400 passes of "a" are 2.5 positions each, after the 203 of its start


def test_one_long_sequence_makes_the_passes_longer_for_everybody():
    """A pass covers the cache up to the longest sequence in it, by sizes: 1024 positions for the first 328 passes of "a", then
    1536. "b", which would take a second on its own, joins it there."""
    rows = _serve([(0, 99, _tour(("a", 0.0), ("b", 40.0)))], pass_s={1: 0.1, 2: 0.1}, passes={"a": 400, "b": 10}, tokens=LONG,
                  stretch={1536: {1: 2.0, 2: 2.0}})
    assert (0.1, 328 * 0.1 + 72 * 0.2) == _waits(rows["a"])
    assert (0.2, 2.0) == _waits(rows["b"])
    before = _serve([(0, 99, _tour(("a", 0.0), ("b", 10.0)))], pass_s={1: 0.1, 2: 0.1}, passes={"a": 400, "b": 10}, tokens=LONG,
                    stretch={1536: {1: 2.0, 2: 2.0}})
    assert (0.1, 1.0) == _waits(before["b"])


def test_short_sequences_make_shorter_passes():
    """While all of them are within the first 512 positions; how much depends on the objects in the pass."""
    rows = _serve([(0, 99, _tour(("a", 0.0)))], pass_s={1: 0.1, 2: 0.1}, passes={"a": 400}, tokens=LONG,
                  stretch={512: {1: 0.5, 2: 0.25}, 1536: {1: 2.0, 2: 2.0}})
    assert (0.05, 123 * 0.05 + 205 * 0.1 + 72 * 0.2) == _waits(rows["a"])


def test_without_the_tokens_every_pass_is_as_timed():
    """The older measures: how far in the cache a sequence goes is not known."""
    rows = _serve([(0, 99, _tour(("a", 0.0)))], pass_s={1: 0.1}, passes={"a": 400}, stretch={1536: {1: 2.0}})
    assert (0.1, 40.0) == _waits(rows["a"])


def test_the_first_turn_is_as_long_as_the_last_full_pass_says():
    """As in the server: passes twice as long, half as many of them in a quarter of a second."""
    rows = _serve([(0, 99, _tour(("a", 0.0), ("b", 4.0)))], pass_s={1: 0.01}, passes={"a": 400, "b": 30}, tokens=LONG, rows=1, turns=True,
                  swap_s=(0, 0), stretch={1536: {1: 2.5}})
    assert rows["a"]["still_s"] == pytest.approx(10 * 0.01 + 0.025)  # "b" makes ten passes, not 25, before "a" goes on


def test_the_model_does_not_know_of_the_requests_that_find_no_thread():
    """The server has so many for the requests open at a time (edge.server.REQUEST_THREADS): with turns every object it knows of
    begins at once, one that found no thread waits for a whole mesh to end."""
    walks = [(0, 9, _tour(("a", 0.0), ("b", 0.0), ("c", 0.0)))]
    options = dict(pass_s={1: 0.01}, passes={"a": 30, "b": 60, "c": 30}, rows=1, turns=True, swap_s=(0, 0))
    assert max(r["first_s"] for r in _serve(walks, **options).values()) < 0.55  # two turns of a quarter of a second
    rows = _serve(walks, threads=2, **options)
    assert rows["a"]["first_s"] < 0.5 and rows["b"]["first_s"] < 0.5
    ended = min(rows["a"]["mesh_s"], rows["b"]["mesh_s"])
    assert rows["c"]["first_s"] == pytest.approx(ended + 0.01) and rows["c"]["outcome"] == "done"


def test_a_request_without_a_thread_is_dropped_when_its_wearer_leaves():
    rows = _serve([(0, 9, _tour(("a", 0.0)))], [(0, 0.5, _tour(("b", 0.1)))], [(0, 9, _tour(("c", 0.2)))], pass_s={1: 0.1},
                  passes={"a": 10, "b": 99, "c": 5}, rows=1, threads=1)
    assert rows["b"]["outcome"] == "left" and rows["b"]["first_s"] is None
    assert rows["c"]["mesh_s"] == pytest.approx(1.5 - 0.2)


def test_the_calculation_has_the_servers_threads():
    from edge.server import REQUEST_THREADS

    assert em.EdgeModel({1: 0.1}, {}, rows=1, places=1).threads == REQUEST_THREADS


def test_when_the_edge_is_full_the_others_wait_in_order():
    rows = _serve([(0, 9, _tour(("a", 0.0), ("b", 0.2), ("c", 0.1)))], pass_s={1: 0.1}, passes={"a": 5, "b": 1, "c": 2}, rows=1)
    assert (0.1, 0.5) == _waits(rows["a"]) and (0.5, 0.6) == _waits(rows["c"]) and (0.6, 0.6) == _waits(rows["b"])


def test_a_headset_opens_only_as_many_requests_as_it_may():
    rows = _serve([(0, 9, _tour(("a", 0.0), ("b", 0.0), network_s=0.2))], pass_s={1: 0.1}, passes={"a": 4, "b": 4}, places=1)
    assert (0.3, 0.6) == _waits(rows["a"])
    assert (0.9, 1.2) == _waits(rows["b"])  # asked for when the first is back, not when it was seen


def test_who_leaves_the_room_frees_its_place_and_never_gets_the_mesh():
    rows = _serve([(0, 1.0, _tour(("a", 0.0)))], [(0, 9, _tour(("b", 0.5)))], pass_s={1: 0.1}, passes={"a": 99, "b": 4}, rows=1)
    assert rows["a"]["outcome"] == "left" and rows["a"]["mesh_s"] is None and rows["a"]["first_s"] == pytest.approx(0.1)
    assert rows["b"]["outcome"] == "done" and rows["b"]["mesh_s"] == pytest.approx(0.9, abs=0.11)


def test_with_turns_a_new_object_goes_first_and_the_other_after_it():
    """One place. a: ten passes, then five of b, which came at 1 s; a goes on to its end, and b after it."""
    rows = _serve([(0, 9, _tour(("a", 0.0), ("b", 1.0)))], pass_s={1: 0.1}, passes={"a": 30, "b": 10}, rows=1, turns=True, swap_s=(0, 0))
    assert (0.1, 3.5) == _waits(rows["a"]) and (0.1, 3.0) == _waits(rows["b"])
    assert rows["a"]["still_s"] == pytest.approx(0.6) and rows["b"]["still_s"] == pytest.approx(2.1)  # piece to piece
    in_order = _serve([(0, 9, _tour(("a", 0.0), ("b", 1.0)))], pass_s={1: 0.1}, passes={"a": 30, "b": 10}, rows=1)
    assert (2.1, 3.0) == _waits(in_order["b"]) and in_order["b"]["still_s"] == pytest.approx(0.1)


def test_a_faster_gpu_shows_more_of_an_object_in_its_first_turn():
    """Passes of 10 ms: a quarter of a second is 25 of them, not 5."""
    rows = _serve([(0, 9, _tour(("a", 0.0), ("b", 1.0)))], pass_s={1: 0.01}, passes={"a": 200, "b": 100}, rows=1, turns=True, swap_s=(0, 0))
    assert rows["a"]["still_s"] == pytest.approx(0.26) and (0.01, 2.0) == _waits(rows["b"])


def test_a_pause_costs_the_time_to_move_what_the_object_has_so_far():
    """10 ms and 1 ms for every pass it has made, on the way out and on the way back."""
    rows = _serve([(0, 9, _tour(("a", 0.0), ("b", 1.0)))], pass_s={1: 0.1}, passes={"a": 30, "b": 10}, rows=1, turns=True,
                  swap_s=(0.01, 0.001))
    out_a, out_b = 0.01 + 10 * 0.001, 0.01 + 5 * 0.001
    assert (0.1 + out_a, 3.0 + 2 * out_a + 2 * out_b) == _waits(rows["b"])
    assert rows["a"]["mesh_s"] == pytest.approx(3.5 + 2 * out_a + out_b)
    assert em.growing(rows["a"]) == pytest.approx(2.9) and em.growing(rows["b"]) == pytest.approx(0.9)  # without the pauses


def test_with_turns_no_mesh_stands_still_for_long():
    """Two places, six long meshes: one place goes round the four that wait."""
    looks = _tour(*((o, 0.0) for o in "abcdef"))
    rows = _serve([(0, 99, looks)], pass_s={2: 0.05}, passes=dict.fromkeys("abcdef", 200), rows=2, turns=True, swap_s=(0, 0))
    assert max(r["still_s"] for r in rows.values()) < 3.0 + 5 * 5 * 0.05 + 0.1
    assert max(r["first_s"] for r in rows.values()) == pytest.approx(0.55)  # the last pair, after two first turns
    assert {r["outcome"] for r in rows.values()} == {"done"} and rows["a"]["mesh_s"] == pytest.approx(10.5, abs=0.6)


FULL = dict(pass_s={1: 0.1}, rows=1, turns=True, swap_s=(0.0, 0.0))
PACE = hs.Pace(start_s=0.5, token_s=0.0, pass_s=0.05)


def test_the_headset_finishes_an_object_that_waits_for_its_turn():
    """"b" has its first turn, five passes, from 1 to 1.5 s; "a" goes on. A second later the headset takes "b": half a second to
    go on, then 95 passes of its own. "a" is made as if "b" were not there."""
    walk = [(0, 99, _tour(("a", 0.0), ("b", 1.0)))]
    rows = _serve(walk, passes={"a": 100, "b": 100}, help=PACE, **FULL)
    assert (0.1, 6.75) == _waits(rows["b"]) and rows["b"]["by"] == "headset" and rows["b"]["still_s"] == pytest.approx(1.5)
    assert (0.1, 10.5) == _waits(rows["a"]) and not rows["a"].get("by")
    alone = _serve(walk, passes={"a": 100, "b": 100}, **FULL)
    assert (0.1, 19.0) == _waits(alone["b"])


def test_what_the_edge_had_made_is_read_first():
    rows = _serve([(0, 99, _tour(("a", 0.0), ("b", 1.0)))], passes={"a": 100, "b": 100}, tokens={"a": 200, "b": 200},
                  help=hs.Pace(0.5, 0.01, 0.05), **FULL)
    assert (0.1, 6.85) == _waits(rows["b"])  # ten tokens of the two hundred


def test_the_headset_stops_when_the_edge_goes_past_it():
    """"a" ends at 3 s and the Edge goes back to "b", faster than the headset."""
    rows = _serve([(0, 99, _tour(("a", 0.0), ("b", 1.0)))], passes={"a": 25, "b": 100}, help=hs.Pace(0.5, 0.0, 0.2), **FULL)
    assert (0.1, 11.5) == _waits(rows["b"]) and not rows["b"].get("by")


def test_one_at_a_time_and_the_last_asked_for_first():
    """When "b" is finished, at 5.25 s, "c" and "d" are both still."""
    rows = _serve([(0, 99, _tour(("a", 0.0), ("b", 1.0), ("c", 2.6), ("d", 3.2)))], passes=dict(a=500, b=50, c=50, d=50), help=PACE, **FULL)
    ended = [rows[o]["seen_s"] + rows[o]["mesh_s"] for o in "bdc"]
    assert ended == pytest.approx([5.25, 8.0, 10.75], abs=0.2)  # the calculation goes from pass to pass
    assert all(rows[o]["by"] == "headset" for o in "bcd") and (0.1, 51.5) == _waits(rows["a"])


def test_two_people_whose_headsets_finish_the_same_mesh():
    """The second asks for "b" when the first is making it: a second later its headset goes on from the pieces it was given."""
    rows = em.serve(em.EdgeModel({1: 0.1}, {"a": 100, "b": 100}, 1, 8, 0.0, turns=True, swap_s=(0.0, 0.0), help=PACE),
                    {1: [(0, 99, _tour(("a", 0.0), ("b", 1.0)))], 2: [(0, 99, _tour(("a", 0.0), ("b", 3.0)))]}, per_room=2)
    mine, others = ([r for r in rows if r["headset"] == n and r["object"] == "b"][0] for n in (1, 2))
    assert mine["by"] == "headset" and (0.1, 6.75) == _waits(mine)
    assert others["by"] == "headset" and (0.0, 6.25) == _waits(others)


def test_an_object_is_left_for_last_only_if_everybody_who_waits_makes_it():
    mine, others = ({"outcome": "waiting", "helps": h} for h in (True, False))
    job = em._Job("a", 5, [(mine, 0.0, 0.0), (others, 0.0, 0.0)])
    assert not job.helped
    others["outcome"] = "left"
    assert job.helped


def _together(*walks, pass_s, passes, **options):
    """Everybody in the same rooms: [(start, end, tour), ...] of each; their rows."""
    edge = em.EdgeModel(pass_s, passes, options.pop("rows", 8), options.pop("places", 8), join_s=0.0, **options)
    return em.serve(edge, dict(enumerate(walks, 1)), per_room=len(walks))


def test_two_people_who_look_at_the_same_object():
    """Ten passes of 0.1 s, once. Who comes at the start grows with the first one; who comes halfway finds the pieces made so far;
    who comes later finds it whole. The network takes 0.02 s each way."""
    seen = lambda at: [(0, 60, _tour(("a", at), network_s=0.04))]  # noqa: E731
    first, start, half, late = _together(seen(0.0), seen(0.05), seen(0.5), seen(3.0), pass_s={1: 0.1}, passes={"a": 10})
    assert [r["shared"] for r in (first, start, half, late)] == [False, True, True, True]
    assert _waits(first) == (0.14, 1.04)
    assert _waits(start) == (0.09, 0.99)  # the same pieces, 0.05 s after it asked
    assert _waits(half) == (0.04, 0.54)   # there and back, then with the others
    assert _waits(late) == (0.04, 0.04)
    assert half["still_s"] == pytest.approx(0.1) and late["still_s"] == 0


def test_who_comes_while_the_first_pass_is_made_sees_its_pieces_at_its_end():
    rows = _together([(0, 60, _tour(("a", 0.0)))], [(0, 60, _tour(("a", 0.05)))], pass_s={1: 1.0}, passes={"a": 1})
    assert _waits(rows[0]) == (1.0, 1.0) and _waits(rows[1]) == (0.95, 0.95)


def test_a_mesh_goes_on_for_who_stays_and_stops_when_nobody_does():
    a, b, c = _tour(("a", 0.0)), _tour(("a", 0.1)), _tour(("b", 0.0))
    first, second, other = _together([(0, 0.35, a)], [(0, 60, b)], [(0, 60, c)], pass_s={1: 0.1}, passes={"a": 10, "b": 10}, rows=1)
    assert first["outcome"] == "left" and _waits(second) == (0.0, 0.9)  # a piece was there when it came
    assert _waits(other) == (1.1, 2.0)
    first, second, other = _together([(0, 0.35, a)], [(0, 0.55, b)], [(0, 60, c)], pass_s={1: 0.1}, passes={"a": 10, "b": 10}, rows=1)
    assert first["outcome"] == second["outcome"] == "left"
    assert _waits(other) == (0.7, 1.6)  # as soon as the second has left


def test_who_asks_after_everybody_has_left_has_it_made_again():
    rows = _together([(0, 0.35, _tour(("a", 0.0)))], [(0, 60, _tour(("a", 1.0)))], pass_s={1: 0.1}, passes={"a": 10})
    assert _waits(rows[1]) == (0.1, 1.0) and rows[1]["shared"] is False


def test_who_waits_in_the_queue_with_another_takes_no_place_of_its_own():
    """Neither in the pass nor among the requests the model knows of: the third object starts as if they were two."""
    walks = [[(0, 60, _tour(("a", 0.0), ("b", 0.0)))], [(0, 60, _tour(("a", 0.0), ("b", 0.0)))], [(0, 60, _tour(("c", 0.0)))]]
    rows = _together(*walks, pass_s={1: 0.1}, passes=dict.fromkeys("abc", 10), rows=1, threads=3)
    assert sorted((r["object"], round(r["mesh_s"], 6)) for r in rows) == [("a", 1.0), ("a", 1.0), ("b", 2.0), ("b", 2.0), ("c", 3.0)]


def test_whoever_is_alone_is_served_as_before():
    """One person in a room, or rooms that nobody shares: a mesh for every request, the numbers of 29 December."""
    walks = {n: [(0.1 * n, 60, _tour(("a", 0.0), ("b", 0.2)))] for n in (1, 2, 3, 4)}
    edge = em.EdgeModel({1: 0.1, 2: 0.15}, {"a": 10, "b": 20}, rows=2, places=8, join_s=0.0, turns=True)
    alone = em.serve(edge, walks)
    assert not any(r["shared"] for r in alone) and len({(r["headset"], r["object"]) for r in alone}) == 8
    apart = [{**r, "headset": 2 * r["headset"] - 1} for r in alone]
    assert em.serve(edge, {2 * n - 1: walk for n, walk in walks.items()}, per_room=2) == apart


def test_a_server_that_does_not_share_makes_a_mesh_for_each():
    """--no-share: two people in a room are as much work as in two."""
    a, b = [(0, 60, _tour(("a", 0.0), ("b", 0.3)))], [(0, 60, _tour(("a", 0.1), ("b", 0.2)))]
    edge = em.EdgeModel({1: 0.1, 2: 0.15}, {"a": 10, "b": 20}, rows=2, places=8, join_s=0.0, turns=True, share=False)
    assert em.serve(edge, {1: a, 2: b}, per_room=2) == em.serve(edge, {1: a, 2: b}, per_room=1)
    assert em.serve(em.replace(edge, share=True), {1: a, 2: b}, per_room=2) != em.serve(edge, {1: a, 2: b}, per_room=1)


def test_the_real_server_with_two_people_in_a_room_and_the_calculation():
    tours = [_tour(("a", 0.0), ("b", 0.1), ("c", 0.2)), _tour(("c", 0.0), ("b", 0.15), ("a", 0.4))]
    options = dict(room_s=1.5, seed=3, warm_s=0.5, window_s=2.5, per_room=2)

    async def go(base):
        async with hs.connect(base, {o: sketch_png(n) for n, o in enumerate("abc")}) as edge:
            return await hs.measure(edge, 6, tours, **options)

    edge = em.EdgeModel({2: 0.05}, dict.fromkeys("abc", 5), rows=2, places=2, join_s=0.0)
    mine = em.compute(edge, 6, tours, **options)
    for _ in range(3):  # other programs on this PC may hold a pass back: then again
        with live(ScriptedModel(places=2, passes=5, pass_s=0.05)) as base:
            real = asyncio.run(go(base))
        found = em.against(real["rows"], mine["rows"])
        if found["error_s"] < 0.12:
            break
    assert found["objects"] >= 15 and found["same_outcome"] >= 0.8 * found["objects"] and found["error_s"] < 0.12
    shared = [hs.figures(run["rows"], 2.5)["shared"] for run in (real, mine)]
    assert shared == [pytest.approx(0.5, abs=0.12)] * 2


def test_a_shared_mesh_says_nothing_of_how_long_a_pass_is():
    mine = {"outcome": "done", "first_s": 0.0, "mesh_s": 10.0, "paused_s": 0.0}
    followed = {"outcome": "done", "first_s": 0.0, "mesh_s": 1.0, "paused_s": 0.0, "shared": True}  # it came near the end
    assert em.slowness(lambda times: [(mine, dict(mine, mesh_s=10 * times)), *[(followed, dict(followed, mesh_s=0.5))] * 5]) == 1.0


def test_who_leaves_stops_growing_when_it_leaves():
    rows = _serve([(0, 2.0, _tour(("a", 0.0), ("b", 0.0)))], pass_s={1: 0.1}, passes={"a": 99, "b": 99}, rows=1, turns=True, swap_s=(0, 0))
    assert rows["b"]["outcome"] == "left" and rows["b"]["still_s"] == pytest.approx(1.0)  # its first turn ended at 1 s


def test_the_real_server_taking_turns_and_the_calculation(tmp_path, monkeypatch):
    """The rule is the same in both (mesh_wrappers.turns): MeshInPainting's pass engine on a tiny model, with passes of 15 ms,
    behind the real server; its simulated headsets; and the calculation, object by object."""
    from mesh_wrappers import passes
    from mesh_wrappers.turns import Turns
    from test_passes import TETRA, _fake_encode, _sketch_png, _tiny_package
    from edge.reconstruction import PassesBackend

    _tiny_package(tmp_path)
    monkeypatch.setattr(passes, "detokenize", lambda toks: (TETRA, False))  # random weights draw no mesh
    real_pass = passes.PassEngine._pass

    def slow(self, *a):
        t = hs.time.perf_counter() + 0.015
        out = real_pass(self, *a)
        while hs.time.perf_counter() < t:
            pass
        return out

    monkeypatch.setattr(passes.PassEngine, "_pass", slow)
    sides = dict(zip("abcdefgh", (20, 25, 30, 45, 50, 55, 60, 95)))  # from 7 to 40 passes, 198 in all
    tours, options = [_tour(*((o, 0.05 * i) for i, o in enumerate(sides)))], dict(room_s=4.0, seed=3, warm_s=0.5, window_s=4.0)
    backend = PassesBackend(2, device="cpu", folder=tmp_path, encode=_fake_encode(), warm_up=False)
    backend.engine.turns = Turns(passes=3, still_s=0.3)

    monkeypatch.setattr(em, "Turns", lambda: Turns(passes=3, still_s=0.3))

    async def go(base):
        async with hs.connect(base, {o: _sketch_png(side) for o, side in sides.items()}) as edge:
            alone = await hs.repeat(edge, tours[0])  # every sketch's start is kept from now on
            steps = {r["object"]: r["steps"] - 1 for r in alone}
            for _ in range(3):  # other programs on this PC may make some passes much longer than the others: then again
                found = _against_the_calculation(steps, await hs.measure(edge, 2, tours, **options), tours, options)
                if found["objects"] >= 16 and found["same_outcome"] >= 0.9 * found["objects"] and found["error_s"] < 0.15:
                    return True
            return found

    try:
        with live(backend) as base:
            assert asyncio.run(go(base)) is True
    finally:
        backend.close()


def _against_the_calculation(steps, real, tours, options):
    edge = em.EdgeModel({2: 0.0155}, steps, rows=2, places=4, join_s=0.001, turns=True, swap_s=(0.0005, 0.0))
    rows = [dict(r, paused_s=(r.get("paused_ms") or 0) / 1e3) for r in real["rows"]]
    slow, computed = em.fit(edge, rows, 2, tours, **options)  # with this PC busy the passes take longer
    assert slow < 4
    assert max(r["still_s"] or 0 for r in real["rows"]) > 0.25  # some did wait for their turn
    return em.against(rows, computed["rows"])


def _session_log(folder, edge, walks, slower):
    """What a session with a real headset (the first walk) among simulated ones leaves of its server, whose passes took
    ``slower`` times as long as on their own: as the calculation says they went."""
    folder.mkdir()
    logs = {"edge_requests.csv": [], "simulated_requests.csv": []}
    for r in sorted(em.serve(edge.slower(slower), dict(enumerate(walks))), key=lambda r: r["object"]):
        done = r["outcome"] == "done"
        ended = r["mesh_s"] + 0.1 if done else walks[r["headset"]][0][1] - r["seen_s"]  # 0.1: its accuracy, before it is sent
        logs["simulated_requests.csv" if r["headset"] else "edge_requests.csv"].append({
            "object_id": r["object"], "status": "ok" if done else "error 499", "t_epoch": 1e9 + r["seen_s"], "server_ms": 1e3 * ended,
            "quality_ms": 100 if done else "", "paused_ms": 1e3 * r["paused_s"] if done else "",
            "first_triangle_ms": "" if r["first_s"] is None else 1e3 * r["first_s"],
            "decode_steps": edge.passes[r["object"]] + 1 if done else ""})
    for name, rows in logs.items():
        with (folder / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    server = {"device_name": "Test GPU", "rows": edge.rows, "turns": edge.turns}
    (folder / "session.json").write_text(json.dumps({"server": server, "simulated": {"headsets": len(walks) - 1}}), "utf-8")
    return folder


WALKS = [[(0.2, 60, _tour(("a", 0.0), ("b", 0.3), ("c", 1.0)))], [(0.0, 60, _tour(("d", 0.0), ("e", 0.1)))], [(2.0, 2.9, _tour(("f", 0.0)))]]
SIX = {"a": 40, "b": 20, "c": 10, "d": 30, "e": 60, "f": 90}


def test_the_waits_of_a_real_headset_among_simulated_ones_found_again(tmp_path):
    """From the server's log of a session: the same requests at the same instants, the simulated headsets' too, one of which
    ended with its mesh half made; and how much longer the passes took."""
    edge = em.EdgeModel({1: 0.05, 2: 0.08}, SIX, rows=2, places=4, turns=True, swap_s=(0.001, 0.0))
    folder = _session_log(tmp_path / "20261228_100000_wifi", edge, WALKS, slower=1.25)
    found = em.beside(edge, folder)
    assert found["session"] == "20261228_100000_wifi" and found["turns"] and found["requests"] == 6
    assert found["slower"] == pytest.approx(1.25, rel=0.02) and found["error_s"] < 0.05
    assert found["real"]["objects"] == found["model"]["objects"] == 3  # a, b and c: the others are not its waits
    assert found["real"]["mesh_s"]["median"] == pytest.approx(found["model"]["mesh_s"]["median"], abs=0.1)
    in_order = found["other"]  # the same requests again, had the objects not taken turns
    assert in_order["first_s"]["p95"] > 5 * found["model"]["first_s"]["p95"]


def test_the_visit_of_a_real_headset_at_other_moments_of_its_session(tmp_path):
    """It came when the Edge had nobody else: among the same requests of the others, ten seconds earlier, it would have waited more."""
    edge = em.EdgeModel({1: 0.05, 2: 0.08}, SIX, rows=2, places=4, turns=True, swap_s=(0.001, 0.0))
    walks = [[(20.0, 60, _tour(("a", 0.0), ("b", 0.3)))], [(0.0, 60, _tour(("d", 0.0), ("e", 0.1)))], [(0.5, 60, _tour(("f", 0.0)))],
             [(40.0, 60, _tour(("c", 0.0)))]]
    folder = _session_log(tmp_path / "20261230_100000_wifi", edge, walks, slower=1.0)
    found = em.beside(edge, folder, others=20)
    alone, moved = found["model"]["mesh_s"]["p95"], found["elsewhere"]
    assert moved["moments"] == 20 and moved["objects"] == 20 * 2 and moved["done"] == 40
    assert moved["mesh_s"]["median"] < alone + 0.1  # most moments are as quiet
    assert moved["slowest_s"] > 1.5 * alone  # not the first ones, with d, e and f on the way
    assert "elsewhere" not in em.beside(edge, folder)


def test_sessions_with_a_real_headset_from_the_command_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(em, "PASS_TIMES", {"Test GPU": _write_passes(tmp_path / "gpu", B1=50.0, B2=80.0)})
    out = tmp_path / "measure"
    out.mkdir()
    meta = {"server": {"device_name": "Test GPU", "rows": 2, "max_batch": 4, "turns": True}, "tours": [], "room_s": 60}
    (out / "results.json").write_text(json.dumps({"meta": meta}), "utf-8")
    (out / "requests.csv").write_text("run,object,steps,server_ms,queue_ms,measured,first_s,mesh_s,still_s\n" +
                                      "".join(f"1,{o},{n + 1},1,1,1,1,1,1\n" for o, n in SIX.items()), "utf-8")
    edge = em.EdgeModel({1: 0.05, 2: 0.08}, SIX, rows=2, places=4)
    one = _session_log(tmp_path / "20261228_100000_wifi", edge, WALKS, slower=1.0)
    two = _session_log(tmp_path / "20261228_110000_wifi", em.replace(edge, turns=True), WALKS, slower=1.0)
    assert em.main([str(out), "--sessions", str(one), str(two), "--others", "5"]) == 0
    result, said = json.loads((out / "sessions.json").read_text("utf-8")), (out / "sessions.md").read_text("utf-8")
    assert [(s["session"], s["turns"]) for s in result["sessions"]] == [(one.name, False), (two.name, True)]
    assert f"| {one.name}, in ordine: server vero |" in said and "| calcolato |" in said and "| calcolato, a turno |" in said
    assert f"| {two.name}, a turno: server vero |" in said and "| calcolato, in ordine |" in said
    assert said.count("| calcolato, in altri 5 momenti della sessione | 15 |") == 2  # 3 objects each time
    assert not (out / "model.json").exists()  # the hours of visits are not computed again for it
    assert "3 objects" in capsys.readouterr().out


def test_the_same_headsets_as_the_real_measure_with_nearly_the_same_waits():
    """Same plan, a real server with a scripted model and the calculation: object by object."""
    tours, options = [_tour(("a", 0.0), ("b", 0.1), ("c", 0.2))], dict(room_s=1.5, seed=3, warm_s=0.5, window_s=2.5)

    async def go(base):
        async with hs.connect(base, {o: sketch_png(n) for n, o in enumerate("abc")}) as edge:
            return await hs.measure(edge, 3, tours, **options)

    with live(ScriptedModel(places=2, passes=5, pass_s=0.05)) as base:
        real = asyncio.run(go(base))
    mine = em.compute(em.EdgeModel({2: 0.05}, dict.fromkeys("abc", 5), rows=2, places=2, join_s=0.0), 3, tours, **options)
    waits = [{(r["headset"], r["room"], r["object"]): r["mesh_s"] for r in run["rows"] if r["measured"]} for run in (real, mine)]
    assert waits[0].keys() == waits[1].keys() and len(waits[0]) >= 12
    both = [(a, waits[1][key]) for key, a in waits[0].items() if a is not None and waits[1][key] is not None]
    assert len(both) >= 0.8 * len(waits[0])
    assert sorted(abs(a - b) for a, b in both)[len(both) // 2] < 0.12  # the median; the server has a pass of 0.05 s


def test_how_much_slower_the_passes_were_during_a_measure():
    """Other programs use the same GPU: the comparison finds by how much, from the time each object took once it had joined."""
    tours = [_tour(*((f"o{i}", 0.4 * i) for i in range(6)), network_s=0.06)]
    edge = em.EdgeModel({1: 0.03, 2: 0.035, 4: 0.044, 8: 0.057}, {f"o{i}": 20 + 30 * i for i in range(6)}, rows=8, places=8)
    options = dict(room_s=12.0, seed=2, warm_s=5.0, window_s=60.0)
    real = em.compute(edge.slower(1.3), 3, tours, **options)["rows"]
    slow, run = em.fit(edge, real, 3, tours, **options)
    assert slow == pytest.approx(1.3, abs=0.02)
    assert em.against(real, run["rows"])["error_s"] < 0.05 < em.against(real, em.compute(edge, 3, tours, **options)["rows"])["error_s"]


def test_a_wait_for_the_server_is_not_taken_for_slow_passes():
    """A request that waits for one of the server's threads: the model does not know of it, and no log says so."""
    waited = {"outcome": "done", "first_s": 20.0, "mesh_s": 32.0, "paused_s": 1.0}
    computed = {"outcome": "done", "first_s": 0.5, "paused_s": 0.0}
    assert em.slowness(lambda times: [(waited, dict(computed, mesh_s=0.5 + 10 * times))]) == pytest.approx(1.1)


def test_an_edge_so_full_that_no_mesh_ever_comes():
    """Nothing to compare the times of: the measure is still told, without a median that does not exist."""
    tours, edge = [_tour(("a", 0.0), ("b", 1.0))], em.EdgeModel({1: 0.1}, {"a": 500, "b": 500}, rows=1, places=8)
    options = dict(room_s=20.0, seed=0, warm_s=5.0, window_s=100.0)
    real = em.compute(edge, 2, tours, **options)["rows"]
    assert {r["outcome"] for r in real if r["measured"]} == {"left"}
    found = em.compared(edge, 2, real, tours, **options)
    assert found["slower"] == 1.0 and found["error_s"] is None and found["same_outcome"] == found["objects"] > 0
    assert em.told(found).startswith("  2 headsets: mesh never measured, never computed (medians); ")


def test_the_time_of_a_pass_comes_from_the_measures_of_the_decoder(tmp_path):
    """paper/scripts/step_timing.py's file: the CUDA graphs, which the server uses, for the sizes it captures."""
    (tmp_path / "exp2b.json").write_text(
        '[{"label": "eager fp32 fused C1024 B1", "batch": 1, "wall_ms": 40.0}, {"label": "graph fp32 fused C1024 B1", "batch": 1, '
        '"wall_ms": 30.0}, {"label": "graph fp32 fused C1024 B6", "batch": 6, "wall_ms": 48.0}, {"label": "graph fp32 fused C1024 B8", '
        '"batch": 8, "wall_ms": 57.0}]', "utf-8")
    assert em.pass_times(tmp_path / "exp2b.json", rows=8) == {1: 0.03, 8: 0.057}  # no graph for 6: a pass with 6 takes 8's
    assert em.pass_times(tmp_path / "exp2b.json", rows=6) == {1: 0.03, 6: 0.048}  # unless 6 is all the Edge has room for
    assert em.stretches(tmp_path / "exp2b.json", rows=8) == {}  # one size of the cache only


def test_a_size_of_the_pass_that_nobody_timed_is_between_its_neighbours():
    """On the GT 1030, with long rows, a pass over 1152 or 1280 positions is on the line between 1024 and 1536 within 1%."""
    known = {1536: {1: 1.0, 32: 1.4}}
    found = em.over([512, 1024, 1152, 1280, 1536, 2048], known)
    assert found == {1152: {1: 1.0, 32: pytest.approx(1.1)}, 1280: {1: 1.0, 32: pytest.approx(1.2)}, 1536: known[1536]}
    # nothing is known below 1024 or beyond 1536: as over 1024, and as over 1536
    assert em.EdgeModel({1: 0.01, 32: 0.014}, {}, rows=32, places=64, stretch=found).sizes == [1024, 1152, 1280, 1536]
    assert em.over([512, 1024, 1536], {512: {1: 0.9}, 1152: {1: 1.1}, 1536: {1: 1.5}}) == {512: {1: 0.9}, 1536: {1: 1.5}}  # those of the server only
    assert em.over([1024, 1536], {}) == {}
    measured = em.stretches(em.RESULTS / "passaggi_gt1030_lunghi_20261229" / "passes.json", rows=4)
    for size, times in em.over([1152, 1280], {1536: measured[1536]}).items():
        assert times == {objects: pytest.approx(measured[size][objects], rel=0.01) for objects in (1, 2, 4)}


def test_the_help_computed_for_a_measure_made_without_it(tmp_path, monkeypatch, capsys):
    """--help-from-headset: every table with and without, in a file of its own."""
    monkeypatch.setitem(em.PASS_TIMES, "GPU", _write_passes(tmp_path, n1=100.0, n2=150.0))
    monkeypatch.setattr(em, "read_tour", lambda path: _tour(("a", 0.0), ("b", 0.5)))
    meta = {"server": {"device_name": "GPU", "rows": 2, "max_batch": 4, "turns": True, "help": True}, "tours": ["x"], "room_s": 20.0, "seed": 0,
            "warm_s": 5.0, "window_s": 60.0, "together": False}
    (tmp_path / "results.json").write_text(json.dumps({"meta": meta}), encoding="utf-8")
    with (tmp_path / "requests.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["run", "measured", "headset", "room", "object", "outcome", "first_s", "mesh_s", "still_s", "steps", "tokens"])
        w.writeheader()
        for o in "ab":
            w.writerow({"run": 1, "measured": 0, "headset": 1, "room": 1, "object": o, "outcome": "done", "first_s": 0.1, "mesh_s": 5, "still_s": 0,
                        "steps": 51, "tokens": 120})
    assert em.main([str(tmp_path), "--visits", "60", "--help-from-headset"]) == 0
    result = json.loads((tmp_path / "model_help.json").read_text(encoding="utf-8"))
    assert [(p["turns"], p["help"]) for p in result["paces"]] == [(True, True), (True, False), (False, False)]
    assert "a turno, con l'aiuto dei visori" in (tmp_path / "model_help.md").read_text(encoding="utf-8")
    assert "with the headsets' help" in capsys.readouterr().out


def test_more_and_more_headsets_until_every_limit_is_missed():
    """The same number of visits for each number of headsets: the last ones do not take longer to compute."""
    edge = em.EdgeModel({1: 0.1}, {"a": 50}, rows=1, places=8)  # 5 s for an object, one at a time
    runs = em.capacity(edge, [_tour(("a", 0.0))], room_s=60, visits=300, seed=1)
    assert [r["headsets"] for r in runs] == list(range(1, len(runs) + 1)) and len(runs) > 3
    late = [max(r["figures"]["in_time"][s] for s in ("10", "20", "30")) < hs.SHARE for r in runs]
    assert late == [False] * (len(runs) - 1) + [True]
    assert all(240 < r["figures"]["objects"] < 360 for r in runs)


def test_groups_grow_by_as_many_people_as_there_are_in_a_room():
    edge = em.EdgeModel({1: 0.1}, {"a": 50}, rows=1, places=8)
    runs = em.capacity(edge, [_tour(("a", 0.0))], room_s=60, visits=300, seed=1, per_room=3)
    alone = em.capacity(edge, [_tour(("a", 0.0))], room_s=60, visits=300, seed=1)
    assert [r["headsets"] for r in runs] == [3 * r["headsets"] for r in alone]  # one object a room: three people are no more work
    for r, one in zip(runs, alone):
        assert r["figures"]["in_time"] == one["figures"]["in_time"] and r["figures"]["objects"] == 3 * one["figures"]["objects"]


def test_an_edge_that_only_begins_the_meshes_serves_nobody(tmp_path, monkeypatch):
    """Taking turns, the first pieces are in time however many ask: the calculation stops when no mesh is finished in time any
    more, and says that for the first piece it has not seen the end."""
    monkeypatch.setattr(em, "MOST", 18)
    edge = em.EdgeModel({1: 0.1}, {"a": 50}, rows=1, places=8, turns=True)
    runs = em.capacity(edge, [_tour(("a", 0.0))], room_s=60, visits=300, seed=1)
    shares = [r["figures"]["in_time"] for r in runs]
    assert [s["30"] < hs.SHARE for s in shares] == [False] * (len(runs) - 1) + [True]
    assert all(s["first"] >= hs.SHARE for s in shares)
    pace = {"room_s": 60, "turns": True, "per_minute": 1.0, "holds": hs.held(runs), "runs": runs}
    em.write(tmp_path, "model", {"gpu": "Test GPU", "compared_on": "Test GPU", "rows": 1, "turns": True, "check": [], "visits": 300,
                                 "pass_s": edge.pass_s, "passes": edge.passes, "swap_s": edge.swap_s, "paces": [pace]})
    said = (tmp_path / "model.md").read_text("utf-8")
    assert f"| 60 | a turno | 1,0 | **almeno {len(runs)}** | **" in said and said.count("**almeno") == 1


def _write_passes(folder, **ms):
    folder.mkdir(exist_ok=True)
    (folder / "exp2b.json").write_text(json.dumps(
        [{"label": f"graph fp32 fused C1024 {name}", "batch": int(name[1:]), "wall_ms": v} for name, v in ms.items()]), "utf-8")
    return folder / "exp2b.json"


def test_the_hours_have_passes_as_long_as_those_of_the_measure(tmp_path, monkeypatch):
    """The server works between a pass and the next too: 1.03 times on the RTX 3090 (README 9.3h). The hours computed are at the pace of
    the real server, unless another one is asked for."""
    tour = _tour(("box_01", 0.0), ("lamp_01", 0.0))
    monkeypatch.setattr(em, "read_tour", lambda folder: tour)
    monkeypatch.setattr(em, "PASS_TIMES", {"Test GPU": _write_passes(tmp_path / "times", B1=20.0, B2=20.0)})
    plan = {"room_s": 20, "seed": 0, "warm_s": 1, "window_s": 100, "together": False}
    passes = {"box_01": 100, "lamp_01": 200}
    server = em.EdgeModel({1: 0.02, 2: 0.02}, passes, rows=2, places=2).slower(1.5)
    meta = {"server": {"device_name": "Test GPU", "rows": 2, "max_batch": 2}, "tours": [tour.session], **plan}
    (tmp_path / "results.json").write_text(json.dumps({"meta": meta}), "utf-8")
    with (tmp_path / "requests.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["run", "measured", "headset", "room", "object", "outcome", "first_s", "mesh_s", "still_s", "paused_ms", "steps",
                               "tokens"], extrasaction="ignore")
        w.writeheader()
        for r in em.compute(server, 1, [tour], **plan)["rows"]:
            w.writerow({**r, "run": 1, "measured": int(r["measured"]), "steps": passes[r["object"]] + 1, "tokens": ""})

    def longest(*options):
        assert em.main([str(tmp_path), "--visits", "20", *options]) == 0
        result = json.loads((tmp_path / "model.json").read_text("utf-8"))
        return result, result["paces"][0]["runs"][0]["figures"]["mesh_s"]["p95"], (tmp_path / "model.md").read_text("utf-8")

    result, mesh_s, said = longest()
    assert result["slower"] == result["check"][0]["slower"] == pytest.approx(1.5, abs=0.01)
    assert mesh_s == pytest.approx(200 * 0.03, abs=0.05) and "1,50 volte" in said
    assert result["others"] == [] and "altre misure" not in said
    result, mesh_s, said = longest("--others", "4")
    assert result["others"] == [{"headsets": 1, "measures": 4, "held": {"first": 4, "10": 4, "20": 4, "30": 4}}]
    assert "| 1 | 4 su 4 | 4 su 4 | 4 su 4 | 4 su 4 |" in said
    result, mesh_s, said = longest("--slower", "1")
    assert result["slower"] == 1.0 and mesh_s == pytest.approx(200 * 0.02, abs=0.05) and "1,50 volte" not in said
    assert em.main([str(tmp_path), "--visits", "20", "--on", "Test GPU", "--rows", "1", "--slower", "1.5"]) == 0  # no measure to take it from
    assert json.loads((tmp_path / "forecast_test_gpu_1.json").read_text("utf-8"))["slower"] == 1.5


def test_in_how_many_other_measures_the_edge_would_hold_as_many():
    """In a few minutes it is chance how many headsets enter a room together: the same measure at other moments, computed."""
    plan = dict(room_s=20.0, warm_s=5.0, window_s=60.0, together=False)
    edge, tours = em.EdgeModel({1: 0.1}, {"a": 40}, rows=1, places=2), [_tour(("a", 0.0))]  # a mesh takes 4 s, one at a time
    alone, some, many = (em.other_measures(edge, count, tours, plan, range(10, 30)) for count in (1, 3, 12))
    assert alone == {"headsets": 1, "measures": 20, "held": {"first": 20, "10": 20, "20": 20, "30": 20}}
    assert 0 < some["held"]["10"] < 20 and many["held"]["10"] == 0
    shares = [hs.figures(em.compute(edge, 3, tours, seed=seed, **plan)["rows"], 60.0)["in_time"]["10"] for seed in range(10, 30)]
    assert some["held"]["10"] == sum(share >= hs.SHARE for share in shares)


def test_every_size_of_a_pass_was_timed_on_the_gpus_the_servers_ran_on():
    """What the calculation starts from is measured, for as many objects as the server has a graph for."""
    sizes = {**em.SIZES, "NVIDIA GeForce RTX 3090": (512, 1024, 1152, 1280, 1536, 2048)}  # as its server says since 29 December
    for gpu, path in em.PASS_TIMES.items():
        most = max(objects for objects, _ in em.timed(path))
        assert most == (64 if "3090" in gpu else 8)
        assert set(em.timed(path)) >= {(objects, size) for objects in em.GRAPHS if objects <= most for size in sizes[gpu]}


def test_a_measure_too_short_to_finish_some_object_says_which(tmp_path, monkeypatch, capsys):
    """How many passes an object takes is known only from a mesh of it."""
    tour = _tour(("box_01", 0.0), ("laptop_01", 0.2))
    monkeypatch.setattr(em, "read_tour", lambda folder: tour)
    monkeypatch.setattr(em, "PASS_TIMES", {"Test GPU": _write_passes(tmp_path / "times", B1=20.0)})
    meta = {"server": {"device_name": "Test GPU", "rows": 1, "max_batch": 1}, "tours": [tour.session], "room_s": 30, "seed": 0,
            "warm_s": 1, "window_s": 5, "together": False}
    (tmp_path / "results.json").write_text(json.dumps({"meta": meta}), "utf-8")
    (tmp_path / "requests.csv").write_text("run,measured,headset,room,object,outcome,first_s,mesh_s,still_s,paused_ms,steps,tokens\n"
                                           "1,1,1,1,box_01,done,0.1,0.5,0.1,0,16,43\n1,1,1,1,laptop_01,left,0.1,,0.1,,,\n", "utf-8")
    with pytest.raises(SystemExit):
        em.main([str(tmp_path), "--visits", "10"])
    assert "no mesh of laptop_01 was finished" in capsys.readouterr().err


def test_from_a_measure_to_the_hours(tmp_path, monkeypatch):
    """A small measure with the real server, found again by the calculation; then as on another GPU."""
    tour = _tour(("box_01", 0.0), ("chair_01", 0.2), ("lamp_01", 0.5))
    monkeypatch.setattr(hs, "recorded_tours", lambda: [tour])
    monkeypatch.setattr(em, "recorded_tours", lambda: [tour])
    monkeypatch.setattr(em, "read_tour", lambda folder: tour)
    slow, fast = _write_passes(tmp_path / "slow", B1=20.0, B2=20.0), _write_passes(tmp_path / "fast", B1=2.0, B2=2.0, B3=2.0)
    monkeypatch.setattr(em, "PASS_TIMES", {"Test GPU": slow, "Another": fast})
    out = tmp_path / "measure"
    with live(ScriptedModel(places=2, passes=4, pass_s=0.02)) as base:
        assert hs.main(["--url", base, "--headsets", "2", "--room-s", "1", "--warm-s", "0.2", "--window-s", "1.5", "--out", str(out)]) == 0
    assert em.main([str(out), "--visits", "50", "--room-s", "10", "20"]) == 0
    result = json.loads((out / "model.json").read_text("utf-8"))
    assert result["gpu"] == "Test GPU" and [c["headsets"] for c in result["check"]] == [2] and result["check"][0]["error_s"] < 0.2
    assert [p["room_s"] for p in result["paces"]] == [10, 20] and set(result["paces"][0]["holds"]) == {"first", "10", "20", "30"}
    said = (out / "model.md").read_text("utf-8")
    assert "| 2, server vero |" in said and "| 2, calcolato |" in said and "512 richieste alla volta" in said
    assert result["tokens"] and result["stretch"] == {} and "posizioni" not in said  # only one size of the cache was timed
    assert em.main([str(out), "--visits", "50", "--room-s", "10", "20", "--jobs", "2"]) == 0  # the same, in two processes
    assert json.loads((out / "model.json").read_text("utf-8")) == result

    assert em.main([str(out), "--visits", "50", "--room-s", "10", "--on", "Another", "--rows", "3"]) == 0  # nothing measured there yet
    other = json.loads((out / "forecast_another_3.json").read_text("utf-8"))
    assert other["gpu"] == "Another" and other["check"] == [] and other["pass_s"] == {"1": 0.002, "2": 0.002, "3": 0.002}
    assert "Previsione" in (out / "forecast_another_3.md").read_text("utf-8")
    with pytest.raises(SystemExit):  # passes with 4 were never timed: said at once, not in the middle
        em.main([str(out), "--on", "Another", "--rows", "4"])

    # fewer places on the GPU of the measure: its own visits, not those recorded since
    monkeypatch.setattr(em, "recorded_tours", lambda: [_tour(("box_01", 0.0))] * 9)
    assert em.main([str(out), "--visits", "50", "--room-s", "10", "--on", "Test GPU", "--rows", "1"]) == 0
    assert json.loads((out / "forecast_test_gpu_1.json").read_text("utf-8"))["paces"][0]["per_minute"] == 18.0  # three objects a room
    assert "provato con 2 posti" in (out / "forecast_test_gpu_1.md").read_text("utf-8")

    # more people in every room than in the measure: computed only, in a file of its own
    assert em.main([str(out), "--visits", "50", "--room-s", "10", "--per-room", "1", "2"]) == 0
    assert json.loads((out / "model.json").read_text("utf-8")) == result
    name = out / "model_per_room_1_2"
    pairs, told = json.loads(name.with_suffix(".json").read_text("utf-8"))["paces"], name.with_suffix(".md").read_text("utf-8")
    assert [(p["per_room"], p["share"], p["per_minute"]) for p in pairs] == [(1, True, 18.0), (2, True, 18.0), (2, False, 18.0)]
    assert pairs[1]["runs"][0]["headsets"] == 2 and pairs[1]["holds"]["10"] > 1.7 * pairs[2]["holds"]["10"]  # what sharing is worth
    assert "| 10 | 1 | – | in ordine |" in told and "| 10 | 2 | una per tutti | in ordine |" in told
    assert "| 10 | 2 | una a testa | in ordine |" in told and "2 persone" in told
    # the same as a forecast
    assert em.main([str(out), "--visits", "50", "--room-s", "10", "--on", "Test GPU", "--per-room", "1", "2"]) == 0
    paces = json.loads((out / "forecast_test_gpu_2_per_room_1_2.json").read_text("utf-8"))["paces"]
    assert [(p["per_room"], p["share"]) for p in paces] == [(1, True), (2, True), (2, False)]

    # a server whose objects took turns: the same visits also with the other rule, to see what the turns are worth
    assert [p["turns"] for p in result["paces"]] == [False, False] and "| 10 | in ordine |" in said and "a turno" not in said
    results = json.loads((out / "results.json").read_text("utf-8"))
    results["meta"]["server"].update(turns=True, rows=2, max_batch=4)
    (out / "results.json").write_text(json.dumps(results), "utf-8")
    assert em.main([str(out), "--visits", "50", "--room-s", "10"]) == 0
    result, said = json.loads((out / "model.json").read_text("utf-8")), (out / "model.md").read_text("utf-8")
    assert [(p["room_s"], p["turns"]) for p in result["paces"]] == [(10, True), (10, False)]
    assert "| 10 | a turno |" in said and "| 10 | in ordine |" in said and said.index("a turno |") < said.index("in ordine |")
    waits = [p["runs"][0]["figures"]["first_s"]["p95"] for p in result["paces"]]
    assert waits[0] <= waits[1]  # one headset alone, three objects and two places
    assert "stimato" in said  # nobody has measured what a pause costs on this GPU
    monkeypatch.setitem(em.SWAP_S, "Test GPU", (0.004, 0.00002))
    assert em.main([str(out), "--visits", "50", "--room-s", "10"]) == 0
    result, said = json.loads((out / "model.json").read_text("utf-8")), (out / "model.md").read_text("utf-8")
    assert result["swap_s"] == [0.004, 0.00002] and "misurato" in said and "stimato" not in said
    # and one whose passes were timed over the longest sequences too
    slow.write_text(json.dumps({"passes": [{"objects": n, "positions": p, "ms": ms} for n in (1, 2) for p, ms in ((1024, 20.0), (1536, 28.0))]}),
                    "utf-8")
    assert em.main([str(out), "--visits", "50", "--room-s", "10"]) == 0
    result, said = json.loads((out / "model.json").read_text("utf-8")), (out / "model.md").read_text("utf-8")
    assert result["stretch"] == {"1536": {"1": 1.4, "2": 1.4}} and "1536 posizioni" in said and "1,4" in said and "interpolat" not in said
    # what if its passes had other sizes: in a file of its own
    assert em.main([str(out), "--visits", "50", "--room-s", "10", "--on", "Test GPU", "--sizes", "512", "1024", "1152", "1536"]) == 0
    other, said = json.loads((out / "forecast_test_gpu_2_1152.json").read_text("utf-8")), (out / "forecast_test_gpu_2_1152.md").read_text("utf-8")
    assert other["stretch"]["1152"] == {"1": pytest.approx(1.1), "2": pytest.approx(1.1)} and set(other["stretch"]) == {"1152", "1536"}
    assert "1152 posizioni" in said and "interpolat" in said and other["sizes"] == [512, 1024, 1152, 1536]
    # a server that says the sizes of its passes: those are computed, whatever else was timed
    results["meta"]["server"]["sizes"] = [512, 1024, 1152, 2048]
    (out / "results.json").write_text(json.dumps(results), "utf-8")
    assert em.main([str(out), "--visits", "50", "--room-s", "10"]) == 0
    assert set(json.loads((out / "model.json").read_text("utf-8"))["stretch"]) == {"1152"}
