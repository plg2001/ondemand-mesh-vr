"""Several objects per decoder pass, each in several samples (mesh_wrappers/race_passes.py): whoever shares the passes, wherever
a sample's row is moved, taken away and given back, its tokens are those that DecoderReference gives it alone, and each object's
mesh follows the rules of the race (tests/test_race.py). The tiny decoder of tests/test_row_decoder.py, whose sequences end where
the test says."""
import time

import pytest
import torch

from mesh_wrappers import ondevice as od
from mesh_wrappers import race
from mesh_wrappers.passes import Cancelled, PassWorker
from mesh_wrappers.race_passes import PIECE, Entry, RaceEngine
from mesh_wrappers.row_decoder import Parts, RowDecoder
from test_row_decoder import CAPACITIES, COND, HIDDEN, reference, tiny_parts

ROOM = 16 * 72       # positions: every sample of every object of these tests has a row of the longest


class Scripted(RowDecoder):
    """The tiny network's tokens, but a sequence ends after as many as its condition says (ends[its first number]) and never by
    itself. ``passes``: (row length, rows in use) of every pass."""

    def __init__(self, *args, ends, **options):
        self.ends, self.who, self.passes = ends, {}, []
        super().__init__(*args, **options)

    def _choose(self, row, token, n):
        return od.EOS if n == self.ends.get(self.who[row]) else token

    def start(self, conds, row, tokens=(), faces=()):
        for i, cond in enumerate(conds):
            self.who[row + i] = round(float(cond[0, 0]), 3)
        return [self._choose(row + i, t, len(tokens) + 1) for i, t in enumerate(super().start(conds, row, tokens, faces))]

    def move(self, source, row, used):
        self.who[row] = self.who[source]
        super().move(source, row, used)

    def step(self, ids, faces, pos):
        self.passes.append((self.capacity, len(ids)))
        return [self._choose(i, t, p - COND + 2) for (i, t), p in zip(enumerate(super().step(ids, faces, pos)), pos)]


class Scene:
    """Objects whose samples end and cover as written: {name: [(tokens, cover), ...]} (tokens None: it never ends)."""

    def __init__(self, folder, script, positions=ROOM, rows=16):
        specs, meta = tiny_parts()
        self.script, self._reference, self._known = script, reference(folder, specs, meta), {}
        g = torch.Generator().manual_seed(7)
        self.conds, ends = {}, {}
        for i, (name, samples) in enumerate(script.items()):
            self.conds[name] = torch.randn(len(samples), COND, HIDDEN, generator=g)
            for k, (n, _) in enumerate(samples):
                self.conds[name][k, 0, 0] = mark = round(i + k / 100, 3)
                ends[mark] = n
        self.decoder = Scripted(Parts(specs, meta), rows=rows, positions=positions, capacities=CAPACITIES, ends=ends)

    def alone(self, name, k, n):
        """The first n tokens of a sample, written alone, with its end where the script says."""
        known = self._known.get((name, k), [])
        if len(known) < n:
            known = self._known[name, k] = self._reference.sample_tokens(self.conds[name][k], seed=None, max_new_tokens=n).tokens
        end = self.script[name][k][0]
        return known[:n] if end is None or n < end else known[:end - 1] + [od.EOS]

    def entry(self, name, budget_s=None):
        def covers(tokens):
            k = next(k for k in range(len(self.script[name])) if tokens[:8] == self.alone(name, k, 60)[:len(tokens[:8])])
            end, cover = self.script[name][k]
            return cover if tokens[-1] == od.EOS else cover * len(tokens) / (end or 100)
        return Entry(self.conds[name], covers, budget_s)

    def check(self, name, result, sample, tokens=None):
        """The object's mesh is this sample of its, and every token in it, shown or taken, is the one it writes alone."""
        assert result.sample == sample, (name, result)
        assert result.best == self.alone(name, sample, len(result.best))
        assert result.tokens == self.alone(name, 0, len(result.tokens))
        if tokens is not None:
            assert len(result.best) == tokens, (name, len(result.best))


def finish(engine, limit=2000):
    """Runs the engine empty: {key: result}."""
    out = {}
    for _ in range(limit):
        if not len(engine):
            return out
        out.update(engine.step())
    raise AssertionError(f"never empty: {engine.keys()}")


THREE = {"box": [(None, 0.4), (12, 1.0), (30, 1.0)], "lamp": [(20, 0.97), (None, 0.2), (26, 1.0)], "chair": [(50, 1.0), (40, 0.5), (None, 0.9)]}


# ------------------------------------------------------------------------------------------------- with room for all
def test_the_first_sample_that_ends_and_covers_the_cloud_wins(tmp_path):
    scene = Scene(tmp_path, THREE)
    engine = RaceEngine(scene.decoder, objects=4)
    assert engine.join("box", scene.entry("box")) is None
    assert scene.decoder.who[2] == 0.02 and len(engine.items()[0][1].tokens) == 1  # its three samples started together
    result = finish(engine)["box"]
    scene.check("box", result, sample=1, tokens=12)
    assert (result.samples, result.truncated, result.steps, result.rows_mean, result.rows_max) == (3, False, 11, 1.0, 1)
    assert len(result.tokens) == 12 and result.tokens != result.best                # what was shown is another sample


def test_objects_together_get_the_meshes_they_get_alone(tmp_path):
    scene = Scene(tmp_path, THREE)
    engine = RaceEngine(scene.decoder, objects=4)
    for name in THREE:
        engine.join(name, scene.entry(name))
        engine.step()                                                              # one after the other, as PassWorker does
    out = finish(engine)
    for name, sample, tokens in (("box", 1, 12), ("lamp", 0, 20), ("chair", 0, 50)):
        scene.check(name, out[name], sample, tokens)
        assert out[name].steps == tokens - 1 and not out[name].truncated           # nobody waited for a row
    assert out["box"].rows_max == 3 and 1 < out["chair"].rows_mean < 2
    assert max(n for _, n in scene.decoder.passes) == 9
    lengths = [c for c, _ in scene.decoder.passes]
    assert lengths == sorted(lengths) and set(lengths) == {16, 24, 40, 72}          # longer rows as they grow


def test_the_rules_of_the_race(tmp_path):
    """As one object at a time: nearly good waits as long again; without an end the sample that covers most; a limit."""
    scene = Scene(tmp_path, {"near": [(None, 0.5), (15, 0.85), (None, 0.2)], "better": [(None, 0.5), (15, 0.85), (25, 1.0)],
                             "worse": [(10, 0.3), (12, 0.7)], "endless": [(None, 0.2), (None, 0.9)]})
    engine = RaceEngine(scene.decoder, objects=4)
    for name in scene.script:
        engine.join(name, scene.entry(name), max_new_tokens=45)
    out = finish(engine)
    scene.check("near", out["near"], sample=1, tokens=15)
    assert out["near"].steps == 2 * 14 and not out["near"].truncated
    scene.check("better", out["better"], sample=2, tokens=25)
    scene.check("worse", out["worse"], sample=1, tokens=12)                         # all ended: the one that covers more
    scene.check("endless", out["endless"], sample=1, tokens=45)
    assert out["endless"].truncated and out["endless"].limit == 45


def test_a_cloud_without_faces_has_one_sample_and_takes_it(tmp_path):
    """No surface to draw several samples from, nothing to judge them by: the sequence as it ends."""
    scene = Scene(tmp_path, {"sphere": [(33, 0.0)]})
    engine = RaceEngine(scene.decoder, objects=2)
    engine.join("sphere", Entry(scene.conds["sphere"]))
    result = finish(engine)["sphere"]
    scene.check("sphere", result, sample=0, tokens=33)
    assert not result.truncated and result.samples == 1 and result.tokens is result.best


def test_an_object_leaves_and_the_others_do_not_notice(tmp_path):
    scene = Scene(tmp_path, THREE)
    engine = RaceEngine(scene.decoder, objects=3)
    for name in THREE:
        engine.join(name, scene.entry(name))
    assert engine.room() == 0
    for _ in range(5):
        engine.step()
    left = engine.drop("box")
    assert left.truncated and len(left.tokens) == 6 and left.tokens == scene.alone("box", 0, 6)
    out = finish(engine)
    assert set(out) == {"lamp", "chair"}
    scene.check("lamp", out["lamp"], 0, 20)
    scene.check("chair", out["chair"], 0, 50)


def test_when_its_time_is_over_an_object_takes_its_best_sample(tmp_path, monkeypatch):
    scene = Scene(tmp_path, THREE)
    now = [100.0]
    monkeypatch.setattr(race.time, "perf_counter", lambda: now[0])
    engine = RaceEngine(scene.decoder, objects=3)
    engine.join("lamp", scene.entry("lamp", budget_s=50))
    engine.join("chair", scene.entry("chair"))
    for _ in range(9):
        assert not engine.step()
    now[0] += 48.9                                                                 # one second before the 50 are over
    assert not engine.step()
    now[0] += 0.2
    (name, result), = engine.step()
    assert name == "lamp" and result.truncated
    scene.check("lamp", result, sample=0, tokens=11)                               # not one more pass
    scene.check("chair", finish(engine)["chair"], 0, 50)


# ----------------------------------------------------------------------------------------------------- with few rows
def test_with_few_rows_every_object_has_one_before_anyone_has_two(tmp_path):
    scene = Scene(tmp_path, THREE, positions=72)                                    # 4 rows of 16, 3 of 24, 1 of 40 or 72
    engine = RaceEngine(scene.decoder, objects=8)
    assert engine.objects == 4 and scene.decoder.rows(72) == 1
    engine.waiting = 2                                                             # the others are in the queue: they come first
    engine.join("box", scene.entry("box"))
    assert scene.decoder.who[0] == 0.0 and len(engine._rows) == 1
    engine.waiting = 1
    engine.join("lamp", scene.entry("lamp"))
    engine.waiting = 0
    engine.join("chair", scene.entry("chair"))
    for _ in range(PIECE):                                                          # nobody's second sample before their first pieces
        assert sorted(s.owner.key for s in engine._rows) == ["box", "chair", "lamp"]
        assert not engine.step()
    assert min(len(r.tokens) for _, r in engine.items()) > PIECE
    engine.step()
    assert sorted(s.owner.key for s in engine._rows) == ["box", "box", "chair", "lamp"] and scene.decoder.capacity == 16
    engine.step()
    assert sorted(s.owner.key for s in engine._rows) == ["box", "chair", "lamp"]    # rows of 24 now, and there are three
    out = finish(engine)
    scene.check("box", out["box"], 1, 12)
    scene.check("lamp", out["lamp"], 0, 20)
    assert max(n for c, n in scene.decoder.passes if c == 24) == 3 and (72, 1) in scene.decoder.passes


def test_a_sample_that_does_not_end_gives_its_row_to_another(tmp_path):
    """The box's first sample never ends: at the end of the rows (16) it waits, and the second one, which ends, is tried."""
    scene = Scene(tmp_path, {"box": [(None, 0.4), (9, 1.0)], "lamp": [(None, 0.1), (None, 0.2), (10, 0.96)]}, positions=2 * 16 + 40, rows=2)
    engine = RaceEngine(scene.decoder, objects=2)
    engine.waiting = 1
    engine.join("box", scene.entry("box"))
    engine.waiting = 0
    engine.join("lamp", scene.entry("lamp"))
    out = finish(engine)
    scene.check("box", out["box"], 1, 9)
    scene.check("lamp", out["lamp"], 2, 10)
    assert out["box"].samples == 2 and out["lamp"].samples == 3


@pytest.mark.parametrize("seed", range(8))
def test_whatever_happens_to_the_rows_the_tokens_are_the_same(tmp_path, seed):
    """Random scenes on random amounts of memory, objects that come and go at random moments."""
    import random

    rng = random.Random(seed)
    script = {f"o{i}": [(rng.choice([None, rng.randint(1, 66)]), rng.choice([0.3, 0.85, 1.0])) for _ in range(rng.randint(1, 4))]
              for i in range(5)}
    scene = Scene(tmp_path, script, positions=rng.choice([72, 100, 150, 300]), rows=rng.choice([3, 6, 20]))
    engine, queue, out = RaceEngine(scene.decoder, objects=rng.choice([2, 4, 8])), list(script), {}
    samples = []
    while queue or len(engine):
        if queue and engine.room() and rng.random() < 0.5:
            name, engine.waiting = queue.pop(0), len(queue)       # (after the pop)
            result = engine.join(name, scene.entry(name), max_new_tokens=66)
            if result is not None:
                out[name] = result
            else:
                samples += next(o for o in engine._objects if o.key == name).samples
        if len(engine):
            out.update(engine.step())
        assert len(engine._rows) <= scene.decoder.rows(scene.decoder.capacity)
        if len(engine) and rng.random() < 0.01:
            name = rng.choice(engine.keys())
            out[name] = engine.drop(name)
    assert set(out) == set(script)
    for s in samples:                                                              # the lost ones too, wherever they stopped
        assert s.tokens == scene.alone(s.owner.key, s.index, len(s.tokens)) and len(s.faces) == len(s.tokens)
    for name, result in out.items():
        ended = [(k, c) for k, (n, c) in enumerate(script[name]) if n is not None and c >= race.ENOUGH]
        assert result.truncated or script[name][result.sample][0] == len(result.best)
        assert not (ended and result.sample not in [k for k, _ in ended] and not result.truncated
                    and script[name][result.sample][1] < race.NEARLY and result.samples == len(script[name])
                    and len(result.best) >= 66)


# -------------------------------------------------------------------------------------------- behind the server's thread
def test_the_worker_runs_it_and_tells_the_first_samples_tokens(tmp_path):
    scene = Scene(tmp_path, THREE)
    worker, told = PassWorker(RaceEngine(scene.decoder, objects=2)), {name: [] for name in THREE}
    futures = {name: worker.submit(scene.entry(name), on_tokens=lambda ids, name=name: told[name].extend(ids)) for name in THREE}
    out = {name: f.result(timeout=60) for name, f in futures.items()}
    for name, sample, tokens in (("box", 1, 12), ("lamp", 0, 20), ("chair", 0, 50)):
        scene.check(name, out[name].result, sample, tokens)
        assert told[name] == out[name].result.tokens
    assert out["chair"].t_join > out["chair"].t_submit and out["chair"].result.rows_max == 2  # two places: it waited for one
    worker.close()


def test_who_does_not_listen_any_more_leaves_its_rows(tmp_path):
    scene = Scene(tmp_path, THREE)
    worker, heard = PassWorker(RaceEngine(scene.decoder, objects=3)), []

    def listen(ids):
        heard.extend(ids)
        return len(heard) < 5

    gone = worker.submit(scene.entry("chair"), on_tokens=listen)
    stays = worker.submit(scene.entry("lamp"))
    with pytest.raises(Cancelled):
        gone.result(timeout=60)
    scene.check("lamp", stays.result(timeout=60).result, 0, 20)
    worker.close()


def test_a_failed_pass_fails_its_objects_and_the_engine_goes_on(tmp_path, monkeypatch):
    scene = Scene(tmp_path, THREE)
    engine = RaceEngine(scene.decoder, objects=3)
    step, broken = scene.decoder.step, [True]

    def failing(*args):
        if broken and len(scene.decoder.passes) >= 6:
            broken.clear()
            raise RuntimeError("no memory left")
        return step(*args)

    monkeypatch.setattr(scene.decoder, "step", failing)
    worker = PassWorker(engine)
    first = [worker.submit(scene.entry(name)) for name in ("box", "chair")]
    for f in first:
        with pytest.raises(RuntimeError, match="no memory left"):
            f.result(timeout=60)
    scene.check("lamp", worker.submit(scene.entry("lamp")).result(timeout=60).result, 0, 20)
    worker.close()
    with pytest.raises(RuntimeError, match="closed"):
        worker.submit(scene.entry("lamp"))
