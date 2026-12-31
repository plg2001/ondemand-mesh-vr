"""One mesh for everybody who asks for the same object.

Two headsets that look at the same chair send the same drawing, and the model makes the same tokens of it: it is asked once, and
every request gets its own copy of the lines. Who asks while the mesh is being made gets the tokens made so far at once, then
follows with the others; who asks later gets it whole. A mesh goes on for as long as somebody waits for it; an error is
everybody's, and is not kept: who asks again has the mesh made again.

Everything happens in the server's event loop, so there is nothing to lock: only Making.on_tokens and on_start are called by the
model's thread. A request that follows another one's mesh holds none of the server's threads (server.REQUEST_THREADS).
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import time
from collections import OrderedDict
from dataclasses import dataclass, field, replace
from typing import Awaitable, Callable, Hashable, Optional

from edge.reconstruction import Reconstruction

KEPT = 1000  # finished meshes: the last ones asked for
GPU_WORK = ("encoder_s", "prefill_s", "decode_s", "paused_s", "pauses", "waited_ms")  # Reconstruction.info: what a mesh took


def json_line(what: dict) -> str:
    return json.dumps(what) + "\n"


class Client:
    """A request for a mesh. With stream it is told the tokens, one JSON object per line."""

    def __init__(self, request_id: str, stream: bool = False):
        self.id, self.stream, self.asked = request_id, stream, time.perf_counter()
        self.helps = self.finished = False  # its headset is making the mesh too, or has finished it
        self._lines: list[str] = []
        self._news, self._over = asyncio.Event(), False

    def tell(self, line: str) -> None:
        if self.stream:
            self._lines.append(line)
            self._news.set()

    def over(self) -> None:
        self._over = True
        self._news.set()

    async def lines(self, silence_s: float) -> Optional[str]:
        """The lines not taken yet, all together, as soon as there is one; "" after so many seconds without any; None when the
        mesh is finished, or has failed, and there are no others."""
        if not self._lines and not self._over:
            self._news.clear()
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(silence_s):
                    await self._news.wait()
        if not self._lines and self._over:
            return None
        lines, self._lines = "".join(self._lines), []
        return lines


@dataclass
class Made:
    """A finished mesh: the backend's answer, its .glb, and when (perf_counter) the model was asked and the .glb was ready."""

    rec: Reconstruction
    glb: bytes
    began: float
    export_ms: float
    ready: float = field(default_factory=time.perf_counter)

    def seen_by(self, client: Client) -> "Made":
        """The same mesh for a request that did not have it made: how long it waited itself, and none of the GPU's work, which
        is counted once, for the request that did."""
        info = {k: v for k, v in self.rec.info.items() if k not in GPU_WORK}
        info["queue_ms"] = 0.0
        if info.get("first_triangle_s") is not None:
            info["first_triangle_s"] = max(0.0, self.began + info["first_triangle_s"] - client.asked)
        waited_ms = max(0.0, self.ready - client.asked) * 1e3
        timings = {"preprocess": 0.0, "inference": waited_ms, "postprocess": 0.0}
        return replace(self, rec=replace(self.rec, timings_ms=timings, info=info), export_ms=0.0)


class Making:
    """A mesh on its way, or finished (``end``: Made, or the error), and the requests that wait for it."""

    def __init__(self, key: Hashable, maker: str):
        self.key, self.maker = key, maker  # maker: the request that had it made
        self.start: Optional[dict] = None  # what the tokens are, or the seed they come from: a new one begins them again
        self.ids: list[int] = []  # the tokens so far
        self.clients: list[Client] = []
        self.wanted = True
        self.accuracy: dict[str, asyncio.Future] = {}  # by object id: measured once, not for every request
        self.task: Optional[asyncio.Task] = None
        self._loop = asyncio.get_running_loop()
        self.end: asyncio.Future = self._loop.create_future()

    # ---- the model's thread
    def on_tokens(self, ids: list) -> bool:
        """New tokens; without tokens, only: does anybody still want this mesh?"""
        if ids and self.wanted:
            self._loop.call_soon_threadsafe(self._tokens, ids)
        return self.wanted

    def helped(self) -> bool:
        """Everybody who waits for the mesh is making it by themselves too: the model may leave it for last."""
        clients = list(self.clients)
        return bool(clients) and all(c.helps for c in clients)

    def on_start(self, what: dict) -> None:
        self._loop.call_soon_threadsafe(self._begin, what)

    # ---- the event loop
    def _tokens(self, ids: list) -> None:
        self.ids += ids
        self._tell({"t": ids})

    def _begin(self, what: dict) -> None:
        self.start, self.ids = what, []
        self._tell({"start": what})

    def _tell(self, what: dict) -> None:
        line = json_line(what)
        for client in self.clients:
            client.tell(line)

    def join(self, client: Client) -> None:
        if self.start is not None:
            client.tell(json_line({"start": self.start}))
        if self.ids:
            client.tell(json_line({"t": self.ids}))
        if self.end.done():
            client.over()
        else:
            self.clients.append(client)


class Shared:
    """The meshes on their way and the last ``kept`` finished, by what they are made of."""

    def __init__(self, kept: int):
        self._kept = kept
        self._running: dict[Hashable, Making] = {}
        self._finished: OrderedDict[Hashable, Making] = OrderedDict()

    def join(self, key: Hashable, client: Client, make: Callable[[Making], Awaitable[Made]]) -> Making:
        """The mesh of ``key`` for this client: on its way or finished for somebody else, or else made now, by ``make``."""
        making = self._running.get(key) or self._finished.get(key)
        if making is None:
            making = self._running[key] = Making(key, client.id)
            making.task = asyncio.create_task(self._run(making, make))
        elif key in self._finished:
            self._finished.move_to_end(key)
        making.join(client)
        return making

    def leave(self, making: Making, client: Client) -> None:
        """The client is gone. A mesh that nobody waits for any more stops at the model's next pass."""
        if client in making.clients:
            making.clients.remove(client)
        if not making.clients and not making.end.done():
            making.wanted = False
            self._running.pop(making.key, None)

    async def _run(self, making: Making, make: Callable[[Making], Awaitable[Made]]) -> None:
        try:
            making.end.set_result(await make(making))
        except Exception as e:
            making.end.set_exception(e)
            making.end.exception()  # read: everybody may have left, and asyncio would complain that nobody did
        if self._running.get(making.key) is making:  # not one that everybody left: another may have taken its place
            del self._running[making.key]
            if making.end.exception() is None:
                self._finished[making.key] = making
                while len(self._finished) > self._kept:
                    self._finished.popitem(last=False)
        clients, making.clients = making.clients, []
        for client in clients:
            client.over()
