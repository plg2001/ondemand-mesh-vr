"""FastMesh packaged for the headset, and a PyTorch reference of exactly what the app computes with it.

FastMesh (models/mesh_gen.py upstream) builds a mesh in three steps:
  1. VertGen: an OPT-350M generates the vertices only, as hierarchical tokens (an 8^3 "block" token when the block
     changes, then one 16^3 "offset" token per vertex: 7-bit coordinates), sampled (temperature 1.2, top-k 100,
     top-p 0.9: its config.json);
  2. VertRefine: a bidirectional transformer (6 blocks, width 1024) moves every vertex inside its 1/128 cell;
  3. FaceGen: another one (24 blocks, width 768) looks at all the vertices at once and predicts which pairs are joined
     (an adjacency matrix); the faces are its triangles.
Each of the three networks has its own copy of the Michelangelo point encoder. In the released weights the refiner's and
the face generator's copies are identical (checked at export) while the vertex generator's was trained further: the
headset runs two encoders.

The package, checkpoints/ondevice/fastmesh/ (the same format as MeshPad's and MeshAnything V2's, ondevice.py):
    manifest.json             model "fastmesh", input "points", normalisation (longest side 1.9; output x2), sampling
    encoder.safetensors       the vertex generator's encoder + its projections (MeshAnything V2's encoder file format)
    encoder2.safetensors      the other encoder (refiner = face generator), the face generator's projections and,
                              as refine.*, the refiner's (of the vertex encoder's latents with this encoder's shape
                              latents): one file per network on the headset
    decoder.safetensors       the vertex decoder: the shared ShapeOPT code (vocabulary 4611, block embedding, no
                              speculator, positions clamped as FastMesh does)
    refine.safetensors        VertRefine: point embedding, 6 blocks, offset head
    face.safetensors          FaceGen: coordinate embeddings, 24 blocks, last head, the pair MLP
    cond_<scene>.safetensors  optional: per object id, "<id>" (decoder), "<id>.refine" and "<id>.face" conditions,
                              computed here from the input the edge server prepares

What the app does with an object's cloud (FastMeshReference; Assets/Scripts/OnDevice in C#): the server's input
(normals, 8192 rows, FastMesh's normalisation), the two encoders -> three condition sets, the sampled vertex tokens,
detokenize, refine, the adjacency of every pair of vertices, its triangles, and the mesh back in the object's frame.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np

from . import ondevice as od
from . import ondevice_meshanything as mav2
from . import point_input
from .loading import read_lock

PACKAGE = od.PACKAGES / "fastmesh"
HF_KEY = "WopperSet/FastMesh-V1K/model.safetensors"
ENC_V = "vert_gen.point_encoder.model.shape_model."           # the vertex generator's encoder
ENC_O = "face_gen.point_encoder.model.shape_model."            # the face generator's = the refiner's
ENC_R = "vert_gen.refine_net.point_encoder.model.shape_model."
OUTPUT_SCALE = 2.0  # FastMeshWrapper.output_scale: model vertices -> normalised input frame
SEED = mav2.SEED


# ----------------------------------------------------------------------------- the upstream model's architecture
def meta_model():
    """FastMesh's own module (V1K, its config.json) on the meta device: its architecture, no weights."""
    from . import flash_shim
    from .fastmesh import FastMeshWrapper

    w = FastMeshWrapper(device="cpu")
    w.attn_backend = flash_shim.setup_attention("auto", "cpu")
    return w.instantiate_meta()


def architecture(model) -> dict:
    """What the package needs from the module besides the weights (MeshAnything V2's checks on the encoder and the
    decoder, then the vertex tokens, the sampling, the refiner's and the face network's sizes)."""
    import torch

    vg, fg = model.vert_gen, model.face_gen
    enc = vg.point_encoder.model.shape_model
    fe = enc.fourier_embedder
    freqs = fe.frequencies.detach().float().cpu()
    if not (fe.include_input and torch.equal(freqs, 2.0 ** torch.arange(fe.num_freqs).float())):
        raise ValueError("a FourierEmbedder with include_pi or linear frequencies: not handled")
    cfg = vg.transformer.config
    if cfg.do_layer_norm_before or vg.transformer.model.decoder.final_layer_norm is not None:
        raise ValueError("OPT-350M is post-LN: another decoder layout is not handled")
    if not vg.use_refine:
        raise ValueError("FastMesh without its vertex refinement: not handled")
    rb, fb = vg.refine_net.offset_transformers[0], fg.layers[0]
    if rb.attn.attn_l2_norm or fb.attn.attn_l2_norm:
        raise ValueError("attention with l2-normalised q/k: not handled")
    return {
        "enc_heads": int(enc.encoder.cross_attn.attn.heads), "enc_eps": float(enc.encoder.cross_attn.ln_1.eps),
        "num_freqs": int(fe.num_freqs), "cfg": vg.transformer.config, "cond_length": int(vg.cond_length),
        "max_new_tokens": int(vg.gen_max_length - vg.cond_length),
        "block_size": int(vg.block_size), "offset_size": int(vg.offset_size),
        "sampling": {"temperature": float(vg.args["temp"]), "top_k": int(vg.args["top_k"]),
                     "top_p": float(vg.args["top_p"])},
        "refine": {"width": int(rb.C), "heads": int(rb.attn.num_heads), "layers": len(vg.refine_net.offset_transformers),
                   "scale": float(rb.attn.scale), "eps": float(rb.ln1.eps), "embed_dim": int(vg.refine_net.point_embed.embedding_dim)},
        "face": {"width": int(fb.C), "heads": int(fb.attn.num_heads), "layers": len(fg.layers), "scale": float(fb.attn.scale),
                 "eps": float(fb.ln1.eps), "n_discrete": int(fg.n_discrete_size), "last_dim": int(fg.last_dim),
                 "threshold": float(fg.threshold)},
    }


# ----------------------------------------------------------------------------- export
def _blocks(sd, src: str, dst: str, n: int) -> list[od.TensorSpec]:
    """FastMesh's AdaLNSelfAttn blocks (no affine layer norms): qkv as one (in, 3 width) matrix with its bias
    [q_bias, 0, v_bias], proj, the two FFN layers."""
    specs = []
    for i in range(n):
        s, d = f"{src}{i}.", f"{dst}.{i}."
        q, v = sd[s + "attn.q_bias"], sd[s + "attn.v_bias"]
        width = int(q.shape[0])
        specs += od._linear(d + "qkv", sd[s + "attn.mat_qkv.weight"])
        specs.append(od.TensorSpec(d + "qkv.bias", "F32", (3 * width,),
                                   lambda q=q, v=v, w=width: np.concatenate(
                                       [od._t(q.float()), np.zeros(w, np.float32), od._t(v.float())]).astype(np.float32)))
        specs += od._linear(d + "proj", sd[s + "attn.proj.weight"], sd[s + "attn.proj.bias"])
        specs += od._linear(d + "fc1", sd[s + "ffn.fc1.weight"], sd[s + "ffn.fc1.bias"])
        specs += od._linear(d + "fc2", sd[s + "ffn.fc2.weight"], sd[s + "ffn.fc2.bias"])
    return specs


def refine_parts(sd, arch: dict) -> tuple[list[od.TensorSpec], dict]:
    r, p = arch["refine"], "vert_gen.refine_net."
    specs = [od._vec("pe.basis", sd[p + "point_embed.basis"]),
             *od._linear("pe.mlp", sd[p + "point_embed.mlp.weight"], sd[p + "point_embed.mlp.bias"]),
             *_blocks(sd, p + "offset_transformers.", "blk", r["layers"]),
             *od._linear("offset_head", sd[p + "offset_head.weight"], sd[p + "offset_head.bias"])]
    meta = {"width": r["width"], "heads": r["heads"], "layers": r["layers"], "attn_scale": repr(r["scale"]),
            "ln_eps": repr(r["eps"]), "offset_div": arch["block_size"] * arch["offset_size"],
            "cond_length": arch["cond_length"]}
    return specs, meta


def face_parts(sd, arch: dict) -> tuple[list[od.TensorSpec], dict]:
    f, p = arch["face"], "face_gen."
    specs = [od._table("coord_embed", sd[p + "coord_embed.weight"]), od._table("xyz_embed", sd[p + "xyz_embed.weight"]),
             *od._linear("vert_proj", sd[p + "vert_proj.weight"], sd[p + "vert_proj.bias"]),
             *_blocks(sd, p + "layers.", "blk", f["layers"]),
             *od._linear("last_head", sd[p + "last_head.weight"]),
             *od._linear("pair0", sd[p + "refine_layer.0.weight"], sd[p + "refine_layer.0.bias"]),
             *od._linear("pair2", sd[p + "refine_layer.2.weight"])]
    meta = {"width": f["width"], "heads": f["heads"], "layers": f["layers"], "attn_scale": repr(f["scale"]),
            "ln_eps": repr(f["eps"]), "n_discrete": f["n_discrete"], "last_dim": f["last_dim"],
            "threshold": repr(f["threshold"]), "cond_length": arch["cond_length"]}
    return specs, meta


def same_encoders(sd, a: str, b: str) -> bool:
    """Every tensor of two encoder copies is the same, bit for bit."""
    keys = [k[len(a):] for k in sd.keys() if k.startswith(a)]
    return bool(keys) and all(b + k in sd and np.array_equal(od._t(sd[a + k]), od._t(sd[b + k])) for k in keys)


def fastmesh_manifest(files: dict, arch: dict, source: Optional[dict] = None, params: Optional[dict] = None) -> dict:
    return {
        "format": od.FORMAT, "model": "fastmesh", "display": "FastMesh", "kind": "fastmesh", "input": "points",
        "id": hashlib.sha256("".join(f["sha256"] for f in files.values()).encode()).hexdigest()[:16],
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "exporter": "models/export_ondevice.py",
        "source": source or {}, "files": files, "conditions": {},
        "points": {"model_points": point_input.MODEL_POINTS, "k_normals": point_input.K_NORMALS, "seed": SEED,
                   "normalise": "longest", "normalise_value": 2 * 0.95, "output_scale": OUTPUT_SCALE,
                   "num_freqs": point_input.NUM_FREQS},
        "vertices": {"block_size": arch["block_size"], "offset_size": arch["offset_size"]},
        # config.json: sampled; the server makes one attempt
        "generation": {"greedy": False, **arch["sampling"], "attempts": 1, "max_new_tokens": arch["max_new_tokens"]},
        "params": params or {},
    }


def export_fastmesh(out: Path = PACKAGE, sd=None, model=None, checkpoint: Optional[Path] = None, log=print) -> dict:
    """Writes the package from FastMesh V1K's model.safetensors (memory-mapped, one tensor in RAM at a time), from
    another file with the same keys (checkpoint=...) or from a state dict (sd=..., its module in model=...)."""
    t0 = time.perf_counter()
    model = model if model is not None else meta_model()
    arch = architecture(model)
    source = {}
    if sd is None:
        if checkpoint is None:
            from .fastmesh import FastMeshWrapper

            ok, path = FastMeshWrapper(device="cpu").weights_available()
            if not ok:
                raise FileNotFoundError(f"FastMesh weights not available: {path}")
            checkpoint = Path(path)
            source["model.safetensors"] = read_lock().get("weights", {}).get(HF_KEY, {}).get("sha256")
        sd = od.MappedStateDict(Path(checkpoint))
    if not same_encoders(sd, ENC_R, ENC_O):
        raise ValueError("the refiner's point encoder is not the face generator's: a third encoder would be needed")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    files, params = {}, {}
    for part, enc, proj in (("encoder", ENC_V, "vert_gen."), ("encoder2", ENC_O, "face_gen.")):
        specs, meta = mav2.encoder_parts(sd, arch["enc_heads"], arch["enc_eps"], arch["num_freqs"], enc=enc, proj=proj)
        if part == "encoder2":  # the refiner's projections: VertRefine.process_point_feature, its encoder is this one
            r = "vert_gen.refine_net."
            specs += od._linear("refine.cond_head_proj", sd[r + "cond_head_proj.weight"], sd[r + "cond_head_proj.bias"])
            specs += od._linear("refine.cond_proj", sd[r + "cond_proj.weight"], sd[r + "cond_proj.bias"])
            meta["refine_out_dim"] = int(sd[r + "cond_proj.weight"].shape[0])
        log(f"{part}: Michelangelo perceiver, {meta['enc_layers']} + {meta['dec_layers']} blocks, out {meta['out_dim']} ...")
        files[part] = od.write_safetensors(out / f"{part}.safetensors", specs, meta)
        params[part] = od.count_params(specs)
    cfg = arch["cfg"]
    specs, meta = od.decoder_parts(sd, "vert_gen.transformer.", cfg, arch["cond_length"], cond_ids=(), pos_offset=2,
                                   spec_hidden=(), faces_key="block_embed",
                                   face_rule=f"block:{arch['block_size'] ** 3 + 3}",
                                   pos_clamp=int(cfg.max_position_embeddings) - 2)
    meta["max_new_tokens"] = arch["max_new_tokens"]
    log(f"decoder: OPT, {meta['layers']} layers, vocabulary {meta['vocab']} ...")
    files["decoder"] = od.write_safetensors(out / "decoder.safetensors", specs, meta)
    params["decoder"] = od.count_params(specs)
    for part, fn in (("refine", refine_parts), ("face", face_parts)):
        specs, meta = fn(sd, arch)
        log(f"{part}: {meta['layers']} blocks, width {meta['width']} ...")
        files[part] = od.write_safetensors(out / f"{part}.safetensors", specs, meta)
        params[part] = od.count_params(specs)
    manifest = fastmesh_manifest(files, arch, source, params)
    od.write_manifest(out, manifest)
    log(f"package written to {out} in {time.perf_counter() - t0:.0f} s "
        f"({sum(f['bytes'] for f in files.values()) / 2**30:.2f} GB)")
    return manifest


# ----------------------------------------------------------------------------- what the app computes
def detokenize_vertices(tokens, block_size: int = 8, offset_size: int = 16) -> np.ndarray:
    """SingleGPT.detokenize of the post-processed ids (mesh_tokens: -1 = special, skipped wherever it is): a block
    token (< 8^3) sets the block, an offset token adds a vertex; coordinates / 128 - 0.5. (V, 3) float32."""
    nb = block_size ** 3
    block = np.zeros(3, np.int64)
    out = []
    for t in tokens:
        if t < 0:
            continue
        if t < nb:
            block = np.array([t // block_size ** 2, (t % block_size ** 2) // block_size, t % block_size]) * offset_size
            continue
        t -= nb
        out.append(np.array([t // offset_size ** 2, (t % offset_size ** 2) // offset_size, t % offset_size]) + block)
    v = np.array(out, dtype=np.float32).reshape(-1, 3)
    return (v / np.float32(block_size * offset_size) - np.float32(0.5)).astype(np.float32)


def triangles_of(adjacency: np.ndarray) -> np.ndarray:
    """FaceGen's postprocess: every triangle of the adjacency graph, (i, j, c) with i < j < c, in networkx's order
    (edges (i, j) by i then j, common neighbours ascending): (F, 3) int."""
    a = np.asarray(adjacency, dtype=bool)
    n = len(a)
    faces = []
    for i in range(n):
        for j in np.flatnonzero(a[i, i + 1:]) + i + 1:
            for c in np.flatnonzero(a[i, j + 1:] & a[j, j + 1:]) + j + 1:
                faces.append((i, int(j), int(c)))
    return np.array(faces, dtype=np.int64).reshape(-1, 3)


MERGE_DIGITS = 8   # trimesh's tol.merge = 1e-8
MERGE_TOL = 1e-8


def clean_mesh(vertices: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """What trimesh does to FaceGen's triangles before the server sends them: Trimesh(vertices, faces) merges the
    vertices the faces use (positions * 1e8 rounded, first occurrence kept, the others dropped), then FaceGen's
    update_faces(nondegenerate_faces()) (both heights of the triangle > 1e-8), update_faces(unique_faces()) (first of
    the faces with the same three vertices), remove_unreferenced_vertices(). Not fix_normals: it only turns faces over,
    and the app draws both sides. Returns float32 (V, 3), int64 (F, 3), in trimesh's order."""
    v = np.asarray(vertices, dtype=np.float64).reshape(-1, 3)
    f = np.asarray(faces, dtype=np.int64).reshape(-1, 3)
    if len(f) == 0 or len(v) == 0:
        return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int64)
    referenced = np.zeros(len(v), dtype=bool)
    referenced[f] = True
    keys = (v * 10 ** MERGE_DIGITS).round().astype(np.int64)
    ref_idx = np.flatnonzero(referenced)
    first, inverse_ref = {}, np.zeros(len(ref_idx), np.int64)
    for n, k in enumerate(map(tuple, keys[ref_idx])):
        inverse_ref[n] = first.setdefault(k, len(first))
    keep = np.zeros(len(first), np.int64)
    for n in range(len(ref_idx) - 1, -1, -1):   # each unique key's first referenced vertex
        keep[inverse_ref[n]] = ref_idx[n]
    inverse = np.zeros(len(v), np.int64)
    inverse[referenced] = inverse_ref
    v, f = v[keep], inverse[f]
    # nondegenerate_faces: trimesh.triangles.extents > tol.merge on both sides
    t = v[f]
    cross = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 1])
    area = np.sqrt((cross ** 2).sum(axis=1)) / 2.0
    la = np.sqrt(((t[:, 1] - t[:, 0]) ** 2).sum(axis=1))
    lb = np.sqrt(((t[:, 2] - t[:, 0]) ** 2).sum(axis=1))
    ha = np.where(la > MERGE_TOL, area * 2 / np.where(la > MERGE_TOL, la, 1.0), 0.0)
    hb = np.where(lb > MERGE_TOL, area * 2 / np.where(lb > MERGE_TOL, lb, 1.0), 0.0)
    f = f[(ha > MERGE_TOL) & (hb > MERGE_TOL)]
    # unique_faces: the first face of each set of three vertices
    seen, keep_f = set(), []
    for n, face in enumerate(map(lambda r: tuple(sorted(r)), f.tolist())):
        if face not in seen:
            seen.add(face)
            keep_f.append(n)
    f = f[keep_f]
    # remove_unreferenced_vertices
    used = np.zeros(len(v), dtype=bool)
    used[f] = True
    remap = np.cumsum(used) - 1
    return v[used].astype(np.float32), remap[f].astype(np.int64).reshape(-1, 3)


@dataclass
class FastMeshGeneration(od.Generation):
    vertices: Optional[np.ndarray] = None       # (V, 3) from the tokens
    refined: Optional[np.ndarray] = None        # (V, 3) after VertRefine (model frame)
    pair_logits: Optional[np.ndarray] = None    # (V, V), upper triangle
    cliques: Optional[np.ndarray] = None        # (F0, 3) into refined: FaceGen's triangles
    mesh_vertices: Optional[np.ndarray] = None  # (V', 3) model frame, after clean_mesh
    faces: Optional[np.ndarray] = None          # (F, 3) into mesh_vertices
    seconds_refine: float = 0.0
    seconds_faces: float = 0.0
    extra: dict = field(default_factory=dict)


class FastMeshReference(mav2.MeshAnythingReference):
    """FastMesh's on-device algorithm: two encoders, the shared decoder (block embedding), the refiner, the faces."""

    def __init__(self, folder: Path = PACKAGE, parts=("encoder", "encoder2", "decoder", "refine", "face")):
        super().__init__(folder, parts)

    def prepare(self, xyz: np.ndarray, seed: int = SEED, normals: Optional[np.ndarray] = None):
        from .pointcloud import normalizer_fastmesh

        return point_input.prepare(xyz, seed, normals, self.points.get("model_points", point_input.MODEL_POINTS),
                                   self.points.get("k_normals", point_input.K_NORMALS), normalizer=normalizer_fastmesh)

    def conditions(self, feats) -> dict:
        """The three condition sets: the decoder's (vertex encoder), the refiner's (its own projections of the vertex
        encoder's latents with the other encoder's shape latents, as VertRefine.process_point_feature on VertGen's
        point_feature), the face generator's (the other encoder on the points, its projections)."""
        lat = self.encode_latents(feats, "encoder")
        cond = self.project(lat, self.shape_latents(lat[1:], "encoder"), "encoder")
        refine = self.project(lat, self.shape_latents(lat[1:], "encoder2"), "encoder2", prefix="refine.")
        lat_f = self.encode_latents(feats, "encoder2")
        face = self.project(lat_f, self.shape_latents(lat_f[1:], "encoder2"), "encoder2")
        return {"cond": cond, "refine": refine, "face": face}

    def _blocks(self, part: str, x):
        torch, F = self.torch, self.torch.nn.functional
        m = self.files[part]
        w = lambda n: self.w(part, n)  # noqa: E731
        width, heads, eps = m.meta_int("width"), m.meta_int("heads"), m.meta_float("ln_eps")
        scale, hd, n = m.meta_float("attn_scale"), width // heads, x.shape[0]
        for i in range(m.meta_int("layers")):
            p = f"blk.{i}."
            a = F.layer_norm(x, (width,), None, None, eps)
            qkv = (a @ w(p + "qkv.weight") + w(p + "qkv.bias")).reshape(n, 3, heads, hd).permute(1, 2, 0, 3)
            att = torch.softmax(qkv[0] @ qkv[1].transpose(-1, -2) * scale, dim=-1) @ qkv[2]
            x = x + att.transpose(0, 1).reshape(n, width) @ w(p + "proj.weight") + w(p + "proj.bias")
            a = F.layer_norm(x, (width,), None, None, eps)
            x = x + F.gelu(a @ w(p + "fc1.weight") + w(p + "fc1.bias")) @ w(p + "fc2.weight") + w(p + "fc2.bias")
        return x

    def refine(self, vertices: np.ndarray, cond) -> np.ndarray:
        """VertRefine.refine_vertices: vertices (V, 3) + an offset in [0, 1/128) per coordinate."""
        torch = self.torch
        w = lambda n: self.w("refine", n)  # noqa: E731
        m = self.files["refine"]
        with torch.no_grad():
            v = torch.as_tensor(np.asarray(vertices, np.float32))
            proj = v @ w("pe.basis")
            emb = torch.cat([torch.cat([proj.sin(), proj.cos()], dim=1), v], dim=1) @ w("pe.mlp.weight") + w("pe.mlp.bias")
            h = self._blocks("refine", torch.cat([cond.float(), emb]))[cond.shape[0]:]
            off = (h @ w("offset_head.weight") + w("offset_head.bias")).clamp(0, 1) / m.meta_int("offset_div")
            return (v + off).numpy()

    def pair_logits(self, refined: np.ndarray, cond) -> np.ndarray:
        """FaceGen on the refined vertices: (V, V) logits of "i and j are joined" (upper triangle, i < j)."""
        torch, F = self.torch, self.torch.nn.functional
        w = lambda n: self.w("face", n)  # noqa: E731
        m = self.files["face"]
        n_disc, last = m.meta_int("n_discrete"), m.meta_int("last_dim")
        with torch.no_grad():
            v = torch.as_tensor(np.asarray(refined, np.float32))
            seq = ((v + 0.5) * n_disc).long()                      # MeshGen.forward: 9-bit coordinates
            emb = (w("coord_embed")[seq] + w("xyz_embed")[torch.arange(3)]).reshape(len(v), -1)
            emb = emb @ w("vert_proj.weight") + w("vert_proj.bias")
            h = self._blocks("face", torch.cat([cond.float(), emb]))[cond.shape[0]:]
            h = (h @ w("last_head.weight")).reshape(len(v), last, 6)
            h1, h2 = h[..., :3], h[..., 3:]
            h1 = h1 / (h1.norm(dim=-1, keepdim=True) + 1e-6)
            h2 = h2 / (h2.norm(dim=-1, keepdim=True) + 1e-6)
            d1 = (h1[None] - h1[:, None]).pow(2).sum(-1)             # (V, V, last): [i, j] = |h1[j] - h1[i]|^2
            d2 = (h2[None] - h2[:, None]).pow(2).sum(-1)
            x = F.gelu((d1 - d2) @ w("pair0.weight") + w("pair0.bias")) @ w("pair2.weight")
            logits = x[..., 0].numpy()
        return np.triu(logits, 1)

    def adjacency(self, logits: np.ndarray) -> np.ndarray:
        """sigmoid(logit) > threshold for i < j, made symmetric (FaceGen.forward, is_eval)."""
        thr = self.files["face"].meta_float("threshold")
        upper = np.triu(1 / (1 + np.exp(-logits.astype(np.float32))) > thr, 1)
        return upper | upper.T

    def generate_mesh(self, conds: dict, seed: Optional[int] = 0, max_new_tokens: Optional[int] = None,
                      time_budget_s: Optional[float] = None, keep_logits: bool = False) -> FastMeshGeneration:
        """The vertex tokens (the shared decoder, sampled with SplitMix64), the vertices, refined, the faces."""
        g = self.sample_tokens(conds["cond"], seed, max_new_tokens, False, time_budget_s, keep_logits)
        out = FastMeshGeneration(**{k: getattr(g, k) for k in g.__dataclass_fields__})
        limit = int(max_new_tokens or self.manifest["generation"]["max_new_tokens"])
        toks = od.mesh_tokens(out.tokens, limit)
        out.n_mesh_tokens = sum(1 for t in toks if t != -1)
        vt = self.manifest.get("vertices", {})
        out.vertices = detokenize_vertices(toks, vt.get("block_size", 8), vt.get("offset_size", 16))
        if len(out.vertices) < 3:
            return out
        t0 = time.perf_counter()
        out.refined = self.refine(out.vertices, conds["refine"])
        t1 = time.perf_counter()
        out.pair_logits = self.pair_logits(out.refined, conds["face"])
        out.cliques = triangles_of(self.adjacency(out.pair_logits))
        out.mesh_vertices, out.faces = clean_mesh(out.refined, out.cliques)
        out.seconds_refine, out.seconds_faces = t1 - t0, time.perf_counter() - t1
        out.triangles = out.mesh_vertices[out.faces] if len(out.faces) else None
        return out

    def conditions_of_cloud(self, xyz: np.ndarray, seed: int = SEED, normals: Optional[np.ndarray] = None):
        pc = self.prepare(xyz, seed, normals)
        return self.conditions(point_input.features(pc.pc)), pc


def export_cloud_conditions(folder: Path, scene_dir: Path, ref: Optional[FastMeshReference] = None,
                            seed: int = SEED, log=print) -> dict:
    """The three condition sets of every object of a scene, from exactly the input the edge server prepares (Open3D's
    normals): "<id>", "<id>.refine", "<id>.face" in cond_<scene>.safetensors."""
    from .pointcloud import estimate_normals

    folder, scene_dir = Path(folder), Path(scene_dir)
    ref = ref or FastMeshReference(folder, parts=("encoder", "encoder2"))
    values = {}
    for oid, xyz in mav2.scene_clouds(scene_dir):
        t0 = time.perf_counter()
        conds, _ = ref.conditions_of_cloud(xyz, seed, normals=estimate_normals(xyz))
        values[oid] = conds["cond"].numpy().astype(np.float16)
        values[oid + ".refine"] = conds["refine"].numpy().astype(np.float16)
        values[oid + ".face"] = conds["face"].numpy().astype(np.float16)
        log(f"  {oid}: {len(xyz)} points encoded in {time.perf_counter() - t0:.1f} s")
    name = f"cond_{scene_dir.name}.safetensors"
    info = od.write_safetensors(folder / name, [od.TensorSpec(k, "F16", a.shape, lambda a=a: a) for k, a in values.items()],
                                {"scene": scene_dir.name, "normals": "open3d", "seed": seed})
    manifest = od.read_manifest(folder)
    manifest.setdefault("conditions", {})[scene_dir.name] = info
    od.write_manifest(folder, manifest)
    return info


# ----------------------------------------------------------------------------- the upstream model, stage by stage
def materialize(model, prefix: str, sd, device: str, dtype, fp16_values: bool = False) -> int:
    """Loads one network of a meta-device FastMesh (the state-dict keys starting with ``prefix``) as the edge server's
    loader does (loading.stream_load_safetensors: floating tensors in ``dtype``, OPT's embed_tokens from lm_head when
    the file has only that, buffers to the device): FastMesh in fp32 is 4.4 GB, so --check loads it one network at a
    time. fp16_values: the parameters the package stores in fp16 (matrices and tables, not vectors) rounded to fp16
    first, so that FastMesh computes with exactly the package's values. Returns the number of tensors loaded."""
    import torch
    from accelerate.utils import set_module_tensor_to_device

    params = {k for k, _ in model.named_parameters(remove_duplicate=False)}
    n = 0
    for key, cur in model.state_dict().items():
        if not key.startswith(prefix):
            continue
        src = key
        if src not in sd and src.endswith("model.decoder.embed_tokens.weight"):
            src = key[: -len("model.decoder.embed_tokens.weight")] + "lm_head.weight"
        if src in sd:
            t = torch.as_tensor(np.array(sd[src].detach().cpu().numpy()))
        elif cur.device.type != "meta":  # a buffer init_empty_weights left on the CPU, not in the file
            t = cur.detach().clone()
        else:
            raise KeyError(f"{key} is not in the checkpoint")
        if fp16_values and key in params and t.ndim >= 2:
            t = t.half().float()
        if dtype is not None and t.is_floating_point():
            t = t.to(dtype)
        set_module_tensor_to_device(model, key, device, value=t, dtype=t.dtype)
        n += 1
    sub = model.get_submodule(prefix.rstrip("."))
    for module in sub.modules():  # non-persistent buffers (Michelangelo's Fourier frequencies)
        for name, buf in list(module._buffers.items()):
            if buf is None or buf.device.type == "meta":
                continue
            new = buf.to(device)
            if dtype is not None and new.is_floating_point():
                new = new.to(dtype)
            module._buffers[name] = new
    return n


def release(model, prefix: str) -> None:
    """Drops one network's weights (back to the meta device); buffers go back to the CPU in fp32."""
    import torch

    sub = model.get_submodule(prefix.rstrip("."))
    for module in sub.modules():
        for name, p in list(module._parameters.items()):
            if p is not None:
                module._parameters[name] = torch.nn.Parameter(torch.empty_like(p, device="meta"), requires_grad=False)
        for name, buf in list(module._buffers.items()):
            if buf is not None and buf.device.type != "meta":
                module._buffers[name] = buf.to("cpu", dtype=torch.float32 if buf.is_floating_point() else buf.dtype)


def upstream_stages(model, pc: np.ndarray, max_new_tokens: int, device: str = "cpu", dtype=None, sd=None,
                    tokens: Optional[list] = None, fp16_values: bool = False, log=print) -> dict:
    """FastMesh's own code on an input pc (M, 6), one network at a time (with ``sd``, a checkpoint over a memory map,
    each network is loaded before it runs and dropped after it): the three condition sets (each network's
    process_point_feature), the greedy tokens and raw logits of transformers' generate as SingleGPT.generate calls it
    (or the given ``tokens``), SingleGPT.generate's post-processing and detokenize, VertRefine.refine_vertices,
    MeshGen.forward's 9-bit sequence, FaceGen.forward (the pair logits caught at its refine_layer) and its mesh."""
    import contextlib
    import gc

    import torch

    model.eval()  # as the wrapper's load(): ShapeOPT's generation asserts it
    vg, fg = model.vert_gen, model.face_gen
    dtype = dtype or torch.float32
    t = torch.from_numpy(np.ascontiguousarray(pc, dtype=np.float32)).unsqueeze(0).to(device, dtype=dtype)
    out: dict = {"seconds": {}}

    @contextlib.contextmanager
    def loaded(*prefixes):
        t0 = time.perf_counter()
        if sd is not None:
            for p in prefixes:
                materialize(model, p, sd, device, dtype, fp16_values)
        try:
            yield
        finally:
            if sd is not None:
                for p in prefixes:
                    release(model, p)
                gc.collect()
                if device.startswith("cuda"):
                    torch.cuda.empty_cache()
            out["seconds"][prefixes[0].rstrip(".")] = time.perf_counter() - t0

    with torch.no_grad():
        with loaded("vert_gen.point_encoder.", "vert_gen.cond_head_proj.", "vert_gen.cond_proj."):
            lat_v = vg.point_encoder.encode_latents(t)
            cond = vg.process_point_feature(lat_v)
            out["cond"] = cond[0].float().cpu()
        if tokens is None:
            with loaded("vert_gen.transformer."):
                res = vg.transformer.generate(inputs_embeds=cond, max_new_tokens=max_new_tokens, do_sample=False,
                                              num_beams=1, bos_token_id=vg.bos_token_id, eos_token_id=vg.eos_token_id,
                                              pad_token_id=vg.pad_token_id, return_dict_in_generate=True,
                                              output_logits=True)
            tokens = res.sequences[0].tolist()
            out["logits"] = np.stack([x[0].float().cpu().numpy() for x in res.logits])
        out["tokens"] = list(tokens)
        # SingleGPT.generate's post-processing (its own lines) and detokenize
        ids = torch.ones(1, max_new_tokens, dtype=torch.long) * vg.eos_token_id
        seq = torch.tensor(tokens[:max_new_tokens], dtype=torch.long).reshape(1, -1)
        ids[:, :seq.shape[1]] = seq
        ids = ids[:, 1:-1]
        ids[ids == vg.bos_token_id] = vg.pad_id
        ids[ids == vg.eos_token_id] = vg.pad_id
        ids[ids == vg.pad_token_id] = vg.pad_id
        ids[ids != vg.pad_id] -= 3
        verts = vg.detokenize(ids)
        out["vertices"] = verts[0].float().numpy()
        if len(verts[0]) < 3:
            return out
        with loaded("vert_gen.refine_net."):
            out["refine_cond"] = vg.refine_net.process_point_feature(lat_v)[0].float().cpu()
            refined = vg.refine_net.refine_vertices([v.to(device) for v in verts], lat_v)
        out["refined"] = refined[0].float().cpu().numpy()
        sequence = refined.clone().long()  # MeshGen.forward
        sequence[sequence != -1] = ((refined[refined != -1] + 0.5) * fg.n_discrete_size).long()
        caught = []
        with loaded("face_gen."):
            out["face_cond"] = fg.process_point_feature(fg.point_encoder.encode_latents(t))[0].float().cpu()
            hook = fg.refine_layer.register_forward_hook(lambda m, i, o: caught.append(o.detach().float().cpu()))
            try:
                mesh = fg({"pc_normal": t, "vertices": refined, "sequence": sequence}, is_eval=True)[0]
            finally:
                hook.remove()
        out["pair_logits"] = caught[0].flatten().numpy()   # i < j, row by row (np.triu_indices order)
        out["mesh"] = mesh
        return out
