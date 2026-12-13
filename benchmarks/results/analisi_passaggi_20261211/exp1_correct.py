"""Experiment 1: the spike's fast decoder (static cache, CUDA graph) gives the reference's tokens (box, lamp)."""
import sys
from pathlib import Path
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import torch  # noqa: E402

from fastdec import PKG, FastMIP, Graphed, generate, load_conds  # noqa: E402
from mesh_wrappers.ondevice_meshinpainting import MeshInPaintingReference  # noqa: E402

conds = load_conds()
objs = sys.argv[1:] or ["box_01", "lamp_01"]

ref = MeshInPaintingReference(PKG, parts=("decoder", "speculator"))
ref_tokens = {}
for o in objs:
    t0 = time.perf_counter()
    g = ref.sample_tokens(conds[o], seed=None, max_new_tokens=1800)
    ref_tokens[o] = g.tokens
    print(f"reference CPU fp32 {o}: {len(g.tokens)} tokens, {g.steps} steps, {time.perf_counter() - t0:.1f} s",
          flush=True)
del ref

m = FastMIP(dtype=torch.float32, capacity=2048)
fns = {}
for T in (1, 3, 4):
    fn, inp = m.make_step(T)
    fns[T] = (Graphed(fn), inp)
fns = {T: (lambda g=g: g(), inp) for T, (g, inp) in fns.items()}
for o in objs:
    r = generate(m, conds[o], fns, max_new=1800)
    same = r["tokens"] == ref_tokens[o]
    print(f"fast graph fp32 {o}: {len(r['tokens'])} tokens, {r['steps']} steps, {r['seconds']:.2f} s "
          f"(prefill {r['prefill_s']:.2f} s, {1000 * (r['seconds'] - r['prefill_s']) / max(r['steps'], 1):.1f} ms/step)"
          f" same tokens as reference: {same}", flush=True)
    if not same:
        a, b = r["tokens"], ref_tokens[o]
        i = next((i for i, (u, v) in enumerate(zip(a, b)) if u != v), min(len(a), len(b)))
        print("   first difference at", i, a[max(0, i - 3): i + 3], b[max(0, i - 3): i + 3])
