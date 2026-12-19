"""Reconstruction backends of the edge server, plus the binary point cloud wire format.

A backend turns a sparse point cloud into a triangle mesh expressed in the *same frame as the input points*, or (MeshPad and
MeshInPainting, ``input_kind`` "sketch") a sketch image of an object into a mesh in the object's local frame: bounding box centred at the
origin, longest side 1, +Y up, as the scene's point clouds (data/scenes/build_scene.py).

* ``MockBackend``  convex hull of the points (+ optional artificial delay). No weights, no GPU, a few ms:
  used to develop and test the headset <-> edge protocol on a weak PC. For a sketch it answers a unit box.
* ``ModelBackend`` one of the generative models through ``models/mesh_wrappers``. The network is
  loaded once at start-up and kept in memory; each request only pays preprocessing + generation.
* ``BatchedSketchBackend`` MeshPad with the sketches of several requests generated together (--batch N): the
  objects in view are ready sooner, each with the mesh it would get alone.
* ``ClassicalBackend`` a classical surface reconstruction (``mesh_wrappers.classical``: convex hull, alpha shape,
  Ball Pivoting, Poisson), milliseconds on the CPU, no weights: the baseline the generative models must beat.

Torch and the upstream code are imported lazily, so the mock backend starts in about a second.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import trimesh

from mesh_wrappers.mesh_io import cleanup, transform_vertices, triangles_to_mesh
from mesh_wrappers.pointcloud import estimate_normals, resample, unit

# ----------------------------------------------------------------------------- wire format
# A point cloud travels as raw little-endian float32: N x 3 (xyz) or N x 6 (xyz + normals), no header.
# 2048 points = 24 KB, i.e. exactly the "sparse storage" footprint the headset would keep in memory.
POINT_FORMATS = {"xyz": 3, "xyzn": 6}
MIN_POINTS = 16
MAX_POINTS = 200_000


def decode_points(body: bytes, fmt: str = "xyz") -> tuple[np.ndarray, Optional[np.ndarray]]:
    """Raw request body -> (xyz[N,3], normals[N,3] or None). Raises ValueError with a readable message."""
    cols = POINT_FORMATS.get(fmt)
    if cols is None:
        raise ValueError(f"unknown format {fmt!r}: use one of {', '.join(POINT_FORMATS)}")
    stride = cols * 4
    if not body:
        raise ValueError("empty body: send the points as little-endian float32 values")
    if len(body) % stride:
        raise ValueError(f"body is {len(body)} bytes, not a multiple of {stride} "
                         f"(format {fmt} = {cols} float32 per point)")
    n = len(body) // stride
    if not MIN_POINTS <= n <= MAX_POINTS:
        raise ValueError(f"{n} points received, expected between {MIN_POINTS} and {MAX_POINTS}")
    arr = np.frombuffer(body, dtype="<f4").reshape(n, cols).astype(np.float32)
    if not np.isfinite(arr).all():
        raise ValueError("the point cloud contains NaN or infinite values")
    xyz = np.ascontiguousarray(arr[:, :3])
    normals = np.ascontiguousarray(arr[:, 3:6]) if cols == 6 else None
    return xyz, normals


def encode_points(xyz: np.ndarray, normals: Optional[np.ndarray] = None) -> bytes:
    arr = xyz if normals is None else np.concatenate([xyz, normals], axis=1)
    return np.ascontiguousarray(arr, dtype="<f4").tobytes()


# A sketch travels as an image file (PNG, about 1-2 KB for MeshPad's 224x224 black-on-white drawings): format=sketch.
MAX_SKETCH_BYTES = 8 * 2**20


def decode_sketch(body: bytes) -> np.ndarray:
    """Request body (an image file) -> (224, 224) bool strokes. Raises ValueError with a readable message."""
    from mesh_wrappers.sketch import load_sketch

    if not body:
        raise ValueError("empty body: send the sketch as an image file (PNG)")
    if len(body) > MAX_SKETCH_BYTES:
        raise ValueError(f"sketch of {len(body)} bytes: more than {MAX_SKETCH_BYTES} bytes")
    strokes = load_sketch(body)
    if not strokes.any():
        raise ValueError("the sketch is blank: no dark strokes on the light background")
    return strokes


def unit_box() -> trimesh.Trimesh:
    return trimesh.creation.box(extents=(1.0, 1.0, 1.0))


def export_glb(mesh: trimesh.Trimesh, flat: bool = False) -> bytes:
    """flat: every triangle with its own three vertices and its normal (NORMAL attribute). Without normals glTFast
    calls Mesh.RecalculateNormals(), which averages the normals of the triangles sharing a vertex: a generated
    low-poly mesh (a box of 8 vertices) is then shaded like a smooth blob, its edges gone. The backends of the
    generative models set flat_shading; the mock and the classical methods keep shared vertices."""
    if not flat or len(mesh.faces) == 0:
        return mesh.export(file_type="glb")
    soup = trimesh.Trimesh(vertices=np.asarray(mesh.vertices)[np.asarray(mesh.faces)].reshape(-1, 3),
                           faces=np.arange(3 * len(mesh.faces)).reshape(-1, 3), process=False)
    soup.vertex_normals = np.repeat(np.asarray(mesh.face_normals), 3, axis=0)
    return soup.export(file_type="glb", include_normals=True)


# ----------------------------------------------------------------------------- results / errors
class ReconstructionError(RuntimeError):
    """The backend ran but produced no usable mesh. ``status_code`` is the HTTP status to answer with."""

    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class Reconstruction:
    mesh: trimesh.Trimesh
    timings_ms: dict[str, float]          # preprocess / inference / postprocess
    info: dict = field(default_factory=dict)


# ----------------------------------------------------------------------------- mock backend
def hull_mesh(xyz: np.ndarray) -> trimesh.Trimesh:
    """Convex hull of the cloud; axis-aligned box if the points are degenerate (coplanar / collinear)."""
    try:
        hull = trimesh.PointCloud(xyz).convex_hull
        if len(hull.faces):
            return hull
    except Exception:  # scipy QhullError on flat inputs
        pass
    lo, hi = xyz.min(0), xyz.max(0)
    extents = np.maximum(hi - lo, 1e-3 * max(float(np.max(hi - lo)), 1e-3))
    return trimesh.creation.box(extents=extents, transform=trimesh.transformations.translation_matrix((lo + hi) / 2))


class MockBackend:
    """Fake reconstruction: geometrically tied to the input (same position/size) but computed in ms."""

    input_kind = "both"

    def __init__(self, delay_s: float = 0.0, max_batch: Optional[int] = None):
        """max_batch: as MeshPad's --batch, up to this many requests at once (each sleeps its delay in parallel), to
        try a client that keeps several requests open without a model."""
        self.delay_s = float(delay_s)
        self.max_batch = int(max_batch) if max_batch else 1
        self.batching = max_batch is not None

    def describe(self) -> dict:
        return {"backend": "mock", "model": "convex-hull", "simulated_inference_s": self.delay_s,
                "input": self.input_kind, "max_batch": self.max_batch}

    def reconstruct(self, xyz: np.ndarray, normals: Optional[np.ndarray] = None, seed: int = 0) -> Reconstruction:
        t0 = time.perf_counter()
        mesh = hull_mesh(xyz)
        if self.delay_s > 0:  # simulates a model busy on the GPU: later requests queue behind it
            time.sleep(self.delay_s)
        inference_ms = (time.perf_counter() - t0) * 1e3
        return Reconstruction(mesh, {"preprocess": 0.0, "inference": inference_ms, "postprocess": 0.0},
                              {"method": "convex_hull"})

    def reconstruct_sketch(self, strokes: np.ndarray, seed: int = 0) -> Reconstruction:
        """A unit box filling the object's local frame: enough to test the image protocol without a model."""
        t0 = time.perf_counter()
        if self.delay_s > 0:
            time.sleep(self.delay_s)
        return Reconstruction(unit_box(), {"preprocess": 0.0, "inference": (time.perf_counter() - t0) * 1e3,
                                           "postprocess": 0.0}, {"method": "unit_box"})


# ----------------------------------------------------------------------------- real models
class ClassicalBackend:
    """Classical surface reconstruction of the points (mesh_wrappers.classical). The headset sends points only, so the
    normals that Ball Pivoting and Poisson need are estimated here, as for the generative models (preprocess)."""

    input_kind = "points"

    def __init__(self, method: str = "ball_pivoting", target_faces: Optional[int] = None):
        from mesh_wrappers import classical

        if method not in classical.METHODS:
            raise RuntimeError(f"unknown method {method!r}; choose one of {', '.join(classical.METHODS)}")
        self.method, self.target_faces = method, target_faces or None
        self.label = classical.LABELS[method]
        # One small reconstruction now, so that loading Open3D (~2 s) is not paid by the first request. A bumpy ball,
        # not an exact sphere: points all on one sphere are a degenerate case for the alpha shape (no triangles). It
        # is only a warm-up, so whatever happens the server starts.
        rng = np.random.default_rng(0)
        ball = rng.normal(size=(512, 3))
        ball *= ((1.0 + 0.05 * rng.standard_normal(len(ball))) / np.linalg.norm(ball, axis=1))[:, None]
        try:
            self.reconstruct(ball.astype(np.float32))
        except (ReconstructionError, ValueError, IndexError, RuntimeError):
            pass

    def describe(self) -> dict:
        return {"backend": "classical", "model": self.method, "model_display": f"{self.label} (classical)",
                "target_faces": self.target_faces or 0, "input": self.input_kind}

    def reconstruct_sketch(self, strokes: np.ndarray, seed: int = 0) -> Reconstruction:
        raise ReconstructionError(f"{self.label} reconstructs point clouds, not sketches: send format=xyz", 400)

    def reconstruct(self, xyz: np.ndarray, normals: Optional[np.ndarray] = None, seed: int = 0) -> Reconstruction:
        from mesh_wrappers import classical

        t0 = time.perf_counter()
        normals_source = "unused"
        if self.method in classical.NEEDS_NORMALS:
            if normals is None:
                normals, normals_source = estimate_normals(xyz), "estimated-open3d"
            else:
                normals, normals_source = unit(normals), "client"
        t1 = time.perf_counter()
        result = classical.reconstruct(xyz, normals, self.method, self.target_faces)
        if len(result.mesh.faces) == 0:
            raise ReconstructionError(f"{self.label} produced no triangles from these {len(xyz)} points", 422)
        return Reconstruction(result.mesh, {"preprocess": (t1 - t0) * 1e3, "inference": result.seconds * 1e3,
                                            "postprocess": 0.0},
                              {"method": self.method, "normals_source": normals_source, **result.params})


def package_text(manifest: dict) -> str:
    """The on-device package a backend runs from: "package meshpad 1a2b3c4d · 3 safetensors · 1.84 GB"."""
    from mesh_wrappers.progress import size_text

    files = manifest.get("files", {})
    name = " ".join(x for x in (manifest.get("kind") or manifest.get("model"), manifest.get("variant"),
                                str(manifest.get("id", ""))[:8]) if x)
    return f"package {name} · {len(files)} safetensors · {size_text(sum(int(f.get('bytes', 0)) for f in files.values()))}"


def encoder_text(manifest: dict, where: str) -> str:
    """Its image encoder: "encoder.safetensors 1.18 GB · RADIO v2.5-H 632.9 M · cpu fp32 (mmap)"."""
    from mesh_wrappers.progress import params_text, size_text

    enc = manifest.get("files", {}).get("encoder", {})
    return (f"{enc.get('name', 'encoder.safetensors')} {size_text(int(enc.get('bytes', 0)))} · RADIO v2.5-H "
            f"{params_text(manifest.get('params', {}).get('encoder', 0))} · {where}")


def vram_text(torch, device: str) -> str:
    from mesh_wrappers.progress import size_text

    free, total = torch.cuda.mem_get_info(torch.device(device))
    return f"VRAM {size_text(total - free)}/{size_text(total)}"


class ModelBackend:
    """MeshAnything V2 / FastMesh / TreeMeshGPT / MeshInPainting (points) (point clouds) or MeshPad / MeshInPainting
    (sketches), loaded once and reused."""

    SKETCH_ATTEMPTS = 3  # MeshPad's demo: when a sampled sequence does not decode, "try again with different sampling"
    flat_shading = True  # low-poly "artist" meshes: sent with one normal per triangle (export_glb)

    def __init__(self, model: str, variant: Optional[str] = None, device: str = "auto", precision: str = "auto",
                 attn: str = "auto", time_budget_s: Optional[float] = None, max_new_tokens: Optional[int] = None,
                 upsample: str = "repeat", encoder_device: str = "auto", progress=None):
        """progress: told each step of the load (edge.startup.StartupStatus: begin / advance)."""
        import mesh_wrappers.loading  # noqa: F401  (points HF_HUB_CACHE at checkpoints/ before transformers loads)
        import torch

        from benchmarks.profiler import StageTimer
        from mesh_wrappers import flash_shim
        from mesh_wrappers.progress import following, quiet
        from mesh_wrappers.registry import get_wrapper_class

        p = progress if progress is not None else quiet

        self._torch = torch
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        elif device.startswith("cuda") and not torch.cuda.is_available():
            raise RuntimeError("CUDA requested but torch.cuda.is_available() is False")
        if precision == "auto":  # fp16 weights: fits a 2 GB GPU and halves the bytes read per token
            precision = "fp16-full" if device.startswith("cuda") else "fp32"
        self.device, self.precision = device, precision
        self.time_budget_s, self.max_new_tokens, self.upsample = time_budget_s, max_new_tokens, upsample

        cls = get_wrapper_class(model)
        self.input_kind = getattr(cls, "input_kind", "points")
        extra = {"encoder_device": encoder_device} if self.input_kind == "sketch" else {}
        self.wrapper = cls(variant=variant, device=device, precision=precision, **extra)
        if not self.wrapper.repo_available():
            raise RuntimeError(f"{self.wrapper.display_name}: code not found in {self.wrapper.repo_dir}; "
                               f"run: python models/setup_models.py")
        ok, msg = self.wrapper.weights_available()
        if not ok:
            raise RuntimeError(f"{self.wrapper.display_name}: weights not available ({msg}); "
                               f"run: python models/setup_models.py --models {self.wrapper.name}")
        self.wrapper.attn_backend = ("n/a (native SDPA)" if self.wrapper.name == "treemeshgpt"
                                     else flash_shim.setup_attention(attn, device))
        t0 = time.perf_counter()
        w = self.wrapper
        attention = "native SDPA" if "native SDPA" in w.attn_backend else w.attn_backend
        p.begin("build", f"{w.display_name}{'' if w.variant == 'default' else ' ' + w.variant} · init on meta · "
                         f"{precision} · {attention}")
        with following(p):  # its weights, network by network
            w.load()
        self.load_s = time.perf_counter() - t0
        if self.input_kind == "sketch":
            p.begin("warmup", f"warm-up · encode 1 sketch ({w.resolved_encoder_device()}) + 12 tokens")
        if self.input_kind == "sketch":  # first encoder pass and CUDA kernels now, not in the first request (~2.5 s)
            square = np.zeros((224, 224), bool)
            square[[60, 164], 60:165] = square[60:165, [60, 164]] = True
            try:
                self.wrapper.generate_sketch(square, max_new_tokens=12, seed=0)
            except Exception:  # only a warm-up: whatever happens the server starts
                pass
        if device.startswith("cuda"):
            p.begin("memory", vram_text(torch, device))
        # per-stage timers stay installed for the whole server lifetime (decode steps, ms/token, time budget)
        self.timer = StageTimer(device)
        for stage, obj, attr in self.wrapper.stage_targets():
            self.timer.wrap(stage, obj, attr)

    def describe(self) -> dict:
        w = self.wrapper
        name = self._torch.cuda.get_device_name(self.device) if self.device.startswith("cuda") else "cpu"
        out = {"backend": "model", "model": w.name, "model_display": w.display_name, "variant": w.variant,
               "device": self.device, "device_name": name, "precision": self.precision,
               "attn": w.attn_backend, "load_s": round(self.load_s, 2), "time_budget_s": self.time_budget_s,
               "input": self.input_kind}
        if self.input_kind == "sketch":
            out["encoder_device"] = w.resolved_encoder_device()
        return out

    def progress(self) -> dict:
        """For /health while a mesh is generated: the decoder passes so far (the first call is the prefill)."""
        return {"steps": max(0, len(self.timer.calls.get("decoder_step", [])) - 1)}

    def reconstruct_sketch(self, strokes: np.ndarray, seed: int = 0) -> Reconstruction:
        """MeshPad / MeshInPainting: sketch -> mesh in the object's local frame (bbox centred, longest side 1), facing
        as generated. Attempts: the wrapper's sketch_attempts (MeshPad 3, sampled; MeshInPainting 1, greedy)."""
        from benchmarks.profiler import GenerationBudgetExceeded, cuda_sync
        from mesh_wrappers.mesh_io import canonical

        w = self.wrapper
        if self.input_kind != "sketch":
            raise ReconstructionError(f"{w.display_name} reconstructs point clouds, not sketches: send format=xyz", 400)
        t1 = time.perf_counter()
        self.timer.reset()
        self.timer.deadline = t1 + self.time_budget_s if self.time_budget_s else None
        gen, attempts = None, 0
        try:
            for attempts in range(1, getattr(w, "sketch_attempts", self.SKETCH_ATTEMPTS) + 1):
                gen = w.generate_sketch(strokes, self.max_new_tokens, seed + attempts - 1)
                if gen.triangles is not None and not gen.extra.get("detokenize_error"):
                    break
        except GenerationBudgetExceeded as e:
            raise ReconstructionError(f"time budget of {self.time_budget_s} s exceeded ({e})", 504) from e
        except (self._torch.OutOfMemoryError, MemoryError) as e:
            raise ReconstructionError(f"out of memory on {self.device}: {str(e).splitlines()[0][:200]}", 503) from e
        finally:
            self.timer.deadline = None
            cuda_sync(self.device)
        t2 = time.perf_counter()
        if gen is None or gen.triangles is None:
            raise ReconstructionError(f"{w.display_name} produced no mesh from this sketch ({attempts} attempts)")
        mesh = canonical(triangles_to_mesh(gen.triangles))
        if len(mesh.faces) == 0:
            raise ReconstructionError("the model produced an empty mesh")
        t3 = time.perf_counter()
        steps = self.timer.summary()
        info = {"attempts": attempts, "truncated": bool(gen.truncated), "tokens": gen.n_tokens,
                "detokenize_error": bool(gen.extra.get("detokenize_error")), "decode_steps": steps.get("decode_steps"),
                "ms_per_token_p50": steps.get("ms_per_token_p50"), "encoder_s": steps.get("encoder_s"),
                "prefill_s": steps.get("prefill_s"), "decode_s": steps.get("decode_s")}
        return Reconstruction(mesh, {"preprocess": 0.0, "inference": (t2 - t1) * 1e3, "postprocess": (t3 - t2) * 1e3},
                              info)

    def reconstruct(self, xyz: np.ndarray, normals: Optional[np.ndarray] = None, seed: int = 0) -> Reconstruction:
        from benchmarks.profiler import GenerationBudgetExceeded, cuda_sync

        w = self.wrapper
        if self.input_kind == "sketch":
            raise ReconstructionError(f"{w.display_name} generates from a sketch image: send format=sketch", 400)
        t0 = time.perf_counter()
        normals_source = "unused"
        if w.needs_normals:
            if normals is None:  # the headset keeps xyz only: normals are estimated here, on the edge
                normals, normals_source = estimate_normals(xyz), "estimated-open3d"
            else:
                normals, normals_source = unit(normals), "client"
        rng = np.random.default_rng(seed)
        rx, rn, rinfo = resample(xyz, normals, w.native_points, self.upsample, rng,
                                 downsample=getattr(w, "downsample", "random"))
        normalizer = w.normalizer(rx)
        t1 = time.perf_counter()

        self.timer.reset()
        self.timer.deadline = t1 + self.time_budget_s if self.time_budget_s else None
        try:
            gen = w.generate(normalizer.apply(rx), rn, self.max_new_tokens, seed)
        except GenerationBudgetExceeded as e:
            raise ReconstructionError(f"time budget of {self.time_budget_s} s exceeded ({e})", 504) from e
        except (self._torch.OutOfMemoryError, MemoryError) as e:
            raise ReconstructionError(f"out of memory on {self.device}: {str(e).splitlines()[0][:200]}", 503) from e
        finally:
            self.timer.deadline = None
            cuda_sync(self.device)
        t2 = time.perf_counter()

        if gen.mesh is not None:
            mesh = cleanup(gen.mesh)
        elif gen.triangles is not None:
            mesh = triangles_to_mesh(gen.triangles)
        else:
            raise ReconstructionError("the model returned no geometry")
        k = w.output_scale  # model output frame -> normalised input frame -> input cloud frame
        mesh = transform_vertices(mesh, lambda v: normalizer.invert(np.asarray(v) * k))
        if len(mesh.faces) == 0:
            raise ReconstructionError("the model produced an empty mesh")
        t3 = time.perf_counter()

        steps = self.timer.summary()
        info = {"normals_source": normals_source, "resample": rinfo["resample"], "truncated": bool(gen.truncated),
                "tokens": gen.extra.get("n_tokens"),  # None: the model does not say (one token per decoder step)
                "decode_steps": steps.get("decode_steps"), "ms_per_token_p50": steps.get("ms_per_token_p50"),
                "encoder_s": steps.get("encoder_s"), "prefill_s": steps.get("prefill_s"), "decode_s": steps.get("decode_s")}
        return Reconstruction(mesh, {"preprocess": (t1 - t0) * 1e3, "inference": (t2 - t1) * 1e3,
                                     "postprocess": (t3 - t2) * 1e3}, info)


class BatchedSketchBackend:
    """MeshPad generating the sketches of several requests together (``--batch N``): a request that arrives while others
    are generating joins them between two decoder passes (mesh_wrappers.meshpad_batch), up to N at a time, the others
    wait for a free place. The on-device package's weights (models/export_ondevice.py, exported here the first time),
    the image encoder one sketch at a time (on the GPU when it has room, loading.radio_device, else on the CPU while the
    GPU goes on with the others), the decoder on the GPU in fp16. Each object gets the tokens it would get alone with the
    same seed: the meshes are the same, only ready sooner when several objects are in view. A client may follow the tokens
    while they are generated (on_tokens), as with PassesBackend."""

    input_kind = "sketch"
    batching = True
    streams = True  # reconstruct_sketch(on_tokens=...): the mesh can be shown while it is generated
    flat_shading = True
    SKETCH_ATTEMPTS = ModelBackend.SKETCH_ATTEMPTS

    def __init__(self, max_batch: int, device: str = "auto", time_budget_s: Optional[float] = None,
                 max_new_tokens: Optional[int] = None, folder=None, encode=None, warm_up: bool = True, log=print,
                 encoder_device: str = "auto", progress=None):
        """encode: strokes (224, 224) bool -> condition embeddings (cond_length, hidden); default = the package's RADIO
        encoder on encoder_device (tests pass their own with a tiny package that has none). progress: told each step of
        the load (edge.startup.StartupStatus: begin / advance)."""
        import threading
        from pathlib import Path

        import torch

        from mesh_wrappers import ondevice
        from mesh_wrappers.loading import radio_device
        from mesh_wrappers.meshpad_batch import BatchedMeshPad, BatchWorker
        from mesh_wrappers.progress import quiet

        p = progress if progress is not None else quiet

        self._torch = torch
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        elif device.startswith("cuda") and not torch.cuda.is_available():
            raise RuntimeError("CUDA requested but torch.cuda.is_available() is False")
        self.device, self.precision = device, ("fp16" if device.startswith("cuda") else "fp32")
        self.max_batch, self.time_budget_s, self.max_new_tokens = int(max_batch), time_budget_s, max_new_tokens
        self.encoder_device = "cpu"
        folder = Path(folder) if folder is not None else ondevice.PACKAGES / "meshpad"
        t0 = time.perf_counter()
        if not (folder / ondevice.MANIFEST).exists():
            log(f"[edge] MeshPad package not found: writing it once in {folder} (a few minutes)")
            p.begin("writing_package", f"export MeshPad package · addition.pth -> safetensors fp16 · {folder.name}")
            try:
                ondevice.export_meshpad(folder, log=log)
            except FileNotFoundError as e:
                raise RuntimeError(f"{e}; run: python models/setup_models.py --models meshpad") from e
        manifest = ondevice.read_manifest(folder)
        p.begin("package", package_text(manifest))
        if encode is None:
            from mesh_wrappers.sketch import sketch_tensor

            self.encoder_device = radio_device(device, encoder_device)
            p.begin("encoder", encoder_text(manifest, "cpu fp32 (mmap)" if self.encoder_device == "cpu"
                                            else f"{self.encoder_device} fp16"))
            reference = ondevice.MeshPadReference(folder, parts=("encoder",), encoder_device=self.encoder_device)
            # .cpu(): waits for the GPU, so encoder_ms is the encoding and not its submission
            encode = lambda strokes: reference.encode(sketch_tensor(strokes)[0]).cpu()  # noqa: E731
        self._encode = encode
        self._first_try: dict = {}  # (sketch, seed) -> the attempts already known to fail, skipped
        self._encoder_lock = threading.Lock()  # one sketch at a time: on the CPU the encoder uses every core
        self.decoder = BatchedMeshPad(folder, device, self.precision, progress=p)
        self.worker = BatchWorker(self.decoder, self.max_batch)
        if warm_up:  # encoder pages and CUDA kernels now, not in the first request
            p.begin("warmup", f"warm-up · encode 1 sketch ({self.encoder_device}) + 12 tokens")
            square = np.zeros((224, 224), bool)
            square[[60, 164], 60:165] = square[60:165, [60, 164]] = True
            try:
                self.worker.submit(self._encode(square), 0, max_new_tokens=12).result()
            except Exception:  # only a warm-up: whatever happens the server starts
                pass
        if device.startswith("cuda"):
            p.begin("memory", vram_text(torch, device))
        self.load_s = time.perf_counter() - t0

    def describe(self) -> dict:
        name = self._torch.cuda.get_device_name(self.device) if self.device.startswith("cuda") else "cpu"
        return {"backend": "model", "model": "meshpad", "model_display": "MeshPad", "variant": None,
                "device": self.device, "device_name": name, "precision": self.precision, "attn": "sdpa",
                "load_s": round(self.load_s, 2), "time_budget_s": self.time_budget_s, "input": self.input_kind,
                "encoder_device": self.encoder_device, "max_batch": self.max_batch}

    def state(self) -> dict:
        """For /health: sequences being generated now and requests waiting for a place."""
        return {"generating": self.worker.running, "waiting": self.worker.waiting()}

    def close(self) -> None:
        self.worker.close()

    def reconstruct(self, xyz: np.ndarray, normals: Optional[np.ndarray] = None, seed: int = 0) -> Reconstruction:
        raise ReconstructionError("MeshPad generates from a sketch image: send format=sketch", 400)

    def reconstruct_sketch(self, strokes: np.ndarray, seed: int = 0, on_tokens=None) -> Reconstruction:
        """Same answer as ModelBackend.reconstruct_sketch (attempts with the next seed, canonical frame, 504 past the
        time budget); timings: inference = encoder + this object's generation, the waits are in info["queue_ms"].

        on_tokens(ids) gets the new tokens after every pass, without the bos MeshPad generates first (a client takes it
        as implicit, as with MeshInPainting); returning False drops the object (499). info then places the tokens'
        triangles as PassesBackend's. A sequence that does not decode (about 1 in 70) cannot be taken back from who is
        showing it: the request ends with a 503, the client forgets the pieces and asks again later, and that sketch
        starts from the next attempt."""
        from mesh_wrappers.mesh_io import canonical
        from mesh_wrappers.meshpad_batch import BudgetExceeded, Cancelled, complete
        from mesh_wrappers.ondevice import BOS, StripDecoder

        torch = self._torch
        t0 = time.perf_counter()
        gen = fin = None
        attempts, waited_s, used_s, passes = 0, 0.0, 0.0, 0
        sketch = (PassesBackend.sketch_key(strokes), seed)
        decoder, seen, first = StripDecoder(), [0], []

        def listen(ids):
            if not seen[0] and ids[0] == BOS:
                ids = ids[1:]
            seen[0] += 1
            if not first and any([decoder.add(t) for t in ids]):
                first.append(time.perf_counter() - t0)
            return on_tokens(ids) if ids else None

        try:
            with self._encoder_lock:
                t_enc = time.perf_counter()
                cond = self._encode(strokes)
            encoder_s = time.perf_counter() - t_enc
            for attempts in range(1 + self._first_try.get(sketch, 0), self.SKETCH_ATTEMPTS + 1):
                left = self.time_budget_s - used_s if self.time_budget_s else None
                if left is not None and left <= 0:
                    raise ReconstructionError(f"time budget of {self.time_budget_s} s exceeded", 504)
                fin = self.worker.submit(cond, seed + attempts - 1, left, self.max_new_tokens,
                                         listen if on_tokens is not None else None).result()
                waited_s += fin.key.t_join - fin.key.t_submit
                used_s += fin.out.seconds
                passes += fin.passes
                gen = complete(fin)
                if gen.triangles is not None and not gen.detokenize_error:
                    break
                if attempts < self.SKETCH_ATTEMPTS:
                    if len(self._first_try) > 1000:
                        self._first_try.clear()
                    self._first_try[sketch] = attempts
                    if on_tokens is not None:
                        raise ReconstructionError("this sequence did not decode: asked again, the sketch gets another", 503)
        except BudgetExceeded as e:
            raise ReconstructionError(f"time budget of {self.time_budget_s} s exceeded ({e})", 504) from e
        except Cancelled as e:
            raise ReconstructionError(str(e), 499) from e
        except (torch.OutOfMemoryError, MemoryError) as e:
            raise ReconstructionError(f"out of memory on {self.device}: {str(e).splitlines()[0][:200]}", 503) from e
        t2 = time.perf_counter()
        if gen is None or gen.triangles is None:
            raise ReconstructionError(f"MeshPad produced no mesh from this sketch ({attempts} attempts)")
        mesh = triangles_to_mesh(gen.triangles)
        if len(mesh.faces) == 0:
            raise ReconstructionError("the model produced an empty mesh")
        lo, hi = mesh.bounds  # canonical's transform, so that a client can apply it to the tokens' triangles
        mesh = canonical(mesh)
        t3 = time.perf_counter()
        queue_s = (t_enc - t0) + waited_s
        info = {"attempts": attempts, "truncated": bool(gen.truncated), "tokens": len(gen.tokens),
                "detokenize_error": bool(gen.detokenize_error), "decode_steps": passes, "encoder_s": encoder_s,
                "queue_ms": queue_s * 1e3, "batch_mean": fin.rows_mean, "batch_max": fin.rows_max,
                "raw_triangles": len(gen.triangles), "centre": [float(c) for c in (lo + hi) / 2],
                "scale": 1.0 / max(float((hi - lo).max()), 1e-9), "first_triangle_s": first[0] if first else None}
        return Reconstruction(mesh, {"preprocess": 0.0, "inference": (t2 - t0 - queue_s) * 1e3,
                                     "postprocess": (t3 - t2) * 1e3}, info)


class PassesBackend:
    """MeshInPainting (spec_long) generating the sketches of several requests in the same decoder passes (``--batch N``
    with ``--model meshinpainting``; mesh_wrappers.passes): fp32, a fixed-size cache, every pass replayed from a CUDA
    graph on the GPU, a request that arrives while others are generating joins them between two passes. Each object
    gets the tokens of MeshInPaintingReference (fp32), that is the headset's: the meshes are today's, sooner. The
    on-device package's weights (exported here the first time); the image encoder on the CPU, one sketch at a time, its
    output and the start of the generation kept per sketch (prefetch: the scene's sketches in the background at start, so
    that their requests begin with a pass that already writes their mesh)."""

    input_kind = "sketch"
    batching = True
    flat_shading = True
    streams = True  # reconstruct_sketch(on_tokens=...): the mesh can be shown while it is generated

    def __init__(self, max_batch: int, device: str = "auto", time_budget_s: Optional[float] = None,
                 max_new_tokens: Optional[int] = None, folder=None, encode=None, warm_up: bool = True, log=print,
                 progress=None):
        """encode: strokes (224, 224) bool -> condition embeddings (cond_length, hidden); default = the package's RADIO
        encoder on the CPU with red strokes, as the headset (tests pass their own: the tiny package has none).
        progress: told each step of the load (edge.startup.StartupStatus: begin / advance)."""
        import threading
        from pathlib import Path

        import torch

        from mesh_wrappers import ondevice
        from mesh_wrappers.passes import PassEngine, PassWorker
        from mesh_wrappers.progress import quiet

        self._torch = torch
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        elif device.startswith("cuda") and not torch.cuda.is_available():
            raise RuntimeError("CUDA requested but torch.cuda.is_available() is False")
        self.device, self.time_budget_s, self.max_new_tokens, self._log = device, time_budget_s, max_new_tokens, log
        folder = Path(folder) if folder is not None else ondevice.PACKAGES / "meshinpainting"
        p = progress if progress is not None else quiet
        t0 = time.perf_counter()
        if not (folder / ondevice.MANIFEST).exists():
            from mesh_wrappers.ondevice_meshinpainting import export_meshinpainting

            log(f"[edge] MeshInPainting package not found: writing it once in {folder} (about a minute)")
            p.begin("writing_package", f"export spec_long package · addition.pth -> safetensors fp16 · {folder.name}")
            try:
                export_meshinpainting(folder, log=log)
            except FileNotFoundError as e:
                raise RuntimeError(f"{e}; run: python models/setup_models.py --models meshinpainting") from e
        self.manifest = ondevice.read_manifest(folder)
        p.begin("package", package_text(self.manifest))
        if encode is None:
            from mesh_wrappers.sketch import sketch_tensor

            p.begin("encoder", encoder_text(self.manifest, "cpu fp32 (mmap)"))
            reference = ondevice.MeshPadReference(folder, parts=("encoder",))
            red = bool(self.manifest.get("sketch", {}).get("red"))
            encode = lambda strokes: reference.encode(sketch_tensor(strokes, red=red)[0])  # noqa: E731
        self._encode = encode
        self._encoder_lock = threading.Lock()  # one sketch at a time: the encoder uses every CPU core
        self._asking, self._asking_lock = 0, threading.Lock()  # requests waiting for the encoder
        self._conds: dict = {}  # sha1 of the strokes -> condition embeddings
        self.encode_s: dict = {}  # and the seconds its encoding took
        self._preparing, self._preparing_lock = 0, threading.Lock()  # prefetch: sketches not ready yet
        self._prefetched = 0  # and how many it was given (the headset shows k of n)
        try:
            self.engine = PassEngine(folder, device, rows=int(max_batch), progress=p)
        except ValueError as e:
            raise RuntimeError(str(e)) from e
        if self.engine.rows < int(max_batch):
            log(f"[edge] the GPU memory holds {self.engine.rows} objects at a time, not {max_batch}")
        self.max_batch = self.engine.rows
        self.worker = PassWorker(self.engine)
        if warm_up:  # encoder pages now, not in the first request
            p.begin("warmup", "warm-up · encoder paged in, cast to fp32 · RADIO encode (cpu) + 12 tokens")
            square = np.zeros((224, 224), bool)
            square[[60, 164], 60:165] = square[60:165, [60, 164]] = True
            try:
                self.worker.submit(self._encode(square), max_new_tokens=12).result()
            except Exception:  # only a warm-up: whatever happens the server starts
                pass
        self.load_s = time.perf_counter() - t0

    def describe(self) -> dict:
        name = self._torch.cuda.get_device_name(self.device) if self.device.startswith("cuda") else "cpu"
        return {"backend": "model", "model": "meshinpainting", "model_display": "MeshInPainting",
                "variant": self.manifest.get("variant"), "device": self.device, "device_name": name,
                "precision": "fp32", "attn": "sdpa", "load_s": round(self.load_s, 2),
                "time_budget_s": self.time_budget_s, "input": self.input_kind, "encoder_device": "cpu",
                "max_batch": self.max_batch, "engine": "passes", "graphs": self.engine.describe()["graphs"]}

    def state(self) -> dict:
        """For /health: sequences being generated now, requests waiting for a place, sketches already encoded, and
        those of the scene still to be prepared in the background (prefetch)."""
        spent = [v for v in self.encode_s.values() if v > 0]
        return {"generating": self.worker.running, "waiting": self.worker.waiting(), "conditions": len(self._conds),
                "preparing": self._preparing, "preparing_total": self._prefetched,
                "encode_mean_s": round(sum(spent) / len(spent), 2) if spent else 0.0}

    def close(self) -> None:
        self.worker.close()

    def reconstruct(self, xyz: np.ndarray, normals: Optional[np.ndarray] = None, seed: int = 0) -> Reconstruction:
        raise ReconstructionError("MeshInPainting generates from a sketch image: send format=sketch", 400)

    @staticmethod
    def sketch_key(strokes: np.ndarray) -> str:
        import hashlib

        return hashlib.sha1(np.ascontiguousarray(strokes, dtype=bool).tobytes()).hexdigest()

    def condition(self, strokes: np.ndarray, background: bool = False) -> tuple[object, float]:
        """The sketch's condition embeddings, encoded once per sketch; and the seconds spent encoding it now (0 when
        it was already there). background: the scene's sketches at start, after any request waiting for the encoder."""
        key = self.sketch_key(strokes)
        if key in self._conds:  # before the lock: another sketch may keep the encoder busy for seconds
            return self._conds[key], 0.0
        if background:
            while self._asking:
                time.sleep(0.01)
        else:
            with self._asking_lock:
                self._asking += 1
        try:
            with self._encoder_lock:
                if key in self._conds:  # encoded while this call waited
                    return self._conds[key], 0.0
                t0 = time.perf_counter()
                cond = self._encode(strokes)
                self.encode_s[key] = time.perf_counter() - t0
                self._conds[key] = cond
                return cond, self.encode_s[key]
        finally:
            if not background:
                with self._asking_lock:
                    self._asking -= 1

    def prefetch(self, pngs) -> None:
        """Encodes these sketches (PNG bytes) and prepares the start of their generation in a background thread, so
        their requests skip both."""
        import threading

        def add(n: int) -> None:
            with self._preparing_lock:
                self._preparing += n

        def run():
            for png in pngs:
                try:
                    strokes = decode_sketch(png)
                    cond, _ = self.condition(strokes, background=True)
                    self.worker.prepare(self.sketch_key(strokes), cond).add_done_callback(lambda _: add(-1))
                except Exception as e:  # a bad file must not stop the server
                    self._log(f"[edge] a scene sketch could not be prepared: {e}")
                    add(-1)

        pngs = list(pngs)
        add(len(pngs))
        self._prefetched += len(pngs)
        threading.Thread(target=run, name="sketch-prefetch", daemon=True).start()

    def reconstruct_sketch(self, strokes: np.ndarray, seed: int = 0, on_tokens=None) -> Reconstruction:
        """As ModelBackend.reconstruct_sketch (one attempt: greedy), with the waits in info["queue_ms"]. on_tokens(ids)
        gets the new tokens after every pass (passes.PassWorker.submit; returning False drops the object, 499). info:
        "centre" and "scale" of canonical (the tokens' triangles -> the mesh's frame), "raw_triangles" (the tokens'
        triangles before the clean-up), "first_triangle_s" since the request."""
        from mesh_wrappers.mesh_io import canonical
        from mesh_wrappers.ondevice import StripDecoder
        from mesh_wrappers.passes import BudgetExceeded, Cancelled, complete

        torch = self._torch
        t0 = time.perf_counter()
        decoder, first = StripDecoder(), []

        def listen(ids):
            if not first and any([decoder.add(t) for t in ids]):
                first.append(time.perf_counter() - t0)
            return on_tokens(ids) if on_tokens is not None else None

        try:
            cond, encoder_s = self.condition(strokes)
            t_enc = time.perf_counter()
            fin = self.worker.submit(cond, self.time_budget_s, self.max_new_tokens, listen,
                                     self.sketch_key(strokes)).result()
        except BudgetExceeded as e:
            raise ReconstructionError(f"time budget of {self.time_budget_s} s exceeded ({e})", 504) from e
        except Cancelled as e:
            raise ReconstructionError(str(e), 499) from e
        except (torch.OutOfMemoryError, MemoryError) as e:
            raise ReconstructionError(f"out of memory on {self.device}: {str(e).splitlines()[0][:200]}", 503) from e
        t2 = time.perf_counter()
        result = fin.result
        triangles, error = complete(result)
        if len(triangles) < 2:
            raise ReconstructionError("MeshInPainting produced no mesh from this sketch")
        mesh = triangles_to_mesh(triangles)
        if len(mesh.faces) == 0:
            raise ReconstructionError("the model produced an empty mesh")
        lo, hi = mesh.bounds  # canonical's transform, so that a client can apply it to the tokens' triangles
        mesh = canonical(mesh)
        t3 = time.perf_counter()
        queue_s = (t_enc - t0 - encoder_s) + (fin.t_join - fin.t_submit)
        info = {"attempts": 1, "truncated": bool(result.truncated), "tokens": len(result.tokens),
                "detokenize_error": bool(error), "decode_steps": result.steps, "encoder_s": encoder_s,
                "prefill_s": result.prefill_s, "decode_s": result.decode_s, "queue_ms": queue_s * 1e3,
                "batch_mean": result.rows_mean, "batch_max": result.rows_max, "raw_triangles": len(triangles),
                "centre": [float(c) for c in (lo + hi) / 2], "scale": 1.0 / max(float((hi - lo).max()), 1e-9),
                "first_triangle_s": first[0] if first else None}
        return Reconstruction(mesh, {"preprocess": 0.0, "inference": (t2 - t0 - queue_s) * 1e3,
                                     "postprocess": (t3 - t2) * 1e3}, info)
