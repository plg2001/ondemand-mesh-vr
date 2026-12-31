"""Thousands of visits to one Edge, computed in seconds.

    python -m benchmarks.edge_model benchmarks/results/visori_gt1030_20261228 --room-s 60 120 240
    python -m benchmarks.edge_model benchmarks/results/visori_gt1030_20261228 --on "NVIDIA GeForce RTX 3090" --rows 12

A measure with the real server (benchmarks.headsets) lasts minutes and holds a handful of visits: with few headsets, the
waits depend on whether two of them happen to enter a room together. What the server does is regular, though: a pass of
the decoder takes a time that depends on how many objects it carries and on the longest sequence among them, and an object
always takes the same number of passes (greedy decoding). With both measured, its queue can be computed pass by pass
(serve()) for the same simulated headsets, with the same rules: also who makes the next pass is decided by the server's own
code (mesh_wrappers.turns), when the server measured had its objects take turns.

It is worth what it finds again: first it repeats the measure in the folder given, same headsets, same instants, object by
object; with --others N it also repeats it at N other moments, because in how many of them the Edge holds as many headsets says how
much of the measure was chance. Then it says how many headsets the Edge holds, from --visits visits for each number of them, one line
per --room-s, with passes as long as they were in the measure (--slower: another pace, 1 = the GPU on its own); if the objects took
turns, also how many it would hold without. With --on the same for another GPU whose passes were timed,
before any measure there: a forecast; also for the GPU of the measure, with other places in a pass (--rows) or other sizes of it
(--sizes). --per-room K: with so many people in every room, whose objects are made once for all of them (edge/sharing.py); by default as
many as in the measure, and also with a mesh for each, to see what sharing them is worth. With --sessions, instead, it repeats sessions of a real headset among simulated ones
(tools/quest/quest.py session --simulated N): what the real one waited, measured and computed, and, with --others N, what it
would have waited had it come at N other moments of the session.

Output, in the measure's folder: model.md and model.json (with --on forecast_<gpu>_<rows>, then the sizes the server measured did
not have; with either _per_room_<K...> when it is not the measure's; sessions with --sessions).
"""
from __future__ import annotations

import argparse
import csv
import heapq
import itertools
import json
import math
import statistics
import sys
from bisect import bisect_right
from collections import Counter, defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Callable, Iterable, Iterator, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "models")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from benchmarks.headsets import (LIMITS, QUEST, QUEST_2, SHARE, STILL_S, Look, Pace, Tour, _f, _paced_as, at_least, figures, group, held,  # noqa: E402
                                 in_a_pass, limit_cells, people, percent, read_tour, recorded_tours, rooms, spoken, still, text,
                                 tours_for, two_waits)
from benchmarks.passes_scene import RESULTS  # noqa: E402
from mesh_wrappers.turns import Turns  # noqa: E402

# The time of a pass on each GPU, measured on its own (benchmarks/pass_times.py)
PASS_TIMES = {"NVIDIA GeForce GT 1030": RESULTS / "passaggi_gt1030_20261229" / "passes.json",
              "NVIDIA GeForce RTX 3090": RESULTS / "visori_rtx3090_20261229" / "headset_passes" / "passes.json"}
GRAPHS = (1, 2, 4, 8, 16, 32, 64)  # objects the server has a CUDA graph for (mesh_wrappers.passes.BATCH_BUCKETS)
TIMED = 1024  # positions of the cache in those passes
START = 203   # positions a kept start fills: the sketch's 199, two ids and the bos, which is fed twice
SLOTS = 3     # positions of every object in a pass (mesh_wrappers.passes)
# Positions a pass could cover (mesh_wrappers.passes) in the servers measured before 29 December, whose /health does not say it
SIZES = {"NVIDIA GeForce GT 1030": (512, 1024, 1280), "NVIDIA GeForce RTX 3090": (512, 1024, 1536, 2048)}
JOIN_S = 0.005  # a sketch whose start is ready joins the others (README 9.3b)
# To move what an object has so far out of its place, or back: a fixed part, and one for every pass it has made. On the GT 1030,
# through the CPU, 18 us for each of its positions, which are 210 and then 2.4 a pass (4.1 ms with 210, 20.9 with 1200)
SWAP_S = {"NVIDIA GeForce GT 1030": (0.0038, 0.000043)}
SPARE_S = (0.0005, 0.0)  # inside a GPU with memory to spare. 1 ms on the GT 1030, whose memory is 20 times slower than the RTX 3090's
MOST = 400  # rooms tried, with somebody in them


@dataclass(frozen=True)
class EdgeModel:
    pass_s: dict[int, float]  # seconds of a pass over the first TIMED positions of the cache, by the objects it has room for
    passes: dict[str, int]    # that every object takes, once it has joined
    rows: int                 # objects in a pass, at most
    places: int               # requests a headset may have open
    join_s: float = JOIN_S
    turns: bool = False       # the objects take turns when they are more than the rows (mesh_wrappers.turns), else in order
    swap_s: tuple[float, float] = SPARE_S
    tokens: dict[str, int] = field(default_factory=dict)  # of every mesh: how far in the cache its sequence goes
    # {positions: {objects: times}}: a pass covers the cache as far as its longest sequence, for all of them, by sizes
    # (PassEngine.capacity_buckets); how many times as long as over TIMED positions it takes over each other size
    stretch: dict[int, dict[int, float]] = field(default_factory=dict)
    threads: int = 512        # requests open at a time in the server (edge.server.REQUEST_THREADS): the model knows of no others
    help: Optional[Pace] = None  # the headsets finish by themselves, at this pace, objects that wait for their turn
    share: bool = True        # one mesh for everybody who asks for the same object (edge/sharing.py)

    def cost(self, objects: int, positions: int = TIMED) -> float:
        n = min(n for n in self.pass_s if n >= objects)
        return self.pass_s[n] * (1.0 if positions == TIMED else self.stretch[positions][n])

    @property
    def sizes(self) -> list[int]:
        return sorted({TIMED, *self.stretch})

    def fits(self, name: str) -> list[float]:
        """For each of the sizes, how many passes an object makes before its sequence outgrows it. Its tokens not being known,
        every pass is as timed."""
        if name not in self.tokens:
            return [math.inf if size >= TIMED else 0 for size in self.sizes]
        each = self.tokens[name] / self.passes[name]
        return [math.ceil((size - START - SLOTS + 1) / each) for size in self.sizes[:-1]] + [math.inf]

    def slower(self, times: float) -> EdgeModel:
        return replace(self, pass_s={n: s * times for n, s in self.pass_s.items()})


def timed(path: Path) -> dict[tuple[int, int], float]:
    """Seconds of a pass by (objects, positions), from the measures of the decoder alone: pass_times.py's, or the CUDA graphs of
    paper/scripts/step_timing.py (over 1024 positions only)."""
    found = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(found, dict):
        return {(t["objects"], t["positions"]): t["ms"] / 1e3 for t in found["passes"]}
    return {(t["batch"], TIMED): t["wall_ms"] / 1e3 for t in found if t["label"].startswith("graph")}


def pass_times(path: Path, rows: int) -> dict[int, float]:
    """Over TIMED positions, for the numbers of objects the server captures a graph for with this many rows."""
    sizes = {n for n in GRAPHS if n < rows} | {rows}
    return {n: s for (n, positions), s in timed(path).items() if positions == TIMED and n in sizes}


def stretches(path: Path, rows: int) -> dict[int, dict[int, float]]:
    """EdgeModel.stretch: the same passes over the other sizes of the cache, if they were timed."""
    base, found = pass_times(path, rows), defaultdict(dict)
    for (n, positions), s in timed(path).items():
        if positions != TIMED and n in base:
            found[positions][n] = s / base[n]
    return dict(found)


def over(sizes: Iterable[int], known: dict[int, dict[int, float]]) -> dict[int, dict[int, float]]:
    """EdgeModel.stretch for the sizes that the passes of a server have: as known, or on the line between the nearest two that are,
    TIMED being one. None beyond the known ones: a sequence as long as that costs as over the last of them."""
    at = sorted({TIMED, *known})
    times = lambda positions, n: 1.0 if positions == TIMED else known[positions][n]  # noqa: E731
    found = {}
    for size in sorted(sizes):
        if size != TIMED and at[0] <= size <= at[-1]:
            low, high = max(p for p in at if p <= size), min(p for p in at if p >= size)
            share = (size - low) / (high - low) if high > low else 0.0
            found[size] = {n: times(low, n) + share * (times(high, n) - times(low, n)) for n in next(iter(known.values()))}
    return found


@dataclass(eq=False)
class _Job:
    """An object to make, or made, and who asked for it: (row, the network one way, when the server had the request)."""
    name: str
    left: int    # passes
    askers: list[tuple[dict, float, float]] = field(default_factory=list)
    made: int = 0
    grew: float = 0.0    # when it made its last pass
    since: float = 0.0   # paused: since when
    order: int = 0       # these three are written by Turns
    turn: int = 0
    shown: float = 0.0

    @property
    def wanted(self) -> bool:
        return any(row["outcome"] == "waiting" for row, _, _ in self.askers)

    @property
    def helped(self) -> bool:
        """Everybody who waits for it is making it with its own headset: the Edge leaves it for last (mesh_wrappers.turns)."""
        return self.wanted and all(row.get("helps") for row, _, _ in self.askers if row["outcome"] == "waiting")


def serve(edge: EdgeModel, walks: dict[int, Iterable[tuple[float, float, Tour]]], per_room: int = 1) -> list[dict]:
    """Every object seen by the headsets on their walks ({number: rooms()}), as benchmarks.headsets.Headset's rows. The
    server as in mesh_wrappers.passes.PassWorker: who has arrived joins between two passes, in order, while there is room, or
    with turns in the place of another, which is paused; who has left is dropped there. per_room: so many headsets are in the
    same rooms, whose objects are made once if the server shares them."""
    rows, events, order, jobs = [], [], itertools.count(), {}  # jobs: by group, room and object
    now, arrived, queue, active, paused = 0.0, deque(), deque(), [], []  # arrived: without a thread yet
    somebody_left = False
    turns = Turns() if edge.turns else None
    if turns:
        turns.pass_s = edge.cost(edge.rows)
    sizes, fits = edge.sizes, {name: edge.fits(name) for name in edge.passes}
    helping: dict[int, tuple] = {}  # by headset: the row, its object, when the headset makes its first pass, those made by then
    open_requests, asking = Counter(), defaultdict(deque)  # by headset; asking: seen, without a request yet

    def later(t: float, what: str, row: dict, half: float) -> None:
        heapq.heappush(events, (t, next(order), what, row, half))

    def free_a_place(headset: int, t: float) -> None:
        if asking[headset]:
            row, half = asking[headset].popleft()
            later(t + half, "arrives", row, half)
        else:
            open_requests[headset] -= 1

    def happens(t: float, what: str, row: dict, half: float) -> None:
        nonlocal somebody_left
        n = row["headset"]
        if what == "seen" and open_requests[n] < edge.places:
            open_requests[n] += 1
            later(t + half, "arrives", row, half)
        elif what == "seen":
            asking[n].append((row, half))
        elif row["outcome"] != "waiting":  # it has its mesh, or its wearer had left
            return
        elif what == "arrives":
            asks(t, row, half)
        elif what == "helped":
            if n not in helping or helping[n][0] is not row:  # the Edge had gone past it
                return
            ready = helping.pop(n)[2]
            row.update(outcome="done", mesh_s=t - row["seen_s"], by="headset", still_s=max(row["still_s"] or 0.0, ready - row["grew"]))
            somebody_left = True  # the Edge stops, if nobody else waits
            free_a_place(n, t)
        elif what == "piece":
            row["first_s"] = t - row["seen_s"]
        elif what == "mesh":
            row.update(outcome="done", mesh_s=t - row["seen_s"])
            free_a_place(n, t)
        elif what == "leaves":
            row["outcome"], somebody_left = "left", True
            if row["first_s"] is not None:
                row["still_s"] = max(row["still_s"] or 0.0, t - row["grew"])
            if (row, half) in asking[n]:
                asking[n].remove((row, half))
            else:
                free_a_place(n, t)

    def asks(t: float, row: dict, half: float) -> None:
        """The server has the request: another mesh to make, unless somebody still waits for the same one, or has it."""
        key = group(row["headset"], per_room), row["room"], row["object"]
        job = jobs.get(key)
        row["shared"] = edge.share and job is not None and (not job.left or job.wanted)
        if not row["shared"]:
            job = jobs[key] = _Job(row["object"], edge.passes[row["object"]])
            arrived.append(job)
        elif job.made:
            # the pieces made so far, at once; those of a pass that has yet to end (job.grew is its end) then, as everybody
            found = t if job.made > 1 or t >= job.grew else job.grew
            last = max(t, job.grew)
            row.update(grew=last + half, still_s=last - found)
            later(found + half, "piece", row, half)
            if not job.left:
                later(last + half, "mesh", row, half)
        job.askers.append((row, half, t))

    def help_out(t: float) -> None:
        """The app's rule: a headset stops when the Edge has gone past it, and when it makes nothing it takes the last object it asked
        for among those that have stood still for a second."""
        for n, (row, job, ready, made) in list(helping.items()):
            if row["outcome"] != "waiting" or job.made > made + max(0.0, t - ready) / edge.help.pass_s:
                row["helps"] = False
                del helping[n]
        found = {}
        for job in paused:
            for row, half, since in job.askers:
                n = row["headset"]
                if (n not in helping and row["outcome"] == "waiting" and "helps" not in row and t - max(job.grew, since) >= STILL_S - 1e-9
                        and (n not in found or since >= found[n][2])):
                    found[n] = row, job, since, half
        for n, (row, job, _, half) in found.items():
            row["helps"] = True
            tokens = edge.tokens.get(job.name, 0) * job.made / edge.passes[job.name]
            ready = t + edge.help.restart_s(tokens)
            helping[n] = row, job, ready, job.made
            later(ready + edge.help.pass_s * job.left, "helped", row, half)

    def next_help(t: float) -> float:
        """When a headset that makes nothing will have an object still for long enough."""
        return min((max(job.grew, since) + STILL_S for job in paused for row, _, since in job.askers
                    if row["outcome"] == "waiting" and "helps" not in row and row["headset"] not in helping), default=math.inf)

    for headset, walk in walks.items():
        for room, (start, end, tour) in enumerate(walk, 1):
            for look in tour.looks:
                if start + look.at_s >= 0:
                    rows.append({"headset": headset, "room": room, "tour": tour.session, "object": look.object,
                                 "seen_s": start + look.at_s, "outcome": "waiting", "first_s": None, "mesh_s": None,
                                 "still_s": None, "paused_s": 0.0, "pauses": 0, "shared": False})
                    later(start + look.at_s, "seen", rows[-1], tour.network_s / 2)
                    later(end, "leaves", rows[-1], tour.network_s / 2)

    def pause(job: _Job) -> None:
        nonlocal now
        active.remove(job)
        job.since, now = now, now + edge.swap_s[0] + edge.swap_s[1] * job.made
        job.askers[0][0]["pauses"] += 1
        paused.append(job)

    def go_on(job: _Job) -> None:
        nonlocal now
        paused.remove(job)
        now += edge.swap_s[0] + edge.swap_s[1] * job.made
        job.askers[0][0]["paused_s"] += now - job.since
        active.append(job)

    while events or arrived or queue or active or paused:
        if not (arrived or queue or active or paused):
            now = max(now, events[0][0])
        while events and events[0][0] <= now:
            t, _, what, row, half = heapq.heappop(events)
            happens(t, what, row, half)
        if somebody_left:
            active, paused, somebody_left = [job for job in active if job.wanted], [job for job in paused if job.wanted], False
        if arrived:
            queue = deque(job for job in queue if job.wanted)
            while arrived and len(queue) + len(active) + len(paused) < edge.threads:
                queue.append(arrived.popleft())
        while queue and (turns.room(active, edge.rows) if turns else edge.rows - len(active)):
            job = queue.popleft()
            if job.wanted:
                if len(active) == edge.rows:
                    pause(turns.last(active))
                now += edge.join_s
                active.append(job)
                if turns:
                    turns.joins(job, now)
        if paused:
            chosen = turns.choose(active, paused, edge.rows, now)
            for job in [job for job in active if job not in chosen]:
                pause(job)
            for job in [job for job in paused if job in chosen]:
                go_on(job)
        if edge.help:
            help_out(now)
        if not active:
            continue
        size = max(bisect_right(fits[job.name], job.made) for job in active)  # the longest sequence's
        pass_s = edge.cost(len(active), sizes[size])
        many = min(min(job.left, fits[job.name][size] - job.made) for job in active)
        if not all(job.made for job in active):
            many = 1
        elif events:  # as many passes as end before something happens, and the one in which it does
            many = min(many, max(1, math.ceil((events[0][0] - now) / pass_s)))
        if queue or paused:  # nor beyond the end of a turn, or of somebody's patience
            many = min([many, *(job.turn for job in active if job.turn)])
        unhelped = [job.shown for job in paused if not (edge.help and job.helped)]
        if unhelped:
            many = min(many, max(1, math.ceil((min(unhelped) + turns.still_s - now) / pass_s)))
        if edge.help and paused and (when := next_help(now)) < math.inf:
            many = min(many, max(1, math.ceil((when - now) / pass_s - 1e-9)))
        first, now = now + pass_s, now + many * pass_s
        if turns and len(active) == edge.rows:
            turns.pass_s = pass_s
        for job in active:
            for row, half, since in job.askers:
                if row["outcome"] != "waiting":
                    continue
                if job.made:
                    row["still_s"] = max(row["still_s"] or 0.0, first - max(job.grew, since))
                else:  # the kept start and one pass make a triangle
                    later(now + half, "piece", row, half)
                row["grew"] = now + half
                if job.left == many:
                    later(now + half, "mesh", row, half)
            job.left, job.made, job.grew = job.left - many, job.made + many, now
            if turns:
                turns.passed(job, now, many)
        active = [job for job in active if job.left]
    return rows


def compute(edge: EdgeModel, count: int, tours: Sequence[Tour], room_s: float, seed: int = 0, warm_s: float = 30.0,
            window_s: float = 300.0, together: bool = False, per_room: int = 1) -> dict:
    """benchmarks.headsets.measure without the server: the same headsets, the same instants, the same window."""
    end_s = warm_s + window_s
    last = end_s + 1.5 * room_s  # nobody waits longer than a room: until then the others go on
    walks = {n: itertools.takewhile(lambda room: room[0] < last, rooms(n, tours, room_s, seed, together, per_room))
             for n in range(1, count + 1)}
    return {"headsets": count, "window_s": window_s,
            "rows": [dict(r, measured=warm_s <= r["seen_s"] < end_s) for r in serve(edge, walks, per_room)]}


# ----------------------------------------------------------------------------- against the real server
def _pairs(real: Sequence[dict], mine: Sequence[dict]) -> list[tuple[dict, dict]]:
    key = lambda r: (int(r["headset"]), int(r["room"]), r["object"])  # noqa: E731
    computed = {key(r): r for r in mine}
    return [(r, computed[key(r)]) for r in real if r["measured"]]


def growing(row: dict) -> float:
    """How long a mesh took from its first piece to the last, without its pauses: all its passes but one. What came before the
    first piece may hold a wait that no log tells, for one of the server's threads."""
    return row["mesh_s"] - row["first_s"] - row["paused_s"]


def slowness(pairs: Callable[[float], Iterable[tuple[dict, dict]]]) -> float:
    """How many times longer than on their own the passes took (other programs on the same GPU), from how long the meshes were
    growing for who had them made. pairs(times): every object measured, and the same computed with passes so many times as long."""
    times = 1.0
    for _ in range(5):  # slower passes make the objects meet more often: again with them
        times *= statistics.median([growing(r) / growing(c) for r, c in pairs(times) if r["outcome"] == c["outcome"] == "done"
                                    and not (r.get("shared") or c.get("shared")) and growing(c) > 0] or [1.0])
    return times


def fit(edge: EdgeModel, real: Sequence[dict], count: int, tours: Sequence[Tour], **options) -> tuple[float, dict]:
    """The slowness of a measure, and the measure computed with it."""
    run = lambda times: compute(edge.slower(times), count, tours, **options)  # noqa: E731
    slow = slowness(lambda times: _pairs(real, run(times)["rows"]))
    return slow, run(slow)


def against(real: Sequence[dict], mine: Sequence[dict]) -> dict:
    """The objects measured with the real server and the same ones computed."""
    pairs = _pairs(real, mine)
    errors = [abs(r["mesh_s"] - c["mesh_s"]) for r, c in pairs if r["mesh_s"] is not None and c["mesh_s"] is not None]
    return {"objects": len(pairs), "same_outcome": sum(r["outcome"] == c["outcome"] for r, c in pairs),
            "error_s": statistics.median(errors) if errors else None}


def compared(edge: EdgeModel, count: int, real: Sequence[dict], tours: Sequence[Tour], **options) -> dict:
    """One number of headsets: as measured, and as computed."""
    slow, run = fit(edge, real, count, tours, **options)
    return {"headsets": count, "slower": slow, **against(real, run["rows"]), "real": figures(real, options["window_s"]),
            "model": figures(run["rows"], options["window_s"])}


def told(c: dict) -> str:
    s = lambda v, spec=".1f": "never" if v is None else f"{v:{spec}} s"  # noqa: E731
    return (f"{c['headsets']:3d} headsets: mesh {s(c['real']['mesh_s']['median'])} measured, {s(c['model']['mesh_s']['median'])} computed "
            f"(medians); {s(c['error_s'], '.2f')} apart per object, {c['same_outcome']}/{c['objects']} the same outcome; passes "
            f"{c['slower']:.2f} times as long as on their own")


def read_measure(folder: Path) -> tuple[dict, dict[int, list[dict]]]:
    """benchmarks.headsets' folder: what was asked for, and the objects of every number of headsets."""
    meta = json.loads((folder / "results.json").read_text(encoding="utf-8"))["meta"]
    runs: dict[int, list[dict]] = {}
    with (folder / "requests.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            runs.setdefault(int(r["run"]), []).append(
                {**r, "measured": r["measured"] == "1", "first_s": _f(r, "first_s"), "mesh_s": _f(r, "mesh_s"),
                 "still_s": _f(r, "still_s"), "paused_s": (_f(r, "paused_ms") or 0.0) / 1e3, "shared": r.get("shared") == "True"})
    return meta, runs


# ----------------------------------------------------------------------------- against a real headset
def read_session(folder: Path) -> tuple[dict, list[dict]]:
    """A session of a real headset among simulated ones: its session.json, and every request its server had, in order; those
    of the real one are ``measured``. The waits are the server's: from when it has the request (``t``), and the whole mesh
    without its accuracy, worked out afterwards."""
    found = []
    for name in ("edge_requests.csv", "simulated_requests.csv"):
        with (folder / name).open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                s = {k: None if _f(r, k) is None else _f(r, k) / 1e3 for k in ("server_ms", "quality_ms", "first_triangle_ms", "paused_ms")}
                done, ended = r["status"] == "ok", s["server_ms"] - (s["quality_ms"] or 0)
                found.append({"measured": name == "edge_requests.csv", "object": r["object_id"], "t": _f(r, "t_epoch"), "ended_s": ended,
                              "outcome": "done" if done else "left", "first_s": s["first_triangle_ms"],
                              "mesh_s": ended if done else None, "paused_s": s["paused_ms"] or 0.0})
    return json.loads((folder / "session.json").read_text(encoding="utf-8")), sorted(found, key=lambda r: r["t"])


def again(edge: EdgeModel, requests: Sequence[dict]) -> list[dict]:
    """The same requests at the same instants, computed: serve()'s rows, each request as if its headset had no other (how long
    that waited before asking is in the instant)."""
    began, never = requests[0]["t"], requests[-1]["t"] + 3600
    walks = {n: [(r["t"] - began, (never if r["outcome"] == "done" else r["t"] + r["ended_s"]) - began,
                  Tour("", "", "", 0.0, (Look(r["object"], 0.0),)))] for n, r in enumerate(requests)}
    return [dict(c, measured=r["measured"]) for r, c in zip(requests, sorted(serve(edge, walks), key=lambda c: c["headset"]))]


def elsewhere(edge: EdgeModel, requests: Sequence[dict], window: float, moments: int) -> dict:
    """The real headset's visit, ``window`` seconds long, at so many other moments of its session, from the first request of the
    others to their end: its same requests among their same ones, computed. How busy the Edge was when it came is chance."""
    mine, others = [r for r in requests if r["measured"]], [r for r in requests if not r["measured"]]
    began, last = others[0]["t"], max(r["t"] + r["ended_s"] for r in others) - window
    rows: list[dict] = []
    for n in range(moments):
        later = began + (last - began) * n / max(1, moments - 1) - mine[0]["t"]
        moved = sorted([dict(r, t=r["t"] + later) for r in mine] + others, key=lambda r: r["t"])
        rows += [r for r in again(edge, moved) if r["measured"]]
    return {"moments": moments, "slowest_s": max((r["mesh_s"] for r in rows if r["mesh_s"] is not None), default=None),
            **figures(rows, window * moments)}


def beside(edge: EdgeModel, folder: Path, others: int = 0) -> dict:
    """What the real headset of a session waited for its server: measured, computed, and computed had the server followed the
    other rule (``other``: in order instead of in turns, or the reverse) or, with ``others``, had it come at so many other
    moments (``elsewhere``)."""
    session, requests = read_session(folder)
    # a mesh finished by its headset is in the log as one that nobody waits for any more, from that moment
    edge = replace(edge, turns=bool(session["server"].get("turns")), help=None)
    slow = slowness(lambda times: zip(requests, again(edge.slower(times), requests)))
    edge = edge.slower(slow)
    mine, other = again(edge, requests), again(replace(edge, turns=not edge.turns), requests)
    both = [(r, c) for r, c in zip(requests, mine) if r["measured"] and r["outcome"] == c["outcome"] == "done"]
    window = max(r["t"] + r["ended_s"] for r in requests if r["measured"]) - min(r["t"] for r in requests if r["measured"])
    return {"session": folder.name, "gpu": session["server"].get("device_name"), "simulated": session["simulated"]["headsets"],
            "turns": edge.turns, "requests": len(requests), "slower": slow,
            "error_s": statistics.median(abs(r["mesh_s"] - c["mesh_s"]) for r, c in both),
            "worst_s": max(abs(r["mesh_s"] - c["mesh_s"]) for r, c in both),
            **{name: figures(rows, window) for name, rows in (("real", requests), ("model", mine), ("other", other))},
            **({"elsewhere": elsewhere(edge, requests, window, others)} if others else {})}


def capacity(edge: EdgeModel, tours: Sequence[Tour], room_s: float, visits: int, seed: int, per_room: int = 1) -> list[dict]:
    """More headsets each time (one room more, then a twentieth), until too few whole meshes are in time for every limit: beyond,
    the Edge serves nobody, even if it begins every mesh at once, as it does when the objects take turns."""
    found, used = [], 1  # rooms with somebody in them
    while used <= MOST:
        run = compute(edge, used * per_room, tours, room_s, seed, window_s=visits * room_s / used, per_room=per_room)
        found.append({"headsets": used * per_room, "figures": figures(run["rows"], run["window_s"])})
        if max(found[-1]["figures"]["in_time"][name] for name, (key, _, _) in LIMITS.items() if key == "mesh_s") < SHARE:
            break
        used += max(1, used // 20)
    return found


def other_measures(edge: EdgeModel, count: int, tours: Sequence[Tour], plan: dict, seeds: Iterable[int]) -> dict:
    """The same measure at other moments: in how many of them the Edge holds as many headsets, for every limit. How many happen to
    enter a room together is chance, and a few minutes hold a few of those waves."""
    shares = [figures(compute(edge, count, tours, **{**plan, "seed": seed})["rows"], plan["window_s"])["in_time"] for seed in seeds]
    return {"headsets": count, "measures": len(shares), "held": {name: sum(s[name] >= SHARE for s in shares) for name in LIMITS}}


def each_of(jobs: int, what: Callable, calls: Sequence[tuple[tuple, dict]]) -> Iterator:
    """what(*args, **options) for every (args, options), in order, in so many processes."""
    if jobs < 2:
        yield from (what(*args, **options) for args, options in calls)
        return
    with ProcessPoolExecutor(jobs) as pool:
        yield from (f.result() for f in [pool.submit(what, *args, **options) for args, options in calls])


# ----------------------------------------------------------------------------- what is written
def _figures_row(name: str, f: dict) -> str:
    return (f"| {name} | {f['objects']} | {two_waits(f['first_s'])} | {two_waits(f['mesh_s'])} | {still(f)} | "
            + limit_cells(lambda name, said: percent(f["in_time"][name])) + " |")


def _header() -> str:
    return ("Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | "
            + limit_cells(lambda name, said: said) + " |")


def write_sessions(folder: Path, gpu: str, found: Sequence[dict]) -> None:
    (folder / "sessions.json").write_text(json.dumps({"gpu": gpu, "sessions": found}, indent=2), encoding="utf-8")
    rule = lambda turns: "a turno" if turns else "in ordine"  # noqa: E731
    lines = [f"# Il visore vero tra quelli simulati, misurato e calcolato: {gpu}", "",
             "Sessioni con il Quest indossato e altri visori simulati sullo stesso Edge (`quest.py session --simulated N`): quanto ha "
             "aspettato il visore vero, poi lo stesso calcolato con le stesse richieste negli stessi istanti, anche con l'altra "
             "regola. Sono le attese viste dal server: senza la rete, e senza il tempo per misurare l'accuratezza.", "",
             f"| Visore vero | {_header()} Scarto mediano per oggetto [s] | Scarto massimo [s] | Durata dei passaggi |",
             "|" + "---|" * (10 + len(LIMITS))]
    for s in found:
        lines += [_figures_row(f"{s['session']}, {rule(s['turns'])}: server vero", s["real"]) + " | | |",
                  _figures_row("calcolato", s["model"]) + f" {text(s['error_s'], '.2f')} | {text(s['worst_s'], '.2f')} | {text(s['slower'], '.2f')}x |",
                  _figures_row(f"calcolato, {rule(not s['turns'])}", s["other"]) + " | | |"]
        if moved := s.get("elsewhere"):
            lines.append(_figures_row(f"calcolato, in altri {moved['moments']} momenti della sessione", moved) + " | | |")
    (folder / "sessions.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _moves(result: dict) -> str:
    """What a pause costs."""
    fixed, each = result["swap_s"]
    least, most = 1e3 * fixed, 1e3 * (fixed + each * max(result["passes"].values()))
    return (f" Mettere in pausa un oggetto, come riprenderlo, richiede {text(least)}" + (f"-{text(most)}" if most > least else "") + " ms, "
            + ("misurato." if result["gpu"] in SWAP_S else "stimato: resta nella memoria della scheda."))


def _longer(result: dict) -> str:
    """What the longest sequence of a pass does to it."""
    if not result.get("stretch"):
        return ""
    ends = lambda times: " e ".join(dict.fromkeys(text(t, ".2f") for t in (min(times.values()), max(times.values()))))  # noqa: E731
    return (f" Un passaggio copre la cache fino alla sequenza più lunga che porta, per tutti i suoi oggetti: questi tempi sono con {TIMED} "
            "posizioni; " + ", ".join(f"con {positions} posizioni dura " + ("tra " if len(set(times.values())) > 1 else "") + f"{ends(times)} volte tanto"
                                      + (" (interpolato)" if int(positions) in result["interpolated"] else "")
                                      for positions, times in sorted(result["stretch"].items(), key=lambda s: int(s[0]))) + ".")


def _paced(result: dict) -> str:
    """How long the passes of the visits computed are."""
    if text(result.get("slower", 1.0), ".2f") == text(1.0, ".2f"):
        return "Con la durata dei passaggi misurata a GPU libera: "
    return (f"Con passaggi lunghi {text(result['slower'], '.2f')} volte quelli misurati a GPU libera"
            + (", quanto lo sono stati con il server vero" if result["check"] else "") + ". A GPU libera: ")


def write(folder: Path, name: str, result: dict) -> None:
    (folder / f"{name}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    header = _header()
    lines = [f"# Quanti visori regge l'Edge, calcolato: {result['gpu']}, {result['rows']} posti", "",
             "Un passaggio del decoder dura quanto misurato per il numero di oggetti che porta, e ogni oggetto richiede sempre gli "
             "stessi passaggi: la coda del server si può calcolare, con gli stessi visori simulati e le stesse regole.", "",
             "Quando gli oggetti sono più dei posti fanno a turno (`mesh_wrappers/turns.py`): chi arriva ha subito il primo pezzo."
             + _moves(result) if result["turns"] else
             "Chi ha un posto lo tiene finché la sua mesh è finita, gli altri aspettano in coda.", "",
             f"Il server riceve {result.get('threads', EdgeModel.threads)} richieste alla volta: chi chiede oltre aspetta fuori, senza vedere niente.", "",
             *(["Quando un oggetto resta fermo a metà per un secondo, il visore che non sta generando va avanti da solo con l'ultimo che ha "
                "chiesto, nei tempi di un Quest 2 (" + _paced_as(result["help"]) + "); l'Edge lo lascia per ultimo, e chi finisce prima vince.", ""]
               if result.get("help") else []),
             "Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo.", ""]
    if result["check"]:
        lines += ["## Contro il server vero", "",
                  "Gli stessi visori negli stessi istanti: misurati con il server vero (`summary.md`), poi calcolati con i passaggi "
                  "lunghi quanto lo sono stati durante la misura (fra un passaggio e l'altro il server lavora, e altri programmi possono "
                  "usare la stessa GPU).", "",
                  f"| Visori | {header} Scarto mediano per oggetto [s] | Stesso esito | Durata dei passaggi |",
                  "|" + "---|" * (10 + len(LIMITS))]
    elif result["gpu"] == result["compared_on"]:
        lines += [f"**Previsione, non una misura**: su questa GPU il server vero è stato provato con {result.get('compared_rows', result['rows'])} posti, e lo stesso "
                  "calcolo ritrova quella misura (`model.md`).", ""]
    else:
        lines += [f"**Previsione, non una misura**: su questa GPU è stata misurata solo la durata dei passaggi. Lo stesso calcolo è "
                  f"stato confrontato con il server vero sulla {result['compared_on']} (`model.md`).", ""]
    for c in result["check"]:
        lines.append(_figures_row(f"{c['headsets']}, server vero", c["real"]) + " | | |")
        lines.append(_figures_row(f"{c['headsets']}, calcolato", c["model"]) +
                     f" {text(c['error_s'], '.2f')} | {c['same_outcome']} su {c['objects']} | x{text(c['slower'], '.2f')} |")
    if result.get("others"):
        lines += ["", f"Una misura di {text(result['window_s'], 'g')} s contiene poche ondate di visori che entrano in una stanza insieme: quante, è un caso. "
                  "La stessa misura in altri momenti, calcolata: in quante l'Edge regge tanti visori.", "",
                  f"| Visori | {limit_cells(lambda name, said: said)} |", "|" + "---|" * (1 + len(LIMITS))]
        lines += [f"| {o['headsets']} | " + limit_cells(lambda name, said: f"{o['held'][name]} su {o['measures']}") + " |" for o in result["others"]]
    shared = any(p.get("per_room", 1) > 1 for p in result["paces"])
    lines += ["", f"## In {result['visits']} visite", "",
              _paced(result) +
              ", ".join(f"{text(1e3 * s)} ms con {n}" for n, s in sorted(result["pass_s"].items())) + " oggetti." + _longer(result), "",
              f"Quanti visori regge l'Edge: finché almeno il {100 * SHARE:.0f}% degli oggetti arriva entro il limite, contato per ogni "
              "limite da solo. Il calcolo si ferma quando le mesh intere sono in ritardo per tutti i limiti; «almeno»: fin lì il primo "
              "pezzo era in tempo.", "",
              *(["Chi è nella stessa stanza entra ed esce insieme agli altri e guarda gli stessi oggetti, ognuno con i tempi di un altro giro "
                 "registrato. Mesh una per tutti: ognuna si genera una volta sola (`edge/sharing.py`); una a testa: il server la rifà per "
                 "ognuno (`--no-share`). Stanze diverse non hanno oggetti in comune. Le visite sono contate per stanza, i visori per "
                 "persona.", ""] if shared else []),
              f"| Tempo in una stanza [s] | {'Persone per stanza | Mesh | ' if shared else ''}Oggetti | Oggetti al minuto per visore | "
              f"{limit_cells(lambda name, said: said)} |", "|" + "---|" * (3 + 2 * shared + len(LIMITS))]
    rule = lambda p: "a turno, con l'aiuto dei visori" if p.get("help") else "a turno" if p["turns"] else "in ordine"  # noqa: E731

    def meshes(p: dict) -> str:
        return "–" if p["per_room"] == 1 else "una per tutti" if p["share"] else "una a testa"

    for p in result["paces"]:
        lines.append(f"| {text(p['room_s'], 'g')} | " + (f"{p['per_room']} | {meshes(p)} | " if shared else "") + f"{rule(p)} | "
                     f"{text(p['per_minute'])} | " +
                     limit_cells(lambda name, said: f"**{at_least(p['holds'][name], p['runs'][-1]['headsets'])}**") + " |")
    for p in result["paces"]:
        together = f" con {people(p['per_room'])}" + (f", una mesh {'per tutti' if p['share'] else 'a testa'}" if p["per_room"] > 1 else "") \
            if shared else ""
        lines += ["", f"Stanze da {text(p['room_s'], 'g')} s in media{together}, oggetti {rule(p)}:", "", f"| Visori | {header}",
                  "|" + "---|" * (7 + len(LIMITS))]
        lines += [_figures_row(str(r["headsets"]), r["figures"]) for r in p["runs"]]
    (folder / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("measure", type=Path, help="a folder of benchmarks.headsets (results.json, requests.csv)")
    ap.add_argument("--visits", type=int, default=2000, help="computed for every number of headsets (default 2000)")
    ap.add_argument("--room-s", type=float, nargs="+", default=None, help="mean times in a room (default: the measure's)")
    ap.add_argument("--per-room", type=int, nargs="+", default=None, metavar="K",
                    help="people in every room, who look at the same objects (default: as in the measure)")
    ap.add_argument("--seed", type=int, default=1, help="of the visits computed (the comparison has the measure's)")
    ap.add_argument("--passes", type=Path, default=None, help="the measured times of a pass (default: this GPU's, in results/)")
    ap.add_argument("--on", metavar="GPU", default=None, help="a forecast for another GPU: " + ", ".join(PASS_TIMES))
    ap.add_argument("--rows", type=int, default=None, help="with --on: objects in a pass there, at most (default: as measured)")
    ap.add_argument("--sizes", type=int, nargs="+", default=None, metavar="POSITIONS",
                    help="with --on: how far in the cache a pass can cover, if not as in the servers measured")
    ap.add_argument("--slower", type=float, default=None, metavar="TIMES",
                    help="passes of the visits so many times as long as on their own (default: as in the measure, the median of its "
                         "runs; 1 with --on)")
    ap.add_argument("--others", type=int, default=0, metavar="N",
                    help="also N other measures like this one, computed: in how many the Edge holds as many headsets; with --sessions, "
                         "the real headset's visit at N other moments of its session (default 0)")
    ap.add_argument("--sessions", type=Path, nargs="+", default=None, metavar="DIR",
                    help="sessions of a real headset among simulated ones (benchmarks/results/quest/...): only these, on this GPU")
    ap.add_argument("--help-from-headset", action="store_true",
                    help="also with headsets that finish by themselves the objects left half-way (default: as in the measure)")
    ap.add_argument("--jobs", type=int, default=1, help="processes that share the calculation (default 1)")
    args = ap.parse_args(argv)

    meta, measured = read_measure(args.measure)
    server = meta["server"]
    here, rows, turns = server.get("device_name"), in_a_pass(server), bool(server.get("turns"))
    each = int(server.get("max_batch") or 1) // rows  # how many times the objects of a pass a headset may ask for
    gpu, measured_rows, rows = args.on or here, rows, args.on and args.rows or rows
    if args.sizes and not args.on:
        ap.error("--sizes is for --on: the passes of the server measured had their own")
    if args.passes is None and gpu not in PASS_TIMES:
        ap.error(f"no measured times of a pass on {gpu}: give them with --passes")
    timings = args.passes or PASS_TIMES[gpu]
    pass_s, known = pass_times(timings, rows), stretches(timings, rows)
    if max(pass_s, default=0) < rows:
        ap.error(f"a pass with {rows} objects was never timed on {gpu}: up to {max(pass_s, default=0)}")
    usual = (server.get("sizes") if gpu == here else None) or SIZES.get(gpu) or [TIMED, *known]
    sizes = sorted(args.sizes or usual)
    stretch = over(sizes, known)
    # the first step is part of the start kept for every sketch
    passes = {r["object"]: int(r["steps"]) - 1 for run in measured.values() for r in run if r["steps"]}
    tokens = {r["object"]: int(r["tokens"]) for run in measured.values() for r in run if r.get("tokens")}
    edge = EdgeModel(pass_s, passes, rows, each * rows, turns=turns, swap_s=SWAP_S.get(gpu, SPARE_S), tokens=tokens, stretch=stretch,
                     help=Pace(**meta["help"]) if meta.get("help") else None,
                     share=bool(server.get("share", True)))  # the servers of before 30 December: one person per room, all the same
    if args.sessions:
        found = [beside(edge, folder, args.others) for folder in args.sessions]
        for s in found:
            if s["gpu"] != gpu:
                ap.error(f"{s['session']} was made with {s['gpu']}: its passes are not those of {gpu}")
            print(f"{s['session']}: the real headset's {s['real']['objects']} objects among {s['requests']} requests, the mesh {s['error_s']:.2f} s "
                  f"apart (median; at most {s['worst_s']:.2f}); passes {s['slower']:.2f} times as long as on their own")
            if moved := s.get("elsewhere"):
                slowest = "never" if moved["slowest_s"] is None else f"after {moved['slowest_s']:.1f} s"
                print(f"  the same visit at {moved['moments']} other moments of the session: the slowest mesh came {slowest}")
        write_sessions(args.measure, gpu, found)
        print(f"-> {args.measure / 'sessions'}.md")
        return 0
    tours = [read_tour(QUEST / name) for name in meta["tours"]] if gpu == here else tours_for(recorded_tours(), gpu)
    unknown = sorted({look.object for tour in tours for look in tour.looks} - set(passes))
    if unknown:
        ap.error(f"no mesh of {', '.join(unknown)} was finished in this measure, so the passes it takes are not known: measure for longer")

    checked, plan = [], {**{k: meta[k] for k in ("room_s", "seed", "warm_s", "window_s", "together")}, "per_room": meta.get("per_room", 1)}
    for c in each_of(args.jobs, compared, [((edge, count, real, tours), plan) for count, real in ({} if args.on else measured).items()]):
        checked.append(c)
        print(told(c), flush=True)
    paces, slower = [], args.slower or statistics.median([c["slower"] for c in checked] or [1.0])
    edge = edge.slower(slower)
    seeds = range(args.seed + 1, args.seed + 1 + args.others)  # neither the measure's nor the visits'
    others = [o for o in each_of(args.jobs, other_measures, [((edge, c["headsets"], tours, plan, seeds), {}) for c in checked if args.others])]
    # as the server was, and without what makes it hold more: the turns, or one mesh for everybody
    measured_help = edge.help
    if args.help_from_headset and not edge.help:
        if not edge.turns:
            ap.error("--help-from-headset: the objects of this server do not take turns")
        edge = replace(edge, help=QUEST_2)
    alone = replace(edge, help=None)
    in_order, for_each = replace(alone, turns=False, places=rows), replace(edge, share=False)
    rules = [(room_s, k, rule) for room_s in args.room_s or [meta["room_s"]] for k in args.per_room or [plan["per_room"]]
             for rule in [edge] + [alone] * bool(edge.help) + [in_order] * turns + [for_each] * (k > 1 and edge.share)]
    for (room_s, k, rule), runs in zip(rules, each_of(args.jobs, capacity, [((rule, tours, room_s, args.visits, args.seed, k), {})
                                                                            for room_s, k, rule in rules])):
        paces.append({"room_s": room_s, "per_room": k, "share": rule.share, "turns": rule.turns, "help": bool(rule.help),
                      "holds": held(runs), "runs": runs,
                      "per_minute": 60 * statistics.fmean(len(t.looks) for t in tours) / room_s})
        together = f" with {k} people, {'one mesh for all' if rule.share else 'a mesh for each'}" if k > 1 else ""
        helped = ", with the headsets' help" if rule.help else ""
        print(f"rooms of {room_s:g} s{together}, {'taking turns' if rule.turns else 'in order'}{helped}, headsets the Edge holds: " +
              spoken(lambda name: at_least(paces[-1]["holds"][name], runs[-1]["headsets"], "at least")), flush=True)
    another = args.per_room and args.per_room != [plan["per_room"]]
    name = "_".join([*(["forecast", gpu.removeprefix("NVIDIA GeForce ").lower().replace(" ", "_"), str(rows),
                        *(str(s) for s in stretch if s not in usual)] if args.on else ["model"]),
                     *(["per_room", *map(str, args.per_room)] if another else []), *(["help"] if edge.help and not measured_help else [])])
    write(args.measure, name, {"gpu": gpu, "compared_on": here, "compared_rows": measured_rows, "pass_s": pass_s, "sizes": sizes,
                               "stretch": stretch, "interpolated": [s for s in stretch if s not in known], "slower": slower,
                               "others": others, "window_s": meta["window_s"],
                               "passes": passes, "tokens": tokens, "rows": rows, "turns": turns, "threads": edge.threads,
                               "help": asdict(edge.help) if edge.help else None, "join_s": edge.join_s,
                               "swap_s": edge.swap_s, "tours": [t.session for t in tours],
                               "visits": args.visits, "seed": args.seed, "check": checked, "paces": paces})
    print(f"-> {args.measure / name}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
