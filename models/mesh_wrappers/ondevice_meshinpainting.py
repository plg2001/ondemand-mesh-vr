"""MeshInPainting (Claudia's model) packaged for the headset, and a PyTorch reference of what the app computes with it.

The package, ``checkpoints/ondevice/meshinpainting/`` (models/export_ondevice.py --model meshinpainting), holds:

    manifest.json            model "meshinpainting", input "sketch" (strokes red, as her training data), greedy decoding
    encoder.safetensors      RADIO v2.5-H (the same tensors as MeshPad's package: her addition.pth holds RADIO
                             bit-identical to MeshPad's) + her cond_head_proj / cond_proj + the vision_norm LayerNorm
    decoder.safetensors      ShapeLlama (metadata arch "llama"): 30 pre-norm Llama layers (RMSNorm, rotary positions,
                             12 query / 3 key-value heads, SwiGLU MLP, biases), the token and face-id embeddings
                             (16 categories), the final norm and lm_head, and inv_freq for the rotary positions
    speculator.safetensors   spec_long only: IBM's MLPSpeculator (state = hidden states 27, 28, 29 and the final one)

Every value goes through fp16 (matrices and tables stored in fp16, vectors and inv_freq as fp32 of fp16 values), as her
loader does (auto_load_model.load_add_model: model.half(), then generate_meshes.py model.float()).

What the app computes (``MeshInPaintingReference``, fp32 with the package's values, the same algorithm as her code):
  - the prefix: the 199 condition embeddings (RADIO -> projections -> vision_norm), then the condition ids [bos, eos]
    and a bos (token embedding + face-id embedding rows 0, 1, 0), at positions 0..201 (rotary: absolute index);
  - every new token: token embedding + face-id embedding (face_ids_from_sequence: 0-2 specials, 3 the strip separator,
    4 + 3 * min(vertex in strip, 3) + coordinate) at the next positions, attending to the cache. Her
    prepare_inputs_for_generation feeds the tokens of input_ids not yet in the cache, and counts the bos that starts
    input_ids as not cached although its embedding ends the prompt: the first step feeds it again ([bos, x, y, z] at
    positions 202..205), so every generated token sits one position further (decoder metadata refeed_bos);
  - greedy choice of the next token; with the speculator (her speculator_append), after an x token that is not special
    (0, 1, 2, 131) the speculator adds y and z: head 0 from the state of the last position and x, head 1 from head 0's
    state and the token pad (2), as her label [x, pad, pad] makes MLPSpeculator.forward do; argmax each.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Optional, Sequence

import numpy as np

from . import ondevice as od
from .ondevice import PAD, TensorSpec, _linear, _table, _vec

DEFAULT = od.PACKAGES / "meshinpainting"
GENERATION = {"greedy": True, "top_k": 50, "top_p": 0.95, "temperature": 0.8, "attempts": 1}  # her greedy default


def _r16(t):
    import torch

    return t.to(torch.float16).float()


def llama_decoder_parts(sd, prefix: str, cfg, inv_freq, cond_length: int,
                        spec_hidden: Sequence[int] = ()) -> tuple[list[TensorSpec], dict]:
    """ShapeLlama's tensors (``prefix`` "transformer.") and metadata."""
    m = prefix + "model."
    specs = [_table("embed_tokens", sd[m + "embed_tokens.weight"]),
             _table("embed_faces", sd[prefix + "token_embed_positions.weight"]),
             _vec("inv_freq", _r16(inv_freq))]
    n_layers = int(cfg.num_hidden_layers)
    for i in range(n_layers):
        p, a, f = f"{m}layers.{i}.", f"{m}layers.{i}.self_attn.", f"{m}layers.{i}.mlp."
        specs += [_vec(f"layers.{i}.ln1.weight", _r16(sd[p + "input_layernorm.weight"]))]
        for n in ("q", "k", "v", "o"):
            specs += _linear(f"layers.{i}.{n}", sd[a + f"{n}_proj.weight"], _r16(sd[a + f"{n}_proj.bias"]))
        specs += [_vec(f"layers.{i}.ln2.weight", _r16(sd[p + "post_attention_layernorm.weight"]))]
        for n in ("gate", "up", "down"):
            specs += _linear(f"layers.{i}.{n}", sd[f + f"{n}_proj.weight"], _r16(sd[f + f"{n}_proj.bias"]))
    specs += [_vec("norm.weight", _r16(sd[m + "norm.weight"])), *_linear("lm_head", sd[prefix + "lm_head.weight"])]
    vocab = int(sd[prefix + "lm_head.weight"].shape[0])
    heads, kv_heads, hidden = int(cfg.num_attention_heads), int(cfg.num_key_value_heads), int(cfg.hidden_size)
    meta = {"arch": "llama", "layers": n_layers, "heads": heads, "kv_heads": kv_heads, "hidden": hidden,
            "head_dim": hidden // heads, "ffn": int(cfg.intermediate_size), "ln_eps": repr(float(cfg.rms_norm_eps)),
            "vocab": vocab, "n_discrete": od.N_DISCRETE, "bos": od.BOS, "eos": od.EOS, "pad": PAD, "sep": od.SEP,
            "cond_length": int(cond_length), "cond_ids": ",".join(map(str, od.COND_IDS)), "prefix": "cond,ids,bos",
            "face_rule": "llama16", "refeed_bos": 1, "spec_hidden": ",".join(map(str, spec_hidden)),
            "max_positions": int(cfg.max_position_embeddings)}
    return specs, meta


def manifest(files: dict, max_new_tokens: int, variant: str, source: Optional[dict] = None,
             params: Optional[dict] = None, speculator_required: bool = False) -> dict:
    return {
        "format": od.FORMAT, "model": "meshinpainting", "display": "MeshInPainting", "kind": "meshinpainting",
        "variant": variant, "input": "sketch",
        # spec_long (--joint_speculator): its decoder never learnt y and z, so the app always uses the speculator
        "speculator_required": bool(speculator_required),
        "id": od.hashlib.sha256("".join(f["sha256"] for f in files.values()).encode()).hexdigest()[:16],
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "exporter": "models/export_ondevice.py --model meshinpainting",
        "source": source or {}, "files": files, "conditions": {},
        "sketch": {"size": 224, "white": 1.0, "stroke": 0.0, "red": True},
        "generation": {**GENERATION, "max_new_tokens": int(max_new_tokens)},
        "params": params or {},
    }


def export_meshinpainting(out: Path = DEFAULT, variant: Optional[str] = None, log=print) -> dict:
    """Writes the package from checkpoints/meshinpainting/<variant> (default: the wrapper's, spec_long).
    Peak RAM: the memory-mapped checkpoint plus one tensor."""
    import torch

    from .loading import read_lock
    from .meshinpainting import MeshInPaintingWrapper

    t0 = time.perf_counter()
    w = MeshInPaintingWrapper(variant=variant, device="cpu")
    ok, msg = w.weights_available()
    if not ok:
        raise FileNotFoundError(f"MeshInPainting weights not available: {msg}")
    meta_model = w.instantiate_meta()  # architecture (meta device); buffers such as inv_freq are real
    radio = meta_model.vision_tower.model
    cfg = meta_model.transformer.config
    assert cfg.model_type == "shape_llama" and not getattr(cfg, "vertex_indices_enabled", False)
    rope = meta_model.transformer.model.rotary_emb
    assert getattr(rope, "rope_type", "default") == "default" and float(getattr(rope, "attention_scaling", 1.0)) == 1.0
    sd = torch.load(w.checkpoint_file(), map_location="cpu", mmap=True, weights_only=True)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for stale in out.glob("cond_*.safetensors"):  # conditions of another package
        stale.unlink()

    enc_specs, enc_meta = od.radio_parts(sd, "vision_tower.", radio, round16=True)
    vn = meta_model.vision_norm
    enc_specs += [*_linear("cond_head_proj", sd["cond_head_proj.weight"], _r16(sd["cond_head_proj.bias"])),
                  *_linear("cond_proj", sd["cond_proj.weight"], _r16(sd["cond_proj.bias"])),
                  _vec("vision_norm.weight", _r16(sd["vision_norm.weight"])),
                  _vec("vision_norm.bias", _r16(sd["vision_norm.bias"]))]
    enc_meta.update(out_dim=int(sd["cond_proj.weight"].shape[0]), vision_norm_eps=repr(float(vn.eps)))
    log(f"encoder: RADIO v2.5-H, {enc_meta['depth']} blocks + projections + vision_norm ...")
    files = {"encoder": od.write_safetensors(out / "encoder.safetensors", enc_specs, enc_meta)}

    spec_hidden = ()
    if w.uses_speculator:
        n = int(cfg.num_hidden_layers)
        spec_hidden = (n - 3, n - 2, n - 1, n)  # her speculator_append: hidden_states[-4:], the last one normed
    dec_specs, dec_meta = llama_decoder_parts(sd, "transformer.", cfg, rope.inv_freq, int(meta_model.cond_length),
                                              spec_hidden)
    dec_meta["max_new_tokens"] = int(od.wrapper_max_new_tokens(meta_model))
    log(f"decoder: ShapeLlama, {dec_meta['layers']} layers, {dec_meta['heads']}/{dec_meta['kv_heads']} heads, hidden "
        f"{dec_meta['hidden']} ...")
    files["decoder"] = od.write_safetensors(out / "decoder.safetensors", dec_specs, dec_meta)
    params = {"encoder": od.count_params(enc_specs), "decoder": od.count_params(dec_specs)}
    lock = read_lock().get("weights", {})
    v = w.variant
    source = {"variant": v, "addition.pth": lock.get(f"meshinpainting/{v}/addition.pth", {}).get("sha256"),
              "radio": lock.get("radio_v2.5-h", {}).get("sha256")}
    if w.uses_speculator:
        spec_sd = torch.load(w.weights_dir / "speculator.pth", map_location="cpu", mmap=True, weights_only=True)
        spec_specs, spec_meta = od.speculator_parts(spec_sd)
        spec_meta["inds"] = "label_pad"  # head i > 0 gets the token pad, not head i - 1's guess
        files["speculator"] = od.write_safetensors(out / "speculator.safetensors", spec_specs, spec_meta)
        params["speculator"] = od.count_params(spec_specs)
        source["speculator.pth"] = lock.get(f"meshinpainting/{v}/speculator.pth", {}).get("sha256")
        log("speculator: IBM's MLPSpeculator, 2 heads ...")
    elif (out / "speculator.safetensors").exists():
        (out / "speculator.safetensors").unlink()
    man = manifest(files, dec_meta["max_new_tokens"], v, source, params, speculator_required=w.uses_speculator)
    od.write_manifest(out, man)
    log(f"package written to {out} in {time.perf_counter() - t0:.0f} s "
        f"({sum(f['bytes'] for f in files.values()) / 2**30:.2f} GB)")
    return man


# ----------------------------------------------------------------------------- what the app computes
class FaceIds16:
    """Her face_ids_from_sequence, one token at a time (the sequence starts after the bos, which resets it)."""

    def __init__(self):
        self.v = self.c = 0

    def next(self, token: int) -> int:
        if token in (od.BOS, od.EOS, PAD):
            self.v = self.c = 0
            return token
        if token == od.SEP:
            self.v = self.c = 0
            return 3
        face = 4 + 3 * min(self.v, 3) + self.c
        self.c += 1
        if self.c == 3:
            self.c = 0
            self.v += 1
        return face


class MeshInPaintingReference(od.MeshPadReference):
    """The on-device algorithm (fp32, the package's values): RADIO + projections + vision_norm (MeshPadReference's
    encoder), the Llama decoder with a key/value cache split as the app's graph computes it, her speculator."""

    def __init__(self, folder: Path = DEFAULT, parts: Sequence[str] = ("encoder", "decoder", "speculator")):
        super().__init__(folder, parts)

    @property
    def prefix_length(self) -> int:
        return self.files["decoder"].meta_int("cond_length") + len(self.cond_ids) + 1  # + the bos

    def face_ids(self):
        return FaceIds16()

    def _rope(self, x, positions):
        """x (heads, T, hd); rotary positions as transformers' LlamaRotaryEmbedding (default rope, fp32)."""
        torch = self.torch
        inv = self.w("decoder", "inv_freq")
        freqs = positions.float()[:, None] * inv[None, :]
        emb = torch.cat([freqs, freqs], dim=-1)
        half = x.shape[-1] // 2
        return x * emb.cos() + torch.cat([-x[..., half:], x[..., :half]], dim=-1) * emb.sin()

    def _rms(self, x, weight):
        eps = self.files["decoder"].meta_float("ln_eps")
        return x * self.torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + eps) * weight

    def _llama(self, h, positions, kv: Optional[list]):
        """The layers on the new tokens h (T, hidden) at ``positions``; kv[i] = (K, V) cached, (kv_heads, P, hd).
        Returns the final normed h, the new (k, v) per layer (after the rotation) and the speculator state of the
        last token (transformers' hidden_states[k]: k < layers = output of layer k - 1, k = layers the normed one)."""
        torch, F = self.torch, self.torch.nn.functional
        d, m = (lambda n: self.w("decoder", n)), self.files["decoder"]
        heads, kvh, hd = m.meta_int("heads"), m.meta_int("kv_heads"), m.meta_int("head_dim")
        layers, g, t = m.meta_int("layers"), m.meta_int("heads") // m.meta_int("kv_heads"), h.shape[0]
        want = set(m.meta_ints("spec_hidden"))
        mask_new = torch.triu(torch.full((t, t), float("-inf")), diagonal=1)
        states, new_kv = {}, []
        for i in range(layers):
            if i in want:
                states[i] = h[-1]
            p = f"layers.{i}."
            a = self._rms(h, d(p + "ln1.weight"))
            q = (a @ d(p + "q.weight") + d(p + "q.bias")).reshape(t, heads, hd).transpose(0, 1)
            k = (a @ d(p + "k.weight") + d(p + "k.bias")).reshape(t, kvh, hd).transpose(0, 1)
            v = (a @ d(p + "v.weight") + d(p + "v.bias")).reshape(t, kvh, hd).transpose(0, 1)
            q, k = self._rope(q, positions), self._rope(k, positions)
            qg = (q * hd ** -0.5).reshape(kvh, g * t, hd)  # query head j * g + r reads key/value head j
            s_new = (qg @ k.transpose(-1, -2)).reshape(kvh, g, t, t) + mask_new
            s_new = s_new.reshape(kvh, g * t, t)
            if kv is not None:  # one softmax over the cached and the new keys, as the app's graph
                s_old = qg @ kv[i][0].transpose(-1, -2)
                top = torch.maximum(s_old.amax(-1, keepdim=True), s_new.amax(-1, keepdim=True))
                e_old, e_new = torch.exp(s_old - top), torch.exp(s_new - top)
                att = (e_old @ kv[i][1] + e_new @ v) / (e_old.sum(-1, keepdim=True) + e_new.sum(-1, keepdim=True))
            else:
                att = torch.softmax(s_new, dim=-1) @ v
            att = att.reshape(heads, t, hd).transpose(0, 1).reshape(t, heads * hd)
            h = h + att @ d(p + "o.weight") + d(p + "o.bias")
            a = self._rms(h, d(p + "ln2.weight"))
            mlp = F.silu(a @ d(p + "gate.weight") + d(p + "gate.bias")) * (a @ d(p + "up.weight") + d(p + "up.bias"))
            h = h + mlp @ d(p + "down.weight") + d(p + "down.bias")
            new_kv.append((k, v))
        h = self._rms(h, d("norm.weight"))
        if layers in want:
            states[layers] = h[-1]
        state = torch.cat([states[k] for k in sorted(want)]) if want else None
        return h, new_kv, state

    def prefill(self, cond):
        """[condition embeddings, embeddings of [bos, eos] and of a bos] at positions 0..prefix-1 -> logits of the
        first token, speculator state, cache."""
        torch = self.torch
        self._bos_pending = bool(self.files["decoder"].meta_int_or("refeed_bos", 0))
        d = lambda n: self.w("decoder", n)  # noqa: E731
        ids = torch.tensor(list(self.cond_ids) + [od.BOS], dtype=torch.long)  # face ids = the ids: 0, 1, 0
        with torch.no_grad():
            x = torch.cat([cond.float(), d("embed_tokens")[ids] + d("embed_faces")[ids]])
            h, kv, state = self._llama(x, torch.arange(x.shape[0]), None)
            return h[-1] @ d("lm_head.weight"), state, kv

    def step(self, tokens: Sequence[int], first_index: int, faces: Sequence[int], kv: list):
        """New tokens; first_index = prefix + tokens generated before them. With refeed_bos the first step is
        [bos] + tokens from position first_index, and every generated token sits at its index + 1."""
        torch = self.torch
        d = lambda n: self.w("decoder", n)  # noqa: E731
        tokens, faces, start = list(tokens), list(faces), first_index
        if self.files["decoder"].meta_int_or("refeed_bos", 0):
            if getattr(self, "_bos_pending", False):
                tokens, faces, self._bos_pending = [od.BOS] + tokens, [od.BOS] + faces, False
            else:
                start = first_index + 1
        ids, f = torch.tensor(tokens), torch.tensor(faces)
        with torch.no_grad():
            x = d("embed_tokens")[ids] + d("embed_faces")[f]
            h, new_kv, state = self._llama(x, torch.arange(start, start + len(tokens)), kv)
            kv = [(torch.cat([K, k], dim=1), torch.cat([V, v], dim=1)) for (K, V), (k, v) in zip(kv, new_kv)]
            return h[-1] @ d("lm_head.weight"), state, kv

    def generate(self, cond, seed: Optional[int] = 0, max_new_tokens: Optional[int] = None, speculator: bool = True,
                 time_budget_s: Optional[float] = None, keep_logits: bool = False,
                 resume: Sequence[int] = ()) -> od.Generation:
        """As DecoderReference.generate, but her generate returns input_ids, which start with the bos: MeshPadAdd's
        post-processing (first and last slot dropped) drops that bos, not the first generated token."""
        out = self.sample_tokens(cond, seed, max_new_tokens, speculator, time_budget_s, keep_logits, resume)
        limit = int(max_new_tokens or self.manifest["generation"]["max_new_tokens"])
        toks = od.mesh_tokens([od.BOS] + out.tokens, limit)
        out.n_mesh_tokens = sum(1 for t in toks if t != -1)
        tri, out.detokenize_error = od.detokenize(toks)
        out.triangles = tri if len(tri) >= 2 else None
        return out

    def speculate(self, state, token: int) -> tuple[int, int]:
        """Her speculator_append: MLPSpeculator.forward with the label [x, pad, pad]: head 0 reads x, head 1 pad."""
        torch, F = self.torch, self.torch.nn.functional
        s, m = (lambda n: self.w("speculator", n)), self.files["speculator"]
        alpha, eps = m.meta_float("alpha"), m.meta_float("eps")
        label_pad = m.metadata.get("inds", "chain") == "label_pad"
        out, ind, x = [], token, state.float()
        with torch.no_grad():
            for i in range(m.meta_int("n_predict")):
                emb = s(f"emb.{i}")[ind if (i == 0 or not label_pad) else PAD]
                x = x @ s(f"proj.{i}.weight") + emb * alpha
                x = x * torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + eps) * s(f"ln.{i}.weight") + s(f"ln.{i}.bias")
                x = F.gelu(x)
                ind = int(torch.argmax(x @ s(f"head.{i}.weight")))
                out.append(ind)
        return out[0], out[1]


# ----------------------------------------------------------------------------- her own pipeline, for --check
def upstream_greedy(variant: Optional[str], strokes: np.ndarray, max_new_tokens: int, log=print) -> dict:
    """Her generate through our wrapper on the CPU in fp32 (bit for bit her pipeline: models/check_meshinpainting.py):
    the condition embeddings, the mesh tokens (MeshPadAdd.generate's gen_sequence) and the triangles."""
    import torch

    from .meshinpainting import MeshInPaintingWrapper

    t0 = time.perf_counter()
    w = MeshInPaintingWrapper(variant=variant, device="cpu", precision="fp32")
    w.load()
    log(f"MeshInPainting {w.variant} loaded on the CPU in {time.perf_counter() - t0:.0f} s")
    import os

    m = w.model
    image = w.sketch_image(strokes)
    t1 = time.perf_counter()
    with torch.no_grad():
        cond = m.condition({"image": image})[0].float().clone()
        m.max_generation_length = m.cond_length + min(max_new_tokens, w.max_new_tokens_full())
        c = torch.tensor([[-1]])
        data = {"image": image, "conditional_sequence": c, "conditional_id_sequence": c.clone()}
        os.environ["MESHPAD_SPECULATOR"] = "1" if w.speculator is not None else "0"
        tri = m.generate(data, **w.generate_kwargs(False))[0].float().numpy()
    seq = data["gen_sequence"][0].tolist()
    valid = tri[np.all(np.isfinite(tri.reshape(-1, 9)), axis=1)]
    log(f"upstream: {sum(1 for t in seq if t != -1)} mesh tokens, {len(valid)} triangles in "
        f"{time.perf_counter() - t1:.1f} s")
    res = {"cond": cond, "image": image[0], "mesh_tokens": seq, "triangles": valid}
    del w, m
    return res
