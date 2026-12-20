"""A mesh followed while its model generates it: the new tokens after every decoder pass, for who shows it piece by piece
(the edge server's stream=1, hence the headset).

    with following_tokens(model.transformer, on_tokens):
        model.generate(...)

``on_tokens(ids)`` gets the raw token ids in the order they are generated; returning False stops the generation
(``Stopped``): whoever was looking has left. The authors' code is not touched: transformers' generate() takes the listener
as a stopping criterion, which every loop, MeshPad's and MeshInPainting's own included, asks after each pass with the whole
sequence (their ``streamer`` gets one token in three when a speculator appends the others).

What the ids mean (``MeshModelWrapper.pieces``): "strips", MeshAnything V2's vocabulary (ondevice.StripDecoder: x, y, z of
each vertex, triangles in strips); "vertices", FastMesh's (VertexDecoder: its faces come all together at the end).
``placement`` says where they go in the object's frame."""
from __future__ import annotations

import contextlib
from typing import Callable, Iterable, Iterator, Optional, Sequence

import numpy as np

from .ondevice import BOS, EOS, PAD, SEP, StripDecoder

Listener = Callable[[list], Optional[bool]]


class Stopped(RuntimeError):
    """Nobody listens to the tokens any more."""


class Teller:
    """Hands the new tokens to a listener; without the bos that MeshPad, MeshAnything V2 and FastMesh generate first
    (a sequence starts with it anyway)."""

    def __init__(self, on_tokens: Listener):
        self._on_tokens, self._started = on_tokens, False

    def __call__(self, ids: Sequence[int]) -> None:
        ids = list(ids)
        if ids and not self._started:
            self._started = True
            if ids[0] == BOS:
                ids = ids[1:]
        if ids and self._on_tokens(ids) is False:
            raise Stopped("the client left")


@contextlib.contextmanager
def asked_after_each_pass(model, criterion: Callable) -> Iterator[None]:
    """While inside, every ``model.generate`` (transformers) asks one more stopping criterion after each pass: what
    ``criterion(tokens of the prompt)`` makes."""
    from transformers import StoppingCriteriaList

    generate, own = model.generate, "generate" in vars(model)

    def asking(*args, **kwargs):
        prompt = kwargs.get("input_ids")
        criteria = [*(kwargs.pop("stopping_criteria", None) or []), criterion(0 if prompt is None else prompt.shape[1])]
        return generate(*args, stopping_criteria=StoppingCriteriaList(criteria), **kwargs)

    model.generate = asking
    try:
        yield
    finally:
        if own:
            model.generate = generate
        else:
            del model.generate


@contextlib.contextmanager
def following_tokens(model, on_tokens: Listener) -> Iterator[None]:
    """While inside, every ``model.generate`` (transformers) tells its new tokens after each pass (with several sequences,
    the first one's)."""
    from transformers import StoppingCriteria

    class Follower(StoppingCriteria):
        def __init__(self, seen: int):
            self.seen, self.tell = seen, Teller(on_tokens)

        def __call__(self, input_ids, scores, **kwargs):
            new = input_ids[0, self.seen:].tolist()
            self.seen = input_ids.shape[1]
            self.tell(new)
            return input_ids.new_zeros(input_ids.shape[0]).bool()

    with asked_after_each_pass(model, Follower):
        yield


def strip_triangles(ids: Iterable[int]) -> np.ndarray:
    """The triangles (n, 3, 3) of a whole sequence of strips, in the model's frame."""
    decoder = StripDecoder()
    for token in ids:
        decoder.add(token)
    return np.asarray(decoder.triangles, np.float32).reshape(-1, 3, 3)


def strips_of(faces: Iterable) -> list[int]:
    """Whole triangles (three vertices of three integers in 0..127 each) in the strips' vocabulary: one strip each."""
    ids: list[int] = []
    for face in faces:
        ids += [int(c) + 3 for vertex in face for c in vertex] + [SEP]
    return ids


class VertexDecoder:
    """FastMesh's vertices one token at a time (ondevice_fastmesh.detokenize_vertices; VertexDecoder.cs on the headset):
    a token below 515 chooses a block of the grid, one above it a vertex inside the block. ``vertices``: 3 floats each,
    in the model's frame."""

    BLOCK, OFFSET = 8, 16

    def __init__(self):
        self.vertices: list = []
        self._block, self._stopped = (0, 0, 0), False

    def add(self, token: int) -> bool:
        """Takes a raw token id; True when it adds a vertex."""
        if self._stopped or token == BOS:
            return False
        if token in (EOS, PAD):
            self._stopped = True
            return False
        t = token - 3
        if t < self.BLOCK ** 3:
            self._block = tuple(c * self.OFFSET for c in self._split(t, self.BLOCK))
            return False
        offset = self._split(t - self.BLOCK ** 3, self.OFFSET)
        self.vertices += [(b + o) / (self.BLOCK * self.OFFSET) - 0.5 for b, o in zip(self._block, offset)]
        return True

    @staticmethod
    def _split(t: int, n: int) -> tuple[int, int, int]:
        return t // n ** 2, t % n ** 2 // n, t % n


def placement(normalizer, output_scale: float, grid: tuple = (0.0, 1.0)) -> tuple[list, float]:
    """Where the tokens' coordinates p = k / 128 - 0.5 go in the input cloud's frame: (p - centre) * scale. The model's own
    coordinates are (p - grid[0]) * grid[1] (TreeMeshGPT counts 127 steps on the same range, not 128); output_scale and the
    cloud's normalisation then bring them back, as ModelBackend does with the finished mesh."""
    scale = grid[1] * output_scale / normalizer.scale
    return [float(grid[0] - c / scale) for c in np.asarray(normalizer.center, np.float64)], float(scale)
