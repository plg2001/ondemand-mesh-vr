"""MeshPad generating several objects at once: every decoder pass advances all of them (batch), on the edge's GPU.

Why: a decoder pass is dominated by reading the weights (~0.7 GB in fp16), the same for one sequence or for six, so
generating the objects in view together should cost little more per pass than generating one, and finish all of them
much sooner than one after the other. This module measures that (models/test_meshpad_batch.py); the server still serves
one object at a time.

It runs the on-device package (models/export_ondevice.py: the checkpoint's own fp16 weights) with the same algorithm as
MeshPadReference, step for step, so that a batch gives each object exactly the tokens it would get alone (checked in
tests/test_ondevice.py):
* every pass feeds 3 slots per sequence (x, y, z after an x token; one real token and two padded slots after a special
  token), so all sequences share one cache length (prefix + 3 per pass) and padded slots are masked out as keys;
* positions, face ids, sampling (SplitMix64 per sequence) and the speculator are those of one sequence alone;
* a finished sequence leaves the batch (its rows of the cache are dropped), so the passes get cheaper as objects finish.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Sequence

import numpy as np

from .ondevice import (COND_IDS, EOS, PACKAGES, PAD, SPECIAL, FaceIds, Generation, SafetensorsFile, SplitMix64,
                       detokenize, mesh_tokens, read_manifest, sample_token)

SLOTS = 3  # tokens fed per sequence per pass: an x token and the speculator's y and z
GROW = 128  # passes of cache added at a time


@dataclass
class BatchStats:
    passes: int = 0
    seconds: float = 0.0
    prefill_s: float = 0.0
    pass_ms: list = field(default_factory=list)        # wall time of every decoder pass (speculator included)
    batch_sizes: list = field(default_factory=list)    # sequences in each pass
    finished_s: dict = field(default_factory=dict)     # sequence index -> seconds from the start to its last token


class BatchedMeshPad:
    """The package's decoder and speculator on one device and dtype, generating a batch of condition embeddings."""

    def __init__(self, folder: Path = PACKAGES / "meshpad", device: str = "cpu", dtype: str = "fp32"):
        import torch

        self.torch = torch
        self.device = device
        self.dtype = torch.float16 if dtype == "fp16" else torch.float32
        self.manifest = read_manifest(folder)
        dec = SafetensorsFile(Path(folder) / self.manifest["files"]["decoder"]["name"])
        spec = SafetensorsFile(Path(folder) / self.manifest["files"]["speculator"]["name"])
        self.dec_meta, self.spec_meta = dec, spec
        self.w = {n: dec.tensor(n).to(device, self.dtype) for n in dec.names()}
        self.s = {n: spec.tensor(n).to(device, self.dtype) for n in spec.names()}
        self.layers, self.heads = dec.meta_int("layers"), dec.meta_int("heads")
        self.hidden, self.eps = dec.meta_int("hidden"), dec.meta_float("ln_eps")
        self.hd = self.hidden // self.heads
        self.spec_at = [k - 1 for k in dec.meta_ints("spec_hidden")]
        self.cond_length = dec.meta_int("cond_length")
        self.prefix = self.cond_length + len(COND_IDS)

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
        """conds: B condition embeddings (199, hidden); seeds: one per sequence (None = greedy)."""
        torch = self.torch
        g = self.manifest["generation"]
        limit = int(max_new_tokens or g["max_new_tokens"])
        stats = stats if stats is not None else BatchStats()
        t0 = time.perf_counter()
        w, dev, b = self.w, self.device, len(conds)
        outs = [Generation() for _ in range(b)]
        rngs = [None if s is None else SplitMix64(s) for s in seeds]
        faces = [FaceIds() for _ in range(b)]
        capacity = self.prefix + SLOTS * GROW  # grows by GROW passes: the cache is sized by what is generated
        with torch.no_grad():
            cache = [(torch.zeros(b, self.heads, capacity, self.hd, device=dev, dtype=self.dtype),
                      torch.zeros(b, self.heads, capacity, self.hd, device=dev, dtype=self.dtype)) for _ in range(self.layers)]
            valid = torch.zeros(b, capacity, dtype=torch.bool, device=dev)
            valid[:, :self.prefix] = True
            ids = torch.tensor(COND_IDS, device=dev)
            head = w["embed_tokens"][ids] + w["embed_faces"][ids]
            x = torch.cat([head.expand(b, -1, -1), torch.stack([c.to(dev, self.dtype) for c in conds])], dim=1)
            x = x + w["cond_embed"][0]
            pos = torch.cat([w["embed_cond_positions"][ids + 2], w["embed_positions"][2: 2 + self.cond_length]])
            h, spec = self._layers(x + pos, cache, 0, valid, causal=True)
            logits = (h[:, -1] @ w["lm_head.weight"]).float().cpu().numpy()
            state = spec[:, -1]
            self._sync()
            stats.prefill_s += time.perf_counter() - t0
            length = self.prefix
            active = list(range(b))  # original index of each row
            while active:
                tp = time.perf_counter()
                rows = len(active)
                xs = [sample_token(logits[r], rngs[i], g["top_k"], g["top_p"], g["temperature"]) for r, i in enumerate(active)]
                need = [r for r, xv in enumerate(xs) if speculator and xv not in SPECIAL]
                news = [[xv] for xv in xs]
                if need:
                    yz = self._speculate(state[need], torch.tensor([xs[r] for r in need], device=dev)).cpu().tolist()
                    for r, (y, z) in zip(need, yz):
                        news[r] += [y, z]
                keep = []
                for r, i in enumerate(active):
                    o = outs[i]
                    o.spec.append(news[r][1:] if len(news[r]) > 1 else None)
                    o.tokens += news[r]
                    done = o.tokens[-1] == EOS or len(o.tokens) >= limit
                    o.truncated = done and o.tokens[-1] != EOS
                    if not done:
                        keep.append(r)
                    else:
                        stats.finished_s[i] = time.perf_counter() - t0
                if len(keep) < rows:  # finished sequences leave the batch
                    idx = torch.tensor(keep, device=dev, dtype=torch.long)
                    cache = [(K.index_select(0, idx), V.index_select(0, idx)) for K, V in cache]
                    valid = valid.index_select(0, idx)
                    active = [active[r] for r in keep]
                    news = [news[r] for r in keep]
                if not active:
                    break
                rows = len(active)
                if length + SLOTS > valid.shape[1]:
                    extra = SLOTS * GROW
                    cache = [(torch.cat([K, K.new_zeros(rows, self.heads, extra, self.hd)], dim=2),
                              torch.cat([V, V.new_zeros(rows, self.heads, extra, self.hd)], dim=2)) for K, V in cache]
                    valid = torch.cat([valid, valid.new_zeros(rows, extra)], dim=1)
                tok = torch.full((rows, SLOTS), PAD, dtype=torch.long)
                fac = torch.full((rows, SLOTS), PAD, dtype=torch.long)
                posi = torch.zeros((rows, SLOTS), dtype=torch.long)
                last = []
                for r, i in enumerate(active):
                    new = news[r]
                    first = self.prefix + len(outs[i].tokens) - len(new)
                    for j, tv in enumerate(new):
                        tok[r, j], fac[r, j], posi[r, j] = tv, faces[i].next(tv), first + j
                    valid[r, length: length + len(new)] = True
                    last.append(len(new) - 1)
                tok, fac, posi = tok.to(dev), fac.to(dev), posi.to(dev)
                x = w["embed_tokens"][tok] + w["embed_faces"][fac] + w["cond_embed"][1] + w["embed_positions"][posi]
                h, spec = self._layers(x, cache, length, valid, causal=False)
                rix = torch.arange(rows, device=dev)
                lix = torch.tensor(last, device=dev)
                logits = (h[rix, lix] @ w["lm_head.weight"]).float().cpu().numpy()
                state = spec[rix, lix]
                length += SLOTS
                for i in active:
                    outs[i].steps += 1
                stats.passes += 1
                stats.batch_sizes.append(rows)
                stats.pass_ms.append((time.perf_counter() - tp) * 1e3)
        stats.seconds += time.perf_counter() - t0
        for o in outs:
            toks = mesh_tokens(o.tokens, limit)
            o.n_mesh_tokens = sum(1 for t in toks if t != -1)
            tri, o.detokenize_error = detokenize(toks)
            o.triangles = tri if len(tri) >= 2 else None
        return outs
