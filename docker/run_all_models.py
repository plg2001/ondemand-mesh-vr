"""Run every model of the project one after the other on this machine's GPU and keep the logs.

Meant for the lab's Ubuntu PC (RTX 3090) inside the image of docker/Dockerfile, but it is plain Python: from the
repository root, `python docker/run_all_models.py [--only STEP ...] [--skip STEP ...] [--dry-run]`.

A step that fails does not stop the others; the exit code is 1 when any step failed. Results go to
benchmarks/results/<--label>_<timestamp>/ (one folder per step, one log per step, steps.json at the end).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
# demo_room's twelve objects (data/scenes/demo_room.yaml: the inner six, then the outer ring): every model is run on
# these same objects, so the tables compare like with like
SCENE_OBJECTS = ["box", "kenney_chairRounded", "kenney_table", "kenney_bookcaseOpen", "kenney_lampSquareFloor",
                 "kenney_bench", "cylinder", "kenney_kitchenMicrowave", "kenney_trashcan", "kenney_computerScreen",
                 "kenney_laptop", "kenney_tableRound"]
CRITICAL = {"gpu"}  # a step whose failure stops the run
# only with --only: "points" repeats the point-cloud models with true and estimated normals (long); "mav2_true" and
# "mip_pc_true" run those two models on 8192 surface points with the true normals (instead of the sparse cloud with
# normals estimated by the server), to see whether their runaway generations (10083 tokens) come from the input
OPTIONAL = {"points", "mav2_true", "mip_pc_true", "export_mip", "export_meshpad", "paper_system", "paper_edge",
            "paper_steps", "paper_check", "paper_meshpad_batch", "headset_check", "headset_passes", "headsets", "headset_hours",
            "shared", "shared_four", "start", "shared_hours", "shared_four_hours", "start_hours",
            "help", "help_hours"}
# --only headsets: how many headsets this GPU serves. First that objects paused for others, kept in this GPU's memory, get the
# same meshes; the time of a pass with 1 to 64 objects (it reads the on-device package), simulated headsets against the real
# server (~6 minutes per number), then what the two give over thousands of visits (benchmarks/edge_model.py), the objects
# taking turns or in order
HEADSETS = ["export_mip", "headset_check", "headset_passes", "headsets", "headset_hours"]
# --only shared: two people in every room, whose meshes are made once for both (edge/sharing.py), then four in each of 60 rooms, which
# with one in each are held; then the server as it was before it was made to hold more headsets: 8 places, in order of arrival, a
# mesh for every request. What is measured first: the PC may be switched off. The passes are those timed on 29 December
SHARED = ["shared", "shared_four", "start", "shared_hours", "shared_four_hours", "start_hours"]
# --only help: headsets that finish by themselves, in the times of a Quest 2, the objects a full Edge has left half-way: the numbers
# that were too many on 29 December, at the same instants
HELP = ["help", "help_hours"]
# --paper: the measurements of the paper on this GPU (most important first: the PC may be switched off). The paper_* steps
# write to their own new folders (below); the others into the run's folder, next to system.json
PAPER = ["gpu", "export_meshpad", "export_mip", "paper_system", "paper_edge", "paper_steps", "paper_check",
         "paper_meshpad_batch", "mip", "meshpad", "mip_pc", "fastmesh", "mav2", "tables"]
PAPER_EDGE = "benchmarks/results/paper_edge_rtx3090"
PAPER_STEPS = "benchmarks/results/analisi_passaggi_rtx3090"
PAPER_MESHPAD = "benchmarks/results/meshpad_batch_rtx3090"


def steps(out: Path, seeds: list[str], budget: str) -> dict[str, list[str]]:
    """Step name -> command (argv); order = run order."""
    return {
        "gpu": [PY, "-c", "import sys, torch; ok = torch.cuda.is_available(); "
                          "print(torch.__version__, torch.cuda.get_device_name(0) if ok else 'NO GPU'); sys.exit(not ok)"],
        # repos at the pinned commits + weights (skips what is there); MeshInPainting's ss_ctrl (3.2 GB) is not used here
        "setup": [PY, "models/setup_models.py", "--meshinpainting-variants", "spec_long"],
        "data": [PY, "data/inputs/generate_pointclouds.py"],
        "scene": [PY, "data/scenes/build_scene.py"],
        "tests": [PY, "-m", "pytest", "-q", "tests"],
        # point-cloud models on demo_room's objects through the Edge server, as the headset sends them: one table per model
        # (rows = objects; encoder / prefill / decode / tokens / accuracy) comparable with the sketch models below
        **{name: [PY, "benchmarks/points_scene.py", "--model", model, "--device", "cuda",
                  "--time-budget-s", budget, "--out", str(out / name)]
           for name, model in (("mav2", "meshanything"), ("fastmesh", "fastmesh"), ("tmg", "treemeshgpt"))},
        # (the folders are named after the step: benchmarks/ubuntu_tables.py reads mav2, fastmesh, tmg, mip_pc, meshpad, mip)
        # optional (--only points): MeshAnything V2, FastMesh, TreeMeshGPT with true and estimated normals, with the
        # stage breakdown of benchmarks.run_benchmarks (the thesis table's command), on the same twelve objects
        "points": [PY, "-m", "benchmarks.run_benchmarks", "--modes", "real", "--device", "cuda",
                   "--points", "2048", "--quality", "--normals", "file", "estimate",
                   "--shapes", *SCENE_OBJECTS, "--out", str(out / "points")],
        # sketches of the same twelve objects: MeshPad (sampled, the demo's settings, one run per seed) and
        # MeshInPainting (spec_long only: with its speculator)
        "meshpad": [PY, "models/test_meshpad.py", "--model", "meshpad", "--shapes", *SCENE_OBJECTS, "--seeds", *seeds,
                    "--device", "cuda", "--encoder-device", "cuda", "--time-budget-s", budget,
                    "--out", str(out / "meshpad")],
        "mip": [PY, "models/test_meshpad.py", "--model", "meshinpainting", "--variant", "spec_long",
                "--shapes", *SCENE_OBJECTS, "--device", "cuda", "--encoder-device", "cuda",
                "--time-budget-s", budget, "--out", str(out / "mip")],
        # MeshInPainting from point clouds: through the Edge server, as the app would use it
        "mip_pc": [PY, "benchmarks/points_scene.py", "--model", "meshinpainting_pc", "--device", "cuda",
                   "--time-budget-s", budget, "--out", str(out / "mip_pc")],
        # (same folders as the normal steps, so run them with --only in their own run: the tables then read these)
        "mav2_true": [PY, "benchmarks/points_scene.py", "--model", "meshanything", "--true-points", "--device", "cuda",
                      "--time-budget-s", budget, "--out", str(out / "mav2")],
        "mip_pc_true": [PY, "benchmarks/points_scene.py", "--model", "meshinpainting_pc", "--true-points",
                        "--device", "cuda", "--time-budget-s", budget, "--out", str(out / "mip_pc")],
        # --paper: on-device packages with demo_room's sketches encoded (the decoder-only timings read them)
        "export_meshpad": [PY, "models/export_ondevice.py", "--scene", "demo_room"],
        "export_mip": [PY, "models/export_ondevice.py", "--model", "meshinpainting", "--scene", "demo_room"],
        # GPU, driver, torch, precision next to every result of the paper run
        "paper_system": [PY, "paper/scripts/system_info.py", str(out), PAPER_EDGE, PAPER_STEPS, PAPER_MESHPAD],
        # Table 3: the room on the Edge, before (no --batch) and rows 1, 2, 4, 8, 12, three arrival patterns, 5 or 2 runs
        # each; the meshes of the run are in <PAPER_EDGE>/_rows8/meshes (the .glb files, for the triangle-by-triangle check)
        "paper_edge": [PY, "paper/scripts/edge_runs.py", "--out", PAPER_EDGE, "before", "rows1", "rows2", "rows4", "rows8",
                       "rows12"],
        # Figure 2: one decoder pass with 1, 2, 4, 8, 12 objects, eager and CUDA graph; + the old server's ms per step
        "paper_steps": [PY, "paper/scripts/step_timing.py", "--out", PAPER_STEPS, "--before", f"{PAPER_EDGE}/before.json"],
        # the pass engine's tokens against the reference on the 12 objects (the whole output is kept, see COPY_LOG)
        "paper_check": [PY, "models/check_passes.py", "--rows", "8"],
        # MeshPad one object at a time and all twelve together (MeshInPainting's: the paper_edge rows and the "mip" step)
        "paper_meshpad_batch": [PY, "models/test_meshpad_batch.py", "--all-objects", "--groups", "1", "12",
                                "--out", PAPER_MESHPAD],
        # optional: HEADSETS
        "headset_check": [PY, "models/check_passes.py", "--rows", "8"],
        "headset_passes": [PY, "-m", "benchmarks.pass_times", "--rows", "64", "--out", str(out / "headset_passes")],
        # 32 objects in a pass serve more headsets than 64 (README 9.3h): below and above the 80 or so they should be
        "headsets": [PY, "-m", "benchmarks.headsets", "--headsets", "40", "60", "70", "80", "90", "100",
                     "--server-args", "--backend model --model meshinpainting --time-budget-s 300 --batch 32 --no-quality",
                     "--out", str(out / "headsets")],
        "headset_hours": [PY, "-m", "benchmarks.edge_model", str(out / "headsets"), "--room-s", "60", "120", "240", "--jobs", "4",
                          "--others", "100", "--passes", str(out / "headset_passes" / "passes.json")],
        # optional: SHARED. Computed: two by two it holds about 150 (one per room: 78), and 7 at the start
        "shared": [PY, "-m", "benchmarks.headsets", "--headsets", "120", "140", "160", "180", "--per-room", "2",
                   "--server-args", "--backend model --model meshinpainting --time-budget-s 300 --batch 32 --no-quality",
                   "--out", str(out / "shared")],
        "shared_four": [PY, "-m", "benchmarks.headsets", "--headsets", "240", "--per-room", "4",
                        "--server-args", "--backend model --model meshinpainting --time-budget-s 300 --batch 32 --no-quality",
                        "--out", str(out / "shared_four")],
        "start": [PY, "-m", "benchmarks.headsets", "--headsets", "5", "7", "10", "20", "--server-args",
                  "--backend model --model meshinpainting --time-budget-s 300 --batch 8 --no-turns --no-share --no-quality",
                  "--out", str(out / "start")],
        "shared_hours": [PY, "-m", "benchmarks.edge_model", str(out / "shared"), "--jobs", "4", "--others", "100"],
        "shared_four_hours": [PY, "-m", "benchmarks.edge_model", str(out / "shared_four"), "--jobs", "4", "--others", "100"],
        "start_hours": [PY, "-m", "benchmarks.edge_model", str(out / "start"), "--room-s", "60", "120", "240", "--jobs", "4",
                        "--others", "100"],
        # optional: HELP. Computed: mesh within 10 s for 90 / 86 / 70 / 42% of the objects, without help 86 / 72 / 24 / 17%
        "help": [PY, "-m", "benchmarks.headsets", "--headsets", "80", "90", "100", "110", "--help-from-headset",
                 "--server-args", "--backend model --model meshinpainting --time-budget-s 300 --batch 32 --no-quality",
                 "--out", str(out / "help")],
        "help_hours": [PY, "-m", "benchmarks.edge_model", str(out / "help"), "--jobs", "4", "--others", "100"],
        # the tables of everything above (tabelle.md + tabelle.xlsx), also when some steps failed
        "tables": [PY, "-m", "benchmarks.ubuntu_tables", str(out)],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", default=None, help="run just these steps")
    ap.add_argument("--skip", nargs="+", default=[], help="leave these steps out")
    ap.add_argument("--seeds", nargs="+", default=["0", "1", "2"], help="MeshPad's sampling seeds")
    ap.add_argument("--time-budget-s", default="180", help="cap on one generation, seconds")
    ap.add_argument("--label", default="ubuntu3090", help="results folder prefix")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--paper", action="store_true", help="the paper's measurements (use --label rtx3090_paper)")
    ap.add_argument("--dry-run", action="store_true", help="print the commands and stop")
    args = ap.parse_args()

    out = (args.out or ROOT / "benchmarks" / "results" / f"{args.label}_{datetime.now():%Y%m%d_%H%M%S}").resolve()
    plan = steps(out, args.seeds, args.time_budget_s)
    unknown = [s for s in (args.only or []) + args.skip if s not in plan]
    if unknown:
        ap.error(f"unknown step(s) {unknown}; available: {' '.join(plan)}")
    if args.only is not None:
        together = {"headsets": HEADSETS, "shared": SHARED, "help": HELP}
        args.only = [s for name in args.only for s in together.get(name, [name])]
    if args.paper:
        chosen = [s for s in PAPER if s not in args.skip]
    else:
        chosen = [s for s in plan if (s in args.only if args.only is not None else s not in OPTIONAL) and s not in args.skip]

    for name in chosen:
        print(f"[{name}] {' '.join(plan[name])}")
    if args.dry_run:
        print(f"\nresults would go to {out}")
        return 0

    out.mkdir(parents=True, exist_ok=True)
    report = []
    for name in chosen:
        log = out / f"{name}.log"
        print(f"\n=== {name}  (log: {log})", flush=True)
        t0 = time.time()
        with open(log, "w", encoding="utf-8") as f:
            f.write(" ".join(plan[name]) + "\n\n")
            f.flush()
            code = subprocess.run(plan[name], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT).returncode
        if name == "paper_check":  # the complete output next to the other numbers of figure 2
            dest = ROOT / PAPER_STEPS
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "check_passes.log").write_text(log.read_text(encoding="utf-8"), encoding="utf-8")
        seconds = round(time.time() - t0, 1)
        print(f"    {'ok' if code == 0 else 'FAILED (exit %d)' % code} in {seconds} s", flush=True)
        report.append({"step": name, "exit_code": code, "seconds": seconds, "log": log.name})
        (out / "steps.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        if code and name in CRITICAL:
            print(f"    {name} is needed by every other step: stopping (see {log})")
            break

    failed = [r["step"] for r in report if r["exit_code"]]
    print("\n" + ("all steps ok" if not failed else f"failed: {', '.join(failed)}") + f"\nresults in {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
