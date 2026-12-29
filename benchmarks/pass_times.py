"""How long a pass of the decoder takes in the server's engine, for every size it can have.

    python -m benchmarks.pass_times --out benchmarks/results/passaggi_gt1030_20261229
    python -m benchmarks.pass_times --out DIR --rows 64
    python -m benchmarks.pass_times --out DIR --rows 4 --long     # a small GPU with the long rows of a big one

A size is objects x positions of the cache (PassEngine.batch_buckets, capacity_buckets): a pass covers the cache as far as
the longest sequence in it, for all its objects, so one long sequence makes it longer for everybody. benchmarks/edge_model.py
computes the server's queue from these times. It needs MeshInPainting's on-device package. (paper/scripts/step_timing.py times the
prototype of the same pass over 1024 positions, for the paper's figure.)

Output: <out>/passes.json, never overwritten.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "models")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

PACKAGE = ROOT / "checkpoints" / "ondevice" / "meshinpainting"


def time_pass(engine, objects: int, positions: int, n: int) -> float:
    """Milliseconds (median of n) of a pass as PassEngine.step launches it: the ids copied in, the choices read back. What it computes
    on does not matter, as long as it takes."""
    from mesh_wrappers.passes import SLOTS

    ids = np.full((objects, SLOTS), 60, dtype=np.int64)
    faces = np.tile(np.array([4, 5, 6], dtype=np.int64), (objects, 1))
    at = np.tile(np.arange(400, 400 + SLOTS, dtype=np.int64), (objects, 1))
    last = np.full(objects, SLOTS - 1, dtype=np.int64)
    times = []
    for _ in range(n + 5):  # the first ones warm up
        t = time.perf_counter()
        engine._pass(objects, positions, ids, faces, at, last, objects)
        times.append(1e3 * (time.perf_counter() - t))
    return statistics.median(times[5:])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--rows", type=int, default=8, help="objects in a pass, at most (default 8)")
    ap.add_argument("--long", action="store_true", help="rows for the longest sequence also on a small GPU, whose rows are short")
    ap.add_argument("--n", type=int, default=40, help="passes timed for every size (default 40)")
    ap.add_argument("--folder", type=Path, default=PACKAGE, help="the on-device package")
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args(argv)
    if (args.out / "passes.json").exists():
        ap.error(f"{args.out / 'passes.json'} exists: use a new folder")

    import torch
    from mesh_wrappers.passes import CAPACITY, PassEngine

    engine = PassEngine(args.folder, device=args.device, rows=args.rows, short=CAPACITY if args.long else None)
    gpu = torch.cuda.get_device_name() if args.device.startswith("cuda") else args.device
    found = []
    for objects in engine.batch_buckets:
        for positions in engine.capacity_buckets:
            found.append({"objects": objects, "positions": positions, "ms": round(time_pass(engine, objects, positions, args.n), 2)})
        print(f"{gpu}, {objects:2d} objects: " + ", ".join(f"{t['ms']:.1f} ms over {t['positions']} positions" for t in found
                                                           if t["objects"] == objects), flush=True)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "passes.json").write_text(json.dumps({"gpu": gpu, "engine": engine.describe(), "n": args.n, "passes": found}, indent=1), "utf-8")
    print(f"-> {args.out / 'passes.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
