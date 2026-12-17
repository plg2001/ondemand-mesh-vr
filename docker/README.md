# Running every model on the lab's Ubuntu GPU (Docker)

`Dockerfile` builds Ubuntu 22.04 + Python 3.11 + torch 2.7.1 (cu118) + `requirements.txt`. The repository, `third_party/`
and `checkpoints/` are **mounted**, not copied: weights and results stay on the host.
`run_all_models.py` runs the steps one after the other and keeps a log per step.

Needs on the host: Docker, the NVIDIA driver and `nvidia-container-toolkit`
(`docker run --rm --gpus all ubuntu nvidia-smi` must show the GPU).

```bash
# from the repository root on the Ubuntu PC
docker build -f docker/Dockerfile -t omvr .

# the steps, without running them
docker run --rm -v "$PWD":/work omvr

# everything: pinned repos + weights, data, scene, tests, then every model (hours)
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD":/work omvr python docker/run_all_models.py

# one step (setup data scene tests points meshpad mip mip_ss_ctrl mip_pc)
docker run --rm --gpus all --user "$(id -u):$(id -g)" -v "$PWD":/work omvr python docker/run_all_models.py --only points
```

Add `sudo` before `docker` when the user is not in the `docker` group.

Steps: `points` = MeshAnything V2, FastMesh, TreeMeshGPT (`benchmarks.run_benchmarks`, true and estimated normals, six
shapes); `meshpad`, `mip` (spec_long), `mip_ss_ctrl` = sketches on `demo_room`'s shapes; `mip_pc` = MeshInPainting from
point clouds through the Edge server. Results: `benchmarks/results/ubuntu3090_<timestamp>/` (`steps.json` + one log per
step). Weights that Google Drive refuses (download quota) can be copied from another PC into `checkpoints/` with the
same layout; `python models/setup_models.py --skip-weights` then only clones the repositories.
