"""What a model's load is doing, step by step, for whoever follows it: the edge server's StartupStatus, whose steps the
headset shows on its loading screen. The code that loads calls ``begin`` / ``advance``; with nobody following they do
nothing.

    with following(status):
        wrapper.load()

A step is one technical line: file, size, network, parameters, device, precision. The weights are told network by network
(``Part``: a wrapper's ``weight_parts`` names them by the prefix of their keys) and counted tensor by tensor."""
from __future__ import annotations

import contextlib
from collections import Counter
from contextvars import ContextVar
from typing import Iterable, Iterator, NamedTuple, Optional, Sequence


class _Quiet:
    """Nobody follows (the default): every step is ignored."""

    def begin(self, phase: str, text: str = "", total: Optional[int] = None) -> None:
        pass

    def advance(self, done: Optional[int] = None, text: Optional[str] = None) -> None:
        pass


quiet = _Quiet()
_listener: ContextVar = ContextVar("load_progress", default=quiet)


@contextlib.contextmanager
def following(listener) -> Iterator[None]:
    """The steps of what is loaded inside go to ``listener`` (None: to nobody)."""
    token = _listener.set(listener if listener is not None else quiet)
    try:
        yield
    finally:
        _listener.reset(token)


def begin(phase: str, text: str = "", total: Optional[int] = None) -> None:
    _listener.get().begin(phase, text, total)


def advance(done: Optional[int] = None, text: Optional[str] = None) -> None:
    _listener.get().advance(done, text)


def size_text(n: int) -> str:
    """Bytes as an engineer reads them: 288 MB, 1.21 GB (powers of 1024)."""
    return f"{n / 2**30:.2f} GB" if n >= 2**30 else f"{n / 2**20:.0f} MB" if n >= 2**20 else f"{n / 2**10:.0f} KB"


def params_text(n: int) -> str:
    return f"{n / 1e6:.1f} M"


def dtype_text(dtype) -> str:
    """fp32, fp16, bf16, from a torch dtype or a safetensors one ("F32")."""
    name = str(dtype).replace("torch.", "").lower()
    return {"float32": "fp32", "f32": "fp32", "float16": "fp16", "f16": "fp16", "bfloat16": "bf16"}.get(name, name)


class Part(NamedTuple):
    """One network of a weight file: the keys that start with one of ``prefixes`` (none: all the keys left)."""

    phase: str   # encoder, decoder...: the step's name in /health
    label: str   # "RADIO v2.5-H", "ShapeLlama decoder"
    prefixes: tuple = ()


WHOLE_FILE = (Part("weights", "weights"),)


def by_part(keys: Iterable[str], parts: Sequence[Part] = ()) -> list[tuple[Part, list[str]]]:
    """The keys of each network, in the order of ``parts`` (each key once, the order of a network's keys kept; a key of
    none of them goes with the last one); networks without keys are left out."""
    parts = tuple(parts) or WHOLE_FILE
    groups: list[list[str]] = [[] for _ in parts]
    for key in keys:
        at = next((i for i, p in enumerate(parts) if p.prefixes and key.startswith(tuple(p.prefixes))), None)
        if at is None:
            at = next((i for i, p in enumerate(parts) if not p.prefixes), len(parts) - 1)
        groups[at].append(key)
    return [(p, names) for p, names in zip(parts, groups) if names]


def begin_weights(part: Part, file: str, tensors: Sequence[tuple], device: str, dtype=None) -> None:
    """The step of one network's weights, counted by tensor: "addition.pth 608 MB · ShapeOPT decoder 318.3 M · cuda fp16".
    tensors: (elements, bytes, dtype) of each one in the file; dtype: in memory, None = most of it as in the file."""
    if dtype is None:
        held = Counter()
        for _, n_bytes, stored in tensors:
            held[dtype_text(stored)] += n_bytes
        dtype = held.most_common(1)[0][0]
    begin(part.phase, f"{file} {size_text(sum(t[1] for t in tensors))} · {part.label} "
                      f"{params_text(sum(t[0] for t in tensors))} · {device} {dtype_text(dtype)}", total=len(tensors))
