"""MeshAnything V2's decoder (ShapeOPT: OPT-350M, post-LN) generating many sequences per pass, on a fixed memory.

As passes.PassEngine does for MeshInPainting: a decoder pass costs almost the same whatever it carries, so every sequence
has a row of a key/value cache allocated once, indexed by the sequence's own position. On the GT 1030 a pass takes 25 ms with
one sequence and about 50 ms with as many as its memory holds; transformers' generate(), with a cache that is copied to grow,
takes 87-173 ms with four.

What is computed is DecoderReference's (ondevice.py) step for step, one token per row; what makes it cheap on the GPU:
* fp16 weights and cache, with the residual stream and the layer norms in fp32 (as the authors' autocast);
* the linear layers as (W @ x.T).T: on the GT 1030 27-32 ms a pass for 2-16 rows, 41-52 written the other way round;
* the attention written out in fp16, 40% of the time of PyTorch's. It needs the keys centred: this model's keys have a
  large part in common, scores get to 123000 and fp16 ends at 65504. What all the keys share adds the same number to all the
  scores of a token and the softmax does not see it, so a fixed vector is taken away from the keys (from the bias of their
  projection: nothing more to compute). The largest score becomes 1500, and the logits end up closer to fp32's than with
  PyTorch's attention;
* the memory is laid out again as the sequences grow: many short rows, then fewer and longer ones (``lay_out``);
* on a large GPU, where launching the 700 operations of a pass takes longer than the pass, it is replayed from a CUDA graph
  captured at start. A graph keeps 6 MB: on the GT 1030 they save 2 ms in 50 and take the place of a third of the rows, so
  there the passes are launched as usual.
"""
from __future__ import annotations

from typing import Callable, Optional, Sequence

import numpy as np

from .ondevice import PAD, TensorSpec
from .progress import quiet, size_text

CAPACITIES = (512, 768, 1024, 1280, 1536, 1792, 2304, 3264)  # positions of a row: the cache columns a pass attends to
ROW_BUCKETS = (1, 2, 4, 8, 12, 16, 24, 32, 48, 64, 96)  # rows a graph is captured for
GRAPH_BYTES = 6 * 2**20  # what a graph keeps outside PyTorch's memory
GRAPHS_FROM = 6e9        # bytes of the smallest GPU where the passes are replayed from graphs
MARGIN = 256 * 2**20  # bytes of GPU memory left free: a prefill's work memory, and the desktop's, which grows and shrinks by 200 MB
SCORE_SCALE = 16      # scores are computed divided by it in fp16 (the pass that measures the keys has not centred ones)
BLOCK = 64            # tokens fed per pass when a sequence goes on from those it had


class Parts:
    """ondevice.decoder_parts' output (tensors, metadata) read as a package's decoder file, without writing one."""

    def __init__(self, specs: Sequence[TensorSpec], metadata: dict):
        self._specs = {s.name: s for s in specs}
        self.metadata = {k: str(v) for k, v in metadata.items()}

    def tensor(self, name: str):
        import torch

        return torch.from_numpy(np.array(self._specs[name].produce()))

    def meta_int(self, key: str) -> int:
        return int(self.metadata[key])

    def meta_float(self, key: str) -> float:
        return float(self.metadata[key])

    def meta_int_or(self, key: str, default: int) -> int:
        return int(self.metadata.get(key, default))


def fit_positions(free_bytes: int, wanted: int, bytes_per_position: int, least: int, margin: int = MARGIN) -> int:
    """Positions of cache for ``wanted`` ones on a GPU with free_bytes: what fits after the margin, at least ``least`` (one
    whole sequence: on a GPU too full Windows spills it to the system's memory, slower but it goes on)."""
    return max(least, min(wanted, (free_bytes - margin) // bytes_per_position))


class RowDecoder:
    """The decoder's weights and its rows. Rows are used from 0 up: ``step`` runs the first n."""

    def __init__(self, parts, device: str = "cpu", rows: int = 8, positions: Optional[int] = None, longest: Optional[int] = None,
                 graphs: Optional[bool] = None, capacities: Sequence[int] = CAPACITIES, margin: int = MARGIN, progress=None):
        """parts: a package's decoder.safetensors (SafetensorsFile) or Parts. rows: the most sequences at a time. positions: of
        all the rows together; None = 1280 for each, or what the GPU has room for. longest: positions of the longest sequence
        (None: the last of ``capacities``). graphs: replay the passes from CUDA graphs (None: on a large GPU). margin: bytes of
        GPU memory left free. progress: told each step of the load (begin / advance)."""
        import torch

        p = progress if progress is not None else quiet
        self.torch, self.device = torch, device
        cuda = str(device).startswith("cuda")
        if graphs is None:
            graphs = cuda and torch.cuda.get_device_properties(torch.device(device)).total_memory >= GRAPHS_FROM
        self.dtype = torch.float16 if cuda else torch.float32
        self.layers, self.heads, self.hidden = (parts.meta_int(k) for k in ("layers", "heads", "hidden"))
        self.hd, self.eps, self.prefix = self.hidden // self.heads, parts.meta_float("ln_eps"), parts.meta_int("cond_length")
        if parts.metadata.get("cond_ids") or parts.metadata.get("spec_hidden") or parts.metadata.get("face_rule", "loop") != "loop":
            raise ValueError("RowDecoder runs MeshAnything V2's decoder: no condition ids, no speculator")
        offset = parts.meta_int_or("pos_offset", 0)
        limit = parts.meta_int("max_positions") - offset
        self.longest = min(int(longest or capacities[-1]), limit)
        self.capacities = tuple(sorted({c for c in capacities if c < self.longest} | {self.longest}))

        name = {torch.float16: "fp16", torch.float32: "fp32"}[self.dtype]
        p.begin("decoder", f"ShapeOPT decoder · {self.layers} layers × {self.hidden} · {device} {name}", total=self.layers)
        exact = lambda n: parts.tensor(n).to(device=device, dtype=torch.float32)  # noqa: E731
        weight = lambda n: parts.tensor(n).to(device=device, dtype=self.dtype).T.contiguous()  # noqa: E731  (out, in)
        bias = lambda n: parts.tensor(n).to(device=device, dtype=self.dtype)  # noqa: E731
        self.embed_tokens, self.embed_faces, self.cond_embed = exact("embed_tokens"), exact("embed_faces"), exact("cond_embed")
        self.embed_positions = parts.tensor("embed_positions")[offset: offset + self.longest].to(device=device, dtype=torch.float32)
        self.lm_head = weight("lm_head.weight")
        self.w = []
        for i in range(self.layers):
            at = f"layers.{i}."
            self.w.append({
                "qkv": torch.cat([weight(at + f"{x}.weight") for x in "qkv"]), "qkv_b": torch.cat([bias(at + f"{x}.bias") for x in "qkv"]),
                "o": weight(at + "o.weight"), "o_b": bias(at + "o.bias"),
                "fc1": weight(at + "fc1.weight"), "fc1_b": bias(at + "fc1.bias"),
                "fc2": weight(at + "fc2.weight"), "fc2_b": bias(at + "fc2.bias"),
                "ln1": exact(at + "ln1.weight"), "ln1_b": exact(at + "ln1.bias"),
                "ln2": exact(at + "ln2.weight"), "ln2_b": exact(at + "ln2.bias")})
            p.advance(i + 1)

        self.columns = torch.arange(self.longest, device=device)
        self._centre_keys()
        self.bytes_per_position = self.layers * 2 * self.hidden * (2 if cuda else 4)
        self.positions, self.max_rows = max(int(positions or rows * min(1280, self.longest)), self.longest), int(rows)
        if cuda and positions is None:
            torch.cuda.empty_cache()  # what the load used for a moment
            free = torch.cuda.mem_get_info(torch.device(device))[0]
            for _ in range(2 if graphs else 1):  # the graphs that so many rows want take room too
                margin_now = margin + (GRAPH_BYTES * len(self._shapes()) if graphs else 0)
                self.positions = fit_positions(free, self.positions, self.bytes_per_position, self.longest, margin_now)
        p.begin("cache", f"KV cache {self.positions} positions · {self.rows(self.capacities[0])} rows × {self.capacities[0]} … "
                         f"{self.rows(self.longest)} × {self.longest} · {size_text(self.positions * self.bytes_per_position)} {name}")
        self._allocate()
        self.lay_out(self.capacities[0])
        self._graphs: dict = {}
        if graphs and cuda:
            shapes = self._shapes()
            text = f"CUDA graphs · {len(shapes)} shapes (row positions × rows)"
            p.begin("graphs", text, total=len(shapes))
            pool = torch.cuda.graph_pool_handle()  # one memory pool: the graphs never run at the same time
            for c, b in shapes:
                self.lay_out(c)
                self._graphs[c, b] = self._capture(b, pool)
                p.advance(len(self._graphs))
            free, total = torch.cuda.mem_get_info(torch.device(device))
            p.advance(text=f"{text} · VRAM {size_text(total - free)}/{size_text(total)}")
            self.lay_out(self.capacities[0])

    # ------------------------------------------------------------------ the memory
    def _allocate(self) -> None:
        self._keys, self._values = (self.torch.zeros(self.layers, self.positions * self.hidden, device=self.device, dtype=self.dtype)
                                    for _ in range(2))

    def rows(self, capacity: int) -> int:
        """How many rows of this many positions the memory holds."""
        return min(self.max_rows, self.positions // capacity)

    def need(self, position: int) -> int:
        """The capacity of the rows when a sequence writes this position."""
        return next(c for c in self.capacities if c > position)

    def buckets(self, capacity: int) -> tuple[int, ...]:
        """How many rows the graphs of this layout run: a pass takes the next of these, its last rows free."""
        most = self.rows(capacity)
        return tuple(b for b in ROW_BUCKETS if b <= 0.75 * most) + (most,)

    def _shapes(self) -> list[tuple[int, int]]:
        return [(c, b) for c in self.capacities for b in self.buckets(c)]

    def lay_out(self, capacity: int, rows: int = 0, used: int = 0) -> None:
        """The memory as rows of ``capacity`` positions; the first ``rows`` keep what they have in their first ``used``."""
        n, H, hd = self.rows(capacity), self.heads, self.hd
        size = n * self.hidden * capacity
        old = (self.K, self.V) if rows else None
        self.K = self._keys[:, :size].view(self.layers, n, H, hd, capacity)    # positions last: q @ K reads them in a row
        self.V = self._values[:, :size].view(self.layers, n, H, capacity, hd)
        self.capacity = capacity
        for i in range(self.layers if rows else 0):  # old and new overlap: a layer at a time through a copy
            kept = old[0][i, :rows, :, :, :used].clone(), old[1][i, :rows, :, :used].clone()
            self.K[i, :rows, :, :, :used].copy_(kept[0])
            self.V[i, :rows, :, :used].copy_(kept[1])

    def move(self, source: int, row: int, used: int) -> None:
        self.K[:, row, :, :, :used].copy_(self.K[:, source, :, :, :used])
        self.V[:, row, :, :used].copy_(self.V[:, source, :, :used])

    def clear(self) -> None:
        """After a failed pass: nothing of it is left in the memory (a number that is not finite would stay)."""
        self._keys.zero_()
        self._values.zero_()

    # ------------------------------------------------------------------ the network (graph-capturable: no host sync)
    def _linear(self, x, w: dict, name: str):
        return (w[name] @ x.to(self.dtype).T).T + w[name + "_b"]

    def _run(self, h, pos, rows: slice, columns: int):
        """h (B, T, hidden): input embeddings at positions pos (B, T) of the rows ``rows``, attending to the first ``columns``
        positions. Returns the logits (B, vocab) after each row's last one."""
        torch, F = self.torch, self.torch.nn.functional
        B, T, _ = h.shape
        H, hd = self.heads, self.hd
        blocked = (self.columns[:columns][None, None, :] > pos[:, :, None])[:, None]  # (B, 1, T, columns)
        at_k, at_v = pos[:, None, None, :].expand(B, H, hd, T), pos[:, None, :, None].expand(B, H, T, hd)
        h = h.reshape(B * T, self.hidden)
        for i, w in enumerate(self.w):
            q, k, v = self._linear(h, w, "qkv").reshape(B, T, 3, H, hd).permute(2, 0, 3, 1, 4)
            K, V = self.K[i, rows], self.V[i, rows]
            K.scatter_(3, at_k, k.transpose(-1, -2))
            V.scatter_(2, at_v, v)
            scores = ((q * (hd ** -0.5 / SCORE_SCALE)) @ K[:, :, :, :columns]).float() * SCORE_SCALE
            share = torch.softmax(scores.masked_fill(blocked, float("-inf")), -1).to(self.dtype)
            read = (share @ V[:, :, :columns]).transpose(1, 2).reshape(B * T, self.hidden)
            h = F.layer_norm(h + self._linear(read, w, "o"), (self.hidden,), w["ln1"], w["ln1_b"], self.eps)
            h = F.layer_norm(h + self._linear(F.relu(self._linear(h, w, "fc1")), w, "fc2"), (self.hidden,), w["ln2"], w["ln2_b"], self.eps)
        return (self.lm_head @ h.view(B, T, self.hidden)[:, -1].to(self.dtype).T).T

    def _tokens(self, ids, faces, pos):
        return self.embed_tokens[ids] + self.embed_faces[faces] + self.cond_embed[1] + self.embed_positions[pos]

    def _centre_keys(self) -> None:
        """Takes away from the keys what they have in common: their mean over the positions of an empty condition."""
        torch = self.torch
        self.positions, self.max_rows = self.prefix, 1
        self._allocate()
        self.lay_out(self.prefix)
        with torch.no_grad():
            self._prefix(torch.zeros(1, self.prefix, self.hidden), 0)
            mean = self.K[:, 0].float().mean(-1).reshape(self.layers, self.hidden)
            for w, common in zip(self.w, mean):
                w["qkv_b"][self.hidden: 2 * self.hidden] -= common.to(self.dtype)
        self._keys = self._values = self.K = self.V = None

    def _capture(self, b: int, pool) -> dict:
        """A CUDA graph of one pass over the first b rows of the present layout, with its static inputs."""
        torch, capacity = self.torch, self.capacity
        inputs = {k: torch.zeros(b, dtype=torch.long, device=self.device) for k in ("ids", "faces", "pos")}

        def run():
            return self._run(self._tokens(**inputs)[:, None], inputs["pos"][:, None], slice(0, b), capacity).argmax(-1)

        with torch.no_grad():
            run()  # the kernels ready, on the default stream
            graph = torch.cuda.CUDAGraph()
            with torch.cuda.graph(graph, pool=pool):
                chosen = run()
        return {"graph": graph, "inputs": inputs, "chosen": chosen}

    # ------------------------------------------------------------------ the sequences
    def _prefix(self, conds, row: int):
        """The prefill: conds (B, prefix, hidden) into the rows from ``row`` on. Returns the logits."""
        torch, B = self.torch, conds.shape[0]
        pos = torch.arange(self.prefix, device=self.device).repeat(B, 1)
        h = conds.to(self.device, torch.float32) + self.cond_embed[0] + self.embed_positions[:self.prefix]
        return self._run(h, pos, slice(row, row + B), self.prefix)

    def start(self, conds, row: int, tokens: Sequence[int] = (), faces: Sequence[int] = ()) -> list[int]:
        """Sequences in the rows from ``row`` on, one per condition (B, prefix, hidden): the token each one chooses. tokens,
        faces: a single sequence goes on from the tokens it had."""
        return self.scores(conds, row, tokens, faces).argmax(-1).tolist()

    def scores(self, conds, row: int, tokens: Sequence[int] = (), faces: Sequence[int] = ()):
        """What ``start`` chooses from: (B, vocab)."""
        torch = self.torch
        with torch.no_grad():
            logits = self._prefix(conds, row)
            for at in range(0, len(tokens), BLOCK):
                ids, f = (torch.tensor([list(x[at: at + BLOCK])], device=self.device) for x in (tokens, faces))
                pos = torch.arange(self.prefix + at, self.prefix + at + ids.shape[1], device=self.device)[None]
                logits = self._run(self._tokens(ids, f, pos), pos, slice(row, row + 1), int(pos[0, -1]) + 1)
        return logits

    def step(self, ids: Sequence[int], faces: Sequence[int], pos: Sequence[int]) -> list[int]:
        """One pass: a token of each of the first len(ids) rows, at its position; the token each row chooses next."""
        torch, n = self.torch, len(ids)
        if not n:
            return []
        # the rows past n are free: a pad at their position 0
        b = next(x for x in self.buckets(self.capacity) if x >= n) if self._graphs else n
        given = {}
        for name, values, rest in (("ids", ids, PAD), ("faces", faces, PAD), ("pos", pos, 0)):
            given[name] = torch.from_numpy(np.array([*values, *[rest] * (b - n)], dtype=np.int64))
        with torch.no_grad():
            if (self.capacity, b) in self._graphs:
                g = self._graphs[self.capacity, b]
                for name, values in given.items():
                    g["inputs"][name].copy_(values)
                g["graph"].replay()
                return g["chosen"][:n].tolist()
            t = {name: values.to(self.device) for name, values in given.items()}
            h = self._tokens(**t)[:, None]
            return self._run(h, t["pos"][:, None], slice(0, b), self.capacity)[:n].argmax(-1).tolist()

    def describe(self) -> dict:
        return {"positions": self.positions, "graphs": len(self._graphs), "device": self.device,
                "precision": "fp16" if self.dtype == self.torch.float16 else "fp32"}


def meshanything_parts(checkpoint, model=None) -> Parts:
    """The decoder in MeshAnything V2's checkpoint (Hugging Face's model.safetensors), as the on-device package stores it.
    model: its network on the meta device, when there is one already."""
    from pathlib import Path

    from . import ondevice, ondevice_meshanything as mav2

    arch = mav2.architecture(model if model is not None else mav2.meta_model())
    return Parts(*ondevice.decoder_parts(ondevice.MappedStateDict(Path(checkpoint)), "transformer.", arch["cfg"], arch["cond_length"],
                                         cond_ids=(), pos_offset=2, spec_hidden=()))
