"""MeshPad generating several objects at once: every decoder pass advances all of them (batch), on the edge's GPU.

Why: a decoder pass is dominated by reading the weights (~0.7 GB in fp16), the same for one sequence or for six, so
generating the objects in view together costs little more per pass than generating one, and finishes all of them much
sooner than one after the other (models/test_meshpad_batch.py measures it; the edge server uses it with --batch N).

It runs the on-device package (models/export_ondevice.py: the checkpoint's own fp16 weights) with the same algorithm as
MeshPadReference, step for step, so that a batch gives each object exactly the tokens it would get alone (checked in
tests/test_ondevice.py):
* every pass feeds 3 slots per sequence (x, y, z after an x token; one real token and two padded slots after a special
  token), so all sequences share one cache length (+3 per pass) and padded slots are masked out as keys;
* positions, face ids, sampling (SplitMix64 per sequence) and the speculator are those of one sequence alone;
* ``Batch`` is a running batch: a sequence joins between two passes (its prefill goes to the first slots of its own row
  of the cache, the slots the others wrote before it joined are masked out for it: OPT's positions are embeddings added
  to the input, so a key's slot in the cache does not matter) and leaves when it finishes (the last row moves into its
  place), so an object that comes into view does not wait for the others to finish;
* the cache grows by GROW passes at a time and, when it grows, drops the slots no sequence still uses (those written
  before the oldest sequence still running joined) and the rows of the sequences that left.
``BatchWorker`` is the thread that owns a Batch for the server: requests from any thread, results through futures.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from concurrent.futures import Future
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional, Sequence

import numpy as np

from .ondevice import (COND_IDS, EOS, PACKAGES, PAD, SPECIAL, FaceIds, Generation, SafetensorsFile, SplitMix64,
                       detokenize, mesh_tokens, read_manifest, sample_token)
from .progress import params_text, quiet, size_text

SLOTS = 3  # tokens fed per sequence per pass: an x token and the speculator's y and z
GROW = 128  # passes of cache added at a time


@dataclass
class BatchStats:
    passes: int = 0
    seconds: float = 0.0
    prefill_s: float = 0.0
    pass_ms: list = field(default_factory=list)        # wall time of every decoder pass (speculator included)
    batch_sizes: list = field(default_factory=list)    # sequences in each pass
    finished_s: dict = field(default_factory=dict)     # sequence key -> seconds from the start to its last token


@dataclass
class Finished:
    """A sequence that left the batch: its tokens (``complete`` turns them into triangles) and how it was generated."""
    key: object
    out: Generation
    limit: int
    passes: int = 0            # decoder passes it took part in
    rows_sum: int = 0          # sum over those passes of the sequences in the batch
    rows_max: int = 0
    prefill_ms: float = 0.0

    @property
    def rows_mean(self) -> float:
        return self.rows_sum / self.passes if self.passes else 1.0


def complete(f: Finished) -> Generation:
    """Tokens -> triangles (MeshPad's loop_detokenize), outside the batch's thread."""
    o = f.out
    toks = mesh_tokens(o.tokens, f.limit)
    o.n_mesh_tokens = sum(1 for t in toks if t != -1)
    tri, o.detokenize_error = detokenize(toks)
    o.triangles = tri if len(tri) >= 2 else None
    return o


@dataclass
class _Row:
    key: object
    out: Generation
    rng: Optional[SplitMix64]
    faces: FaceIds
    limit: int
    start: int            # cache slot of its first generated token (its prefix is in slots [0, prefix))
    logits: np.ndarray    # the next token is chosen from these
    state: object         # the speculator's input for the next token (4 hidden,)
    t_join: float
    info: Finished
    news: list = field(default_factory=list)  # tokens chosen in this pass, fed to the next one


class BatchedMeshPad:
    """The package's decoder and speculator on one device and dtype, generating a batch of condition embeddings."""

    def __init__(self, folder: Path = PACKAGES / "meshpad", device: str = "cpu", dtype: str = "fp32", progress=None):
        """progress: told each step of the load (begin / advance: the decoder, then the speculator, tensor by tensor)."""
        import torch

        p = progress if progress is not None else quiet

        self.torch = torch
        self.device = device
        self.dtype = torch.float16 if dtype == "fp16" else torch.float32
        self.manifest = read_manifest(folder)
        dec = SafetensorsFile(Path(folder) / self.manifest["files"]["decoder"]["name"])
        spec = SafetensorsFile(Path(folder) / self.manifest["files"]["speculator"]["name"])
        self.dec_meta, self.spec_meta = dec, spec
        self.layers, self.heads = dec.meta_int("layers"), dec.meta_int("heads")

        def load(part: str, file: SafetensorsFile, network: str) -> dict:
            info, names = self.manifest["files"][part], list(file.names())
            p.begin(part, f"{info['name']} {size_text(int(info.get('bytes', 0)))} · {network} · {device} {dtype}",
                    total=len(names))
            out = {}
            for n in names:
                out[n] = file.tensor(n).to(device, self.dtype)
                p.advance(len(out))
            return out

        params = self.manifest.get("params", {})
        self.w = load("decoder", dec, f"ShapeOPT {params_text(params.get('decoder', 0))} · {self.layers} layers")
        self.s = load("speculator", spec, f"MLPSpeculator {params_text(params.get('speculator', 0))}")
        self.hidden, self.eps = dec.meta_int("hidden"), dec.meta_float("ln_eps")
        self.hd = self.hidden // self.heads
        self.spec_at = [k - 1 for k in dec.meta_ints("spec_hidden")]
        self.cond_length = dec.meta_int("cond_length")
        self.prefix = self.cond_length + len(COND_IDS)
        self.max_new_tokens = int(self.manifest["generation"]["max_new_tokens"])

    # ------------------------------------------------------------------ network
    def _layers(self, h, cache, length: int, key_valid, causal: bool):
        """h (B, T, hidden) at cache slots [length, length + T); cache[i] = (K, V) (B, heads, C, hd) written in place;
        key_valid (B, length + T) bool. Returns h and the speculator's hidden states (B, T, 4 hidden)."""
        torch, F = self.torch, self.torch.nn.functional
        w, b, t = self.w, h.shape[0], h.shape[1]
        n = length + t
        mask = key_valid[:, None, None, :n].expand(b, 1, t, n)
        if causal or t > 1:  # a new slot sees the old ones and the new ones up to itself
            tri = torch.ones(t, t, dtype=torch.bool, device=h.device).tril()
            mask = mask.clone()
            mask[:, :, :, length:n] &= tri
        spec = []
        for i in range(self.layers):
            p = f"layers.{i}."
            q = (h @ w[p + "q.weight"] + w[p + "q.bias"]).view(b, t, self.heads, self.hd).transpose(1, 2)
            k = (h @ w[p + "k.weight"] + w[p + "k.bias"]).view(b, t, self.heads, self.hd).transpose(1, 2)
            v = (h @ w[p + "v.weight"] + w[p + "v.bias"]).view(b, t, self.heads, self.hd).transpose(1, 2)
            K, V = cache[i]
            K[:, :, length:n] = k
            V[:, :, length:n] = v
            att = F.scaled_dot_product_attention(q, K[:, :, :n], V[:, :, :n], attn_mask=mask)
            h = h + att.transpose(1, 2).reshape(b, t, self.hidden) @ w[p + "o.weight"] + w[p + "o.bias"]
            h = F.layer_norm(h, (self.hidden,), w[p + "ln1.weight"], w[p + "ln1.bias"], self.eps)
            h = h + F.relu(h @ w[p + "fc1.weight"] + w[p + "fc1.bias"]) @ w[p + "fc2.weight"] + w[p + "fc2.bias"]
            h = F.layer_norm(h, (self.hidden,), w[p + "ln2.weight"], w[p + "ln2.bias"], self.eps)
            if i in self.spec_at:
                spec.append(h)
        return h, torch.cat(spec, dim=-1)

    def _speculate(self, state, tokens):
        """(B, 4 hidden) states and (B,) x tokens -> (B, 2) greedy y, z (MLPSpeculator.generate_suffixes, topk 1)."""
        torch, F = self.torch, self.torch.nn.functional
        s, alpha, eps = self.s, self.spec_meta.meta_float("alpha"), self.spec_meta.meta_float("eps")
        x, ind, out = state, tokens, []
        for i in range(self.spec_meta.meta_int("n_predict")):
            x = x @ s[f"proj.{i}.weight"] + s[f"emb.{i}"][ind] * alpha
            x = x * torch.rsqrt(x.float().pow(2).mean(-1, keepdim=True) + eps).to(x.dtype) * s[f"ln.{i}.weight"] + s[f"ln.{i}.bias"]
            x = F.gelu(x)
            ind = torch.argmax((x @ s[f"head.{i}.weight"]).float(), dim=-1)
            out.append(ind)
        return torch.stack(out, dim=1)

    def _sync(self):
        if self.device.startswith("cuda"):
            self.torch.cuda.synchronize()

    # ------------------------------------------------------------------ generation
    def generate(self, conds: Sequence, seeds: Sequence[Optional[int]], max_new_tokens: Optional[int] = None,
                 speculator: bool = True, stats: Optional[BatchStats] = None) -> list[Generation]:
        """conds: B condition embeddings (199, hidden); seeds: one per sequence (None = greedy). All start together."""
        batch = Batch(self, speculator, stats)
        for i, (c, s) in enumerate(zip(conds, seeds)):
            batch.add(i, c, s, max_new_tokens)
        outs = {}
        while len(batch):
            for f in batch.step():
                outs[f.key] = complete(f)
        batch.stats.seconds += time.perf_counter() - batch.t0
        return [outs[i] for i in range(len(conds))]


class Batch:
    """Sequences generated together; they join (``add``) and leave (``step`` returns the finished ones, ``drop``)
    between two passes. Used by one thread at a time."""

    def __init__(self, gen: BatchedMeshPad, speculator: bool = True, stats: Optional[BatchStats] = None):
        self.gen, self.speculator = gen, speculator
        self.stats = stats if stats is not None else BatchStats()
        self.rows: list[_Row] = []  # row r of the cache = rows[r]
        self.cache = None           # per layer (K, V), each (row capacity, heads, slot capacity, hd)
        self.valid = None           # (row capacity, slot capacity) bool: the keys each row sees
        self.length = gen.prefix    # next slot written, the same for every row
        self.t0 = time.perf_counter()

    def __len__(self) -> int:
        return len(self.rows)

    def keys(self) -> list:
        return [r.key for r in self.rows]

    # ------------------------------------------------------------------ cache
    def _resize(self, row_cap: int, slot_cap: int, drop_to: Optional[int] = None) -> None:
        """New cache tensors with the live rows; drop_to: the slots [prefix, drop_to) are no longer seen by any row and
        are removed (the later ones move down). One layer at a time: the old and the new cache never coexist."""
        g, torch, n = self.gen, self.gen.torch, len(self.rows)
        lo = drop_to if drop_to is not None else g.prefix
        shift = lo - g.prefix
        keep = self.length - shift
        for i in range(g.layers):
            new = []
            for T in self.cache[i]:
                N = T.new_zeros(row_cap, g.heads, slot_cap, g.hd)
                if n:
                    N[:n, :, :g.prefix] = T[:n, :, :g.prefix]
                    N[:n, :, g.prefix:keep] = T[:n, :, lo:self.length]
                new.append(N)
            self.cache[i] = tuple(new)
        valid = torch.zeros(row_cap, slot_cap, dtype=torch.bool, device=g.device)
        if n:
            valid[:n, :g.prefix] = self.valid[:n, :g.prefix]
            valid[:n, g.prefix:keep] = self.valid[:n, lo:self.length]
        self.valid = valid
        self.length = keep
        for r in self.rows:
            r.start -= shift

    def _reset(self) -> None:
        """Empty batch: the cache is freed and the next sequence starts from the first slots again."""
        self.cache = self.valid = None
        self.length = self.gen.prefix

    def _remove(self, k: int) -> None:
        last = len(self.rows) - 1
        if k != last:  # the last row moves into the free one: the rows in use stay the first ones
            n = self.length
            for K, V in self.cache:
                K[k, :, :n] = K[last, :, :n]
                V[k, :, :n] = V[last, :, :n]
            self.valid[k] = self.valid[last]
            self.rows[k] = self.rows[last]
        self.rows.pop()
        if not self.rows:
            self._reset()

    # ------------------------------------------------------------------ joining and leaving
    def add(self, key, cond, seed: Optional[int], max_new_tokens: Optional[int] = None) -> None:
        """Prefill of one sequence into its own row; it takes part in the next pass. seed None = greedy."""
        g, torch, w = self.gen, self.gen.torch, self.gen.w
        tp = time.perf_counter()
        n = len(self.rows)
        with torch.no_grad():
            if self.cache is None:
                cap = g.prefix + SLOTS * GROW
                self.cache = [(torch.zeros(1, g.heads, cap, g.hd, device=g.device, dtype=g.dtype),
                               torch.zeros(1, g.heads, cap, g.hd, device=g.device, dtype=g.dtype))
                              for _ in range(g.layers)]
                self.valid = torch.zeros(1, cap, dtype=torch.bool, device=g.device)
            elif self.valid.shape[0] <= n:
                self._resize(n + 1, self.valid.shape[1])
            self.valid[n] = False
            self.valid[n, :g.prefix] = True
            ids = torch.tensor(COND_IDS, device=g.device)
            x = torch.cat([w["embed_tokens"][ids] + w["embed_faces"][ids], cond.to(g.device, g.dtype)])[None]
            x = x + w["cond_embed"][0]
            pos = torch.cat([w["embed_cond_positions"][ids + 2], w["embed_positions"][2: 2 + g.cond_length]])
            view = [(K[n:n + 1], V[n:n + 1]) for K, V in self.cache]
            h, spec = g._layers(x + pos, view, 0, self.valid[n:n + 1], causal=True)
            logits = (h[0, -1] @ w["lm_head.weight"]).float().cpu().numpy()
            state = spec[0, -1]
        g._sync()
        ms = (time.perf_counter() - tp) * 1e3
        self.stats.prefill_s += ms / 1e3
        limit = int(max_new_tokens or g.max_new_tokens)
        self.rows.append(_Row(key, Generation(), None if seed is None else SplitMix64(seed), FaceIds(), limit,
                              self.length, logits, state, tp, Finished(key, None, limit, prefill_ms=ms)))

    def drop(self, key) -> Optional[Finished]:
        """Takes a sequence out before its end (time budget): what it generated so far, truncated."""
        for k, r in enumerate(self.rows):
            if r.key == key:
                r.out.truncated = True
                r.out.seconds = time.perf_counter() - r.t_join
                self._remove(k)
                r.info.out = r.out
                return r.info
        return None

    def step(self) -> list[Finished]:
        """One token choice per sequence (+ the speculator's y, z) and one decoder pass for those that go on.
        Returns the sequences that finished (eos or their max_new_tokens)."""
        g, torch, w = self.gen, self.gen.torch, self.gen.w
        cfg = g.manifest["generation"]
        tp = time.perf_counter()
        done: list[Finished] = []
        with torch.no_grad():
            xs = [sample_token(r.logits, r.rng, cfg["top_k"], cfg["top_p"], cfg["temperature"]) for r in self.rows]
            need = [k for k, x in enumerate(xs) if self.speculator and x not in SPECIAL]
            for r, x in zip(self.rows, xs):
                r.news = [x]
            if need:
                yz = g._speculate(torch.stack([self.rows[k].state for k in need]),
                                  torch.tensor([xs[k] for k in need], device=g.device)).cpu().tolist()
                for k, (y, z) in zip(need, yz):
                    self.rows[k].news += [y, z]
            for r in self.rows:
                o = r.out
                o.spec.append(r.news[1:] if len(r.news) > 1 else None)
                o.tokens += r.news
            ended = [k for k, r in enumerate(self.rows) if r.out.tokens[-1] == EOS or len(r.out.tokens) >= r.limit]
            now = time.perf_counter()
            for k in reversed(ended):  # from the last: a row that moves into a free one has already been looked at
                r = self.rows[k]
                r.out.truncated = r.out.tokens[-1] != EOS
                r.out.seconds = now - r.t_join
                r.info.out = r.out
                self.stats.finished_s[r.key] = now - self.t0
                done.append(r.info)
                self._remove(k)
            done.reverse()
            if self.rows:
                self._pass()
                self.stats.pass_ms.append((time.perf_counter() - tp) * 1e3)
        return done

    def _pass(self) -> None:
        g, torch, w = self.gen, self.gen.torch, self.gen.w
        n = len(self.rows)
        if self.length + SLOTS > self.valid.shape[1]:  # grow; drop the slots and rows nobody uses any more
            lo = min(r.start for r in self.rows)
            keep = self.length - (lo - g.prefix)
            self._resize(n, keep + SLOTS * GROW, lo if lo > g.prefix else None)
        tok = torch.full((n, SLOTS), PAD, dtype=torch.long)
        fac = torch.full((n, SLOTS), PAD, dtype=torch.long)
        posi = torch.zeros((n, SLOTS), dtype=torch.long)
        last = []
        for k, r in enumerate(self.rows):
            first = g.prefix + len(r.out.tokens) - len(r.news)  # position = index in the sequence, not cache slot
            for j, tv in enumerate(r.news):
                tok[k, j], fac[k, j], posi[k, j] = tv, r.faces.next(tv), first + j
            self.valid[k, self.length: self.length + len(r.news)] = True
            last.append(len(r.news) - 1)
        tok, fac, posi = tok.to(g.device), fac.to(g.device), posi.to(g.device)
        x = w["embed_tokens"][tok] + w["embed_faces"][fac] + w["cond_embed"][1] + w["embed_positions"][posi]
        view = [(K[:n], V[:n]) for K, V in self.cache]
        h, spec = g._layers(x, view, self.length, self.valid[:n], causal=False)
        rix = torch.arange(n, device=g.device)
        lix = torch.tensor(last, device=g.device)
        logits = (h[rix, lix] @ w["lm_head.weight"]).float().cpu().numpy()
        state = spec[rix, lix]
        for k, r in enumerate(self.rows):
            r.logits, r.state = logits[k], state[k]
            r.out.steps += 1
            r.info.passes += 1
            r.info.rows_sum += n
            r.info.rows_max = max(r.info.rows_max, n)
        self.length += SLOTS
        self.stats.passes += 1
        self.stats.batch_sizes.append(n)


class BudgetExceeded(RuntimeError):
    """A sequence was taken out of the batch because its time budget ran out."""

    def __init__(self, finished: Finished, budget_s: float):
        super().__init__(f"{budget_s:g} s budget exceeded after {len(finished.out.tokens)} tokens")
        self.finished = finished


@dataclass(eq=False)  # a job is a dict key (BatchStats.finished_s) and compared by identity
class _Job:
    cond: object
    seed: Optional[int]
    budget_s: Optional[float]
    max_new_tokens: Optional[int]
    future: Future
    t_submit: float
    on_tokens: Optional[Callable] = None
    sent: int = 0  # tokens already given to on_tokens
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


class Cancelled(RuntimeError):
    """A sequence was taken out of the batch because its listener (on_tokens) left."""

    def __init__(self, finished: Finished):
        super().__init__(f"the client left after {len(finished.out.tokens)} tokens")
        self.finished = finished


class BatchWorker:
    """The thread that owns a Batch: ``submit`` from any thread queues a condition; it joins the running batch between
    two passes as long as fewer than max_rows sequences are in it, and its Finished (or the exception) comes back
    through the future. ``Finished.key`` is the job: ``t_submit`` / ``t_join`` tell how long it waited for a row."""

    def __init__(self, gen: BatchedMeshPad, max_rows: int, speculator: bool = True):
        self.gen, self.max_rows, self.speculator = gen, max(1, int(max_rows)), speculator
        self._queue: deque[_Job] = deque()
        self._cv = threading.Condition()
        self._closed = False
        self.running = 0  # sequences in the batch, for /health
        self._thread = threading.Thread(target=self._run, name="meshpad-batch", daemon=True)
        self._thread.start()

    def submit(self, cond, seed: Optional[int], budget_s: Optional[float] = None,
               max_new_tokens: Optional[int] = None, on_tokens: Optional[Callable] = None) -> Future:
        """on_tokens(ids), called by the batch's thread after every pass with the new tokens of this sequence, the bos it
        starts with included (it must return at once); returning False = nobody listens any more: it is dropped."""
        job = _Job(cond, seed, budget_s, max_new_tokens, Future(), time.perf_counter(), on_tokens)
        with self._cv:
            if self._closed:
                raise RuntimeError("the batch worker is closed")
            self._queue.append(job)
            self._cv.notify()
        return job.future

    def waiting(self) -> int:
        with self._cv:
            return len(self._queue)

    def close(self) -> None:
        with self._cv:
            self._closed = True
            self._cv.notify()
        self._thread.join(timeout=30)

    def _run(self) -> None:
        batch = Batch(self.gen, self.speculator)
        while True:
            with self._cv:
                while not self._queue and not len(batch) and not self._closed:
                    self._cv.wait()
                if self._closed:
                    jobs = list(self._queue) + batch.keys()
                    self._queue.clear()
                    for job in jobs:
                        job.future.set_exception(RuntimeError("the server is stopping"))
                    return
                joining = []
                while self._queue and len(batch) + len(joining) < self.max_rows:
                    joining.append(self._queue.popleft())
            try:
                for job in joining:
                    job.t_join = time.perf_counter()
                    job.deadline = job.t_join + job.budget_s if job.budget_s else None
                    batch.add(job, job.cond, job.seed, job.max_new_tokens)
                    joining = joining[1:]
                now = time.perf_counter()
                for job in [j for j in batch.keys() if j.deadline is not None and now > j.deadline]:
                    job.future.set_exception(BudgetExceeded(batch.drop(job), job.budget_s))
                self.running = len(batch)
                finished = batch.step() if len(batch) else []
            except BaseException as e:  # out of memory or a bug: every sequence of the batch fails, the batch restarts
                e = e.with_traceback(None)  # the traceback's frames hold the failed pass's tensors
                for job in joining + batch.keys():
                    if not job.future.done():
                        job.future.set_exception(e)
                batch = Batch(self.gen, self.speculator)
                self.running = 0
                if not isinstance(e, Exception):
                    raise
                continue
            for f in finished:
                f.key.deliver(f.out.tokens)
                f.key.future.set_result(f)
            for job in [r.key for r in batch.rows if not r.key.deliver(r.out.tokens)]:
                job.future.set_exception(Cancelled(batch.drop(job)))
            self.running = len(batch)
