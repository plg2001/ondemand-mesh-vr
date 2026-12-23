"""Generative models packaged for the headset, and a PyTorch reference of exactly what the app computes with them.

The Unity app (Assets/Scripts/OnDevice) can generate meshes on the Quest itself, with no edge server: it builds the
networks with Sentis (Unity's inference library) from a *package* that this module writes from the official weights.
A package is a folder, ``checkpoints/ondevice/<model>/`` (git-ignored), that tools/quest/quest.py copies to the app's
data folder on the headset:

    manifest.json            what the package holds: model, files (bytes, sha256), architecture, sampling settings
    encoder.safetensors      MeshPad: RADIO v2.5-H (ViT-H/16) for 224x224 sketches + MeshPad's two projections
    decoder.safetensors      the OPT-350M decoder (MeshAnything V2's, vocabulary of 132 tokens)
    speculator.safetensors   the vertex-aligned speculator (y and z of a vertex from its x)
    cond_<scene>.safetensors optional: the encoder's output for every sketch of a scene, computed here on the PC

The files are standard safetensors (8-byte header length, JSON header, raw little-endian data), written one tensor at
a time so that exporting never holds a second copy of the weights in RAM. Matrices are stored transposed, (in, out), so
the app multiplies ``x @ W`` with no transpose at run time; their values are the checkpoint's fp16 values, unchanged.
Everything RADIO computes the same way for every 224x224 image is baked in at export: the position embedding (its CPE
grid interpolated to 14x14, as RADIO does in eval mode) and the 8 prefix tokens (cls tokens + registers).

The reference (``MeshPadReference``) reads only the package and follows the app's algorithm step by step, in fp32 with
the package's fp16 weights: the same prefill, the same key/value cache split (past tokens, then the tokens of this step,
with one softmax over both), the same speculator, sampler (SplitMix64 random numbers, so a seed gives the same mesh in
Python and in C#), face-id state machine and detokenizer as MeshPad's own code. ``models/export_ondevice.py --check``
compares it with the upstream model, and ``--fixtures`` writes the data the app's self-test compares itself with.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional, Sequence

import numpy as np

from .loading import CHECKPOINTS

FORMAT = 1
PACKAGES = CHECKPOINTS / "ondevice"
MANIFEST = "manifest.json"

_DTYPES = {"F16": np.float16, "F32": np.float32, "I32": np.int32}
_NAMES = {np.dtype(v): k for k, v in _DTYPES.items()}


# ----------------------------------------------------------------------------- safetensors, streamed
@dataclass
class TensorSpec:
    """One tensor to write: its name, dtype ("F16", "F32", "I32"), shape and a function that returns its values."""
    name: str
    dtype: str
    shape: tuple
    produce: Callable[[], np.ndarray]

    @property
    def nbytes(self) -> int:
        return int(np.prod(self.shape, dtype=np.int64)) * np.dtype(_DTYPES[self.dtype]).itemsize


def write_safetensors(path: Path, specs: Sequence[TensorSpec], metadata: Optional[dict] = None) -> dict:
    """Writes ``specs`` to a safetensors file, calling each producer only when its bytes are written (one tensor in
    memory at a time). Returns {"name", "bytes", "sha256", "tensors"}."""
    header: dict = {"__metadata__": {str(k): str(v) for k, v in (metadata or {}).items()}}
    offset = 0
    for s in specs:
        if s.name in header:
            raise ValueError(f"duplicate tensor name {s.name}")
        header[s.name] = {"dtype": s.dtype, "shape": [int(d) for d in s.shape], "data_offsets": [offset, offset + s.nbytes]}
        offset += s.nbytes
    raw = json.dumps(header, separators=(",", ":")).encode("utf-8")
    raw += b" " * (-len(raw) % 8)  # the data section starts 8-byte aligned
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    tmp = path.with_suffix(path.suffix + ".part")
    with tmp.open("wb") as f:
        for chunk in (struct.pack("<Q", len(raw)), raw):
            f.write(chunk)
            digest.update(chunk)
        for s in specs:
            arr = np.ascontiguousarray(s.produce(), dtype=_DTYPES[s.dtype])
            if tuple(arr.shape) != tuple(s.shape):
                raise ValueError(f"{s.name}: produced shape {arr.shape}, declared {s.shape}")
            data = arr.astype(arr.dtype.newbyteorder("<"), copy=False).tobytes()
            f.write(data)
            digest.update(data)
    tmp.replace(path)
    return {"name": path.name, "bytes": path.stat().st_size, "sha256": digest.hexdigest(), "tensors": len(specs)}


class SafetensorsFile:
    """Read access to a safetensors file through a memory map: a tensor's pages are read only when it is used."""

    def __init__(self, path: Path):
        self.path = Path(path)
        with self.path.open("rb") as f:
            (n,) = struct.unpack("<Q", f.read(8))
            header = json.loads(f.read(n).decode("utf-8"))
        self.metadata: dict = header.pop("__metadata__", {}) or {}
        self.entries: dict = header
        self._base = 8 + n
        self._map = np.memmap(self.path, dtype=np.uint8, mode="r")

    def __contains__(self, name: str) -> bool:
        return name in self.entries

    def names(self) -> list[str]:
        return list(self.entries)

    def numpy(self, name: str) -> np.ndarray:
        e = self.entries[name]
        begin, end = e["data_offsets"]
        raw = self._map[self._base + begin: self._base + end]
        return raw.view(np.dtype(_DTYPES[e["dtype"]]).newbyteorder("<")).reshape(e["shape"])

    def tensor(self, name: str):
        """The tensor as stored (fp16 stays fp16), without copying the file's bytes."""
        import torch

        return torch.from_numpy(np.array(self.numpy(name)))

    def meta_int(self, key: str) -> int:
        return int(self.metadata[key])

    def meta_float(self, key: str) -> float:
        return float(self.metadata[key])

    def meta_ints(self, key: str, default: Optional[list] = None) -> list[int]:
        if key not in self.metadata and default is not None:
            return list(default)
        return [int(x) for x in self.metadata[key].split(",") if x]

    def meta_int_or(self, key: str, default: int) -> int:
        """A metadata integer that packages written before it existed do not have (MeshPad's of 24 Nov)."""
        return int(self.metadata[key]) if key in self.metadata else default

    def torch_view(self, name: str):
        """The tensor as a torch tensor over the memory map (no copy, read-only): pages are read when it is used."""
        import warnings

        import torch

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)  # "the given NumPy array is not writable": it is not written
            return torch.from_numpy(self.numpy(name))


class MappedStateDict:
    """A safetensors checkpoint (e.g. Hugging Face's model.safetensors) as a read-only state dict over a memory map:
    exporting reads one tensor at a time instead of loading the whole checkpoint into RAM."""

    def __init__(self, path: Path):
        self.file = SafetensorsFile(path)

    def __contains__(self, key: str) -> bool:
        return key in self.file

    def __getitem__(self, key: str):
        return self.file.torch_view(key)

    def keys(self):
        return self.file.names()


def file_sha256(path: Path, block: int = 1 << 22) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        while chunk := f.read(block):
            h.update(chunk)
    return h.hexdigest()


def read_manifest(folder: Path) -> dict:
    return json.loads((Path(folder) / MANIFEST).read_text(encoding="utf-8"))


def weights_id(manifest: dict) -> str:
    """The official weights a package was made from, whoever wrote it ("" when the manifest does not say). Two PCs may
    write two different files, hence two "id"s, from the same weights: RADIO's position table is interpolated by the
    exporter and its last digits depend on the processor. What an encoder made of a sketch fits both. The app computes
    the same from the headset's manifest (MeshPadRuntime.WeightsId)."""
    source = manifest.get("source") or {}
    if not source or not all(source.values()):
        return ""
    return hashlib.sha256("".join(f"{k}={source[k]}\n" for k in sorted(source)).encode("utf-8")).hexdigest()[:16]


# ----------------------------------------------------------------------------- MeshPad export
BOS, EOS, PAD = 0, 1, 2
N_DISCRETE = 128
VOCAB = N_DISCRETE + 4  # 0 bos, 1 eos, 2 pad, 3..130 coordinates, 131 "&" (a new strip of faces)
SEP = N_DISCRETE + 3
SPECIAL = (BOS, EOS, PAD, SEP)
COND_IDS = (BOS, EOS)  # the condition sequence of an addition to an empty mesh: [bos, eos]
SAMPLING = {"top_k": 10, "top_p": 0.8, "temperature": 0.5}  # MeshPad's demo (gradio_demo.py, generation_args)
ATTEMPTS = 3  # as the edge server: a sequence that does not decode is sampled again with the next seed


def _t(x) -> np.ndarray:
    """A torch tensor (any dtype) as numpy, same values."""
    return x.detach().cpu().numpy()


def _linear(name: str, weight, bias=None) -> list[TensorSpec]:
    """A torch Linear's (out, in) weight stored as (in, out), fp16 values kept; its bias as stored (fp32)."""
    out_f, in_f = weight.shape
    specs = [TensorSpec(f"{name}.weight", "F16", (in_f, out_f), lambda w=weight: _t(w.to(dtype=w.dtype)).T.astype(np.float16))]
    if bias is not None:
        specs.append(TensorSpec(f"{name}.bias", "F32", tuple(bias.shape), lambda b=bias: _t(b.float())))
    return specs


def _vec(name: str, t, dtype: str = "F32") -> TensorSpec:
    return TensorSpec(name, dtype, tuple(t.shape), lambda x=t: _t(x.float()).astype(_DTYPES[dtype]))


def _table(name: str, t) -> TensorSpec:
    """An embedding table (rows = ids), fp16 values kept."""
    return TensorSpec(name, "F16", tuple(t.shape), lambda x=t: _t(x).astype(np.float16))


def meshpad_sources() -> dict:
    from .meshpad import RADIO_CHECKPOINT, WEIGHTS

    return {"addition": WEIGHTS / "addition.pth", "speculator": WEIGHTS / "speculator.pth", "radio": RADIO_CHECKPOINT}


def export_meshpad(out: Path = PACKAGES / "meshpad", log=print) -> dict:
    """Writes the MeshPad package from checkpoints/meshpad (addition.pth, speculator.pth) and RADIO's architecture.
    Peak RAM: the memory-mapped checkpoints plus one tensor."""
    import torch

    from .loading import read_lock
    from .meshpad import MeshPadWrapper

    t0 = time.perf_counter()
    wrapper = MeshPadWrapper(device="cpu")
    ok, msg = wrapper.weights_available()
    if not ok:
        raise FileNotFoundError(f"MeshPad weights not available: {msg}")
    meta_model = wrapper.instantiate_meta()  # architecture only (meta device): eps, heads, prefix tokens...
    radio = meta_model.vision_tower.model
    pg = radio.patch_generator
    depth, heads = len(radio.blocks), radio.blocks[0].attn.num_heads
    enc_eps = float(radio.blocks[0].norm1.eps)
    assert isinstance(radio.norm, torch.nn.Identity), "RADIO with a final norm: not handled"
    assert pg.cpe_mode and pg.patch_size == 16 and pg.abs_pos, "unexpected RADIO patch generator"
    dec = meta_model.transformer.model.decoder
    cfg = meta_model.transformer.config
    assert not cfg.do_layer_norm_before and dec.final_layer_norm is None, "OPT-350M is post-LN"
    dec_eps = float(dec.layers[0].self_attn_layer_norm.eps)
    n_layers, n_heads = cfg.num_hidden_layers, cfg.num_attention_heads

    src = meshpad_sources()
    sd = torch.load(src["addition"], map_location="cpu", mmap=True, weights_only=True)
    spec_sd = torch.load(src["speculator"], map_location="cpu", mmap=True, weights_only=True)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)

    # ---- encoder: RADIO + MeshPad's projections of its summary and spatial tokens
    enc_specs, enc_meta = radio_parts(sd, "vision_tower.", radio)
    enc_specs += [*_linear("cond_head_proj", sd["cond_head_proj.weight"], sd["cond_head_proj.bias"]),
                  *_linear("cond_proj", sd["cond_proj.weight"], sd["cond_proj.bias"])]
    enc_meta["out_dim"] = int(sd["cond_proj.weight"].shape[0])
    log(f"encoder: RADIO v2.5-H, {depth} blocks, {heads} heads, dim {enc_meta['dim']}, {enc_meta['num_skip']} prefix "
        f"tokens ...")
    files = {"encoder": write_safetensors(out / "encoder.safetensors", enc_specs, enc_meta)}

    # ---- decoder: OPT-350M (post layer norm) with MeshAnything V2's embeddings, and the speculator
    dec_specs, dec_meta = decoder_parts(sd, "transformer.", cfg, int(meta_model.cond_length))
    dec_meta["max_new_tokens"] = int(wrapper_max_new_tokens(meta_model))
    assert dec_meta["ln_eps"] == repr(dec_eps)
    log(f"decoder: OPT-350M, {n_layers} layers, {n_heads} heads, hidden {dec_meta['hidden']} ...")
    files["decoder"] = write_safetensors(out / "decoder.safetensors", dec_specs, dec_meta)
    spec_specs, spec_meta = speculator_parts(spec_sd)
    log("speculator: 2 heads ...")
    files["speculator"] = write_safetensors(out / "speculator.safetensors", spec_specs, spec_meta)

    lock = read_lock().get("weights", {})
    source = {"addition.pth": lock.get("meshpad/addition/addition.pth", {}).get("sha256"),
              "speculator.pth": lock.get("meshpad/addition/speculator.pth", {}).get("sha256"),
              "radio": lock.get("radio_v2.5-h", {}).get("sha256")}
    manifest = meshpad_manifest(files, dec_meta["max_new_tokens"], source,
                                {"encoder": count_params(enc_specs), "decoder": count_params(dec_specs),
                                 "speculator": count_params(spec_specs)})
    write_manifest(out, manifest)
    log(f"package written to {out} in {time.perf_counter() - t0:.0f} s "
        f"({sum(f['bytes'] for f in files.values()) / 2**30:.2f} GB)")
    return manifest


def radio_parts(sd, v: str, radio, round16: bool = False) -> tuple[list[TensorSpec], dict]:
    """RADIO v2.5-H's tensors (``v`` = "vision_tower." in MeshPad's and MeshInPainting's state dicts; ``radio`` = the
    meta model's vision_tower.model, for its architecture) and metadata, without the projections. Matrices are stored
    in fp16 as always; round16 also takes vectors and buffers through fp16, as MeshInPainting's loader does
    (model.half()); MeshPad's package keeps them as its checkpoint stores them."""
    import torch

    pg = radio.patch_generator
    depth, heads = len(radio.blocks), radio.blocks[0].attn.num_heads
    eps = float(radio.blocks[0].norm1.eps)
    r16 = (lambda t: t.to(torch.float16).float()) if round16 else (lambda t: t)  # noqa: E731
    summary_idxs = [int(i) for i in sd[v + "summary_idxs"].tolist()]
    prefix = sd[v + "model.patch_generator.cls_token.token"]
    num_skip = int(prefix.shape[0])
    assert num_skip == pg.num_skip and max(summary_idxs) < pg.num_cls_tokens

    def pos_224() -> np.ndarray:  # RADIO's own eval-mode code path, with the real grid
        pg.pos_embed = torch.nn.Parameter(r16(sd[v + "model.patch_generator.pos_embed"]).float(), requires_grad=False)
        pg.eval()
        with torch.no_grad():
            pe = pg.get_pos_enc(1, None, (224, 224))
        return _t(pe[0].float())

    patch_w = sd[v + "model.patch_generator.embedder.weight"]  # (1280, 768), no bias
    specs = [
        _vec("mean", r16(sd[v + "input_conditioner.norm_mean"].reshape(-1))),
        _vec("std", r16(sd[v + "input_conditioner.norm_std"].reshape(-1))),
        *_linear("patch", patch_w),
        TensorSpec("pos", "F32", (196, patch_w.shape[0]), pos_224),
        _table("prefix", prefix),
    ]
    for i in range(depth):
        b = f"{v}model.blocks.{i}."
        specs += [_vec(f"blocks.{i}.norm1.weight", r16(sd[b + "norm1.weight"])),
                  _vec(f"blocks.{i}.norm1.bias", r16(sd[b + "norm1.bias"])),
                  *_linear(f"blocks.{i}.qkv", sd[b + "attn.qkv.weight"], r16(sd[b + "attn.qkv.bias"])),
                  *_linear(f"blocks.{i}.proj", sd[b + "attn.proj.weight"], r16(sd[b + "attn.proj.bias"])),
                  _vec(f"blocks.{i}.norm2.weight", r16(sd[b + "norm2.weight"])),
                  _vec(f"blocks.{i}.norm2.bias", r16(sd[b + "norm2.bias"])),
                  *_linear(f"blocks.{i}.fc1", sd[b + "mlp.fc1.weight"], r16(sd[b + "mlp.fc1.bias"])),
                  *_linear(f"blocks.{i}.fc2", sd[b + "mlp.fc2.weight"], r16(sd[b + "mlp.fc2.bias"]))]
    dim = int(patch_w.shape[0])
    meta = {"depth": depth, "heads": heads, "dim": dim, "patch": 16, "image": 224, "grid": 14, "num_skip": num_skip,
            "summary_idxs": ",".join(map(str, summary_idxs)), "ln_eps": repr(eps), "out_tokens": len(summary_idxs) + 196}
    return specs, meta


def decoder_parts(sd, prefix: str, cfg, cond_length: int, cond_ids: Sequence[int] = COND_IDS, pos_offset: int = 0,
                  spec_hidden: Sequence[int] = (6, 12, 18, 24), faces_key: str = "token_embed_positions",
                  face_rule: str = "loop", pos_clamp: Optional[int] = None) -> tuple[list[TensorSpec], dict]:
    """The ShapeOPT decoder's tensors (``prefix`` = "transformer." in MeshPad's and MeshAnything V2's state dicts)
    and its metadata. MeshPad: two condition ids before the condition embeddings (their own position table), positions
    = index in the sequence, speculator state from 4 layers. MeshAnything V2 (cond_ids=(), pos_offset=2,
    spec_hidden=()): only the embeddings, OPT's own position offset of 2, no speculator. FastMesh's vertex decoder
    (prefix "vert_gen.transformer.") also adds, instead of the face embedding, a "block" embedding chosen by the token
    (faces_key "block_embed", face_rule "block:515": row 1 for ids below 515, the block tokens and the specials) and
    clamps the position index (pos_clamp, its max_position_embeddings - 2). The table that rule indexes is stored as
    embed_faces either way."""
    d = prefix + "model.decoder."
    tokens = sd[d + "embed_tokens.weight"] if d + "embed_tokens.weight" in sd else sd[prefix + "lm_head.weight"]
    specs = [_table("embed_tokens", tokens),  # tied to lm_head in OPT: Hugging Face's file stores only lm_head
             _table("embed_faces", sd[d + faces_key + ".weight"]),
             _table("embed_positions", sd[d + "embed_positions.weight"])]
    if cond_ids:
        specs.append(_table("embed_cond_positions", sd[d + "embed_conditional_sequence_positions.weight"]))
    specs.append(_table("cond_embed", sd[d + "cond_embed.weight"]))
    n_layers = int(cfg.num_hidden_layers)
    for i in range(n_layers):
        p = f"{d}layers.{i}."
        a = p + "self_attn."
        specs += [*_linear(f"layers.{i}.q", sd[a + "q_proj.weight"], sd[a + "q_proj.bias"]),
                  *_linear(f"layers.{i}.k", sd[a + "k_proj.weight"], sd[a + "k_proj.bias"]),
                  *_linear(f"layers.{i}.v", sd[a + "v_proj.weight"], sd[a + "v_proj.bias"]),
                  *_linear(f"layers.{i}.o", sd[a + "out_proj.weight"], sd[a + "out_proj.bias"]),
                  _vec(f"layers.{i}.ln1.weight", sd[p + "self_attn_layer_norm.weight"]),
                  _vec(f"layers.{i}.ln1.bias", sd[p + "self_attn_layer_norm.bias"]),
                  *_linear(f"layers.{i}.fc1", sd[p + "fc1.weight"], sd[p + "fc1.bias"]),
                  *_linear(f"layers.{i}.fc2", sd[p + "fc2.weight"], sd[p + "fc2.bias"]),
                  _vec(f"layers.{i}.ln2.weight", sd[p + "final_layer_norm.weight"]),
                  _vec(f"layers.{i}.ln2.bias", sd[p + "final_layer_norm.bias"])]
    specs += _linear("lm_head", sd[prefix + "lm_head.weight"])
    eps = getattr(cfg, "layer_norm_eps", None) or 1e-5  # nn.LayerNorm's default, what OPT uses
    vocab = int(sd[prefix + "lm_head.weight"].shape[0])
    meta = {"layers": n_layers, "heads": int(cfg.num_attention_heads), "hidden": int(cfg.hidden_size),
            "ffn": int(cfg.ffn_dim), "ln_eps": repr(float(eps)), "post_ln": 1, "vocab": vocab,
            "n_discrete": N_DISCRETE if vocab == VOCAB else vocab - 3,
            "bos": BOS, "eos": EOS, "pad": PAD, "sep": SEP if vocab == VOCAB else -1, "cond_length": int(cond_length),
            "cond_ids": ",".join(map(str, cond_ids)), "spec_hidden": ",".join(map(str, spec_hidden)),
            "max_positions": int(sd[d + "embed_positions.weight"].shape[0])}
    if pos_offset:  # absent = 0: MeshPad's packages written before MeshAnything V2 keep working
        meta["pos_offset"] = int(pos_offset)
    if face_rule != "loop":  # absent = MeshPad's and MeshAnything V2's loop state machine
        meta["face_rule"] = face_rule
    if pos_clamp is not None:
        meta["pos_clamp"] = int(pos_clamp)
    return specs, meta


def speculator_parts(spec_sd) -> tuple[list[TensorSpec], dict]:
    """fms-extras' MLPSpeculator (n_predict 2, no input scaling, untied weights, one projection per head). MeshPad's
    fork stores each projection as proj.i.0 (a Sequential), IBM's original (MeshInPainting) as proj.i."""
    n_predict = sum(1 for k in spec_sd if k.startswith("emb.") and k.endswith(".weight"))
    proj = (lambda i: spec_sd[f"proj.{i}.0.weight"] if f"proj.{i}.0.weight" in spec_sd  # noqa: E731
            else spec_sd[f"proj.{i}.weight"])
    emb_dim = int(proj(0).shape[1])
    inner = int(proj(0).shape[0])
    state_weight = 0.5 ** (0.5 / n_predict)
    emb_weight = math.sqrt((1 - state_weight ** 2) * (inner / 2))
    specs = []
    for i in range(n_predict):
        specs += [_table(f"emb.{i}", spec_sd[f"emb.{i}.weight"]), *_linear(f"proj.{i}", proj(i)),
                  *_linear(f"head.{i}", spec_sd[f"head.{i}.weight"]),
                  _vec(f"ln.{i}.weight", spec_sd[f"ln.{i}.weight"]), _vec(f"ln.{i}.bias", spec_sd[f"ln.{i}.bias"])]
    return specs, {"n_predict": n_predict, "emb_dim": emb_dim, "alpha": repr(emb_weight / state_weight), "eps": "1e-06"}


def meshpad_manifest(files: dict, max_new_tokens: int, source: Optional[dict] = None,
                     params: Optional[dict] = None) -> dict:
    return {
        "format": FORMAT, "model": "meshpad", "display": "MeshPad", "kind": "meshpad", "input": "sketch",
        "id": hashlib.sha256("".join(f["sha256"] for f in files.values()).encode()).hexdigest()[:16],
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "exporter": "models/export_ondevice.py",
        "source": source or {}, "files": files, "conditions": {},
        "sketch": {"size": 224, "white": 1.0, "stroke": 0.0},
        "generation": {**SAMPLING, "attempts": ATTEMPTS, "max_new_tokens": int(max_new_tokens)},
        "params": params or {},
    }


def wrapper_max_new_tokens(model) -> int:
    """MeshPad's own limit: gen_n_max_triangles * 9 * max_seq_ratio + 3 (10083 tokens)."""
    return int(model.args.gen_n_max_triangles * model.face_per_token * model.max_seq_ratio + 3)


def count_params(specs: Iterable[TensorSpec]) -> int:
    return int(sum(np.prod(s.shape, dtype=np.int64) for s in specs))


def write_manifest(folder: Path, manifest: dict) -> None:
    (Path(folder) / MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def export_conditions(folder: Path, scene_dir: Path, ref: Optional["MeshPadReference"] = None, log=print) -> dict:
    """The encoder's output for every sketch of a scene (data/scenes/<scene>/<id>_sketch.png), one fp16 tensor per
    object id, in cond_<scene>.safetensors: with it the headset needs no encoder (memory) and skips its time."""
    from .sketch import load_sketch, sketch_tensor

    folder, scene_dir = Path(folder), Path(scene_dir)
    sketches = sorted(scene_dir.glob("*_sketch.png"))
    if not sketches:
        raise FileNotFoundError(f"no *_sketch.png in {scene_dir}: python data/scenes/build_scene.py")
    ref = ref or MeshPadReference(folder, parts=("encoder",))
    red = bool(read_manifest(folder).get("sketch", {}).get("red"))  # MeshInPainting: the strokes red, as trained
    values = {}
    for png in sketches:
        oid = png.name[: -len("_sketch.png")]
        t0 = time.perf_counter()
        values[oid] = ref.encode(sketch_tensor(load_sketch(png), red=red)[0]).numpy().astype(np.float16)
        log(f"  {oid}: encoded in {time.perf_counter() - t0:.1f} s")
    shape = next(iter(values.values())).shape
    name = f"cond_{scene_dir.name}.safetensors"
    info = write_safetensors(folder / name, [TensorSpec(k, "F16", shape, lambda a=a: a) for k, a in values.items()],
                             {"scene": scene_dir.name})
    manifest = read_manifest(folder)
    manifest.setdefault("conditions", {})[scene_dir.name] = info
    write_manifest(folder, manifest)
    return info


# ----------------------------------------------------------------------------- what the app computes
class SplitMix64:
    """Tiny deterministic generator, the same in C# (OnDevice/Sampler.cs): a seed gives the same draws in both."""
    MASK = (1 << 64) - 1

    def __init__(self, seed: int):
        self.state = seed & self.MASK

    def skip(self, draws: int) -> None:
        """As if so many numbers had been drawn already."""
        self.state = (self.state + draws * 0x9E3779B97F4A7C15) & self.MASK

    def next_u64(self) -> int:
        self.state = (self.state + 0x9E3779B97F4A7C15) & self.MASK
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & self.MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & self.MASK
        return z ^ (z >> 31)

    def uniform(self) -> float:
        """[0, 1) with 53 random bits."""
        return (self.next_u64() >> 11) * (1.0 / (1 << 53))


def sampling_probs(logits: np.ndarray, top_k: int = 10, top_p: float = 0.8, temperature: float = 0.5) -> np.ndarray:
    """The distribution transformers samples from with MeshPad's settings: TemperatureLogitsWarper, then TopK (ties
    with the k-th value kept), then TopP (sorted ascending, the tail whose cumulative mass is <= 1 - top_p removed,
    the most likely token always kept), then softmax. Computed in float64."""
    s = np.asarray(logits, dtype=np.float64) / temperature
    kth = np.sort(s)[::-1][min(top_k, len(s)) - 1]
    s = np.where(s < kth, -np.inf, s)
    order = np.argsort(s, kind="stable")
    p = np.exp(s[order] - s[order[-1]])
    remove = np.cumsum(p / p.sum()) <= (1 - top_p)
    remove[-1] = False
    s[order[remove]] = -np.inf
    p = np.exp(s - s.max())
    return p / p.sum()


def sample_token(logits: np.ndarray, rng: Optional[SplitMix64], top_k: int = 10, top_p: float = 0.8,
                 temperature: float = 0.5) -> int:
    """A token drawn from sampling_probs with one uniform number of ``rng`` (the first index whose cumulative
    probability exceeds it); rng None = greedy (argmax, first index on ties)."""
    if rng is None:
        return int(np.argmax(np.asarray(logits)))
    p = sampling_probs(logits, top_k, top_p, temperature)
    u, c = rng.uniform(), 0.0
    nonzero = np.flatnonzero(p > 0)
    for i in nonzero:
        c += p[i]
        if u < c:
            return int(i)
    return int(nonzero[-1])


def passes_of(tokens: Sequence[int], speculator: bool = True) -> int:
    """How many decoder passes gave these tokens, hence how many random numbers a sampled generation drew for them: with
    the speculator an x brings its y and z, a special token comes alone."""
    passes = at = 0
    while at < len(tokens):
        at += 3 if speculator and tokens[at] not in SPECIAL else 1
        passes += 1
    return passes


class FaceIds:
    """MeshPad's OPTLoopEmbedding state machine: which of the 10 "face" embeddings each generated token gets
    (0-2 special tokens, 3 the strip separator, 4-6 x/y/z of the first triangle's vertices, 7-9 of later vertices)."""

    def __init__(self):
        self.state, self.loop = 9, 0

    def next(self, token: int) -> int:
        if token in (BOS, EOS, PAD):
            self.state, self.loop = 9, 0
            return token
        if token == SEP:
            self.state, self.loop = 9, 0
            return 3
        if self.state == 0:
            face = 7 + self.loop % 3
        else:
            self.state -= 1
            face = 4 + self.loop % 3
        self.loop += 1
        return face


class BlockFaces:
    """FastMesh's block embedding: row 1 for the ids below ``limit`` (the specials and the 8^3 block tokens, 3..514),
    row 0 for the 16^3 offset tokens (ShapeOPTDecoder.block_embed((input_ids < 512 + 3).int()))."""

    def __init__(self, limit: int = 515):
        self.limit = limit

    def next(self, token: int) -> int:
        return 1 if token < self.limit else 0


def face_ids_for(rule: str):
    """The face-id rule a decoder file names: "loop" (MeshPad, MeshAnything V2) or "block:<limit>" (FastMesh)."""
    if rule.startswith("block"):
        return BlockFaces(int(rule.split(":")[1]) if ":" in rule else 515)
    return FaceIds()


def mesh_tokens(generated: Sequence[int], max_new_tokens: int) -> list[int]:
    """MeshPadAdd.generate's post-processing: the generated ids in a buffer of max_new_tokens (padded with eos), first
    and last slot dropped, specials -> -1 (pad), coordinates shifted to 0..127."""
    buf = list(generated[:max_new_tokens]) + [EOS] * max(0, max_new_tokens - len(generated))
    out = []
    for t in buf[1:-1]:
        out.append(-1 if t in (BOS, EOS, PAD) else t - 3)
    return out


def detokenize(tokens: Sequence[int], n_max_triangles: int = 1600) -> tuple[np.ndarray, bool]:
    """MeshPadBase.loop_detokenize for one sequence: (F, 3, 3) triangles (only complete ones) and its error mark."""
    n = n_max_triangles * 3 * 10
    coors = np.full((n, 3), np.nan, dtype=np.float32)
    coors[:3] = [[-0.1, 0.0, 0.1], [-0.1, 0.1, 0.2], [-0.3, 0.3, 0.2]]
    check, count, error = 0, 0, False
    for t in tokens:
        if t == -1:
            if check < 9 or check % 3 != 0:
                error = True
            break
        if t == N_DISCRETE:  # the "&" separator, after the -3 shift
            if check < 9 or check % 3 != 0:
                error = True
                break
            check = 0
            continue
        if check % 3 == 0 and check >= 9:
            coors[count] = coors[count - 2]
            coors[count + 1] = coors[count - 1]
            count += 2
        coors[count, check % 3] = t / N_DISCRETE - 0.5  # undiscretize to [-0.5, 0.5)
        if check % 3 == 2:
            count += 1
        check += 1
    if count <= 3 or check % 3 != 0:
        error = True
    if error:
        coors[-1, -1] = 0.0
    tri = coors.reshape(-1, 3, 3)
    error_mark = bool(np.isfinite(tri[-1, -1, -1]) and tri[-1, -1, -1] == 0)
    valid = tri[np.all(np.isfinite(tri.reshape(-1, 9)), axis=1)]
    return valid, error_mark


class StripDecoder:
    """detokenize one generated token at a time, for a mesh shown while it grows (StripDecoder.cs on the headset):
    ``add`` takes the raw ids in the order they are generated (the bos a sequence starts with is implicit; MeshPad and
    MeshAnything V2 generate theirs: skipped) and says when one completes a triangle; ``triangles`` holds 9 floats per
    triangle, in the model's frame. A break that stops loop_detokenize (a strip ended before 3 whole vertices, a special
    token) stops it for good. The only difference: with a first strip too short, loop_detokenize also returns a triangle
    of its own start values; here none."""

    def __init__(self):
        self.triangles: list = []
        self._strip: list = []   # the strip's whole vertices (the last two are enough)
        self._vertex: list = []  # coordinates of the vertex being read
        self._count = 0          # coordinates in the strip
        self._started = self._stopped = False

    def add(self, token: int) -> bool:
        if self._stopped:
            return False
        first, self._started = not self._started, True
        if token in (BOS, EOS, PAD):
            self._stopped = not (first and token == BOS)
            return False
        if token == SEP:
            self._stopped = self._count < 9 or self._count % 3 != 0
            self._strip, self._vertex, self._count = [], [], 0
            return False
        self._vertex.append((token - 3) / N_DISCRETE - 0.5)
        self._count += 1
        if len(self._vertex) < 3:
            return False
        self._strip.append(self._vertex)
        self._vertex = []
        if len(self._strip) < 3:
            return False
        for vertex in self._strip:
            self.triangles += vertex
        del self._strip[0]
        return True


@dataclass
class Generation:
    tokens: list = field(default_factory=list)       # every generated id, specials included, in order
    logits: list = field(default_factory=list)       # the decoder's logits each time a token was chosen (fp32)
    spec: list = field(default_factory=list)         # (y, z) the speculator added after each choice, or None
    steps: int = 0                                   # decoder passes after the prefill
    resumed: int = 0                                 # of the tokens, those another device had generated (resume=)
    truncated: bool = False
    seconds: float = 0.0
    triangles: Optional[np.ndarray] = None
    detokenize_error: bool = False
    n_mesh_tokens: int = 0


class DecoderReference:
    """The on-device algorithm in PyTorch (fp32 compute, the package's weights): the decoder side, the same for MeshPad
    and MeshAnything V2 (the same ShapeOPT, OPT-350M post-LN), driven by the decoder file's metadata (condition ids,
    position offset, speculator state)."""

    def __init__(self, folder: Path, parts: Sequence[str]):
        import torch

        self.torch = torch
        self.folder = Path(folder)
        self.manifest = read_manifest(self.folder)
        self.files = {p: SafetensorsFile(self.folder / self.manifest["files"][p]["name"])
                      for p in parts if p in self.manifest["files"]}
        self._cache: dict = {}

    def w(self, part: str, name: str):
        """A weight in fp32 (the package's fp16 values, exactly). The decoder's and the speculator's are kept converted
        (they are used at every step); the encoder's are converted at each use (once per input; 2.5 GB in fp32 for
        MeshPad's RADIO)."""
        if part not in ("decoder", "speculator"):  # encoders; FastMesh's refiner and face network: once per mesh
            return self.files[part].tensor(name).float()
        key = (part, name)
        if key not in self._cache:
            self._cache[key] = self.files[part].tensor(name).float()
        return self._cache[key]

    @property
    def cond_ids(self) -> list[int]:
        """Ids before the condition embeddings: MeshPad's [bos, eos] (an addition to an empty mesh); none for
        MeshAnything V2."""
        return self.files["decoder"].meta_ints("cond_ids")

    @property
    def pos_offset(self) -> int:
        """embed_positions row = index in the sequence + this: 0 for MeshPad (its two condition ids take OPT's offset
        of 2), 2 for MeshAnything V2 (OPTLearnedPositionalEmbedding's offset)."""
        return self.files["decoder"].meta_int_or("pos_offset", 0)

    @property
    def prefix_length(self) -> int:
        return self.files["decoder"].meta_int("cond_length") + len(self.cond_ids)

    @property
    def pos_clamp(self) -> int:
        """Largest position index (FastMesh clamps it at max_position_embeddings - 2; none for the others)."""
        return self.files["decoder"].meta_int_or("pos_clamp", 1 << 30)

    def face_ids(self):
        return face_ids_for(self.files["decoder"].metadata.get("face_rule", "loop"))

    @property
    def has_speculator(self) -> bool:
        return "speculator" in self.files and bool(self.files["decoder"].meta_ints("spec_hidden"))

    def _layers(self, h, kv: Optional[list], causal_new: bool = True):
        """The 24 post-LN OPT layers on the new tokens h (T, 1024), attending to the cache kv[i] = (K, V) with K, V
        (heads, P, 64) and to the new tokens themselves (causal). Returns h, the new (k, v) per layer and the hidden
        states the speculator reads (outputs of the layers before 6, 12, 18 and after the last; None without one)."""
        torch, F = self.torch, self.torch.nn.functional
        d, m = (lambda n: self.w("decoder", n)), self.files["decoder"]
        hidden, heads, eps = m.meta_int("hidden"), m.meta_int("heads"), m.meta_float("ln_eps")
        hd = hidden // heads
        t = h.shape[0]
        mask_new = torch.triu(torch.full((t, t), float("-inf")), diagonal=1) if causal_new else torch.zeros(t, t)
        spec_at = {k - 1 for k in m.meta_ints("spec_hidden")}
        spec, new_kv = [], []
        for i in range(m.meta_int("layers")):
            p = f"layers.{i}."
            q = ((h @ d(p + "q.weight") + d(p + "q.bias")) * hd ** -0.5).reshape(t, heads, hd).transpose(0, 1)
            k = (h @ d(p + "k.weight") + d(p + "k.bias")).reshape(t, heads, hd).transpose(0, 1)
            v = (h @ d(p + "v.weight") + d(p + "v.bias")).reshape(t, heads, hd).transpose(0, 1)
            s_new = q @ k.transpose(-1, -2) + mask_new
            if kv is not None:  # one softmax over the cached and the new keys, as the app's graph computes it
                s_old = q @ kv[i][0].transpose(-1, -2)
                top = torch.maximum(s_old.amax(-1, keepdim=True), s_new.amax(-1, keepdim=True))
                e_old, e_new = torch.exp(s_old - top), torch.exp(s_new - top)
                att = (e_old @ kv[i][1] + e_new @ v) / (e_old.sum(-1, keepdim=True) + e_new.sum(-1, keepdim=True))
            else:
                att = torch.softmax(s_new, dim=-1) @ v
            h = h + att.transpose(0, 1).reshape(t, hidden) @ d(p + "o.weight") + d(p + "o.bias")
            h = F.layer_norm(h, (hidden,), d(p + "ln1.weight"), d(p + "ln1.bias"), eps)
            h = h + F.relu(h @ d(p + "fc1.weight") + d(p + "fc1.bias")) @ d(p + "fc2.weight") + d(p + "fc2.bias")
            h = F.layer_norm(h, (hidden,), d(p + "ln2.weight"), d(p + "ln2.bias"), eps)
            new_kv.append((k, v))
            if i in spec_at:
                spec.append(h[-1])
        return h, new_kv, (torch.cat(spec) if spec else None)

    def prefill(self, cond):
        """The condition ids (MeshPad: [bos, eos]; MeshAnything V2: none) and the condition embeddings -> (logits of
        the first token, speculator state, cache)."""
        torch = self.torch
        d = lambda n: self.w("decoder", n)  # noqa: E731
        ids = torch.tensor(self.cond_ids, dtype=torch.long)
        first = len(self.cond_ids) + self.pos_offset  # embed_positions row of the first condition embedding
        with torch.no_grad():
            x = cond.float()
            pos = d("embed_positions")[first: first + cond.shape[0]]
            if len(ids):
                head = d("embed_tokens")[ids] + d("embed_faces")[ids]      # face ids of [bos, eos] are 0, 1
                x = torch.cat([head, x])
                pos = torch.cat([d("embed_cond_positions")[ids + 2], pos])
            h, kv, state = self._layers(x + d("cond_embed")[0] + pos, None)
            return h[-1] @ d("lm_head.weight"), state, kv

    def step(self, tokens: Sequence[int], first_index: int, faces: Sequence[int], kv: list):
        """New tokens at absolute positions first_index.. (the prefix is 0..prefix_length-1): logits of the next one,
        state, cache."""
        torch = self.torch
        d = lambda n: self.w("decoder", n)  # noqa: E731
        ids, f = torch.tensor(list(tokens)), torch.tensor(list(faces))
        idx = torch.arange(first_index, first_index + len(tokens)).clamp(max=self.pos_clamp) + self.pos_offset
        with torch.no_grad():
            x = d("embed_tokens")[ids] + d("embed_faces")[f] + d("cond_embed")[1] + d("embed_positions")[idx]
            h, new_kv, state = self._layers(x, kv)
            kv = [(torch.cat([K, k], dim=1), torch.cat([V, v], dim=1)) for (K, V), (k, v) in zip(kv, new_kv)]
            return h[-1] @ d("lm_head.weight"), state, kv

    def speculate(self, state, token: int) -> tuple[int, int]:
        """The speculator's greedy guesses of the y and z tokens after an x token (MLPSpeculator.generate_suffixes
        with topk [1, 1], n 1)."""
        torch, F = self.torch, self.torch.nn.functional
        s, m = (lambda n: self.w("speculator", n)), self.files["speculator"]
        alpha, eps = m.meta_float("alpha"), m.meta_float("eps")
        out, ind, x = [], token, state.float()
        with torch.no_grad():
            for i in range(m.meta_int("n_predict")):
                x = x @ s(f"proj.{i}.weight") + s(f"emb.{i}")[ind] * alpha
                x = x * torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + eps) * s(f"ln.{i}.weight") + s(f"ln.{i}.bias")
                x = F.gelu(x)
                ind = int(torch.argmax(x @ s(f"head.{i}.weight")))
                out.append(ind)
        return out[0], out[1]

    def generate(self, cond, seed: Optional[int] = 0, max_new_tokens: Optional[int] = None, speculator: bool = True,
                 time_budget_s: Optional[float] = None, keep_logits: bool = False,
                 resume: Sequence[int] = ()) -> Generation:
        """The tokens (sample_tokens), then MeshPad's / MeshAnything V2's post-processing and detokenizer: triangles."""
        out = self.sample_tokens(cond, seed, max_new_tokens, speculator, time_budget_s, keep_logits, resume)
        limit = int(max_new_tokens or self.manifest["generation"]["max_new_tokens"])
        toks = mesh_tokens(out.tokens, limit)
        out.n_mesh_tokens = sum(1 for t in toks if t != -1)
        tri, out.detokenize_error = detokenize(toks)
        out.triangles = tri if len(tri) >= 2 else None
        return out

    def sample_tokens(self, cond, seed: Optional[int] = 0, max_new_tokens: Optional[int] = None,
                      speculator: bool = True, time_budget_s: Optional[float] = None, keep_logits: bool = False,
                      resume: Sequence[int] = (), block: int = 64) -> Generation:
        """seed None = greedy. The sampling loop of MeshPad (and of transformers' generate for MeshAnything V2 and
        FastMesh): choose a token from the last logits; with a speculator, after an x token it adds y and z; stop at
        eos (as the last token added) or at max_new_tokens. resume: the first tokens of the same generation (same seed),
        whole passes, made by another device (the edge, before it disappeared): they are fed ``block`` at a time instead
        of being chosen again, and the generation goes on from there with the random numbers that come next. The bos a
        model writes first may be missing from them: the edge does not send it."""
        g = self.manifest["generation"]
        limit = int(max_new_tokens or g["max_new_tokens"])
        rng = None if seed is None else SplitMix64(seed)
        resume = list(resume)
        if resume and resume[0] != BOS and not self.files["decoder"].meta_int_or("refeed_bos", 0):
            resume.insert(0, BOS)  # MeshInPainting's is fed again instead, and is not one of its tokens
        speculator = speculator and self.has_speculator
        if rng is not None:
            rng.skip(passes_of(resume, speculator))
        t0 = time.perf_counter()
        prefix = self.prefix_length
        faces, out = self.face_ids(), Generation(tokens=resume, resumed=len(resume))
        if resume and (resume[-1] == EOS or len(resume) >= limit):  # the other device had finished
            out.truncated = resume[-1] != EOS
            return out
        logits, state, kv = self.prefill(cond)
        for at in range(0, out.resumed, block):
            new = out.tokens[at: at + block]
            logits, state, kv = self.step(new, prefix + at, [faces.next(t) for t in new], kv)
        while True:
            row = logits.numpy()
            if keep_logits:
                out.logits.append(row.copy())
            x = sample_token(row, rng, g["top_k"], g["top_p"], g["temperature"])
            new = [x]
            if speculator and x not in SPECIAL:
                new += list(self.speculate(state, x))
            out.spec.append(new[1:] if len(new) > 1 else None)
            out.tokens += new
            if out.tokens[-1] == EOS or len(out.tokens) >= limit:
                out.truncated = out.tokens[-1] != EOS
                break
            if time_budget_s and time.perf_counter() - t0 > time_budget_s:
                out.truncated = True
                break
            first = prefix + len(out.tokens) - len(new)
            logits, state, kv = self.step(new, first, [faces.next(t) for t in new], kv)
            out.steps += 1
        out.seconds = time.perf_counter() - t0
        return out


class MeshPadReference(DecoderReference):
    """MeshPad's on-device algorithm: RADIO on the sketch, then the shared decoder with the speculator."""

    def __init__(self, folder: Path = PACKAGES / "meshpad", parts: Sequence[str] = ("encoder", "decoder", "speculator"),
                 encoder_device: str = "cpu"):
        """encoder_device: a CUDA device keeps the encoder's weights there (fp16 as stored, 1.3 GB; computed in fp32
        as on the CPU)."""
        super().__init__(folder, parts)
        self.encoder_device = encoder_device
        self._on_gpu = {} if encoder_device == "cpu" or "encoder" not in self.files else {
            n: self.files["encoder"].tensor(n).to(encoder_device) for n in self.files["encoder"].names()}

    def encode(self, image) -> "torch.Tensor":
        """image (3, 224, 224) in [0, 1], white = 1 -> (199, 1024) condition embeddings (MeshPad's process_image)."""
        torch, F = self.torch, self.torch.nn.functional
        gpu, m = self._on_gpu, self.files["encoder"]
        e = (lambda n: gpu[n].float()) if gpu else (lambda n: self.w("encoder", n))
        image = image.to(self.encoder_device)
        dim, heads, depth = m.meta_int("dim"), m.meta_int("heads"), m.meta_int("depth")
        eps, grid, patch = m.meta_float("ln_eps"), m.meta_int("grid"), m.meta_int("patch")
        with torch.no_grad():
            x = (image.float() - e("mean")[:, None, None]) / e("std")[:, None, None]
            x = x.reshape(3, grid, patch, grid, patch).permute(1, 3, 0, 2, 4).reshape(grid * grid, 3 * patch * patch)
            h = torch.cat([e("prefix"), x @ e("patch.weight") + e("pos")])
            n, hd = h.shape[0], dim // heads
            for i in range(depth):
                b = f"blocks.{i}."
                a = F.layer_norm(h, (dim,), e(b + "norm1.weight"), e(b + "norm1.bias"), eps)
                qkv = (a @ e(b + "qkv.weight") + e(b + "qkv.bias")).reshape(n, 3, heads, hd).permute(1, 2, 0, 3)
                att = torch.softmax(qkv[0] @ qkv[1].transpose(-1, -2) * hd ** -0.5, dim=-1) @ qkv[2]
                h = h + att.transpose(0, 1).reshape(n, dim) @ e(b + "proj.weight") + e(b + "proj.bias")
                a = F.layer_norm(h, (dim,), e(b + "norm2.weight"), e(b + "norm2.bias"), eps)
                h = h + F.gelu(a @ e(b + "fc1.weight") + e(b + "fc1.bias")) @ e(b + "fc2.weight") + e(b + "fc2.bias")
            summary = h[m.meta_ints("summary_idxs")]
            feats = h[m.meta_int("num_skip"):]
            out = torch.cat([summary @ e("cond_head_proj.weight") + e("cond_head_proj.bias"),
                             feats @ e("cond_proj.weight") + e("cond_proj.bias")])
            if "vision_norm.weight" in m:  # MeshInPainting: a LayerNorm after the projections
                out = F.layer_norm(out, (out.shape[1],), e("vision_norm.weight"), e("vision_norm.bias"),
                                   m.meta_float("vision_norm_eps"))
            return out
