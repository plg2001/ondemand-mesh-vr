"""Several objects per decoder pass, each in several samples: MeshAnything V2 with ``--batch N``.

One object at a time, its samples race in the authors' generate() and the first good one is the mesh (race.py). Here the
objects in view race together, on the rows of a RowDecoder (row_decoder.py): a pass costs almost the same whatever it
carries. The rules of the race are the same, and so is the mesh as long as every sample has its row: they start together and
the first that ends and covers the cloud wins.

Who has a row (``_plan``, asked before every pass). The memory is so many positions: many short rows, or fewer and longer ones
as the sequences grow. In this order:
1. as many objects as possible, each with one sample at least. A sequence that reaches the end of the rows goes on in longer
   ones when that leaves no object without; else it waits and its object tries another sample: a sequence that does not end is
   more often lost than long;
2. who has a row keeps it. When the rows become fewer, the samples that cover most of the cloud do;
3. the rows left go to more samples, to the object that has fewest first. A start stops the others (0.3 s on the GT 1030, as
   six passes): it waits until no object is waiting and each has written its first triangle.
A sample that gave its row away keeps its tokens: when there is room again it goes on from them, fed to the decoder a block at
a time instead of being chosen again.

On a GPU with room for objects x samples rows nobody ever gives a row away. On a 2 GB one this is what decides. The other rule
tried there, the best half of an object's samples going beyond the end of the rows before the others have got there, came out
the same (simulated on 12 objects x 8 samples generated for real up to 1023 tokens)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from .ondevice import EOS, FaceIds
from .passes import PassResult
from .race import ENOUGH, LONGEST, settled

PIECE = 10  # tokens of the first triangle of a sequence, its bos included


@dataclass(eq=False)  # compared by identity: it holds tensors
class Entry:
    """An object to generate."""

    conds: object                                     # (samples, prefix, hidden): what each sample starts from
    covers: Optional[Callable[[list], float]] = None  # tokens -> the share of the cloud that their mesh covers; None: the
    #                                                   first sequence that ends is the mesh, whatever it covers
    budget_s: Optional[float] = None                  # from its first pass: then the best sample so far is the mesh


@dataclass
class RaceResult(PassResult):
    """``tokens``: the first sample's, those shown while the mesh is generated."""

    best: list = field(default_factory=list)  # the tokens of the sample taken
    sample: int = 0                           # which one it is
    samples: int = 0                          # how many were tried


@dataclass(eq=False)
class _Sample:
    owner: "_Object"
    index: int
    tokens: list = field(default_factory=list)
    faces: list = field(default_factory=list)  # the face embedding of each token
    rule: FaceIds = field(default_factory=FaceIds)
    cover: Optional[float] = None              # of its present tokens, once measured
    end: int = 0                               # its object's passes when it ended (0: it has not)
    row: bool = False                          # it has one


@dataclass(eq=False)
class _Object:
    key: object
    entry: Entry
    limit: int                                 # tokens of a sample
    result: RaceResult
    samples: list = field(default_factory=list)
    passes: int = 0
    winner: Optional[_Sample] = None
    until: Optional[float] = None              # time.perf_counter(): nobody is waited for any more
    started: float = 0.0                       # its first prefill's end

    def open(self) -> list:
        """The samples that can still write."""
        return [s for s in self.samples if not s.end and len(s.tokens) < self.limit]


class RaceEngine:
    """The objects being generated. The interface is PassEngine's: passes.PassWorker runs either."""

    def __init__(self, decoder, objects: int = 8):
        self.decoder = decoder
        self.objects = max(1, min(int(objects), decoder.rows(decoder.capacities[0])))
        self.waiting = 0  # requests in the queue (PassWorker): those with a place start before anyone's further samples
        self._objects: list[_Object] = []
        self._rows: list[_Sample] = []

    # ------------------------------------------------------------------ PassWorker's questions
    def __len__(self) -> int:
        return len(self._objects)

    def room(self) -> int:
        return self.objects - len(self._objects)

    def knows(self, start) -> bool:
        return False  # every object starts with a prefill: one per pass

    def keys(self) -> list:
        return [o.key for o in self._objects]

    def items(self) -> list:
        return [(o.key, o.result) for o in self._objects]

    def describe(self) -> dict:
        return {"objects": self.objects, **self.decoder.describe()}

    def reset(self) -> None:
        self._objects.clear()
        self._rows.clear()
        self.decoder.clear()
        self.decoder.lay_out(self.decoder.capacities[0])

    # ------------------------------------------------------------------ objects
    def join(self, key, entry: Entry, max_new_tokens: Optional[int] = None, start=None) -> Optional[RaceResult]:
        """A new object; its result if it is over already, else None."""
        if not self.room():
            raise RuntimeError(f"no place for another object ({self.objects})")
        limit = min(int(max_new_tokens or LONGEST), self.decoder.longest - self.decoder.prefix)
        o = _Object(key, entry, limit, RaceResult(limit=limit))
        o.samples = [_Sample(o, i) for i in range(len(entry.conds))]
        o.result.tokens = o.samples[0].tokens
        self._objects.append(o)
        self._share()
        return self._finish(o) if self._over(o) else None

    def step(self) -> list[tuple[object, RaceResult]]:
        """One pass; the objects that are over, as (key, result)."""
        done = self._leave()  # those whose time ran out while others were joining
        if not self._objects:
            return done
        self._share()
        rows, before = list(self._rows), self.decoder.prefix - 1
        chosen = self.decoder.step([s.tokens[-1] for s in rows], [s.faces[-1] for s in rows], [before + len(s.tokens) for s in rows])
        running = {s.owner for s in rows}
        for o in running:
            o.passes += 1
            o.result.steps += 1
            o.result.rows_sum += len(running)
            o.result.rows_max = max(o.result.rows_max, len(running))
        self._add(rows, chosen)
        return done + self._leave()

    def drop(self, key) -> RaceResult:
        """Takes an object out: what it has so far, truncated."""
        result = self._finish(next(o for o in self._objects if o.key == key))
        result.truncated = True
        return result

    def _add(self, rows: list, chosen: list) -> None:
        """The token that each of these rows has chosen; those that cannot go on are freed (after all have theirs: a row that
        moves must know how long it is)."""
        for s, token in zip(rows, chosen):
            o = s.owner
            s.tokens.append(token)
            s.faces.append(s.rule.next(token))
            s.cover = None
            if token == EOS:
                s.end = max(1, o.passes)
                if self._cover(s) >= ENOUGH and (o.winner is None or s.index < o.winner.index):
                    o.winner = s
        for s in rows:
            if s.end or len(s.tokens) >= s.owner.limit:
                self._free(s)

    @staticmethod
    def _cover(s: _Sample) -> float:
        if s.cover is None:
            covers = s.owner.entry.covers
            s.cover = (float(covers(s.tokens)) if covers is not None else float(bool(s.end))) if s.tokens else 0.0
        return s.cover

    def _over(self, o: _Object) -> bool:
        return (o.winner is not None or not o.open() or max(len(s.tokens) for s in o.samples) >= o.limit
                or settled([(s.end, s.cover) for s in o.samples if s.end], o.passes, until=o.until))

    def _leave(self) -> list:
        return [(o.key, self._finish(o)) for o in list(self._objects) if self._over(o)]

    def _finish(self, o: _Object) -> RaceResult:
        """The object leaves with its best sample: the winner, or the one that covers most (one that ended, if equal)."""
        for s in [s for s in self._rows if s.owner is o]:
            self._free(s)
        self._objects.remove(o)
        tried = [s for s in o.samples if s.tokens] or o.samples[:1]
        best = o.winner or (tried[0] if len(tried) == 1 else max(tried, key=lambda s: (self._cover(s), bool(s.end))))
        r = o.result
        r.best, r.sample, r.samples, r.truncated = best.tokens, best.index, len(tried), not best.end
        r.decode_s = time.perf_counter() - o.started if o.started else 0.0
        return r

    # ------------------------------------------------------------------ who has a row
    def _position(self, s: _Sample) -> int:
        """Where the next pass writes for this sample: its last token or, when it gets a row, the one it chooses then."""
        return self.decoder.prefix + len(s.tokens) - (1 if s.row else 0)

    def _plan(self) -> tuple[int, list]:
        """The length of the rows and the samples that have one in the next pass."""
        d, objects = self.decoder, self._objects
        writing = {o: o.open() for o in objects}
        at = {s: self._position(s) for samples in writing.values() for s in samples}
        nearest = {o: min(at[s] for s in samples) for o, samples in writing.items()}

        def value(c: int) -> tuple:
            """Of rows this long: objects served, objects and samples that keep their row; the shortest if equal."""
            keep = [s.owner for s in self._rows if at[s] < c]
            return tuple(min(n, d.rows(c)) for n in (sum(p < c for p in nearest.values()), len(set(keep)), len(keep))) + (-c,)

        capacity = max(d.capacities, key=value)
        rows = d.rows(capacity)
        stay = {s: None for s in self._rows if at[s] < capacity}  # (a dict: a set that keeps the order)
        fits = {o: [s for s in samples if at[s] < capacity] for o, samples in writing.items()}
        running = {s.owner for s in stay}
        # somebody has two rows and there are not enough: only then are the samples that run measured
        scarce = len(stay) > len(running) and len(stay) + sum(bool(fits[o]) and o not in running for o in objects) > rows

        def rank(s: _Sample) -> tuple:
            """Of an object's samples: those with a row, then new ones, then those that gave it away."""
            if s in stay:
                return 0, -self._cover(s) if scarce else 0.0, s.index
            return (1, 0.0, s.index) if not s.tokens else (2, -self._cover(s), s.index)

        chosen, count = [], {}
        for o in sorted(objects, key=lambda o: (o not in running, nearest[o])):  # 1. (equal ones in order of arrival)
            if fits[o] and len(chosen) < rows:
                chosen.append(min(fits[o], key=rank))
                count[o] = 1
        others = sorted((s for s in stay if s not in chosen and s.owner in count), key=rank)
        while others and len(chosen) < rows:                                     # 2.
            s = min(others, key=lambda s: count[s.owner])
            others.remove(s)
            chosen.append(s)
            count[s.owner] += 1
        more = [s for o in count for s in fits[o] if s not in chosen and s not in stay]
        if not more or len(chosen) >= rows:
            return capacity, chosen
        last = objects[-1]                                                       # 3.
        if not last.passes and self.objects * len(last.samples) <= rows:  # room for all: it runs as it would alone
            return capacity, chosen + [s for s in more if s.owner is last][:rows - len(chosen)]
        if min(self.waiting, self.room()) or any(o.passes < PIECE for o in count):
            return capacity, chosen
        return capacity, chosen + [min(more, key=lambda s: (count[s.owner], rank(s)))]

    def _share(self) -> None:
        """Rows given and taken as _plan says."""
        capacity, chosen = self._plan()
        for s in [s for s in self._rows if s not in chosen]:
            self._free(s)
        if capacity != self.decoder.capacity:
            self.decoder.lay_out(capacity, len(self._rows), max((self._position(s) for s in self._rows), default=0))
        groups: dict = {}  # the new samples of an object in one prefill, those that go on one by one
        for s in chosen:
            if not s.row:
                groups.setdefault(s if s.tokens else s.owner, []).append(s)
        for samples in groups.values():
            self._begin(samples)

    def _begin(self, samples: list) -> None:
        o, had = samples[0].owner, samples[0]
        t0 = time.perf_counter()
        chosen = self.decoder.start(o.entry.conds[[s.index for s in samples]], len(self._rows), had.tokens, had.faces)
        now = time.perf_counter()
        if not o.started:
            o.started, o.result.prefill_s = now, now - t0
            if o.entry.budget_s:  # a little before its end, for the mesh to be there by then
                o.until = t0 + o.entry.budget_s - max(1.0, 0.01 * o.entry.budget_s)
        for s in samples:
            s.row = True
            self._rows.append(s)
        self._add(samples, chosen)

    def _free(self, s: _Sample) -> None:
        """Its row goes to the last one: the rows in use are always the first ones."""
        k, last = self._rows.index(s), len(self._rows) - 1
        if k != last:
            moved = self._rows[last]
            self.decoder.move(last, k, self._position(moved))
            self._rows[k] = moved
        self._rows.pop()
        s.row = False
