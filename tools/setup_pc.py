"""Prepare a PC for ondemand-mesh-vr in one command, on Windows, Linux or macOS. Safe to run again: the steps
already done are skipped, so on a PC that is ready it only checks and runs the tests.

    python tools/setup_pc.py                     # everything: environment, PyTorch for this GPU, models, data, tests
    python tools/setup_pc.py --checkpoints-from /media/usb/checkpoints   # weights copied from a disk, not downloaded
    python tools/setup_pc.py --dry-run           # only print what would be done
    python tools/setup_pc.py --export-checkpoints E:/checkpoints         # on a ready PC: weights for an external disk
Windows: EdgeControl.exe, page Strumenti > Prepara questo PC (or py tools\\setup_pc.py). Linux / macOS: python3
tools/setup_pc.py (same options). Any Python 3 can start it: it only uses the standard library, and builds the project's own environment
(.venv) with Python 3.11.

Steps
 1. Python 3.11 in .venv (open3d 0.18, used by TreeMeshGPT's code, has no wheels for Python 3.12+): made with `uv`
    if it is installed (uv downloads Python 3.11 by itself), else with `py -3.11` (Windows) or `python3.11`.
 2. PyTorch 2.7.1 built for this machine, then requirements.txt: CUDA 12.8 for NVIDIA RTX 50 (compute capability
    12.x), CUDA 11.8 for the other NVIDIA GPUs (Pascal such as the GT 1030 up to Ada and Hopper, driver >= 520), CPU
    build without an NVIDIA GPU; --cuda forces one.
 3. The three models' code at the pinned commits (third_party/) and their weights (~11 GB in checkpoints/) at the
    revisions recorded in models/upstream.lock.json: models/setup_models.py downloads them. With --checkpoints-from
    they are copied from that folder (a copy made with --export-checkpoints, or a plain copy of checkpoints/) and
    setup_models.py only checks them against the lock, without downloading.
 4. adb, to talk to the headset: when tools/quest/quest.py finds none (Unity's, an Android SDK's, Meta Quest
    Developer Hub's, tools/platform-tools), Google's official platform-tools package (~7 MB, Android SDK license) is
    downloaded and unpacked into tools/platform-tools (git-ignored), where quest.py and EdgeControl look last.
    --no-adb skips it.
 5. Network and firewall (Windows): this PC's address on the local network, networks set as public (Windows then
    blocks the headset), a firewall rule for Python on private networks (needs an administrator; otherwise accept
    Windows' question when the server starts). Over the USB cable none of this matters.
 6. Test point clouds (data/inputs) and the demo scene with the reference clouds the server needs to measure
    accuracy (data/scenes/demo_room, rebuilt when an object of the Unity scene has no reference).
 7. The tests (no GPU or weights needed).

Fallbacks (10 Dec 2026, after a fresh Windows without git): only step 1 stops the setup. In the others a failure is a
"[warning]" with what to do, and the next steps still run: pip is tried again, then without its cache, then one package
at a time; PyTorch from PyPI when download.pytorch.org is unreachable; without git the copied third_party folders are
used as they are; offline the weights already here are used; a .venv copied from another PC is moved aside and made
again. At the end every problem is listed again (exit code 1).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
TORCH = ["torch==2.7.1", "torchvision==0.22.1"]
TORCH_INDEX = "https://download.pytorch.org/whl/{}"
LOCK = ROOT / "models" / "upstream.lock.json"
PLATFORM_TOOLS = ROOT / "tools" / "platform-tools"  # quest.adb_candidates' last place (EdgeControl's Adb.Find too)
PLATFORM_TOOLS_URL = "https://dl.google.com/android/repository/platform-tools-latest-{}.zip"


# ----------------------------------------------------------------------------- pure helpers (tested)
def venv_python(root: Path = ROOT, platform: str = sys.platform) -> Path:
    return root / ".venv" / ("Scripts/python.exe" if platform == "win32" else "bin/python")


def parse_nvidia_smi(text: str) -> Optional[tuple[str, Optional[float], str]]:
    """(name, compute capability, driver) of the first GPU from
    `nvidia-smi --query-gpu=name,compute_cap,driver_version --format=csv,noheader`, None if there is none."""
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 3 and parts[0]:
            try:
                cc = float(parts[1])
            except ValueError:  # old drivers do not know compute_cap
                cc = None
            return parts[0], cc, parts[2]
    return None


def torch_variant(gpu: Optional[tuple], platform: str = sys.platform, forced: str = "auto") -> Optional[str]:
    """PyTorch build for this machine: 'cu128', 'cu118', 'cpu', or None for PyPI's default (macOS)."""
    if forced != "auto":
        return forced
    if platform == "darwin":
        return None
    if gpu is None:
        return "cpu"
    cc = gpu[1]
    return "cu128" if cc is not None and cc >= 12.0 else "cu118"


def weight_files(weights: dict, checkpoints: Path) -> list[tuple[str, Path, Optional[int]]]:
    """(name, path inside a checkpoints folder, expected bytes) of every weight file in the lock: Hugging Face files
    at their pinned revision (cache layout models--org--name/snapshots/<revision>/<file>, the one the wrappers load),
    TreeMeshGPT's file at its path."""
    out = []
    for key, entry in weights.items():
        if entry.get("path"):  # Google Drive (TreeMeshGPT): path relative to the repository
            rel = Path(entry["path"])
            rel = rel.relative_to("checkpoints") if rel.parts[:1] == ("checkpoints",) else rel
            out.append((key, checkpoints / rel, entry.get("bytes")))
        elif entry.get("revision"):
            org, name, fname = key.split("/", 2)
            out.append((key, checkpoints / "huggingface" / f"models--{org}--{name}" / "snapshots" / entry["revision"] /
                        fname, entry.get("bytes")))
    return out


def lock_weights() -> dict:
    return json.loads(LOCK.read_text(encoding="utf-8")).get("weights", {}) if LOCK.exists() else {}


def copy_weights(src_root: Path, dst_root: Path, dry_run: bool) -> tuple[int, int, list[str]]:
    """Copies the lock's weight files from one checkpoints folder to another, as plain files (links followed, so
    nothing is stored twice); files already there with the right size are skipped. (copied, skipped, missing)."""
    copied = skipped = 0
    missing = []
    for name, src, size in weight_files(lock_weights(), src_root):
        dst = dst_root / src.relative_to(src_root)
        if not src.exists():
            missing.append(name)
            continue
        if dst.exists() and dst.stat().st_size == src.stat().st_size:
            skipped += 1
            continue
        copied += 1
        print(f"  {'would copy' if dry_run else 'copying'} {name} ({src.stat().st_size / 2**30:.2f} GB)", flush=True)
        if not dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)  # follows the cache's symbolic links
    return copied, skipped, missing


def platform_tools_url(platform: str = sys.platform) -> str:
    """Google's package of adb for 'win32', 'linux' or 'darwin'."""
    return PLATFORM_TOOLS_URL.format({"win32": "windows", "darwin": "darwin"}.get(platform, "linux"))


def unpack_platform_tools(archive: Path, dest: Path = PLATFORM_TOOLS) -> Path:
    """Unpacks Google's platform-tools zip (one top folder, platform-tools/) into dest; returns adb's path.
    Unpacked next to dest first and then moved, so a broken download never leaves half a folder behind."""
    exe = "adb.exe" if os.name == "nt" else "adb"
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp, zipfile.ZipFile(archive) as z:
        z.extractall(tmp)  # zipfile drops absolute paths and '..' parts
        top = Path(tmp) / "platform-tools"
        if not (top / exe).exists():
            raise ValueError(f"{archive.name}: no platform-tools/{exe} inside")
        if dest.exists():
            shutil.rmtree(dest)
        shutil.move(str(top), str(dest))
    adb = dest / exe
    if os.name != "nt":
        adb.chmod(0o755)
    return adb


# ----------------------------------------------------------------------------- running things
class StepFailed(Exception):
    """A command of a step failed: the step is marked failed and the setup goes on with the next one."""


# what went wrong, and what to do about it: printed again at the end (EdgeControl shows the step's lamp red)
PROBLEMS: list[tuple[str, str]] = []


def problem(what: str, fix: str) -> None:
    print(f"  [warning] {what}\n            -> {fix}", flush=True)
    PROBLEMS.append((what, fix))


# not faults: what may still be asked or done later, said again at the end
NOTES: list[str] = []


def note(text: str) -> None:
    print(f"  note: {text}", flush=True)
    NOTES.append(text)


class Runner:
    def __init__(self, dry_run: bool):
        self.dry_run = dry_run

    def run(self, cmd: list, check: bool = True, retries: int = 0, **kw) -> int:
        """Runs a command in the project folder; a failure is tried again `retries` times (network hiccups), then
        raises StepFailed (check) or returns the exit code."""
        print("  $ " + " ".join(str(c) for c in cmd), flush=True)
        if self.dry_run:
            return 0
        rc = 0
        for attempt in range(retries + 1):
            try:
                rc = subprocess.call([str(c) for c in cmd], cwd=ROOT, **kw)
            except OSError as e:  # the program itself is missing
                rc = 127
                print(f"  cannot run {cmd[0]}: {e}", flush=True)
            if rc == 0:
                return 0
            if attempt < retries:
                print(f"  failed (exit {rc}), trying again ({attempt + 2}/{retries + 1})", flush=True)
        if check:
            raise StepFailed(f"exit {rc}: " + " ".join(str(c) for c in cmd))
        return rc


def output(cmd: list) -> str:
    try:
        return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def python311() -> Optional[list]:
    """A command that runs Python 3.11 (not uv: handled apart), or None."""
    candidates = []
    if sys.platform == "win32" and shutil.which("py"):
        candidates.append(["py", "-3.11"])
    candidates += [[c] for c in ("python3.11",) if shutil.which(c)]
    candidates.append([sys.executable])
    for cmd in candidates:
        if output(cmd + ["-c", "import sys; print(sys.version_info[:2] == (3, 11))"]) == "True":
            return cmd
    return None


# ----------------------------------------------------------------------------- steps
STEPS = 7


def header(n: int, title: str) -> None:
    print(f"\n[{n}/{STEPS}] {title}", flush=True)


def step_venv(r: Runner) -> Path:
    py = venv_python()
    header(1, "Python 3.11 environment (.venv)")
    if py.exists() and output([py, "-c", "import sys; print(sys.version_info[:2] == (3, 11))"]) == "True":
        print(f"  already there: {py}")
        return py
    if py.exists() or (ROOT / ".venv").exists():
        # a .venv copied from another PC, or left half-made: its python points to a Python this PC does not have
        broken = ROOT / f".venv_broken_{int(time.time())}"
        print(f"  {ROOT / '.venv'} does not work here (copied from another PC?): moved aside to {broken.name}")
        if not r.dry_run:
            shutil.move(str(ROOT / ".venv"), str(broken))
    made = False
    if shutil.which("uv"):
        made = r.run(["uv", "venv", "--python", "3.11", "--seed", ROOT / ".venv"], check=False) == 0  # --seed: with pip
    if not made:
        base = python311()
        if base is None:
            sys.exit("[setup] failed: Python 3.11 not found. Install it (or uv, which downloads it by itself), then "
                     "run this again:\n"
                     "  Windows: https://www.python.org/downloads/release/python-3119/ (tick 'Add python.exe to PATH'),\n"
                     "           or in a terminal: winget install -e --id Python.Python.3.11\n"
                     "  Ubuntu:  sudo add-apt-repository ppa:deadsnakes/ppa && sudo apt install python3.11 "
                     "python3.11-venv\n  any OS:  https://docs.astral.sh/uv/")
        if r.run(base + ["-m", "venv", ROOT / ".venv"], check=False) != 0:
            sys.exit(f"[setup] failed: could not make {ROOT / '.venv'} with {' '.join(base)} (a full disk, or a "
                     f"Python without venv: on Ubuntu sudo apt install python3.11-venv)")
    if not r.dry_run and output([py, "-m", "pip", "--version"]) == "":  # some Pythons make a venv without pip
        r.run([py, "-m", "ensurepip", "--upgrade"], check=False)
    return py


def requirement_lines(path: Path) -> tuple[list[str], list[str]]:
    """(pip options such as --extra-index-url, one requirement per entry) of a requirements file."""
    options, reqs = [], []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split(" #", 1)[0].strip()
        if not line or line.startswith("#"):
            continue
        (options if line.startswith("-") else reqs).append(line)
    return [o for opt in options for o in opt.split(None, 1)], reqs


def pip_install(r: Runner, py: Path, args: list) -> bool:
    """pip install, tried again once and then without pip's cache (a broken download in the cache fails every time)."""
    base = [py, "-m", "pip", "install", "--disable-pip-version-check"]
    if r.run(base + args, check=False, retries=1) == 0:
        return True
    return r.run(base + ["--no-cache-dir"] + args, check=False) == 0


def step_packages(r: Runner, py: Path, forced_cuda: str) -> None:
    header(2, "PyTorch and the other packages")
    gpu = parse_nvidia_smi(output(["nvidia-smi", "--query-gpu=name,compute_cap,driver_version",
                                   "--format=csv,noheader"])) if shutil.which("nvidia-smi") else None
    variant = torch_variant(gpu, forced=forced_cuda)
    print(f"  GPU: {gpu[0] + f' (compute capability {gpu[1]}, driver {gpu[2]})' if gpu else 'no NVIDIA GPU'}"
          f" -> PyTorch build: {variant or 'PyPI default'}")
    installed = output([py, "-c", "import torch; print(torch.__version__)"]) if py.exists() else ""
    wanted_suffix = f"+{variant}" if variant else ""
    if installed.startswith("2.7.1") and (not wanted_suffix or installed.endswith(wanted_suffix)):
        print(f"  torch {installed} already installed")
    else:
        r.run([py, "-m", "pip", "install", "--upgrade", "pip"], check=False, retries=1)
        index = ["--index-url", TORCH_INDEX.format(variant)] if variant else []
        if not pip_install(r, py, [*TORCH, *index]):
            if variant and variant != "cpu" and pip_install(r, py, TORCH):
                problem(f"PyTorch for {variant} could not be downloaded from download.pytorch.org: installed PyPI's "
                        "build instead (on Windows it runs on the CPU only)",
                        "check the internet connection or the proxy, then run this again for the GPU build")
            elif not r.dry_run:
                problem("PyTorch is not installed (download failed)",
                        "check the internet connection (a university network may need its proxy), then run this again")
    options, reqs = requirement_lines(ROOT / "requirements.txt")
    if pip_install(r, py, ["-r", ROOT / "requirements.txt"]):
        return
    # all together failed: one at a time, so that one broken package does not leave out all the others
    print("  installing the packages one at a time, to find the ones that fail", flush=True)
    failed = [req for req in reqs if not pip_install(r, py, [*options, req])]
    if failed:
        problem(f"packages not installed: {', '.join(failed)}",
                "look at pip's message above (network, proxy, a disk full); the server and EdgeControl may still work "
                "if they are not among its needs (fastapi, uvicorn, torch, transformers, trimesh)")


def step_models(r: Runner, py: Path, checkpoints_from: Optional[Path], skip_weights: bool) -> None:
    header(3, "Models: code at the pinned commits and weights")
    if checkpoints_from:
        if not checkpoints_from.is_dir():
            problem(f"--checkpoints-from: {checkpoints_from} is not a folder", "choose the checkpoints folder of the copy")
        else:
            print(f"  weights from {checkpoints_from}")
            try:
                copied, skipped, missing = copy_weights(checkpoints_from, ROOT / "checkpoints", r.dry_run)
                print(f"  {copied} copied, {skipped} already there" +
                      (f"; not in that folder (will be downloaded): {', '.join(missing)}" if missing else ""))
            except OSError as e:  # a full disk, a disk unplugged halfway
                problem(f"weights not copied: {e}", "free some space on this disk, check the external disk, run again")
    # with the weights in place this downloads nothing: it checks them against the lock (sha256), a few minutes. Without
    # git it uses the third_party folders as they are; offline it uses the weights already here.
    if r.run([py, ROOT / "models" / "setup_models.py", *(["--skip-weights"] if skip_weights else [])], check=False):
        problem("the models' code or weights are not all ready (see the lines above)",
                "the models whose files are here still work; for the others: copy third_party/ and checkpoints/ from "
                "a complete copy of the project (Strumenti, «Pesi da»), or connect to the internet and run again")


def step_adb(r: Runner, py: Path, skip: bool) -> None:
    header(4, "adb (to install the app on the headset and talk to it)")
    if skip:
        print("  skipped (--no-adb)")
        return
    # the same search as the headset tools use, so what is found here is what they will run
    found = output([py, "-c", "import sys; sys.path.insert(0, r'" + str(ROOT / "tools" / "quest") + "'); "
                    "import quest; print(quest.find_adb() or '')"]) if py.exists() else ""
    if found:
        print(f"  already there: {found}")
        return
    url = platform_tools_url()
    print(f"  not found: downloading Google's platform-tools (Android SDK license)\n  {url}\n  -> {PLATFORM_TOOLS}")
    if r.dry_run:
        return
    for attempt in range(2):
        try:
            with tempfile.TemporaryDirectory() as tmp:
                archive = Path(tmp) / "platform-tools.zip"
                urllib.request.urlretrieve(url, archive)
                adb = unpack_platform_tools(archive)
            print(f"  adb ready: {adb}")
            return
        except (OSError, ValueError, zipfile.BadZipFile) as e:  # no network, proxy, broken file: the rest still works
            err = e
    problem(f"adb not downloaded ({err})",
            f"download {url} and unpack it into {PLATFORM_TOOLS.parent}, or copy tools/platform-tools from a complete "
            f"copy of the project; Unity's Android module or Meta Quest Developer Hub also bring adb")


def scene_ids() -> list[str]:
    """The ids of the objects in the Unity scene (the ones the server needs a reference cloud for)."""
    path = ROOT / "unity" / "OnDemandMeshVR" / "Assets" / "StreamingAssets" / "Scenes" / "demo_room" / "scene.json"
    try:
        return [o["id"] for o in json.loads(path.read_text(encoding="utf-8")).get("objects", [])]
    except (OSError, ValueError, KeyError):
        return []


def scene_is_old(scene: Path, ids: list[str]) -> list[str]:
    """The objects of the Unity scene that the server's copy (data/scenes/demo_room) lacks: no reference cloud, or not
    in its scene.json (a folder copied from a disk prepared before the scene grew)."""
    try:
        listed = {o["id"] for o in json.loads((scene / "scene.json").read_text(encoding="utf-8")).get("objects", [])}
    except (OSError, ValueError, KeyError):
        listed = set()
    return [i for i in ids if i not in listed or not (scene / f"{i}_ref.npy").exists()]


def step_network(r: Runner, py: Path) -> None:
    """What lets a headset on the Wi-Fi reach the Edge server: an address on the local network, a private network
    profile (Windows blocks incoming connections on public ones), a firewall rule for Python. Only warnings: over the
    USB cable none of this matters."""
    header(5, "Network and firewall (the headset reaching the Edge server over Wi-Fi)")
    cable = "or connect the headset with the USB cable (EdgeControl: «Collegamento: Cavo USB»), which needs no network"
    code = ("import sys; sys.path.insert(0, r'" + str(ROOT) + "'); from edge.netinfo import lan_ipv4_addresses as a; "
            "print(' '.join(a()))")
    addresses = output([py, "-c", code]) if py.exists() else ""
    print(f"  addresses on the network: {addresses or 'none'}")
    if not addresses and not r.dry_run:
        problem("this PC has no address on a local network: the headset cannot reach it over Wi-Fi",
                "connect the PC to the same Wi-Fi as the headset, " + cable)
    if sys.platform != "win32":
        print("  firewall: not checked (Windows only)")
        return
    profiles = output(["powershell", "-NoProfile", "-Command",
                       "Get-NetConnectionProfile | ForEach-Object { $_.Name + '|' + $_.NetworkCategory }"])
    for line in profiles.splitlines():
        name, _, category = line.rpartition("|")
        print(f"  network {name}: {category}")
        if category.strip() == "Public":
            problem(f"the network «{name}» is set as public: Windows blocks the headset's connections to this PC",
                    "Settings > Network and Internet > the network > «Private network», " + cable)
    # a rule for the interpreter that really listens: a venv's python.exe starts the base Python's
    programs = {str(py)}
    base = output([py, "-c", "import sys; print(getattr(sys, '_base_executable', sys.executable))"]) if py.exists() else ""
    if base:
        programs.add(base)
    if r.dry_run:
        print(f"  would allow incoming connections to {', '.join(sorted(programs))} (private networks)")
        return
    name = "ondemand-mesh-vr edge server"
    if subprocess.call(["netsh", "advfirewall", "firewall", "show", "rule", f"name={name}"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
        print("  firewall: rule already there")
        return
    added = all(subprocess.call(["netsh", "advfirewall", "firewall", "add", "rule", f"name={name}", "dir=in",
                                 "action=allow", f"program={p}", "enable=yes", "profile=private,domain"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0 for p in sorted(programs))
    if added:
        print("  firewall: incoming connections to Python allowed on private networks")
    else:
        note("the first time the server starts, Windows may ask whether to allow Python: tick private networks and «Allow» "
             "(or run EdgeControl once as administrator and prepare again, " + cable + ")")


def step_data(r: Runner, py: Path, force: bool) -> None:
    header(6, "Test point clouds and demo scene")
    if force or not any((ROOT / "data" / "inputs").glob("*/*.xyz")):
        if r.run([py, ROOT / "data" / "inputs" / "generate_pointclouds.py"], check=False):
            problem("test point clouds not made", "only the point-cloud tests need them: run again later")
    else:
        print("  point clouds already there (data/inputs)")
    scene = ROOT / "data" / "scenes" / "demo_room"
    missing = scene_is_old(scene, scene_ids())
    if force or missing or not any(scene.glob("*_ref.npy")):
        if missing:
            print(f"  missing from the scene: {', '.join(missing)}: building it again")
        if r.run([py, ROOT / "data" / "scenes" / "build_scene.py"], check=False):
            problem("demo scene not built: the server cannot measure the accuracy (F-score) of every object",
                    "copy data/scenes/demo_room from a complete copy of the project, or run this again")
    else:
        print("  demo scene already there (data/scenes/demo_room, every object with its reference)")


def report(py: Path) -> None:
    print("\n[setup] done. This PC:")
    code = ("import torch, sys; from edge.netinfo import lan_ipv4_addresses as a; "
            "g = torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'none (CPU only)'; "
            "print(f'  Python {sys.version.split()[0]}, torch {torch.__version__}, GPU {g}'); "
            "print('  addresses on the network: ' + (', '.join(a()) or 'none'))")
    subprocess.call([str(py), "-c", code], cwd=ROOT)
    for name, path, size in weight_files(lock_weights(), ROOT / "checkpoints"):
        state = ("ok" if size is None or path.stat().st_size == size else f"WRONG SIZE ({path.stat().st_size} bytes)") \
            if path.exists() else "MISSING"
        print(f"  weights {name}: {state}")
    run = ".venv\\Scripts\\python.exe" if sys.platform == "win32" else ".venv/bin/python"
    print("\nEdge server for a headset on the network (here or on another PC):")
    print(f"  {run} -m edge.server --host 0.0.0.0 --backend model --model meshanything "
          f"--save-meshes benchmarks/results/edge_meshes")
    print("then, on the PC with the headset:  python tools/quest/quest.py session wifi --server http://<address>:8000")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--checkpoints-from", type=Path, default=None,
                    help="copy the weights from this folder (e.g. an external disk with a copy of checkpoints/)")
    ap.add_argument("--skip-weights", action="store_true", help="only the models' code, no weights")
    ap.add_argument("--cuda", choices=("auto", "cu118", "cu128", "cpu"), default="auto",
                    help="PyTorch build (default: chosen from the GPU)")
    ap.add_argument("--no-adb", action="store_true", help="do not download adb when the headset tools find none")
    ap.add_argument("--force-data", action="store_true", help="regenerate point clouds and scene even if present")
    ap.add_argument("--no-tests", action="store_true", help="skip the tests")
    ap.add_argument("--dry-run", action="store_true", help="print the steps without running them")
    ap.add_argument("--export-checkpoints", type=Path, default=None, metavar="FOLDER",
                    help="only copy this PC's weights to FOLDER (e.g. an external disk) for --checkpoints-from")
    args = ap.parse_args(argv)

    if args.export_checkpoints:
        print(f"[setup] weights of {ROOT / 'checkpoints'} -> {args.export_checkpoints}")
        copied, skipped, missing = copy_weights(ROOT / "checkpoints", args.export_checkpoints, args.dry_run)
        print(f"[setup] {copied} copied, {skipped} already there" +
              (f"; MISSING on this PC: {', '.join(missing)}" if missing else "") +
              "\nOn the other PC: setup_pc --checkpoints-from <that folder>")
        return 1 if missing else 0

    r = Runner(args.dry_run)
    print(f"[setup] ondemand-mesh-vr in {ROOT} ({sys.platform})" + ("  -- DRY RUN" if args.dry_run else ""))
    py = step_venv(r)  # without the environment nothing else can run: the only step that stops the setup
    steps = ((step_packages, (r, py, args.cuda)), (step_models, (r, py, args.checkpoints_from, args.skip_weights)),
             (step_adb, (r, py, args.no_adb)), (step_network, (r, py)), (step_data, (r, py, args.force_data)))
    for step, step_args in steps:
        try:
            step(*step_args)
        except (StepFailed, OSError, ValueError) as e:  # an unexpected failure: the next steps still run
            problem(f"{step.__name__[5:]}: {e}", "see the lines above; run this again after fixing it")
    header(7, "Tests")
    if args.no_tests:
        print("  skipped")
    elif r.run([py, "-m", "pytest", "-q", ROOT / "tests"], check=False):
        problem("some tests failed (see the summary above)", "the project still runs; tell whoever maintains it")
    if not args.dry_run:
        try:
            report(py)
        except OSError:
            pass
    if NOTES:
        print("\nTo know:")
        for text in NOTES:
            print(f"  - {text}")
    if PROBLEMS:
        print(f"\n[setup] done with {len(PROBLEMS)} problem(s) (the rest is ready):")
        for what, fix in PROBLEMS:
            print(f"  - {what}\n    -> {fix}")
        return 1
    print("\n[setup] everything is ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
