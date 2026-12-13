"""Experiment 2: anatomy of one decoder step (T = 3 new tokens) on this PC's GPU (GT 1030).

eager vs CUDA graph, unfused vs fused projections, fp32 vs fp16 weights, batch 1..8. Wall time per step and GPU time
(CUDA events around the work)."""
import gc
import json
import sys
from pathlib import Path
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import torch  # noqa: E402

from fastdec import FastMIP, Graphed, load_conds  # noqa: E402

conds = load_conds()
results = []


def bench(label, m, graph, n=40, fill=600):
    fn, inp = m.make_step(3)
    for r in range(m.B):
        m.prefill(conds["chair_01"], row=r)
    inp["ids"].fill_(60)
    inp["faces"].copy_(torch.tensor([4, 5, 6], device=m.dev).expand(m.B, 3))
    inp["pos"].copy_(torch.arange(fill, fill + 3, device=m.dev).expand(m.B, 3))
    call = Graphed(fn) if graph else fn
    with torch.no_grad():
        for _ in range(5):
            call()
        torch.cuda.synchronize()
        e0, e1 = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
        t0 = time.perf_counter()
        e0.record()
        for _ in range(n):
            out = call()
            out[1].tolist()  # host sync per step, as generation does
        e1.record()
        torch.cuda.synchronize()
        wall = (time.perf_counter() - t0) / n * 1000
        gpu = e0.elapsed_time(e1) / n
        # GPU-only time: replay without the per-step sync
        t0 = time.perf_counter()
        e0.record()
        for _ in range(n):
            call()
        e1.record()
        torch.cuda.synchronize()
        nosync = (time.perf_counter() - t0) / n * 1000
    r = {"label": label, "batch": m.B, "wall_ms": round(wall, 2), "events_ms": round(gpu, 2),
         "no_sync_ms": round(nosync, 2), "per_object_ms": round(wall / m.B, 2)}
    print(json.dumps(r), flush=True)
    results.append(r)


def free():
    gc.collect()
    torch.cuda.empty_cache()



import sys as _s
if "--fp32batch" in _s.argv:
    for B in (1, 2, 4, 6, 8):
        m = FastMIP(dtype=torch.float32, capacity=1024, batch=B, fuse=True)
        bench(f"graph fp32 fused C1024 B{B}", m, graph=True)
        del m
        free()
    json.dump(results, open(str(Path(__file__).resolve().parent) + r"\exp2b.json", "w"), indent=1)
    raise SystemExit
for fuse in (False, True):
    m = FastMIP(dtype=torch.float32, capacity=2048, fuse=fuse)
    bench(f"eager fp32 {'fused' if fuse else 'unfused'}", m, graph=False)
    bench(f"graph fp32 {'fused' if fuse else 'unfused'}", m, graph=True)
    del m
    free()
m = FastMIP(dtype=torch.float16, capacity=2048, fuse=True)
bench("eager fp16 fused", m, graph=False)
bench("graph fp16 fused", m, graph=True)
del m
free()
for B in (1, 2, 4, 8):
    m = FastMIP(dtype=torch.float16, capacity=1024, batch=B, fuse=True)
    bench(f"graph fp16 fused C1024 B{B}", m, graph=True)
    del m
    free()
json.dump(results, open(str(Path(__file__).resolve().parent) + r"\exp2.json", "w"),
          indent=1)
