"""Clone the official repositories at pinned commits and download the pretrained weights.

    python models/setup_models.py                      # repos + default weights (MA V2, TMG 7bit, FastMesh V1K)
    python models/setup_models.py --skip-weights       # only clone the code (enough for mock mode)
    python models/setup_models.py --models treemeshgpt --tmg-variants 7bit 9bit
    python models/setup_models.py --fastmesh-variants V1K V4K
    python models/setup_models.py --models meshpad     # MeshPad (sketch -> mesh): 4 repos, ~4.2 GB of weights
    python models/setup_models.py --models meshinpainting  # MeshInPainting (sketch -> mesh): 3 repos, ~5.4 GB
    python models/setup_models.py --models meshinpainting_pc  # the same from point clouds, ~1.4 GB

Upstream sources are never modified: compatibility is handled at runtime (models/mesh_wrappers).
Pinned commits and weight hashes live in models/upstream.lock.json.

MeshPad needs, besides its own code: MeshAnythingV2 (same commit as above, imported as meshanything_train), IBM's
foundation-model-stack and the authors' fork of fms-extras (its speculator, at the commits MeshPad's submodules
record) and NVIDIA's RADIO (its image encoder, normally fetched by torch.hub from the latest main: pinned here
instead). Weights: the addition network + speculator from the authors' Google Drive (the deletion network is only
for interactive editing and is not downloaded) and RADIO v2.5-H from Hugging Face, where torch.hub looks for it
(checkpoints/torch/hub/checkpoints).

MeshInPainting (Allyjuke96/MeshInPainting, Claudia's MeshPad fork: same RADIO, a Llama decoder) needs its own code,
MeshAnythingV2 (meshanything_train), RADIO and, for the speculator of `spec_long`, IBM's foundation-model-stack and
fms-extras at the commits of its README; weights from the author's Google Drive: `ss_ctrl` (the reference model:
addition.pth, which holds RADIO's weights too, and args.yaml) and `spec_long` (trained with its speculator: + speculator.pth),
and RADIO's torch.hub file as for MeshPad (its hub code reads the architecture from it). `meshinpainting_pc` is the same
code with `spec_point_cloud_cong`'s weights (point clouds through MeshAnything V2's encoder, no RADIO).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mesh_wrappers.loading import CHECKPOINTS, LOCK_FILE, THIRD_PARTY, sha256_file  # noqa: E402

REPOS = {
    "meshanything": ("MeshAnythingV2", "https://github.com/buaacyw/MeshAnythingV2.git"),
    "fastmesh": ("FastMesh", "https://github.com/jhkim0759/FastMesh.git"),
    "treemeshgpt": ("TreeMeshGPT", "https://github.com/sail-sg/TreeMeshGPT.git"),
    "meshpad": ("MeshPad", "https://github.com/DerKleineLi/meshpad-release.git"),
    "meshinpainting": ("MeshInPainting", "https://github.com/Allyjuke96/MeshInPainting.git"),
    "fms":("foundation-model-stack", "https://github.com/foundation-model-stack/foundation-model-stack.git"),
    "fms_extras": ("fms-extras", "https://github.com/DerKleineLi/fms-extras.git"),
    # MeshInPainting's speculator: IBM's originals at the commits of its README (MeshPad uses the fork above)
    "fms_mip": ("foundation-model-stack-upstream", "https://github.com/foundation-model-stack/foundation-model-stack.git"),
    "fms_extras_mip": ("fms-extras-upstream", "https://github.com/foundation-model-stack/fms-extras.git"),
    "radio": ("RADIO", "https://github.com/NVlabs/RADIO.git"),
}
MODEL_REPOS = {  # --models choice -> repositories it needs
    "meshanything": ["meshanything"],
    "fastmesh": ["fastmesh"],
    "treemeshgpt": ["treemeshgpt"],
    "meshpad": ["meshpad", "meshanything", "fms", "fms_extras", "radio"],
    "meshinpainting": ["meshinpainting", "meshanything", "radio", "fms_mip", "fms_extras_mip"],
    "meshinpainting_pc": ["meshinpainting", "meshanything", "fms_mip", "fms_extras_mip"],  # no RADIO
}
HF_WEIGHTS = {
    "meshanything": [("Yiwen-ntu/meshanythingv2", ["config.json", "model.safetensors"]),
                     ("facebook/opt-350m", ["config.json"])],
    "fastmesh:V1K": [("WopperSet/FastMesh-V1K", ["config.json", "model.safetensors"]),
                     ("facebook/opt-350m", ["config.json"])],
    "fastmesh:V4K": [("WopperSet/FastMesh-V4K", ["config.json", "model.safetensors"])],
    "meshpad": [("facebook/opt-350m", ["config.json"])],  # MeshPad's OPT configuration (args.llm)
}
TMG_GDRIVE = {"7bit": "1IERM76szBQq9oAMoFw1Sbgp3kx97_Kib", "9bit": "19Auv48x7kgoODRS7dij8QijWzDqRjq97"}
# MeshPad-Checkpoints/pretrained/addition on the authors' Google Drive (the README's "Weights" link)
MESHPAD_GDRIVE = {"addition.pth": "1wLK6kvgcXQof8dQXm4KVEJb2op9bhTxc",
                  "args.yaml": "1ffEswu6GWwYQw5YSy1m5beSjTgLF-IHU",
                  "speculator.pth": "1XKmjkAaEY3mbHZ1anD0MjcfQQkCXVod0"}
# MeshInPainting's reference model: the ss_ctrl folder of the README's Google Drive link (speculator.pth not needed)
MESHINPAINTING_GDRIVE = {
    "ss_ctrl": {"addition.pth": "11K5SHEG0QprgUsKgt-ewqVpQIbB3Aq_Q", "args.yaml": "1HAMK3_jHPcLQl-icRJZRreYfYs1e-Dmq"},
    # 3 Dec: trained with --joint_speculator, so generated with its speculator
    "spec_long": {"addition.pth": "1DOHM38z_yMN6mnitJSQa9m8UgkQvThSP", "args.yaml": "1Ct7i1Y0yjmxW93OvMdzZ1vb_Ad_eITdr",
                  "speculator.pth": "12_YCwRCckP_7aajMt5MDcEvujWwSTvoP"},
}
# MeshInPainting from point clouds (her README, 9 Dec): MeshAnything V2's point encoder is inside addition.pth
MESHINPAINTING_PC_GDRIVE = {"addition.pth": "1YJebrnhD_G-mqSuwse-fiuMmT2jGR1lu",
                            "args.yaml": "1xGSmd20rrkRZucx_IUnJFdUM17QHVtde",
                            "speculator.pth": "1IScyIsvl6F-XTIG6j-K5S5Q6EPa1y_EA"}
RADIO_URL = "https://huggingface.co/nvidia/RADIO/resolve/main/radio_v2.5-h.pth.tar"  # RESOURCE_MAP["radio_v2.5-h"]


def git(*args, cwd=None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def load_lock() -> dict:
    return json.loads(LOCK_FILE.read_text(encoding="utf-8")) if LOCK_FILE.exists() else {"repos": {}, "weights": {}}


def save_lock(lock: dict) -> None:
    tmp = LOCK_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    tmp.replace(LOCK_FILE)  # atomic: concurrent readers never see a half-written file


def setup_repo(key: str, lock: dict, update: bool) -> None:
    dirname, url = REPOS[key]
    dest = THIRD_PARTY / dirname
    pinned = lock["repos"].get(key, {}).get("commit")
    if shutil.which("git") is None or (dest.exists() and not (dest / ".git").exists()):
        # a PC without git (or a copy without .git), e.g. the project copied from the external disk: the folder is
        # used as it is, its commit cannot be checked
        if not dest.exists():
            sys.exit(f"[setup_models] git is not installed and {dest} is missing: install Git for Windows "
                     f"(https://git-scm.com/download/win) or copy third_party/ from a complete copy of the project")
        print(f"[repo]  {dirname:15s} {(pinned or '?')[:12]}  (git not available: folder used as it is, commit not checked)")
        return
    if not dest.exists():
        print(f"[clone] {url}")
        git("clone", "--quiet", url, str(dest))
    elif update:
        git("fetch", "--quiet", "origin", cwd=dest)
    if pinned and not update:
        if git("rev-parse", "HEAD", cwd=dest) != pinned:
            try:
                git("checkout", "--quiet", pinned, cwd=dest)
            except subprocess.CalledProcessError:  # shallow clone without that commit
                git("fetch", "--quiet", "--unshallow", cwd=dest)
                git("checkout", "--quiet", pinned, cwd=dest)
    elif update:
        git("checkout", "--quiet", "origin/HEAD", cwd=dest)
    sha = git("rev-parse", "HEAD", cwd=dest)
    # Python's bytecode caches do not count (FastMesh even ships some .pyc files, which Python rewrites)
    dirty = any("__pycache__" not in line and not line.endswith(".pyc")
                for line in git("status", "--porcelain", cwd=dest).splitlines())
    lock["repos"][key] = {"dir": f"third_party/{dirname}", "url": url, "commit": sha}
    print(f"[repo]  {dirname:15s} {sha[:12]}{'  (WARNING: local modifications)' if dirty else ''}")


def _check_hash(name: str, pinned: dict, sha: str) -> None:
    if pinned.get("sha256") and pinned["sha256"] != sha:
        print(f"[WARN]  {name}: sha256 differs from upstream.lock.json: a different or damaged file "
              f"(copy it again, or delete it and run this again)")


def download_hf(key: str, lock: dict, update: bool = False) -> None:
    from huggingface_hub import HfApi, hf_hub_download

    for repo, files in HF_WEIGHTS[key]:
        # the revision recorded in upstream.lock.json, so that every PC gets the same weights (and the wrappers, which
        # load that revision, find them); --update moves to the latest one. A file already in the cache at that
        # revision is not downloaded again (no network needed).
        pinned = {lock["weights"].get(f"{repo}/{f}", {}).get("revision") for f in files} - {None}
        revision = pinned.pop() if len(pinned) == 1 and not update else HfApi().model_info(repo).sha
        for fname in files:
            print(f"[hf]    {repo}/{fname} @ {revision[:10]}")
            try:
                path = Path(hf_hub_download(repo, fname, revision=revision))
            except Exception as e:  # offline, a proxy, Hugging Face down: the file already here is enough
                print(f"[hf]    not reachable ({type(e).__name__}): using the copy already on this PC")
                path = Path(hf_hub_download(repo, fname, revision=revision, local_files_only=True))
            entry = {"source": f"hf://{repo}/{fname}", "revision": revision, "bytes": path.stat().st_size}
            if fname.endswith(".safetensors"):
                entry["sha256"] = sha256_file(path)
                if not update:
                    _check_hash(f"{repo}/{fname}", lock["weights"].get(f"{repo}/{fname}", {}), entry["sha256"])
            lock["weights"][f"{repo}/{fname}"] = entry


def download_tmg(variant: str, lock: dict) -> None:
    import gdown

    dest = CHECKPOINTS / "treemeshgpt" / f"treemeshgpt_{variant}.pt"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        print(f"[gdrive] treemeshgpt_{variant}.pt")
        out = gdown.download(id=TMG_GDRIVE[variant], output=str(dest) + ".part", quiet=False)
        if out is None:
            raise SystemExit(
                f"Google Drive download failed (quota?). Download manually from "
                f"https://drive.google.com/uc?id={TMG_GDRIVE[variant]} and save it as {dest}")
        shutil.move(out, dest)
    sha = sha256_file(dest)
    _check_hash(f"treemeshgpt_{variant}", lock["weights"].get(f"treemeshgpt_{variant}", {}), sha)
    lock["weights"][f"treemeshgpt_{variant}"] = {
        "source": f"gdrive://{TMG_GDRIVE[variant]}", "path": dest.relative_to(CHECKPOINTS.parent).as_posix(),
        "bytes": dest.stat().st_size, "sha256": sha}
    print(f"[ok]    {dest} ({dest.stat().st_size / 2**30:.2f} GB)")


def _record(name: str, source: str, dest: Path, lock: dict) -> None:
    sha = sha256_file(dest)
    _check_hash(name, lock["weights"].get(name, {}), sha)
    lock["weights"][name] = {"source": source, "path": dest.relative_to(CHECKPOINTS.parent).as_posix(),
                             "bytes": dest.stat().st_size, "sha256": sha}
    print(f"[ok]    {dest} ({dest.stat().st_size / 2**20:.1f} MB)")


def download_gdrive_folder(folder: Path, files: dict, lock: dict) -> None:
    """Google Drive files (name -> id) into checkpoints/<folder>, recorded in the lock with their sha256."""
    import gdown

    rel = folder.relative_to(CHECKPOINTS).as_posix()
    folder.mkdir(parents=True, exist_ok=True)
    for fname, file_id in files.items():
        dest = folder / fname
        if not dest.exists():
            print(f"[gdrive] {rel}/{fname}")
            out = gdown.download(id=file_id, output=str(dest) + ".part", quiet=False)
            if out is None:
                raise SystemExit(f"Google Drive download failed (quota?). Download manually from "
                                 f"https://drive.google.com/uc?id={file_id} and save it as {dest}")
            shutil.move(out, dest)
        _record(f"{rel}/{fname}", f"gdrive://{file_id}", dest, lock)


def download_meshpad(lock: dict) -> None:
    download_gdrive_folder(CHECKPOINTS / "meshpad" / "addition", MESHPAD_GDRIVE, lock)
    download_radio(lock)


def download_meshinpainting(lock: dict, variants=("ss_ctrl",)) -> None:
    for variant in variants:
        download_gdrive_folder(CHECKPOINTS / "meshinpainting" / variant, MESHINPAINTING_GDRIVE[variant], lock)
    download_radio(lock)


def download_radio(lock: dict) -> None:
    dest = CHECKPOINTS / "torch" / "hub" / "checkpoints" / "radio_v2.5-h.pth.tar"  # where torch.hub looks
    if not dest.exists():
        import urllib.request

        print(f"[http]  {RADIO_URL}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        with urllib.request.urlopen(RADIO_URL) as r, open(part, "wb") as f:
            total, done, step = int(r.headers.get("Content-Length", 0)), 0, 0
            while block := r.read(1 << 22):
                f.write(block)
                done += len(block)
                if total and done * 10 // total > step:
                    step = done * 10 // total
                    print(f"        {done / 2**30:.2f} / {total / 2**30:.2f} GB", flush=True)
        part.replace(dest)
    _record("radio_v2.5-h", RADIO_URL, dest, lock)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", nargs="+", default=list(MODEL_REPOS), choices=list(MODEL_REPOS))
    ap.add_argument("--skip-weights", action="store_true")
    ap.add_argument("--update", action="store_true", help="move repos to latest upstream HEAD and re-pin")
    ap.add_argument("--tmg-variants", nargs="+", default=["7bit"], choices=list(TMG_GDRIVE))
    ap.add_argument("--fastmesh-variants", nargs="+", default=["V1K"], choices=["V1K", "V4K"])
    ap.add_argument("--meshinpainting-variants", nargs="+", default=list(MESHINPAINTING_GDRIVE),
                    choices=list(MESHINPAINTING_GDRIVE))
    args = ap.parse_args()

    THIRD_PARTY.mkdir(exist_ok=True)
    lock = load_lock()
    lock.setdefault("repos", {})
    lock.setdefault("weights", {})
    failed = []  # one model that cannot be set up does not stop the others
    for key in dict.fromkeys(r for m in args.models for r in MODEL_REPOS[m]):  # each repository once, in order
        try:
            setup_repo(key, lock, args.update)
        except (SystemExit, subprocess.CalledProcessError, OSError) as e:
            print(f"[WARN]  {key}: code not ready ({e})")
            failed.append(key)
    save_lock(lock)
    if not args.skip_weights:
        for key in args.models:
            try:
                if key == "meshanything":
                    download_hf("meshanything", lock, args.update)
                elif key == "fastmesh":
                    for v in args.fastmesh_variants:
                        download_hf(f"fastmesh:{v}", lock, args.update)
                elif key == "meshpad":
                    download_hf("meshpad", lock, args.update)
                    download_meshpad(lock)
                elif key == "meshinpainting":
                    download_meshinpainting(lock, args.meshinpainting_variants)
                elif key == "meshinpainting_pc":
                    download_gdrive_folder(CHECKPOINTS / "meshinpainting" / "spec_point_cloud_cong",
                                           MESHINPAINTING_PC_GDRIVE, lock)
                else:
                    for v in args.tmg_variants:
                        download_tmg(v, lock)
            except (SystemExit, Exception) as e:  # no network and no copy here, a quota, a full disk
                print(f"[WARN]  {key}: weights not ready ({type(e).__name__}: {e})")
                failed.append(key)
            save_lock(lock)
    print(f"lock file: {LOCK_FILE}")
    if failed:
        sys.exit(f"[setup_models] not ready: {', '.join(failed)} (the others are)")


if __name__ == "__main__":
    main()
