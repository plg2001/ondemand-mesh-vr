"""The lab PC's runs (docker/run_all_models.py): the steps of a command, listed without starting any."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _planned(*options) -> dict[str, str]:
    said = subprocess.run([sys.executable, "docker/run_all_models.py", "--dry-run", *options], cwd=ROOT, check=True,
                          capture_output=True, text=True, encoding="utf-8").stdout
    return dict(line[1:].split("] ", 1) for line in said.splitlines() if line.startswith("["))


def test_how_many_headsets_this_gpu_serves_is_one_command():
    """The package the timing reads, the meshes of the objects that take turns, the time of a pass, the simulated headsets, then
    the hours computed from both."""
    plan = _planned("--only", "headsets", "--out", "somewhere")
    assert list(plan) == ["export_mip", "headset_check", "headset_passes", "headsets", "headset_hours"]
    assert "check_passes.py" in plan["headset_check"]
    assert "--batches 1 2 4 8 16 32 64" in plan["headset_passes"] and "--batch 64" in plan["headsets"]
    measured = plan["headset_passes"].split("--out ")[1].split()[0]
    assert measured in plan["headset_hours"] and plan["headsets"].split("--out ")[1] in plan["headset_hours"]


def test_the_long_measures_run_only_when_asked_for():
    assert not {"headsets", "headset_check", "headset_passes", "headset_hours", "points"} & set(_planned())
    assert list(_planned("--only", "gpu", "tests")) == ["gpu", "tests"]
