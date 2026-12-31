"""Simulated headsets: how many can one Edge serve?

    python -m benchmarks.headsets --tours                    # the recorded visits they repeat
    python -m benchmarks.headsets --check                    # one of them against each recorded session of this Edge
    python -m benchmarks.headsets --headsets 1 2 3 4 6       # the waits as they grow
    python -m benchmarks.headsets --headsets 2 4 6 --per-room 2       # two people in every room, who look at the same objects
    python -m benchmarks.headsets --headsets 8 16 --url http://127.0.0.1:8000       # a server already running

A simulated headset is a client of the real server that behaves as the app on the Quest (class Headset): the same
requests, the same rules, the same instants. It draws nothing, and the server cannot tell the difference. The instants are
those at which every object entered the view of whoever wore the real headset, in the sessions of benchmarks/results/quest
(class Tour); it goes from room to room (rooms()) and in each repeats one of those visits, the meshes forgotten. How long
it stays, --room-s, is the one thing the sessions do not say: 120 s by default, a new object every 10 s.

With --per-room K the headsets go round K at a time: they enter a room together and leave it together, and each looks around as
in another of the visits. They ask for the same objects, whose meshes the server makes once (edge/sharing.py). Every room has
demo_room's drawings but stands for one with objects of its own: the headsets say which one they are in, and a mesh is shared only
there, never with another measure either.

Four things are asked of the Edge (LIMITS), each counted on its own: the first piece within 1 s, the whole mesh within 10,
20 and 30. It holds N headsets when 95% of the objects are in time. Every wait starts when the object enters the view, as
in the app. An object whose wearer leaves the room before its mesh is there never got it, and counts as late. A server that
takes turns (/health turns) shows a piece of everything at once and may then leave a mesh still for a while: still_s is the
longest time each one stood without a new piece, after its first.

Output: benchmarks/results/headsets_<timestamp>/ with summary.md, results.json, requests.csv (one row per object) and the
server's log; with --check check.md and check.json.

--until-stopped is what tools/quest/quest.py session --simulated N runs beside a real headset: N headsets at work until
their input is closed (or Enter), one row per object in simulated.csv.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import csv
import datetime as dt
import functools
import importlib.util
import io
import itertools
import json
import math
import random
import re
import shlex
import ssl
import statistics
import sys
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Callable, Iterable, Iterator, Optional, Sequence

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.passes_scene import RESULTS, SKETCHES, _f as text, scene_requests, start_server, wait_sketches  # noqa: E402
from benchmarks.quest_report import _f, _load  # noqa: E402

QUEST = RESULTS / "quest"
SERVER_ARGS = "--backend model --model meshinpainting --time-budget-s 300 --batch 8"  # the sessions'
ROOM_S = 120.0  # mean time in a room: of demo_room's 12 objects, a new one every 10 s
MIN_OBJECTS = 10  # a session with fewer says too little about how a room is looked at
MAX_UNASKED_S = 5.0  # an object in view that waited longer before being asked for: the app was waiting for the server
MIN_TOURS = 3

# The app's rules (PointCloudScene.cs, EdgeClient.cs)
AGENT = "sim-headset"  # User-Agent "sim-headset/03": the only thing that tells a simulated headset from a real one
HEALTH_EVERY_S = 5.0
SILENCE_S = 10.0  # a stream says something every second: without anything for this long the server is lost
WHOLE_S = 600.0  # the same for a mesh sent whole, at its end
RETRY_S, MAX_RETRY_S = 10.0, 300.0

# What a user can wait for: the first piece within 1 s, the whole mesh within 10 (Nielsen's limits, as in the paper; the
# others for Edges that need as long for one headset alone). {name: (which wait, its limit in seconds, said in a table)}
LIMITS = {"first": ("first_s", 1, "Primo pezzo entro 1 s"),
          **{str(s): ("mesh_s", s, f"Mesh intera entro {s} s") for s in (10, 20, 30)}}
SHARE = 0.95  # the Edge holds N headsets when this share of the objects is in time
WATCH_EVERY_S = 0.5  # how often the measure asks /health how full the Edge is
LATE_S = 0.1  # what the headsets add to the server's own time, for 95% of the meshes: beyond this it is this program that is slow


# ----------------------------------------------------------------------------- recorded visits
@dataclass(frozen=True)
class Look:
    """An object entering the wearer's view, and what the headset then measured (None: not in the logs)."""
    object: str
    at_s: float                        # after the first object of the visit
    first_s: Optional[float] = None    # its mesh's first piece, and the whole mesh, after it entered the view
    mesh_s: Optional[float] = None
    arrived_s: Optional[float] = None  # its request at the server, same origin as at_s
    tokens: Optional[int] = None


@dataclass(frozen=True)
class Tour:
    """A recorded visit to the room with a real headset, its objects in the order the app asked for them."""
    session: str
    gpu: str          # the Edge's, as /health says it
    model: str
    network_s: float  # what a request spends outside the server, there and back (median)
    looks: tuple[Look, ...]
    places: int = 1   # objects the server could make at a time (--batch)

    @property
    def span_s(self) -> float:
        return max(k.at_s for k in self.looks)


def read_tour(folder: Path) -> Optional[Tour]:
    """The visit of a headset session with the Edge (benchmarks/results/quest/<session>). None when it does not say when
    the objects were seen: too few of them, or some left waiting by the app before it asked for them (a server that makes
    one at a time: the clock of an object that leaves the view meanwhile starts again); or simulated headsets were there."""
    if not (folder / "session.json").exists():
        return None
    s = _load(folder)
    if s.offset is None or s.session.get("simulated"):
        return None
    events, rows = {}, {}
    for e in s.events:
        if e.get("source") == "edge":
            events.setdefault(e["object"], e)
    for r in s.server:
        if r.get("status") == "ok":
            rows.setdefault(r["object_id"], r)
    if len(events) < MIN_OBJECTS or max(_f(e, "waited_ms") or 0 for e in events.values()) > MAX_UNASKED_S * 1e3:
        return None
    seen = {o: s.clocks.app(e["timestamp"]) - s.offset - _f(e, "visible_to_mesh_ms") / 1e3 for o, e in events.items()}
    origin = min(seen.values())
    looks = []
    for o in sorted(seen, key=lambda o: seen[o] + (_f(events[o], "waited_ms") or 0) / 1e3):
        first, row = _f(events[o], "visible_to_first_ms"), rows.get(o)
        looks.append(Look(o, seen[o] - origin, first / 1e3 if first is not None else None,
                          _f(events[o], "visible_to_mesh_ms") / 1e3,
                          s.clocks.server(row) - origin if row else None,
                          int(_f(row, "tokens")) if row and _f(row, "tokens") else None))
    server = s.session.get("server") or {}
    network = [_f(r, "network_ms") for r in s.app if _f(r, "network_ms") is not None]
    return Tour(folder.name, server.get("device_name") or "?", server.get("model") or "?",
                statistics.median(network) / 1e3 if network else 0.0, tuple(looks), _places(s.session.get("server_args")))


def _places(server_args: Optional[str]) -> int:
    batch = re.search(r"--batch (\d+)", server_args or "")
    return int(batch.group(1)) if batch else 1


def recorded_tours(root: Path = QUEST) -> list[Tour]:
    """Every session that can be repeated, the oldest first."""
    return [t for t in map(read_tour, sorted(p for p in root.iterdir() if p.is_dir())) if t is not None]


def tours_for(tours: Sequence[Tour], gpu: Optional[str]) -> list[Tour]:
    """Those recorded with the same GPU, if they are enough: with meshes that come sooner one looks around faster."""
    same = [t for t in tours if t.gpu == gpu]
    return same if len(same) >= MIN_TOURS else list(tours)


# ----------------------------------------------------------------------------- from room to room
def group(number: int, per_room: int) -> int:
    """Headsets 1 to per_room walk together, then the next as many."""
    return (number - 1) // per_room + 1


def rooms(number: int, tours: Sequence[Tour], room_s: float = ROOM_S, seed: int = 0, together: bool = False,
          per_room: int = 1) -> Iterator[tuple[float, float, Tour]]:
    """The walk of headset ``number``, always the same for a seed: (start, end, visit) of one room after the other, in
    seconds. The visits come in turn, in an order of its own; it stays between half and one and a half times room_s, never
    less than the visit. At 0 it is already somewhere in its first room, or just entering (together: a class that puts the
    headsets on at the same moment). per_room: a group's headsets have the same starts and ends, each its own visit, as long as
    there are enough."""
    walk = f"{seed}/{group(number, per_room)}"
    rng = random.Random(walk)
    start, turn = None, []
    for room in itertools.count(1):
        turn = turn or rng.sample(list(tours), len(tours))
        visits = [turn.pop()]
        if per_room > 1:  # who is alone has the walk of every measure made before
            others = [t for t in tours if t is not visits[0]]
            visits += random.Random(f"{walk}/{room}").sample(others, min(len(others), per_room - 1))
        stay = max(room_s * rng.uniform(0.5, 1.5), *(t.span_s for t in visits))
        if start is None:
            start = 0.0 if together else -stay * rng.random()
        yield start, start + stay, visits[(number - 1) % per_room % len(visits)]
        start += stay


# ----------------------------------------------------------------------------- a headset
class FirstPiece:
    """When the tokens received make a whole triangle, what the app shows first: nine coordinates, the rest are special
    ids (mesh_wrappers.ondevice.StripDecoder, whose import takes torch and its memory)."""

    def __init__(self):
        self.missing = 9

    def add(self, ids: Sequence[int]) -> bool:
        """True once: with the tokens that complete it."""
        before = self.missing
        self.missing -= sum(3 <= t < 131 for t in ids)
        return before > 0 >= self.missing


class Clock:
    """Seconds since the measure began."""

    def __init__(self):
        self.t0 = time.perf_counter()

    def now(self) -> float:
        return time.perf_counter() - self.t0

    async def until(self, t: float) -> None:
        await asyncio.sleep(max(0.0, t - self.now()))


@dataclass(frozen=True)
class Pace:
    """How long a headset takes to go on by itself with a mesh the Edge has begun."""
    start_s: float  # the sketch's encoding, already there, through the decoder
    token_s: float  # then every token received
    pass_s: float   # and every pass of its own

    def restart_s(self, tokens: float) -> float:
        return self.start_s + self.token_s * tokens


QUEST_2 = Pace(1.65, 0.0105, 0.111)  # MeshInPainting on its CPU: quest/20261214_110459_wifi, reserve_events.csv
STILL_S = 1.0  # the app helps with an object that has stood still for so long after its last piece


@dataclass
class Edge:
    """The server as a headset sees it."""
    base: str
    health: dict
    bodies: dict[str, bytes]  # what the app sends for each object: its sketch's PNG, or its cloud
    client: httpx.AsyncClient
    path_s: float = 0.0  # what a request spends on the way from here, there and back: already part of the recorded trip
    pace: Optional[Pace] = None  # the headsets help a full Edge, at this pace
    takes: dict[str, tuple[int, int]] = field(default_factory=dict)  # with pace: the passes and the tokens of every object

    @property
    def places(self) -> int:
        return max(1, int(self.health.get("max_batch") or 1))


if importlib.util.find_spec("sniffio") is None:  # httpcore tries to import it for every request: Python searched the disk each time
    sys.modules["sniffio"] = None
tls = functools.lru_cache(ssl.create_default_context)  # one for all: reading its certificates takes longer than all the rest


def connections() -> httpx.AsyncClient:
    """Connections of its own, as every headset has: with those of hundreds together each request would look through them all."""
    limits = httpx.Limits(max_connections=None, max_keepalive_connections=None)
    return httpx.AsyncClient(limits=limits, timeout=SILENCE_S, trust_env=False, verify=tls())


@contextlib.asynccontextmanager
async def connect(base: str, bodies: Optional[dict[str, bytes]] = None, scene: str = "demo_room"):
    """bodies: None = the scene's, sketches or clouds, whichever the server takes."""
    async with connections() as client:
        trips = []
        for _ in range(5):
            t = time.perf_counter()
            health = (await client.get(f"{base}/health")).json()
            trips.append(time.perf_counter() - t)
        if bodies is None:
            bodies = scene_requests(SKETCHES / scene, "points" if health.get("input") == "points" else "sketch")
        yield Edge(base, health, bodies, client, statistics.median(trips))


async def with_help(edge: Edge, pace: Pace = QUEST_2) -> Edge:
    """The same Edge for headsets that help it. A simulated one makes no mesh: it waits for as long as the real one would take, which
    depends on the object; so each is asked for once before."""
    if not edge.health.get("help"):
        raise SystemExit("this server takes no help from the headsets (it needs MeshInPainting with --batch, and the turns)")
    takes, visit = {}, uuid.uuid4().hex[:8]
    for name, body in edge.bodies.items():
        answer = await edge.client.post(f"{edge.base}/reconstruct", content=body, timeout=WHOLE_S, params={
            "format": "sketch", "object_id": name, "room": f"{visit}/takes", "stream": 1}, headers={"User-Agent": f"{AGENT}/00"})
        done = json.loads(answer.text.splitlines()[-1])["done"]
        takes[name] = done["steps"] - 1, done["tokens"]  # the first step is part of the start kept for every sketch
    return replace(edge, pace=pace, takes=takes)


@dataclass(eq=False)
class _Request:
    """An object asked for, as whoever may finish it by itself sees it."""
    row: dict
    client: str              # its name for the server
    task: Optional[asyncio.Task] = None
    tokens: int = 0
    still: bool = False      # the server has said that it waits, after some pieces
    helped: bool = False     # the headset has taken it, once
    overtaken: Optional[asyncio.Event] = None  # set when the Edge goes past the headset, or the request ends
    limit: Optional[Callable[[], float]] = None  # how far the headset is, in tokens


class Headset:
    """One headset on its walk. It asks for an object when it enters the view, with at most /health max_batch requests
    open, reads the mesh while it is generated, asks again after a pause that grows if the server fails, and for /health
    now and then when it has nothing open. ``rows``: one per object seen, from the moment it was; its times are the
    app's, from that moment, not from the request (an Edge that cannot keep up does not hide who has yet to ask); grew_s is
    its last piece's, late_s what the request took beyond the server's own time: the way, and a program with too many headsets."""

    def __init__(self, number: int, edge: Edge, clock: Clock, on_end=None, walk: Optional[str] = None):
        """on_end(row): called when nothing more will happen to an object (outcome done, failed or left). walk: whoever goes
        through the same rooms says the same (None: nobody)."""
        self.number, self.edge, self.clock, self.on_end = number, edge, clock, on_end
        self.walk = walk or uuid.uuid4().hex[:8]
        self.rows: list[dict] = []
        self._agent = {"User-Agent": f"{AGENT}/{number:02d}"}
        self._places = asyncio.Semaphore(edge.places)
        self._open = 0
        self._requests: list[_Request] = []  # open, in order
        self._helping: Optional[asyncio.Task] = None

    async def run(self, plan: Iterable[tuple[float, Optional[float], Tour]]) -> None:
        """plan: (start, end, visit) of each room (rooms()). Whoever leaves a room drops the meshes still missing; end
        None: stays until they are all there."""
        async with connections() as self._client:
            health = asyncio.create_task(self._ask_health())
            try:
                for room, (start, end, tour) in enumerate(plan, 1):
                    looks = [asyncio.create_task(self._look(room, tour, k, start + k.at_s))
                             for k in tour.looks if start + k.at_s >= 0]
                    try:
                        await (asyncio.gather(*looks) if end is None else self.clock.until(end))
                    finally:
                        for look in looks:
                            look.cancel()
                        for result in await asyncio.gather(*looks, return_exceptions=True):
                            if isinstance(result, Exception):
                                raise result
            finally:
                health.cancel()
                if self._helping:
                    self._helping.cancel()

    async def _ask_health(self) -> None:
        while True:
            await asyncio.sleep(HEALTH_EVERY_S)
            if not self._open:
                with contextlib.suppress(httpx.HTTPError):
                    await self._client.get(f"{self.edge.base}/health", headers=self._agent)

    async def _look(self, room: int, tour: Tour, look: Look, seen_s: float) -> None:
        await self.clock.until(seen_s)
        row = {"headset": self.number, "room": room, "tour": tour.session, "object": look.object, "seen_s": round(seen_s, 3),
               "outcome": "waiting", "waited_s": None, "first_s": None, "mesh_s": None, "still_s": None}
        self.rows.append(row)
        pause = RETRY_S
        try:
            while True:
                async with self._places:
                    self._open += 1
                    if row["waited_s"] is None:
                        row["waited_s"] = max(0.0, round(self.clock.now() - seen_s, 3))
                    try:
                        again = await self._answer(row, tour.network_s)
                    finally:
                        self._open -= 1
                if not again:
                    break
                await asyncio.sleep(pause)
                pause = min(2 * pause, MAX_RETRY_S)
        except asyncio.CancelledError:
            if row["outcome"] == "waiting":  # not when the mesh had just come and the connection was being closed
                row.update(outcome="left", left_s=round(self.clock.now() - seen_s, 3))
                if row["first_s"] is not None:
                    row["still_s"] = max(row["still_s"], round(row["left_s"] - row["grew_s"], 3))
            raise
        finally:
            if self.on_end:
                self.on_end(row)

    async def _answer(self, row: dict, network_s: float) -> bool:
        """_ask, or the mesh finished by the headset before it."""
        if not self.edge.pace:
            return await self._ask(row, network_s)
        request = _Request(row, uuid.uuid4().hex[:12])
        self._requests.append(request)
        request.task = asyncio.create_task(self._ask(row, network_s, request))
        try:
            return await request.task
        except asyncio.CancelledError:
            if row.get("by") != "headset":
                raise
            return False
        finally:
            request.task.cancel()
            self._requests.remove(request)
            if request.overtaken:
                request.overtaken.set()

    def _look_for_work(self) -> None:
        """The app's rule: a headset that makes nothing takes the last object it asked for among those left half-way."""
        still = [r for r in self._requests if r.still and not r.helped and r.row["outcome"] == "waiting"]
        if still and (self._helping is None or self._helping.done()):
            self._helping = asyncio.create_task(self._help(still[-1]))
            self._helping.add_done_callback(lambda t: t.cancelled() or t.result() or self._look_for_work())

    async def _help(self, request: _Request) -> None:
        pace, row, began = self.edge.pace, request.row, self.clock.now()
        request.helped, request.overtaken = True, asyncio.Event()
        passes, tokens = self.edge.takes[row["object"]]
        received, each = request.tokens, tokens / passes
        restart_s = pace.restart_s(received)
        request.limit = lambda: received + max(0.0, self.clock.now() - began - restart_s) / pace.pass_s * each  # where the headset is
        tell = lambda state: self._client.post(f"{self.edge.base}/help", params={"client": request.client, "state": state},  # noqa: E731
                                               headers=self._agent)
        with contextlib.suppress(httpx.HTTPError):
            await tell("on")
        try:
            await asyncio.wait_for(request.overtaken.wait(), began + restart_s + (tokens - received) / each * pace.pass_s - self.clock.now())
        except asyncio.TimeoutError:
            now = round(self.clock.now() - row["seen_s"], 3)
            row.update(outcome="done", by="headset", mesh_s=now, still_s=max(row["still_s"], round(began + restart_s - row["seen_s"] - row["grew_s"], 3)))
            with contextlib.suppress(httpx.HTTPError):
                await tell("done")
            request.task.cancel()
        else:
            with contextlib.suppress(httpx.HTTPError):
                await tell("off")

    async def _ask(self, row: dict, network_s: float, request: Optional[_Request] = None) -> bool:
        """One request, from the app's asking to its end; True: the app would ask again."""
        edge, stream = self.edge, bool(self.edge.health.get("stream"))
        half = max(0.0, network_s - edge.path_s) / 2
        since = lambda: round(self.clock.now() + half - row["seen_s"], 3)  # noqa: E731  half there, half back
        await asyncio.sleep(half)
        sent, row["first_s"], row["still_s"] = self.clock.now(), None, None
        params = {"format": "xyz" if edge.health.get("input") == "points" else "sketch", "object_id": row["object"],
                  "room": f"{self.walk}/{row['room']}", **({"client": request.client} if request else {})}
        try:
            async with self._client.stream("POST", f"{edge.base}/reconstruct", params={**params, "stream": 1} if stream else params,
                                           content=edge.bodies[row["object"]], headers=self._agent,
                                           timeout=SILENCE_S if stream else WHOLE_S) as answer:
                if answer.status_code != 200:
                    return self._failed(row, answer.status_code, (await answer.aread()).decode("utf-8", "replace"))
                if not stream:
                    row["bytes_down"] = len(await answer.aread())
                    row.update(outcome="done", first_s=since(), triangles=int(answer.headers["X-Triangles"]),
                               shared="X-Shared" in answer.headers)
                    row["mesh_s"], row["still_s"] = row["first_s"], 0.0
                    return False
                piece, row["bytes_down"] = FirstPiece(), 0
                async for text in answer.aiter_lines():
                    line = json.loads(text)
                    row["bytes_down"] += len(text) + 1
                    if row["outcome"] == "done":  # by the headset, which is telling the server so
                        continue
                    if request and "t" in line:
                        request.tokens, request.still = request.tokens + len(line["t"]), False
                        if request.overtaken and request.tokens > request.limit():
                            request.overtaken.set()
                    elif request and "wait" in line and request.tokens:
                        request.still = True
                        self._look_for_work()
                    if "t" in line:
                        now = since()
                        if row["first_s"] is not None:
                            row["still_s"] = max(row["still_s"], round(now - row["grew_s"], 3))
                        elif piece.add(line["t"]):
                            row["first_s"], row["still_s"] = now, 0.0
                        row["grew_s"] = now
                    elif "error" in line:
                        return self._failed(row, line["status"], line["error"])
                    elif "done" in line:
                        done = line["done"]
                        row.update(outcome="done", mesh_s=since(), **{k: done.get(k) for k in (
                            "tokens", "triangles", "steps", "batch_max", "queue_ms", "server_ms", "first_triangle_ms", "paused_ms",
                            "pauses", "shared")})
                        row["late_s"] = round(self.clock.now() - sent - done["server_ms"] / 1e3, 3)
                        if row["first_s"] is None:  # not made of pieces a triangle could be recognised in
                            row["first_s"], row["still_s"] = row["mesh_s"], 0.0
                        return False
        except httpx.HTTPError as e:
            return self._failed(row, 0, f"{type(e).__name__}: {e}")
        return self._failed(row, 0, "the answer ended before the mesh")

    @staticmethod
    def _failed(row: dict, status: int, detail: str) -> bool:
        """SceneObject.Failure: a lost connection and the server's errors are asked again; not a time budget spent (504:
        the same object would fail again) nor a refusal (4xx)."""
        again = status == 0 or status >= 500 and status != 504
        row.update(status=status, detail=detail[:200], first_s=None, still_s=None)
        if not again:
            row["outcome"] = "failed"
        return again


def crowd(edge: Edge, clock: Clock, count: int, tours: Sequence[Tour], room_s: float, seed: int, together: bool, per_room: int,
          on_end=None) -> tuple[list[Headset], list[asyncio.Task]]:
    """``count`` headsets on their walks, in rooms where nobody has been before."""
    visit = uuid.uuid4().hex[:8]
    headsets = [Headset(n, edge, clock, on_end, walk=f"{visit}/{group(n, per_room)}") for n in range(1, count + 1)]
    return headsets, [asyncio.create_task(h.run(rooms(h.number, tours, room_s, seed, together, per_room))) for h in headsets]


async def repeat(edge: Edge, tour: Tour) -> list[dict]:
    """One headset that repeats a recorded visit once, until every mesh is there: its rows."""
    headset = Headset(1, edge, Clock())
    await headset.run([(0.0, None, tour)])
    return headset.rows


# ----------------------------------------------------------------------------- the measure
async def measure(edge: Edge, count: int, tours: Sequence[Tour], room_s: float = ROOM_S, seed: int = 0,
                  warm_s: float = 30.0, window_s: float = 300.0, together: bool = False, per_room: int = 1) -> dict:
    """``count`` headsets at work. Measured are the objects seen in window_s seconds, after warm_s to fill the Edge; the
    headsets go on until the last of those has its mesh or its wearer has left, so that all wait among the same number."""
    clock, end_s, full, cpu, states = Clock(), warm_s + window_s, [], None, []
    headsets, walks = crowd(edge, clock, count, tours, room_s, seed, together, per_room)
    rows = lambda: [r for h in headsets for r in h.rows]  # noqa: E731
    inside = lambda r: warm_s <= r["seen_s"] < end_s  # noqa: E731

    async def watch() -> None:
        nonlocal cpu
        await clock.until(warm_s)
        began = time.process_time()
        while clock.now() < end_s:
            with contextlib.suppress(httpx.HTTPError):
                health = (await edge.client.get(f"{edge.base}/health")).json()
                full.append((health.get("generating") or 0, health.get("waiting") or 0))
                states.append((health["server_time"], health.get("cpu_s")))
            await asyncio.sleep(WATCH_EVERY_S)
        cpu = (time.process_time() - began) / window_s

    try:
        await watch()
        while any(inside(r) and r["outcome"] == "waiting" for r in rows()):
            for walk in walks:
                if walk.done():  # they never end by themselves: something went wrong
                    walk.result()
            await asyncio.sleep(0.1)
    finally:
        for walk in walks:
            walk.cancel()
        await asyncio.gather(*walks, return_exceptions=True)
    return {"headsets": count, "window_s": window_s, "rows": [dict(r, measured=inside(r)) for r in rows()],
            "late_s": percentile([r["late_s"] for r in rows() if inside(r) and r.get("late_s") is not None], 0.95),
            "generating": statistics.fmean(g for g, _ in full) if full else None,
            "waiting": statistics.fmean(w for _, w in full) if full else None,
            "idle": sum(g == 0 for g, _ in full) / len(full) if full else None,
            # shares of one core: the server's, as /health says it (does its program hold it back, not the GPU?), and all
            # the headsets' together (a load that comes from a program that lags is not the one planned)
            "server_cpu": _cpu_share(states), "client_cpu": cpu}


def _cpu_share(states: Sequence[tuple[float, Optional[float]]]) -> Optional[float]:
    """From /health's (server_time, cpu_s): of one core, between the first and the last. None: an older server."""
    if len(states) < 2 or states[0][1] is None:
        return None
    (t0, cpu0), (t1, cpu1) = states[0], states[-1]
    return (cpu1 - cpu0) / (t1 - t0)


def percentile(values: Sequence[Optional[float]], share: float) -> Optional[float]:
    """The wait that this share of the objects does not exceed (nearest rank). None among the values: never came; as the
    answer: so many never came that there is none."""
    ranked = sorted(math.inf if v is None else v for v in values)
    value = ranked[max(0, math.ceil(round(share * len(ranked), 9)) - 1)] if ranked else math.inf
    return None if math.isinf(value) else value


def figures(rows: Sequence[dict], window_s: float) -> dict:
    """The waits of the objects measured."""
    rows = [r for r in rows if r["measured"]]
    done = lambda outcome: sum(r["outcome"] == outcome for r in rows)  # noqa: E731
    share = lambda test: sum(map(test, rows)) / len(rows) if rows else None  # noqa: E731
    waits = lambda key, rows=rows: {"median": percentile([r[key] for r in rows], 0.5),  # noqa: E731
                                    "p95": percentile([r[key] for r in rows], 0.95)}
    return {"objects": len(rows), "done": done("done"), "left": done("left"), "failed": done("failed"),
            "first_s": waits("first_s"), "mesh_s": waits("mesh_s"),
            "still_s": waits("still_s", [r for r in rows if r.get("still_s") is not None]),  # of those that had begun to grow
            "in_time": {name: share(lambda r: r[key] is not None and r[key] <= limit) for name, (key, limit, _) in LIMITS.items()},
            "by_headset": share(lambda r: r.get("by") == "headset"),  # finished there, the Edge being full
            "shared": share(lambda r: bool(r.get("shared"))),  # somebody else had asked for the same mesh before
            "per_minute": done("done") * 60 / window_s}


def holds(shares: Iterable[tuple[int, float]], wanted: float = SHARE) -> int:
    """How many headsets the Edge holds, from (headsets, share of the objects in time): the most before the first number
    that is too many."""
    most = 0
    for count, share in sorted(shares):
        if share < wanted:
            break
        most = count
    return most


# ----------------------------------------------------------------------------- is it like the real one?
def compare(tour: Tour, rows: Sequence[dict]) -> dict:
    """A recorded visit and its repetition by a simulated headset (rows with arrived_s, when the server got the request,
    whatever its clock's zero): how far apart are the instants the server was asked, the tokens and the waits."""
    mine = {r["object"]: r for r in rows if r["mesh_s"] is not None and r["arrived_s"] is not None}
    pairs = [(k, mine[k.object]) for k in tour.looks if k.object in mine and k.arrived_s is not None]
    k0, r0 = pairs[0]
    objects = [{"object": k.object, "asked_s": (k.arrived_s - k0.arrived_s, r["arrived_s"] - r0["arrived_s"]),
                "tokens": (k.tokens, r.get("tokens")), "first_s": (k.first_s, r["first_s"]), "mesh_s": (k.mesh_s, r["mesh_s"]),
                "at_s": k.at_s} for k, r in pairs]
    median = lambda key: tuple(statistics.median(o[key][i] for o in objects) for i in (0, 1))  # noqa: E731
    return {"session": tour.session, "objects": objects,
            "arrival_error_s": max(abs(o["asked_s"][0] - o["asked_s"][1]) for o in objects),
            "same_tokens": sum(o["tokens"][0] == o["tokens"][1] for o in objects),
            "first_s": median("first_s"), "mesh_s": median("mesh_s"),
            "mesh_error_s": statistics.median(abs(o["mesh_s"][0] - o["mesh_s"][1]) for o in objects),
            "room_s": tuple(max(o["at_s"] + o["mesh_s"][i] for o in objects) for i in (0, 1))}


async def check(edge: Edge, tours: Sequence[Tour]) -> list[dict]:
    """Each visit repeated by one simulated headset, alone with the server, and compared with the recording."""
    found = []
    for tour in tours:
        since = (await edge.client.get(f"{edge.base}/health")).json()["server_time"]
        rows = await repeat(edge, tour)
        log = csv.DictReader(io.StringIO((await edge.client.get(f"{edge.base}/requests?since={since}")).text))
        arrived = {r["object_id"]: float(r["t_epoch"]) for r in log if (r.get("user_agent") or "").startswith(AGENT)}
        c = compare(tour, [dict(r, arrived_s=arrived.get(r["object"])) for r in rows])
        found.append(c)
        print(f"{tour.session}: requests at most {c['arrival_error_s']:.2f} s off, {c['same_tokens']}/{len(tour.looks)} with the "
              f"same tokens; mesh {c['mesh_s'][0]:.1f} s recorded, {c['mesh_s'][1]:.1f} repeated (medians)", flush=True)
    return found


# ----------------------------------------------------------------------------- what is written
ROW_FIELDS = ["headset", "room", "tour", "object", "seen_s", "waited_s", "first_s", "mesh_s", "still_s", "outcome", "left_s",
              "status", "tokens", "triangles", "steps", "batch_max", "queue_ms", "server_ms", "first_triangle_ms", "paused_ms",
              "pauses", "bytes_down", "shared", "late_s", "by"]


def people(per_room: int) -> str:
    return "una persona" if per_room == 1 else f"{per_room} persone"


def _visits(tours: Sequence[Tour]) -> str:
    gpus = sorted({t.gpu for t in tours})
    return f"{len(tours)} giri registrati con il Quest e {' o '.join(gpus)}"


def in_a_pass(health: dict) -> int:
    """Objects the server makes at a time: /health rows, or max_batch, the same number before the turns."""
    return int(health.get("rows") or health.get("max_batch") or 1)


def _server_line(meta: dict) -> str:
    h = meta["server"]
    return (f"Server: `{meta['server_args']}`, {h.get('model_display', h.get('model'))} su {h.get('device_name')}, fino a "
            f"{in_a_pass(h)} oggetti insieme" + (", a turno quando sono di più." if h.get("turns") else "."))


def held(runs: Sequence[dict]) -> dict[str, int]:
    """What is asked of the Edge, one thing at a time: up to how many headsets it does it."""
    return {name: holds((r["headsets"], r["figures"]["in_time"][name] or 0) for r in runs) for name in LIMITS}


def at_least(count: int, tried: int, said: str = "almeno") -> str:
    """So many headsets; or more, when not even the highest number tried was too many."""
    return f"{said} {count}" if count == tried else str(count)


def limit_cells(cell) -> str:
    """One cell of a table for each thing asked: cell(name, how it is said)."""
    return " | ".join(cell(name, said) for name, (_, _, said) in LIMITS.items())


def spoken(value) -> str:
    """What is asked of the Edge, for the console: value(name) of each."""
    return ", ".join(f"{value(name)} ({'first piece' if key == 'first_s' else 'mesh'} within {limit} s)"
                     for name, (key, limit, _) in LIMITS.items())


def percent(share: Optional[float]) -> str:
    return "–" if share is None else f"{100 * share:.0f}%"


def wait(seconds: Optional[float]) -> str:
    return "mai" if seconds is None else text(seconds, ".2f" if seconds < 1 else ".1f")


def two_waits(waits: dict) -> str:
    """Median and 95%, two cells of a table."""
    return " | ".join(map(wait, waits.values()))


def still(f: dict) -> str:
    """How long a mesh stands still after its first piece (95%), a cell; a measure made before 28 December does not say."""
    return wait(f["still_s"]["p95"]) if f.get("still_s") and f["still_s"]["p95"] is not None else "–"


def _paced_as(pace: dict) -> str:
    return (f"{text(pace['start_s'], '.2f')} s per ripartire, più {text(1e3 * pace['token_s'])} ms per ogni token ricevuto e "
            f"{text(1e3 * pace['pass_s'], '.0f')} ms per ogni passaggio")


def write_measure(out: Path, meta: dict, runs: list[dict]) -> dict:
    """results.json, requests.csv and summary.md, after every number of headsets: what is measured is never lost."""
    most, tried = held(runs), max(r["headsets"] for r in runs)
    result = {"meta": meta, "holds": most, "runs": [{k: v for k, v in r.items() if k != "rows"} for r in runs]}
    (out / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    with (out / "requests.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["run", "measured", *ROW_FIELDS], extrasaction="ignore")
        w.writeheader()
        for r in runs:
            w.writerows({**row, "run": r["headsets"], "measured": int(row["measured"])} for row in r["rows"])
    per_room, helping = meta.get("per_room", 1), bool(meta.get("help"))
    late = ", ".join(f"con {r['headsets']} visori ({text(r['late_s'])} s)" for r in runs if (r.get("late_s") or 0) > LATE_S)
    lines = [f"# Quanti visori regge l'Edge: {meta['server'].get('model_display', meta['server'].get('model'))} su "
             f"{meta['server'].get('device_name')}", "", _server_line(meta), "",
             f"Ogni visore simulato manda al server vero le richieste dell'app, negli istanti in cui gli oggetti sono entrati "
             f"nella vista di chi portava il Quest ({meta['visits']}). Passa da una stanza all'altra: "
             f"{text(meta['room_s'], 'g')} s in media in ognuna, tra {text(meta['room_s'] / 2, 'g')} e "
             f"{text(meta['room_s'] * 1.5, 'g')}. Si misurano gli oggetti entrati nella vista in {text(meta['window_s'], 'g')} s, "
             f"dopo {text(meta['warm_s'], 'g')} s di avvio.", "",
             *([f"In ogni stanza ci sono **{people(per_room)}**: entrano ed escono insieme e ognuna si guarda intorno come in un altro "
                "giro. " + ("La mesh di un oggetto si genera una volta per tutte; stanze diverse non hanno oggetti in comune."
                            if meta["server"].get("share") else "Il server genera una mesh a testa (`--no-share`)."), ""]
               if per_room > 1 else []),
             *(["I visori **aiutano l'Edge pieno**: quando un loro oggetto resta fermo a metà per un secondo, il visore va avanti da solo con "
                f"l'ultimo che ha chiesto, uno alla volta, e chi finisce prima vince. Quello simulato aspetta quanto ci mette un Quest 2: "
                f"{_paced_as(meta['help'])}.", ""] if helping else []),
             f"I tempi partono dall'ingresso dell'oggetto nella vista. L'Edge regge N visori quando almeno il {100 * SHARE:.0f}% "
             "degli oggetti arriva entro il limite, contato per ogni limite da solo.", "",
             f"| | {limit_cells(lambda name, said: said)} |", "|" + "---|" * (1 + len(LIMITS)),
             f"| Visori che l'Edge regge | {limit_cells(lambda name, said: f'**{at_least(most[name], tried)}**')} |", "",
             *(["«Almeno»: non si è provato un numero di visori di troppo.", ""] if tried in most.values() else []),
             *([f"**Da non usare: {late} il programma che li simula era in ritardo sui loro tempi**, cioè il carico non era quello "
                "previsto. Per questo PC sono troppi.", ""] if late else []),
             "| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | "
             f"{limit_cells(lambda name, said: said)} | Mesh al minuto | Oggetti in corso | In coda | Mai arrivate |"
             + (" Già chieste da un altro |" if per_room > 1 else "") + (" Finite dal visore |" if helping else ""),
             "|" + "---|" * (11 + len(LIMITS) + (per_room > 1) + helping)]
    for r in runs:
        f = r["figures"]
        lines.append(f"| {r['headsets']} | {f['objects']} | {two_waits(f['first_s'])} | {two_waits(f['mesh_s'])} | {still(f)} | "
                     f"{limit_cells(lambda name, said: percent(f['in_time'][name]))} | {text(f['per_minute'])} | "
                     f"{text(r['generating'])} | {text(r['waiting'])} | {f['left'] + f['failed']} |"
                     + (f" {percent(f['shared'])} |" if per_room > 1 else "") + (f" {percent(f['by_headset'])} |" if helping else ""))
    lines += ["", "Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo. Oggetti in corso (anche quelli in "
              "pausa mentre tocca ad altri) e in coda: media delle letture di `/health` durante la misura. Mai arrivate: chi guardava "
              "ha cambiato stanza prima, o il server ha rinunciato. Processore, al massimo, in parti di un core: il server "
              f"{percent(max(r['server_cpu'] or 0 for r in runs) or None)}, i visori simulati tutti insieme "
              f"{percent(max(r['client_cpu'] or 0 for r in runs) or None)}."]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result


def write_check(out: Path, meta: dict, found: list[dict]) -> None:
    (out / "check.json").write_text(json.dumps({"meta": meta, "sessions": found}, indent=2), encoding="utf-8")
    two = lambda pair, spec=".1f": f"{text(pair[0], spec)} / {text(pair[1], spec)}"  # noqa: E731
    lines = ["# Un visore simulato contro quello vero", "", _server_line(meta), "",
             "Lo stesso giro, prima con il Quest indossato (la sessione registrata), poi ripetuto da un visore simulato da solo "
             "con il server. In ogni coppia: vero / simulato. I tempi partono dall'ingresso dell'oggetto nella vista.", "",
             "| Sessione | Oggetti | Scarto massimo tra le richieste [s] | Stessi token | Primo pezzo, mediana [s] | Mesh intera, "
             "mediana [s] | Scarto mediano per oggetto [s] | Stanza completa [s] |", "|---|---|---|---|---|---|---|---|"]
    for c in found:
        lines.append(f"| {c['session']} | {len(c['objects'])} | {text(c['arrival_error_s'], '.2f')} | {c['same_tokens']} | "
                     f"{two(c['first_s'], '.2f')} | {two(c['mesh_s'])} | {text(c['mesh_error_s'])} | {two(c['room_s'])} |")
    every = [o for c in found for o in c["objects"]]
    if every:
        middle = lambda key: tuple(statistics.median(o[key][i] for o in every) for i in (0, 1))  # noqa: E731
        lines += ["", f"Tutti i {len(every)} oggetti insieme: primo pezzo {two(middle('first_s'), '.2f')} s, mesh intera "
                  f"{two(middle('mesh_s'))} s (mediane)."]
    (out / "check.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# ----------------------------------------------------------------------------- the commands
async def grow(edge: Edge, args, tours: Sequence[Tour], meta: dict, out: Path) -> None:
    runs = []
    for count in args.headsets:
        run = await measure(edge, count, tours, args.room_s, args.seed, args.warm_s, args.window_s, args.together, args.per_room)
        run["figures"] = f = figures(run["rows"], run["window_s"])
        runs.append(run)
        result = write_measure(out, meta, runs)
        show = lambda w: " / ".join("never" if v is None else f"{v:.2f}" for v in w.values())  # noqa: E731
        print(f"{count:3d} headsets: {f['objects']} objects; first piece {show(f['first_s'])} s, mesh {show(f['mesh_s'])} s, still "
              f"{show(f['still_s'])} s (median / 95%); in time " + spoken(lambda name: f"{100 * (f['in_time'][name] or 0):.0f}%"), flush=True)
        if (run["late_s"] or 0) > LATE_S:
            print(f"    WARNING: these headsets were {run['late_s']:.1f} s late themselves, this PC cannot simulate so many: do not use it", flush=True)
        deadline = time.time() + 60  # the next number starts with an empty server
        while time.time() < deadline:
            health = (await edge.client.get(f"{edge.base}/health")).json()
            if not health.get("generating") and not health.get("waiting"):
                break
            await asyncio.sleep(0.2)
    tried = max(r["headsets"] for r in result["runs"])
    print("headsets the Edge holds: " + spoken(lambda name: at_least(result["holds"][name], tried, "at least")))


async def accompany(edge: Edge, args, tours: Sequence[Tour], out: Path) -> None:
    """Headsets at work beside a real one, until the input is closed or gets a line. simulated.csv has every object as
    soon as its mesh is there; those in progress at the end are left out."""
    stop, loop, clock = asyncio.Event(), asyncio.get_running_loop(), Clock()
    started, seen = time.time(), []

    def wait_for_the_end() -> None:
        with contextlib.suppress(OSError, ValueError, AttributeError):
            sys.stdin.buffer.readline()
        with contextlib.suppress(RuntimeError):  # already over
            loop.call_soon_threadsafe(stop.set)

    with (out / "simulated.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["seen_epoch", *ROW_FIELDS], extrasaction="ignore")
        w.writeheader()

        def write(row: dict) -> None:
            if not stop.is_set():
                w.writerow({"seen_epoch": f"{started + row['seen_s']:.3f}", **row})
                f.flush()
                seen.append(row)

        _, walks = crowd(edge, clock, args.headsets[0], tours, args.room_s, args.seed, args.together, args.per_room, on_end=write)
        threading.Thread(target=wait_for_the_end, daemon=True).start()
        print(f"[simulated] {len(walks)} headsets at work, a room of about {args.room_s:g} s each"
              + (f", {args.per_room} in every room" if args.per_room > 1 else ""), flush=True)
        ended = asyncio.create_task(stop.wait())
        await asyncio.wait([ended, *walks], return_when=asyncio.FIRST_COMPLETED)  # a walk never ends by itself
        broken = [t.exception() for t in walks if t.done() and not t.cancelled()]
        stop.set()
        for walk in walks:
            walk.cancel()
        await asyncio.gather(*walks, return_exceptions=True)
    print(f"[simulated] {len(seen)} objects served or given up", flush=True)
    if broken:
        raise broken[0]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = ap.add_mutually_exclusive_group()
    what.add_argument("--tours", action="store_true", help="list the recorded visits")
    what.add_argument("--check", action="store_true",
                      help="one simulated headset against each session recorded with this GPU, model and --batch")
    what.add_argument("--until-stopped", action="store_true",
                      help="only put the headsets to work, until the input is closed or gets a line (quest.py session --simulated)")
    ap.add_argument("--headsets", type=int, nargs="+", default=[1, 2, 3, 4], help="how many, one measure each (default 1 2 3 4)")
    ap.add_argument("--room-s", type=float, default=ROOM_S,
                    help=f"mean time in a room, between half and one and a half times as much (default {ROOM_S:g})")
    ap.add_argument("--per-room", type=int, default=1, metavar="K",
                    help="so many headsets go through the same rooms together, and look at the same objects (default 1)")
    ap.add_argument("--help-from-headset", action="store_true",
                    help="when the Edge is full every headset goes on by itself with an object left half-way, as the app does, in the times of a Quest 2")
    ap.add_argument("--together", action="store_true", help="they all enter their first room at the same moment")
    ap.add_argument("--window-s", type=float, default=300, help="how long the objects seen are measured (default 300)")
    ap.add_argument("--warm-s", type=float, default=30, help="how long the headsets work before that (default 30)")
    ap.add_argument("--seed", type=int, default=0, help="another order of the visits and of the times in a room")
    ap.add_argument("--url", default=None, help="a server already running, instead of starting one with --server-args")
    ap.add_argument("--server-args", default=SERVER_ARGS)
    ap.add_argument("--port", type=int, default=8014)
    ap.add_argument("--scene", default="demo_room")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    if args.per_room < 1:
        ap.error("--per-room: at least 1")

    every = recorded_tours()
    if args.tours:
        for t in every:
            print(f"{t.session}  {len(t.looks)} objects in {t.span_s:4.1f} s  network {1e3 * t.network_s:3.0f} ms  {t.model} --batch "
                  f"{t.places}, {t.gpu}")
        return 0
    out = args.out or RESULTS / f"headsets_{dt.datetime.now():%Y%m%d_%H%M%S}"
    out.mkdir(parents=True, exist_ok=True)
    base = args.url.rstrip("/") if args.url else f"http://127.0.0.1:{args.port}"
    proc = None if args.url else start_server(shlex.split(args.server_args), args.port, args.scene, out, meshes=False)

    async def go() -> int:
        async with connect(base, scene=args.scene) as edge:
            if args.help_from_headset:
                edge = await with_help(edge)
            tours = tours_for(every, edge.health.get("device_name"))
            meta = {"server_args": args.server_args if proc else base, "tours": [t.session for t in tours],
                    "visits": _visits(tours), "room_s": args.room_s, "window_s": args.window_s, "warm_s": args.warm_s,
                    "together": args.together, "per_room": args.per_room, "seed": args.seed, "help": asdict(edge.pace) if edge.pace else None,
                    "started": dt.datetime.now().isoformat(timespec="seconds"),
                    "server": {k: v for k, v in edge.health.items() if k not in ("steps", "facts")}}
            if args.until_stopped:
                await accompany(edge, args, tours, out)
            elif args.check:
                places = _places(args.server_args) if proc else edge.places
                same = [t for t in every if (t.gpu, t.model, t.places) ==
                        (edge.health.get("device_name"), edge.health.get("model"), places)]
                if not same:
                    print(f"no session recorded with {edge.health.get('model')} --batch {places} on {edge.health.get('device_name')}")
                    return 1
                write_check(out, meta, await check(edge, same))
            else:
                await grow(edge, args, tours, meta, out)
        return 0

    try:
        wait_sketches(base)
        code = asyncio.run(go())
    finally:
        if proc is not None:
            proc.terminate()
            proc.wait(60)
    print(f"-> {out}")
    return code


if __name__ == "__main__":
    sys.exit(main())
