r"""The pictures of Figure 1: the real app (Unity editor, batch mode) connected to the real Edge server.

    .venv\Scripts\python.exe paper\scripts\app_frames.py      # about 4 min; Unity closed, nothing else on the GPU

Starts the server with the pass engine, waits until the sketches are prepared, and runs StreamingSelfTest's scene (README
9.3b: the app in Play mode, every object in view, each mesh compared with the server's). PaperFrames.cs, copied into the
Unity project only for the run, takes the pictures. Output in benchmarks/results/paper_app_20261214/: the pictures, the
instants at which they were taken (times.txt), and each object's times (objects.csv). fig_app.py cuts the figure's frames."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
from benchmarks.passes_scene import start_server, wait_sketches  # noqa: E402
from edge_runs import others, stop  # noqa: E402

OUT = ROOT / "benchmarks" / "results" / "paper_app_20261214"
PROJECT = ROOT / "unity" / "OnDemandMeshVR"
SETTINGS = PROJECT / "Assets" / "XR" / "Settings" / "OpenXRPackageSettings.asset"  # the editor sometimes rewrites it by itself
UNITY = Path(r"C:\Program Files\Unity\Hub\Editor\6000.3.26f1\Editor\Unity.exe")
PORT = 8013


def main() -> int:
    if others():
        raise SystemExit(f"close this first: {others()[0]}")
    os.chdir(ROOT)
    script, settings = PROJECT / "Assets" / "Editor" / "PaperFrames.cs", SETTINGS.read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        server = start_server("--backend model --model meshinpainting --batch 8".split(), PORT, "demo_room", tmp)
        try:
            wait_sketches(f"http://127.0.0.1:{PORT}")
            shutil.copy(Path(__file__).with_name("PaperFrames.cs"), script)
            code = subprocess.run([str(UNITY), "-batchmode", "-projectPath", str(PROJECT), "-executeMethod",
                                   "StreamingSelfTest.RunSceneFromCommandLine", "-streamServer", f"http://127.0.0.1:{PORT}",
                                   "-streamExpect", "growing", "-streamOutput", str(tmp / "app"), "-paperFrames", str(tmp / "frames"),
                                   "-logFile", str(tmp / "unity.log")], timeout=1200).returncode
        finally:
            stop(server)
            for f in (script, script.with_name(script.name + ".meta")):
                f.unlink(missing_ok=True)
            SETTINGS.write_bytes(settings)
        if code:
            lines = [x for x in (tmp / "unity.log").read_text("utf-8", errors="replace").splitlines() if "FAILED" in x or "error CS" in x]
            print("\n".join(lines[:10]) or f"Unity ended with code {code}")
            return code
        OUT.mkdir(parents=True, exist_ok=True)
        for raw in (tmp / "frames").glob("*.rgb"):  # Unity's textures start from the bottom row
            Image.frombytes("RGB", (1920, 1080), raw.read_bytes()).transpose(Image.FLIP_TOP_BOTTOM).save(OUT / f"vista_{raw.stem}.png")
        shutil.copy(tmp / "frames" / "times.txt", OUT)
        shutil.copy(tmp / "app" / "objects.csv", OUT)
    print((OUT / "times.txt").read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
