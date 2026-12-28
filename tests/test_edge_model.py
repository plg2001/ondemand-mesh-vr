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
    assert rows["a"]["decode_s"] == pytest.approx(3.0) and rows["b"]["decode_s"] == pytest.approx(1.0)  # without the pauses


def test_with_turns_no_mesh_stands_still_for_long():
    """Two places, six long meshes: one place goes round the four that wait."""
    looks = _tour(*((o, 0.0) for o in "abcdef"))
    rows = _serve([(0, 99, looks)], pass_s={2: 0.05}, passes=dict.fromkeys("abcdef", 200), rows=2, turns=True, swap_s=(0, 0))
    assert max(r["still_s"] for r in rows.values()) < 3.0 + 5 * 5 * 0.05 + 0.1
    assert max(r["first_s"] for r in rows.values()) == pytest.approx(0.55)  # the last pair, after two first turns
    assert {r["outcome"] for r in rows.values()} == {"done"} and rows["a"]["mesh_s"] == pytest.approx(10.5, abs=0.6)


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

    async def go(base):
        async with hs.connect(base, {o: _sketch_png(side) for o, side in sides.items()}) as edge:
            alone = await hs.repeat(edge, tours[0])  # every sketch's start is kept from now on
            return {r["object"]: r["steps"] - 1 for r in alone}, await hs.measure(edge, 2, tours, **options)

    try:
        with live(backend) as base:
            steps, real = asyncio.run(go(base))
    finally:
        backend.close()
    monkeypatch.setattr(em, "Turns", lambda: Turns(passes=3, still_s=0.3))
    edge = em.EdgeModel({2: 0.0155}, steps, rows=2, places=4, join_s=0.001, turns=True, swap_s=(0.0005, 0.0))
    found = em.against([r for r in real["rows"] if r["measured"]], em.compute(edge, 2, tours, **options)["rows"])
    assert max(r["still_s"] or 0 for r in real["rows"]) > 0.25  # some did wait for their turn
    assert found["objects"] >= 16 and found["same_outcome"] >= 0.9 * found["objects"] and found["error_s"] < 0.15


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
            "quality_ms": 100 if done else "", "decode_ms": 1e3 * r["decode_s"] if done else "",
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
    assert em.main([str(out), "--sessions", str(one), str(two)]) == 0
    result, said = json.loads((out / "sessions.json").read_text("utf-8")), (out / "sessions.md").read_text("utf-8")
    assert [(s["session"], s["turns"]) for s in result["sessions"]] == [(one.name, False), (two.name, True)]
    assert f"| {one.name}, in ordine: server vero |" in said and "| calcolato |" in said and "| calcolato, a turno |" in said
    assert f"| {two.name}, a turno: server vero |" in said and "| calcolato, in ordine |" in said
    assert not (out / "model.json").exists()  # the hours of visits are not computed again for it
    assert "3 objects" in capsys.readouterr().out


def test_the_same_headsets_as_the_real_measure_with_nearly_the_same_waits():
    """Same plan, a real server with a scripted model and the calculation: object by object."""
    tours, options = [_tour(("a", 0.0), ("b", 0.1), ("c", 0.2))], dict(room_s=1.5, seed=3, warm_s=0.5, window_s=2.5)

    async def go(base):
        async with hs.connect(base, {o: sketch_png() for o in "abc"}) as edge:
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


def test_more_and_more_headsets_until_every_limit_is_missed():
    """The same number of visits for each number of headsets: the last ones do not take longer to compute."""
    edge = em.EdgeModel({1: 0.1}, {"a": 50}, rows=1, places=8)  # 5 s for an object, one at a time
    runs = em.capacity(edge, [_tour(("a", 0.0))], room_s=60, visits=300, seed=1)
    assert [r["headsets"] for r in runs] == list(range(1, len(runs) + 1)) and len(runs) > 3
    late = [max(r["figures"]["in_time"][s] for s in ("10", "20", "30")) < hs.SHARE for r in runs]
    assert late == [False] * (len(runs) - 1) + [True]
    assert all(240 < r["figures"]["objects"] < 360 for r in runs)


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
    assert em.main([str(out), "--visits", "50", "--room-s", "30", "60"]) == 0
    result = json.loads((out / "model.json").read_text("utf-8"))
    assert result["gpu"] == "Test GPU" and [c["headsets"] for c in result["check"]] == [2] and result["check"][0]["error_s"] < 0.2
    assert [p["room_s"] for p in result["paces"]] == [30, 60] and set(result["paces"][0]["holds"]) == {"first", "10", "20", "30"}
    said = (out / "model.md").read_text("utf-8")
    assert "| 2, server vero |" in said and "| 2, calcolato |" in said

    assert em.main([str(out), "--visits", "50", "--room-s", "30", "--on", "Another", "--rows", "3"]) == 0  # nothing measured there yet
    other = json.loads((out / "forecast_another_3.json").read_text("utf-8"))
    assert other["gpu"] == "Another" and other["check"] == [] and other["pass_s"] == {"1": 0.002, "2": 0.002, "3": 0.002}
    assert "Previsione" in (out / "forecast_another_3.md").read_text("utf-8")
    with pytest.raises(SystemExit):  # passes with 4 were never timed: said at once, not in the middle
        em.main([str(out), "--on", "Another", "--rows", "4"])

    # a server whose objects took turns: the same visits also with the other rule, to see what the turns are worth
    assert [p["turns"] for p in result["paces"]] == [False, False] and "| 30 | in ordine |" in said and "a turno" not in said
    results = json.loads((out / "results.json").read_text("utf-8"))
    results["meta"]["server"].update(turns=True, rows=2, max_batch=4)
    (out / "results.json").write_text(json.dumps(results), "utf-8")
    assert em.main([str(out), "--visits", "50", "--room-s", "30"]) == 0
    result, said = json.loads((out / "model.json").read_text("utf-8")), (out / "model.md").read_text("utf-8")
    assert [(p["room_s"], p["turns"]) for p in result["paces"]] == [(30, True), (30, False)]
    assert "| 30 | a turno |" in said and "| 30 | in ordine |" in said and said.index("a turno |") < said.index("in ordine |")
    waits = [p["runs"][0]["figures"]["first_s"]["p95"] for p in result["paces"]]
    assert waits[0] <= waits[1]  # one headset alone, three objects and two places
    assert "stimato" in said  # nobody has measured what a pause costs on this GPU
    monkeypatch.setitem(em.SWAP_S, "Test GPU", (0.004, 0.00002))
    assert em.main([str(out), "--visits", "50", "--room-s", "30"]) == 0
    result, said = json.loads((out / "model.json").read_text("utf-8")), (out / "model.md").read_text("utf-8")
    assert result["swap_s"] == [0.004, 0.00002] and "misurato" in said and "stimato" not in said
