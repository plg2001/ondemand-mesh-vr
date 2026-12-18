"""MeshInPainting (spec_long) generating several objects per decoder pass, from the on-device package.

Why (docs/analisi_svolta.md): a decoder pass costs almost the same whatever it carries (it reads every weight and
launches about a thousand small operations), so the edge should put as many objects as it can in each pass and make
each pass as cheap as possible. On the GT 1030 one pass takes 56-59 ms launched operation by operation, 30-36 ms
replayed as a CUDA graph, and 56.6 ms carrying 8 objects (7.1 ms each).

The algorithm is MeshInPaintingReference's (ondevice_meshinpainting.py), step for step, so every sequence gets the
tokens it gets alone (tests/test_passes.py; models/check_passes.py on the real weights):
* fp32 weights (the package's fp16 values, exactly) and an fp32 key/value cache of fixed size, (layers, rows, kv
  heads, capacity, head dim), indexed by the sequence's own absolute position: a pass writes its keys (after the
  rotation) at their positions, then attends to the columns <= each token's position, so a row's earlier occupant,
  or the padding written past a row's end, is never seen;
* a sequence joins with its own prefill (condition, [bos, eos], bos) and first step (her generate feeds the bos again:
  [bos, x, y, z]), then every pass feeds 3 slots per row: x, y, z after an x token, or the special token and two
  padding slots (written at the next positions, overwritten before anyone attends to them);
* the choice is made inside the pass: argmax, then the speculator's y and z (head 1 reads the pad token, as her
  speculator_append), so one read of (rows, 3) tokens per pass is the only wait for the device;
* a row that finishes is replaced by the last one (its cache rows copied), so the active rows are always [0, n);
* what the prefill and the first step leave depends on the sketch only, so it is kept (``start``): a sketch seen before
  joins by copying its 9.5 MB of cache, a few ms instead of about 250, and shows its first triangle one pass later;
* on a GPU under 4 GB the rows are short (SHORT_ROW), so that 8 fit in the memory the other programs leave: a sequence
  that fills its row is set aside on the CPU and goes on when the others have finished, in the same memory laid out as
  fewer rows of CAPACITY positions.
On CUDA every pass is replayed from a CUDA graph captured for its (rows, cache columns) bucket.
"""
from __future__ import annotations

import copy
import threading
import time
from collections import OrderedDict, deque
from concurrent.futures import Future
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional, Sequence

import numpy as np

from .ondevice import BOS, COND_IDS, EOS, PAD, SPECIAL, SafetensorsFile, detokenize, mesh_tokens, read_manifest
from .ondevice_meshinpainting import FaceIds16

CAPACITY = 2048  # positions per row: ShapeLlama's max_position_embeddings
BATCH_BUCKETS = (1, 2, 4, 8)
CAPACITY_BUCKETS = (512, 1024, 1536, 2048)
SHORT_ROW = 1280  # positions per row on a small GPU: about 1070 tokens (demo_room's 12 objects take 43 to 885)
SMALL_GPU = 4 * 2**30  # bytes
SLOTS = 3  # tokens fed per row per pass
STARTS = 32  # sketches whose start is kept, the latest used (9.5 MB each in the CPU's memory)


def fit_rows(free_bytes: int, rows: int, capacity: int, bytes_per_position: int, margin: int = 160 * 2**20) -> int:
    """Rows whose cache (capacity positions each) fits in free_bytes after a margin for the passes' work memory: at
    least 1, at most ``rows``. On a 2 GB GPU this keeps the cache out of Windows' silent spill into system RAM."""
    per_row = capacity * bytes_per_position
    if free_bytes <= margin:
        return 1
    return max(1, min(rows, (free_bytes - margin) // per_row))


def lay_out_rows(free_bytes: int, total_bytes: int, rows: int, capacity: int,
                 bytes_per_position: int) -> tuple[int, int]:
    """(rows, positions per row) on a GPU: short rows on a small one, if together they can also make a long one."""
    if total_bytes < SMALL_GPU and capacity > SHORT_ROW:
        n = fit_rows(free_bytes, rows, SHORT_ROW, bytes_per_position)
        if n * SHORT_ROW >= capacity:
            return n, SHORT_ROW
    return fit_rows(free_bytes, rows, capacity, bytes_per_position), capacity


@dataclass
class PassResult:
    tokens: list = field(default_factory=list)  # every generated id, specials included (Generation.tokens)
    steps: int = 0                              # decoder passes after the prefill (Generation.steps)
    truncated: bool = False
    prefill_s: float = 0.0
    decode_s: float = 0.0
    rows_sum: int = 0                           # sum over its passes of the rows in each pass
    rows_max: int = 0
    limit: int = 0                              # max_new_tokens it was generated with (mesh_tokens' buffer)

    @property
    def rows_mean(self) -> float:
        return self.rows_sum / self.steps if self.steps else 1.0


def complete(result: PassResult) -> tuple[np.ndarray, bool]:
    """Tokens -> triangles and the error mark, as MeshInPaintingReference.generate (her output keeps the bos)."""
    return detokenize(mesh_tokens([BOS] + list(result.tokens), result.limit))


@dataclass(eq=False)  # compared by identity: it may hold tensors
class _Row:
    key: object
    result: PassResult
    faces: FaceIds16
    pending: list      # tokens chosen by the last pass, fed by the next one
    next_pos: int      # position of pending[0]
    t_decode: float    # when its prefill ended
    cache: Optional[tuple] = None  # (keys, values) on the CPU while the sequence is set aside


@dataclass
class _Start:
    """A sketch's sequence after its prefill and first step, the same at every request."""
    keys: object       # (layers, kv heads, positions, head dim), on the CPU
    values: object
    tokens: list       # those chosen so far
    faces: FaceIds16
    pending: list
    next_pos: int      # = positions


def _buckets(limit: int, choices: Sequence[int]) -> tuple[int, ...]:
    return tuple(sorted({c for c in choices if c < limit} | {limit}))


def size_text(n: int) -> str:
    """Bytes as an engineer reads them: 288 MB, 1.21 GB (powers of 1024)."""
    return f"{n / 2**30:.2f} GB" if n >= 2**30 else f"{n / 2**20:.0f} MB" if n >= 2**20 else f"{n / 2**10:.0f} KB"


class _Quiet:
    """Nobody follows the load's steps (the default of ``progress``; edge.startup.StartupStatus is the listener)."""

    def begin(self, phase: str, text: str = "", total: Optional[int] = None) -> None:
        pass

    def advance(self, done: Optional[int] = None, text: Optional[str] = None) -> None:
        pass


quiet = _Quiet()


class PassEngine:
    """The package's decoder and speculator on one device, generating up to ``rows`` sequences per pass."""

    def __init__(self, folder: Path, device: str = "cpu", rows: int = 8, capacity: int = CAPACITY,
                 graphs: bool = True, starts: int = STARTS, short: Optional[int] = None, progress=None):
        """capacity: positions of the longest sequence; short: positions per row, None = as the GPU allows
        (lay_out_rows); progress: told each step of the load (begin / advance: decoder layers, speculator, KV cache,
        CUDA graphs)."""
        import torch

        p = progress if progress is not None else quiet

        self.torch = torch
        self.folder, self.device = Path(folder), device
        self.manifest = read_manifest(self.folder)
        files = self.manifest["files"]
        if "speculator" not in files:
            raise ValueError(f"{self.folder}: the pass engine runs MeshInPainting spec_long (decoder + speculator)")
        dec = SafetensorsFile(self.folder / files["decoder"]["name"])
        spec = SafetensorsFile(self.folder / files["speculator"]["name"])
        m = dec.metadata
        if m.get("arch") != "llama" or m.get("face_rule") != "llama16" or dec.meta_int_or("refeed_bos", 0) != 1:
            raise ValueError(f"{self.folder}: not a MeshInPainting package (arch {m.get('arch')})")
        self.layers, self.heads, self.kv = dec.meta_int("layers"), dec.meta_int("heads"), dec.meta_int("kv_heads")
        self.hidden, self.hd, self.ffn = dec.meta_int("hidden"), dec.meta_int("head_dim"), dec.meta_int("ffn")
        self.group = self.heads // self.kv
        self.eps = dec.meta_float("ln_eps")
        self.want = sorted(dec.meta_ints("spec_hidden"))
        self.prefix = dec.meta_int("cond_length") + len(COND_IDS) + 1
        params = self.manifest.get("params", {})
        p.begin("decoder", f"{files['decoder']['name']} {size_text(int(files['decoder'].get('bytes', 0)))} · ShapeLlama "
                           f"{params.get('decoder', 0) / 1e6:.1f} M · {self.layers} layers · {device} fp32",
                total=self.layers)
        f32 = torch.float32
        t = lambda f, n: f.tensor(n).to(device=device, dtype=f32)  # noqa: E731
        self.embed_tokens, self.embed_faces = t(dec, "embed_tokens"), t(dec, "embed_faces")
        self.inv_freq, self.norm_w, self.lm_head = t(dec, "inv_freq"), t(dec, "norm.weight"), t(dec, "lm_head.weight")
        self.w = []
        for i in range(self.layers):
            g = lambda n: t(dec, f"layers.{i}.{n}")  # noqa: E731
            self.w.append({
                "ln1": g("ln1.weight"), "ln2": g("ln2.weight"),
                "qkv": torch.cat([g("q.weight"), g("k.weight"), g("v.weight")], 1),
                "qkv_b": torch.cat([g("q.bias"), g("k.bias"), g("v.bias")]),
                "o": g("o.weight"), "o_b": g("o.bias"),
                "gu": torch.cat([g("gate.weight"), g("up.weight")], 1),
                "gu_b": torch.cat([g("gate.bias"), g("up.bias")]),
                "down": g("down.weight"), "down_b": g("down.bias")})
            p.advance(i + 1)
        p.begin("speculator", f"{files['speculator']['name']} {size_text(int(files['speculator'].get('bytes', 0)))} · "
                              f"MLPSpeculator {params.get('speculator', 0) / 1e6:.1f} M · {device} fp32")
        self.s = {n: t(spec, n) for n in spec.names()}
        self.n_predict = spec.meta_int("n_predict")
        self.alpha, self.spec_eps = spec.meta_float("alpha"), spec.meta_float("eps")
        self.label_pad = spec.metadata.get("inds") == "label_pad"

        self.longest = int(capacity)
        self.max_new_tokens = self.longest - self.prefix - 4 - SLOTS  # the last pass still fits in the cache
        self.bytes_per_position = self.layers * 2 * self.kv * self.hd * 4
        if str(device).startswith("cuda"):
            free, total = torch.cuda.mem_get_info(torch.device(device))
            if short is None:
                rows, short = lay_out_rows(free, total, rows, self.longest, self.bytes_per_position)
            else:
                rows = fit_rows(free, rows, short, self.bytes_per_position)
        self.rows, self.short = int(rows), int(short or self.longest)  # how many at a time, positions each
        self.long_rows = self.rows * self.short // self.longest  # the same memory as rows for the longest sequences
        if not self.long_rows:
            raise ValueError(f"{self.rows} rows of {self.short} positions cannot hold a sequence of {self.longest}")
        size = self.layers * self.rows * self.kv * self.short * self.hd  # the cache's memory: K and V are views of it
        p.begin("cache", f"KV cache {self.rows} row{'s' if self.rows != 1 else ''} × {self.short} positions · "
                         f"{self.layers} layers × {self.kv} kv × {self.hd} · {size_text(2 * size * 4)} fp32")
        self._keys = torch.zeros(size, device=device, dtype=f32)
        self._values = torch.zeros(size, device=device, dtype=f32)
        self.columns = torch.arange(self.longest, device=device)
        self.use_graphs = bool(graphs) and str(device).startswith("cuda")
        self._rows: list[_Row] = []
        self._aside: list[_Row] = []  # sequences that outgrew their short row, in order
        self._starts: OrderedDict = OrderedDict()  # start -> _Start, the latest used last
        self.max_starts = int(starts)
        self._graphs: dict = {}
        if self.use_graphs:  # before any sequence: the warm-up passes write rows nobody uses yet
            pool = torch.cuda.graph_pool_handle()  # one memory pool: the graphs never run at the same time
            shapes = {}
            for long in ([True, False] if self.short < self.longest else [False]):
                self._lay_out(long)
                shapes[long] = [(b, c) for b in self.batch_buckets for c in self.capacity_buckets]
            n = sum(len(v) for v in shapes.values())
            text = f"CUDA graphs · {n} shapes (rows × cache columns)"
            p.begin("graphs", text, total=n)
            for long, pairs in shapes.items():
                self._lay_out(long)
                for b, c in pairs:
                    self._graphs[(self.capacity, b, c)] = self._capture(b, c, pool)
                    p.advance(len(self._graphs))
            free, total = torch.cuda.mem_get_info(torch.device(device))
            p.advance(text=f"{text} · VRAM {size_text(total - free)}/{size_text(total)}")
        self._lay_out(False)

    def _lay_out(self, long: bool) -> None:
        """The cache's memory as short rows, or as the fewer long ones it holds (only when no row is in use)."""
        places, self.capacity = (self.long_rows, self.longest) if long else (self.rows, self.short)
        shape = (self.layers, places, self.kv, self.capacity, self.hd)
        size = self.layers * places * self.kv * self.capacity * self.hd
        self.K, self.V = self._keys[:size].view(shape), self._values[:size].view(shape)
        self.batch_buckets = _buckets(places, BATCH_BUCKETS)
        self.capacity_buckets = tuple(c for c in _buckets(self.capacity, CAPACITY_BUCKETS) if not long or c > self.short)

    def __len__(self) -> int:
        return len(self._rows) + len(self._aside)

    def room(self) -> int:
        """How many sequences can join now: none while one that outgrew its row waits for a long one or is in it."""
        return 0 if self._aside or self.capacity > self.short else self.rows - len(self._rows)

    def describe(self) -> dict:
        return {"rows": self.rows, "capacity": self.short, "longest": self.longest, "device": self.device,
                "precision": "fp32", "graphs": len(self._graphs), "starts": len(self._starts)}

    def keys(self) -> list:
        return [r.key for r in self._rows + self._aside]

    def items(self) -> list:
        """(key, result so far) of every sequence not finished."""
        return [(r.key, r.result) for r in self._rows + self._aside]

    def reset(self) -> None:
        """Forgets every sequence (after a failed pass): the rows are free again."""
        self._rows.clear()
        self._aside.clear()
        self._lay_out(False)

    # ------------------------------------------------------------------ network (graph-capturable: no host sync)
    def _rms(self, x, w):
        return x * self.torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + self.eps) * w

    def _rope(self, x, pos):
        """x (B, heads, T, hd), pos (B, T): transformers' LlamaRotaryEmbedding (default rope, fp32)."""
        freqs = pos.float()[..., None] * self.inv_freq
        emb = self.torch.cat([freqs, freqs], -1)[:, None]
        half = self.hd // 2
        return x * emb.cos() + self.torch.cat([-x[..., half:], x[..., :half]], -1) * emb.sin()

    def _run(self, h, pos, last, rows: slice, columns: int):
        """h (B, T, hidden) input embeddings at positions pos (B, T) of the cache rows ``rows``; attention over the
        first ``columns`` cache positions. Returns the logits (B, vocab) and the next tokens x, y, z (B, 3) chosen at
        each row's position ``last`` (B,)."""
        torch, F = self.torch, self.torch.nn.functional
        B, T, _ = h.shape
        G, kv, hd = self.group, self.kv, self.hd
        allowed = self.columns[:columns][None, None, :] <= pos[:, :, None]  # (B, T, columns)
        allowed = allowed[:, None].expand(B, G, T, columns).reshape(B, 1, G * T, columns)
        idx = pos[:, None, :, None].expand(B, kv, T, hd)
        states = {}
        for i, w in enumerate(self.w):
            if i in self.want:
                states[i] = h
            a = self._rms(h, w["ln1"])
            q, k, v = (a @ w["qkv"] + w["qkv_b"]).split([self.hidden, kv * hd, kv * hd], -1)
            q = self._rope(q.reshape(B, T, self.heads, hd).transpose(1, 2), pos)
            k = self._rope(k.reshape(B, T, kv, hd).transpose(1, 2), pos)
            v = v.reshape(B, T, kv, hd).transpose(1, 2)
            K, V = self.K[i, rows], self.V[i, rows]
            K.scatter_(2, idx, k)
            V.scatter_(2, idx, v)
            att = F.scaled_dot_product_attention(q.reshape(B, kv, G * T, hd), K[:, :, :columns], V[:, :, :columns],
                                                 attn_mask=allowed)
            h = h + att.reshape(B, self.heads, T, hd).transpose(1, 2).reshape(B, T, self.hidden) @ w["o"] + w["o_b"]
            a = self._rms(h, w["ln2"])
            gate, up = (a @ w["gu"] + w["gu_b"]).split([self.ffn, self.ffn], -1)
            h = h + (F.silu(gate) * up) @ w["down"] + w["down_b"]
        h = self._rms(h, self.norm_w)
        states[self.layers] = h
        at = torch.arange(B, device=h.device)
        state = torch.cat([states[k][at, last] for k in self.want], -1)
        logits = h[at, last] @ self.lm_head
        x = logits.argmax(-1)
        return logits, torch.stack([x, *self._speculate(state, x)], -1)

    def _speculate(self, state, x):
        """IBM's MLPSpeculator, greedy, as MeshInPaintingReference.speculate for every row: y, z (B,)."""
        torch, F, s = self.torch, self.torch.nn.functional, self.s
        out, ind, h = [], x, state
        for i in range(self.n_predict):
            emb = s[f"emb.{i}"][ind if (i == 0 or not self.label_pad) else torch.full_like(x, PAD)]
            h = h @ s[f"proj.{i}.weight"] + emb * self.alpha
            h = h * torch.rsqrt(h.pow(2).mean(-1, keepdim=True) + self.spec_eps) * s[f"ln.{i}.weight"] + s[f"ln.{i}.bias"]
            h = F.gelu(h)
            ind = (h @ s[f"head.{i}.weight"]).argmax(-1)
            out.append(ind)
        return out

    def _columns(self, top: int) -> int:
        """The smallest cache bucket holding positions 0..top."""
        return next(c for c in self.capacity_buckets if c > top)

    def _capture(self, b: int, c: int, pool) -> dict:
        """A CUDA graph of one pass over rows [0, b) and cache columns [0, c), with its static inputs."""
        torch, dev = self.torch, self.device
        st = {"ids": torch.full((b, SLOTS), PAD, dtype=torch.long, device=dev),
              "fac": torch.full((b, SLOTS), PAD, dtype=torch.long, device=dev),
              "pos": torch.arange(SLOTS, device=dev).repeat(b, 1),
              "last": torch.zeros(b, dtype=torch.long, device=dev)}

        def fn():
            return self._run(self.embed_tokens[st["ids"]] + self.embed_faces[st["fac"]], st["pos"], st["last"],
                             slice(0, b), c)

        with torch.no_grad():  # the warm-up on the default stream: one of its own would keep 20 MB per graph
            fn()
        graph = torch.cuda.CUDAGraph()
        with torch.cuda.graph(graph, pool=pool), torch.no_grad():
            _, xyz = fn()
        return {"graph": graph, "inputs": st, "xyz": xyz}

    def _pass(self, b: int, c: int, ids, fac, pos, last, n: int) -> list:
        """One pass over rows [0, b) (the first n active) and cache columns [0, c): the next x, y, z of each active
        row. Replayed from its CUDA graph, or launched operation by operation: the same computation."""
        torch = self.torch
        arrays = {"ids": ids, "fac": fac, "pos": pos, "last": last}
        with torch.no_grad():
            if self.use_graphs:
                g = self._graphs[(self.capacity, b, c)]
                for name, a in arrays.items():
                    g["inputs"][name].copy_(torch.from_numpy(a))
                g["graph"].replay()
                return g["xyz"][:n].tolist()
            t = {name: torch.from_numpy(a).to(self.device) for name, a in arrays.items()}
            _, xyz = self._run(self.embed_tokens[t["ids"]] + self.embed_faces[t["fac"]], t["pos"], t["last"],
                               slice(0, b), c)
            return xyz[:n].tolist()

    # ------------------------------------------------------------------ sequences
    def _end(self, row_result: PassResult, next_pos: int) -> bool:
        toks = row_result.tokens
        return toks[-1] == EOS or len(toks) >= row_result.limit or next_pos + SLOTS > self.longest

    def _finish(self, r: _Row, now: float) -> PassResult:
        r.result.truncated = r.result.tokens[-1] != EOS
        r.result.decode_s = now - r.t_decode
        return r.result

    def _remove(self, k: int) -> None:
        last = len(self._rows) - 1
        if k != last:  # the last row moves into the freed one: active rows stay [0, n)
            self.K[:, k].copy_(self.K[:, last])
            self.V[:, k].copy_(self.V[:, last])
            self._rows[k] = self._rows[last]
        self._rows.pop()

    def _set_aside(self, k: int) -> None:
        """Row k is full: its sequence leaves with its cache and waits for a long row."""
        r = self._rows[k]
        r.cache = tuple(m[:, k, :, :r.next_pos].to("cpu", copy=True) for m in (self.K, self.V))
        self._aside.append(r)
        self._remove(k)

    def _resume(self) -> None:
        """The sequences set aside take the long rows, as many as there are, when the short ones have finished."""
        if self.capacity == self.short:
            if self._rows or not self._aside:
                return
            self._lay_out(True)
        while self._aside and len(self._rows) < self.long_rows:
            r, k = self._aside.pop(0), len(self._rows)
            for memory, kept in zip((self.K, self.V), r.cache):
                memory[:, k, :, :r.next_pos].copy_(kept)
            r.cache = None
            self._rows.append(r)
        if not self._rows:
            self._lay_out(False)

    def knows(self, start) -> bool:
        """This sketch joins without a prefill."""
        return start in self._starts

    def prepare(self, start, cond) -> None:
        """Computes and keeps a sketch's start, using a free row for a moment."""
        key = object()
        if not self.knows(start) and self.join(key, cond, start=start) is None:
            self.drop(key)

    def _join_known(self, key, start, result: PassResult) -> None:
        kept, k, t0 = self._starts[start], len(self._rows), time.perf_counter()
        self._starts.move_to_end(start)
        self.K[:, k, :, :kept.next_pos].copy_(kept.keys)
        self.V[:, k, :, :kept.next_pos].copy_(kept.values)
        result.tokens += kept.tokens
        result.steps = result.rows_sum = result.rows_max = 1  # its first step, whenever it was made
        now = time.perf_counter()
        result.prefill_s = now - t0
        self._rows.append(_Row(key, result, copy.copy(kept.faces), list(kept.pending), kept.next_pos, now))

    def _keep(self, start, k: int, row: _Row) -> None:
        n = row.next_pos
        self._starts[start] = _Start(self.K[:, k, :, :n].to("cpu", copy=True), self.V[:, k, :, :n].to("cpu", copy=True),
                                     list(row.result.tokens), copy.copy(row.faces), list(row.pending), n)
        while len(self._starts) > self.max_starts:
            self._starts.popitem(last=False)

    def join(self, key, cond, max_new_tokens: Optional[int] = None, start=None) -> Optional[PassResult]:
        """A new sequence in the first free row: its prefill and first step, alone. Returns its result if it is
        already finished (then it takes no row), else None. start: the sketch's key, to keep what they leave and take
        it from there the next time."""
        torch = self.torch
        if not self.room():
            raise RuntimeError(f"no free row ({self.rows}, {len(self)} sequences not finished)")
        want = int(max_new_tokens or self.manifest["generation"]["max_new_tokens"])
        result = PassResult(limit=min(want, self.max_new_tokens))
        if start is not None and self.knows(start) and result.limit > len(self._starts[start].tokens):
            return self._join_known(key, start, result)
        k = len(self._rows)
        rows = slice(k, k + 1)
        t0 = time.perf_counter()
        with torch.no_grad():
            ids = torch.tensor(list(COND_IDS) + [BOS], device=self.device)
            h = torch.cat([cond.to(self.device, torch.float32), self.embed_tokens[ids] + self.embed_faces[ids]])[None]
            pos = torch.arange(h.shape[1], device=self.device)[None]
            last = torch.tensor([h.shape[1] - 1], device=self.device)
            _, xyz = self._run(h, pos, last, rows, self._columns(self.prefix - 1))
            x, y, z = xyz[0].tolist()
            new = [x] if x in SPECIAL else [x, y, z]
            result.tokens += new
            result.prefill_s = time.perf_counter() - t0
            t_decode = time.perf_counter()
            faces = FaceIds16()
            if self._end(result, self.prefix + 1):
                return self._finish(_Row(key, result, faces, [], 0, t_decode), time.perf_counter())
            fed = [BOS] + new  # her generate feeds the bos again, then the tokens, from the prefix's end
            face_ids = [BOS] + [faces.next(tk) for tk in new]
            ids = torch.tensor([fed], device=self.device)
            fac = torch.tensor([face_ids], device=self.device)
            pos = torch.arange(self.prefix, self.prefix + len(fed), device=self.device)[None]
            last = torch.tensor([len(fed) - 1], device=self.device)
            h = self.embed_tokens[ids] + self.embed_faces[fac]
            _, xyz = self._run(h, pos, last, rows, self._columns(self.prefix + len(fed) - 1))
            x, y, z = xyz[0].tolist()
        result.steps, result.rows_sum, result.rows_max = 1, 1, 1
        new = [x] if x in SPECIAL else [x, y, z]
        result.tokens += new
        row = _Row(key, result, faces, new, self.prefix + len(fed), t_decode)
        if self._end(result, row.next_pos):
            return self._finish(row, time.perf_counter())
        self._rows.append(row)
        if start is not None:
            self._keep(start, k, row)
        return None

    def step(self) -> list[tuple[object, PassResult]]:
        """One pass for every active row; returns the sequences that finished, as (key, result)."""
        n = len(self._rows)
        if not n:
            return []
        b = next(x for x in self.batch_buckets if x >= n)  # rows past n: pad at positions 0..2 of free rows
        ids = np.full((b, SLOTS), PAD, dtype=np.int64)
        fac = np.full((b, SLOTS), PAD, dtype=np.int64)
        pos = np.tile(np.arange(SLOTS, dtype=np.int64), (b, 1))
        last = np.zeros(b, dtype=np.int64)
        for k, r in enumerate(self._rows):
            fed = r.pending
            ids[k, :len(fed)] = fed
            fac[k, :len(fed)] = [r.faces.next(tk) for tk in fed]
            pos[k] = np.arange(r.next_pos, r.next_pos + SLOTS)  # padding slots: the next positions, overwritten later
            last[k] = len(fed) - 1
        xyz = self._pass(b, self._columns(int(pos.max())), ids, fac, pos, last, n)
        now = time.perf_counter()
        ended = []
        for k, r in enumerate(self._rows):
            res = r.result
            res.steps += 1
            res.rows_sum += n
            res.rows_max = max(res.rows_max, n)
            x = xyz[k][0]
            new = [x] if x in SPECIAL else list(xyz[k])
            res.tokens += new
            r.next_pos += len(r.pending)
            r.pending = new
            if self._end(res, r.next_pos) or r.next_pos + SLOTS > self.capacity:
                ended.append(k)
        done = []
        for k in reversed(ended):
            r = self._rows[k]
            if self._end(r.result, r.next_pos):
                done.append((r.key, self._finish(r, now)))
                self._remove(k)
            else:
                self._set_aside(k)
        self._resume()
        return done

    def drop(self, key) -> PassResult:
        """Takes a sequence out (its time budget ran out): what it generated so far, truncated."""
        k = next(i for i, r in enumerate(self._rows + self._aside) if r.key == key)
        r = (self._rows + self._aside)[k]
        result = self._finish(r, time.perf_counter())
        result.truncated = True
        if k < len(self._rows):
            self._remove(k)
        else:
            self._aside.remove(r)
        self._resume()
        return result

    def generate(self, conds: Sequence, max_new_tokens: Optional[int] = None,
                 starts: Optional[Sequence] = None) -> list[PassResult]:
        """All the conditions, as many at a time as there are rows (the others join as rows free up). starts: the
        sketches' keys (join)."""
        queue = list(enumerate(conds))
        out: list[Optional[PassResult]] = [None] * len(queue)
        while queue or len(self):
            while queue and self.room():
                i, c = queue.pop(0)
                finished = self.join(i, c, max_new_tokens, start=starts[i] if starts else None)
                if finished is not None:
                    out[i] = finished
            for key, result in self.step():
                out[key] = result
        return out


# ----------------------------------------------------------------------------- the server's thread
@dataclass
class Finished:
    """A sequence that left the engine: ``key`` is its job; t_submit / t_join tell how long it waited for a row."""
    key: object
    result: PassResult
    t_submit: float
    t_join: float


class BudgetExceeded(RuntimeError):
    """A sequence was taken out of the engine because its time budget ran out."""

    def __init__(self, finished: Finished, budget_s: float):
        super().__init__(f"{budget_s:g} s budget exceeded after {len(finished.result.tokens)} tokens")
        self.finished = finished


class Cancelled(RuntimeError):
    """A sequence was taken out of the engine because its listener (on_tokens) left."""

    def __init__(self, finished: Finished):
        super().__init__(f"the client left after {len(finished.result.tokens)} tokens")
        self.finished = finished


@dataclass(eq=False)  # compared by identity: the engine's row key
class _Job:
    cond: object
    budget_s: Optional[float]
    max_new_tokens: Optional[int]
    future: Future
    t_submit: float
    on_tokens: Optional[Callable] = None
    start: object = None  # the sketch's key (PassEngine.join)
    sent: int = 0         # tokens already given to on_tokens
    t_join: float = 0.0
    deadline: Optional[float] = None

    def deliver(self, tokens: list) -> bool:
        """The tokens generated since the last delivery, to the listener; False when it has left."""
        if self.on_tokens is None or len(tokens) == self.sent:
            return True
        new, self.sent = list(tokens[self.sent:]), len(tokens)
        try:
            return self.on_tokens(new) is not False
        except Exception:  # a listener that can no longer receive (its event loop closed) has left
            return False


class PassWorker:
    """The thread that owns a PassEngine: ``submit`` from any thread queues a condition; it joins between two passes
    while a row is free (arrival order) and its Finished (or the exception) comes back through the future. As
    meshpad_batch.BatchWorker: a failed pass fails every sequence in it and the engine starts empty again."""

    def __init__(self, engine: PassEngine):
        self.engine = engine
        self._queue: deque[_Job] = deque()
        self._spare: deque = deque()  # (start, condition, future) to prepare when there is nothing else to do
        self._cv = threading.Condition()
        self._closed = False
        self.running = 0  # sequences in the engine, for /health
        self._thread = threading.Thread(target=self._run, name="meshinpainting-passes", daemon=True)
        self._thread.start()

    def submit(self, cond, budget_s: Optional[float] = None, max_new_tokens: Optional[int] = None,
               on_tokens: Optional[Callable] = None, start=None) -> Future:
        """on_tokens(ids), called by the engine's thread after the join and after every pass with the new tokens of this
        sequence (it must return at once); returning False = nobody listens any more: the sequence is dropped. start:
        the sketch's key (PassEngine.join)."""
        job = _Job(cond, budget_s, max_new_tokens, Future(), time.perf_counter(), on_tokens, start)
        with self._cv:
            if self._closed:
                raise RuntimeError("the pass worker is closed")
            self._queue.append(job)
            self._cv.notify()
        return job.future

    def prepare(self, start, cond) -> Future:
        """Has a sketch's start computed (PassEngine.prepare) as soon as no request is waiting or being generated."""
        future = Future()
        with self._cv:
            if self._closed:
                raise RuntimeError("the pass worker is closed")
            self._spare.append((start, cond, future))
            self._cv.notify()
        return future

    def waiting(self) -> int:
        with self._cv:
            return len(self._queue)

    def close(self) -> None:
        with self._cv:
            self._closed = True
            self._cv.notify()
        self._thread.join(timeout=30)

    @staticmethod
    def _done(job: _Job, result: PassResult) -> None:
        job.future.set_result(Finished(job, result, job.t_submit, job.t_join))

    def _run(self) -> None:
        e = self.engine
        while True:
            with self._cv:
                while not self._queue and not len(e) and not self._spare and not self._closed:
                    self._cv.wait()
                if self._closed:
                    jobs = list(self._queue) + e.keys()
                    futures = [job.future for job in jobs] + [future for _, _, future in self._spare]
                    self._queue.clear()
                    self._spare.clear()
                    e.reset()
                    self.running = 0
                    for future in futures:
                        future.set_exception(RuntimeError("the server is stopping"))
                    return
                # the sketches whose start is known join at once; of the others one at a time, with a pass in between: the
                # first object waiting shows its first piece without waiting for the others' prefills
                joining, prefills = [], 0
                while self._queue and len(joining) < e.room() and (e.knows(self._queue[0].start) or not prefills):
                    prefills += not e.knows(self._queue[0].start)
                    joining.append(self._queue.popleft())
                spare = self._spare.popleft() if self._spare and not joining and not len(e) else None
            if spare is not None:
                start, cond, future = spare
                try:
                    e.prepare(start, cond)
                    future.set_result(None)
                except Exception as ex:  # its request will compute it, or fail by itself
                    e.reset()
                    future.set_exception(ex)
                continue
            try:
                for job in joining:
                    job.t_join = time.perf_counter()
                    job.deadline = job.t_join + job.budget_s if job.budget_s else None
                    finished = e.join(job, job.cond, job.max_new_tokens, start=job.start)
                    joining = joining[1:]
                    if finished is not None:
                        job.deliver(finished.tokens)
                        self._done(job, finished)
                self._hand_out()
                now = time.perf_counter()
                for job in [j for j in e.keys() if j.deadline is not None and now > j.deadline]:
                    result = e.drop(job)
                    job.future.set_exception(BudgetExceeded(Finished(job, result, job.t_submit, job.t_join),
                                                            job.budget_s))
                self.running = len(e)
                done = e.step() if len(e) else []
            except BaseException as ex:  # out of memory or a bug: every sequence in the engine fails, it restarts
                ex = ex.with_traceback(None)  # the traceback's frames hold the failed pass's tensors
                for job in joining + e.keys():
                    if not job.future.done():
                        job.future.set_exception(ex)
                e.reset()
                self.running = 0
                if not isinstance(ex, Exception):
                    raise
                continue
            for job, result in done:
                job.deliver(result.tokens)
                self._done(job, result)
            self._hand_out()
            self.running = len(e)

    def _hand_out(self) -> None:
        """The new tokens of every sequence still running, to its listener; those whose listener left are dropped."""
        for job, result in self.engine.items():
            if not job.deliver(result.tokens):
                job.future.set_exception(Cancelled(Finished(job, self.engine.drop(job), job.t_submit, job.t_join)))
