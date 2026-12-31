"""More objects than rows, taking turns (mesh_wrappers.turns in mesh_wrappers.passes): a sequence set aside in the middle and
taken back gets the tokens it gets alone, whoever arrives is served at once, and the time spent waiting is told apart. The
tiny package is test_passes.py's."""
import threading
import time

import pytest
import torch

from mesh_wrappers.passes import BudgetExceeded, Cancelled, PassEngine, PassWorker
from mesh_wrappers.turns import Turns
from test_passes import PREFIX, SHORT, TETRA, _conds, _fake_encode, _sketch_png, _spy_set_aside, _tiny_package


def _engine(tmp_path, rows=2, passes=3, still_s=1e9, **options):
    options = {"device": "cpu", "graphs": False, "capacity": 256, **options}
    return PassEngine(tmp_path, rows=rows, turns=Turns(passes, still_s), **options)


def _play(engine, conds, limits, arrivals, starts=False):
    """arrivals: {pass: sequences that arrive before it}. Their results, and who made each pass."""
    waiting, results, made, k = [], {}, [], 0
    while len(results) < len(conds):
        waiting += arrivals.get(k, [])
        while waiting and engine.room():
            i = waiting.pop(0)
            finished = engine.join(i, conds[i], limits[i], start=i if starts else None)
            if finished is not None:
                results[i] = finished
        before = {key: result.steps for key, result in engine.items()}
        results.update(engine.step())
        now = {**{key: r.steps for key, r in engine.items()}, **{key: r.steps for key, r in results.items()}}
        made.append(sorted(key for key, steps in before.items() if now[key] > steps))
        k += 1
        assert k < 2000
    return results, made


@pytest.mark.parametrize("still_s", [0.0, 1e9])
@pytest.mark.parametrize("options, arrivals", [
    ({}, {0: [0, 1, 2], 4: [3], 9: [4, 5, 6, 7, 8], 30: [9, 10], 31: [11]}),
    ({"short": SHORT, "rows": 8}, {0: list(range(8)), 4: [8, 9, 10], 30: [11]}),
    ({"device": "cuda", "graphs": True}, {0: [0, 1, 2], 4: [3], 9: [4, 5, 6, 7, 8], 30: [9, 10], 31: [11]})],
    ids=["rows", "short rows", "cuda graphs"])
def test_paused_sequences_get_their_own_tokens(tmp_path, monkeypatch, options, arrivals, still_s):
    """Twelve sequences of different lengths, arriving at different passes, on two rows (or on eight short ones, some of them
    outgrown): each one as alone, with the same number of passes. still_s 0: the turns go round all the time."""
    if options.get("device") == "cuda" and not torch.cuda.is_available():
        pytest.skip("needs CUDA")
    ref = _tiny_package(tmp_path)
    conds, limits = _conds(12, seed=19), [120, 20, 110, 25, 120, 60, 120, 90, 120, 40, 120, 70]
    want = [ref.sample_tokens(c, seed=None, max_new_tokens=m) for c, m in zip(conds, limits)]
    engine, outgrown = _engine(tmp_path, still_s=still_s, **options), _spy_set_aside(monkeypatch)
    if options.get("device") == "cuda":  # fp32 on the GPU: its own reference, in case a tie falls the other way
        want = PassEngine(tmp_path, device="cuda", rows=1, capacity=256, graphs=False)
        want = [want.generate([c], m)[0] for c, m in zip(conds, limits)]
    results, made = _play(engine, conds, limits, arrivals)
    for i, w in enumerate(want):
        assert results[i].tokens == w.tokens and results[i].steps == w.steps and results[i].truncated == w.truncated, i
    assert sum(r.pauses for r in results.values()) >= 3 and bool(outgrown) == ("short" in options)
    assert max(map(len, made)) == engine.rows and len(engine) == 0 and engine.room() == engine.rows


def test_whoever_arrives_makes_the_next_pass(tmp_path):
    """Two rows, both taken: the third sequence is in the very next pass, for its first turn, in the place of the last
    arrived; afterwards the two go on, and it goes on when one of them has finished."""
    _tiny_package(tmp_path)
    conds = [_conds(12, seed=19)[i] for i in (0, 2, 4)]  # about forty passes each
    results, made = _play(_engine(tmp_path, passes=3), conds, [120, 120, 120], {0: [0, 1], 6: [2]})
    assert made[5:10] == [[0, 1], [0, 2], [0, 2], [0, 2], [0, 1]]
    first_end = next(k for k, who in enumerate(made) if 0 not in who and k > 6)
    assert made[first_end] == [1, 2] and [results[i].pauses for i in range(3)] == [0, 1, 1]


def test_the_engine_says_how_long_a_full_pass_takes(tmp_path, monkeypatch):
    """What a turn is measured with: only the passes with every place taken, which are those in which turns are taken."""
    _tiny_package(tmp_path)
    engine, conds, real = _engine(tmp_path), _conds(2, seed=2), PassEngine._pass

    def slow(self, *a):
        time.sleep(0.03 if len(self._rows) == 2 else 0.2)
        return real(self, *a)

    monkeypatch.setattr(PassEngine, "_pass", slow)
    engine.join("a", conds[0], 120)
    engine.step()
    assert engine.turns.pass_s is None
    engine.join("b", conds[1], 120)
    engine.step()
    assert 0.03 <= engine.turns.pass_s < 0.15


def test_a_known_sketch_takes_the_place_of_a_paused_one(tmp_path, monkeypatch):
    """Its start is copied over the row just left: nothing of the earlier occupant is seen, and no forward pass is made for it."""
    ref = _tiny_package(tmp_path)
    conds = _conds(4, seed=11)
    want = [ref.sample_tokens(c, seed=None, max_new_tokens=100).tokens for c in conds]
    engine = _engine(tmp_path, still_s=0.0)
    for i, c in enumerate(conds):
        engine.prepare(i, c)
    fed, run = [], PassEngine._run
    monkeypatch.setattr(PassEngine, "_run", lambda self, h, *a: fed.append(h.shape[1]) or run(self, h, *a))
    results, _ = _play(engine, conds, [100] * 4, {0: [0, 1], 5: [2], 7: [3]}, starts=True)
    assert [results[i].tokens for i in range(4)] == want and max(fed) == 3


def test_nobody_is_overtaken_in_its_first_turn(tmp_path):
    engine, conds = _engine(tmp_path := _package(tmp_path), passes=3), _conds(3, seed=2)
    engine.join("a", conds[0], 120)
    engine.join("b", conds[1], 120)
    assert engine.room() == 0
    with pytest.raises(RuntimeError, match="no free row"):
        engine.join("c", conds[2], 120)
    for _ in range(3):
        engine.step()
    assert engine.room() == 2 and engine.paused == 0


def _package(tmp_path):
    _tiny_package(tmp_path)
    return tmp_path


def test_the_paused_ones_may_take_so_much_memory(tmp_path):
    """Their caches are on the CPU: beyond the limit who arrives waits for a free row, as without turns."""
    engine, conds = _engine(_package(tmp_path), rows=1, passes=1), _conds(3, seed=2)
    engine.paused_bytes = (PREFIX + 1) * engine.bytes_per_position  # one, however short
    engine.join("a", conds[0], 120)
    engine.step()
    assert engine.room() == 1
    engine.join("b", conds[1], 120)
    assert engine.paused == 1 and engine.keys() == ["b", "a"]
    engine.step()
    assert engine.room() == 0
    while len(engine) == 2:
        engine.step()
    assert engine.room() == 1  # the row it left is free


def test_a_gpu_with_memory_to_spare_keeps_the_paused_ones(tmp_path):
    """A copy inside the GPU instead of one to the CPU and back: as many as its spare memory holds, and only the others fill
    the CPU's share. The tokens are those of each one alone."""
    if not torch.cuda.is_available():
        pytest.skip("needs CUDA")
    _tiny_package(tmp_path)
    conds, options = _conds(3, seed=2), dict(rows=1, passes=1, device="cuda")
    want = [_engine(tmp_path, **options).generate([c], 120)[0].tokens for c in conds]
    engine, where = _engine(tmp_path, **options), lambda: {r.key: r.cache[0].device.type for r in engine._paused}
    one = (PREFIX + 1) * engine.bytes_per_position  # the shortest there can be
    engine.spare_bytes, engine.paused_bytes = 1.9 * one, one
    engine.join(0, conds[0], 120)
    engine.step()
    engine.join(1, conds[1], 120)
    assert where() == {0: "cuda"} and engine.room() == 0  # 1 is in its first turn
    engine.step()
    assert engine.room() == 1
    engine.join(2, conds[2], 120)
    assert where() == {0: "cuda", 1: "cpu"}
    engine.step()
    assert engine.room() == 0
    done = {}
    while len(engine):
        done.update(engine.step())
    assert [done[i].tokens for i in range(3)] == want and [done[i].pauses for i in range(3)] == [1, 1, 1]


def test_as_many_can_join_as_there_was_room_for(tmp_path):
    """The server's thread asks once, then lets so many in: also when the first of them fills the memory of the paused ones."""
    engine, conds = _engine(_package(tmp_path), rows=2, passes=1), _conds(4, seed=2)
    engine.paused_bytes = 1
    for key, cond in zip("ab", conds):
        engine.join(key, cond, 120)
    engine.step()
    assert engine.room() == 2
    for key, cond in zip("cd", conds[2:]):
        engine.join(key, cond, 120)
    assert engine.paused == 2 and engine.room() == 0


def test_a_paused_sequence_can_be_dropped_and_forgotten(tmp_path):
    ref = _tiny_package(tmp_path)
    conds = _conds(2, seed=30)
    want = [ref.sample_tokens(c, seed=None, max_new_tokens=120).tokens for c in conds]
    engine = _engine(tmp_path, rows=1, passes=2)
    engine.join("a", conds[0], 120)
    for _ in range(4):
        engine.step()
    engine.join("b", conds[1], 120)
    assert engine.keys() == ["b", "a"] and [k for k, _ in engine.items()] == ["b", "a"] and len(engine) == 2
    dropped = engine.drop("a")
    assert dropped.truncated and dropped.tokens == want[0][: len(dropped.tokens)] and len(dropped.tokens) > 4
    done = {}
    while len(engine):
        done.update(engine.step())
    assert done["b"].tokens == want[1] and done["b"].pauses == 0
    engine.join("c", conds[0], 120)
    engine.step()
    engine.step()
    engine.join("d", conds[1], 120)
    engine.reset()
    assert len(engine) == engine.paused == 0 and engine.room() == 1
    assert engine.generate([conds[1]], 120)[0].tokens == want[1]


def _slow_passes(monkeypatch, seconds=0.004):
    real = PassEngine._pass

    def slow(self, *a):
        time.sleep(seconds)
        return real(self, *a)

    monkeypatch.setattr(PassEngine, "_pass", slow)


def test_the_time_paused_is_told_apart(tmp_path, monkeypatch):
    """decode_s: while it was being generated; paused_s: while others were, in its place."""
    _tiny_package(tmp_path)
    _slow_passes(monkeypatch)
    conds, t0 = _conds(2, seed=2), time.perf_counter()
    results, made = _play(_engine(tmp_path, rows=1, passes=2), conds, [100, 100], {0: [0], 5: [1]})
    whole = time.perf_counter() - t0
    waited = sum(1 not in who for who in made[7:])  # passes of the first one after the second's first turn
    assert results[0].pauses == results[1].pauses == 1 and waited > 10
    assert results[1].paused_s > 0.9 * waited * 0.004 and results[0].paused_s > 0.9 * 2 * 0.004
    assert results[0].paused_s < results[1].paused_s < whole
    assert sum(r.decode_s + r.prefill_s for r in results.values()) < 1.05 * whole


# ----------------------------------------------------------------------------- the server's thread
def test_worker_shows_something_of_whoever_arrives(tmp_path, monkeypatch):
    """One row and a long sequence in it: the request that arrives gets its first pieces at once, not after the other; both
    get all their tokens, in order."""
    ref = _tiny_package(tmp_path)
    _slow_passes(monkeypatch)
    conds = _conds(2, seed=16)
    want = [ref.sample_tokens(c, seed=None, max_new_tokens=100).tokens for c in conds]
    got, times = [[], []], [[], []]
    listener = lambda i: lambda ids: (got[i].extend(ids), ids and times[i].append(time.perf_counter()))[0]  # noqa: E731
    worker = PassWorker(_engine(tmp_path, rows=1, passes=3))
    try:
        first = worker.submit(conds[0], max_new_tokens=100, on_tokens=listener(0))
        while len(times[0]) < 6:
            time.sleep(0.001)
        second = worker.submit(conds[1], max_new_tokens=100, on_tokens=listener(1))
        done = [f.result(timeout=120) for f in (first, second)]
    finally:
        worker.close()
    assert got == want == [d.result.tokens for d in done]
    assert times[1][3] < times[0][-1] - 0.05 and times[1][-1] > times[0][-1]
    assert done[1].t_join - done[1].t_submit < done[1].result.paused_s / 2  # it joined at once, then waited for the other


def test_the_time_budget_does_not_run_during_a_pause(tmp_path, monkeypatch):
    _tiny_package(tmp_path)
    _slow_passes(monkeypatch)
    conds = _conds(2, seed=16)
    worker = PassWorker(_engine(tmp_path, rows=1, passes=2))
    try:
        long, short = worker.submit(conds[0], max_new_tokens=120), worker.submit(conds[1], budget_s=0.12, max_new_tokens=20)
        done = short.result(timeout=120)
        assert done.result.paused_s > 0.12 and long.result(timeout=120).result.tokens
        with pytest.raises(BudgetExceeded):  # it still counts what is spent on it
            worker.submit(conds[0], budget_s=0.02, max_new_tokens=120).result(timeout=120)
    finally:
        worker.close()


@pytest.mark.parametrize("turns", [Turns(2, 1e9), None], ids=["paused", "in the queue"])
def test_a_client_that_leaves_while_it_waits_is_not_served(tmp_path, monkeypatch, turns):
    """Its listener is asked at every pass (without tokens): it leaves at once, not when its turn comes."""
    _tiny_package(tmp_path)
    _slow_passes(monkeypatch)
    conds, here, asked = _conds(2, seed=16), {"b": True}, []
    worker = PassWorker(PassEngine(tmp_path, device="cpu", rows=1, capacity=256, graphs=False, turns=turns))
    try:
        a = worker.submit(conds[0], max_new_tokens=120)
        b = worker.submit(conds[1], max_new_tokens=120, on_tokens=lambda ids: asked.append(len(ids)) or here["b"])
        until = time.perf_counter() + 30
        while time.perf_counter() < until and not (asked[-2:] == [0, 0] and (turns is None or sum(asked))):
            time.sleep(0.001)  # until a whole pass has gone by without it; with turns, after its first one
        here["b"] = False
        with pytest.raises(Cancelled):
            b.result(timeout=30)
        assert not a.done() and asked[-1] == 0
        assert a.result(timeout=120).result.tokens
    finally:
        worker.close()


# ----------------------------------------------------------------------------- the edge server
def _backend(tmp_path, monkeypatch, **options):
    from edge.reconstruction import PassesBackend
    from mesh_wrappers import passes

    _tiny_package(tmp_path)
    monkeypatch.setattr(passes, "detokenize", lambda toks: (TETRA, False))  # random weights draw no mesh
    return PassesBackend(2, device="cpu", folder=tmp_path, encode=_fake_encode(), warm_up=False, **options)


def test_the_server_lets_a_headset_ask_for_more_than_a_pass_carries(tmp_path, monkeypatch):
    """/health: max_batch is what the app keeps open, rows what a pass carries. Each object's wait counts its pauses, and the
    log tells them apart."""
    import csv
    import io

    from fastapi.testclient import TestClient

    from edge.server import create_app

    backend = _backend(tmp_path, monkeypatch)
    _slow_passes(monkeypatch)
    try:
        with TestClient(create_app(backend, log_csv=None, verbose=False)) as client:
            health = client.get("/health").json()
            assert (health["rows"], health["max_batch"], health["turns"], health["paused"]) == (2, 4, True, 0)
            replies, seen = [None] * 4, []

            def send(i):
                replies[i] = client.post(f"/reconstruct?format=sketch&object_id=o{i}", content=_sketch_png(40 + 10 * i))

            threads = [threading.Thread(target=send, args=(i,)) for i in range(4)]
            for t in threads:
                t.start()
            while any(t.is_alive() for t in threads):
                seen.append(client.get("/health").json()["paused"])
            assert [r.status_code for r in replies] == [200] * 4 and max(seen) >= 1
            rows = list(csv.DictReader(io.StringIO(client.get("/requests").text)))
            paused = [r for r in rows if int(r["pauses"])]
            assert paused and all(float(r["queue_ms"]) >= float(r["paused_ms"]) > 0 for r in paused)
            assert all(float(r["queue_ms"]) + float(r["inference_ms"]) <= float(r["server_ms"]) + 1 for r in rows)
    finally:
        backend.close()


def test_the_server_can_still_serve_in_order(tmp_path, monkeypatch):
    """--no-turns: who has a place keeps it, as before, to measure what the turns change."""
    backend = _backend(tmp_path, monkeypatch, turns=False)
    try:
        assert backend.engine.turns is None
        assert {k: v for k, v in {**backend.describe(), **backend.state()}.items() if k in ("rows", "max_batch", "turns", "paused")} == {
            "rows": 2, "max_batch": 2, "turns": False, "paused": 0}
    finally:
        backend.close()


def test_the_command_line_chooses(monkeypatch):
    from edge import server

    made = []
    monkeypatch.setattr(server, "PassesBackend", lambda *a, **k: made.append(k["turns"]))
    for extra in ([], ["--no-turns"]):
        server.make_backend(server.parse_args(["--backend", "model", "--model", "meshinpainting", "--batch", "8", *extra]))
    assert made == [True, False]


def test_the_engine_leaves_for_last_what_a_headset_is_making(tmp_path):
    """Three objects on two rows, the first helped from the tenth pass on: the others have both places until one is finished,
    and its tokens are the same."""
    ref = _tiny_package(tmp_path)
    conds, helped = [_conds(12, seed=19)[i] for i in (0, 2, 4)], []
    engine, made = _engine(tmp_path, passes=3), []
    results = {}
    for i, c in enumerate(conds):
        while not engine.room():
            engine.step()
        engine.join(i, c, 120, helped=(lambda: bool(helped)) if i == 0 else None)
    while len(engine):
        if len(made) == 10:
            helped.append(True)
        before = {key: r.steps for key, r in engine.items()}
        results.update(engine.step())
        now = {**dict((k, r.steps) for k, r in engine.items()), **{k: r.steps for k, r in results.items()}}
        made.append(sorted(k for k, steps in before.items() if now[k] > steps))
    end = next(k for k, who in enumerate(made) if k > 10 and who != [1, 2])
    assert end > 20 and 0 in made[end] and all(0 in who or len(who) == 2 for who in made[end:])
    for i, c in enumerate(conds):
        assert results[i].tokens == ref.sample_tokens(c, seed=None, max_new_tokens=120).tokens, i
