"""Check the MeshInPainting point-cloud wrapper (`meshinpainting_pc`) against the author's own inference pipeline.

    python models/check_meshinpainting_pc.py                     # box and chair: original vs wrapper (CPU fp32), + GPU
    python models/check_meshinpainting_pc.py --objects box_01 --no-gpu

Original = her code end to end: meshpad.utils.auto_load_model.load_add_model (MeshPadAdd(args), her load_point_encoder
filled from external_weights/point_encoder_ma2.pth, load_state_dict, model.half()), her load_speculator, then .float()
and MeshPadAdd.generate() greedy with MESHPAD_SPECULATOR=1, as her README, on the CPU in fp32. The point encoder file is
extracted here from the public MeshAnything V2 checkpoint, as her README says (it needs that checkpoint:
setup_models.py --models meshanything); its tensors are compared with the ones inside addition.pth. The only environment
changes: her submodule folder is our pinned MeshAnythingV2 clone, torch.load maps the files, peft is a stub.
Wrapper = MeshInPaintingPCWrapper on the CPU in fp32 (must give the same tokens) and on the GPU as the server runs it.
Both get the same input: 8192 points + normals sampled by her point_cloud_from_mesh from the object's source mesh.
"""
from __future__ import annotations

import argparse
import gc
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "models"), str(ROOT)]

import numpy as np  # noqa: E402
import torch  # noqa: E402
import trimesh  # noqa: E402

from mesh_wrappers.loading import hf_file  # noqa: E402
from mesh_wrappers.meshinpainting import _alias_fms_extras, original_loader  # noqa: E402
from mesh_wrappers.meshinpainting_pc import MAV2, MeshInPaintingPCWrapper  # noqa: E402

SCENE = ROOT / "data" / "scenes" / "demo_room"


def reference_cloud(object_id: str, seed: int = 0) -> np.ndarray:
    """8192 x 6 as her training input, from the object's dense reference cloud (points + true normals)."""
    ref = np.load(SCENE / f"{object_id}_ref.npy").astype(np.float64)
    pick = np.random.default_rng(seed).choice(len(ref), 8192, replace=False)
    xyz, normals = ref[pick, :3], ref[pick, 3:6]
    xyz = xyz - (xyz.min(0) + xyz.max(0)) / 2
    xyz = xyz / (np.abs(xyz).max() + 1e-9) * 0.9995
    return np.concatenate([xyz, normals], axis=1).astype(np.float32)


def extract_point_encoder(folder: Path, wrapper) -> tuple[Path, int, int]:
    """point_encoder.* of the public MeshAnything V2 checkpoint -> her external_weights file. Also counts how many
    tensors of addition.pth's point encoder differ from it."""
    from safetensors import safe_open

    ckpt = hf_file("Yiwen-ntu/meshanythingv2", "model.safetensors", local_only=True)
    if ckpt is None:
        raise SystemExit("MeshAnything V2 weights needed: python models/setup_models.py --models meshanything")
    with safe_open(ckpt, framework="pt") as f:
        public = {k: f.get_tensor(k) for k in f.keys() if k.startswith("point_encoder.")}
    theirs = torch.load(wrapper.weights_dir / "addition.pth", map_location="cpu", mmap=True, weights_only=True)
    inside = [k for k in theirs if k.startswith("point_encoder.")]
    different = sum(1 for k in inside if k not in public or not torch.equal(theirs[k].float(), public[k].float()))
    path = folder / "point_encoder_ma2.pth"
    torch.save(public, path)
    return path, len(inside), different


def tokens_of(data: dict, model) -> np.ndarray:
    seq = data["gen_sequence"][0].cpu().numpy()
    return seq[seq != model.pad_id]


def data_for(cloud: np.ndarray, device: str) -> dict:
    cond = torch.tensor([[-1]], device=device)
    return {"point_cloud": torch.from_numpy(cloud)[None].to(device), "image": torch.zeros(1, 1, device=device),
            "conditional_sequence": cond, "conditional_id_sequence": cond.clone()}


def run_original(clouds: dict, max_new_tokens: int) -> dict:
    w = MeshInPaintingPCWrapper(device="cpu", precision="fp32")
    w._import_upstream()
    _alias_fms_extras()
    real_load = torch.load

    def mapped_load(f, *a, **k):
        k.setdefault("mmap", True)
        return real_load(f, *a, **k)

    with tempfile.TemporaryDirectory() as tmp, original_loader():
        path, inside, different = extract_point_encoder(Path(tmp), w)
        print(f"  point encoder inside addition.pth: {inside} tensors, {different} differ from the public MeshAnything V2")
        from meshpad.models import point_encoder
        from meshpad.utils.auto_load_model import load_add_model, load_speculator

        point_encoder.VENDOR_DIR, point_encoder.DEFAULT_WEIGHTS = MAV2, path
        torch.load = mapped_load
        try:
            model = load_add_model(str(w.weights_dir / "addition.pth"))
            spec = load_speculator(str(w.weights_dir / "speculator.pth")).cpu().float().eval()
        finally:
            torch.load = real_load
    model = model.cpu().float().eval()  # her load_model puts the encoder on the GPU when there is one
    model.max_generation_length = model.cond_length + max_new_tokens
    out = {}
    os.environ["MESHPAD_SPECULATOR"] = "1"
    for oid, cloud in clouds.items():
        data = data_for(cloud, "cpu")
        t = time.perf_counter()
        with torch.no_grad(), torch.autocast("cuda", dtype=torch.bfloat16, enabled=False):
            tri = model.generate(data, speculator=spec)[0].float().numpy()
        out[oid] = (tokens_of(data, model), tri, time.perf_counter() - t)
    del model
    gc.collect()
    return out


def run_wrapper(clouds: dict, device: str, precision: str, max_new_tokens: int) -> dict:
    w = MeshInPaintingPCWrapper(device=device, precision=precision)
    info = w.load()
    print(f"  loaded {info['loaded']} tensors, missing {len(info['missing'])}, unexpected {len(info['unexpected'])}")
    out = {}
    os.environ["MESHPAD_SPECULATOR"] = "1"
    for oid, cloud in clouds.items():
        m = w.model
        m.max_generation_length = m.cond_length + min(w.max_new_tokens_full(), max_new_tokens)
        data = data_for(cloud, device)
        t = time.perf_counter()
        with torch.no_grad(), w.autocast():
            tri = m.generate(data, **w.generate_kwargs(False))[0].float().cpu().numpy()
        out[oid] = (tokens_of(data, m), tri, time.perf_counter() - t)
    del w
    gc.collect()
    if device.startswith("cuda"):
        torch.cuda.empty_cache()
    return out


def valid(tri: np.ndarray) -> np.ndarray:
    return tri[np.all(np.isfinite(tri.reshape(-1, 9)), axis=1)]


def compare(name: str, ref: dict, other: dict) -> bool:
    ok_all = True
    for oid, (t_ref, tri_ref, s_ref) in ref.items():
        t_o, tri_o, s_o = other[oid]
        n = min(len(t_ref), len(t_o))
        first = next((i for i in range(n) if t_ref[i] != t_o[i]), None)
        same = first is None and len(t_ref) == len(t_o)
        a, b = valid(tri_ref), valid(tri_o)
        same_mesh = a.shape == b.shape and np.array_equal(a, b)
        ok_all &= same and same_mesh
        print(f"  {name:22s} {oid:12s} tokens {len(t_o):5d} vs {len(t_ref):5d}  "
              f"{'SAME tokens' if same else f'first different token at {first}'}  triangles {len(b)} vs {len(a)} "
              f"{'same' if same_mesh else 'DIFFERENT'}  ({s_o:.1f} s vs {s_ref:.1f} s)")
    return ok_all


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--objects", nargs="+", default=["box_01", "chair_01"])
    ap.add_argument("--max-new-tokens", type=int, default=2000)
    ap.add_argument("--no-gpu", action="store_true")
    args = ap.parse_args()
    clouds = {o: reference_cloud(o) for o in args.objects}
    torch.set_grad_enabled(False)

    print("original pipeline (her loader, CPU fp32)...", flush=True)
    ref = run_original(clouds, args.max_new_tokens)
    print("wrapper, CPU fp32...", flush=True)
    cpu = run_wrapper(clouds, "cpu", "fp32", args.max_new_tokens)
    ok = compare("wrapper CPU fp32", ref, cpu)
    if not args.no_gpu and torch.cuda.is_available():
        print("wrapper, GPU fp16 (as the server)...", flush=True)
        gpu = run_wrapper(clouds, "cuda", "fp16-full", args.max_new_tokens)
        compare("wrapper GPU fp16", ref, gpu)
    print("CPU fp32: identical to the original" if ok else "CPU fp32: DIFFERENT from the original")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
