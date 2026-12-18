"""Write system.json (GPU, driver, torch, precision, commit) into the folders of a measurement run.

    python paper/scripts/system_info.py DIR [DIR ...] [--precision TEXT]

Each measurement of the RTX 3090 runs keeps the configuration it was made with next to its results."""
from __future__ import annotations

import datetime as dt
import json
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _run(*cmd: str) -> str | None:
    try:
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def info(precision: str) -> dict:
    import torch

    gpu = {}
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        gpu = {"name": p.name, "memory_gb": round(p.total_memory / 2**30, 1), "capability": f"{p.major}.{p.minor}"}
    return {"date": dt.datetime.now().isoformat(timespec="seconds"), "gpu": gpu,
            "driver": _run("nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"),
            "torch": torch.__version__, "cuda": torch.version.cuda, "python": platform.python_version(),
            "platform": platform.platform(), "precision": precision, "git_commit": _run("git", "rev-parse", "HEAD")}


def main(argv: list[str]) -> int:
    precision = "fp32 (pass engine) / fp16 (server without --batch, MeshPad)"
    if "--precision" in argv:
        i = argv.index("--precision")
        precision = argv[i + 1]
        del argv[i:i + 2]
    data = info(precision)
    for d in argv:
        Path(d).mkdir(parents=True, exist_ok=True)
        (Path(d) / "system.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"system.json -> {d}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
