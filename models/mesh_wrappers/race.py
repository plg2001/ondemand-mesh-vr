"""Several samples of one object generated together, stopped at the first good one (MeshAnything V2).

From one random sample of the same surface to another the model either writes a clean mesh and ends, or goes on for thousands
of tokens: of six samples of a box, drawn from the original mesh with its true normals, three ended within 300 tokens and
three had not within 600. On a GPU with some room a decoder pass costs about the same for one sequence or eight, so the
samples run together, in the authors' own batch, and the first that ends with a mesh that covers the cloud is the object's.
Nothing is asked of the original mesh: the cloud is what the client sent.

    race = Race(covers, eos)
    with racing(model.transformer, race):
        model(samples)
    race.best()   # the sequence to take"""
from __future__ import annotations

import contextlib
import time
from typing import Callable, Iterable, Iterator, Optional

ENOUGH = 0.95   # of the cloud covered by the mesh of a sequence that ended: it is taken at once
NEARLY = 0.80   # so much: the others have as many passes again to do better
LONGEST = 3000  # passes of a race nobody wins: good meshes of furniture end within 200-1500 tokens, and the cost of a pass
                # grows with all the sequences' tokens; the one that covers most is then taken as it is


def settled(ends: Iterable[tuple[int, float]], passes: int, longest: Optional[int] = None, until: Optional[float] = None) -> bool:
    """A race that nobody has won is over all the same. ends: (the pass at which it ended, what it covers) of the sequences that
    ended."""
    return (any(cover >= NEARLY and passes >= 2 * end for end, cover in ends)
            or (longest is not None and passes >= longest) or (until is not None and time.perf_counter() >= until))


class Race:
    """Who ended, how much of the cloud their mesh covers, who won."""

    def __init__(self, covers: Callable[[list], float], eos: int, longest: Optional[int] = None, until: Optional[float] = None):
        """covers(ids): the share of the client's points that the mesh of those tokens covers. longest: passes, and until:
        time.perf_counter(), after which nobody is waited for any more."""
        self._covers, self._eos, self._longest, self._until = covers, eos, longest, until
        self._ends: dict[int, tuple[int, float]] = {}  # sequence -> (its tokens, what it covers)
        self._ids = None
        self.winner: Optional[int] = None

    def look(self, ids) -> bool:
        """After a pass: (sequences, tokens so far). True when the race is over."""
        self._ids, passes = ids, ids.shape[1]
        for i in (ids[:, -1] == self._eos).nonzero().flatten().tolist():
            if i not in self._ends:
                self._ends[i] = passes, float(self._covers(ids[i].tolist()))
                if self._ends[i][1] >= ENOUGH:
                    self.winner = i
                    return True
        return settled(self._ends.values(), passes, self._longest, self._until)

    def ended(self, i: int) -> bool:
        return i in self._ends

    def tokens(self, i: int) -> int:
        return self._ends[i][0] if i in self._ends else self._ids.shape[1]

    def best(self) -> int:
        """The winner; without one, the sequence that covers most, also if it had not ended (one that had, if equal)."""
        if self.winner is not None:
            return self.winner
        covers = [self._ends[i][1] if i in self._ends else float(self._covers(ids)) for i, ids in enumerate(self._ids.tolist())]
        return max(range(len(covers)), key=lambda i: (covers[i], i in self._ends))


@contextlib.contextmanager
def racing(model, race: Race) -> Iterator[None]:
    """While inside, every ``model.generate`` (transformers) ends when the race does."""
    from transformers import StoppingCriteria

    from .pieces import asked_after_each_pass

    class Finish(StoppingCriteria):
        def __call__(self, input_ids, scores, **kwargs):
            return input_ids.new_full((input_ids.shape[0],), race.look(input_ids)).bool()

    with asked_after_each_pass(model, lambda prompt: Finish()):
        yield
