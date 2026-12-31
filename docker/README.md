# Running every model on the lab's Ubuntu GPU (Docker)

`Dockerfile` builds Ubuntu 22.04 + Python 3.11 + torch 2.7.1 (cu118) + `requirements.txt` + openpyxl. The repository,
`third_party/` and `checkpoints/` are **mounted**, not copied: weights and results stay on the host.
`run_all_models.py` runs the steps one after the other (a failed step does not stop the others, except `gpu`) and keeps a
log per step; `benchmarks/ubuntu_tables.py` turns the results into tables.

Needs on the host: Docker, the NVIDIA driver and `nvidia-container-toolkit`
(`docker run --rm --gpus all ubuntu nvidia-smi` must show the GPU), about 35 GB free, `git`.

## One command

```bash
git clone https://github.com/plg2001/ondemand-mesh-vr.git && cd ondemand-mesh-vr
tmux new -s modelli 'bash docker/run.sh; bash'
```

`run.sh` pulls the repository, builds the image, runs every step and writes the tables. It asks for the `sudo` password
once at the start when the user is not in the `docker` group. In tmux it survives a lost SSH connection
(`Ctrl+b d` leaves it running, `tmux attach -t modelli` comes back). Options go to `run_all_models.py`:
`bash docker/run.sh --only tests`, `--skip tmg`, `--time-budget-s 300`. If the pull fails it stops there: a run of old code is an hour
lost (`OMVR_SKIP_PULL=1` runs the files as they are). Results made on that PC go on GitHub under **another name** than the one they have there:
git refuses to write over files it does not know, even the same ones, and every later pull would fail.

## Steps

`gpu` (the GPU is visible to PyTorch) · `setup` (pinned repos + weights, ~20 GB) · `data` · `scene` · `tests` ·
`mav2`, `fastmesh`, `tmg` (each point-cloud model on `demo_room`'s twelve objects through the Edge server,
`benchmarks/points_scene.py`) · `meshpad`, `mip` (sketches of the same twelve objects; MeshInPainting = `spec_long`, with
its speculator) · `mip_pc` (MeshInPainting from point clouds) · `tables`. Every model runs on the same twelve objects.
`points` (the three point-cloud models again with `benchmarks.run_benchmarks`, true and estimated normals) is optional:
only with `--only points`.

How many headsets this GPU serves (about 40 minutes): `bash docker/run.sh --only headsets`. It exports the on-device package,
checks that objects taking turns get the same meshes on this GPU, whose memory keeps the paused ones (`headset_check`), times a
decoder pass with 1 to 64 objects, over 512 to 2048 positions of the cache (`headset_passes`: `benchmarks/pass_times.py`), measures 40 to
100 simulated headsets against the real server with 32 objects in a pass
(`headsets`: `benchmarks/headsets.py`; on 28 December it was 1 to 120, with 64) and computes from the two the same five minutes at a hundred other
moments and thousands of visits, with the objects taking turns, as the server does, and in order of arrival, as it did before
(`headset_hours`: `benchmarks/edge_model.py`). Read
`headsets/summary.md` and `headsets/model.md` in the run's folder.

Two people in every room, whose meshes the server makes once for both, and the server as it was before all this (about an hour):
`bash docker/run.sh --only shared`. With 32 objects in a pass it measures 120 to 180 headsets two by two (`shared`) and 240 four by four, in
60 rooms (`shared_four`); then 5 to 20 headsets, each in a room of its own, with 8 objects in a pass, in order of arrival and a mesh for every
request (`start`). From each of the three it computes the same as above (`shared_hours`, `shared_four_hours`, `start_hours`), with the time of a pass
measured on 29 December. Read `summary.md` and `model.md` in the three folders. Run on 31 December: `benchmarks/results/visori_rtx3090_condivise_20261231`.

Headsets that help a full Edge (about 30 minutes): `bash docker/run.sh --only help`. It measures 80 to 110 headsets, the numbers that were
too many on 29 December, with the same walks: each one finishes by itself, in the times of a Quest 2, an object the Edge has left half-way
(`help`), then the same computed over thousands of visits, with the help and without (`help_hours`).

## Results

`benchmarks/results/ubuntu3090_<timestamp>/`: `tabelle.md` and `tabelle.xlsx` (summary per model, points vs sketches,
per-object time / F-score / tokens per second / triangles, MeshInPainting against the GT 1030 run of 3 December, then
one table per model with the objects on the rows), `steps.json`, one `<step>.log` and one folder per step. Rebuild the
tables alone with `python -m benchmarks.ubuntu_tables <folder>` (on the host or in the container).

## Edge server

`docker/serve.sh PORT [edge.server options]` runs the edge server in the same image, for a PC on the other end of an SSH
connection: `python -m edge.remote --ssh user@host:/this/repository ...` (EdgeControl: «PC remoto») starts it and stops it.
It needs the weights and the scene made by `run.sh --only setup data scene`. Container `omvr-edge-<port>`, loopback only.

Weights that Google Drive refuses (download quota) can be copied from another PC into `checkpoints/` with the same
layout; `setup` then only fetches what is missing.
