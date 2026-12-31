"""The lab PC's runs: the steps of a command (docker/run_all_models.py), listed without starting any, and docker/run.sh with a
stand-in for Docker."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")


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
    assert "benchmarks.pass_times" in plan["headset_passes"] and "--rows 64" in plan["headset_passes"]
    assert "--batch 32" in plan["headsets"]  # what serves the most headsets there (README 9.3h); 64 are still timed
    measured = plan["headset_passes"].split("--out ")[1].split()[0]
    assert measured in plan["headset_hours"] and plan["headsets"].split("--out ")[1] in plan["headset_hours"]
    assert "--others 100" in plan["headset_hours"]  # five minutes are a matter of chance: of how much


def test_people_in_the_same_rooms_and_the_start_are_one_command():
    """Two by two through the same rooms, whose meshes are made once, then four by four in the 60 rooms that one by one are
    known to be held; then the Edge as it was before it was made to hold more: 8 places, in order of arrival, a mesh for every
    request. The passes were timed already."""
    plan = _planned("--only", "shared", "--out", "somewhere")
    assert list(plan) == ["shared", "shared_four", "start", "shared_hours", "shared_four_hours", "start_hours"]
    assert "--headsets 120 " in plan["shared"] and "--per-room 2" in plan["shared"]
    assert "--headsets 240 --per-room 4" in plan["shared_four"]
    for name in ("shared", "shared_four"):
        assert "--batch 32" in plan[name] and "--no-share" not in plan[name] and "--no-turns" not in plan[name]
    assert "--batch 8 --no-turns --no-share" in plan["start"] and "--per-room" not in plan["start"]
    for name in ("shared", "shared_four", "start"):
        assert plan[f"{name}_hours"].split()[3] == plan[name].split("--out ")[1] and "--others 100" in plan[f"{name}_hours"]


def test_headsets_that_help_are_one_command():
    """The numbers of headsets of 29 December that were too many, or nearly, with the same walks and the same server."""
    plan = _planned("--only", "help", "--out", "somewhere")
    assert list(plan) == ["help", "help_hours"]
    without = _planned("--only", "headsets", "--out", "somewhere")["headsets"]
    options = lambda step: step.split("--server-args ")[1].split(" --out")[0]  # noqa: E731
    assert "--help-from-headset" in plan["help"] and options(plan["help"]) == options(without)
    assert plan["help_hours"].split()[3] == plan["help"].split("--out ")[1] and "--others 100" in plan["help_hours"]


def test_the_long_measures_run_only_when_asked_for():
    assert not {"help", "help_hours", "headsets", "headset_check", "headset_passes", "headset_hours", "shared", "shared_four", "shared_hours",
                "shared_four_hours", "start", "start_hours", "points"} & set(_planned())
    assert list(_planned("--only", "gpu", "tests")) == ["gpu", "tests"]


@pytest.mark.skipif(BASH is None or "system32" in BASH.lower() or shutil.which("git") is None, reason="needs a POSIX bash and git")
def test_a_run_does_not_measure_old_code_in_silence(tmp_path):
    """Results made there and then put on GitHub under the same name: git pull refuses to write over them. The run stops at once and
    says why, instead of an hour spent on the old code."""
    def git(cwd, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false", *args], cwd=cwd, check=True,
                       capture_output=True, stdin=subprocess.DEVNULL)

    github, there, programs = tmp_path / "github", tmp_path / "there", tmp_path / "bin"
    (github / "docker").mkdir(parents=True)
    programs.mkdir()
    shutil.copy(ROOT / "docker" / "run.sh", github / "docker" / "run.sh")
    git(github, "init", "-q")
    git(github, "add", ".")
    git(github, "commit", "-q", "-m", "first")
    git(tmp_path, "clone", "-q", "-c", "core.autocrlf=false", str(github), str(there))
    for made in (github, there):  # the same file, put on GitHub from the other PC
        (made / "results.txt").write_text("40 headsets\n", encoding="utf-8", newline="\n")
    git(github, "add", ".")
    git(github, "commit", "-q", "-m", "the results, and new code")
    (programs / "docker").write_text('#!/usr/bin/env bash\necho "$1" >> "$CALLS"\n', encoding="utf-8", newline="\n")
    (programs / "docker").chmod(0o755)

    def run(**options):
        calls = tmp_path / "calls.txt"
        calls.unlink(missing_ok=True)
        env = {**os.environ, "PATH": f"{programs}{os.pathsep}{os.environ['PATH']}", "CALLS": calls.as_posix(), "TMUX": "yes",
               "OMVR_SKIP_SPACE_CHECK": "1", **options}
        done = subprocess.run([BASH, "docker/run.sh", "--only", "headsets"], cwd=there, env=env, capture_output=True, text=True,
                              encoding="utf-8", stdin=subprocess.DEVNULL)
        return done, [c for c in calls.read_text("utf-8").split() if c != "info"]

    done, calls = run()
    assert done.returncode != 0 and calls == [] and "old code" in done.stderr and "results.txt" in done.stderr, done.stderr
    done, calls = run(OMVR_SKIP_PULL="1")  # without a network, or on purpose
    assert done.returncode == 0 and calls == ["build", "run"], done.stderr
    (there / "results.txt").unlink()
    done, calls = run()
    assert done.returncode == 0 and calls == ["build", "run"] and (there / "results.txt").exists(), done.stderr
