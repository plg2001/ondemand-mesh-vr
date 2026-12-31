# ondemand-mesh-vr

**On-demand** reconstruction of 3D meshes from sparse point clouds for standalone VR headsets
(Meta Quest 2 / Quest 3S), with inference assisted by an **Edge** node.

**Phase 1, cost of the models** (sections 1-7):
- integration of three state-of-the-art point-cloud→mesh generative models:
  [MeshAnything V2](https://github.com/buaacyw/MeshAnythingV2), [FastMesh](https://github.com/jhkim0759/FastMesh)
  and [TreeMeshGPT](https://github.com/sail-sg/TreeMeshGPT);
- a benchmark suite that measures latency, memory and the size of the mesh produced;
- an estimate of feasibility on the headsets' SoC, which motivates offloading to the Edge.

**Phase 2, on-demand prototype** (section 8): Edge server, Unity app for the Quest 2 that asks for an object's mesh
when the object enters the field of view, tools to measure sessions on the headset.

**Phase 3, from 2D sketches** (section 9, since 18 November 2026): [MeshPad](https://derkleineli.github.io/meshpad/), an
autoregressive model that generates the mesh from a sketch (an image of the object's edges), integrated like the other
models and into the Edge server. The work of phases 1 and 2 is archived on the external disk
(`docs/stato_progetto.md`, section 0). Since 24 November MeshPad can also run **on the headset itself**, with no server,
to measure how much performance drops (section 9.2). Since 2 December the Edge server also runs **MeshInPainting**,
Claudia's own sketch-to-mesh model, a MeshPad fork with a smaller decoder (section 9.6), and since 3 December it runs
on the headset itself too (section 9.7).

**Phase 4, many headsets on one Edge** (since 28 December 2026): how many headsets can a single Edge that generates meshes
serve, and how can that number be raised? One headset is real, the others are simulated clients of the same server, with the
instants of the recorded sessions (section 9.3f). The first step to raise it: when the objects are more than a decoder pass
can carry they take turns, so each shows its first piece at once (section 9.3g). The second, passes that fit their objects, 32 at
a time instead of 64, takes an RTX 3090 from 40 headsets to 60 in the same five minutes (first piece within 1 s, whole mesh
within 10), and to 78 over thousands of visits, computed; a real Quest 2 among 59 simulated headsets waited 4.3 s for its
slowest mesh (section 9.3h). The third, one mesh for everybody who looks at the same object: an Edge then holds a number of rooms,
whoever is inside. The RTX 3090 held 120 headsets with two people in each room and 240 with four, measured (156 and 312 computed;
section 9.3i). The server all this started from held 5 on the same card. The fourth, for when the headsets are too many all the same: each
finishes by itself an object the Edge has left half-way (section 9.3j). What others have done, in Italian:
[`docs/stato_arte_molti_visori.md`](docs/stato_arte_molti_visori.md).

Documentation (the documents in `docs/` are in Italian):
- [`docs/stato_progetto.md`](docs/stato_progetto.md): **read this first**. Where the project stands, what was measured, what is not verified, what is left to do.
- [`docs/requisiti_calcolo.md`](docs/requisiti_calcolo.md): analysis of VRAM/RAM, bandwidth, FLOPs and energy, and incompatibilities with ARM64/Horizon OS.
- [`docs/metodologia_benchmark.md`](docs/metodologia_benchmark.md): how measurements are taken, the estimation formulas and their limits.
- [`docs/risultati_benchmark.md`](docs/risultati_benchmark.md): tables generated from the reports in `benchmarks/results/final_*`.
- [`docs/tabella_tesi.md`](docs/tabella_tesi.md): Edge against the headset (CPU and GPU) for every model tried on the Quest 2, generated from the sessions by `python -m benchmarks.thesis_table`.

**In short (Phase 1):**
- **Cost independent of density.** The cost is dominated by autoregressive decoding, which is
  memory-bound: every token reads ~0.6 GB of weights again.
  - It does not depend on the density of the cloud: with 100, 500 or 2048 points the latency per token changes by ±4%.
  - It depends on the number of faces generated.
- **Measurements on mobile-class hardware** (GeForce GT 1030, bandwidth similar to the Quest 2's Adreno 650):
  - MeshAnything V2 generates ~23 tokens/s, that is 74 s for a simple box;
  - on a more complex shape it does not finish within 25 minutes.
- **Measurements on a desktop CPU:**
  - FastMesh produces a complete mesh (1,112 vertices) in 225 s;
  - MeshAnything V2 and TreeMeshGPT would need about 7–8 minutes for 800 faces.
- **Roofline estimates on the headset**, validated within 20% on the local GPU with a short context (optimistic
  with a long context):
  - for an 800-face mesh in fp16, from ~27 s (FastMesh) to ~3.6 min (MeshAnything V2) on the Quest 2;
  - up to ~2.6% of the battery per mesh;
  - from 35% to 57% of the app's memory budget.
- **Offloading.** On an Edge node with a modern GPU the same generation takes seconds, and the network
  (a few KB up, tens of KB down) is negligible.

---

## Layout

```
models/                     model wrappers (NOT a Python package: see the note below)
  setup_models.py           clones the official repos at pinned commits + downloads the weights (lock: upstream.lock.json)
  test_inference.py         inference / profiling CLI (mode real | mock | auto)
  test_meshpad.py           MeshPad / MeshInPainting on sketches: times, memory, accuracy (sections 9, 9.6)
  check_meshinpainting.py   MeshInPainting wrapper vs its author's own pipeline (section 9.6)
  export_ondevice.py        MeshPad / MeshInPainting / MeshAnything V2 / FastMesh packages for the headset (Sentis),
                            checked against the originals (sections 9.2, 9.4, 9.5, 9.7)
  specs/*.yaml              architectural hyperparameters (read from the official sources) for mock and estimator
  mesh_wrappers/            one wrapper per model, FlashAttention-2→SDPA shim, point cloud I/O, mesh export
data/inputs/                generate_pointclouds.py → .ply/.xyz/.npy clouds from 100 to 8192 points + manifest.json
data/outputs/               generated meshes (.obj / .glb)
data/scenes/                build_scene.py + demo_room.yaml → scene of several objects saved as sparse clouds
benchmarks/                 profiler, FLOPs/memory model, headset estimator, sweeps, summaries
  device_profiles.yaml      Quest 2, Quest 3S, reference edge GPUs, local machine (every value with its source)
  quest_report.py           summary of a Quest session (network, loading, queue, fps)
  results/                  JSON/CSV/Markdown reports: final_* = Phase 1, quest/ = sessions on the headset
docs/                       project status, requirements analysis, methodology, results
edge/                       prototype Edge server (FastAPI): point cloud in, .glb mesh out
EdgeControl.exe             Windows control panel (double click): server, headset, sessions, results,
                            PC setup, with a console (section 8.1); sources in tools/control/
tools/quest/quest.py        command-line tools for the Quest: check, install, measured sessions,
                            server over cable or Wi-Fi, logs (see section 8); EdgeControl uses them
unity/OnDemandMeshVR/       Unity 6.3 project (VR template): client that asks the server for meshes and shows them,
                            or generates them by itself on the headset (Assets/Scripts/OnDevice, sections 9.2-9.7)
tests/                      unit tests (pytest)
third_party/, checkpoints/  upstream code and weights (downloaded, not versioned)
                            checkpoints/huggingface/  = MeshAnything V2, FastMesh, OPT weights (HF cache moved here)
                            checkpoints/treemeshgpt/  = TreeMeshGPT weights (Google Drive)
                            checkpoints/meshpad/      = MeshPad weights (the authors' Google Drive)
                            checkpoints/torch/        = torch.hub cache (RADIO v2.5-H, MeshPad's encoder)
                            checkpoints/ondevice/     = packages for the headset (export_ondevice.py)
                            checkpoints/random/       = MeshAnything V2 with random weights, for checks (section 9.4)
```

> `models/` has no `__init__.py` on purpose: FastMesh has a top-level package called `models`,
> which our folder would otherwise shadow. Our modules live in `models/mesh_wrappers/`.

## 0. On a new PC (the lab's too): one command

```powershell
git clone https://github.com/plg2001/ondemand-mesh-vr.git; cd ondemand-mesh-vr
```

Then double-click **`EdgeControl.exe`**, page **Strumenti** (Tools) **→ Prepara / controlla il PC** (prepare / check
the PC; it opens even without the Python environment; «Pesi da» (weights from) = `--checkpoints-from`, for weights
taken from an external disk), or from a terminal `py tools\setup_pc.py`. EdgeControl's interface is in Italian: this
README quotes its labels as they appear on screen.

`tools/setup_pc.py` prepares everything and can be run again (it skips what is already done; on this PC it only checks):
the `.venv` environment with **Python 3.11** (with `uv`, if present, which downloads 3.11 by itself; otherwise
`py -3.11` / `python3.11`); **PyTorch 2.7.1 for the PC's graphics card** (CUDA 12.8 for the RTX 50 series, CUDA 11.8
for the other NVIDIA cards from the GT 1030 to the RTX 40 series, CPU without NVIDIA; `--cuda` forces it) and then
`requirements.txt`; the models' code at the pinned commits and **the weights at the revisions in
`models/upstream.lock.json`** (the same files on every PC, checked with sha256); **adb**, if the PC has none (Unity,
Android SDK, Meta Quest Developer Hub): Google's official platform-tools package (about 7 MB, Android SDK licence)
downloaded into `tools/platform-tools`; test clouds and the scene with the reference clouds for accuracy; tests.
Options: `--dry-run` (only shows), `--skip-weights`, `--no-tests` (in EdgeControl they are the checkboxes on the same
page), `--no-adb`.

**Weights on an external disk** (11 GB, useful if the lab's network is slow or Google Drive blocks TreeMeshGPT): on
this PC `python tools/setup_pc.py --export-checkpoints E:/checkpoints` (in EdgeControl: «Esporta i pesi…», export the
weights) copies only the 6 weight files (10.6 GB, without the duplicates of the Hugging Face cache); on the other PC
`--checkpoints-from <that folder>` copies and verifies them without downloading anything. With no Python 3.11 on the
PC: install it from python.org, or install [uv](https://docs.astral.sh/uv/), which downloads it by itself.

Nothing depends on this PC: paths relative to the project folder, weights and caches inside `checkpoints/`, log times
in seconds since 1970 (`t_epoch`) and the headset's time zone recorded in every session, `adb` searched in the usual
places, `EdgeControl.exe` that needs no installation (it uses Windows' .NET Framework). The Python scripts also work
on Linux and macOS, but the project's two PCs run Windows.

## 1. Environment (Windows 11, Python 3.11)

By hand, if `setup_pc` is not used (on this PC it is already done):

```powershell
py -3.11 -m venv .venv                     # open3d 0.18 has no wheels for Python >= 3.12
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install --no-cache-dir -r requirements.txt   # torch 2.7.1+cu118 (~2.8 GB), includes the Pascal sm_61 kernels
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_arch_list())"
```

- **flash-attn is not needed and must not be installed** on Windows or on pre-Ampere GPUs.
  - MeshAnything V2 and FastMesh have `flash_attention_2` hard-wired in their code.
  - `mesh_wrappers/flash_shim.py` replaces it at runtime with `torch.nn.functional.scaled_dot_product_attention`.
  - The shim is numerically equivalent: `tests/test_flash_shim.py` checks it.
- Disk space needed: about 5 GB for the environment and about 11 GB for the default weights.

## 2. Model code and weights

```powershell
python models/setup_models.py                  # repos + default weights: MA V2, TreeMeshGPT 7bit, FastMesh V1K
python models/setup_models.py --skip-weights   # code only (enough for mock mode)
python models/setup_models.py --models fastmesh --fastmesh-variants V4K
python models/setup_models.py --models treemeshgpt --tmg-variants 9bit
python models/setup_models.py --models meshpad # MeshPad: 4 repos and 4.1 GB of weights (section 9)
```

| Model | Weights | Size | Licence |
|---|---|---|---|
| MeshAnything V2 | HF `Yiwen-ntu/meshanythingv2` | 2.0 GB | S-Lab 1.0 (non-commercial) |
| FastMesh V1K / V4K | HF `WopperSet/FastMesh-V1K` / `-V4K` | 4.4 GB each | S-Lab 1.0 (non-commercial) |
| TreeMeshGPT 7bit / 9bit | Google Drive (gdown) | 5.0 GB (7bit) | MIT |
| MeshPad (addition + speculator) | the authors' Google Drive, plus RADIO v2.5-H from HF `nvidia/RADIO` | 1.9 + 2.2 GB | Automotive Development Public Non-Commercial 1.0 (MeshPad) |

If gdown fails because of the Google Drive quota, download by hand the file named in the error message and
save it in `checkpoints/treemeshgpt/`.

## 3. Test point clouds

```powershell
python data/inputs/generate_pointclouds.py                      # bunny, box, sphere, tmg_cat, mav2_wand, fastmesh_001
python data/inputs/generate_pointclouds.py --shapes bunny armadillo --counts 100 500 2048 8192
python data/inputs/generate_pointclouds.py --list
```

For each shape and each N three files are written:
- `.ply`: xyz + normals;
- `.xyz`: coordinates only, the "sparse" representation to keep on the headset;
- `.npy`: `pc_normal` format (N×6).

A dense reference cloud (50k points) is added for the quality metrics.
`test_inference.py` generates missing inputs by itself.

## 4. Inference and profiling of a single case

```powershell
# auto: real if repo, weights and available memory allow it, otherwise mock
python models/test_inference.py --model meshanything --points 500
python models/test_inference.py --model treemeshgpt --points 2048
python models/test_inference.py --model fastmesh --points 100

# mock / profiling: no weights and no GPU
python models/test_inference.py --model fastmesh --points 2048 --mode mock --surrogate-layers 2

# real on CPU, truncated at 64 tokens: measures real ms/token and estimates the full generation
python models/test_inference.py --model meshanything --points 2048 --mode real --device cpu --max-new-tokens 64 --force

# real on GPU, full generation, with .obj/.glb export and quality metrics
python models/test_inference.py --model meshanything --shape mav2_wand --points 2048 --mode real --device cuda --precision fp16-full --quality
```

Main flags:

| Flag | Meaning |
|---|---|
| `--model` | `meshanything`, `fastmesh` or `treemeshgpt` |
| `--variant` | FastMesh: `V1K` or `V4K`; TreeMeshGPT: `7bit` or `9bit` |
| `--points N` | size of the sparse cloud (100, 500, 2048…) |
| `--input` / `--shape` | explicit file, or a shape taken from `data/inputs/manifest.json` |
| `--mode` | `auto`, `real` or `mock` |
| `--device` | `auto`, `cpu` or `cuda` |
| `--precision` | `fp32`, `fp16`/`bf16` (autocast with fp32 weights, as upstream), `fp16-full`/`bf16-full` (weights in half precision too) |
| `--max-new-tokens N` | truncated run, with extrapolation to the full generation |
| `--time-budget-s S` | stops the generation after S seconds, keeping the per-token times (truncated run) |
| `--assume-faces F` | assumed output faces, for mock and estimates (default 800) |
| `--surrogate-layers k` | mock: times k decoder layers on the real device and scales to the full depth |
| `--upsample repeat\|jitter` | how to bring the sparse cloud to the model's native number of points (8192/4096) |
| `--normals auto\|file\|estimate` | normals from the file, or estimated with Open3D (KNN) |
| `--repeats R --warmup W` | repetitions, with mean ± standard deviation |
| `--quality` | Chamfer-L2 / F-score against the dense reference cloud |
| `--force` | tries the real run anyway even if the estimated memory is not enough (OOM demonstration) |
| `--json-out` / `--csv-out` | report paths |

The script prints a `Metrica | Valore` (metric | value) table with:
- inference time, split into encoder, prefill, decoding and FaceGen if any;
- ms/token, peak VRAM (`torch.cuda.max_memory_allocated` / `reserved`) and peak host RAM;
- GPU energy (NVML, if the device exposes it), FLOPs, vertices and triangles, `.obj`/`.glb` files;
- estimate for Quest 2 and Quest 3S, and comparison with offloading to the edge.

The full JSON report is saved in `benchmarks/results/runs/`.

## 5. Benchmark sweeps

```powershell
python -m benchmarks.run_benchmarks --modes mock --points 100 500 2048            # all models, no weights
python -m benchmarks.run_benchmarks --modes real --device cpu --points 500 2048 --max-new-tokens 64 --force
python -m benchmarks.run_benchmarks --modes real --device cuda --repeats 3 --warmup 1 --quality   # edge node
python -m benchmarks.summarize "benchmarks/results/runs/*.json" --out docs/risultati_benchmark.md
python -m benchmarks.requirements_tables --faces 400 800 1500   # headset memory/latency/energy tables
```

- Each configuration runs in a separate process, so one run's OOM does not stop the sweep.
- The output goes to `benchmarks/results/<timestamp>/`: `results.csv`, `results.json`, `system.json` and `summary.md`.
  A run that does not finish leaves its output in `runs/<configuration>.log.txt` and the reason is printed.
- Before starting, `test_inference.py` estimates the memory needed and gives up if it is not enough: on the GT 1030
  MeshAnything V2 is just above the estimate (1.77 GB against 1.60 free) but in practice it fits, so here `--force`
  is needed; on the lab's GPU it is not.
- `--normals file|estimate` (also both: one configuration each): `file` gives the models the true normals of the
  original mesh, `estimate` estimates them from the points with Open3D, **as the server does for the headset**, which
  sends only the points. The default `auto` uses those in the file (this is how all the Phase 1 results were
  measured). The table has a *Normali* (normals) column; TreeMeshGPT 7bit does not use them.

**The thesis table** (on the lab's PC, no headset): the six shapes of the test scene (`box`, `bunny`,
`fastmesh_001` = doll, `sphere`, `tmg_cat` = cat, `mav2_wand` = wand), the three models, accuracy, true and estimated
normals. About an hour on the GPU:

```powershell
.venv\Scripts\python.exe -m benchmarks.run_benchmarks --modes real --device cuda --points 2048 --quality --time-budget-s 300 --repeats 3 --warmup 1 --shapes box bunny fastmesh_001 sphere tmg_cat mav2_wand --normals file estimate
```

**Classical methods** (`models/mesh_wrappers/classical.py`, Open3D, CPU): convex hull, alpha shape, Ball Pivoting,
Poisson, on the same inputs, reference and measure as the generative models, to answer "is a generative model really
needed?". True and estimated normals, full resolution and reduced to 1000 triangles, and in the same table the complete
meshes of the generative models already measured (results and comments: `docs/stato_progetto.md`, section 4.6). A
couple of minutes on this PC:

```powershell
python -m benchmarks.classical_baselines                          # six scene shapes, 2048 points
python -m benchmarks.classical_baselines --shapes bunny --points 500 2048 --target-faces 500 1000
python -m edge.server --backend classical --method ball_pivoting  # the same methods from the server, for the headset too
```

## 6. Tests

```powershell
python -m pytest -q tests
```

## 7. The lab's PC (Windows, NVIDIA GPU)

The lab's PC runs the same code: it is prepared like any new PC (section 0), with EdgeControl. On Windows there is no
FlashAttention kernel: the SDPA shim is used (section 1), with the same results. The thesis table:

```powershell
.venv\Scripts\python.exe -m benchmarks.run_benchmarks --modes real --device cuda --precision fp16 --repeats 3 --warmup 1 --quality
```

The profiler reads the GPU's energy through NVML (if the card provides it); the CPU's (RAPL) only on Linux.

**With the headset**, three ways:

1. **Headset connected to the lab's PC** (simpler, no network to set up): EdgeControl is used there as it is here
   (Sessione page, «Avvia sessione», measured session). `adb` comes with Unity (Android Build Support module) or with
   Meta Quest Developer Hub; Unity is only needed to rebuild the app: the APK already installed on the headset is
   enough.
2. **Headset connected to this laptop, server on the lab's PC**: on the lab's PC, in EdgeControl, Sessione page:
   «Server Edge», «Wi-Fi» (the server answers the network), the model, «Avvia solo il server» and, in «Avanzate», «salva le mesh» (save
   the meshes), then «Avvia server» (start server); the first time Windows asks for firewall permission: allow it on
   private networks. On the laptop the session is started from a terminal:
   `python tools\quest\quest.py session wifi --server http://<lab PC address>:8000`. The session starts no server,
   measures the differences between the clocks of headset, laptop and server, and at the end downloads from the server
   its log rows and the meshes of this session (`GET /requests`, `GET /meshes/...`). University networks often isolate
   devices: if the headset cannot reach the server, you need your own router (or way 1).
3. **Headset and laptop anywhere, server on a Linux PC with Docker, reached with SSH** (also through a VPN): in
   EdgeControl, Sessione page, «Server Edge», «Server»: «PC remoto», and next to it `user@address:/folder/of/the/repository`
   (the same row is there with «Visore da solo» when «Encoding» is on Edge: section 9.3d).
   Everything else is as with the server on this PC, the simulator included. The password is asked once per window and
   never saved (with an SSH key and docker without sudo leave it empty). `python -m edge.remote` takes the place of
   `edge.server`: one SSH connection runs `docker/serve.sh` there, which starts the server in the container of `docker/`
   (it listens on that PC's loopback only), and this PC relays it: the headset still asks this PC, over Wi-Fi or the cable,
   and its loading screen shows the start. The log and the meshes are copied here during the session, the last ones just before
   a planned outage (`--edge-off-after`) or the end; when the server is stopped, or the connection is lost, the container stops. From a terminal: `quest.py --edge-ssh user@address:/folder
   session wifi --server-args "..."`. That PC must hold the repository (with `docker/serve.sh`), the weights and the scene: `docker/README.md`.
   It updates itself from GitHub at each start, so it runs the code that was pushed: before the server, a first SSH
   connection runs there `cd <folder> && git pull --ff-only && git log --oneline -1`; the console and the headset's loading
   screen («git pull · <commit>») name the commit it runs, a pull that fails is said (its files are then used as they are),
   and no connection or no repository there stops the start. When the server's files here are not the same (not
   committed, or not pushed), the SSH step of the start says how many and the console names them.

## 8. On-demand prototype: Edge server + Unity client

The headset (the Quest 2, or Unity on the PC with the XR Device Simulator) sends a point cloud to the Edge server,
which answers with the reconstructed mesh in `.glb` format; Unity loads it at runtime. (With MeshPad it sends a sketch
instead: section 9.)

```
Unity (SceneObject)     ── float32 points, ~24 KB ──►  Edge server (python -m edge.server)
                                                       model: mock (convex hull) or real network
Unity (RuntimeMeshLoader) ◄──── .glb mesh ───────────  + headers with the time of each phase
```

**Server**: on Windows it is started from **`EdgeControl.exe`**, Sessione page with «Server Edge» (section 8.1): who
uses it («Collegamento»: Wi-Fi, USB cable, the Unity simulator), how it reconstructs (the model, or «Altro…»: the mock
with its wait, a classical method), the objects clicked in the room, then «Avvia solo il server» (or «Avvia sessione»
for a measured session). From a terminal, from the repository root:

```powershell
python -m edge.server                                       # mock backend: convex hull, no weights and no GPU
python -m edge.server --mock-delay-s 3                      # mock with 3 s of simulated inference per request
python -m edge.server --backend model --model meshanything  # real model (weights in checkpoints/)
python -m edge.server --backend model --model fastmesh --time-budget-s 300   # answers 504 after 5 minutes
python -m edge.server --backend model --model meshanything --objects box_01  # serves only these objects, 409 for the others
python -m edge.server --save-meshes out/meshes              # also saves every mesh sent (.glb)
python -m edge.server --no-quality                          # no accuracy measurement (pure latency)
python -m edge.server --backend model --model fastmesh --encode-on-request   # the encoder for each request (to measure it)
python -m edge.server --backend model --model meshanything --raw-points      # the points as sent, as until 20 December 2026
python -m edge.server --backend model --model meshanything --samples 1       # one sample per object instead of several
python -m edge.server --backend model --model meshanything --batch 8         # up to 8 objects together (also meshpad, meshinpainting)
python -m edge.server --backend model --model meshinpainting --batch 8 --no-turns   # who has a place keeps it to the end (section 9.3g)
python -m edge.server --backend model --model meshinpainting --batch 8 --no-share   # a mesh for every request (section 9.3i)
```

- Interactive API documentation, with the option to try the API from the browser: http://127.0.0.1:8000/docs
- **While it starts** the server already holds its port (`edge/startup.py`): `/health` answers HTTP 503 with
  `{"status": "starting", "phase", "detail", "done", "total", "phase_s", "steps", "facts", "elapsed_s"}` until the model
  is loaded, then the same socket goes to uvicorn. Each step is a technical line with its time. Every model tells its
  weights network by network (encoder, decoder, speculator, FastMesh's refiner and face network: size, parameters,
  device, precision, tensors or layers counted; `models/mesh_wrappers/progress.py`), then the warm-up and the GPU memory;
  MeshInPainting and MeshAnything V2 with `--batch` also their KV cache and CUDA graphs. `steps` and `facts` stay in the 200 answer. Clients
  that wait for a 200 keep waiting.
- **The app starts in a loading space**, not in the room: dark, with a grid on the floor (`LoadingSpace.cs`) and a log of
  what is being loaded on the headset and on the Edge (`LoadingScreen.cs`: file, size, parameters, device, precision,
  count and time of each step, then the room's objects from `preparing` / `preparing_total`). When the start is over it
  fades to black and into the room, and only then are objects asked for, with the Edge as with the model on the headset.
  If the Edge does not answer, the room opens only when the reserve can make at least one object by itself.
  `quest.py session usb|wifi` opens the app at once instead of after the server.
- **The room is encoded before it opens**, with every model (since 19 December): at start, in the background, the server
  encodes the scene's objects, sketches or point clouds (those of `--scene`'s `scene.json`; only those of `--objects` when
  given), once each, and keeps the result in RAM (1-3 MB per object). The headset's log counts them (`/health`
  `preparing`, `preparing_total`, `preparing_text`) and the room opens at 0: the requests start from the decoder. An
  object that is not of the scene is encoded when it is asked for, then kept too. The authors' code is not changed: the
  methods of each network whose result depends only on the object answer with what they returned the first time
  (`models/mesh_wrappers/kept.py`, `encoder_calls` of each wrapper). In the log `encoder_ms` is therefore 0 for the
  scene's objects: to measure the encoder, `--encode-on-request` runs it for each request, as before.
- **MeshAnything V2 gets the points it was made for** (since 20 December, `models/mesh_wrappers/surface.py`): its authors'
  `main.py` refuses clouds of fewer than 8192 points and their README asks for the normals; the headset sends 2048 points
  without them. Until then the server repeated the points and estimated the normals with Open3D, which mixes the two faces
  of a thin board: right on 24-55% of the points of the room's furniture, and the model wrote meshes many times longer
  than needed, often broken. Now the server finds the flat faces of the cloud (the plane most neighbours of each point lie
  on), their outside (a ray that starts inside a solid crosses its surface an odd number of times) and spreads 8192 points
  evenly on them: the normals are right on 95-100% of the points, in 0.5 s per object, once, before the room opens. Curved
  or noisy clouds, without flat faces, go as before, and so do normals sent by the client. The headset and what it stores
  do not change. `/health` `points`: `surface` or `raw`; `--raw-points` gives the old input back, for comparisons: the
  meshes and the times of MeshAnything V2 from before that date are with it.
- **Several samples of the same object together, the first good one kept** (MeshAnything V2, `models/mesh_wrappers/race.py`):
  the model is unstable. From one random sample of the same surface to another it either writes a clean mesh and ends, or
  goes on for thousands of tokens; even with points and normals of the original box, 3 samples out of 6 had not ended after
  600 tokens. So the server draws `--samples N` samples (default 8, 4 on a GPU under 6 GB, 1 on the CPU) and generates them
  in one batch, with the authors' code: the first that ends with a mesh that covers at least 95% of the points the headset
  sent (within 2% of the longest side) is the object's, and the others stop. When none has after 3000 passes, or just
  before `--time-budget-s`, the one that covers most is sent as it is (`X-Truncated: 1` if it was still being written). The
  original mesh is never looked at. The headset shows the first sample while it grows; when another one wins, its mesh
  comes whole in the last line.
- **The mesh grows while it is generated**, with every model (`/health` `"stream": true`; `&stream=1`, one JSON object per
  line, section 9.3b): triangle by triangle with MeshPad, MeshInPainting, MeshAnything V2 and TreeMeshGPT. FastMesh
  generates all its vertices first and finds the faces in a single pass at the end: its vertices appear one by one, as
  dots, then the whole mesh. From point clouds the first line, `{"start": {"pieces", "centre", "scale"}}`, says what
  the tokens are and where they go in the object's frame (`models/mesh_wrappers/pieces.py`, `VertexDecoder.cs`); the
  last one carries the `.glb` (base64) when the mesh is not made of the tokens' triangles (FastMesh). In the app a point
  cloud gives way to the mesh **a point at a time**: each piece takes the points it reaches, the others stay, smaller and
  dimmer, to show what is missing, and an amber mark follows the last vertex written. (MeshAnything V2 often begins with
  triangles of a few millimetres: with the whole cloud gone at the first one, the object seemed to vanish.) A sketch
  leaves its place to the first piece. An object whose mesh is cut short keeps the points that were not reached.
- The **mock** backend is for developing the protocol on the PC: it answers within a few ms with the convex hull of
  the points, at the same position and size as the object. The **model** backend loads the network only once at
  startup and reuses it for every request.
- Requests are served **one at a time** (the model occupies the GPU): the waiting ones see it in `X-Queue-Ms`. The
  exceptions are MeshPad, MeshInPainting and MeshAnything V2 with `--batch N` (sections 9.3, 9.3b and 9.3e).
- **The same object asked for twice is generated once** (since 30 December, every generative model; `edge/sharing.py`, section
  9.3i): whoever asks while it is being made gets the pieces so far and goes on with the others, whoever asks later gets it at
  once, for as long as the server runs. So the second session against the same server does not measure the model:
  `quest.py session` starts a server of its own, and says so when it finds one already running.
- With `--host 0.0.0.0` the server is reachable by the other devices on the network (for the Quest); the port also has
  to be opened in the Windows firewall.

| Endpoint | What it does |
|---|---|
| `GET /health` | server status, loaded backend and model |
| `POST /reconstruct?format=xyz&object_id=...` | body = little-endian float32 points (N×3, or N×6 with `format=xyzn`) → `.glb` |
| `POST /reconstruct?format=sketch&object_id=...` | body = a sketch (PNG; MeshPad, MeshInPainting, the mock) → `.glb` |
| `...&stream=1` | either of the two: the tokens while the mesh is generated (section 9.3b) |
| `...&room=...` | the mesh is shared only with the requests that say the same room (section 9.3i): for measures |
| `POST /condition?object_id=...` | body = a sketch: what the encoder makes of it, for a model on the headset (MeshPad and MeshInPainting with `--batch`, section 9.3c) |
| `POST /help?client=...&state=on\|off\|done` | the headset that sent the request with `&client=...` is making that object by itself, has stopped, or has finished it (MeshInPainting with `--batch`, section 9.3j) |
| `GET /shapes` | clouds stored on the server (`data/inputs/manifest.json`) |
| `GET /shapes/{name}/points?points=2048` | points of a cloud stored on the Edge ("the scene lives on the Edge" scenario) |
| `GET /shapes/{name}/mesh?points=2048` | mesh reconstructed from a cloud stored on the Edge |

Response headers, in milliseconds: `X-Queue-Ms`, `X-Preprocess-Ms`, `X-Inference-Ms`, `X-Postprocess-Ms`,
`X-Export-Ms`, `X-Server-Ms` (total on the server side). The client computes network + HTTP overhead as
`round trip − X-Server-Ms`. Every request is also logged in `benchmarks/results/tmp/edge_requests.csv`
(unversioned folder), with the address it came from (`client`: `127.0.0.1` for the editor and for the headset over
cable, the headset's address over Wi-Fi). A log with the columns of an earlier version is renamed
(`edge_requests_old_<date>.csv`) instead of being mixed with the new rows.

**Accuracy.** If the object is one of the scene's (`--scene`, default `demo_room`), the server compares the mesh with
the original one, that is with the dense cloud that `build_scene.py` sampled from it
(`data/scenes/<scene>/<id>_ref.npy`, same frame as the points and the mesh): F-score at 1% of the diagonal, precision
(the mesh does not invent parts), recall (it does not forget any), Chamfer-L2. They go into the `X-FScore`,
`X-Precision`, `X-Recall`, `X-Chamfer-L2` headers and into the log; `X-Quality-Ms` is the time of the computation
(50-350 ms, it grows with the triangles), **included** in `X-Server-Ms`: subtract it to get the latency of the
reconstruction alone. The reference clouds are not versioned: on another PC (the lab's) they must be generated with
`python data/scenes/build_scene.py`, otherwise the server says so and skips the measurement. With the mock, the convex
hull acts as a minimum baseline: F-score 1.00 on the sphere and 0.98 on the box (convex), 0.39 on the bunny, 0.31 on
the wand, 0.26 on the doll, 0.16 on the cat. `/health` also gives `typical_s` (median server time over the latest
meshes; with the mock, its delay) and `budget_s` (time limit, 0 = none), which the app uses to estimate the time left.

**Unity client** (`unity/OnDemandMeshVR/Assets/Scripts/`): the multi-object scene described below. For every mesh
received, Unity's Console reports the KB sent and received, the round trip split into server time and network time, and
the loading time of the `.glb`; the same measurements go into `edge_timings.csv`, in
`Application.persistentDataPath` (the path is printed in the Console at the first request). The `/shapes/...` endpoints
(clouds stored on the Edge) are not used by the app: they remain for the optional experiment "the points live on the
Edge".

**Multi-object scene** (`data/scenes/`). A scene starts as meshes arranged in a room: a YAML file lists the shape,
position, rotation and size of each object ([`data/scenes/demo_room.yaml`](data/scenes/demo_room.yaml): 6 objects).
The script, run only once, samples each object into a sparse cloud and writes the description of the scene:

```powershell
python data/scenes/build_scene.py                           # demo_room: 6 objects x 2048 points = 144 KB
python data/scenes/build_scene.py --points 500              # sparser clouds
```

- In `data/scenes/<name>/` (unversioned): `scene.json`, one `<id>.xyz` cloud per object and one dense reference cloud
  `<id>_ref.npy` for the quality metrics.
- `scene.json` and the `.xyz` clouds are copied into `unity/OnDemandMeshVR/Assets/StreamingAssets/Scenes/<name>/`.
- The points of each object are in its **local frame** (shape centred, longest side 1): they are what the headset keeps
  and sends. Position, rotation and scale, as in a glTF node, place it in the room. So the mesh that comes back from
  the Edge, also local, positions itself.
- Frame: glTF (right-handed, +Y up, metres). Unity converts it as glTFast does for every `.glb`: position
  `(-x, y, z)`, rotation `(x, -y, -z, w)`. This is why an object with positive x in the YAML appears on the left in
  Unity.

In Unity: create an empty GameObject at position `(0, 0, 0)`, add the **Point Cloud Scene** component
(`PointCloudScene.cs`) and assign `MeshGrey` to *Mesh Material*. On Play it creates one object for each element of the
scene and draws its cloud as **points** (placeholder): small squares facing the camera, colour and diameter in
*Point Color* and *Point Size*. With *Gizmos* on, the box of each object shows its state: grey = points out of view,
light blue = in view and waiting, yellow = request in progress, green = mesh shown, red = error (it will be requested
again), magenta = error, not requested again.

*Mode* chooses the behaviour:

| Mode | What it does |
|---|---|
| `OnDemand` (default) | every *Check Interval Seconds* (0.1 s) it checks which objects are in the camera's field of view; it asks the Edge only for those without a mesh, one at a time (up to N at a time with a `--batch N` server, sections 9.3, 9.3b and 9.3e), **the one closest to the centre of the view first** (*Queue Order* = `CenterOfView`; with `Nearest`, the nearest first), and replaces the points with the mesh. A failed object is requested again only if that can help: server unreachable (when it comes back) or temporary error (a pause that doubles at each error, at most 5 minutes). Those the server gave up on because of the time limit (504) or refused (4xx, for example `--objects`) stay as points. A mesh that stays out of view for *Release After Seconds* (3 s) is removed and the object goes back to points. With *Cache Meshes* the `.glb` received stays in memory: when the object comes back into view it reappears at once, with no new request and without waiting for those in progress to the Edge. The measured wait starts when the object enters the view without a mesh and is not reset if it briefly leaves and comes back, nor while its request is in progress |
| `ReconstructAllOnStart` | requests all objects at start, nearest first, without looking at the field of view |
| `Manual` | nothing automatic: the component's menu is used |

Other parameters: *View Margin* (widens the field-of-view check, so the request starts a little earlier),
*Max Distance* (beyond this distance objects stay as points), *Retry After Seconds* (first pause after a temporary
error), *Warm Up Mesh Loading* (at start it loads and draws once, invisibly, a tiny mesh made by the server's
exporter, `WarmUpMesh.cs`: so the first real mesh does not pay for glTFast's startup and the shader preparation). From
the component's ⋮ menu: *Reconstruct all objects*, *Remove all meshes*, *Retry failed objects*,
*Print memory report* (objects in view, meshes shown and their triangles, memory of the points and of the cache).

In the headset a small **status panel** is in front of the user, below the line of sight (`StatusPanel.cs`). On top who is working: the edge server and the headset (amber = it is making
meshes; both in the split), the link between them (its dots run while something is coming, a red cross when the server is lost) and the server's lamp: online,
starting, offline, or not used when the headset works alone. Below, one tile for every object of the room, always the same one: grey = waiting (its sketch, or some of its
points), amber = being made, with the mesh growing over the sketch, a bar and the seconds left; light = finished; red = failed. However many objects are made together the
panel keeps its size. At the bottom tokens per second with their last 12 seconds, the model, the temperature of the headset's battery; an error takes their place. With nothing being made
it folds down to the line on top. It is fixed to the head, as the first panel was. It draws the room's own meshes and sketches, without
copies or lights. The time left is estimated from the time the same object took the last time with the same model (remembered
by the app between launches); if it has never been requested, the server's typical time. Above each object with a mesh
a **label** appears (*Show Object Labels*, `ObjectLabel.cs`) with model, triangles, time and the accuracy measured by
the server (F-score, Chamfer, precision, recall); it always faces the viewer and has the same apparent size near and
far.

Every time a mesh appears, the Console prints **how long it has been since the object entered the view** (the perceived
latency), how much of that time the object waited for its turn and whether the mesh comes from the Edge or from the
cache. The same measurements go into `ondemand_events.csv`, next to `edge_timings.csv` in
`Application.persistentDataPath`. When the server streams the mesh (section 9.3b) both files also have the time of the
**first piece** (`first_ms` from the request, `visible_to_first_ms` from entering the view; equal to the mesh's when it
comes whole), and the Console a line `[Progress] chair_01: first piece after 0.2 s`. A file written by an older app has
other columns: it is put aside as `*_old.csv`.

If *Point Material* is empty the component creates at runtime a `Universal Render Pipeline/Particles/Unlit` material:
fine in the editor, but for a headset build it is better to assign a material, because Unity may leave unused shaders
out of the build.

**On the Quest** (developer mode on and USB debugging authorised inside the headset): the same app runs on the headset.
The `StreamingAssets` files are also read from inside the `.apk`, the status panel shows who is working, what is being made,
meshes and fps, and the materials of the points and of the panel are in `Assets/Resources` so they always end up in the
build. In Unity, **Tools → Quest → Prepare and build APK** (`Assets/Editor/QuestBuild.cs`) applies the Quest settings
(minimum API 29, Internet, IL2CPP/ARM64, simulator `EditorOnly`) and builds
`unity/OnDemandMeshVR/Builds/OnDemandMeshVR.apk`, with no need for the headset. For the rest there is
`EdgeControl.exe` (section 8.1) or, from a terminal and on any system, `tools/quest/quest.py`, which uses Unity's
`adb`:

| Command (`python tools/quest/quest.py ...`) | What it does | In EdgeControl |
|---|---|---|
| `check` | headset connected and authorised? Android recent enough? app installed? | Visore → Controllo completo |
| `install --run` | installs `Builds\OnDemandMeshVR.apk` (built by Unity) on the headset and starts it | Visore → Installa e avvia |
| `start`, `start --restart` | opens the app (closing it first), the way a session does | Visore → Avvia, Riavvia |
| `usb --serve` | the headset reaches the server **through the cable** (`adb reverse`), then starts the server | Sessione → Server Edge, Cavo USB, Avvia solo il server |
| `wifi --serve` | writes the PC's network address on the headset (`edge_server.txt` in the app's data, read at start: no rebuild needed) and starts the server reachable over Wi-Fi; the address is the PC's one on the headset's Wi-Fi network (asked over the cable: a VPN may own the default route), `--ip` chooses another | Sessione → Server Edge, Wi-Fi, Avvia solo il server |
| `logs` | the Console of the app on the headset, live | Visore → Log Unity dal vivo |
| `pull` | copies the timing CSVs from the headset to `benchmarks/results/quest/<date_time>/` | Visore or Risultati → Copia i CSV |
| `session usb` / `session wifi` | a complete measured session: the app updated when the headset has another build than this folder's, link, server with its own log, app restart, fps recorded from the headset; on Enter it copies everything to `benchmarks/results/quest/<date_time>_usb` (or `_wifi`) and writes `summary.md` | Sessione → Server Edge, Avvia sessione, then Termina e salva |

Server options are passed with `--server-args`, for example
`quest.py wifi --serve --server-args "--backend model --model meshanything --time-budget-s 300 --objects box_01"`.
The summary can be regenerated, for old folders too, with
`python -m benchmarks.quest_report benchmarks/results/quest/<folder>` (EdgeControl: Risultati → Rigenera il riassunto).

Practical notes for sessions:
- the cable stays connected in the Wi-Fi session too: it carries only the fps log, the requests go over Wi-Fi;
- to finish, **always «Termina e salva»** (end and save; from a terminal: Enter), never «Interrompi» (stop) or the X:
  this is the only way the results are saved. Taking the headset off first is also fine: only the fps of the last
  seconds are lost (in standby nothing is drawn);
- during a session the headset's wear sensor is off (`adb shell am broadcast -a com.oculus.vrpowermanager.prox_close`):
  put down facing the objects, it keeps running and generating; «Termina e salva» turns it back on (`automation_disable`;
  after «Termina senza salvare» a reboot of the headset does it). The console prints every object completed, with a
  count (`[3 done]`);
- open the app from here, not with `adb` or `monkey`. Unity counts the cores once, as the app starts, and an app opened
  while the headset sleeps may be left with one job thread: with a model on the headset the frames then wait behind it,
  15-23 fps instead of 72 on the Quest 2 (23 December 2026). So `quest.py` wakes the headset, closes the error window of
  another app (it keeps every app from opening), gives Unity the number of threads (`-job-worker-count`, from the
  headset's own cores) and looks at what the app got: it is in `session.json` (`app`) and in the summary, with a warning
  when it was one thread;
- «anche senza guardarli» (Sessione, «Visore da solo», also with «Encoding» Edge; `quest.py ondevice push|session device
  --all-objects`, `session wifi|usb --split --all-objects`, ondevice.json `all_objects`): the headset generates every object
  one after the other, in view or not, so it can rest on a table and two headsets get the objects in the same order;
  the times «from entering the view» then start when the room opens (the summary says so), the generation times are the same;
- for a real model: «Modello generativo» (generative model), MeshAnything V2, give up after 300 s, the box only. On the
  GT 1030 MeshAnything V2 reconstructs the box in about 70 s and does not finish the other shapes in 5 minutes;
  `--objects` («Solo questi», only these) refuses the other objects at once, instead of spending 5 minutes on each
  before giving up;
- Wi-Fi: the first time Windows Defender asks for access, allow it on **private networks**, and the PC's network must
  be *private* (*Settings → Network & internet → Wi-Fi*); test from a phone: `http://<PC IP>:8000/health`;
- the PC's clock may be off by a few seconds: the session measures the difference with the headset and the summary
  corrects it (it warns if it changes during the session);
- the faulty thumbstick is not needed: on the headset the app turns off stick locomotion (*Disable Stick Locomotion*),
  you move by walking.

Limits of the prototype:
- the measurements on the Unity side refer to the device it runs on: the PC in the editor, the Quest in the build;
- the Unity project allows unencrypted HTTP (*Allow downloads over HTTP* = *Always allowed*): acceptable on a local
  lab network, not for a published app.

### 8.1 EdgeControl: the control panel (Windows)

**`EdgeControl.exe`**, in the project folder, brings into one window what the `.bat` files used to do: double-click it
and choose what to do. It needs no installation (it uses the .NET Framework 4.8 included in Windows 10/11) and opens no
terminals: it runs the project's own scripts (`python -m edge.server`, `tools/quest/quest.py`, `tools/setup_pc.py`)
and shows their output in the log at the bottom. Since 8 December it is built around the measured session (design:
`docs/superpowers/specs/2026-12-07-edgecontrol-redesign-design.md`); on a laptop screen it opens maximized.

- **On the left** (the arrow at its top, or F9, folds it to a strip of lamps and gives the space to the page): four pages, each with a lamp and two lines of live state (green = on or connected,
  blinking amber = starting, red = fault, grey = off): **Sessione** (what a session would run, or how far the running
  one is: «3 di 6 pronte, 01:42»; the server when it is on), **Visore** (headset: cable, battery, app), **Risultati**
  (saved sessions) and **Strumenti** (this PC: network address, GPU memory and usage). Green buttons start something,
  red ones stop it.
- **Sessione** (session), before starting: one row of keys at the top, «Dove gira il modello» (where the model runs:
  «Server Edge» or «Visore da solo», the headset by itself), «Modello» (MeshPad, MeshInPainting, FastMesh,
  MeshAnything V2; on the Edge also «Altro…»: TreeMeshGPT, a classical method, the mock) and «Calcolo» (headset: CPU
  or GPU, fp32 or fp16) or «Collegamento» (Edge: Wi-Fi, USB cable, the Unity simulator on this PC). On the left **the
  room seen from above**, with each object drawn from its own points: a click chooses an object or leaves it out
  («tutti», «nessuno»), the chosen ones in ink. On the right the options of the place (headset: «Limite per mesh» in seconds and
  tokens, for MeshPad and MeshInPainting «Encoding» on the headset or on the Edge (9.3d), when the sketches or the clouds are encoded, speculator, synchronous readback, «anche senza guardarli» =
  `--all-objects`, the package on the PC and on the headset; Edge: «Limite per mesh» in seconds and tokens, «Oggetti» «Insieme» fino a N or «Uno alla volta»
  for MeshPad, MeshInPainting and MeshAnything V2 = `--batch N` (on with 8 for the last two), «Quelli in più» for MeshInPainting: «Iniziano subito» or
  «Aspettano un posto» (= `--no-turns`, 9.3g; back to the first when the window is closed), «Se cade l'Edge»: «Continua il visore» (= `--reserve`, 9.3c) or «Si aspetta», «Se è pieno»: «Aiuta il visore» (= `--help-from-headset`, 9.3j; with the reserve) or «Si aspetta», «Spegni l'Edge» = `--edge-off-after`, «Altri visori» = `--simulated N`:
  simulated headsets that share the Edge with the real one (9.3f; back to 0 when the window is closed), the method of the classical
  reconstruction, the mock's wait, «Server» = this PC or another one through SSH (section 7, way 3), and «Avanzate»: port, device, precision, variant, accuracy, saving the meshes, other
  server options, «Copia il comando», «API») and the **forecast**: for each chosen object the time of the last saved
  session with the same model in the same place.
  «Avvia sessione» starts `quest.py session device` (headset: packages the model on this PC if needed, copies what is
  missing, writes the settings) or `quest.py session usb|wifi` (Edge: starts the server with its log in the session's
  folder); on the Edge «Avvia solo il server» starts the server alone (the simulator, free use) and becomes «Ferma il
  server». A headset connected by cable aligns «Visore da solo» to the settings it runs.
- **Sessione**, during: the row is locked, «Annulla» (end without saving: the session's folder is deleted, after a
  confirmation) and the red «Termina e salva» (sends the Enter: quest.py copies the results and writes the summary).
  The room shows the state of each object: in queue, **being generated** (amber, with a ring that fills against the last
  time), ready (green, drawn with its own mesh, seconds and F-score next to it), failed. On the right the object being
  generated with big numbers (seconds, tokens, tokens/s, ms per step; on the Edge the server's steps, or, when it makes
  several together, «sedia e altri 7»: the one waiting longest, how many, and the time to the first piece), a bar against
  the last time, the headset's traces of the last 3 minutes like a chart recorder (fps against 72, CPU and GPU; on the Edge
  also this PC's GPU), temperature, free memory, battery, the app's memory, and the **meshes ready** with a shaded 3D
  preview, time, tokens and F-score. «il visore non risponde» (the headset does not answer) when no frame-rate sample
  arrives for 10 s. With an APK older than 8 December the object being generated shows only its seconds.
- **Sessione**, after: the summary (ready out of chosen, total time = the seconds in which at least one mesh was being
  made, median per object, first piece when the Edge streamed the meshes, median fps while generating)
  with «Apri in Risultati» and «Nuova sessione»; the room keeps the meshes. Closing the app during a session asks
  whether to end and save it first.
- **Visore** (headset): the headset at a glance (battery, temperature, free memory, free space; the app's fps during a
  session), connection, app installed and when (it warns when the APK on the PC is newer), the server address the app
  uses (or «genera da sola» when a model runs on the headset), USB tunnel, **Modelli sul visore** (the packages copied,
  with their size, the one the app runs lit in green); on the right «Installa e avvia», start / restart / close the
  app, where the app looks for the server (this PC's Wi-Fi, USB cable, another PC), «Controllo completo», live Unity
  log, CSV copy, «Togli i modelli dal visore».
- **Risultati** (results): the folders of `benchmarks/results/quest` with date, place and model, filtered by model,
  place, objects and day; the selected session **drawn**: what ran where, the same numbers, one row per object (preview,
  time as a bar with a tick where its first piece appeared, tokens or the server's steps, F-score) and the app's fps over
  the session with the generation spans shaded; «con altri N visori simulati» when the Edge was shared (such a session makes no
  forecast). **Ticking two sessions** shows their comparison object by object (the two times, how many times slower, the two
  F-scores), e.g. CPU against GPU. Sessions saved before 7 December have no `summary.json`: they are read from their
  CSVs and the F-score shows «–» until «Rigenera il riassunto». Also: open the folder, open `summary.md`, «Cancella»
  (the ticked folders go to the Windows Recycle Bin, after a confirmation), CSV copy.
- **Strumenti** (tools): «Prepara / controlla il PC» (`tools/setup_pc.py`) as its six steps, each with a lamp that
  follows the run (Python environment, PyTorch and packages, models and weights, adb, clouds and scene, tests; the last
  run is remembered), with its options and the weights from another folder, «Esporta i pesi», other project commands
  (tests, test scene, clouds, models, classical methods, requirement tables, GPU status) and shortcuts (folder, README,
  project status, server API, server log, Unity project).
- **Log** (at the bottom): closed it is one dark line with the last thing that happened (red when it went wrong) and
  the number of lines; a click opens the console of before: tabs for the server, the **requests** received by the server
  (time, object, outcome, duration, triangles, F-score, where from), the session, the headset log and the other
  commands; «Interrompi» stops the process and everything it started. In the bottom line you answer the running process
  or, if there is none, type any command, run in the project folder with the `.venv` active (up/down arrows: previous
  commands). Dragging the dark line resizes it.
- Closing the app also stops, after a confirmation, the processes it started (even if the app closed because of an
  error: no server stays on in hiding). The choices are remembered
  (`%LOCALAPPDATA%\ondemand-mesh-vr\EdgeControl.ini`; the keys of the old Server and «Modello sul visore» pages are
  kept); a second double click brings the already open one to the front (each copy of the project has its own window, with
  the folder's name in the title).

| Before (removed files) | In EdgeControl |
|---|---|
| `tools\edge\start_edge_server.bat` | Sessione: Server Edge, Altro… Finto, Simulatore, Avvia solo il server |
| `tools\edge\start_model_server.bat` | Sessione: Server Edge, the model, Simulatore, objects in the room, Avvia solo il server |
| `tools\quest\server_usb.bat`, `server_wifi.bat` | Sessione: Server Edge, Cavo USB / Wi-Fi, Avvia solo il server |
| `tools\quest\server_wifi_model.bat` | Sessione: Server Edge, the model, Wi-Fi, objects in the room, Avvia solo il server |
| `tools\quest\session_usb.bat`, `session_wifi.bat` | Sessione: Avvia sessione, then Termina e salva |
| `tools\quest\check_headset.bat` | Visore: Controllo completo (the essential state is always on the left) |
| `tools\quest\install_app.bat` | Visore: Installa e avvia |
| `tools\quest\show_logs.bat` | Visore: Log Unity dal vivo |
| `tools\quest\pull_results.bat` | Visore or Risultati: Copia i CSV |
| `setup_pc.bat` (and `setup_pc.sh`, `tools/edge/*.sh`) | Strumenti: Prepara / controlla il PC |

Sources in `tools/control/src/*.cs` (C# for .NET Framework 4.8, Windows Forms, everything drawn with GDI+: no
library to install). After a change, `python tools/control/build.py` rebuilds `EdgeControl.exe` in a few seconds, with
the C# compiler of the .NET SDK or the one inside Unity; `tests/test_control_app.py` checks that the exe matches the
sources and that the options it passes really exist in the scripts, and `tests/test_control_selftest.py` runs
`EdgeControl.exe --selftest <report>`: the panel's own checks without a window (key switches, traces, mesh files and
previews, the room, the live session data, the session's command lines, the forecast, the adb parsing, the results, the
setup steps). `EdgeControl.exe --snapshot <folder>` saves an image of each page (plus the log open on the requests and
the comparison of two MeshInPainting sessions) and exits; with `--replay <session folder> [fraction]` the Sessione page
shows that saved headset session as it was at that fraction of it (above 1: after it), e.g.
`EdgeControl.exe --snapshot shots --replay benchmarks\results\quest\20261204_152416_device 0.49`. With `--settings <folder>`
the images are taken with the choices of that folder's `EdgeControl.ini`, not the user's.
`EdgeControl.exe --icon tools\control\EdgeControl.ico` redraws the icon from the logo drawing in the sources.

The live view reads only what the session writes: `quest.py session` turns the app's `[Progress]` lines into
`events.jsonl` in the session's folder (requested, generating every second with tokens and steps, done, failed; on the
headset each OBJ is copied as soon as it is done, with its F-score), VrApi's frame rate goes to `fps.csv`, the server's
`/health` says what it is generating (`current`: object, seconds, steps) and `quest_report` writes `summary.json` next
to `summary.md` (the same numbers, for the Risultati page).

### Another headset, labels and the table of measures

`python tools/quest/quest.py prepare` (EdgeControl: Visore, «Prepara il visore») installs the app and copies every
model packaged on this PC to the connected headset; `--pc-only` only says what is ready. A session takes a label
(`session ... --label "..."`, the «Etichetta» field of the Sessione page), stored in `session.json` and the summaries.
`python -m benchmarks.measures` (Risultati, «Esporta misure»; also run at the end of every session) writes
`benchmarks/results/misure.csv`: one row per object per session, failed ones included.

## 9. MeshPad: from sketch to mesh

[MeshPad](https://derkleineli.github.io/meshpad/) (TU Munich with AUDI, ICCV 2025) generates an "artist-like" mesh
from a sketch: a 224×224 image with the object's edges in black on white. It is made of an image encoder (NVIDIA's
RADIO v2.5-H, 652 million parameters), the same autoregressive decoder as MeshAnything V2 (OPT-350M) and a
*speculator* that, along with the first coordinate of each vertex, guesses the other two. Analysis in
`docs/stato_progetto.md`, section 0.1; results in section 0.2.

```powershell
python models/setup_models.py --models meshpad      # code (4 repos at pinned commits) and weights: 4.1 GB
python models/test_meshpad.py                       # the six scene objects, on the GPU if there is one
python models/test_meshpad.py --shapes box tmg_cat --seeds 0 1 2 --time-budget-s 120
python models/test_meshpad.py --images sketch.png   # any image: dark strokes on a light background
python -m edge.server --backend model --model meshpad --time-budget-s 120
```

- **Sketches**: `models/mesh_wrappers/sketch.py` draws them as the authors do (Canny on the depth and normal images of
  the mesh; default view azimuth 45°, elevation 30°), with Open3D ray casting instead of OpenGL. A black-and-white PNG
  weighs 1-2 KB.
- **On this PC** (2 GB GT 1030, about 0.8 of which taken by Windows and the apps): the decoder goes on the GPU in fp16
  (about 0.7 GB); RADIO stays on the CPU (`--encoder-device auto`: CPU if the GPU has less than 6 GB), stored in fp16
  and computed in fp32 one block at a time. The model is built "empty" and filled directly from `addition.pth`: loading
  takes a few seconds.
- **Generation is sampled** as in the authors' demo (top-k 10, top-p 0.8, temperature 0.5): different seeds give
  different meshes (`--seeds`); `--greedy` for deterministic decoding.
- **Accuracy**: against the dense cloud of the original mesh, both as it came out and after the best rotation about the
  vertical axis (MeshPad decides by itself where an object's "front" is). Results in
  `benchmarks/results/meshpad_<date>/summary.md`, with the sketches and the `.glb` meshes.
- **Server**: `POST /reconstruct?format=sketch` with the PNG in the body; the mesh comes back in the object's local
  frame (box centred, longest side 1, +Y up). The mock backend answers with a unit cube, to try the protocol without a
  model. If a sampled sequence does not decode, the server tries again with the next seed (up to 3 times, within
  `--time-budget-s`).
- **Environment**: MeshPad requires transformers 4.47 (previously 4.43). It is updated in `requirements.txt` and
  verified with the tests and with the mock mode of the other three models. flash-attn is not needed (same SDPA shim).

### 9.1 MeshPad on the headset, with the Edge server

Since 18 November the test scene (`data/scenes/demo_room.yaml`) has six objects suited to MeshPad: the box in front and
five low-poly pieces of furniture from Kenney's Furniture Pack (CC0 licence, in `data/models/kenney_furniture/`):
chair, table, bookcase, floor lamp, bench. For each object `build_scene.py` writes, besides the cloud, the **sketch**
(`<id>_sketch.png`, 0.5-1.6 KB) and copies it into the app. In the app every object without a mesh shows its sketch on
a white card as large as the object, turned towards the viewer; when it enters the view the app sends the PNG to the
server (`format=sketch`) and replaces the card with the mesh. It chooses by itself what to send: the server says in
`/health` whether it takes sketches (MeshPad), points (the other models, the classical methods) or both (the mock,
which answers sketches with a cube). In the Inspector,
`PointCloudScene` → **Input** (Auto, Points, Sketch) forces it.

1. **Server**: EdgeControl, Sessione page, «Server Edge», «Wi-Fi» (or «Cavo USB»), model **MeshPad**, limit 120 s,
   then «Avvia solo il server» (or «Avvia sessione» to record everything). From a terminal:
   `python tools\quest\quest.py wifi --serve --server-args "--backend model --model meshpad --time-budget-s 120"`.
   The server starts in about 16 s.
2. **App**: it must be rebuilt once (new scene and new code): in Unity **Tools → Quest → Prepare and build APK**,
   or, with the editor closed, from a terminal:
   `& "C:\Program Files\Unity\Hub\Editor\6000.3.26f1\Editor\Unity.exe" -batchmode -quit -projectPath unity\OnDemandMeshVR -buildTarget Android -executeMethod QuestBuild.BuildFromCommandLine -logFile build.log`.
   Then EdgeControl, Visore page, «Installa e avvia».
3. **In the headset**: the box in front arrives in about 7 s; then, as you turn around, one object at a time (on the
   GT 1030 about 10-30 s each: the lamp is the fastest, the bookcase the slowest). The meshes stay in memory: when you
   look at an object again, it reappears at once.

### 9.2 MeshPad running *on* the headset, with no server

The app can generate the meshes **by itself, on the Quest**, with no server: it runs MeshPad with **Sentis**, Unity's
inference library (`com.unity.ai.inference`, already in the project). It serves to measure how much performance drops
compared with the Edge. MeshPad first; since 29 November also MeshAnything V2, from the points (section 9.4). FastMesh
and TreeMeshGPT have different architectures and are not ported yet.

**How it works.**
1. On the PC `models/export_ondevice.py` writes a **package** in `checkpoints/ondevice/meshpad/` (1.84 GB): MeshPad's
   weights in safetensors files, with their values unchanged (fp16 as in the checkpoint), with the matrices already
   transposed and RADIO's fixed parts computed once (positions for 224×224, initial tokens).
2. `quest.py ondevice push` copies it to the headset (`<app data>/ondevice/meshpad/`, changed files only) and writes
   `ondevice.json` with the chosen settings; `quest.py session device` does the same with its own options before
   measuring. At start the app reads it: if it is there, it does not look for the server. Every command that points the
   app at a server (`usb`, `wifi`, `session usb|wifi`) removes `ondevice.json` (the model files stay) and, if the app
   was generating by itself, restarts it: after a test on the headset nothing has to be switched back by hand.
3. The app builds the networks in C# (`Assets/Scripts/OnDevice/`): RADIO encoder, OPT-350M decoder with the key/value
   cache written in place by a compute shader, speculator, sampling and token decoding as in MeshPad. The weights go
   straight to the headset's GPU, one tensor at a time (never two copies in memory).
4. The rest is as with the Edge: one object at a time when it enters the view, cache, labels, the status panel
   (the mesh growing in its tile and tokens/s during generation). Every mesh is saved in `ondevice_meshes/` (OBJ) and
   every attempt in `ondevice_timings.csv`; the session summary computes their accuracy **on the PC**, with the same
   code as the server.

**Verified on this PC** (24 November, GT 1030, Sentis GPU): the Python reference implementation of the package gives
the same tokens as the original MeshPad (`export_ondevice.py --check`), and the C# code gives the same tokens as the
reference, both deterministically and when sampling with the same seed (self-test, below). It was **then measured on
the Quest 2**: the sessions are in `benchmarks/results/quest/*_device`, each with its `summary.md`.

**From EdgeControl**, page **Sessione**, «Visore da solo»: choose how to run it, then «Avvia sessione» (it copies what is missing,
the first time a couple of minutes for 1.9 GB over the cable, and writes the page's settings), look at the objects,
«Termina e salva». (`quest.py ondevice push` copies in advance and makes the app generate by itself without a session.) To
go back to the Edge nothing is needed: a session or the server started for the Quest with «Server Edge» bring the app
back to the server by themselves (the files stay on the headset); «Togli i modelli dal visore» (Visore page) deletes
them. The new APK
is required (section 9.1, point 2).

| Option | Choices | What changes |
|---|---|---|
| «Decoder», «Encoder» | CPU, GPU | where each of the two runs; choosing the model sets both to the faster one (since 23 December, section 9.9), and either can be changed. The GPU is also the one that draws the scene |
| «pesi» (weights) | fp16, fp32 | decoder in memory: 0.7 GB converted at every use, or 1.4 GB with no conversions (faster) |
| «Schizzi» (sketches) | on the headset at start, on the headset at each request, computed on the PC | at start: the encoder (1.2 GB) encodes all the sketches and is then freed; at each request: it stays in memory and the time per object includes it; on the PC: no encoder on the headset |
| «speculatore» (speculator) | yes, no | about 2.7 tokens per step instead of 1 |
| «lettura sincrona» (synchronous readback) | yes, no | waits for the GPU without yielding the frame: faster, lower fps |
| «Limiti» (limits) | 300 s, 4000 tokens | of one mesh (MeshPad allows up to 10083 tokens; the cache grows by 0.19 MB per token) |
| «Quali oggetti» (which objects) | all, only these | like the server's `--objects`: the others stay as sketches (and are not encoded at start). For the first test the box is enough: on the headset each object can take minutes |

```powershell
python models\export_ondevice.py                    # package (once, about 30 s); --scene demo_room for "computed on the PC"
python models\export_ondevice.py --check            # reference against the original MeshPad (CPU, a few minutes)
python tools\quest\quest.py ondevice push --backend gpu --precision fp16 --encoder start --objects box_01
python tools\quest\quest.py session device --backend cpu --precision fp32   # copy, set up and measure, no server
python tools\quest\quest.py ondevice off            # only go back to the Edge (usb, wifi and session usb|wifi do it themselves)
```

The encoder can also stay on the Edge, and the headset only generate: section 9.3d.

**Self-test of the C# code** (with the Unity editor closed; exit code 0 = passed), against the data written by
`export_ondevice.py --fixtures`:

```powershell
& "C:\Program Files\Unity\Hub\Editor\6000.3.26f1\Editor\Unity.exe" -batchmode -projectPath unity\OnDemandMeshVR -executeMethod OnDeviceSelfTest.RunFromCommandLine -logFile selftest.log
```

Options: `-ondeviceBackend cpu`, `-ondevicePrecision fp32`, `-ondeviceParts decoder`.
`OnDeviceSelfTest.ReconstructFromCommandLine` instead runs the app's whole path (loading, generation, CSV and OBJ in
`%USERPROFILE%\AppData\LocalLow\DefaultCompany\OnDemandMeshVR`). In the editor, in Play mode: `PointCloudScene` →
**On Device In Editor** generates the meshes on the PC with the package in `checkpoints`.

### 9.3 Several objects together on the Edge

One decoder pass that advances six objects costs much less than six separate passes (the same 0.7 GB of weights are
read once), so generating the objects in view together gets the whole set ready much sooner, although each single
object advances more slowly. `models/mesh_wrappers/meshpad_batch.py` does it with the same algorithm as the headset:
each object has its own seed and sampling, and in fp32 it receives exactly the tokens it would get alone (tests). On
the GPU in fp16 the order of the sums changes with the number of objects, and now and then a near-tie goes the other
way (the bookcase at token 11): from there on it is another sample of the same model.

- **Decoder-only measurement**: `python models/test_meshpad_batch.py` (the six scene objects one at a time, in groups
  of 2, 3 and all together; `--groups`, `--device`, `--dtype`). On the GT 1030, the whole scene: 102 s one at a time,
  44 s all together. Results in `benchmarks/results/meshpad_batch_<date>/`.
- **Server**: `python -m edge.server --backend model --model meshpad --batch 3` (EdgeControl: Server, «Modello
  generativo» MeshPad, «insieme, fino a 3 oggetti»). A request that arrives while others are being generated joins
  them at the next pass, up to N; the others wait for a place. It uses the package of `export_ondevice.py` (if missing
  it writes it at start), the encoder one sketch at a time, on the GPU when it has 6 GB or more (`--encoder-device auto`), else on the CPU (meanwhile the GPU carries on with the others)
  and the decoder on the GPU in fp16. `/health` says `max_batch`; the `X-Batch-Mean` / `X-Batch-Max` headers and the
  `batch_mean` / `batch_max` log columns say how many objects each one was generated with (itself included). Without
  `--batch` the server stays as before (one object at a time). With the mock, `--batch N` accepts N requests at once
  (to try the app without a model).
- **The mesh grows in the headset** here too (18 December): with `--batch` the tokens are sent after every pass, with the
  same lines as MeshInPainting's server (section 9.3b) and the same app. MeshPad samples, and about 1 sequence in 70 does not
  decode: pieces already shown cannot be taken back, so that request ends with a 503, the app goes back to the sketch and
  asks again after 10 s, and the server starts that sketch from its next attempt. The first line says the seed of the
  attempt, `{"start": {"seed": n}}`. Since 22 December the headset can go on when this server is lost (9.3c), and it can
  generate from this server's encodings (9.3d).
- **App**: it still asks only for the objects in view, but keeps up to `max_batch` requests open at once (just one with
  a server without `--batch` or with the model on the headset). Panel: «Edge, N together», the objects being made in amber; label above the object: «with K others». In the session summary, the «Insieme» (together) and «Attesa»
  (wait) columns.
- **Test on the PC** (GT 1030, the six sketches sent to the server together, encoder included): all ready after
  104.7 s one at a time, 66.4 s with `--batch 3`, 59.6 s with `--batch 6`, with the same meshes. The encoder on the CPU
  (2.2 s per sketch) lets the objects enter the group one at a time.

To try it on the headset: Visore, «Installa e avvia» (new APK); Sessione, «Server Edge», MeshPad with «insieme fino a
3 oggetti», «tutti» in the room, then «Avvia sessione» (if the headset was generating by itself, the session brings it
back to the server). For the comparison, run the same session with the box **ticked and the number set to 1** (`--batch 1`), taking
the same tour of the room. With the box unticked the server uses MeshPad's original generation, which samples
differently: the meshes have a different number of tokens and the times per object cannot be compared.

**On the Quest 2** (26 November, Wi-Fi, server on the GT 1030, all six objects):

| | `--batch 3` | `--batch 1` |
|---|---|---|
| Last mesh, from the first request | 64.5 s | 113.7 s |
| Decoder passes per second (summed over the objects) | 23.5 | 14.6 |
| Headset fps (median) | 72 | 72 |

Four meshes out of six are identical; with `--batch 3` the chair (217 triangles instead of 219, F 0.53 against 0.54)
and the bookcase (182 instead of 188, F **0.27 against 0.65**) took another branch (most likely fp16, see above). The times from
entering the view to the mesh of the two tours **cannot be compared**: with `--batch 3` all objects had been looked at
within 32 s, with `--batch 1` the last one after 98 s, hence with less queueing. Estimate obtained by redoing the first
tour one object at a time (same instants of entering the view, in order of arrival, durations of the `--batch 1`
session): median about 60 s instead of 28.5 s, last mesh about 113 s instead of 64.5 s.

### 9.3b MeshInPainting: several objects per decoder pass (pass engine)

`docs/analisi_svolta.md` found that a decoder pass costs almost the same whatever it carries: it reads every weight and
launches about a thousand small operations. `models/mesh_wrappers/passes.py` therefore puts several objects in each pass
and replays each pass from a CUDA graph, with MeshInPainting `spec_long`'s on-device package in fp32: every object gets
**exactly the tokens of the headset** (`MeshInPaintingReference`), alone or together.

- **Server**: `python -m edge.server --backend model --model meshinpainting --batch 8` (EdgeControl: Sessione, «Server
  Edge», MeshInPainting: «Oggetti»: «Insieme» fino a 8 is on by default for this model, 32 with «PC remoto»: 9.3h). Without `--batch` the server is as
  before. The engine uses the `spec_long` package (written at start if missing; `--variant ss_ctrl` is refused with
  `--batch`), as many rows as the GPU memory holds (fewer than N if other programs fill it: the log says so) and the
  RADIO encoder on the CPU, each sketch encoded once. The app keeps up to `max_batch` requests open.
- **Rows**: each object in the group has its row of the key/value cache, 46 KB per position. On a GPU under 4 GB the rows
  are short, 1280 positions (about 1070 tokens, 56 MB; the 12 objects of `demo_room` take 43 to 885), so that 8 fit next
  to the desktop's own programs; a sequence that outgrows its row is set aside and goes on, with the same tokens, when
  the others have finished, in the same memory laid out as fewer rows of 2048. Larger GPUs have rows of 2048 only.
- **What depends on the sketch only is done before anybody looks**: at start, in the background, the scene's sketches are
  encoded (as with every model, section 8) and the start of their generation (the prefill and the first step) is computed
  and kept, 9.5 MB per sketch, so a request joins the group in 5 ms instead of 250. `/health`: `engine: passes`, `rows`,
  `max_batch` (the requests a client may keep open: twice the rows, since the objects take turns, 9.3g), `graphs`, `conditions`
  (sketches already encoded), `preparing` (the scene's sketches not ready yet).
- **The mesh grows in the headset** (12 December, `"stream": true` in `/health`): `POST
  /reconstruct?format=sketch&stream=1` answers while it generates, one JSON object per line: `{"t": [token ids]}` after
  every pass, `{"wait": n}` after a second of silence, and at the end `{"done": {...}}` (times, tokens, accuracy, and the
  transform that puts the tokens' triangles in the object's frame) or `{"error": ..., "status": ...}`. A client that
  leaves frees its place in the group. Without `stream=1` the answer is the usual `.glb`, so older apps keep working. In
  the app `TokenStream` reads the lines, `StripDecoder` turns the tokens into triangles one at a time (checked against
  MeshPad's detokenizer), `GrowingMesh` adds them to the mesh on screen at most every 100 ms, the sketch stays until the
  first triangle, and at the end the finished mesh, equal to the server's `.glb`, takes its place. A server that gives up
  in the middle (time limit) leaves the pieces received, labelled «incomplete», and the object is not asked for again; a
  server that is lost leaves them too, and the headset goes on from there (9.3c) or, without the reserve, the object is
  asked for again when the server answers (the pieces shown stay: the same tokens come again).
- **Same meshes**: `python models/check_passes.py` (the 12 objects of `demo_room` against the reference on the CPU,
  alone, in a group, from the kept starts, in rows so short that most outgrow them, and paused and taken back all the time):
  12/12 identical on the GT 1030.
- **Measure**: `python -m benchmarks.passes_scene --server-args "--backend model --model meshinpainting --batch 8"
  --every 0` (all at once) or `--every 2` (an object entering the view every 2 s), sending the app's sketches with at
  most `max_batch` open requests, as the app; `--stream` as the new app, with the time to the first triangle;
  `--compare DIR1 DIR2` writes `confronto.md`.
- **The app without a headset**: `Unity.exe -batchmode -projectPath unity/OnDemandMeshVR -executeMethod
  StreamingSelfTest.RunFromCommandLine` checks the decoder, the lines split at any byte and the growing mesh;
  `StreamingSelfTest.RunSceneFromCommandLine -streamServer URL -streamExpect growing|whole|partial|restart|reserve
  -streamOutput DIR [-streamClose ID,ID]` runs the scene in Play mode against a running server (every mesh against the
  server's `.glb`, pictures while they grow, also from close to the objects named; a server that does not stream, one that
  gives up, one stopped and started again).

The 12 objects of `demo_room` on the GT 1030 (11-12 December, `benchmarks/results/passaggi_scena_*`), from the request
(the object entering the view), without the headset's network and loading; the waits are medians over the objects:

| Server | All at once: first piece | mesh | scene ready | One every 2 s: first piece | mesh | scene ready |
|---|---|---|---|---|---|---|
| as before (one at a time, fp16) | = the mesh | 103.8 s | 206.1 s | = the mesh | 109.8 s | 251.0 s |
| pass engine, `--batch 8` (fp32) | = the mesh | 15.9 s | 27.8 s | = the mesh | 13.4 s | 41.7 s |
| the same, starts prepared, streamed | **0.15 s** | **13.0 s** | **23.6 s** | **0.10 s** | **10.1 s** | **36.1 s** |

With twelve objects at once the last four wait for one of the group's eight places: they show their first piece after
1-7 s (within 0.5 s since 28 December, taking turns: 9.3g; `passaggi_scena_turni_insieme_20261228_170456`). 11 of the 12 meshes are
byte-identical to the previous server's; the bookcase is the headset's (856 tokens), because the fp16 server takes another branch at a
near-tie (1043 tokens).

### 9.3c The headset goes on when the Edge is lost (the reserve)

What a generation has done so far is its list of tokens, less than 1 KB, so it can move: if the Edge disappears in the
middle, the headset goes on from the tokens it has received, and it makes the objects the Edge had not begun. The encoder
(1.2 GB, the heavy part) stays on the Edge: the headset only needs what it made of each sketch, 299 KB (MeshPad 398).

- **Server**: `POST /condition` (body: a sketch) gives the encoder's output, fp16, `X-Rows` x `X-Hidden`, and `X-Package`,
  the weights it belongs to; `"condition": true` in `/health`. The scene's are ready at start.
- **App**: `ondevice.json` with `"reserve": true, "encoder": "edge"`. At start it asks the Edge for the conditions (kept on
  the headset too: the next time it can go on even if the Edge is off from the beginning) and loads the model's decoder
  and speculator (MeshInPainting's: 654 MB in memory, MeshPad's: 1350) while it draws. The server writes a line every second
  at least: after 2 s of silence, or when the connection drops, it is lost. The pieces received stay on screen; the headset takes the objects one at a time,
  the one closest to the centre of the view first, feeds it the tokens received 64 at a time and goes on choosing the next
  ones. When `/health` answers again, the objects that follow go to the Edge.
- **Frames first**: the decoder runs on the headset's CPU; queueing a pass takes at most `frame_ms` (4) of each frame's main
  thread (`Worker.ScheduleIterable`), and the key/value cache is written only when the pass has ended. Before, writing it
  made the main thread wait for every pass: that is why the model on the headset drew 19 fps (9.7).
- **MeshPad** (since 22 December, its server with `--batch`): MeshInPainting always takes the most likely token, MeshPad
  draws it at random, so the headset must also go on with the same random numbers. Each pass draws one (the speculator's
  tokens are not drawn), from a generator whose state after n draws is known at once: the seed, which the server says in its
  first line, and the tokens received, which tell the passes made, are enough. Its sequence begins with a token the server
  does not send (`bos`): the headset puts it back, because the positions count from it. If the sequence does not decode in the
  end, the headset makes another one with the next seed, from the beginning. Between the Edge's fp16 and the headset's fp32 a
  near-tie can still go the other way: from there on it is another sample of the same model, as in 9.3.
- **Whose encodings**: the headset takes a condition only if it was made with its own weights. `X-Package` is the package's
  id; the same weights packaged on two PCs give two ids (RADIO's position table is interpolated when the package is written,
  and the last digits depend on the processor), so the answer also says `X-Weights`, the official files the package was made
  from: one of the two must match. `/health` says them too (`weights`): a headset that kept every encoding of an earlier run
  asks for none, and would otherwise go on from the tokens of a server that has another model by now. With another model, or
  other weights, there is no reserve.
- **Session**: `quest.py session wifi --reserve` copies the decoder and the speculator of the server's model (MeshInPainting
  343 MB, MeshPad 709 MB, once) and writes the settings (a PC without the package, its checkpoints on another disk, uses the
  copy the headset already has: here and with the model on the headset; when the headset has none either, the session goes on
  without the reserve); `--edge-off-after S` kills the server S seconds
  after the first request, `--edge-back-after S` starts it again later. EdgeControl: Sessione, «Se cade l'Edge»: «Continua il visore» (with MeshInPainting
  or MeshPad and «Insieme»; on by default), «Spegni l'Edge» (for that session only). The app writes
  `reserve_events.csv`: for each object the tokens made by each side, the silence, the wait for its turn, the time to go on, and why (`lost`, or `full`: 9.3j).
  The summary has a section on it, and Risultati says which meshes the headset made.
- **Checks**: from any pass of another's generation the same tokens follow (`tests/test_passes.py` on a tiny model; the
  app's self-test on the real weights). The whole app in Unity on this PC, with the real server killed, made silent, or
  stopped and started again in the middle (`StreamingSelfTest.RunSceneFromCommandLine -streamExpect reserve`): every mesh is
  equal to the `.glb` of a server that was never lost. With MeshPad (`-streamModel meshpad`) all but the chair, below.

Measured on this PC (Unity editor, the decoder on its CPU, about as fast as the Quest 2's), server killed 5 s after the first
request, 12 objects (`benchmarks/results/riserva_scena_20261213`): 8 meshes finished from 45-295 tokens of the Edge's and 2
made from nothing; from an object's turn to its first new tokens 0.9-2.2 s; 83-97 ms per pass; 72 frames per second meanwhile
(without drawing the scene), the main thread never held for more than 15 ms. On the Quest 2
(14 December, `quest/20261214_110459_wifi`, server killed after 10 s, a one-minute session): 3 meshes finished or made by the
headset, **72 frames per second (median; 57-73) while it generates**, 111-112 ms per pass; from an object's turn to its first new
tokens 1.8 s from nothing, 2.5 s after 42 tokens of the Edge's, 9.7 s after 775 (they are fed again). Not tried yet: a whole room,
and a Wi-Fi that really drops.

With MeshPad, in Unity on this PC (22 December, `benchmarks/results/riserva_meshpad_20261222`, up to five objects, the server
killed or made silent 3 s after the first request): the headset's side goes on 2.4-3.1 s after its turn, 153-181 ms per pass, 71
frames per second, 1350 MB of weights. Box, lamp, table and bench are the server's, triangle for triangle. The chair is not (217
triangles against 219): at its token 931 the speculator has two choices almost equal (8.178 and 8.164), and the server, in fp16, takes
the other one; the headset's is what PyTorch gives in fp32. On the Quest 2 (23 December, the server on an RTX 3090, stopped after
2 s): the headset finished the box in 22.5 s, 236 ms per pass, twice MeshInPainting's, at **72 frames per second**, 33-50 in the
5 s of each object's first pass.

### 9.3d The encoder on the Edge, the decoder on the headset (split)

With everything on the headset, the encoder is what hurts: about 10 s per sketch on the Quest 2, with the app at 24 fps. Here the
Edge only encodes (`POST /condition`, 0.3 MB per sketch, MeshPad 0.4, `X-Encoder-Ms` = what it took) and the headset
generates every mesh, one at a time, with the reserve's decoder. `quest.py session wifi|usb --split` (`ondevice.json`: `"reserve": true, "split": true`);
EdgeControl: Sessione, «Visore da solo», MeshInPainting or (since 22 December) MeshPad, «Encoding» Edge; its «Server» row (since 23 December) says
which PC encodes, this one or the one reached with SSH (`--edge-ssh`, section 7): the weights are needed only there, and the headset
keeps its own copy of the decoder. With «anche senza guardarli» (`--all-objects`, since
21 December) the headset makes every object one after the other wherever it looks; before, only the objects in view, so the
order, and the time each one waited, depended on where the wearer looked. Unity test: `-streamExpect split [-streamObjects ID,ID
-streamAllObjects -streamLookAway]` (the last: the camera turned away from every object).

The whole room on the Quest 2 (14 December, MeshInPainting; the Edge is a GT 1030):

| | All on the headset | Encoder on the Edge | All on the Edge |
|---|---|---|---|
| Session (`benchmarks/results/quest/`) | `20261214_124446_device` | `20261214_161942_wifi` | `20261214_162646_wifi` |
| Meshes | 12 | 11 (one never looked at) | 12 |
| App started -> first request | about 130 s, 24 fps | 8 s | 3 s |
| First request -> last mesh | 336 s | 304 s | 34 s |
| Frames per second while generating (median) | 72 | 72 | 72 |
| Objects together | 1 | 1 | up to 7 |

With the Edge the sketches are encoded before the app opens (about 1.8 s each): not in these times. On the 11 objects in common
the headset takes 306 and 301 s: moving the encoder removes the wait at the start, it does not make the generation faster.

MeshPad the same way (23 December, the Edge on an RTX 3090, three objects): cylinder and box 23 s each, the bench 92 s (899
tokens), 236-264 ms per pass; tokens, triangles and F-scores are those of the Edge's own meshes. 72 frames per second, but
for the 6-7 s of the warm-up and of each object's first pass (median 45, 37 at the lowest).

Also since 14 December, whenever a model runs on the headset: the app asks for fast CPU clocks while it works (`HeadsetPower`,
XR_EXT_performance_settings: level 5 throughout, 125 ms per pass instead of 124-166), the meshes of MeshPad and MeshInPainting
grow piece by piece without a server too, and what the headset's encoder made of a sketch is kept on it
(`ondevice/conditions/`; `--encode-again` to measure the encoder). `--encoder-workers 1` froze the Quest 2: do not use it.

### 9.3e MeshAnything V2: several objects together, each in several samples

Since 22 December `--batch N` works with MeshAnything V2 too (EdgeControl: Sessione, «Server Edge», MeshAnything V2: «Insieme
fino a 8 oggetti», on by default). Each of its objects is generated in several samples and the first good one is kept (section
8): one object at a time, the others waited for the whole race. Now the samples of all the objects asked for share the
decoder's passes.

- **Decoder** (`models/mesh_wrappers/row_decoder.py`): the authors' network with a key/value cache allocated once, a row per
  sequence; weights and cache in fp16, the residual stream in fp32. On the GT 1030 a pass takes 25 ms with one sequence and
  about 50 with eleven. The GPU memory left is laid out again as the sequences grow, from many short rows to a few long ones
  (there from 15 of 512 positions to 2 of 3264). On GPUs of 6 GB or more the passes are replayed from CUDA graphs; on smaller
  ones the graphs would take the room of a third of the rows to save 2 ms in 50.
- **Who has a row** (`race_passes.py`): first every object, with one sample, so that all of them begin to appear; then the
  other samples, when nobody waits for a place and every object has shown its first triangle. When the rows become fewer, the
  samples that cover most of the cloud keep theirs; the others keep their tokens and go on from them if there is room again.
  The first sample that ends and covers 95% of the points the headset sent is the mesh, and `--time-budget-s` counts from the
  object's first pass. With a row for every sample (a large GPU) each object gets what it would get alone.
- **Server**: `python -m edge.server --backend model --model meshanything --batch 8`; `--samples` and `--raw-points` as
  without. Below 6 GB of GPU memory the point encoder runs on the CPU (2.4-4 s per object, the scene's before the room opens).
  `/health`: `engine: rows`, `samples`, `positions`, `graphs`.
- **Same tokens as the authors' code**: `python models/check_races.py` compares every sample of a group with the authors' own
  `generate()`. On the GT 1030, for the lamp and the box in 4 samples each (230 tokens), 7 samples of 8 are identical to the
  last token; the eighth parts after 94, where two choices are almost equal (0.06 apart in fp32).
- **Measure**: `python -m benchmarks.passes_scene --server-args "--backend model --model meshanything --batch 8" --stream`.

The 12 objects of `demo_room` on the GT 1030, all asked for at once as the app does, 4 samples each (22 December,
`benchmarks/results/meshanything_insieme_20261222/`; the meshes are in `confronto.png`):

| | One at a time | Together, limit 300 s | Together, limit 120 s |
|---|---|---|---|
| Scene ready | 1067 s | **352 s** | **168 s** |
| Wait for a mesh (median) | 502 s | 225 s | 119 s |
| First piece (median; the slowest) | – | 3.4 s; 86 s | 3.4 s; 76 s |
| Mean F-score | 0.66 | **0.69** | 0.66 |
| Objects that reached the limit | 6 (of 120 s) | 4 | 7 |

"One at a time" is the run of 20 December, its waits computed from each object's time in the same order. With twelve objects
the last four wait for one of the eight places, and the short ones pay for the company: the box is ready after 44 s instead of
25. With three (lamp, monitor, laptop) each is ready in 15-21 s, against 20-32 s alone in the authors' loop. On the Quest 2 with
the server on an RTX 3090 (23 December): all twelve 37.5 s after the first request, against 104 s one at a time on 20 December,
each one's first piece after 0.2-0.4 s, median F-score 0.64 (0.66), 72 frames per second.

### 9.3f Many headsets on one Edge: one real, the others simulated

How many headsets can one Edge serve? Since 28 December `benchmarks/headsets.py` puts simulated headsets to work on the
real server: clients that send it the app's requests, at the instants at which the objects entered the view of whoever
wore the Quest 2 in the recorded sessions. They draw nothing; the server cannot tell them from a real one (only their
`User-Agent`, `sim-headset/03`, does, and nothing in it looks at that). Design, with the approaches left out:
`docs/superpowers/specs/2026-12-28-visori-simulati-design.md`.

```powershell
python -m benchmarks.headsets --tours                    # the recorded visits they repeat
python -m benchmarks.headsets --check                    # one of them against each session recorded with this Edge
python -m benchmarks.headsets --headsets 1 2 3 4 5 6     # the waits as they grow (about 6 minutes for each number)
python -m benchmarks.edge_model benchmarks/results/visori_gt1030_20261228 --room-s 60 120 240 --slower 1   # thousands of visits, computed
python tools/quest/quest.py session wifi --simulated 4 --server-args "--backend model --model meshinpainting --batch 8"
```

- **The app's rules** (`PointCloudScene.cs`, `EdgeClient.cs`): an object is asked for once per room, when it enters the
  view, with at most `max_batch` requests open; the mesh is read while it grows; after a lost connection or a server's error
  the object is asked for again after 10 s, then 20, 40, up to 300, not after a refusal or a time limit; `/health` every 5 s
  when nothing is open. The network time recorded in the session is added, half before the request and half to what comes
  back.
- **The instants**: `ondemand_events.csv` of the sessions with the Edge in which at least 10 objects were seen and none waited
  more than 5 s to be asked for (15 sessions so far; the others say when the app could ask, not when the object was seen).
  When at least 3 were recorded with the same GPU only those are used: with meshes that come sooner one looks around faster.
- **From room to room**: each headset repeats one of those visits, then goes to another room with its meshes forgotten, and
  so on; it stays 120 s on average (`--room-s`), between half and one and a half times as much. The mean is 6 objects per
  minute, in bursts: 12 in the first 9-27 s of a room, then none. Whoever leaves drops the meshes still missing.
- **What is measured**: every wait starts when the object enters the view, not when the request leaves, so an Edge that
  cannot keep up does not hide who has yet to ask. Four things are asked of the Edge, each counted on its own: the first
  piece within 1 s and the whole mesh within 10 (Nielsen's limits, as in the paper), then within 20 and 30, for Edges that
  need as long for one headset alone. It holds N headsets when 95% of the objects are in time («almeno N», at least, in the
  summary: not even the highest number tried was too many). An object that never came counts as late.
- **They must not be late themselves**: each has connections of its own, as a real headset, and what it adds to the server's own time is measured
  for every object (`late_s`; the published measures: at most 0.06 s for 95% of them). Beyond 0.1 s `summary.md` says not to use that number of headsets: it is the
  PC that simulates them that cannot keep up, not the Edge.
- **What is assumed, not measured**: the time in a room; that every room has as many objects as `demo_room`, as difficult,
  with their sketches already encoded; that who waits does not look around more slowly; a Wi-Fi that does not get crowded
  (an object takes 1.1 KB up and 4.3 KB down: 100 headsets, 0.5 Mbit/s).

**Is one of them like the real one?** `--check` repeats with one simulated headset the five sessions recorded with this
Edge (GT 1030, `--batch 8`), object by object (`benchmarks/results/visori_fedelta_20261228`): the requests reach the server
within 0.18 s of the recorded instants (0.68 in one session, where two objects waited for one of the eight places: that
instant depends on the GPU); all 59 objects get the same tokens; the first piece comes after 0.15 s (0.14 with the Quest)
and the mesh after 10.3 (10.7), medians; the room is complete after 28.6-39.3 s (27.1-41.1). Repeated on 30 December, when each simulated
headset was given connections of its own, it gives the same (`visori_fedelta_20261230`: requests within 0.19 s, 0.88 in that one session). It takes `--no-turns` in
`--server-args`: those sessions are from before the turns (9.3g), with which the app no longer waits for a place to ask.

**How many does the GT 1030 hold?** MeshInPainting with `--batch 8`, five minutes for each number of headsets
(`benchmarks/results/visori_gt1030_20261228`), with the server as it was that morning: who has a place in the passes keeps it until
its mesh is finished (now `--no-turns`; what taking turns changes is in 9.3g):

| Headsets | Objects | First piece, median / 95% [s] | Whole mesh, median / 95% [s] | First piece within 1 s | Mesh within 10 s | 20 s | 30 s |
|---|---|---|---|---|---|---|---|
| 1 | 30 | 0.15 / 0.36 | 11.9 / 18.1 | 97% | 43% | 100% | 100% |
| 2 | 59 | 0.20 / 22.2 | 16.6 / 41.5 | 66% | 36% | 59% | 85% |
| 3 | 83 | 0.25 / 12.2 | 14.6 / 31.8 | 65% | 36% | 69% | 94% |
| 4 | 107 | 5.0 / 18.2 | 18.0 / 36.4 | 34% | 21% | 57% | 87% |
| 5 | 135 | 11.5 / 28.0 | 24.9 / 46.0 | 24% | 16% | 36% | 64% |
| 6 | 158 | 15.3 / 38.1 | 27.9 / 55.1 | 23% | 16% | 35% | 58% |

Two headsets look worse than three because five minutes hold few visits (with two headsets, five): when two of them enter a
room together, 24 objects arrive in 11 s, and that one moment decides the numbers. The server is regular, though: a
decoder pass takes a time that depends on how many objects it carries and on the longest sequence among them (9.3b;
`benchmarks/pass_times.py` times both), and an object always takes the same number of passes. `benchmarks/edge_model.py` computes
its queue from these, pass by pass, for the same simulated headsets. It first repeats the measure above: 570 of 572 objects end in
the same way (the other two got their mesh as their headset was leaving the room, and until 30 December the simulator wrote that it
never came), their meshes 0.1-1.4 s from the measured instants (median per object, for each number of headsets), once the passes
are as slow as other programs made them in those minutes (1.03-1.21 times). Then it computes 2000 visits for each number of headsets,
with the GPU free (`--slower 1`; without it, with passes as long as in the measure). Headsets held:

| Mean time in a room | First piece within 1 s | Mesh within 10 s | 20 s | 30 s |
|---|---|---|---|---|
| 60 s | 1 | 0 | 1 | 2 |
| 120 s | 1 | 0 | 2 | 3 |
| 240 s | 1 | 0 | 2 | 6 |

With other random visits these numbers change by one at most (with rooms of 120 s, 30 s is held by 3 or 4). So this Edge
serves one headset; looking at the whole mesh alone, two within 20 s and three or four within 30. **The first piece gives way
before the mesh**: two people who look around at the same moment ask for more objects than a pass has places (8), and nothing
of the others appears until one is finished (what was done about it: 9.3g). The average load says little: with one headset the GPU
is idle three quarters of the time, and yet there is no room for a second one.

On the RTX 3090 a pass takes 10 ms whether it carries 1 object or 12, so what runs out is the places, and that card has memory for many
more: measured with 64 of them in 9.3h.

**The server**: with more requests open than asyncio's threads (CPUs + 4) the objects waiting for a place held all of them, and
a finished mesh waited behind them to be sent; the model never saw more requests than threads. The requests now have
threads of their own (`REQUEST_THREADS`, 512). The pass engine captures its CUDA graphs for 16, 32 and 64 objects too: before,
with `--batch 32`, a pass with 9 cost as one with 32. `/health` says the processor time used (`cpu_s`): the summary compares
it with the headsets', to tell when it is a program that is full and not the GPU.

**A session with the Quest among them**: `quest.py session usb|wifi --simulated N` (EdgeControl: Sessione, «Altri visori»; not
remembered, each busy session is asked for). The server starts, the others work for 20 s, then the app opens on the Quest,
which enters an Edge already busy. The simulated ones never finish: they go from room to room until the session is ended, and the page says
«puoi terminare, gli altri visori continuano» as soon as the real one has all its meshes. The summary puts its waits next to theirs over
the seconds in which it waited, says how many of them asked for something meanwhile (one that has its whole room asks for nothing) and names
what it asked for and did not get; `simulated.csv` has one row per object of theirs. The server's rows for them go to
`simulated_requests.csv` and their meshes are not kept, so every table and forecast still reads the real headset only (`misure.csv` has the
columns `visori_simulati` and `a_turno`, 9.3g). The server does not measure the accuracy in these sessions (`--no-quality`), as in the
measures: 0.1 s of its processor for each mesh would come out of the passes. The app is the same: no new APK. The two sessions made with
the Quest 2 worn are in 9.3g.

### 9.3g Objects take turns: the first piece at once, however many ask

What gives way first is the first piece, not the mesh (9.3f): the eight places of a pass are taken, and of whoever comes next
nothing appears until somebody else's mesh is finished, although one pass, 50 ms, would be enough to show something. Since
28 December, with MeshInPainting and `--batch`, the objects take turns when they are more than the places
(`models/mesh_wrappers/turns.py`; the choice and what was left out: `docs/superpowers/specs/2026-12-28-turni-design.md`):

1. an object that has just arrived goes first, for one turn: 5 passes, about 0.3 s, its first 5 triangles (a faster GPU makes
   more of them in the same time: about 25 on the RTX 3090);
2. one place goes round the objects that have stood still for 3 s, whoever has waited longest first, 5 passes each on any GPU;
3. all the other places go in order of arrival, so that as many meshes as possible are finished in time.

- **Who leaves its place loses nothing**: its key/value cache (10-55 MB) is kept and comes back later; the tokens are the same
  (`models/check_passes.py`: 12 objects out of 12 in half the places, over 100 pauses). A GPU of 4 GB or more keeps it in its own memory,
  as long as the paused ones take at most a quarter of what was free at start; the others go to the PC's RAM (4-21 ms each way on the
  GT 1030, less than a pass), again at most a quarter of what was free: beyond that a new object waits as before.
- **The headset** may keep open twice as many requests as there are places (`max_batch`, 16), so the whole room is known to the
  server, which decides the order. The app reads that number already: no new APK. While an object is paused its stream
  says `{"wait": n}` every second, as when it waits in the queue.
- **`--no-turns`** (EdgeControl: «Quelli in più», «Aspettano un posto») is the server as before, to compare: a session with the Quest among simulated headsets
  can be made once with each. `/health`: `turns`, `rows`, `paused`; the log: `pauses`, `paused_ms` (part of `queue_ms`).

**Measured on the GT 1030**: the headsets of 9.3f again, at the same instants (`benchmarks/results/visori_gt1030_turni_20261228`).
"Still" is the longest time a mesh stands without a new piece, after its first: 95% of the objects stay below it.

| Headsets | Objects | First piece within 1 s | First piece, 95% [s] | Mesh, median [s] | Mesh, 95% [s] | Mesh within 20 s | Mesh within 30 s | Still, 95% [s] |
|---|---|---|---|---|---|---|---|---|
| 1 | 30 | 97% → **100%** | 0.4 | 11.9 → 12.0 | 18.1 → 18.9 | 100% | 100% | 0.4 |
| 2 | 59 | 66% → **100%** | 22.2 → 0.3 | 16.6 → 15.2 | 41.5 → 33.6 | 59% → 71% | 85% → 93% | 3.7 |
| 3 | 83 | 65% → **100%** | 12.2 → 0.3 | 14.6 → 13.3 | 31.8 → 29.6 | 69% → 78% | 94% → 95% | 3.7 |
| 4 | 107 | 34% → **100%** | 18.2 → 0.4 | 18.0 → 20.0 | 36.4 → 37.3 | 57% → 50% | 87% → 82% | 4.1 |
| 5 | 135 | 24% → **100%** | 28.0 → 0.4 | 24.9 → 21.3 | 46.0 → 37.4 | 36% → 47% | 64% → 75% | 4.2 |
| 6 | 158 | 23% → **100%** | 38.1 → 0.3 | 27.9 → 33.1 | 55.1 → 57.0 | 35% → 33% | 58% → 44% | 7.4 |

In those minutes other programs made the passes 1.06-1.09 times as long as on their own (1.03-1.21 in the morning), so the two halves
of the table are not quite alike. The calculation of 9.3f repeats this measure too, from one to six headsets: 570 of 572 objects end
in the same way, their meshes 0.1-0.3 s from the measured instants (medians). So it can say what the rule alone changes, on the same
visits and with passes as slow as they were: in order of arrival (computed) → taking turns (measured):

| Headsets | First piece within 1 s | Mesh within 20 s | Mesh within 30 s |
|---|---|---|---|
| 1 | 97% → 100% | 100% | 100% |
| 2 | 68% → 100% | 75% → 71% | 93% |
| 3 | 77% → 100% | 81% → 78% | 95% |
| 4 | 35% → 100% | 56% → 50% | 87% → 82% |
| 5 | 29% → 100% | 53% → 47% | 86% → 75% |
| 6 | 21% → 100% | 34% → 33% | 56% → 44% |

**Control**, the same afternoon: the same server with `--no-turns` and three headsets
(`benchmarks/results/visori_gt1030_controllo_20261228`). The first piece comes within 1 s for 73% of the objects, as in the morning
(65%): it is the rule that brings it to 100%, not something else changed in the server. The whole mesh within 30 s for 95% (94% in the
morning, 95% with turns). The calculation repeats this measure too: 83 objects of 83 end in the same way.

**Computed over 2000 visits** with the GPU free (`model.md`), in order of arrival → taking turns, headsets held:

| Mean time in a room | First piece within 1 s | Mesh within 10 s | Mesh within 20 s | Mesh within 30 s | First piece within 1 s and mesh within 30 |
|---|---|---|---|---|---|
| 60 s | 1 → at least 3 | 0 | 1 | 2 | 1 → **2** |
| 120 s | 1 → at least 4 | 0 | 2 → 1 | 3 | 1 → **3** |
| 240 s | 1 → at least 6 | 0 | 2 | 6 → 5 | 1 → **5** |

With rooms of 120 s, three headsets have 86% of their meshes within 20 s (88% in order) and 98% within 30 (99%), and a mesh that has
begun stands still for 3.5 s at most (95% of the objects); with four, 75% (78%), 93% (94%) and 4.3 s.

**On the RTX 3090** (9.3h) taking turns is worth more: with 8 places 7 → 22 headsets, asking for the first piece within 1 s and the mesh
within 10. The calculation also found what the GT 1030 could not show: the first version of the rule would have done harm there. It moved
every paused object through the PC's memory, which at the GT 1030's pace takes about as long as a pass on that card, while all the places
wait. Hence the caches kept in the card's memory and the round's short turns.

**The app in Unity's editor**, with the server on the GT 1030 and all the 12 objects in view at once (`StreamingSelfTest`, `-streamExpect
growing`; `benchmarks/results/app_turni_20261228`): each object is asked for once, nine are paused once or twice and go on, and the
twelve meshes are the server's. The first pieces took 0.9-1.8 s there, because Unity draws with the same GPU.

**With the Quest 2 worn**, on Wi-Fi with the GT 1030 and `--simulated 2`, all the 12 objects: one session with turns, one without. In
both, while it waited, one of the two simulated headsets asked for the same six objects; the other had its whole room already.

| Session (`benchmarks/results/quest/`) | First piece within 1 s | First piece, longest [s] | Mesh, median [s] | Mesh, longest [s] | fps |
|---|---|---|---|---|---|
| `20261228_172525_wifi`, in order | 6 of 12 | 12.8 | 14.5 | 27.8 | 72 |
| `20261228_172249_wifi`, taking turns | **12 of 12** | 0.14 | 14.5 | 30.8 | 72 |

The calculation finds the waits of a real headset as it finds those of the simulated ones: with the same requests at the same instants, its
meshes come 0.09 and 0.02 s from the measured moments (medians; 0.3 s at most). It can also answer the same requests with the other rule: in
both sessions 6 objects of 12 have their first piece within 1 s in order and all 12 with turns, and the last mesh comes at the same moment
(`sessions.md` in the folder of the measure, written by
`python -m benchmarks.edge_model benchmarks/results/visori_gt1030_turni_20261228 --sessions SESSION...`).

- **The first piece no longer depends on how many ask**: within 1 s for all the 572 objects, from one headset to six. It was the first
  thing to give way.
- **The whole mesh pays for it**: the GPU makes as many passes as before, and moving the caches takes some of its time. On the same
  visits, up to 7 meshes in a hundred fewer are in time with up to four headsets, 11 fewer within 30 s with five and 12 with six.
- Asking for both, the first piece within 1 s and the whole mesh within 30, this PC goes from one headset to three (two with rooms of
  60 s, five with 240); with three the real server gave 83 objects out of 83, and 79.
- **A mesh that has begun may stand still** for 3-5 s (7 with six headsets), with only 5 triangles on show after its first turn. The
  app takes the sketch away at the first piece, so for those seconds there is little to look at. Keeping its lines until the mesh is
  whole was tried in the app the same day and left out: it is clearer when the sketch goes as the mesh begins.

### 9.3h How many headsets an RTX 3090 holds

**60 headsets measured, 78 computed over thousands of visits**, with the first piece within 1 s and the whole mesh within 10: the server of
29 December, at the end of this section. With the one of the day before they were 40 and 46.

The first measure of 9.3f on the lab's PC (28 December, `bash docker/run.sh --only headsets`, an hour): the real server with 64 places in a
pass and the objects taking turns, 1 to 120 simulated headsets, rooms of 120 s, five minutes for each number
(`benchmarks/results/visori_rtx3090_20261228`; on that PC it is `ubuntu3090_20261228_180211`).

| Headsets | Objects | First piece, median / 95% [s] | Whole mesh, median / 95% [s] | First piece within 1 s | Mesh within 10 s | 20 s | 30 s | Meshes per minute |
|---|---|---|---|---|---|---|---|---|
| 1 | 24 | 0.08 / 0.11 | 1.9 / 3.4 | 100% | 100% | 100% | 100% | 5 |
| 10 | 283 | 0.07 / 0.10 | 2.0 / 4.7 | 100% | 100% | 100% | 100% | 57 |
| 20 | 571 | 0.07 / 0.12 | 3.0 / 8.4 | 100% | 98% | 100% | 100% | 114 |
| 40 | 1114 | 0.07 / 0.11 | 3.3 / 9.1 | 100% | **96%** | 100% | 100% | 223 |
| 60 | 1706 | 0.09 / 0.14 | 4.7 / 12.7 | 100% | 78% | **100%** | 100% | 341 |
| 80 | 2313 | 0.10 / 0.15 | 11.9 / 23.9 | **100%** | 35% | 85% | **100%** | 463 |
| 100 | 2889 | 0.13 / 10.9 | 41.7 / 76.2 | 75% | 5% | 13% | 23% | 567 |
| 120 | 3455 | 19.6 / 55.2 | 80.4 / never | 34% | 1% | 6% | 10% | 586 |

- **It holds 40 headsets** with the first piece within 1 s and the whole mesh within 10, 60 with the mesh within 20 s and 80 within 30. The
  GT 1030 holds none within 10 s and three within 30.
- **The meshes are the same**: on this GPU too the 12 objects get the reference's tokens, alone, together and after 96 pauses with the caches
  kept in the card's memory (`headset_check.log`); in the measure each object always came with the same number of tokens and triangles (12,926
  meshes).
- **It is not the processor**: the server used 1.1 cores at most, the 120 simulated headsets together 0.2.

**What takes its time away.** With the time of the passes measured on their own the calculation of 9.3f expected more: 78 headsets with the
mesh within 10 s (`headsets/model_28dic.md`). Looking for the difference in the server's log, two things came out that it did not count:

1. **One long sequence makes the pass longer for everybody.** A pass covers the key/value cache as far as the longest sequence in it, for
   all its objects, and the CUDA graphs came in four sizes: 512, 1024, 1536 and 2048 positions. Five objects out of twelve end at 1045-1088
   positions, a little beyond 1024: for the last 3-8% of their passes they make everybody pay for 1536, 1.29 times the time with 32 objects and
   1.35 with 64. It happens to 22% of the passes with 40 headsets, 36% with 60, 72% with 80, and makes the work 7, 14 and 26% longer. `benchmarks/pass_times.py` times
   every size: on the GT 1030, whose rows end at 1280, 1.05-1.11 times.
2. **The server reads 512 requests at a time** (`REQUEST_THREADS`). With 100 headsets up to 734 are open: whoever asks when they are all taken
   sees nothing until somebody else's mesh is finished, and taking turns does not help, because the model does not know of the request.
   Up to 80 headsets it never happens (222 open at most).

`benchmarks/edge_model.py` now counts both, and finds the whole measure again, from 1 to 120 headsets: 12,315 objects of 12,355 end in the same
way, the meshes 0.03-0.26 s from the measured instants up to 80 headsets (medians; 2.6 and 2.8 s with 100 and 120), with passes 1.02-1.06 times
as long as on their own: between a pass and the next the server works too. The visits below are computed with passes that long.

**Fewer places, computed** (`forecast_rtx_3090_8.md`, `_16.md`, `_32.md` and `model.md`; 2000 visits for each number of headsets, rooms of 120 s): headsets held, in order of
arrival → taking turns.

| Places in a pass | First piece within 1 s | Mesh within 10 s | Mesh within 20 s | Mesh within 30 s | First piece within 1 s and mesh within 10 |
|---|---|---|---|---|---|
| 8 | 7 → at least 33 | 23 → 22 | 31 → 30 | 33 → 32 | 7 → **22** |
| 16 | 25 → at least 58 | 46 → 44 | 58 → 56 | 58 → 56 | 25 → **44** |
| 32 | 48 → at least 85 | 69 → 66 | 85 → 81 | 85 → 81 | 48 → **66** |
| 64 | 58 → at least 81 | 46 | 78 → 75 | 81 → 78 | **46** |

- **32 places are better than 64**: beyond 32 a pass takes as much longer as it carries more (13.9 ms with 32 objects, 26.6 with 64), so the card makes no
  more meshes per minute, and every mesh grows half as fast.
- **The fewer the places, the more taking turns is worth**: 7 → 22 headsets with 8, 48 → 66 with 32, asking for the first piece within 1 s and the
  mesh within 10. With 64 there is nearly always one free: the turns keep the first piece in time beyond 58 headsets, where fewer meshes come within 10 s anyway.

**Passes that fit, and 32 places** (29 December). Two changes to the server, for the same card:

1. **Two more sizes of a pass**, 1152 and 1280 positions (`FINER` in `models/mesh_wrappers/passes.py`), where the rows are long, that is on GPUs
   of 4 GB or more: an object that ends at 1088 positions makes 32 of them pay for 1152, 1.07 times the time, and no longer for 1536, 1.29 times.
   With 40 to 80 headsets the longer passes now make the work 2-4% longer, instead of 7-26%.
   A smaller GPU keeps its three sizes: there the whole row is 1280 positions. `/health` says the `sizes` of a server, every measure
   keeps them, and `edge_model.py` computes with them (`--sizes`: what if they were others).
2. **32 places instead of 64**, in the lab's measure (`--batch 32`) and in EdgeControl, where «Insieme» is now each PC's own: 32 with
   «PC remoto», 8 with «Questo PC».

Measured there the same day (`bash docker/run.sh --only headsets`, 40 minutes; `benchmarks/results/visori_rtx3090_20261229`, on that PC
`ubuntu3090_20261229_130323`). The simulated headsets walk as on 28 December, so each row has the same objects at the same instants:

| Headsets | Objects | Whole mesh, median / 95% [s], 28 December | 29 December | Mesh within 10 s, 28 December | 29 December | 20 s, 28 December | 29 December | 30 s, 28 December | 29 December |
|---|---|---|---|---|---|---|---|---|---|
| 40 | 1114 | 3.3 / 9.1 | 2.6 / 5.2 | 96% | 100% | 100% | 100% | 100% | 100% |
| **60** | 1706 | 4.7 / 12.7 | 3.4 / 6.8 | 78% | 100% | 100% | 100% | 100% | 100% |
| 70 | 2005 |  | 3.9 / 10.5 |  | 94% |  | 100% |  | 100% |
| 80 | 2313 | 11.9 / 23.9 | 4.7 / 13.5 | 35% | 87% | 85% | 100% | 100% | 100% |
| 90 | 2601 |  | 5.9 / 15.6 |  | 76% |  | 100% |  | 100% |
| 100 | 2889 | 41.7 / 76.2 | 14.4 / 24.7 | 5% | 29% | 13% | 77% | 23% | 100% |

- **It holds 60 headsets** with the whole mesh within 10 s (40 the day before), 90 within 20 s (60) and 100 within 30 (80). The first piece comes
  within 0.2 s for every object, also with 100 headsets.
- **70 miss by one object in a hundred, and it is one wave**: 124 of the 125 late meshes were asked for in the same 30 s, when 332 objects came into view instead of the usual 200.
  Every number of headsets has it, because each headset always walks in the same way. Five minutes at other moments, computed a hundred times (`--others 100`):
  the Edge holds 70 headsets in 99 of them, 80 in about half (61; 48 and 49 in two other hundreds), 90 in 1.
- **Over 2000 visits it holds 78** (95.1% of the meshes within 10 s; 93.5% with 81), and 93 within 20 s. The forecast made before this measure said 78 as well
  (`visori_rtx3090_20261228/headsets/forecast_rtx_3090_32_1152_1280.md`). Beyond 93 the card makes fewer meshes than are asked for, and the queue grows for as long as they go on:
  five minutes with 100 headsets look better than an hour would.
- **The calculation finds this measure again too**: 12,628 objects of 12,628 end in the same way, 0.05-0.28 s from the measured instants up to 90 headsets
  (medians; 1.3 s with 100), with passes 1.03 times as long as on their own.
- **The meshes do not change**: on that card the 12 objects get the reference's tokens, alone, together and after 96 pauses (`headset_check.log`), and the 13,781 meshes
  of the measure have the same tokens and triangles as the day before, object by object.

Headsets held with the first piece within 1 s and the whole mesh within 10, objects taking turns, rooms of 120 s, 2000 visits for each number,
with the time of a pass measured on that card over every size (`headset_passes/passes.json`; `headsets/forecast_rtx_3090_*.md` of the two days):

| Places in a pass | Sizes of 28 December | With 1152 and 1280 |
|---|---|---|
| 8 | 22 | 23 |
| 16 | 44 | 48 |
| 32 | 66 | **78** |
| 64 | 46 | 63 |

- Beyond this, on the same card: one mesh for everybody who looks at the same object (9.3i), and more threads for the requests.

**The Quest 2 among 59 simulated headsets** (30 December, `benchmarks/results/quest/20261230_114850_wifi`): the headset worn, on Wi-Fi, the lab's
PC as its Edge (`--edge-ssh`, 32 places) and `--simulated 59`, so 60 headsets in all, as many as that server holds in the measure.

| | Objects | First piece, median / 95% [s] | Whole mesh, median / 95% [s] | First piece within 1 s | Mesh within 10 s |
|---|---|---|---|---|---|
| **The Quest, among 59 simulated headsets** | 12 | 0.07 / 0.13 | **2.3 / 4.3** | 100% | 100% |
| The simulated ones, in the 10.5 s in which it waited | 47 | 0.06 / 0.10 | 2.7 / 4.4 | 100% | 100% |
| The simulated ones, in the whole session (3 minutes) | 951 | 0.07 / 0.17 | 3.3 / 7.0 | 100% | 100% |
| The Quest alone with the same card (18 December, two sessions) | 12, 12 | 0.09 / 0.10, 0.07 / 0.10 | 1.5 / 3.6, 1.8 / 3.6 | 100% | 100% |

- **The real headset waits as long as the simulated ones** asking in the same seconds. It stayed at 72 fps, and its 12 meshes have the tokens and
  triangles of the lab's measure.
- **The other 59 cost it 0.6 s a mesh** (median; 1.2 s at most), 1.4 times the time it took when it was alone, with up to 24 objects in a pass. The times
  of 18 December are compared without the 0.03-0.23 s that server spent on the accuracy of each mesh; in the table they are included.
- **It came at a quieter moment than most**: while it waited the others asked for 4.5 objects a second, against 5.4 over the whole session. So the
  same visit was also computed at 100 other moments, among the same requests of the others: the meshes come after 3.1 / 6.7 s, the
  slowest of the 1200 after 9.6, all within 10 s. On the moment it really came the calculation is 0.02 s from the measured instants
  (median; 0.06 at most). It is in `sessions.md`, in the folder of the measure:
  `python -m benchmarks.edge_model benchmarks/results/visori_rtx3090_20261229/headsets --sessions benchmarks/results/quest/20261230_114850_wifi --others 100`.
- It is one visit to one room, by one person: what holds for 60 headsets is the measure above, this says that a real one is served like them.

### 9.3i One mesh for everybody who looks at the same object

Two people in the same room look at the same chair: their headsets send the same drawing, and the model makes the same tokens of it. Until
30 December the server generated the mesh twice. Now it does it once (`edge/sharing.py`, every generative model, on by default; the
choice and what was left out: `docs/superpowers/specs/2026-12-30-una-mesh-per-tutti-design.md`):

- **Whoever asks first has the mesh made. Whoever asks while it is being made** gets the pieces made so far at once, then goes on with the
  others. **Whoever asks later** gets it at once, whole: the last 1000 finished meshes stay in the server's memory (about 100 MB with
  MeshInPainting's), for as long as it runs.
- **What counts is the drawing** (or the cloud, and the seed), not the object's name: the same chair in two rooms is made once too.
- **A mesh goes on as long as somebody waits for it**, also when whoever asked first has left. When nobody does, it stops at the next pass,
  as before. An error is everybody's, and is not kept: whoever asks again has the mesh made again.
- **Whoever follows costs the GPU nothing**, nor one of the 512 requests the server reads at a time (9.3h): only its own copy of the lines.
- **`--no-share`** is the server as before, a mesh for every request; so is `--encode-on-request`, which measures. `/health`: `share`; the log:
  `made_for`, the request that had the mesh made (the durations of its passes are only in that one's row); the answer: `X-Shared: 1`, or
  `"shared": true` in the last line of a stream.
- **Measures are not fooled by it**: every benchmark says a `room` of its own, and a mesh is shared only with the requests that say the same.
  A session with the Quest starts a new server, which has no meshes; with one already running it says so, and `summary.md` names the
  meshes that were there already.

**In the simulation** the headsets can go round K at a time: they enter a room together and leave it together, each looking around as in another
of the recorded visits. The rooms count as different from each other: `demo_room` has only 12 drawings, and with one mesh for all the rooms the gain would not be
real.

```powershell
python -m benchmarks.headsets --headsets 2 4 6 8 --per-room 2 --server-args "--backend model --model meshinpainting --batch 8 --no-quality"
python -m benchmarks.edge_model benchmarks/results/visori_rtx3090_20261229/headsets --on "NVIDIA GeForce RTX 3090" --per-room 1 2 4
```

**Measured on the GT 1030**: five minutes for each number of headsets, `--batch 8`, rooms of 120 s, two people in each
(`benchmarks/results/visori_gt1030_condivise_20261230`); then the control with `--no-share`
(`visori_gt1030_condivise_controllo_20261230`). The rows with one person in each room are the measure of 28 December (9.3g).

| Rooms | Headsets | Meshes | Objects | First piece, 95% [s] | Whole mesh, median / 95% [s] | Mesh within 10 s | 20 s | 30 s |
|---|---|---|---|---|---|---|---|---|
| 1 | 1 | | 30 | 0.4 | 12.0 / 18.9 | 40% | 100% | 100% |
| 1 | 2 | **one for both** | 54 | 0.4 | 6.4 / 19.3 | 61% | 100% | **100%** |
| 2 | 2 | | 59 | 0.3 | 15.2 / 33.6 | 39% | 71% | 93% |
| 2 | 4 | **one for both** | 110 | 0.3 | 10.4 / 30.6 | 47% | 75% | **95%** |
| 2 | 4 | one each | 110 | 0.4 | 25.6 / 60.0 | 22% | 44% | 56% |
| 3 | 3 | | 83 | 0.3 | 13.3 / 29.6 | 42% | 78% | 95% |
| 3 | 6 | **one for both** | 157 | 0.4 | 8.7 / 29.5 | 54% | 79% | **96%** |
| 3 | 6 | one each | 157 | 0.4 | 35.4 / 61.5 | 13% | 27% | 39% |
| 4 | 4 | | 107 | 0.4 | 20.0 / 37.3 | 21% | 50% | 82% |
| 4 | 8 | **one for both** | 205 | 0.4 | 18.1 / 37.4 | 29% | 58% | **85%** |

- **Two people in a room wait no longer than one alone**: with as many rooms, as many meshes come within 30 s. With a mesh for each request it is
  56% instead of 95 with four headsets, 39% instead of 96 with six.
- **Half of the objects had been asked for already** by the other person in the room: 271 of 526. They are the ones who gain: their whole mesh comes after 8.7 s (median), 45 of
  them at once; whoever has the mesh made waits 18.2 s.
- **The first piece comes within 1 s for all the 526 objects**, and every mesh has as many tokens and triangles as the same object's on 28 December, whether
  its headset had it made or followed.
- **The calculation finds this measure again**: 526 objects of 526 end in the same way, 0.15-0.38 s from the measured instants (medians). Over 2000 visits this Edge holds three
  rooms with the mesh within 30 s: three headsets, or six two by two; with a mesh for each request, two.
- **The row with four headsets was measured twice.** In the first attempt only 70% of the meshes came within 30 s: for two minutes or so a pass took up to three times
  as long, with a single object in it too, then it went back to its usual time. The same GPU drives this PC's screen, but what slowed it down was not found. That attempt is in
  `requests_4_prima_prova.csv`, in the same folder. The second one misses the 95% by one object (104 of 110).

**Computed for the RTX 3090** (32 places, objects taking turns, rooms of 120 s, 2000 visits for each number;
`visori_rtx3090_20261229/headsets/forecast_rtx_3090_32_per_room_1_2_4.md`), headsets held:

| People in each room | Meshes | First piece within 1 s | Mesh within 10 s | Mesh within 20 s | Mesh within 30 s | First piece within 1 s and mesh within 10 |
|---|---|---|---|---|---|---|
| 1 | | 93 | 78 | 93 | 93 | **78** |
| 2 | one each | at least 92 | 66 | 84 | 88 | **66** |
| 2 | one for both | 186 | 156 | 186 | 186 | **156** |
| 4 | one each | at least 92 | 48 | 76 | 88 | **48** |
| 4 | one for all | 372 | 312 | 372 | 372 | **312** |

- **What the Edge holds is a number of rooms, not of headsets**: 78 in the three cases, whoever is inside.
- **With a mesh for each, company makes it worse**: the people of a room ask at the same moment, 24 or 48 objects mostly in 5 to 8 seconds, and these waves are
  what makes the meshes late. So with four people in each room one mesh for all is worth 6.5 times as many headsets, not four.

**Measured on the RTX 3090** (31 December, `bash docker/run.sh --only shared`, about an hour; `benchmarks/results/visori_rtx3090_condivise_20261231`): the real
server, 32 places, one mesh for all, five minutes for each number of headsets. The row with one person in each room is the measure of 29 December (9.3h).

| Rooms | People in each | Headsets | Objects | First piece within 1 s | Whole mesh, median / 95% [s] | Mesh within 10 s | 20 s | 30 s |
|---|---|---|---|---|---|---|---|---|
| 60 | 1 | 60 | 1706 | 100% | 3.4 / 6.8 | 100% | 100% | 100% |
| 60 | 2 | **120** | 3411 | 100% | 2.1 / 6.3 | **100%** | 100% | 100% |
| 70 | 2 | 140 | 4008 | 100% | 2.8 / 10.0 | 94.99% | 100% | 100% |
| 80 | 2 | 160 | 4615 | 100% | 3.8 / 12.5 | 89% | 100% | 100% |
| 90 | 2 | 180 | 5191 | 100% | 5.4 / 15.7 | 75% | 99% | 100% |
| 60 | 4 | **240** | 6807 | 100% | 1.5 / 6.3 | **99.7%** | 100% | 100% |

- **It holds 60 rooms, whoever is inside**: 60, 120 and 240 headsets. With four people in each room only 240 were tried, so the limit may be higher.
- **140 headsets miss the 95% by one object** (3807 of 4008 in time, 3808 needed). It is a matter of chance: the same measure computed at 100 other moments holds
  120 headsets 100 times, 140 98 times, 160 55 times, 180 never.
- **The calculation finds every object again**: 24,032 of 24,032 end in the same way, 0.05-0.32 s from the measured instants (medians), with the passes 1.03 times as long as
  timed on their own. From this measure too it computes 156 and 312 headsets over 2000 visits.
- **The meshes are the same**: as many tokens and triangles as on 29 December for every object.
- With 120 headsets whoever finds a mesh already asked for has it whole after 0.7 s (median), whoever has it made after 3.4 s.

**Where it started from**, measured in the same run (`start`): 8 places, order of arrival, a mesh for each request, one person in each room.

| Headsets | Objects | First piece within 1 s | Whole mesh, median / 95% [s] | Mesh within 10 s | 20 s | 30 s |
|---|---|---|---|---|---|---|
| **5** | 139 | **99%** | 2.0 / 3.5 | 100% | 100% | 100% |
| 7 | 187 | 83% | 2.8 / 5.4 | 100% | 100% | 100% |
| 10 | 283 | 78% | 3.0 / 6.7 | 99.6% | 100% | 100% |
| 20 | 571 | 52% | 3.5 / 16.2 | 79% | 98% | 100% |

- **It holds 5 headsets** (6 were not tried), against 60 of today's server with one person in each room. The first piece gives way, not the mesh: a pass has no place left.
- Over 2000 visits it is 7, computed. With so few headsets five minutes hold few visits: at 100 other moments 7 headsets are held 82 times, 5 94 times, 10 51 times.

**The processor.** The lines go out once for each headset, so the server's program has more to write. A server with the RTX 3090's rhythm (a scripted model,
32 places, 14.4 ms a pass) and up to 240 simulated headsets, on this PC: the passes stay as long as with one headset per room (17-19 ms here), and the program uses
0.3 cores.

**The app in Unity's editor**, with the server on the GT 1030 and all the 12 objects in view at once, which another client had asked for 6.4 s before
(`StreamingSelfTest`, `-streamExpect shared`; `benchmarks/results/app_condivisa_20261230`). Each mesh is made once. The box and the lamp, finished
already, are there after 0.06 and 0.07 s; the other ten appear within 0.07 s with all the pieces they have so far and go on growing, and whoever came later waits for them 6.4 s less
than whoever asked first. The twelve meshes are the server's. The app is the one of 27 December: no new APK. Nobody has tried it with the Quest worn yet.

- **Nothing changes for whoever is alone in a room**: the lab's 60 headsets measured and 78 computed (9.3h) stand as they are.
- **What is assumed**: that the people of a room go round together and look at all the same objects. Coming together is the worst case for their waits: whoever came
  later would find the meshes ready. Looking at the same objects is the best one: a mesh that only one of them looks at is made for that one.

### 9.3j The headset helps when the Edge is full

With more objects than places in a pass the Edge leaves some half-way (9.3g), while the headset that waits for them has the same model in its
memory, the reserve (9.3c), and does nothing with it. Since 31 December it uses it (MeshInPainting with `--batch`, objects taking turns and the reserve ready;
the choice and the ways compared: `docs/superpowers/specs/2026-12-31-il-visore-aiuta-design.md`):

- **Which object**: one of its own that has pieces already and has received none for 1 s. Of these the last one it asked for, which the Edge
  would reach last. One at a time, from the tokens received.
- **The Edge is told** (`POST /help`) and from then on serves that object after all the others, with the places left over. It does not drop it.
- **Whoever finishes first wins.** If the Edge gets past the headset, the headset stops and may take another object; never the same one twice.
- **A mesh several people wait for** (9.3i) goes last only if all of them are making it by themselves.
- The tokens are the same, the model being greedy and in fp32 on both sides. If they ever differed, the Edge's would stay.

`quest.py session wifi --reserve --help-from-headset`, or EdgeControl: «Se è pieno»: «Aiuta il visore» (on by default) or «Si aspetta».
`ondemand_events.csv` says `help` for a mesh the headset finished this way, `reserve_events.csv` says `full`, the server's log `by headset`: it is not
an error. The simulated headsets of `--simulated N` do the same: they have no model, they wait for as long as a Quest 2 takes (1.65 s to
start again, 10.5 ms for each token received, 111 ms a pass: its sessions), then say that they have finished. The load on the server is the real one.

```powershell
python -m benchmarks.headsets --headsets 4 6 --help-from-headset --server-args "--backend model --model meshinpainting --batch 8 --no-quality"
python -m benchmarks.edge_model benchmarks/results/visori_rtx3090_20261229/headsets --help-from-headset
```

**Measured on the GT 1030**: five minutes each, `--batch 8`, rooms of 120 s, a headset in each, the same objects at the same instants.

| Headsets | Help | Objects | Whole mesh, median / 95% [s] | Mesh within 10 s | 20 s | 30 s |
|---|---|---|---|---|---|---|
| 4 | no | 107 | 19.5 / 37.0 | 21% | 53% | 82% |
| 4 | **yes** | 107 | 15.7 / 32.6 | 29% | 65% | **93%** |
| 6 | no | 158 | 33.1 / 57.0 | 15% | 33% | 44% |
| 6 | **yes** | 158 | 26.0 / 47.2 | 18% | 39% | **58%** |

- The first two rows were measured one after the other (`benchmarks/results/visori_gt1030_aiuto_controllo_20261231`, `visori_gt1030_aiuto_20261231`), the
  last one just after (`visori_gt1030_aiuto_6_20261231`); 6 without help is the measure of 28 December (9.3g). The first piece always comes within 1 s.
- **The calculation finds all of them again**: 107 objects of 107 and 158 of 158 end in the same way, 0.2 s from the measured instants with 4 headsets and 1.7 s with 6
  (medians).
- **A first attempt was disturbed**: the passes took 1.38 times as long as on their own instead of 1.06-1.09, and only 64% and 41% of the meshes came within 30 s. Timed on their own soon after,
  the passes were back to normal; what slowed them down was not found. It is in `visori_gt1030_aiuto_disturbata_20261231`.

**Computed for the RTX 3090** (32 places, rooms of 120 s, 2000 visits for each number; `visori_rtx3090_20261229/headsets/model_help.md`). Whole meshes in time, without help
and with it:

| Headsets | Within 10 s | Within 30 s | Whole mesh, 95% [s] | Finished by the headset |
|---|---|---|---|---|
| 72 | 98% → 98% | 100% → 100% | 8.1 → 6.9 | 0.2% |
| 78 | 95% → 97% | 100% → 99% | 10.0 → 8.3 | 0.6% |
| 85 | 87% → 93% | 100% → 99% | 13.4 → 11.4 | 1.4% |
| 93 | 56% → 88% | 100% → 97% | 18.4 → 16.0 | 3.2% |
| 97 | 20% → **84%** | 45% → **96%** | 63.3 → 18.9 | 4.0% |

- **The number held hardly moves: 78 → 81** (mesh within 10 s, first piece within 1 s). What changes is what happens beyond it: without help the queue grows without end from
  about 95 headsets on, with it the waits get longer by degrees.
- **It has a price**: a long mesh made by a headset may come after 30 s, so with 78 to 93 headsets a few more objects miss that limit than without help.
- Not measured on that card yet: `bash docker/run.sh --only help` (80 to 110 headsets, about half an hour).

**The app in Unity's editor**, the real server with only two places on the GT 1030, 12 objects in view at once (`StreamingSelfTest`, `-streamExpect help`;
`benchmarks/results/app_aiuto_20261231`): the twelve meshes are the server's. The headset's model finished the round table and the lamp; it had begun the laptop too, when the Edge got past it
and it left it. 70 frames per second while it generates. **Nobody has tried it on the Quest yet.** It needs the APK of 31 December, built that evening.

### 9.4 MeshAnything V2 running *on* the headset

Since 29 November the app can also run **MeshAnything V2** by itself on the Quest (EdgeControl, page **Sessione**, «Visore da solo»,
«Modello» MeshAnything V2). It reuses MeshPad's machinery (section 9.2): MeshPad's decoder *is* MeshAnything V2's
OPT-350M, so decoder, key/value cache and token decoding are the same C# code. What changes:

- **The input is the object's point cloud**, not its sketch: with MeshAnything V2 on the headset the objects show their
  points, and the app still generates only the objects in view, one at a time. Before encoding an object the app
  prepares what the edge server would prepare from the same cloud (`Assets/Scripts/OnDevice/PointInput.cs`, Python twin
  `models/mesh_wrappers/point_input.py`):
  1. **normals**: the server estimates them with Open3D (PCA of the 30 nearest points, then a consistent orientation).
     The headset computes the same PCA (the same directions on every point) and orients the normals along the same kind
     of spanning tree. Open3D's orientation also leaves out the neighbour links that are edges of a Delaunay
     tetrahedralisation, which the headset does not compute: the normals are the server's on convex objects (the box),
     on the furniture part of the points get the opposite orientation (see the note below). About 0.1 s for 2048 points
     on this PC's CPU;
  2. **8192 points**: the server repeats random points of the 2048 with numpy's random generator; the app reproduces
     that generator exactly, so it repeats the same points;
  3. the server's **normalisation** and the encoder's Fourier features.
- **Encoder**: Michelangelo's point encoder (24 blocks of width 768) and MeshAnything V2's two projections, 0.34 GB in
  fp16 (`MeshAnythingNetworks.cs`).
- **Decoder**: MeshPad's, without speculator (one token per step), greedy as MeshAnything V2's `main.py` and the server
  (one attempt). 0.6 GB in fp16, 1.2 GB in fp32.
- **The mesh** goes back to the object's frame as the server maps it; the OBJ in `ondevice_meshes/` is in that frame and
  the session summary computes its accuracy like the server's for point clouds.

The page's options are MeshPad's (table in 9.2) with two differences: «Nuvole» instead of «Schizzi» (on the headset at
start: normals and encoder for every object, then the encoder is freed; at each request; computed on the PC: the
encoder's output computed here from exactly the server's input, Open3D's normals included, so the headset needs no
encoder and no normals of its own), and no speculator. MeshAnything V2 needs more tokens than MeshPad for the same
object (no speculator, about 1440 tokens for the box): give a mesh more time («Limiti»).

```powershell
python models\export_ondevice.py --model meshanything                     # package, ~1 GB (weights in checkpoints)
python models\export_ondevice.py --model meshanything --scene demo_room   # + the scene's tokens, for "computed on the PC"
python models\export_ondevice.py --model meshanything --check             # reference vs the original (GPU fp16, as the server)
python tools\quest\quest.py session device --model meshanything --backend cpu --precision fp32 --objects box_01 --time-budget-s 900
```

**Without the real weights** (they were on the external disk): `export_ondevice.py --model meshanything
--random-weights --check --fixtures` writes a checkpoint with exactly the keys and shapes of Hugging Face's file and
random values (`checkpoints/random/`), exports it (`checkpoints/ondevice/meshanything_random/`, never copied to the
headset) and checks it like the real one: the original model loaded through the wrapper's own loader, the Python
reference, and the C# self-test (`-ondevicePackage checkpoints\ondevice\meshanything_random`; menu Tools > On-device).
Everything is checked except the meshes, which only the trained weights decide.

**With the real weights** (29 November, copied from the external disk): `--check` on the scene's box, with exactly the
server's input: the original model on the GT 1030 in fp16 (as the server) 1441 tokens in 64.5 s, 340 triangles; the
package's reference in fp32 the same 1441 tokens and 340 triangles. On 30 November, in Unity batch mode as in 9.2, the
C# self-test (`-ondevicePackage checkpoints\ondevice\meshanything`) gave the same 1441 tokens and 340 triangles, and the
app's whole path (`-executeMethod OnDeviceSelfTest.ReconstructFromCommandLine -ondeviceModel meshanything
-ondeviceObjects box_01 -ondeviceBudget 900`) generated the box in 294.5 s on the GT 1030 (Sentis GPU fp16, 203 ms per
step) with F-score 0.70, precision 0.60, recall 0.85, Chamfer-L2 0.00101: the server's mesh and accuracy.

**On the Quest 2** (30 November, `benchmarks/results/quest/20261130_113012_device`, CPU, fp32 weights, box only): ready
14.4 s after start, the box in **261.6 s** (180 ms per step, 5.6 tokens/s), the same 340-triangle mesh as the server
(F-score 0.70), about 4 times slower than the Edge on the GT 1030 (66 s); the app drops to 6 fps while generating.

**The normals, a limit of the input on the Edge too**: compared with the true normals of the scene's meshes, the
normals estimated from 2048 points point the right way on 100% of the box's points but only on about 45-86% of the
furniture's (thin boards: the 30 nearest points include both faces), whether estimated by Open3D on the server or on
the headset. MeshAnything V2 was trained with true normals. Since 20 December 2026 the Edge finds the faces of the cloud
first (section 8); the app, with the model on the headset, still estimates the normals point by point.

### 9.5 FastMesh running *on* the headset

Since 30 November the app can also run **FastMesh** (V1K) by itself on the Quest (EdgeControl, page **Sessione**, «Visore da solo»,
«Modello» FastMesh). The input is MeshAnything V2's (section 9.4): the object's point cloud, prepared on the headset as
the server prepares it (normals, the server's 8192 rows), with FastMesh's normalisation (longest side 1.9). FastMesh
builds a mesh in three steps, all of them on the headset:

1. **vertices**: an OPT-350M (MeshPad's decoder code, with FastMesh's "block" embedding and its positions clamped as
   FastMesh clamps them) generates only the vertices: an 8x8x8 *block* token when the block changes, then one 16x16x16
   *offset* token per vertex (7-bit coordinates). Sampled with FastMesh's settings (temperature 1.2, top-k 100,
   top-p 0.9), one attempt, as the server;
2. **refinement**: a 6-block transformer moves every vertex inside its 1/128 cell;
3. **faces**: a 24-block transformer looks at all the vertices at once and predicts which pairs are joined; the
   triangles are the 3-cliques of that graph, then the clean-up trimesh applies on the server (duplicates merged, no
   degenerate or repeated faces, no unused vertices).

Each step has its own copy of Michelangelo's point encoder; in the released weights the refiner's and the face
network's copies are identical, so the headset runs two encoders (the export checks it). The package,
`checkpoints/ondevice/fastmesh/`, is 1.72 GB in fp16: encoders 0.36 + 0.36 GB, vertex decoder 0.63 GB, refiner
0.15 GB, face network 0.34 GB. C#: `FastMeshNetworks.cs` (second encoder, refiner, face network, the pair logits a
block of 64 rows at a time) and `FastMeshMesh.cs` (vertices, triangles, clean-up); Python reference
`models/mesh_wrappers/ondevice_fastmesh.py`. The page's options are MeshAnything V2's («Nuvole», no speculator);
the timings CSV has three more columns (`vertices`, `refine_ms`, `faces_ms`).

```powershell
python models\export_ondevice.py --model fastmesh                       # package, ~1.7 GB (weights in checkpoints)
python models\export_ondevice.py --model fastmesh --scene demo_room     # + the scene's tokens, for "computed on the PC"
python models\export_ondevice.py --model fastmesh --check --check-device cpu   # reference vs the original, one network at a time
python tools\quest\quest.py session device --model fastmesh --objects box_01 --time-budget-s 900
```

**Checks.** On a tiny FastMesh built from the original classes the reference gives FastMesh's own numbers at every step
(`tests/test_ondevice_fastmesh.py`). With the real weights (`--check --check-device cpu`: FastMesh in fp32 is 4.4 GB, so
the original is loaded one network at a time, with the package's fp16 values), on the box with exactly the server's
input: the same conditions (relative difference ~1e-6), **the same 300 greedy tokens**, the same vertices, refined
vertices within 3e-8, the same 1450 edges and the same mesh (349 vertices, 1623 faces). With the checkpoint's own fp32
values (`--original-weights`) 2 edges of 1450 differ: what storing the package in fp16 changes.
In Unity batch mode (1 December, GT 1030, Sentis GPU fp16) the C# self-test (`-ondevicePackage
checkpoints\ondevice\fastmesh`; menu Tools > On-device > Self-test FastMesh) matches the reference at every step: the
normals (0 points oriented differently), the rows and FastMesh's normalisation; the three conditions within a relative
1e-5; **the same 300 greedy tokens** (155 ms per step); on the sampled sequence the same 349 vertices, the refined ones
within 3e-8, the same 1450 edges, 1623 triangles and cleaned mesh; and a sequence sampled in Unity with seed 0 gives
**the same 421 tokens and the same mesh as Python**. The app's whole path (`-executeMethod
OnDeviceSelfTest.ReconstructFromCommandLine -ondeviceModel fastmesh -ondeviceObjects box_01`) is ready 15 s after start
(encoders 0.69 GB; decoder, refiner and face network 1.08 GB in fp16) and generates the box in **70.5 s** (421 tokens,
159 ms per step, refiner 0.55 s, faces 0.96 s): 1623 triangles, F-score 0.519 (0.144 with the old 1.9 scale,
below). FastMesh
generates only the vertices: 421 tokens for the box against MeshAnything V2's 1441 (294.5 s on the same GPU). New APK built on
1 December (88 MB).

**On the Quest 2** (4 December, Sentis CPU, fp32 weights, «anche senza guardarli»;
`benchmarks/results/quest/20261204_161423_device`): ready 75.6 s after start; **six meshes out of six**, 181-194 ms per
step (as MeshAnything V2's decoder on the same CPU), 5.2-5.6 tokens/s, refiner 4.7-13.3 s, faces 10.1-31.4 s: box 96.8 s
(the same 421 tokens and mesh as on the PC with seed 0), bookcase 107.5 s, chair 228.8 s, bench 243.8 s, lamp 271.1 s,
table 342.4 s (1514 tokens, the package's limit). **F-score 0.52-0.68, the best of the models tried on the headset.**
But 6 fps while generating, the app at 3.3 GB and the headset's free memory down to 0-782 MB (median 184): fp16
weights would halve the 2.1 GB of decoder, refiner and face network.

**The output scale, corrected on 1 December (on the Edge too).** Until then the server mapped FastMesh's vertices
back with `output_scale` 1.9 (`FastMeshWrapper`), assuming they fill [-0.5, 0.5] like MeshAnything V2's. They come out
at half the normalised cloud instead (ratio 0.49-0.50 on every axis: FastMesh's training meshes fill 95% of that
frame), so every FastMesh mesh was about 5% too small and the F-score at 1% punished it hard. Now it is 2, on the server
and in the package (the headset reads it from there: no new APK). FastMesh's earlier F-scores (Phase 1) were measured
with 1.9.

| Object (seed) | F-score with 1.9 (before) | F-score with 2.0 (now) |
|---|---|---|
| box (0, 1, 2) | 0.146, 0.103, 0.121 | 0.520, 0.652, 0.571 |
| chair (0, 1) | 0.367, 0.369 | 0.688, 0.653 |
| table (0) | 0.351 | 0.611 |

### 9.6 MeshInPainting (Claudia's model), with the Edge server

[MeshInPainting](https://github.com/Allyjuke96/MeshInPainting) is Claudia's model: a fork of MeshPad (from the same
commit we use) that keeps MeshPad's image encoder (the same RADIO v2.5-H, bit for bit) and replaces the decoder with a
smaller one, a Llama-style transformer of about 151 million parameters (30 layers, width 768, 12 attention heads with 3
key/value heads) trained by her on about 1000 meshes of at most 300 faces. It writes the same tokens as MeshAnything V2
and MeshPad, one per step (no speculator), and decodes **greedily**: the same sketch always gives the same mesh. The
reference weights are `ss_ctrl` (her README).

```powershell
python models/setup_models.py --models meshinpainting      # her code (pinned) + spec_long and ss_ctrl weights + RADIO
python models/check_meshinpainting.py                      # our wrapper vs her own pipeline, box and chair
python models/test_meshpad.py --model meshinpainting --scene   # the six objects of demo_room, on the GPU if any
python -m edge.server --backend model --model meshinpainting --time-budget-s 240
```

- **Her code, unchanged**: `models/mesh_wrappers/meshinpainting.py` imports her classes and calls her `generate()`;
  the adaptations are MeshPad's (RADIO from the pinned clone and on the CPU on a small GPU, the network built empty and
  filled from `addition.pth` part by part) plus: her imports of `third_party.MeshAnythingV2...` point to our clone of
  MeshAnything V2 (same commit), every weight goes through fp16 as her loader does (`model.half()`), and `peft`, which
  her loader imports for LoRA checkpoints only, is not needed.
- **The sketch's strokes are red**: for a generation from scratch her training data (as MeshPad's) mark the strokes to
  add in red (red channel all white, strokes black in green and blue), and the MeshPad demo has a "Make Strokes Red"
  box for the same reason. The server receives the usual black-and-white PNG and colours it.
- **Checked against her pipeline** (`check_meshinpainting.py`: her `load_add_model`, `.float()`, `generate()`): on the
  CPU in fp32 our wrapper gives the same tokens and the same mesh (box: 42 tokens, 12 triangles; chair: 662 tokens,
  130 triangles); on the GT 1030 in fp16, as the server runs it, too.
- **On this PC**: decoder on the GPU in fp16 (0.36 GB of VRAM at most), RADIO on the CPU (2.0-2.5 s per sketch);
  loading 11-24 s; 56-59 ms per decoder step, one token per step (about 17 tokens/s; MeshPad makes 36-38 with its
  speculator).
- **On the headset with the server**: the app needs no change (it sends sketches whenever `/health` says the server
  takes them). EdgeControl, Sessione page, «Server Edge», model **MeshInPainting**, then «Avvia solo il server» or
  «Avvia sessione», as for MeshPad in section 9.1. Several objects together: section 9.3b.

The six objects of `demo_room` on the GT 1030 (`benchmarks/results/meshinpainting_20261202_110531/`, with
`confronto.png`), next to MeshPad's results on the same objects (section 9.1, sampled, several seeds):

| Object | Time | Tokens | Triangles | F-score (best rotation) | MeshPad: time, F-score |
|---|---|---|---|---|---|
| box | 6.8 s | 42 | 12 | 0.59 | 5-7 s, 0.67-0.75 |
| lamp | 16.1 s | 222 | 44 | 0.51 | 9-43 s, 0.46-0.71 |
| chair | 42.1 s | 662 | 127 | 0.27 | 25-38 s, 0.61-0.67 |
| bookcase | 21.5 s | 306 | 28 | 0.11 | 25-37 s, 0.41-0.66 |
| table | 10.5 s | 128 | 20 | 0.19 | 16-20 s, 0.50-0.69 |
| bench | 36.0 s | 558 | 36 | 0.09 | 20-32 s, 0.64-0.68 |

The box and the lamp come out right and the chair is recognisable; the table, the bookcase and the bench do not
(tried on the Quest 2 on 2 December: the same meshes). Neither her sampled decoding (`--sample`: temperature 0.8,
top-k 50, top-p 0.95; 3 seeds) nor black strokes instead of red change the picture: the table reaches 0.41 at best, the
bookcase 0.20, the bench 0.17, all far below MeshPad (`prova_campionata_rosso_nero.json` in the results folder;
`docs/stato_progetto.md` §0.8). The server stays greedy with red strokes, as her code.

On simple objects (3 December, as the model's author suggested) it is close to MeshPad: box 0.59, laptop 0.63, lamp
0.51, monitor 0.38, microwave 0.23 (MeshPad 0.09-0.75 on the same objects), while the cylinder, the trash can and the
round table come out wrong (`benchmarks/results/meshinpainting_semplici_20261203/` and `meshpad_semplici_20261203/`).
`demo_room` gained those six simple objects on an outer ring (cylinder, microwave, trash can, monitor, laptop, round
table); the first six are unchanged.

**The `spec_long` weights** (3 December; **the default variant**, `--variant ss_ctrl` for the reference weights;
EdgeControl: advanced options, variant): the same network
trained together with its speculator, which adds y and z to every x the decoder writes, so it must be run with
`speculator.pth` (IBM's `MLPSpeculator`, from fms-extras and foundation-model-stack at the commits of her README, cloned
by `setup_models.py`). Checked against her pipeline: the same tokens (box 42, laptop 884). On the GT 1030 it needs about
2.7x fewer decoder passes and makes 28-42 tokens/s instead of 13-17 (MeshPad: 36-38): the same sequence takes half the
time (lamp 16.6 → 8.4 s, microwave 32 → 15 s), but it sometimes writes longer ones (laptop 139 → 884 tokens). Eight
simple objects took 129 s instead of 210, the six scene objects 104 s instead of 133; the accuracy is about the same
(better on the trash can, the tables and the chair, worse on the laptop, the box and the monitor).

**Flat shading of the Edge meshes (2 December, all generative models).** The server's `.glb` used to carry positions
only; glTFast then computes the normals with `Mesh.RecalculateNormals()`, averaging them over the triangles that share a
vertex, so an 8-vertex box was lit like a smooth bar of soap, with no edges (`illuminazione_visore.png` in the results
folder simulates it). The backends of the generative models now send every triangle with its own three vertices and its
normal (`export_glb(mesh, flat=True)`; the mock and the classical methods are unchanged): no new APK is needed, the
`.glb` grows about 2-4x (box 1.1 → 1.9 KB, a 127-triangle chair 3.2 → 11.6 KB). The meshes generated on the headset
itself were already flat.

### 9.7 MeshInPainting running *on* the headset

Since 3 December the app can also run **MeshInPainting** with the `spec_long` weights (section 9.6) by itself on the
Quest (EdgeControl, page **Sessione**, «Visore da solo», «Modello» MeshInPainting). It reuses MeshPad's machinery (section 9.2): the
same RADIO encoder (MeshInPainting's is identical, plus her `vision_norm`), the same sketches, the same cache and
runtime. What is new is the decoder, written for Sentis in `Assets/Scripts/OnDevice/LlamaNetworks.cs`: Llama layers
(RMSNorm, rotary positions, 12 query heads sharing 3 key/value heads, SwiGLU MLP, biases), so the cache keeps only the 3
key/value heads, about 45 KB per token against MeshPad's 192 KB. The details of her pipeline that change the result are
reproduced: the strokes are red, every weight goes through fp16 as her loader does, the face-id embedding has her 16
categories, the first decoder step feeds the start token again (her `generate` does), and the speculator (IBM's
`MLPSpeculator`) reads the decoder's last four hidden states and adds y and z to every x. Decoding is greedy, one
attempt per object, as on the server; the speculator is always on (the page hides its box: `spec_long` was trained
with it).

The package, `checkpoints/ondevice/meshinpainting/`, is 1.5 GB in fp16: encoder 1.18 GB, decoder 0.28 GB, speculator
0.04 GB (+ 3.5 MB for the sketches of `demo_room` computed on the PC). Python reference:
`models/mesh_wrappers/ondevice_meshinpainting.py`.

```powershell
python models\export_ondevice.py --model meshinpainting                     # package (spec_long), ~1.5 GB
python models\export_ondevice.py --model meshinpainting --scene demo_room   # + the scene's tokens, for "computed on the PC"
python models\export_ondevice.py --model meshinpainting --check --fixtures  # reference vs her own pipeline; Unity self-test files
python tools\quest\quest.py session device --model meshinpainting --backend cpu --precision fp32 --objects box_01
```

**Checks.** On a tiny ShapeLlama built from her classes the reference gives her logits with the cache and the repeated
start token, her face ids and her speculator's choices (`tests/test_ondevice_meshinpainting.py`). With the real weights
(`--check`) the reference writes the same tokens as her own pipeline on the box (42) and on the laptop (884 tokens,
342 steps). In Unity batch mode (3 December, GT 1030) the C# self-test (menu Tools > On-device > Self-test
MeshInPainting) matches the reference at every step: the sketch's pixels (0 different), the encoder within a relative
6e-5, **the same 43 greedy tokens** with the logits within 3e-5 and the speculator equal at every step, the same 12
triangles, also while the cache grows (5 times, bit for bit) and on Sentis' CPU backend (logits within 1.2e-5). The app's
whole path (`-executeMethod OnDeviceSelfTest.ReconstructFromCommandLine -ondeviceModel meshinpainting`) is ready 13 s
after start (encoder at start, then freed; decoder and speculator 329 MB) and gives **the same triangles as the
server** on four simple objects:

| Object | Tokens | Steps | In Unity, GT 1030 (Sentis GPU fp16) | Tokens/s | Server, GT 1030 (PyTorch, section 9.6) |
|---|---|---|---|---|---|
| box | 43 | 14 | 1.8 s | 36.6 | 5.7 s |
| lamp | 223 | 82 | 6.7 s | 34.4 | 8.4 s |
| microwave | 480 | 173 | 14.2 s | 34.5 | 14.9 s |
| laptop | 885 | 342 | 27.7 s | 32.2 | 27.1 s |

The server's times include the sketch's encoding on the CPU (1.8-2.6 s), done at start in the app; the steps are the
same (same sequences). On the same GPU Sentis is only 1.1-1.2 times slower than PyTorch here (81-84 ms per step against
65-73), while for MeshPad it was 1.5-2.3 times slower: the decoder is half the size and its cache a quarter. With Sentis' CPU backend on this PC (i5-9400) it makes 8.1 tokens/s (MeshPad:
3.5).

**First try on the Quest 2** (3 December, new APK, Sentis GPU, fp32 weights, encoder at start;
`benchmarks/results/quest/20261203_174056_device`): ready 56.7 s after start (six sketches encoded on the headset's
GPU, 7.5 s each); **the lamp in 51.8 s and the bench in 139.0 s** (670-684 ms per step, 4.3-4.5 tokens/s), **the same
meshes as the server**, triangle by triangle; 14 fps while generating, GPU at 81%. Per step that is 1.7 times faster
than MeshPad on the same GPU (1.13 s), but slower than MeshPad on the Quest's CPU (212-306 ms per step, section 9.2) and
6.5-8 times slower than the Edge server (lamp 7.6-8.0 s, bench 16.9-18.2 s).

**Second try, Sentis CPU, fp32 weights** (4 December, `benchmarks/results/quest/20261204_152416_device`, the same six
objects): ready 62.8 s after start; **six meshes out of six**, 107-111 ms per step, 25-28 tokens/s: **6.2 times faster
than the headset's GPU** (lamp 10.4 s instead of 51.8) and only 1.1-1.4 times slower than the Edge server on the GT 1030:

| Object | Tokens | Quest 2 CPU | Quest 2 GPU | Edge server (GT 1030) |
|---|---|---|---|---|
| box | 43 | 3.3 s | – | 5.2 s |
| lamp | 223 | 10.4 s | 51.8 s | 8.0 s |
| table | 350 | 15.5 s | – | 11.1 s |
| bench | 591 | 25.4 s | 139.0 s | 18.2 s |
| bookcase | 856 | 36.5 s | – | 33.2 s (1043 tokens) |
| chair | 873 | 36.7 s | – | 28.0 s |

The same meshes as the server, triangle by triangle, except the bookcase: there the server's fp16 flips a near-tie of
the greedy decoding (the Python reference in fp32 writes the headset's 856 tokens). 19 fps while generating (CPU at
79%), the app's memory 1.4 GB. On 4 December the GPU (fp32) on the same six objects (`quest/20261204_170827_device`) gave the same meshes as the
CPU, each 3.5-5.6 times slower (box 11.6 s, lamp 52.2 s, table 81.5 s, bench 138.9 s, bookcase 201.5 s, chair 206.2 s). MeshPad on the GPU (fp32, same day, `quest/20261204_173014_device`) also gave the CPU's meshes, 4.0-4.8 times
slower (box 79.9 s, chair 505.7 s). The GPU was slow because of how Sentis used it: with our own kernels it is faster than the CPU (section 9.9).

### 9.8 MeshInPainting from point clouds

A second checkpoint of the same model, `spec_point_cloud_cong`, is conditioned on a point cloud instead of a sketch:
MeshAnything V2's frozen point encoder (8192 points with normals, 257 condition tokens) in front of the same decoder.
It was trained on meshes with fewer than 300 faces.

```powershell
python models/setup_models.py --models meshinpainting_pc
```

```powershell
python models/check_meshinpainting_pc.py
```

```powershell
python -m edge.server --backend model --model meshinpainting_pc
```

```powershell
python -m benchmarks.points_scene --model meshinpainting_pc
```

On the six-plus-six objects of `demo_room` (GT 1030, 180 s limit) it finishes 9 of 12 in 4-36 s with a mean F-score of
0.17 (0.24 from 8192 true points and normals). FastMesh on the CPU finishes 12 of 12 in 52-254 s with 0.60;
MeshAnything V2 on the GPU finishes only the box. The wrapper produces the same tokens as the author's pipeline.

Since 21 December 2026 the server gives it the same input as MeshAnything V2 (section 8: 8192 points spread on the faces
found in the headset's cloud, one sample) and stops a sequence at the longest of her training, `max_token` in `args.yaml`
(1790 tokens: her Llama has 2048 positions). Before, the monitor, the bench and the trash can ran to 10,083 tokens, 70 s
each on the RTX 3090. Mean F-score of the room 0.14 -> 0.24 (GT 1030). Even given clouds made exactly as in her training
(her dataset's processing and her `point_cloud_from_mesh`) it stays between 0.05 and 0.38 on most objects: as her README
says, point-cloud conditioning did not improve on the sketches. Her training normals point inwards on half of the faces,
because her dataset sorts the vertices of every face.

### 9.9 The headset's GPU with our own kernels

Until 23 December the Quest 2's GPU was 4-6 times slower than its CPU with both sketch models, and the room dropped to
7-14 fps. The cause, measured on the headset (`quest/20261223_132028_device`): Sentis' matrix kernel always computes
blocks of 64 rows, and a decoder pass has 3 (3.36 ms for 3 rows, 3.39 for 64). Our product for the same weights takes
0.14 ms, 24 times less; with the encoder's 204 rows 24.3 ms instead of 68.4.

`Assets/Scripts/OnDevice/GpuDecoder.cs` and `GpuEncoder.cs` (shaders in `Resources/OnDevice/`) run MeshInPainting and MeshPad
without Sentis: weights as fp16 textures, sums in fp32, the choice of the token (greedy, or sampled) and the speculator inside
the pass, the passes queued without waiting for the readback. `GpuPace` gives each frame as much work as the headset
takes without losing frames. MeshAnything V2 and FastMesh stay on Sentis.

Quest 2, encoder at start, the same meshes as the CPU's vertex by vertex. MeshInPainting: the whole room, 12 objects one after the
other (`quest/20261223_152803_device`, against the CPU's `20261214_124446_device`, whose frame rate was brought to 72 fps by dividing its
work too); MeshPad: the whole room too (`20261223_153717_device`), against the objects measured on the CPU:

| | Sentis, GPU | CPU, at 72 fps | our kernels, GPU |
|---|---|---|---|
| MeshInPainting, box (43 tokens) | 11.6 s | 4.0 s | **2.7 s** |
| MeshInPainting, lamp (223) | 52.2 s | 12.3 s | **7.8 s** |
| MeshInPainting, chair (873) | 206.2 s | 42.7 s | **32.8 s** |
| MeshInPainting, whole room (12) | | 336 s | **249 s** |
| MeshPad, box (202) | 79.9 s | 22.5-23.3 s | **13.0 s** |
| MeshPad, lamp (241) | 94.8 s | 24.0 s (*) | **13.4 s** |
| MeshPad, chair (1218) | 505.7 s | 106.0 s (*) | **63.4 s** |
| MeshPad, whole room (12) | | | **397 s** |
| fps while decoding, mean | 7-14 | 65-72 | **71-72** |
| encoder, one sketch | 7.5 s | 10.1-10.5 s at 22-30 fps | **3.9-4.5 s** at 72 fps (the first 7.5 s) |
| CPU used while decoding | | 71-81% | **18-22%** |

(*) 4 December, before the CPU's work was divided: 13 fps. The GPU is faster than the CPU on each of the 12 objects (18-41% less time); in the four
minutes of the room one second was below 65 fps, when it opened, and the reported temperature went from 27 to 29 °C. MeshPad's
room took 6.6 minutes, with 4 seconds below 65 fps (the lowest 59) and 29 to 32 °C; the whole room with MeshPad on the CPU at 72 fps was never measured.

The encoder and the decoder are chosen separately (`--encoder-backend`, `--backend`; «Encoder» and «Decoder» in EdgeControl).
Choosing the model in EdgeControl sets both: the GPU with these two models, the CPU with the others; either can then be changed. From the
command line the default is `auto`, the same rule applied by the app (`OnDeviceSettings.Choose`). The reserve (9.3c) still decodes on the CPU: there the GPU has not been tried. `quest.py session device --gpu-bench`
also writes the GPU's own time for a sketch and for whole passes in `ondevice_load.csv`: 3.1 s, and 33 ms (MeshInPainting) and
42 ms (MeshPad) per pass at the beginning of a sequence.

## Notes and known limits

- **Windows and VRAM**: with the driver's "CUDA Sysmem Fallback Policy" (on by default), allocations beyond the VRAM
  end up in system RAM instead of raising OOM.
  - The run "works", but much more slowly.
  - The report flags it with `vram_spilled_to_system_ram`.
  - To get the classic OOM: NVIDIA Control Panel → Manage 3D settings → CUDA Sysmem Fallback Policy → *Prefer No Sysmem Fallback*.
- With 8 GB of RAM, close the other applications before real runs, in particular for FastMesh (1.1 B parameters, 4.4 GB in fp32).
  - The weights are loaded in streaming, so the peak does not double.
  - TreeMeshGPT is loaded with mmap.
  - The working set may still be paged out.
- The upstream sources are not modified: all adaptations are runtime patches in `models/mesh_wrappers/`.
