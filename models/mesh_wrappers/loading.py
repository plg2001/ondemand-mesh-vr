"""Paths, upstream import isolation and memory-aware weight loading."""
from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import sys
from pathlib import Path
from typing import Iterator, Optional, Sequence

from . import progress

ROOT = Path(__file__).resolve().parents[2]
THIRD_PARTY = ROOT / "third_party"
CHECKPOINTS = ROOT / "checkpoints"

# Keep every downloaded weight under checkpoints/ (Hugging Face included) instead of ~/.cache/huggingface.
# Must run before huggingface_hub / transformers are imported, since they read these variables at import time.
# An explicit HF_HOME / HF_HUB_CACHE set by the user still wins.
if "HF_HOME" not in os.environ and "HF_HUB_CACHE" not in os.environ:
    os.environ["HF_HUB_CACHE"] = str(CHECKPOINTS / "huggingface")
# The same for torch.hub (MeshPad's RADIO encoder: checkpoints/torch/hub/checkpoints) instead of ~/.cache/torch.
os.environ.setdefault("TORCH_HOME", str(CHECKPOINTS / "torch"))

import torch  # noqa: E402
LOCK_FILE = ROOT / "models" / "upstream.lock.json"
SPECS_DIR = ROOT / "models" / "specs"
DATA_INPUTS = ROOT / "data" / "inputs"
DATA_OUTPUTS = ROOT / "data" / "outputs"


def read_lock() -> dict:
    return json.loads(LOCK_FILE.read_text(encoding="utf-8")) if LOCK_FILE.exists() else {}


@contextlib.contextmanager
def pushd(path: Path) -> Iterator[None]:
    prev = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(prev)


def put_upstream_on_path(repo_dir: Path, top_level_packages: tuple[str, ...] = ()) -> None:
    """Make ``repo_dir`` the first import location.

    Our ``models/`` folder is deliberately *not* a package, but if a namespace module called
    ``models`` was imported by accident it would shadow FastMesh's regular ``models`` package:
    drop such stale entries before importing upstream code.
    """
    repo = str(repo_dir)
    if repo in sys.path:  # moved to the front: MeshPad and MeshInPainting both have a top-level "meshpad" package
        sys.path.remove(repo)
    sys.path.insert(0, repo)
    for pkg in top_level_packages:
        mod = sys.modules.get(pkg)
        if mod is not None:
            origin = getattr(mod, "__file__", None) or ""
            if not origin.startswith(repo + os.sep):  # the whole folder: fms-extras is a prefix of fms-extras-upstream
                for name in [n for n in sys.modules if n == pkg or n.startswith(pkg + ".")]:
                    del sys.modules[name]


def bare_package(name: str, path: Path) -> None:
    """Register ``name`` as a package over ``path`` without running its __init__.py (fms's wants an installed ibm-fms
    package). MeshPad and MeshInPainting pin different foundation-model-stack commits: a package registered over
    another folder is dropped with its submodules first."""
    folder = str(path)
    current = sys.modules.get(name)
    if current is not None and list(getattr(current, "__path__", [])) == [folder]:
        return
    for mod in [n for n in sys.modules if n == name or n.startswith(name + ".")]:
        del sys.modules[mod]
    import types

    pkg = types.ModuleType(name)
    pkg.__path__ = [folder]
    sys.modules[name] = pkg


def sha256_file(path: Path, chunk: int = 1 << 22) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def resolve_dtype(precision: str) -> torch.dtype:
    return {"fp32": torch.float32, "fp16": torch.float16, "bf16": torch.bfloat16}[precision]


def stream_load_safetensors(model: torch.nn.Module, path: Path, device: str, dtype: Optional[torch.dtype],
                            strict: bool = True, aliases: Optional[dict] = None, parts: Sequence = ()) -> dict:
    """Load tensors one at a time into a model built under ``accelerate.init_empty_weights``.

    Peak host memory ~ final model size (instead of 2x with load_state_dict(load_file(...))).
    parts: the networks in the file (progress.Part), loaded and told one after the other.
    """
    from accelerate.utils import set_module_tensor_to_device
    from safetensors import safe_open

    expected = set(model.state_dict().keys())
    tied = _tied_groups(model)
    seen, unexpected = set(), []
    with safe_open(str(path), framework="pt", device="cpu") as f:
        known = []
        for key in f.keys():
            (known if key in expected else unexpected).append(key)
        for part, keys in progress.by_part(known, parts):
            progress.begin_weights(part, Path(path).name, [_stored(f.get_slice(k)) for k in keys], device, dtype)
            for i, key in enumerate(keys, 1):
                t = f.get_tensor(key)
                if dtype is not None and t.is_floating_point():
                    t = t.to(dtype)
                set_module_tensor_to_device(model, key, device, value=t, dtype=t.dtype)
                seen.add(key)
                del t
                progress.advance(i)
    seen |= _retie(model, tied, seen)
    aliases = dict(aliases or {})
    for k in expected - seen:  # HF tied OPT embeddings: only lm_head.weight is serialised
        if k.endswith("model.decoder.embed_tokens.weight"):
            aliases.setdefault(k, k[: -len("model.decoder.embed_tokens.weight")] + "lm_head.weight")
    for dst, src in aliases.items():  # tensors shared at save time and stored once
        if dst in expected and dst not in seen and src in seen:
            mod_name, _, attr = dst.rpartition(".")
            src_param = model.get_parameter(src)
            if tuple(model.get_submodule(mod_name)._parameters[attr].shape) == tuple(src_param.shape):
                setattr(model.get_submodule(mod_name), attr, src_param)
                seen.add(dst)
    missing = sorted(expected - seen)
    _materialise_leftovers(model, device, dtype)
    if strict and missing:
        raise RuntimeError(f"missing keys in checkpoint: {missing[:10]} (+{max(0, len(missing) - 10)})")
    return {"loaded": len(seen), "missing": missing, "unexpected": unexpected, "tied_groups": len(tied)}


_ITEM_BYTES = {"F64": 8, "I64": 8, "F32": 4, "I32": 4, "F16": 2, "BF16": 2, "I16": 2, "I8": 1, "U8": 1, "BOOL": 1}


def _stored(tensor_slice) -> tuple[int, int, str]:
    """(elements, bytes, dtype) of a tensor of a safetensors file, from its header: nothing is read."""
    n, dtype = math.prod(tensor_slice.get_shape()), tensor_slice.get_dtype()
    return n, n * _ITEM_BYTES.get(dtype, 4), dtype


def _tied_groups(model: torch.nn.Module) -> list[list[str]]:
    """Names of parameters that are the same object (e.g. embed_tokens <-> lm_head)."""
    groups: dict[int, list[str]] = {}
    for name, p in model.named_parameters(remove_duplicate=False):
        groups.setdefault(id(p), []).append(name)
    return [g for g in groups.values() if len(g) > 1]


def _retie(model: torch.nn.Module, groups: list[list[str]], loaded: set) -> set:
    """safetensors stores shared tensors once: point the other names at the loaded parameter."""
    fixed = set()
    for names in groups:
        src = next((n for n in names if n in loaded), None)
        if src is None:
            continue
        param = model.get_parameter(src)
        for n in names:
            if n != src:
                mod_name, _, attr = n.rpartition(".")
                setattr(model.get_submodule(mod_name) if mod_name else model, attr, param)
                fixed.add(n)
    return fixed


def load_state_dict_lowmem(model: torch.nn.Module, state_dict: dict, device: str,
                           dtype: Optional[torch.dtype], strict: bool = True, file: str = "weights",
                           parts: Sequence = ()) -> dict:
    """The same from a state dict (a memory-mapped torch file): its tensors are let go one by one. file, parts: for
    whoever follows the load (its name; the networks in it, progress.Part)."""
    from accelerate.utils import set_module_tensor_to_device

    expected = set(model.state_dict().keys())
    tied = _tied_groups(model)
    keys = list(state_dict.keys())
    for key in keys:
        if key not in expected:
            del state_dict[key]
    for part, names in progress.by_part(state_dict.keys(), parts):
        progress.begin_weights(part, file, [(state_dict[k].numel(), state_dict[k].numel() * state_dict[k].element_size(),
                                             state_dict[k].dtype) for k in names], device, dtype)
        for i, key in enumerate(names, 1):
            t = state_dict.pop(key)
            if dtype is not None and t.is_floating_point():
                t = t.to(dtype)
            set_module_tensor_to_device(model, key, device, value=t, dtype=t.dtype)
            del t
            progress.advance(i)
    loaded = (set(keys) & expected)
    loaded |= _retie(model, tied, loaded)
    missing = sorted(expected - loaded)
    _materialise_leftovers(model, device, dtype)
    if strict and missing:
        raise RuntimeError(f"missing keys: {missing[:10]}")
    return {"loaded": len(expected) - len(missing), "missing": missing}


def _materialise_leftovers(model: torch.nn.Module, device: str, dtype: Optional[torch.dtype]) -> None:
    """Move buffers kept on CPU by init_empty_weights to the target device/dtype."""
    for module in model.modules():
        for name, buf in list(module._buffers.items()):
            if buf is None or buf.device.type == "meta":
                continue
            new = buf.to(device)
            if dtype is not None and new.is_floating_point():
                new = new.to(dtype)
            module._buffers[name] = new
    leftovers = [n for n, p in model.named_parameters() if p.device.type == "meta"]
    if leftovers:
        raise RuntimeError(f"parameters not initialised from checkpoint: {leftovers[:10]}")


def count_parameters(module: torch.nn.Module) -> int:
    return int(sum(p.numel() for p in module.parameters()))


def free_memory_bytes(device: str) -> int:
    if device.startswith("cuda"):
        free, _ = torch.cuda.mem_get_info(torch.device(device))
        return int(free)
    import psutil

    return int(psutil.virtual_memory().available)


def hf_file(repo: str, filename: str, local_only: bool = False) -> Optional[str]:
    """Path of an HF Hub file at the revision pinned in upstream.lock.json (None if not cached)."""
    from huggingface_hub import hf_hub_download

    rev = read_lock().get("weights", {}).get(f"{repo}/{filename}", {}).get("revision")
    try:
        return hf_hub_download(repo, filename, revision=rev, local_files_only=local_only)
    except Exception:
        if local_only:
            return None
        raise


def radio_device(device: str, wanted: str = "auto") -> str:
    """Where the RADIO image encoder runs: ``wanted``, or (auto) with the decoder when the GPU has room for both, else on
    the CPU. RADIO + decoder need ~2.1 GB in fp16 plus the activations."""
    if wanted != "auto":
        return wanted
    if device.startswith("cuda"):
        import torch

        return device if torch.cuda.get_device_properties(torch.device(device)).total_memory >= 6 * 2**30 else "cpu"
    return device
