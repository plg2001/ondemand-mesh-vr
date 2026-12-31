"""Who makes the next decoder pass when there are more objects than places.

A pass carries a fixed number of objects (8 on the GT 1030). With several headsets on one Edge the places run out before the
time does (docs/stato_progetto.md, 0.34): whoever asks later sees nothing at all until somebody else's mesh is finished,
22 s with two headsets, although a pass more would give it its first piece. So an object can be set aside in the middle of
its mesh (mesh_wrappers.passes keeps its cache) and go on later, with the same tokens. Who goes first:

1. an object that has just arrived, for its first turn (TURN passes, or TURN_S seconds of them): its first piece appears at once;
2. in one place, the objects that have stood still for STILL_S, the longest first, TURN passes each: no mesh stops for long;
3. in all the others, the objects in order of arrival, so that as many as possible are finished in time;
4. after everybody else, those that a headset is making by itself meanwhile (``helped``: docs/superpowers/specs/2026-12-31-il-visore-aiuta-design.md).

Preemption at the level of a decoder pass is known from language models (FastServe, Andes, TokenFlow:
docs/stato_arte_molti_visori.md); 2 is for meshes, where what is on show is a piece of an object, not text still to be read.
Equal turns for everybody would be worse: every mesh would be finished late (benchmarks/edge_model.py computes both).

The same rule runs in the server (passes.PassEngine) and in the calculation of its queue (benchmarks/edge_model.py). It only
needs what it writes on a sequence itself: ``order``, ``turn`` (passes left in its turn) and ``shown`` (when it last grew); and
``helped``, which a sequence may not have.
"""
from __future__ import annotations

import itertools
from typing import Optional, Sequence

TURN = 5        # passes: about 0.3 s on the GT 1030; the first ones leave 5 triangles on show, of the 12-186 of a mesh
TURN_S = 0.25   # seconds, for the first turn: more passes on a faster GPU, about 25 on the RTX 3090, which leave 12-25 triangles
STILL_S = 3.0   # seconds


def _helped(s) -> bool:
    return getattr(s, "helped", False)


class Turns:
    def __init__(self, passes: Optional[int] = None, still_s: float = STILL_S):
        """passes: how many make a turn, whatever the GPU; None = TURN, and for the first one as many as TURN_S holds."""
        self.passes, self.still_s = passes, still_s
        self.pass_s = None  # how long a pass takes with every place taken: written by whoever makes them
        self._arrivals = itertools.count()
        self._round = None  # the sequence whose turn came because it stood still

    def joins(self, s, now: float) -> None:
        first = self.passes or max(TURN, int(TURN_S / self.pass_s) if self.pass_s else 0)
        s.order, s.turn, s.shown = next(self._arrivals), first, now

    def passed(self, s, now: float, passes: int = 1) -> None:
        """It has made a pass, or so many of them, the last at the time ``now``."""
        s.turn, s.shown = max(0, s.turn - passes), now

    def _line(self, s) -> tuple:
        return (3 if _helped(s) else 2 if not s.turn else 1 if s is self._round else 0), s.order

    def room(self, running: Sequence, rows: int) -> int:
        """How many can join now: in a free place, or in that of somebody who is not in its first turn."""
        return rows - sum(self._line(s)[0] == 0 for s in running)

    def last(self, running: Sequence):
        """Whose place a new one takes."""
        return max(running, key=self._line)

    def choose(self, running: Sequence, paused: Sequence, rows: int, now: float) -> list:
        """The sequences of the next pass, at most ``rows``."""
        everybody = [*running, *paused]
        if self._round is not None and (not self._round.turn or not any(s is self._round for s in everybody)):
            self._round = None
        if self._round is None and rows > 1:  # with one place only the first ones would never finish
            longest = min((s for s in paused if not _helped(s)), key=lambda s: s.shown, default=None)
            if longest is not None and now - longest.shown >= self.still_s:
                longest.turn, self._round = self.passes or TURN, longest
        return sorted(everybody, key=self._line)[:rows]
