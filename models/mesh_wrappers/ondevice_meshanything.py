"""MeshAnything V2 packaged for the headset, and a PyTorch reference of exactly what the app computes with it.

The same kind of package as MeshPad's (ondevice.py), in checkpoints/ondevice/meshanything/ (git-ignored):

    manifest.json             model "meshanything", input "points", how the input is prepared, the decoding (greedy)
    encoder.safetensors       the point encoder: Michelangelo's ShapeVAE-256 encoder (257 learned queries attending to
                              the points, then 8 blocks), the mean of its KL layer, post_kl and its 16 further blocks
                              (the "shape latents"), and MeshAnything V2's two projections: 257 condition embeddings
    decoder.safetensors       the OPT-350M decoder: the same ShapeOPT as MeshPad's (the same code in the app) with
                              MeshAnything V2's own weights; no condition ids, OPT's position offset, no speculator
    cond_<scene>.safetensors  optional: the encoder's output for every object of a scene, computed here from the input
                              the edge server prepares (Open3D's normals): the headset then needs no encoder

What the app does with an object's cloud (MeshAnythingReference; Assets/Scripts/OnDevice in C#):
  1. point_input.prepare: normals of the stored points, the server's 8192 rows (same seed, same repeated points),
     normalised (bounding-box centre, max |coordinate| 0.9995);
  2. point_input.features: Fourier features of the coordinates and the normals (8192 x 54);
  3. encode: the point encoder -> (257, 1024) condition embeddings (MeshAnythingV2.process_point_feature);
  4. the shared decoder (ondevice.DecoderReference), greedy as MeshAnything V2's main.py and the edge server;
  5. the triangles back in the object's frame (v * 0.9995 / 0.5, then the inverse normalisation), as the server.

Without the real weights (they are on the external disk): ``random_checkpoint`` writes a checkpoint with exactly the
keys and shapes of Hugging Face's model.safetensors and random values. Exported like the real one, loaded by the
upstream model through the wrapper's own loader and run by the app's self-test, it checks every step except what only
the trained weights decide (the meshes themselves): models/export_ondevice.py --model meshanything --random-weights.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from pathlib import Path
from typing import Optional

import numpy as np

from . import ondevice as od
from . import point_input
from .loading import CHECKPOINTS

PACKAGE = od.PACKAGES / "meshanything"
RANDOM_PACKAGE = od.PACKAGES / "meshanything_random"
RANDOM_CHECKPOINT = CHECKPOINTS / "random" / "meshanythingv2_random.safetensors"
HF_KEY = "Yiwen-ntu/meshanythingv2/model.safetensors"  # upstream.lock.json
ENC = "point_encoder.model.shape_model."
OUTPUT_SCALE = 0.9995 / 0.5  # MeshAnythingV2Wrapper.output_scale: model output -> normalised input frame
# main.py's default is greedy (its --sampling would be top_k 50, top_p 0.95); the edge server is greedy too: a sequence
# that does not decode would be the same again, so there is one attempt
GENERATION = {"greedy": True, "top_k": 50, "top_p": 0.95, "temperature": 1.0, "attempts": 1}
SEED = 0  # the edge server's request seed: its resampling uses default_rng(0)


# ----------------------------------------------------------------------------- the upstream model's architecture
def meta_model():
    """MeshAnything V2's own module on the meta device (no weights, no memory): its architecture."""
    from . import flash_shim
    from .meshanything_v2 import MeshAnythingV2Wrapper

    flash_shim.setup_attention("auto", "cpu")  # the upstream class asks for flash_attention_2: SDPA instead
    return MeshAnythingV2Wrapper(device="cpu").instantiate_meta()


def architecture(model) -> dict:
    """What the package needs from the module besides the weights: heads, layer-norm eps, Fourier frequencies, the OPT
    configuration, the condition length and MeshAnything V2's token limit."""
    import torch

    sm = model.point_encoder.model.shape_model
    fe = sm.fourier_embedder
    freqs = fe.frequencies.detach().float().cpu()
    if not (fe.include_input and torch.equal(freqs, 2.0 ** torch.arange(fe.num_freqs).float())):
        raise ValueError("a FourierEmbedder with include_pi or linear frequencies: not handled")
    cfg = model.transformer.config
    if cfg.do_layer_norm_before or model.transformer.model.decoder.final_layer_norm is not None:
        raise ValueError("OPT-350M is post-LN: another decoder layout is not handled")
    return {"heads": int(sm.encoder.cross_attn.attn.heads), "ln_eps": float(sm.encoder.cross_attn.ln_1.eps),
            "num_freqs": int(fe.num_freqs), "cfg": cfg, "cond_length": int(model.cond_length),
            "max_new_tokens": int(model.n_max_triangles * model.face_per_token * model.max_seq_ratio + 3)}


# ----------------------------------------------------------------------------- export
def _count(sd, pattern: str) -> int:
    n = 0
    while pattern.format(n) in sd:
        n += 1
    return n


def encoder_parts(sd, heads: int, ln_eps: float, num_freqs: int, enc: str = ENC,
                  proj: str = "") -> tuple[list[od.TensorSpec], dict]:
    """The point encoder's tensors under short names (matrices (in, out) with the checkpoint's values in fp16) and
    their metadata. ShapeVAE-256 has no q/k/v biases (qkv_bias false); they are exported if a checkpoint has them.
    enc / proj: where the encoder and its two output projections are in the state dict (FastMesh has two encoders)."""
    ENC = enc  # noqa: N806
    query = sd[ENC + "encoder.query"]
    width = int(query.shape[1])
    enc_layers = _count(sd, ENC + "encoder.self_attn.resblocks.{}.ln_1.weight")
    dec_layers = _count(sd, ENC + "transformer.resblocks.{}.ln_1.weight")
    embed_dim = int(sd[ENC + "post_kl.weight"].shape[1])

    def ln(dst, src):
        return [od._vec(dst + ".weight", sd[src + ".weight"]), od._vec(dst + ".bias", sd[src + ".bias"])]

    def lin(dst, src):
        return od._linear(dst, sd[src + ".weight"], sd[src + ".bias"] if src + ".bias" in sd else None)

    def block(dst, src):
        return [*ln(dst + ".ln_1", src + "ln_1"), *lin(dst + ".qkv", src + "attn.c_qkv"),
                *lin(dst + ".proj", src + "attn.c_proj"), *ln(dst + ".ln_2", src + "ln_2"),
                *lin(dst + ".fc", src + "mlp.c_fc"), *lin(dst + ".out", src + "mlp.c_proj")]

    c = ENC + "encoder.cross_attn."
    specs = [od._table("query", query), *lin("input_proj", ENC + "encoder.input_proj"),
             *ln("ca.ln_1", c + "ln_1"), *ln("ca.ln_2", c + "ln_2"), *lin("ca.q", c + "attn.c_q"),
             *lin("ca.kv", c + "attn.c_kv"), *lin("ca.proj", c + "attn.c_proj"), *ln("ca.ln_3", c + "ln_3"),
             *lin("ca.fc", c + "mlp.c_fc"), *lin("ca.out", c + "mlp.c_proj")]
    for i in range(enc_layers):
        specs += block(f"enc.{i}", f"{ENC}encoder.self_attn.resblocks.{i}.")
    specs += ln("ln_post", ENC + "encoder.ln_post")
    # to_shape_latents takes the posterior's mode, its mean: the first embed_dim outputs of pre_kl
    specs += od._linear("pre_kl", sd[ENC + "pre_kl.weight"][:embed_dim], sd[ENC + "pre_kl.bias"][:embed_dim])
    specs += lin("post_kl", ENC + "post_kl")
    for i in range(dec_layers):
        specs += block(f"dec.{i}", f"{ENC}transformer.resblocks.{i}.")
    specs += lin("cond_head_proj", proj + "cond_head_proj") + lin("cond_proj", proj + "cond_proj")
    meta = {"kind": "michelangelo", "width": width, "heads": int(heads), "queries": int(query.shape[0]),
            "enc_layers": enc_layers, "dec_layers": dec_layers, "embed_dim": embed_dim, "num_freqs": int(num_freqs),
            "features": point_input.FEATURES, "ln_eps": repr(float(ln_eps)),
            "out_dim": int(sd[proj + "cond_proj.weight"].shape[0]),
            "qkv_bias": int(c + "attn.c_q.bias" in sd)}
    if meta["features"] != int(sd[ENC + "encoder.input_proj.weight"].shape[1]):
        raise ValueError("the encoder's input is not 3 coordinates + their Fourier features + 3 normals")
    return specs, meta


def meshanything_manifest(files: dict, max_new_tokens: int, source: Optional[dict] = None,
                          params: Optional[dict] = None, random_weights: bool = False) -> dict:
    m = {
        "format": od.FORMAT, "model": "meshanything", "display": "MeshAnything V2", "kind": "meshanything",
        "input": "points",
        "id": hashlib.sha256("".join(f["sha256"] for f in files.values()).encode()).hexdigest()[:16],
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "exporter": "models/export_ondevice.py",
        "source": source or {}, "files": files, "conditions": {},
        "points": {"model_points": point_input.MODEL_POINTS, "k_normals": point_input.K_NORMALS, "seed": SEED,
                   "normalise_max": 0.9995, "output_scale": OUTPUT_SCALE, "num_freqs": point_input.NUM_FREQS},
        "generation": {**GENERATION, "max_new_tokens": int(max_new_tokens)},
        "params": params or {},
    }
    if random_weights:
        m["random_weights"] = True  # never a model to measure meshes with: quest.py does not copy it to the headset
    return m


def export_meshanything(out: Path = PACKAGE, sd=None, model=None, checkpoint: Optional[Path] = None,
                        random_weights: bool = False, log=print) -> dict:
    """Writes the package from MeshAnything V2's checkpoint (Hugging Face's model.safetensors, memory-mapped: one
    tensor in RAM at a time), from another file with the same keys (checkpoint=...), or from a state dict (sd=...,
    with the module it belongs to in model=...)."""
    from .loading import read_lock

    t0 = time.perf_counter()
    model = model if model is not None else meta_model()
    arch = architecture(model)
    source = {}
    if sd is None:
        if checkpoint is None:
            from .meshanything_v2 import MeshAnythingV2Wrapper

            ok, path = MeshAnythingV2Wrapper(device="cpu").weights_available()
            if not ok:
                raise FileNotFoundError(f"MeshAnything V2 weights not available: {path}")
            checkpoint = Path(path)
            source["model.safetensors"] = read_lock().get("weights", {}).get(HF_KEY, {}).get("sha256")
        else:
            source[Path(checkpoint).name] = od.file_sha256(checkpoint)
        sd = od.MappedStateDict(Path(checkpoint))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    enc_specs, enc_meta = encoder_parts(sd, arch["heads"], arch["ln_eps"], arch["num_freqs"])
    log(f"encoder: Michelangelo perceiver, width {enc_meta['width']}, {enc_meta['heads']} heads, "
        f"{enc_meta['enc_layers']} + {enc_meta['dec_layers']} blocks ...")
    files = {"encoder": od.write_safetensors(out / "encoder.safetensors", enc_specs, enc_meta)}
    dec_specs, dec_meta = od.decoder_parts(sd, "transformer.", arch["cfg"], arch["cond_length"], cond_ids=(),
                                           pos_offset=2, spec_hidden=())
    dec_meta["max_new_tokens"] = arch["max_new_tokens"]
    log(f"decoder: OPT, {dec_meta['layers']} layers, {dec_meta['heads']} heads, hidden {dec_meta['hidden']} ...")
    files["decoder"] = od.write_safetensors(out / "decoder.safetensors", dec_specs, dec_meta)
    manifest = meshanything_manifest(files, arch["max_new_tokens"], source,
                                     {"encoder": od.count_params(enc_specs), "decoder": od.count_params(dec_specs)},
                                     random_weights)
    od.write_manifest(out, manifest)
    log(f"package written to {out} in {time.perf_counter() - t0:.0f} s "
        f"({sum(f['bytes'] for f in files.values()) / 2**30:.2f} GB)")
    return manifest


def _random_values(name: str, shape: tuple, module, gen) -> np.ndarray:
    """Random weights that keep the activations of a deep stack in range: layer norms around 1, linear layers with
    standard deviation 1/sqrt(fan_in), embeddings N(0, 1); lm_head gives no bos/eos/pad, so sequences run to the token
    limit (a fixed amount of work to time and to compare)."""
    import torch

    if isinstance(module, torch.nn.LayerNorm):
        v = (1.0 + 0.1 * torch.randn(shape, generator=gen)) if name.endswith("weight") else 0.1 * torch.randn(shape, generator=gen)
    elif isinstance(module, torch.nn.Embedding) or name.endswith("encoder.query"):
        v = torch.randn(shape, generator=gen)
    elif len(shape) == 2:
        v = torch.randn(shape, generator=gen) / math.sqrt(shape[1])
    else:
        v = 0.02 * torch.randn(shape, generator=gen)
    if name.endswith("lm_head.weight"):
        v[:3] = 0
    return v.numpy()


def random_checkpoint(path: Path = RANDOM_CHECKPOINT, seed: int = 0, log=print) -> Path:
    """A safetensors checkpoint with the keys and shapes of Hugging Face's model.safetensors (MeshAnything V2's state
    dict without the tied embed_tokens, as the wrapper's loader expects) and random fp32 values, written one tensor at a
    time (2 GB, no more than one tensor in RAM)."""
    import torch

    t0 = time.perf_counter()
    model = meta_model()
    owner = {}
    for mname, module in model.named_modules():
        for pname, _ in module.named_parameters(recurse=False):
            owner[f"{mname}.{pname}" if mname else pname] = module
    gen = torch.Generator().manual_seed(seed)
    specs = [od.TensorSpec(name, "F32", tuple(t.shape),
                           lambda n=name, s=tuple(t.shape), m=owner.get(name): _random_values(n, s, m, gen))
             for name, t in model.state_dict().items() if not name.endswith("model.decoder.embed_tokens.weight")]
    info = od.write_safetensors(Path(path), specs, {"random_weights": "1", "seed": seed})
    log(f"random checkpoint with MeshAnything V2's {len(specs)} tensors written to {path} "
        f"in {time.perf_counter() - t0:.0f} s ({info['bytes'] / 2**30:.2f} GB)")
    return Path(path)


# ----------------------------------------------------------------------------- what the app computes
class MeshAnythingReference(od.DecoderReference):
    """MeshAnything V2's on-device algorithm: the point input, the point encoder, the shared decoder."""

    def __init__(self, folder: Path = PACKAGE, parts=("encoder", "decoder")):
        super().__init__(folder, parts)

    @property
    def points(self) -> dict:
        return self.manifest.get("points", {})

    def prepare(self, xyz: np.ndarray, seed: int = SEED, normals: Optional[np.ndarray] = None) -> point_input.PreparedCloud:
        """The model's input from a stored cloud: normals as the headset computes them (or the given ones), the server's
        8192 rows, its normalisation."""
        return point_input.prepare(xyz, seed, normals, self.points.get("model_points", point_input.MODEL_POINTS),
                                   self.points.get("k_normals", point_input.K_NORMALS))

    def _ops(self, part: str):
        """The Michelangelo building blocks over one encoder file of the package (FastMesh has two)."""
        torch, F = self.torch, self.torch.nn.functional
        e, m = (lambda n: self.w(part, n)), self.files[part]
        width, heads, eps = m.meta_int("width"), m.meta_int("heads"), m.meta_float("ln_eps")
        hd = width // heads

        def ln(x, p):
            return F.layer_norm(x, (width,), e(p + ".weight"), e(p + ".bias"), eps)

        def lin(x, p):
            return x @ e(p + ".weight") + (e(p + ".bias") if p + ".bias" in m else 0.0)

        def attend(q, k, v):  # (heads, T, hd) x (heads, S, hd): Michelangelo scales q and k by hd^-1/4 each
            return torch.softmax(q @ k.transpose(-1, -2) * hd ** -0.5, dim=-1) @ v

        def mlp(x, p):
            return lin(F.gelu(lin(x, p + ".fc")), p + ".out")

        def block(x, p):  # ResidualAttentionBlock; c_qkv is split per head: [q, k, v] of each head in turn
            n = x.shape[0]
            qkv = lin(ln(x, p + ".ln_1"), p + ".qkv").reshape(n, heads, 3, hd).permute(2, 1, 0, 3)
            x = x + lin(attend(qkv[0], qkv[1], qkv[2]).transpose(0, 1).reshape(n, width), p + ".proj")
            return x + mlp(ln(x, p + ".ln_2"), p)

        return e, m, ln, lin, attend, mlp, block, width, heads, hd

    def encode_latents(self, feats, part: str = "encoder") -> "torch.Tensor":
        """(M, 54) features -> (257, width): encode_latents (the shape embedding, then the 256 latents)."""
        torch = self.torch
        e, m, ln, lin, attend, mlp, block, width, heads, hd = self._ops(part)
        with torch.no_grad():
            data = lin(torch.as_tensor(np.asarray(feats, dtype=np.float32)), "input_proj")
            x = e("query")
            nq, nd = x.shape[0], data.shape[0]
            q = lin(ln(x, "ca.ln_1"), "ca.q").reshape(nq, heads, hd).transpose(0, 1)
            kv = lin(ln(data, "ca.ln_2"), "ca.kv").reshape(nd, heads, 2, hd).permute(2, 1, 0, 3)
            x = x + lin(attend(q, kv[0], kv[1]).transpose(0, 1).reshape(nq, width), "ca.proj")
            x = x + mlp(ln(x, "ca.ln_3"), "ca")
            for i in range(m.meta_int("enc_layers")):
                x = block(x, f"enc.{i}")
            return ln(x, "ln_post")

    def shape_latents(self, lat, part: str = "encoder") -> "torch.Tensor":
        """(256, width) latents -> to_shape_latents (the posterior's mode, post_kl, the 16 blocks)."""
        torch = self.torch
        e, m, ln, lin, attend, mlp, block, *_ = self._ops(part)
        with torch.no_grad():
            y = lin(lin(lat, "pre_kl"), "post_kl")
            for i in range(m.meta_int("dec_layers")):
                y = block(y, f"dec.{i}")
            return y

    def project(self, lat, shape, part: str = "encoder", prefix: str = "") -> "torch.Tensor":
        """process_point_feature: [cond_head_proj(shape embedding); cond_proj(latents, shape latents)]."""
        torch = self.torch
        e = lambda n: self.w(part, n)  # noqa: E731
        m = self.files[part]

        def lin(x, p):
            return x @ e(p + ".weight") + (e(p + ".bias") if p + ".bias" in m else 0.0)

        with torch.no_grad():
            return torch.cat([lin(lat[:1], prefix + "cond_head_proj"),
                              lin(torch.cat([lat[1:], shape], dim=1), prefix + "cond_proj")])

    def encode(self, feats, part: str = "encoder") -> "torch.Tensor":
        """(M, 54) features -> (257, 1024) condition embeddings: MeshAnythingV2.process_point_feature of
        point_encoder.encode_latents (the posterior's mode for to_shape_latents)."""
        lat = self.encode_latents(feats, part)
        return self.project(lat, self.shape_latents(lat[1:], part), part)

    def encode_cloud(self, xyz: np.ndarray, seed: int = SEED, normals: Optional[np.ndarray] = None):
        """Stored cloud -> (condition embeddings, the prepared input)."""
        pc = self.prepare(xyz, seed, normals)
        return self.encode(point_input.features(pc.pc)), pc


def scene_clouds(scene_dir: Path) -> list[tuple[str, np.ndarray]]:
    """(id, float32 xyz) of every object of a built scene, as the headset reads them (the same .xyz text)."""
    from .pointcloud import load_pointcloud

    scene = json.loads((Path(scene_dir) / "scene.json").read_text(encoding="utf-8"))
    return [(o["id"], load_pointcloud(Path(scene_dir) / o["points"])[0]) for o in scene["objects"]]


def export_cloud_conditions(folder: Path, scene_dir: Path, ref: Optional[MeshAnythingReference] = None,
                            seed: int = SEED, log=print) -> dict:
    """The encoder's output for every object of a scene, from exactly the input the edge server prepares from the
    cloud the headset sends (Open3D's normals, the same 8192 rows, the same normalisation): one fp16 tensor per object
    id in cond_<scene>.safetensors. With it the headset needs no encoder and no normals of its own."""
    from .pointcloud import estimate_normals

    folder, scene_dir = Path(folder), Path(scene_dir)
    ref = ref or MeshAnythingReference(folder, parts=("encoder",))
    values = {}
    for oid, xyz in scene_clouds(scene_dir):
        t0 = time.perf_counter()
        cond, _ = ref.encode_cloud(xyz, seed, normals=estimate_normals(xyz))
        values[oid] = cond.numpy().astype(np.float16)
        log(f"  {oid}: {len(xyz)} points encoded in {time.perf_counter() - t0:.1f} s")
    if not values:
        raise FileNotFoundError(f"no objects in {scene_dir / 'scene.json'}: python data/scenes/build_scene.py")
    shape = next(iter(values.values())).shape
    name = f"cond_{scene_dir.name}.safetensors"
    info = od.write_safetensors(folder / name, [od.TensorSpec(k, "F16", shape, lambda a=a: a) for k, a in values.items()],
                                {"scene": scene_dir.name, "normals": "open3d", "seed": seed})
    manifest = od.read_manifest(folder)
    manifest.setdefault("conditions", {})[scene_dir.name] = info
    od.write_manifest(folder, manifest)
    return info


# ----------------------------------------------------------------------------- the upstream model, for the checks
def upstream_greedy(model, pc: np.ndarray, max_new_tokens: int, device: str = "cpu", dtype=None, autocast=None) -> dict:
    """MeshAnything V2's own code on an input pc (M, 6): its condition embeddings (process_point_feature of
    encode_latents), the greedy tokens and logits of transformers' generate (as its forward calls it), and the
    triangles of its forward (post-processing and adjacent_detokenize)."""
    import contextlib

    import torch

    t = torch.from_numpy(np.ascontiguousarray(pc, dtype=np.float32)).unsqueeze(0).to(device, dtype=dtype or torch.float32)
    with torch.no_grad(), (autocast or contextlib.nullcontext()):
        t0 = time.perf_counter()
        cond = model.process_point_feature(model.point_encoder.encode_latents(t))
        t1 = time.perf_counter()
        out = model.transformer.generate(inputs_embeds=cond, max_new_tokens=max_new_tokens, num_beams=1,
                                         bos_token_id=model.bos_token_id, eos_token_id=model.eos_token_id,
                                         pad_token_id=model.pad_token_id, return_dict_in_generate=True,
                                         output_logits=True)
        t2 = time.perf_counter()
        model.max_length = model.cond_length + max_new_tokens
        mesh = model(t, sampling=False)[0].float().cpu().numpy()
    valid = mesh[np.all(np.isfinite(mesh.reshape(-1, 9)), axis=1)]
    return {"cond": cond[0].float().cpu(), "tokens": out["sequences"][0].tolist(),
            "logits": np.stack([x[0].float().cpu().numpy() for x in out["logits"]]), "triangles": valid,
            "encoder_s": t1 - t0, "decoder_s": t2 - t1}
