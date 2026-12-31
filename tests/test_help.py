"""The headset helps when the Edge is full: it makes by itself an object that waits for its turn, and tells the server
(POST /help), which leaves that object for last. The real server over HTTP, with a scripted model."""
import asyncio
import csv
import io

import pytest

from benchmarks import headsets as hs
from live_edge import ScriptedModel, live, sketch_png
from test_sharing import CHAIR, ask, play


class Helped(ScriptedModel):
    """Notes, after every pass, whether the server says that the object is being made by its headset too."""
    helps = True

    def __init__(self, **options):
        super().__init__(**options)
        self.told = []

    def reconstruct_sketch(self, strokes, seed=0, on_tokens=None, on_start=None, helped=None):
        def listen(ids):
            self.told.append(helped())
            return on_tokens(ids)
        return super().reconstruct_sketch(strokes, seed, listen, on_start)


async def tell(client, base, who, state, after=0.0):
    await asyncio.sleep(after)
    return await client.post(f"{base}/help", params={"client": who, "state": state})


def test_the_model_knows_which_objects_a_headset_is_making():
    async def scenario(client, base):
        return await asyncio.gather(ask(client, base, client="a"), tell(client, base, "a", "on", 0.25), tell(client, base, "a", "off", 0.65))

    model = Helped(places=8, passes=10, pass_s=0.1)
    (answer, on, off), log, health = play(model, scenario)
    assert health["help"] is True and on.status_code == off.status_code == 200
    changes = [i for i in range(1, 10) if model.told[i] != model.told[i - 1]]
    assert len(changes) == 2 and changes[0] in (2, 3) and changes[1] in (5, 6, 7) and model.told[changes[0]]
    assert answer.done["tokens"] == 50 and log[0]["status"] == "ok"


def test_an_object_is_left_for_last_only_if_everybody_who_waits_makes_it():
    async def scenario(client, base):
        return await asyncio.gather(ask(client, base, client="a"), ask(client, base, client="b"), tell(client, base, "a", "on", 0.15),
                                    tell(client, base, "b", "on", 0.55))

    model = Helped(places=8, passes=10, pass_s=0.1)
    play(model, scenario)
    assert model.requests == 1 and not any(model.told[:4]) and all(model.told[6:])


def test_a_mesh_its_headset_has_finished_stops_and_is_no_error():
    async def scenario(client, base):
        async def headset():
            asking = asyncio.create_task(ask(client, base, client="a"))
            await tell(client, base, "a", "on", 0.2)
            answer = await tell(client, base, "a", "done", 0.2)
            asking.cancel()
            return answer
        return await asyncio.gather(headset(), ask(client, base, CHAIR, object_id="chair_01"))

    model = Helped(places=8, passes=10, pass_s=0.1)
    (told, chair), log, health = play(model, scenario)
    assert told.status_code == 200 and model.dropped == 1 and chair.done["tokens"] == 50
    mine = next(r for r in log if r["object_id"] == "box_01")
    assert mine["status"] == "by headset" and mine["detail"].startswith("finished on the headset, ") and health["requests_served"] == 1


@pytest.mark.parametrize("who, state, status", [("nobody", "on", 404), ("a", "perhaps", 422), ("", "on", 404)])
def test_help_for_a_request_the_server_does_not_have(who, state, status):
    async def scenario(client, base):
        return (await asyncio.gather(ask(client, base, client="a"), tell(client, base, who, state, 0.1)))[1]

    assert play(Helped(places=8, passes=5), scenario)[0].status_code == status


def test_a_model_without_turns_takes_no_help():
    async def scenario(client, base):
        return (await asyncio.gather(ask(client, base, client="a"), tell(client, base, "a", "on", 0.1)))[1]

    found, log, health = play(ScriptedModel(places=8, passes=5), scenario)
    assert health["help"] is False and found.status_code == 404 and log[0]["status"] == "ok"


# ----------------------------------------------------------------------------- simulated headsets that help
PACE = hs.Pace(start_s=0.1, token_s=0.0, pass_s=0.05)


def visit(model, *looks, pace=PACE):
    """One simulated headset that sees the objects of ``looks`` ((object, at)) and stays until every mesh is there."""
    log = io.StringIO()

    async def go(base):
        async with hs.connect(base, {o: sketch_png(n) for n, (o, _) in enumerate(looks)}) as edge:
            if pace:
                edge = await hs.with_help(edge, pace)
            rows = await hs.repeat(edge, hs.Tour("t", "GPU", "m", 0.0, tuple(hs.Look(o, at) for o, at in looks)))
            return {r["object"]: r for r in rows}, (await edge.client.get(f"{base}/requests?since=0")).text

    with live(model, share=False) as base:
        rows, log = asyncio.run(go(base))
    return rows, list(csv.DictReader(io.StringIO(log)))


class Stuck(Helped):
    """Every object but the first ``quick`` stands still after two passes, as when others have their turn."""
    def __init__(self, quick=1, still_s=3.0, **options):
        super().__init__(passes=10, pass_s=0.05, **options)
        self.quick, self.still_s = quick, still_s

    def reconstruct_sketch(self, *args, **options):
        self.pause = (2, 0.0 if self.requests < self.quick else self.still_s)
        return super().reconstruct_sketch(*args, **options)


def test_a_simulated_headset_finishes_an_object_left_half_way():
    """The first request is how it learns what the object takes. Two passes, a second of silence, 0.1 s to go on, eight passes."""
    rows, log = visit(Stuck(), ("a", 0.0))
    a = rows["a"]
    assert a["outcome"] == "done" and a["by"] == "headset" and 1.4 < a["mesh_s"] < 2.4 and a["first_s"] < 0.5
    assert log[-1]["status"] == "by headset"


def test_a_simulated_headset_leaves_the_object_to_an_edge_that_goes_past_it():
    rows, log = visit(Stuck(still_s=1.3), ("a", 0.0), pace=hs.Pace(start_s=0.1, token_s=0.0, pass_s=1.0))
    assert rows["a"]["outcome"] == "done" and not rows["a"].get("by") and rows["a"]["mesh_s"] < 2.6 and log[-1]["status"] == "ok"


def test_a_simulated_headset_makes_one_object_at_a_time():
    rows, _ = visit(Stuck(quick=2, places=8), ("a", 0.0), ("b", 0.0))
    first, second = sorted(rows.values(), key=lambda r: r["mesh_s"])
    assert first["by"] == second["by"] == "headset" and second["mesh_s"] - first["mesh_s"] > 0.35


def test_without_help_a_simulated_headset_waits():
    rows, log = visit(Stuck(quick=0), ("a", 0.0), pace=None)
    assert rows["a"]["mesh_s"] > 3 and not rows["a"].get("by") and log[-1]["status"] == "ok"


def test_a_server_without_help_is_not_helped():
    with pytest.raises(SystemExit, match="help"):
        visit(ScriptedModel(), ("a", 0.0))
