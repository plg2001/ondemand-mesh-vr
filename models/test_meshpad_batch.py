"""Several MeshPad meshes at once on the edge: the objects of the scene one after the other, in groups, all together.

    python models/test_meshpad_batch.py                          # GPU fp16 (as the server), groups of 1, 2, 3, 6
    python models/test_meshpad_batch.py --groups 1 6 --device cpu --dtype fp32

Uses the on-device package (models/export_ondevice.py --scene demo_room: the scene's sketches already encoded, so only
the decoder is timed) and models/mesh_wrappers/meshpad_batch.py. Every object has its own seed, so in a group it gets
the same sampling it gets alone; the tokens can still differ slightly on the GPU (fp16 sums in another order with
another batch size): the report counts how many are identical. For each group size: total time for the six objects,
passes, time per pass, when each object is ready (what the user would wait for) and the accuracy of the meshes.
Results in benchmarks/results/meshpad_batch_<timestamp>/ (summary.md, results.json).
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "models"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import numpy as np  # noqa: E402

from mesh_wrappers import ondevice  # noqa: E402
from mesh_wrappers.meshpad_batch import BatchedMeshPad, BatchStats  # noqa: E402

OBJECTS = ["box_01", "lamp_01", "table_01", "bench_01", "chair_01", "bookcase_01"]  # the scene's order on the server


def quality(o, oid: str):
    from mesh_wrappers.mesh_io import canonical, quality_metrics, triangles_to_mesh

    ref = ROOT / "data" / "scenes" / "demo_room" / f"{oid}_ref.npy"
    if o.triangles is None or not ref.exists():
        return None
    mesh = canonical(triangles_to_mesh(o.triangles))
    return quality_metrics(mesh, np.load(ref)[:, :3])["fscore@0.01"] if len(mesh.faces) else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--groups", type=int, nargs="+", default=[1, 2, 3, 6], help="objects per batch (default 1 2 3 6)")
    ap.add_argument("--device", default="cuda", help="cuda (default) or cpu")
    ap.add_argument("--dtype", default="fp16", choices=["fp16", "fp32"])
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--max-new-tokens", type=int, default=2000)
    ap.add_argument("--all-objects", action="store_true", help="every object of demo_room's package (the twelve), not the six")
    ap.add_argument("--out", type=Path, default=None, help="results folder (default benchmarks/results/meshpad_batch_<time>)")
    args = ap.parse_args(argv)

    if args.out is not None and (args.out / "results.json").exists():
        print(f"{args.out / 'results.json'} exists: use a new folder")
        return 1

    import torch

    if args.device.startswith("cuda") and not torch.cuda.is_available():
        print("no CUDA GPU: use --device cpu")
        return 1
    folder = ondevice.PACKAGES / "meshpad"
    manifest = ondevice.read_manifest(folder)
    cond_file = (manifest.get("conditions") or {}).get("demo_room")
    if cond_file is None:
        print("no encoded sketches: python models/export_ondevice.py --scene demo_room")
        return 1
    conds_f = ondevice.SafetensorsFile(folder / cond_file["name"])
    global OBJECTS
    if args.all_objects:
        OBJECTS = list(conds_f.names())
    conds = {oid: conds_f.tensor(oid).float() for oid in OBJECTS}
    gen = BatchedMeshPad(folder, device=args.device, dtype=args.dtype)
    gpu = torch.cuda.get_device_name(args.device) if args.device.startswith("cuda") else "cpu"
    print(f"MeshPad decoder on {gpu} ({args.dtype}), {len(OBJECTS)} objects, seed {args.seed} each")
    gen.generate([conds["box_01"]], [args.seed], max_new_tokens=24)  # warm-up (kernels, allocator)

    runs, reference = [], None
    for size in args.groups:
        if args.device.startswith("cuda"):
            torch.cuda.reset_peak_memory_stats(args.device)
        t0 = time.perf_counter()
        outs, ready, passes, pass_ms, full_ms = {}, {}, 0, [], []
        for start in range(0, len(OBJECTS), size):
            group = OBJECTS[start:start + size]
            stats = BatchStats()
            offset = time.perf_counter() - t0
            res = gen.generate([conds[o] for o in group], [args.seed] * len(group), args.max_new_tokens, stats=stats)
            for k, oid in enumerate(group):
                outs[oid] = res[k]
                ready[oid] = offset + stats.finished_s[k]
            passes += stats.passes
            pass_ms += stats.pass_ms
            full_ms += [ms for ms, b in zip(stats.pass_ms, stats.batch_sizes) if b == len(group)]
        total = time.perf_counter() - t0
        peak = torch.cuda.max_memory_allocated(args.device) / 2**20 if args.device.startswith("cuda") else None
        if reference is None:
            reference = {o: outs[o].tokens for o in OBJECTS}
        same = sum(outs[o].tokens == reference[o] for o in OBJECTS)
        run = {"group": size, "total_s": total, "passes": passes, "pass_ms_median": statistics.median(pass_ms),
               "full_batch_pass_ms_median": statistics.median(full_ms) if full_ms else None,
               "peak_mb": peak, "same_tokens_as_first": same,
               "objects": {o: {"tokens": len(outs[o].tokens), "steps": outs[o].steps, "ready_s": ready[o],
                               "triangles": 0 if outs[o].triangles is None else len(outs[o].triangles),
                               "detokenize_error": outs[o].detokenize_error, "fscore": quality(outs[o], o)}
                           for o in OBJECTS}}
        runs.append(run)
        print(f"groups of {size}: {total:.1f} s for all, {passes} passes, {run['pass_ms_median']:.0f} ms/pass "
              f"(full batch {run['full_batch_pass_ms_median'] or 0:.0f}), ready at "
              + ", ".join(f"{o} {ready[o]:.1f}" for o in OBJECTS)
              + (f", peak {peak:.0f} MB" if peak else "") + f", tokens as the first run: {same}/{len(OBJECTS)}")

    out = args.out or ROOT / "benchmarks" / "results" / f"meshpad_batch_{time.strftime('%Y%m%d_%H%M%S')}"
    out.mkdir(parents=True, exist_ok=True)  # may hold system.json already (docker/run_all_models.py --paper)
    info = {"device": gpu, "dtype": args.dtype, "seed": args.seed, "max_new_tokens": args.max_new_tokens,
            "objects": OBJECTS, "runs": runs}
    (out / "results.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    seq = runs[0]
    lines = [f"# MeshPad, più oggetti insieme sull'Edge ({gpu}, {args.dtype})", "",
             f"I sei oggetti della scena (schizzi già codificati: si misura solo il decoder), seme {args.seed} per tutti, "
             f"a gruppi di {', '.join(str(r['group']) for r in runs)}: ogni gruppo avanza in un solo passaggio del "
             "decoder per passo, i gruppi uno dopo l'altro. «Pronto» = secondi dall'inizio a quando l'oggetto ha l'ultimo "
             "token (quello che l'utente aspetta, con tutti gli oggetti in vista insieme).", "",
             "| Per gruppo | Tempo totale [s] | Passaggi | Passaggio [ms] (mediana) | A gruppo pieno [ms] | "
             "Picco memoria [MB] | Token uguali al primo run |", "|---|---|---|---|---|---|---|"]
    for r in runs:
        lines.append(f"| {r['group']} | {r['total_s']:.1f} | {r['passes']} | {r['pass_ms_median']:.0f} | "
                     f"{r['full_batch_pass_ms_median'] or 0:.0f} | {r['peak_mb'] or 0:.0f} | "
                     f"{r['same_tokens_as_first']}/{len(OBJECTS)} |")
    lines += ["", "| Oggetto | Token | " + " | ".join(f"Pronto, gruppi di {r['group']} [s]" for r in runs) +
              " | F-score |", "|---|---|" + "---|" * len(runs) + "---|"]
    for o in OBJECTS:
        fs = seq["objects"][o]["fscore"]
        lines.append(f"| {o} | {seq['objects'][o]['tokens']} | " +
                     " | ".join(f"{r['objects'][o]['ready_s']:.1f}" for r in runs) + f" | {fs:.2f} |"
                     if fs is not None else
                     f"| {o} | {seq['objects'][o]['tokens']} | " +
                     " | ".join(f"{r['objects'][o]['ready_s']:.1f}" for r in runs) + " | – |")
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"written {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
