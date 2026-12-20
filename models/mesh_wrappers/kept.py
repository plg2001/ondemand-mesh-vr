"""What a model's encoder made of each object, kept: the encoder runs once per object, and a generation that finds its results
starts from the decoder.

    kept = KeptCalls(wrapper.encoder_calls())
    with kept.of(key):            # an object, whatever identifies it
        wrapper.encode(...)       # the encoder alone: its results are stored
    ...
    with kept.of(key):
        wrapper.generate(...)     # the same network, whose encoder calls return what is stored

The methods wrapped are those whose result depends only on the object (MeshModelWrapper.encoder_calls), so inside ``of`` a
call answers with what the same method returned for that object, at the first attempt as at the third. Results are stored on
the CPU (1-3 MB per object: the GPU may have none to spare) and go back to their device when asked for. Outside ``of`` nothing
changes. One generation at a time: the caller holds the model."""
from __future__ import annotations

import contextlib
import functools
from typing import Iterable, Iterator

import torch


def _each(value, fn):
    """fn on every tensor of a network's result (a tensor, or tuples and lists of them)."""
    if isinstance(value, torch.Tensor):
        return fn(value)
    if isinstance(value, (tuple, list)):
        return type(value)(_each(v, fn) for v in value)
    return value


class KeptCalls:
    def __init__(self, calls: Iterable[tuple[object, str]]):
        self.kept: dict = {}     # key -> {which method: (its result on the CPU, the device it was on)}
        self._now = None         # the object being made
        self._restore = []
        for which, (obj, attr) in enumerate(calls):
            self._wrap(which, obj, attr)

    def _wrap(self, which: int, obj: object, attr: str) -> None:
        original, own = getattr(obj, attr), attr in vars(obj)

        @functools.wraps(original)
        def call(*args, **kwargs):
            if self._now is None:
                return original(*args, **kwargs)
            known = self.kept[self._now]
            if which not in known:
                out = original(*args, **kwargs)
                devices = []
                _each(out, lambda t: devices.append(t.device))
                known[which] = (_each(out, lambda t: t.detach().to("cpu", copy=True)), devices[0] if devices else None)
                return out
            value, device = known[which]
            return _each(value, lambda t: t.to(device))

        setattr(obj, attr, call)
        self._restore.append((obj, attr, original, own))

    @contextlib.contextmanager
    def of(self, key) -> Iterator[None]:
        """What runs inside is about this object."""
        self.kept.setdefault(key, {})
        self._now = key
        try:
            yield
        finally:
            self._now = None

    def knows(self, key) -> bool:
        return bool(self.kept.get(key))

    def close(self) -> None:
        """The network as it was, nothing kept."""
        for obj, attr, original, own in reversed(self._restore):
            if own:
                setattr(obj, attr, original)
            else:
                delattr(obj, attr)
        self._restore.clear()
        self.kept.clear()
