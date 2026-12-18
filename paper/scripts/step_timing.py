"""Figure 2 of the paper on another GPU: the cost of one decoder pass with 1, 2, 4, 8 and 12 objects.

    python paper/scripts/step_timing.py --out benchmarks/results/analisi_passaggi_rtx3090 [--before paper_edge_rtx3090/before.json]

Same measurement as benchmarks/results/analisi_passaggi_20261211/exp2_timing.py (``--fp32batch``: fp32, fused projections,
cache of 1024 positions, a step of 3 tokens, host sync per step as generation does), run both one operation at a time
("eager") and replayed from a CUDA graph. Writes <out>/exp2b.json, a list of {label, batch, wall_ms, events_ms,
no_sync_ms, per_object_ms} like the original (median over ``--n`` steps), and, with --before (the ``before`` run of
paper/scripts/edge_runs.py: the server without --batch), <out>/before_step.json with the median of decode_ms /
decode_steps over its objects. Refuses to write into a folder that already has an exp2b.json."""
from __future__ import annotations

import argparse
import gc
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "benchmarks" / "results" / "analisi_passaggi_20261211"))  # fastdec.py (read only)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--batches", type=int, nargs="+", default=[1, 2, 4, 8, 12])
    ap.add_argument("--n", type=int, default=60, help="steps timed per point")
    ap.add_argument("--before", type=Path, default=None)
    a = ap.parse_args()
    if (a.out / "exp2b.json").exists():
        print(f"{a.out / 'exp2b.json'} exists: use a new folder")
        return 1
    a.out.mkdir(parents=True, exist_ok=True)

    import torch
    from fastdec import FastMIP, Graphed, load_conds

    conds = load_conds()
    results = []

    def bench(label, m, graph):
        fn, inp = m.make_step(3)
        for r in range(m.B):
            m.prefill(conds["chair_01"], row=r)
        inp["ids"].fill_(60)
        inp["faces"].copy_(torch.tensor([4, 5, 6], device=m.dev).expand(m.B, 3))
        inp["pos"].copy_(torch.arange(600, 603, device=m.dev).expand(m.B, 3))
        call = Graphed(fn) if graph else fn
        walls, events = [], []
        with torch.no_grad():
            for _ in range(8):
                call()
            torch.cuda.synchronize()
            for _ in range(a.n):
                e0, e1 = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
                t0 = time.perf_counter()
                e0.record()
                out = call()
                out[1].tolist()  # host sync per step
                e1.record()
                torch.cuda.synchronize()
                walls.append((time.perf_counter() - t0) * 1000)
                events.append(e0.elapsed_time(e1))
            t0 = time.perf_counter()
            for _ in range(a.n):
                call()
            torch.cuda.synchronize()
            nosync = (time.perf_counter() - t0) / a.n * 1000
        wall = statistics.median(walls)
        r = {"label": label, "batch": m.B, "wall_ms": round(wall, 2), "events_ms": round(statistics.median(events), 2),
             "no_sync_ms": round(nosync, 2), "per_object_ms": round(wall / m.B, 2)}
        print(json.dumps(r), flush=True)
        results.append(r)

    for B in a.batches:
        m = FastMIP(dtype=torch.float32, capacity=1024, batch=B, fuse=True)
        bench(f"eager fp32 fused C1024 B{B}", m, graph=False)
        bench(f"graph fp32 fused C1024 B{B}", m, graph=True)
        del m
        gc.collect()
        torch.cuda.empty_cache()
    (a.out / "exp2b.json").write_text(json.dumps(results, indent=1), encoding="utf-8")

    if a.before and a.before.is_file():
        runs = json.loads(a.before.read_text("utf-8"))["runs"]
        per = [r["decode_ms"] / r["decode_steps"] for run in runs for r in run["rows"]
               if r.get("decode_ms") and r.get("decode_steps")]
        (a.out / "before_step.json").write_text(json.dumps(
            {"source": str(a.before), "objects": len(per), "median_ms_per_step": statistics.median(per)}, indent=1), encoding="utf-8")
        print(f"before: {statistics.median(per):.1f} ms per step over {len(per)} objects")
    return 0


if __name__ == "__main__":
    sys.exit(main())
