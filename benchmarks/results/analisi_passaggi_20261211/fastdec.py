"""Spike: MeshInPainting (spec_long) decoder with a static key/value cache, eager or replayed as a CUDA graph.

Same algorithm as MeshInPaintingReference (models/mesh_wrappers/ondevice_meshinpainting.py): the package's fp16 values,
RMSNorm, rotary positions, 12 query / 3 key-value heads, SwiGLU, her speculator (label_pad). Throwaway code for the
direction analysis, not part of the project.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "models"), str(ROOT)]

import numpy as np  # noqa: E402
import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402

from mesh_wrappers import ondevice as od  # noqa: E402
from mesh_wrappers.ondevice_meshinpainting import FaceIds16  # noqa: E402

PKG = ROOT / "checkpoints" / "ondevice" / "meshinpainting"


class FastMIP:
    def __init__(self, device="cuda", dtype=torch.float32, capacity=2048, batch=1, fuse=True):
        self.dev, self.dt, self.C, self.B = device, dtype, capacity, batch
        dec = od.SafetensorsFile(PKG / "decoder.safetensors")
        spec = od.SafetensorsFile(PKG / "speculator.safetensors")
        self.meta = dec.metadata
        self.L, self.H, self.KV, self.hd, self.D = 30, 12, 3, 64, 768
        self.G = self.H // self.KV
        self.eps = float(self.meta["ln_eps"])
        t = lambda f, n, dt=None: f.tensor(n).to(device=device, dtype=dt or dtype)  # noqa: E731
        f32 = torch.float32
        self.embed_tokens = t(dec, "embed_tokens", f32)
        self.embed_faces = t(dec, "embed_faces", f32)
        self.inv_freq = t(dec, "inv_freq", f32)
        self.norm_w = t(dec, "norm.weight", f32)
        self.lm_head = t(dec, "lm_head.weight")
        self.fuse = fuse
        self.layers = []
        for i in range(self.L):
            p = f"layers.{i}."
            g = lambda n: t(dec, p + n)  # noqa: E731
            gb = lambda n: t(dec, p + n, f32)  # noqa: E731
            lay = {"ln1": gb("ln1.weight"), "ln2": gb("ln2.weight")}
            if fuse:
                lay["qkv"] = torch.cat([g("q.weight"), g("k.weight"), g("v.weight")], 1)
                lay["qkv_b"] = torch.cat([gb("q.bias"), gb("k.bias"), gb("v.bias")])
                lay["gu"] = torch.cat([g("gate.weight"), g("up.weight")], 1)
                lay["gu_b"] = torch.cat([gb("gate.bias"), gb("up.bias")])
            else:
                for n in ("q", "k", "v", "gate", "up"):
                    lay[n], lay[n + "_b"] = g(n + ".weight"), gb(n + ".bias")
            lay["o"], lay["o_b"] = g("o.weight"), gb("o.bias")
            lay["down"], lay["down_b"] = g("down.weight"), gb("down.bias")
            self.layers.append(lay)
        self.spec = {n: t(spec, n, f32 if n.startswith(("ln", "emb")) else None) for n in spec.names()}
        self.alpha = float(spec.metadata["alpha"])
        self.spec_eps = float(spec.metadata["eps"])
        cdt = torch.float32  # cache always fp32 (the reference computes attention in fp32)
        self.K = torch.zeros(self.L, batch, self.KV, capacity, self.hd, device=device, dtype=cdt)
        self.V = torch.zeros_like(self.K)
        self.arangeC = torch.arange(capacity, device=device)

    # ------------------------------------------------------------------ pieces
    def mm(self, x, w, b):
        return (x.to(w.dtype) @ w).float() + b

    def rms(self, x, w):
        return x * torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + self.eps) * w

    def rope(self, x, pos):  # x (B, heads, T, hd), pos (B, T)
        freqs = pos.float()[..., None] * self.inv_freq  # (B, T, hd/2)
        emb = torch.cat([freqs, freqs], -1)[:, None]  # (B, 1, T, hd)
        half = self.hd // 2
        return x * emb.cos() + torch.cat([-x[..., half:], x[..., :half]], -1) * emb.sin()

    def layers_forward(self, h, pos, want=(27, 28, 29)):
        """h (B, T, D) new tokens at positions pos (B, T) (absolute); cache rows written at pos; attention over the
        cache masked to columns <= pos (causal within the new tokens). Returns normed h and speculator state."""
        B, T, _ = h.shape
        allowed = self.arangeC[None, None, :] <= pos[:, :, None]  # (B, T, C)
        allowed = allowed[:, None].repeat(1, self.G, 1, 1).reshape(B, 1, self.G * T, self.C)  # rows r*T+t
        states = []
        for i, lay in enumerate(self.layers):
            if i in want:
                states.append(h[:, -1])
            a = self.rms(h, lay["ln1"])
            if self.fuse:
                qkv = self.mm(a, lay["qkv"], lay["qkv_b"])
                q, k, v = qkv.split([self.D, self.KV * self.hd, self.KV * self.hd], -1)
            else:
                q = self.mm(a, lay["q"], lay["q_b"])
                k = self.mm(a, lay["k"], lay["k_b"])
                v = self.mm(a, lay["v"], lay["v_b"])
            q = q.reshape(B, T, self.H, self.hd).transpose(1, 2)
            k = k.reshape(B, T, self.KV, self.hd).transpose(1, 2)
            v = v.reshape(B, T, self.KV, self.hd).transpose(1, 2)
            q, k = self.rope(q, pos), self.rope(k, pos)
            # write the new keys/values at their positions (per batch row)
            idx = pos[:, None, :, None].expand(B, self.KV, T, self.hd)
            self.K[i].scatter_(2, idx, k.to(self.K.dtype))
            self.V[i].scatter_(2, idx, v.to(self.V.dtype))
            qg = q.reshape(B, self.KV, self.G * T, self.hd)
            att = F.scaled_dot_product_attention(qg, self.K[i].float(), self.V[i].float(), attn_mask=allowed)
            att = att.reshape(B, self.H, T, self.hd).transpose(1, 2).reshape(B, T, self.D)
            h = h + self.mm(att, lay["o"], lay["o_b"])
            a = self.rms(h, lay["ln2"])
            if self.fuse:
                gu = self.mm(a, lay["gu"], lay["gu_b"])
                gt, up = gu.split([1536, 1536], -1)
            else:
                gt, up = self.mm(a, lay["gate"], lay["gate_b"]), self.mm(a, lay["up"], lay["up_b"])
            h = h + self.mm(F.silu(gt) * up, lay["down"], lay["down_b"])
        h = self.rms(h, self.norm_w)
        states.append(h[:, -1])
        return h, torch.cat(states, -1)

    def logits_of(self, h_last):
        return (h_last.to(self.lm_head.dtype) @ self.lm_head).float()

    def embed(self, ids, faces):
        return self.embed_tokens[ids] + self.embed_faces[faces]

    def speculate(self, state, x):
        """state (B, 3072), x (B,) -> y, z (B,) on the device (head 1 reads pad)."""
        s, out, ind = self.spec, [], x
        h = state
        for i in range(2):
            emb = s[f"emb.{i}"][ind if i == 0 else torch.full_like(x, od.PAD)]
            h = (h.to(s[f"proj.{i}.weight"].dtype) @ s[f"proj.{i}.weight"]).float() + emb * self.alpha
            h = h * torch.rsqrt(h.pow(2).mean(-1, keepdim=True) + self.spec_eps) * s[f"ln.{i}.weight"] + s[f"ln.{i}.bias"]
            h = F.gelu(h)
            ind = ((h.to(s[f"head.{i}.weight"].dtype) @ s[f"head.{i}.weight"]).float()).argmax(-1)
            out.append(ind)
        return out[0], out[1]

    # ------------------------------------------------------------------ prefill and step
    @torch.no_grad()
    def prefill(self, cond, row=0):
        """cond (199, 768) -> logits (vocab,), state (3072,); cache rows 0..201 of batch row ``row``."""
        ids = torch.tensor(list(od.COND_IDS) + [od.BOS], device=self.dev)
        x = torch.cat([cond.to(self.dev).float(), self.embed(ids, ids)])[None]  # (1, 202, D)
        n = x.shape[1]
        pos = torch.arange(n, device=self.dev)[None]
        # prefill one row: temporarily view the cache row
        K, V, B = self.K, self.V, self.B
        self.K, self.V, self.B = K[:, row:row + 1], V[:, row:row + 1], 1
        try:
            h, state = self.layers_forward(x, pos)
        finally:
            self.K, self.V, self.B = K, V, B
        return self.logits_of(h[0, -1]), state[0], n

    def make_step(self, T):
        """Static buffers for a step of T new tokens per row; returns (fn, inputs dict)."""
        inp = {"ids": torch.zeros(self.B, T, dtype=torch.long, device=self.dev),
               "faces": torch.zeros(self.B, T, dtype=torch.long, device=self.dev),
               "pos": torch.zeros(self.B, T, dtype=torch.long, device=self.dev)}

        def fn():
            h, state = self.layers_forward(self.embed(inp["ids"], inp["faces"]), inp["pos"])
            logits = self.logits_of(h[:, -1])
            x = logits.argmax(-1)
            y, z = self.speculate(state, x)
            return logits, torch.stack([x, y, z], -1)

        return fn, inp


class Graphed:
    """A CUDA graph of fn() (static inputs updated in place)."""

    def __init__(self, fn, warmup=3):
        s = torch.cuda.Stream()
        s.wait_stream(torch.cuda.current_stream())
        with torch.cuda.stream(s), torch.no_grad():
            for _ in range(warmup):
                fn()
        torch.cuda.current_stream().wait_stream(s)
        self.g = torch.cuda.CUDAGraph()
        with torch.cuda.graph(self.g), torch.no_grad():
            self.out = fn()

    def __call__(self):
        self.g.replay()
        return self.out


def load_conds():
    c = od.SafetensorsFile(PKG / "cond_demo_room.safetensors")
    return {n: c.tensor(n).float() for n in c.names()}


@torch.no_grad()
def generate(m: FastMIP, cond, steps_fns, max_new=1846, budget_s=None, keep_times=True):
    """Greedy + speculator, as MeshInPaintingReference.sample_tokens (refeed bos). steps_fns = {T: (callable, inputs)}.
    Returns tokens (generated ids, specials included), per-step wall times, steps."""
    torch.cuda.synchronize()
    t0 = time.perf_counter()
    logits, state, n = m.prefill(cond)
    x = int(logits.argmax())
    new = [x]
    if x not in od.SPECIAL:
        y, z = m.speculate(state[None], torch.tensor([x], device=m.dev))
        new += [int(y), int(z)]
    tokens = list(new)
    faces = FaceIds16()
    t_prefill = time.perf_counter() - t0
    times = [(len(tokens), time.perf_counter() - t0)]
    bos_pending = True
    steps = 0
    while tokens[-1] != od.EOS and len(tokens) < max_new:
        f = [faces.next(t) for t in new]
        first = n + len(tokens) - len(new)
        if bos_pending:  # her generate feeds the bos again: [bos] + new at first .. ; then every token sits +1
            ids, fs, start, bos_pending = [od.BOS] + new, [od.BOS] + f, first, False
        else:
            ids, fs, start = new, f, first + 1
        T = len(ids)
        fn, inp = steps_fns[T]
        inp["ids"][0].copy_(torch.tensor(ids))
        inp["faces"][0].copy_(torch.tensor(fs))
        inp["pos"][0].copy_(torch.arange(start, start + T))
        logits, xyz = fn()
        xyz = xyz[0].tolist()  # the one host sync of a step
        x = xyz[0]
        new = [x] if x in od.SPECIAL else xyz
        tokens += new
        steps += 1
        if keep_times:
            times.append((len(tokens), time.perf_counter() - t0))
        if budget_s and time.perf_counter() - t0 > budget_s:
            break
    torch.cuda.synchronize()
    return {"tokens": tokens, "steps": steps, "seconds": time.perf_counter() - t0, "prefill_s": t_prefill,
            "times": times}
