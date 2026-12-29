"""MeshInPainting's pass engine (models/mesh_wrappers/passes.py) on the real weights: the same tokens as
MeshInPaintingReference (CPU, fp32, the headset's algorithm), alone, in a group of different objects that join and
leave at different passes, in a group that joins from the kept starts (no prefill), in rows so short that most
objects outgrow them and go on in a long one, and taking turns in half the rows, paused and taken back all the time.

    python models/check_passes.py                         # the 12 objects of demo_room
    python models/check_passes.py --objects box_01 lamp_01 --rows 4
    python models/check_passes.py --rows 3 --long         # a small GPU with the long rows of a big one, and its sizes of a pass

Needs the on-device package with the scene's conditions (python models/export_ondevice.py --model meshinpainting
--scene demo_room). Exit code 1 if any object differs.
"""
from __future__ import annotations

import argparse
import gc
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "models"), str(ROOT)]
SHORT = 640  # positions per row of the last check: about 430 tokens


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scene", default="demo_room")
    ap.add_argument("--objects", nargs="*", default=None)
    ap.add_argument("--rows", type=int, default=8, help="rows of the engine (fewer if the GPU memory holds fewer)")
    ap.add_argument("--long", action="store_true", help="rows for the longest sequence also on a small GPU, whose rows are short")
    ap.add_argument("--device", default="auto")
    args = ap.parse_args(argv)

    import torch

    from mesh_wrappers import ondevice as od
    from mesh_wrappers.ondevice_meshinpainting import MeshInPaintingReference
    from mesh_wrappers.passes import CAPACITY, PassEngine
    from mesh_wrappers.turns import Turns

    pkg = od.PACKAGES / "meshinpainting"
    cond_file = pkg / f"cond_{args.scene}.safetensors"
    if not cond_file.exists():
        print(f"no {cond_file}: python models/export_ondevice.py --model meshinpainting --scene {args.scene}")
        return 1
    conds_file = od.SafetensorsFile(cond_file)
    objects = args.objects or conds_file.names()
    conds = {o: conds_file.tensor(o).float() for o in objects}
    device = ("cuda" if torch.cuda.is_available() else "cpu") if args.device == "auto" else args.device

    def forget():
        """The memory of what is no longer named: also of an engine, whose replaced method keeps it alive in a circle."""
        gc.collect()
        torch.cuda.empty_cache()

    positions = CAPACITY if args.long else None  # of a row; None = as the GPU allows
    engine = PassEngine(pkg, device, rows=args.rows, short=positions)
    limit = engine.max_new_tokens
    print(f"engine: {engine.describe()}, limit {limit} tokens", flush=True)
    ref = MeshInPaintingReference(pkg, parts=("decoder", "speculator"))
    want = {}
    for o in objects:
        t0 = time.perf_counter()
        want[o] = ref.sample_tokens(conds[o], seed=None, max_new_tokens=limit).tokens
        print(f"  reference {o}: {len(want[o])} tokens ({time.perf_counter() - t0:.0f} s, CPU)", flush=True)
    del ref

    alone = {}
    for o in objects:
        t0 = time.perf_counter()
        alone[o] = engine.generate([conds[o]], limit)[0]
        print(f"  alone {o}: {len(alone[o].tokens)} tokens, {alone[o].steps} passes "
              f"({time.perf_counter() - t0:.1f} s)", flush=True)
    made, one_pass = Counter(), engine._pass
    engine._pass = lambda b, c, *a: made.update([c]) or one_pass(b, c, *a)
    t0 = time.perf_counter()
    together = dict(zip(objects, engine.generate([conds[o] for o in objects], limit)))
    print(f"  together: {len(objects)} objects in {time.perf_counter() - t0:.1f} s, up to "
          f"{max(r.rows_max for r in together.values())} per pass; passes over " +
          ", ".join(f"{c} positions: {n}" for c, n in sorted(made.items())), flush=True)
    del engine._pass, one_pass

    t0 = time.perf_counter()
    for o in objects:
        engine.prepare(o, conds[o])
    t1 = time.perf_counter()
    known = dict(zip(objects, engine.generate([conds[o] for o in objects], limit, starts=objects)))
    print(f"  starts prepared in {t1 - t0:.1f} s; together from them: {time.perf_counter() - t1:.1f} s, joins of "
          f"{max(r.prefill_s for r in known.values()) * 1e3:.0f} ms at most", flush=True)

    rows, needed = engine.rows, -(-engine.longest // SHORT)  # as many short rows as make a long one, at least
    del engine  # its memory, for the other one
    forget()
    engine, outgrown = PassEngine(pkg, device, rows=max(rows, needed), short=SHORT), []
    set_aside = engine._set_aside
    engine._set_aside = lambda k: outgrown.append(engine._rows[k].key) or set_aside(k)
    t0 = time.perf_counter()
    short = dict(zip(objects, engine.generate([conds[o] for o in objects], limit)))
    print(f"  in {engine.rows} rows of {SHORT} positions: {time.perf_counter() - t0:.1f} s, {len(outgrown)} objects "
          f"went on in {engine.long_rows} long ones", flush=True)

    del engine, set_aside
    forget()
    engine = PassEngine(pkg, device, rows=max(2, rows // 2), short=positions, turns=Turns(still_s=0.0))
    for o in objects:
        engine.prepare(o, conds[o])
    t0 = time.perf_counter()
    turns = dict(zip(objects, engine.generate([conds[o] for o in objects], limit, starts=objects)))
    print(f"  taking turns in {engine.rows} rows: {time.perf_counter() - t0:.1f} s, {sum(r.pauses for r in turns.values())} pauses",
          flush=True)

    bad = 0
    for o in objects:
        same = [r[o].tokens == want[o] for r in (alone, together, known, short, turns)]
        bad += not all(same)
        print(f"{o}: " + ", ".join(f"{name} {'same' if ok else 'DIFFERENT'}" for name, ok in
                                   zip(("alone", "together", "from its kept start", "in short rows", "taking turns"), same)))
    print(f"{len(objects) - bad}/{len(objects)} objects with the reference's tokens, alone, together, from the kept "
          "starts, in short rows and taking turns")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
