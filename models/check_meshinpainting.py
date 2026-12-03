"""Check the MeshInPainting wrapper against the author's own inference pipeline, on the scene's sketches.

    python models/check_meshinpainting.py                       # box and chair: original vs wrapper (CPU fp32), + GPU
    python models/check_meshinpainting.py --objects box_01 lamp_01 --no-gpu
    python models/check_meshinpainting.py --variant ss_ctrl        # the README's reference weights (no speculator)

Original = her code end to end: meshpad.utils.auto_load_model.load_add_model (MeshPadAdd(args), RADIO from torch.hub,
torch.load + load_state_dict, model.half()), then .float() and MeshPadAdd.generate() greedy as generate_meshes.py, on
the CPU in fp32 (her autocast("cuda") does nothing there). The only environment changes: torch.hub reads RADIO from the
pinned clone, torch.load maps the file instead of reading it (same values, less RAM), peft is a stub (LoRA unused).
Wrapper = MeshInPaintingWrapper on the CPU in fp32 (must give the same tokens) and on the GPU as the server runs it
(fp16 linear layers: a near tie may go the other way). Both get the same input: the object's sketch PNG, strokes red.
"""
from __future__ import annotations

import argparse
import gc
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "models"), str(ROOT)]

import numpy as np  # noqa: E402
import torch  # noqa: E402

from mesh_wrappers.meshinpainting import MeshInPaintingWrapper, original_loader  # noqa: E402
from mesh_wrappers.sketch import load_sketch, sketch_tensor  # noqa: E402

SCENE = ROOT / "data" / "scenes" / "demo_room"


def tokens_of(data: dict, model) -> np.ndarray:
    seq = data["gen_sequence"][0].cpu().numpy()
    return seq[seq != model.pad_id]


def run_original(sketches: dict, max_new_tokens: int, variant: str) -> dict:
    w = MeshInPaintingWrapper(variant=variant, device="cpu", precision="fp32")
    w._import_upstream()
    spec = None
    real_load = torch.load

    def mapped_load(f, *a, **k):  # same tensors, read from the mapped file instead of a 3 GB copy in RAM
        k.setdefault("mmap", True)
        return real_load(f, *a, **k)

    with original_loader(), w._radio_from_pinned_clone():
        from meshpad.utils.auto_load_model import load_add_model

        torch.load = mapped_load
        try:
            model = load_add_model(str(w.weights_dir / "addition.pth"))
            if w.uses_speculator:  # her validate_checkpoint.py for --joint_speculator runs
                from mesh_wrappers.meshinpainting import _alias_fms_extras

                _alias_fms_extras()
                from meshpad.utils.auto_load_model import load_speculator

                spec = load_speculator(str(w.weights_dir / "speculator.pth")).float().eval()
        finally:
            torch.load = real_load
    model = model.float().eval()  # generate_meshes.py: model.float().cuda(); here the CPU
    model.max_generation_length = model.cond_length + max_new_tokens
    out = {}
    for oid, strokes in sketches.items():
        cond = torch.tensor([[-1]])
        data = {"image": sketch_tensor(strokes, red=True), "conditional_sequence": cond,
                "conditional_id_sequence": cond.clone()}
        t = time.perf_counter()
        os.environ["MESHPAD_SPECULATOR"] = "1" if spec is not None else "0"
        with torch.no_grad(), torch.autocast("cuda", dtype=torch.bfloat16):
            tri = model.generate(data, speculator=spec)[0].float().numpy()
        out[oid] = (tokens_of(data, model), tri, time.perf_counter() - t)
    del model
    gc.collect()
    return out


def run_wrapper(sketches: dict, device: str, precision: str, max_new_tokens: int, variant: str) -> dict:
    w = MeshInPaintingWrapper(variant=variant, device=device, precision=precision)
    w.load()
    out = {}
    for oid, strokes in sketches.items():
        t = time.perf_counter()
        m = w.model
        full = w.max_new_tokens_full()
        m.max_generation_length = m.cond_length + min(full, max_new_tokens)
        cond = torch.tensor([[-1]], device=device)
        data = {"image": w.sketch_image(strokes).to(device), "conditional_sequence": cond,
                "conditional_id_sequence": cond.clone()}
        os.environ["MESHPAD_SPECULATOR"] = "1" if w.speculator is not None else "0"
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
    ap.add_argument("--max-new-tokens", type=int, default=3000)
    ap.add_argument("--no-gpu", action="store_true")
    ap.add_argument("--variant", default="spec_long", choices=["spec_long", "ss_ctrl"])
    args = ap.parse_args()
    sketches = {o: load_sketch(SCENE / f"{o}_sketch.png") for o in args.objects}
    torch.set_grad_enabled(False)

    print("original pipeline (her loader, CPU fp32)...", flush=True)
    ref = run_original(sketches, args.max_new_tokens, args.variant)
    print("wrapper, CPU fp32...", flush=True)
    cpu = run_wrapper(sketches, "cpu", "fp32", args.max_new_tokens, args.variant)
    ok = compare("wrapper CPU fp32", ref, cpu)
    if not args.no_gpu and torch.cuda.is_available():
        print("wrapper, GPU fp16 (as the server)...", flush=True)
        gpu = run_wrapper(sketches, "cuda", "fp16-full", args.max_new_tokens, args.variant)
        compare("wrapper GPU fp16", ref, gpu)
    print("CPU fp32: identical to the original" if ok else "CPU fp32: DIFFERENT from the original")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
