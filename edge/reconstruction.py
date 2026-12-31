"""Reconstruction backends of the edge server, plus the binary point cloud wire format.

A backend turns a sparse point cloud into a triangle mesh expressed in the *same frame as the input points*, or (MeshPad and
MeshInPainting, ``input_kind`` "sketch") a sketch image of an object into a mesh in the object's local frame: bounding box centred at the
origin, longest side 1, +Y up, as the scene's point clouds (data/scenes/build_scene.py).

* ``MockBackend``  convex hull of the points (+ optional artificial delay). No weights, no GPU, a few ms:
  used to develop and test the headset <-> edge protocol on a weak PC. For a sketch it answers a unit box.
* ``ModelBackend`` one of the generative models through ``models/mesh_wrappers``. The network is
  loaded once at start-up and kept in memory; each request only pays preprocessing + generation.
* ``BatchedSketchBackend`` MeshPad with the sketches of several requests generated together (--batch N): the
  objects in view are ready sooner, each with the mesh it would get alone. ``PassesBackend`` the same with MeshInPainting,
  ``RacesBackend`` with MeshAnything V2, whose objects are generated in several samples each.
The backends of the models keep what their encoder makes of each object, and encode the scene's objects at start, before
anyone asks for them (``SceneEncodings``); they can also tell the tokens while a mesh is generated (``streams``).
* ``ClassicalBackend`` a classical surface reconstruction (``mesh_wrappers.classical``: convex hull, alpha shape,
  Ball Pivoting, Poisson), milliseconds on the CPU, no weights: the baseline the generative models must beat.

Torch and the upstream code are imported lazily, so the mock backend starts in about a second.
"""
from __future__ import annotations

import contextlib
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import trimesh

from mesh_wrappers.mesh_io import cleanup, transform_vertices, triangles_to_mesh
from mesh_wrappers.pointcloud import estimate_normals, resample, unit
from mesh_wrappers.surface import surface_clouds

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


def pick_device(torch, device: str) -> str:
    """The device asked for; auto = the GPU when there is one."""
    if device == "auto":
        return "cuda" if torch.cuda.is_available() else "cpu"
    if device.startswith("cuda") and not torch.cuda.is_available():
        raise RuntimeError("CUDA requested but torch.cuda.is_available() is False")
    return device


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


def sketch_key(strokes: np.ndarray) -> str:
    import hashlib

    return hashlib.sha1(np.ascontiguousarray(strokes, dtype=bool).tobytes()).hexdigest()


def cloud_key(xyz: np.ndarray, normals: Optional[np.ndarray], seed: int) -> str:
    """seed: it chooses the points repeated to make the model's number."""
    import hashlib

    return hashlib.sha1(encode_points(xyz, normals) + f"|{0 if normals is None else 1}|{seed}".encode()).hexdigest()


class SceneEncodings:
    """The encoder's part of a backend. What it makes of an object is kept: each object is encoded once, one at a time. And
    the scene's objects are encoded at start, in the background, before anyone asks for them (prefetch): /health counts
    them down (preparing) and the headset opens the room at 0."""

    inputs = ("sketch", "sketches")  # what an object is made from
    encoder_name = ""                # "RADIO v2.5-H · cpu": the headset's line says what runs, and where
    keep = True                      # False: the encoder runs for every request (measuring it: --encode-on-request)

    def _init_encodings(self, log=print) -> None:
        self._log = log
        self._encoder_lock = threading.Lock()
        self._asking, self._asking_lock = 0, threading.Lock()  # requests waiting for the encoder
        self._conds: dict = {}     # key of the object -> what the encoder made of it
        self.encode_s: dict = {}   # and the seconds it took
        self._preparing, self._preparing_lock = 0, threading.Lock()  # prefetch: objects not ready yet
        self._prefetched = 0       # and how many it was given (the headset shows k of n)

    def _count(self, n: int) -> str:
        return f"{n} {self.inputs[0 if n == 1 else 1]}"

    @contextlib.contextmanager
    def _encoder(self, background: bool = False):
        """The encoder's turn: one object at a time, a request before the scene's preparation."""
        if background:
            while self._asking:
                time.sleep(0.01)
        else:
            with self._asking_lock:
                self._asking += 1
        try:
            with self._encoder_lock:
                yield
        finally:
            if not background:
                with self._asking_lock:
                    self._asking -= 1

    def _encoded(self, key: str, encode, background: bool = False) -> tuple[object, float]:
        """What the encoder makes of an object, and the seconds it took now: 0 when it was already there."""
        if key in self._conds:  # before its turn: another object may keep the encoder busy for seconds
            return self._conds[key], 0.0
        with self._encoder(background):
            return self._encode_once(key, encode)

    def _encode_once(self, key: str, encode) -> tuple[object, float]:
        """The same for who has the encoder's turn."""
        if key in self._conds:  # encoded while this call waited
            return self._conds[key], 0.0
        t0 = time.perf_counter()
        made = encode()
        seconds = time.perf_counter() - t0
        if self.keep:
            self.encode_s[key] = seconds
            self._conds[key] = made
        return made, seconds

    def _prepare(self, body: bytes, done) -> None:
        """Encodes the object of this request, in the background; done() when it is ready."""
        raise NotImplementedError

    def prefetch(self, bodies) -> None:
        """Prepares these requests (their bodies: a sketch's PNG, a cloud's float32 points) in a background thread, so that
        they find the encoder's part done."""
        bodies = list(bodies)

        def done() -> None:
            with self._preparing_lock:
                self._preparing -= 1
                left = self._preparing
            if not left:
                state = self._prepared()
                self._log(f"[edge] scene prepared: {self._count(state['conditions'])} encoded, "
                          f"{state['encode_mean_s']:.2f} s each")

        def run() -> None:
            for body in bodies:
                try:
                    self._prepare(body, done)
                except Exception as e:  # a bad file, no memory left: the others go on, and the server with them
                    self._log(f"[edge] one of the scene's {self.inputs[1]} could not be prepared: {type(e).__name__}: {e}")
                    done()

        with self._preparing_lock:
            self._preparing += len(bodies)
        self._prefetched += len(bodies)
        threading.Thread(target=run, name="scene-prefetch", daemon=True).start()

    def _prepared(self) -> dict:
        """For /health: objects encoded, those of the scene still to go, what the headset writes about them."""
        spent = [v for v in self.encode_s.values() if v > 0]
        return {"conditions": len(self._conds), "preparing": self._preparing, "preparing_total": self._prefetched,
                "preparing_text": f"prefetch · {self._count(self._prefetched)} · {self.encoder_name}",
                "encode_mean_s": round(sum(spent) / len(spent), 2) if spent else 0.0}


class _Followed:
    """The tokens of a mesh on their way to who is watching it grow: decoded here too, to know when there was something to
    show and whether the finished mesh is made of them."""

    def __init__(self, pieces: str, on_tokens, t0: float):
        from mesh_wrappers.ondevice import StripDecoder
        from mesh_wrappers.pieces import VertexDecoder

        self._strips, self._on_tokens, self._t0 = pieces == "strips", on_tokens, t0
        self._decoder = StripDecoder() if self._strips else VertexDecoder()
        self.first_s: Optional[float] = None

    def __call__(self, ids: list):
        if any([self._decoder.add(t) for t in ids]) and self.first_s is None:
            self.first_s = time.perf_counter() - self._t0
        return self._on_tokens(ids)

    def raw_triangles(self, triangles, grid: tuple = (0.0, 1.0)) -> Optional[int]:
        """How many triangles the tokens make when they are those the model returned; None when they are not (FastMesh: its
        tokens are vertices): the client then needs the finished mesh."""
        if not self._strips or triangles is None:
            return None
        mine = (np.asarray(self._decoder.triangles, np.float64).reshape(-1, 3, 3) - grid[0]) * grid[1]
        whole = np.asarray(triangles, np.float64).reshape(-1, 3, 3)
        whole = whole[np.isfinite(whole).all(axis=(1, 2))]
        return len(mine) if mine.shape == whole.shape and np.allclose(mine, whole, atol=1e-4) else None


@dataclass
class _Cloud:
    """A point cloud as its model takes it."""

    xyz: np.ndarray                  # the model's number of points, normalised; (samples, points, 3) of a surface
    normals: Optional[np.ndarray]
    normalizer: object
    normals_source: str
    resample: str
    sent: Optional[np.ndarray] = None  # of a surface: the points the client sent, normalised as the samples


def prepare_cloud(w, xyz: np.ndarray, normals: Optional[np.ndarray], seed: int, samples: int = 0,
                  upsample: str = "repeat") -> _Cloud:
    """The client's points as the wrapper w takes them. samples: of the surface found in them, for a model trained on points of
    a surface (0: none); also then, a cloud without flat faces or with its own normals goes as it is."""
    # the headset keeps xyz only: what is missing is made here, on the edge
    surface = surface_clouds(xyz, samples, w.native_points, seed) if samples and normals is None else None
    if surface is not None:
        normalizer = w.normalizer(xyz)  # one frame for all the samples, and for the points they come from
        if w.races:
            return _Cloud(normalizer.apply(surface.xyz), surface.normals, normalizer, "surface", "surface", normalizer.apply(xyz))
        return _Cloud(normalizer.apply(surface.xyz[0]), surface.normals[0], normalizer, "surface", "surface")
    normals_source = "unused"
    if w.needs_normals:
        if normals is None:
            normals, normals_source = estimate_normals(xyz), "estimated-open3d"
        else:
            normals, normals_source = unit(normals), "client"
    rng = np.random.default_rng(seed)
    rx, rn, rinfo = resample(xyz, normals, w.native_points, upsample, rng, downsample=getattr(w, "downsample", "random"))
    normalizer = w.normalizer(rx)
    return _Cloud(normalizer.apply(rx), rn, normalizer, normals_source, rinfo["resample"])


def samples_for(gpu_bytes: float) -> int:
    """How many samples of an object MeshAnything V2 generates together (mesh_wrappers/race.py): with room on the GPU a
    decoder pass costs about the same for one or for eight; on a small one each costs, on the CPU one is slow enough."""
    return 8 if gpu_bytes >= 6e9 else 4 if gpu_bytes > 0 else 1


class ModelBackend(SceneEncodings):
    """MeshAnything V2 / FastMesh / TreeMeshGPT / MeshInPainting (points) (point clouds) or MeshPad / MeshInPainting
    (sketches), loaded once and reused, one object at a time. The encoder's calls inside the authors' network answer with
    what they returned for an object already known (mesh_wrappers.kept); a client may follow the tokens while they are
    generated (on_tokens; mesh_wrappers.pieces)."""

    SKETCH_ATTEMPTS = 3  # MeshPad's demo: when a sampled sequence does not decode, "try again with different sampling"
    flat_shading = True  # low-poly "artist" meshes: sent with one normal per triangle (export_glb)

    def __init__(self, model: str, variant: Optional[str] = None, device: str = "auto", precision: str = "auto",
                 attn: str = "auto", time_budget_s: Optional[float] = None, max_new_tokens: Optional[int] = None,
                 upsample: str = "repeat", encoder_device: str = "auto", progress=None, log=print, keep: bool = True,
                 raw_points: bool = False, samples: Optional[int] = None):
        """progress: told each step of the load (edge.startup.StartupStatus: begin / advance). keep: see SceneEncodings.
        raw_points: the client's points as they are, repeated up to the model's number and with estimated normals, also for
        a model that wants those of a surface (wants_surface): what every model got until 20 December 2026. samples: of
        that surface, generated together until the first good one (None: as many as the GPU takes, samples_for)."""
        import mesh_wrappers.loading  # noqa: F401  (points HF_HUB_CACHE at checkpoints/ before transformers loads)
        import torch

        from benchmarks.profiler import StageTimer
        from mesh_wrappers import flash_shim
        from mesh_wrappers.kept import KeptCalls
        from mesh_wrappers.progress import following, quiet
        from mesh_wrappers.registry import get_wrapper_class

        p = progress if progress is not None else quiet

        self._torch = torch
        device = pick_device(torch, device)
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
        self.keep = keep
        self._init_encodings(log)
        self._clouds: dict = {}     # the points models' inputs, prepared: kept with their encoding
        self._first_try: dict = {}  # (sketch, seed) -> the attempts already known to fail, skipped
        points = self.input_kind != "sketch"
        self.surface = points and w.wants_surface and not raw_points
        room = torch.cuda.get_device_properties(device).total_memory if device.startswith("cuda") else 0
        self.samples = max(1, samples or samples_for(room)) if self.surface and w.races else 1
        self.inputs = ("point cloud", "point clouds") if points else SceneEncodings.inputs
        made = f"{self.samples} x {w.native_points} surface points + " if self.surface else "normals + " if points and w.needs_normals else ""
        self.encoder_name = (f"{made}{w.encoder_name()} · "
                             f"{device if points else w.resolved_encoder_device()}")
        self.streams = w.pieces is not None  # reconstruct(on_tokens=...): the mesh can be shown while it is generated
        self.kept = KeptCalls(w.encoder_calls()) if keep else None  # inside the timers: a known object costs them nothing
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
        else:
            out.update(points="surface" if self.surface else "raw", samples=self.samples)  # how the input is made (_cloud)
        return out

    def progress(self) -> dict:
        """For /health while a mesh is generated: the decoder passes so far (the first call is the prefill)."""
        return {"steps": max(0, len(self.timer.calls.get("decoder_step", [])) - 1)}

    def state(self) -> dict:
        """For /health: the scene's objects encoded and still to be."""
        return self._prepared()

    # ------------------------------------------------------------------ the encoder's part
    def _run_encoder(self, key: str, encode) -> bool:
        with self.kept.of(key):
            encode()
        return True  # its results are in self.kept

    def _prepare(self, body: bytes, done) -> None:
        w = self.wrapper
        if self.input_kind == "sketch":
            strokes = decode_sketch(body)
            key, encode = sketch_key(strokes), lambda: w.encode_sketch(strokes)
        else:
            xyz, normals = decode_points(body)
            key = cloud_key(xyz, normals, 0)
            cloud = self._cloud(key, xyz, normals, 0)
            encode = lambda: w.encode(cloud.xyz, cloud.normals)  # noqa: E731
        self._encoded(key, lambda: self._run_encoder(key, encode), background=True)
        done()

    @contextlib.contextmanager
    def _about(self, key: str, encode):
        """What the network does inside is about this object: its encoder answers with what it returned for it, now if it
        was not known."""
        if self.kept is None:
            yield
            return
        self._encode_once(key, lambda: self._run_encoder(key, encode))
        with self.kept.of(key):
            yield

    def _make(self, key: str, encode, generate, followed: Optional[_Followed]):
        """An object's turn with the model, within the time budget: (what generate() returns, the stages' times, seconds
        waited while the model was busy preparing the scene)."""
        from benchmarks.profiler import GenerationBudgetExceeded, cuda_sync
        from mesh_wrappers.pieces import Stopped

        asked = time.perf_counter()
        with self._encoder():  # the whole model: it does one thing at a time
            started = time.perf_counter()
            self.timer.reset()
            self.timer.deadline = started + self.time_budget_s if self.time_budget_s else None
            listening = self.wrapper.listening(followed) if followed is not None else contextlib.nullcontext()
            try:
                with self._about(key, encode), listening:
                    made = generate()
            except GenerationBudgetExceeded as e:
                raise ReconstructionError(f"time budget of {self.time_budget_s} s exceeded ({e})", 504) from e
            except Stopped as e:
                raise ReconstructionError(str(e), 499) from e
            except (self._torch.OutOfMemoryError, MemoryError) as e:
                raise ReconstructionError(f"out of memory on {self.device}: {str(e).splitlines()[0][:200]}", 503) from e
            finally:
                self.timer.deadline = None
                cuda_sync(self.device)
            return made, self.timer.summary(), started - asked

    # ------------------------------------------------------------------ requests
    def reconstruct_sketch(self, strokes: np.ndarray, seed: int = 0, on_tokens=None, on_start=None) -> Reconstruction:
        """MeshPad / MeshInPainting: sketch -> mesh in the object's local frame (bbox centred, longest side 1), facing
        as generated. Attempts: the wrapper's sketch_attempts (MeshPad 3, sampled; MeshInPainting 1, greedy). on_tokens: as
        BatchedSketchBackend's, a sequence that does not decode included (503, then the next attempt). on_start: nothing to
        say, the random numbers here are PyTorch's and the headset has no way to go on with them."""
        from mesh_wrappers.mesh_io import canonical

        w = self.wrapper
        if self.input_kind != "sketch":
            raise ReconstructionError(f"{w.display_name} reconstructs point clouds, not sketches: send format=xyz", 400)
        t1 = time.perf_counter()
        key = sketch_key(strokes)
        last = getattr(w, "sketch_attempts", self.SKETCH_ATTEMPTS)

        def generate():
            for attempt in range(1 + self._first_try.get((key, seed), 0), last + 1):
                gen = w.generate_sketch(strokes, self.max_new_tokens, seed + attempt - 1)
                if (gen.triangles is not None and not gen.extra.get("detokenize_error")) or attempt == last:
                    return gen, attempt
                self._first_try[key, seed] = attempt
                if on_tokens is not None:  # its pieces are already shown: they cannot be taken back
                    raise ReconstructionError("this sequence did not decode: asked again, the sketch gets another", 503)

        followed = _Followed(w.pieces, on_tokens, t1) if on_tokens is not None else None
        (gen, attempts), steps, waited_s = self._make(key, lambda: w.encode_sketch(strokes), generate, followed)
        t2 = time.perf_counter()
        if gen.triangles is None:
            raise ReconstructionError(f"{w.display_name} produced no mesh from this sketch ({attempts} attempts)")
        mesh = triangles_to_mesh(gen.triangles)
        if len(mesh.faces) == 0:
            raise ReconstructionError("the model produced an empty mesh")
        lo, hi = mesh.bounds  # canonical's transform, so that a client can apply it to the tokens' triangles
        mesh = canonical(mesh)
        t3 = time.perf_counter()
        info = {"attempts": attempts, "truncated": bool(gen.truncated), "tokens": gen.n_tokens,
                "detokenize_error": bool(gen.extra.get("detokenize_error")), "decode_steps": steps.get("decode_steps"),
                "ms_per_token_p50": steps.get("ms_per_token_p50"), "encoder_s": steps.get("encoder_s"),
                "prefill_s": steps.get("prefill_s"), "decode_s": steps.get("decode_s"), "waited_ms": waited_s * 1e3}
        if followed is not None:
            info.update(raw_triangles=followed.raw_triangles(gen.triangles), first_triangle_s=followed.first_s,
                        centre=[float(c) for c in (lo + hi) / 2], scale=1.0 / max(float((hi - lo).max()), 1e-9))
        return Reconstruction(mesh, {"preprocess": 0.0, "inference": (t2 - t1 - waited_s) * 1e3,
                                     "postprocess": (t3 - t2) * 1e3}, info)

    def _cloud(self, key: str, xyz: np.ndarray, normals: Optional[np.ndarray], seed: int) -> _Cloud:
        if key in self._clouds:
            return self._clouds[key]
        cloud = prepare_cloud(self.wrapper, xyz, normals, seed, self.samples if self.surface else 0, self.upsample)
        if self.keep:
            self._clouds[key] = cloud
        return cloud

    def reconstruct(self, xyz: np.ndarray, normals: Optional[np.ndarray] = None, seed: int = 0, on_tokens=None,
                    on_start=None) -> Reconstruction:
        """on_tokens(ids) gets the new tokens after every pass (returning False drops the object, 499); before them
        on_start says what they are and where they go in the cloud's frame: {"pieces", "centre", "scale"}."""
        from mesh_wrappers.pieces import placement

        w = self.wrapper
        if self.input_kind == "sketch":
            raise ReconstructionError(f"{w.display_name} generates from a sketch image: send format=sketch", 400)
        t0 = time.perf_counter()
        key = cloud_key(xyz, normals, seed)
        cloud = self._cloud(key, xyz, normals, seed)
        normalizer = cloud.normalizer
        t1 = time.perf_counter()
        centre, scale = placement(normalizer, w.output_scale, w.pieces_grid)
        followed = None
        if on_tokens is not None:
            followed = _Followed(w.pieces, on_tokens, t0)
            if on_start is not None:
                on_start({"pieces": w.pieces, "centre": centre, "scale": scale})

        def generate():
            if cloud.sent is None:
                return w.generate(cloud.xyz, cloud.normals, self.max_new_tokens, seed)
            # a little before the time budget, which would leave nothing but an error, the samples give what they have
            until = self.timer.deadline and self.timer.deadline - max(1.0, 0.01 * self.time_budget_s)
            return w.generate(cloud.xyz, cloud.normals, self.max_new_tokens, seed, sent=cloud.sent, until=until)

        gen, steps, waited_s = self._make(key, lambda: w.encode(cloud.xyz, cloud.normals), generate, followed)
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

        info = {"normals_source": cloud.normals_source, "resample": cloud.resample, "truncated": bool(gen.truncated),
                "samples": 1 if cloud.sent is None else len(cloud.xyz), "sample": gen.extra.get("sample", 0),
                "tokens": gen.extra.get("n_tokens"),  # None: the model does not say (one token per decoder step)
                "decode_steps": steps.get("decode_steps"), "ms_per_token_p50": steps.get("ms_per_token_p50"),
                "encoder_s": steps.get("encoder_s"), "prefill_s": steps.get("prefill_s"), "decode_s": steps.get("decode_s"),
                "waited_ms": waited_s * 1e3}
        if followed is not None:
            info.update(raw_triangles=followed.raw_triangles(gen.triangles, w.pieces_grid), first_triangle_s=followed.first_s,
                        centre=centre, scale=scale)
        return Reconstruction(mesh, {"preprocess": (t1 - t0) * 1e3, "inference": (t2 - t1 - waited_s) * 1e3,
                                     "postprocess": (t3 - t2) * 1e3}, info)


class SketchConditions(SceneEncodings):
    """A backend whose decoder the headset has too (``manifest`` = its package's): it also gives what the encoder makes of
    a sketch (POST /condition), so that the headset can make the mesh, or finish it, by itself."""

    sketch_key = staticmethod(sketch_key)

    def condition(self, strokes: np.ndarray, background: bool = False) -> tuple[object, float]:
        """The sketch's condition embeddings, encoded once per sketch; and the seconds spent encoding it now (0 when
        it was already there). background: the scene's sketches at start, after any request waiting for the encoder."""
        return self._encoded(sketch_key(strokes), lambda: self._encode(strokes), background)


class BatchedSketchBackend(SketchConditions):
    """MeshPad generating the sketches of several requests together (``--batch N``): a request that arrives while others
    are generating joins them between two decoder passes (mesh_wrappers.meshpad_batch), up to N at a time, the others
    wait for a free place. The on-device package's weights (models/export_ondevice.py, exported here the first time),
    the image encoder one sketch at a time and once per sketch, the scene's ones at start (on the GPU when it has room,
    loading.radio_device, else on the CPU while the GPU goes on with the others), the decoder on the GPU in fp16. Each object gets the tokens it would get alone with the
    same seed: the meshes are the same, only ready sooner when several objects are in view. A client may follow the tokens
    while they are generated (on_tokens), as with PassesBackend."""

    input_kind = "sketch"
    batching = True
    streams = True  # reconstruct_sketch(on_tokens=...): the mesh can be shown while it is generated
    flat_shading = True
    SKETCH_ATTEMPTS = ModelBackend.SKETCH_ATTEMPTS

    def __init__(self, max_batch: int, device: str = "auto", time_budget_s: Optional[float] = None,
                 max_new_tokens: Optional[int] = None, folder=None, encode=None, warm_up: bool = True, log=print,
                 encoder_device: str = "auto", progress=None, keep: bool = True):
        """encode: strokes (224, 224) bool -> condition embeddings (cond_length, hidden); default = the package's RADIO
        encoder on encoder_device (tests pass their own with a tiny package that has none). progress: told each step of
        the load (edge.startup.StartupStatus: begin / advance). keep: see SceneEncodings."""
        from pathlib import Path

        import torch

        from mesh_wrappers import ondevice
        from mesh_wrappers.loading import radio_device
        from mesh_wrappers.meshpad_batch import BatchedMeshPad, BatchWorker
        from mesh_wrappers.progress import quiet

        p = progress if progress is not None else quiet

        self._torch = torch
        device = pick_device(torch, device)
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
        self.manifest = ondevice.read_manifest(folder)
        p.begin("package", package_text(self.manifest))
        if encode is None:
            from mesh_wrappers.sketch import sketch_tensor

            self.encoder_device = radio_device(device, encoder_device)
            p.begin("encoder", encoder_text(self.manifest, "cpu fp32 (mmap)" if self.encoder_device == "cpu"
                                            else f"{self.encoder_device} fp16"))
            reference = ondevice.MeshPadReference(folder, parts=("encoder",), encoder_device=self.encoder_device)
            # .cpu(): waits for the GPU, so encoder_ms is the encoding and not its submission
            encode = lambda strokes: reference.encode(sketch_tensor(strokes)[0]).cpu()  # noqa: E731
        self._encode, self.keep = encode, keep
        self._init_encodings(log)
        self.encoder_name = f"RADIO v2.5-H · {self.encoder_device}"
        self._first_try: dict = {}  # (sketch, seed) -> the attempts already known to fail, skipped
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
        """For /health: sequences being generated now, requests waiting for a place, the scene's sketches."""
        return {"generating": self.worker.running, "waiting": self.worker.waiting(), **self._prepared()}

    def close(self) -> None:
        self.worker.close()

    def _prepare(self, body: bytes, done) -> None:
        self.condition(decode_sketch(body), background=True)
        done()

    def reconstruct(self, xyz: np.ndarray, normals: Optional[np.ndarray] = None, seed: int = 0) -> Reconstruction:
        raise ReconstructionError("MeshPad generates from a sketch image: send format=sketch", 400)

    def reconstruct_sketch(self, strokes: np.ndarray, seed: int = 0, on_tokens=None, on_start=None) -> Reconstruction:
        """Same answer as ModelBackend.reconstruct_sketch (attempts with the next seed, canonical frame, 504 past the
        time budget); timings: inference = encoder + this object's generation, the waits are in info["queue_ms"].

        on_tokens(ids) gets the new tokens after every pass, without the bos MeshPad generates first (a client takes it
        as implicit, as with MeshInPainting); returning False drops the object (499). info then places the tokens'
        triangles as PassesBackend's. A sequence that does not decode (about 1 in 70) cannot be taken back from who is
        showing it: the request ends with a 503, the client forgets the pieces and asks again later, and that sketch
        starts from the next attempt. on_start({"seed": n}), before the first tokens: the seed of this attempt, with which
        the headset can go on by itself (ondevice.DecoderReference.sample_tokens, resume)."""
        from mesh_wrappers.mesh_io import canonical
        from mesh_wrappers.meshpad_batch import BudgetExceeded, Cancelled, complete
        from mesh_wrappers.ondevice import BOS, StripDecoder

        torch = self._torch
        t0 = time.perf_counter()
        gen = fin = None
        attempts, waited_s, used_s, passes = 0, 0.0, 0.0, 0
        sketch = (sketch_key(strokes), seed)
        decoder, seen, first = StripDecoder(), [0], []

        def listen(ids):
            if not seen[0] and ids[0] == BOS:
                ids = ids[1:]
            seen[0] += 1
            if not first and any([decoder.add(t) for t in ids]):
                first.append(time.perf_counter() - t0)
            return on_tokens(ids) if ids else None

        try:
            cond, encoder_s = self.condition(strokes)
            t_enc = time.perf_counter()
            for attempts in range(1 + self._first_try.get(sketch, 0), self.SKETCH_ATTEMPTS + 1):
                left = self.time_budget_s - used_s if self.time_budget_s else None
                if left is not None and left <= 0:
                    raise ReconstructionError(f"time budget of {self.time_budget_s} s exceeded", 504)
                if on_start is not None:
                    on_start({"seed": seed + attempts - 1})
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
        queue_s = (t_enc - t0 - encoder_s) + waited_s
        info = {"attempts": attempts, "truncated": bool(gen.truncated), "tokens": len(gen.tokens),
                "detokenize_error": bool(gen.detokenize_error), "decode_steps": passes, "encoder_s": encoder_s,
                "queue_ms": queue_s * 1e3, "batch_mean": fin.rows_mean, "batch_max": fin.rows_max,
                "raw_triangles": len(gen.triangles), "centre": [float(c) for c in (lo + hi) / 2],
                "scale": 1.0 / max(float((hi - lo).max()), 1e-9), "first_triangle_s": first[0] if first else None}
        return Reconstruction(mesh, {"preprocess": 0.0, "inference": (t2 - t0 - queue_s) * 1e3,
                                     "postprocess": (t3 - t2) * 1e3}, info)


PAUSED_SHARE = 0.25  # of the memory free once the model is loaded: what the objects paused for others may take of it


class PassesBackend(SketchConditions):
    """MeshInPainting (spec_long) generating the sketches of several requests in the same decoder passes (``--batch N``
    with ``--model meshinpainting``; mesh_wrappers.passes): fp32, a fixed-size cache, every pass replayed from a CUDA
    graph on the GPU, a request that arrives while others are generating joins them between two passes. Each object
    gets the tokens of MeshInPaintingReference (fp32), that is the headset's: the meshes are today's, sooner. The
    on-device package's weights (exported here the first time); the image encoder on the CPU, one sketch at a time, its
    output and the start of the generation kept per sketch (prefetch: the scene's sketches in the background at start, so
    that their requests begin with a pass that already writes their mesh). When the objects are more than the places of a
    pass they take turns (mesh_wrappers.turns): whoever arrives has its first piece at once, and a headset may ask for twice
    as many objects as a pass carries."""

    input_kind = "sketch"
    batching = True
    flat_shading = True
    streams = True  # reconstruct_sketch(on_tokens=...): the mesh can be shown while it is generated

    def __init__(self, max_batch: int, device: str = "auto", time_budget_s: Optional[float] = None,
                 max_new_tokens: Optional[int] = None, folder=None, encode=None, warm_up: bool = True, log=print,
                 progress=None, turns: bool = True):
        """encode: strokes (224, 224) bool -> condition embeddings (cond_length, hidden); default = the package's RADIO
        encoder on the CPU with red strokes, as the headset (tests pass their own: the tiny package has none).
        turns: False = who has a place keeps it until its mesh is finished, as before 28 December 2026.
        progress: told each step of the load (edge.startup.StartupStatus: begin / advance)."""
        from pathlib import Path

        import torch

        from mesh_wrappers import ondevice
        from mesh_wrappers.loading import free_memory_bytes
        from mesh_wrappers.passes import PassEngine, PassWorker
        from mesh_wrappers.progress import quiet
        from mesh_wrappers.turns import Turns

        self._torch = torch
        device = pick_device(torch, device)
        self.device, self.time_budget_s, self.max_new_tokens = device, time_budget_s, max_new_tokens
        self._init_encodings(log)
        self.encoder_name = "RADIO v2.5-H · cpu + prefill of each start"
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
        try:
            self.engine = PassEngine(folder, device, rows=int(max_batch), progress=p, turns=Turns() if turns else None)
        except ValueError as e:
            raise RuntimeError(str(e)) from e
        if self.engine.rows < int(max_batch):
            log(f"[edge] the GPU memory holds {self.engine.rows} objects at a time, not {max_batch}")
        self.engine.paused_bytes = PAUSED_SHARE * free_memory_bytes("cpu")
        self.max_batch = self.engine.rows * (2 if turns else 1)  # requests a headset may keep open
        self.helps = turns  # reconstruct_sketch(helped=...)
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
                "max_batch": self.max_batch, "rows": self.engine.rows, "turns": self.engine.turns is not None,
                "engine": "passes", **{k: self.engine.describe()[k] for k in ("graphs", "sizes")}}

    def state(self) -> dict:
        """For /health: sequences being generated now, of which paused for a turn of others, requests waiting for a place,
        sketches already encoded, and those of the scene still to be prepared in the background (prefetch)."""
        return {"generating": self.worker.running, "paused": self.engine.paused, "waiting": self.worker.waiting(),
                **self._prepared()}

    def close(self) -> None:
        self.worker.close()

    def reconstruct(self, xyz: np.ndarray, normals: Optional[np.ndarray] = None, seed: int = 0) -> Reconstruction:
        raise ReconstructionError("MeshInPainting generates from a sketch image: send format=sketch", 400)

    def _prepare(self, body: bytes, done) -> None:
        """The sketch's encoding and the start of its generation (its prefill), so that its request skips both."""
        strokes = decode_sketch(body)
        cond, _ = self.condition(strokes, background=True)
        self.worker.prepare(sketch_key(strokes), cond).add_done_callback(lambda _: done())

    def reconstruct_sketch(self, strokes: np.ndarray, seed: int = 0, on_tokens=None, on_start=None, helped=None) -> Reconstruction:
        """As ModelBackend.reconstruct_sketch (one attempt: greedy, so on_start has no seed to tell), with the waits in
        info["queue_ms"], the pauses among them ("paused_s", "pauses"). on_tokens(ids) gets the new tokens after every pass
        (passes.PassWorker.submit; returning False drops the object, 499). helped() -> bool: whoever waits for this mesh is
        making it by itself too: the others come first (mesh_wrappers.turns). info:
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
                                     self.sketch_key(strokes), helped=helped).result()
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
        queue_s = (t_enc - t0 - encoder_s) + (fin.t_join - fin.t_submit) + result.paused_s
        info = {"attempts": 1, "truncated": bool(result.truncated), "tokens": len(result.tokens),
                "paused_s": result.paused_s, "pauses": result.pauses,
                "detokenize_error": bool(error), "decode_steps": result.steps, "encoder_s": encoder_s,
                "prefill_s": result.prefill_s, "decode_s": result.decode_s, "queue_ms": queue_s * 1e3,
                "batch_mean": result.rows_mean, "batch_max": result.rows_max, "raw_triangles": len(triangles),
                "centre": [float(c) for c in (lo + hi) / 2], "scale": 1.0 / max(float((hi - lo).max()), 1e-9),
                "first_triangle_s": first[0] if first else None}
        return Reconstruction(mesh, {"preprocess": 0.0, "inference": (t2 - t0 - queue_s) * 1e3,
                                     "postprocess": (t3 - t2) * 1e3}, info)


class RacesBackend(SceneEncodings):
    """MeshAnything V2 generating the clouds of several requests in the same decoder passes (``--batch N`` with ``--model
    meshanything``). As ModelBackend each object is generated in several samples and the first good one is its mesh
    (mesh_wrappers.race); here the objects and their samples share the rows of one decoder (mesh_wrappers.race_passes,
    row_decoder): with room for all of them on the GPU each object gets what it would get alone, else every object has one
    row before anyone has two. The weights are the authors' file; the point encoder runs once per object, the scene's ones at
    start, on the CPU when the GPU has no room for it beside the decoder."""

    input_kind = "points"
    batching = True
    streams = True  # reconstruct(on_tokens=...): the first sample is shown while it is generated
    flat_shading = True
    inputs = ("point cloud", "point clouds")
    ENCODER_ROOM = 1536 * 2**20  # of GPU memory left to the encoder's work, where it has 6 GB or more

    def __init__(self, max_batch: int, device: str = "auto", time_budget_s: Optional[float] = None,
                 max_new_tokens: Optional[int] = None, encoder_device: str = "auto", attn: str = "auto", log=print, progress=None,
                 keep: bool = True, raw_points: bool = False, samples: Optional[int] = None, warm_up: bool = True,
                 wrapper=None, parts=None, **decoder):
        """keep, raw_points, samples: as ModelBackend. progress: told each step of the load (edge.startup.StartupStatus: begin /
        advance). Tests: wrapper with its encoder loaded, parts of its decoder (row_decoder.Parts) and RowDecoder's options."""
        import mesh_wrappers.loading  # noqa: F401  (points HF_HUB_CACHE at checkpoints/ before transformers loads)
        import torch

        from mesh_wrappers import row_decoder
        from mesh_wrappers.loading import radio_device
        from mesh_wrappers.passes import PassWorker
        from mesh_wrappers.progress import quiet
        from mesh_wrappers.race_passes import RaceEngine

        p = progress if progress is not None else quiet
        self._torch = torch
        self.device = device = pick_device(torch, device)
        on_gpu = device.startswith("cuda")
        self.time_budget_s, self.max_new_tokens = time_budget_s, max_new_tokens
        self.samples = 1 if raw_points else max(1, samples or samples_for(
            torch.cuda.get_device_properties(device).total_memory if on_gpu else 0))
        self.surface, self.keep = not raw_points, keep
        self._init_encodings(log)
        t0 = time.perf_counter()
        self.encoder_device = radio_device(device, encoder_device)
        if wrapper is None:
            wrapper, parts = self._load(attn, p)
        self.wrapper = w = wrapper
        if on_gpu:
            decoder.setdefault("margin", self.ENCODER_ROOM if self.encoder_device == device else row_decoder.MARGIN)
        rows = row_decoder.RowDecoder(parts, device, rows=int(max_batch) * self.samples, progress=p, **decoder)
        del parts  # the file they were read from
        self.engine = RaceEngine(rows, int(max_batch))
        self.max_batch = self.engine.objects
        if self.max_batch < int(max_batch):
            log(f"[edge] the GPU memory holds {self.max_batch} objects at a time, not {max_batch}")
        self.worker = PassWorker(self.engine)
        self._clouds: dict = {}  # the models' inputs, prepared: kept with their encoding
        made = f"{self.samples} x {w.native_points} surface points" if self.surface else "normals"
        self.encoder_name = f"{made} + {w.encoder_name()} · {self.encoder_device}"
        if warm_up:  # scipy, Open3D, the encoder's pages and the CUDA kernels now, not in the first request
            p.begin("warmup", f"warm-up · 1 cloud: {self.encoder_name} + 12 tokens")
            sides = np.random.default_rng(0).uniform(-0.5, 0.5, (1536, 3))
            sides[np.arange(1536), np.arange(1536) % 3] = np.where(np.arange(1536) % 2, 0.5, -0.5)  # a cube
            try:
                cloud = prepare_cloud(w, sides, None, 0, self.samples if self.surface else 0)
                self.worker.submit(self._entry(cloud, self._encode(cloud)), max_new_tokens=12).result()
            except Exception as e:  # only a warm-up: whatever happens the server starts
                log(f"[edge] the warm-up failed: {type(e).__name__}: {e}")
        if on_gpu:
            p.begin("memory", vram_text(torch, device))
        self.load_s = time.perf_counter() - t0

    def _load(self, attn: str, p) -> tuple:
        """The authors' network without its decoder, and the decoder's tensors, from the authors' file."""
        from mesh_wrappers import flash_shim
        from mesh_wrappers.meshanything_v2 import HF_REPO, MeshAnythingV2Wrapper
        from mesh_wrappers.loading import hf_file
        from mesh_wrappers.progress import following
        from mesh_wrappers.row_decoder import meshanything_parts

        on_gpu = self.encoder_device.startswith("cuda")
        w = MeshAnythingV2Wrapper(device=self.encoder_device, precision="fp16-full" if on_gpu else "fp32")
        if not w.repo_available():
            raise RuntimeError(f"{w.display_name}: code not found in {w.repo_dir}; run: python models/setup_models.py")
        ok, msg = w.weights_available()
        if not ok:
            raise RuntimeError(f"{w.display_name}: weights not available ({msg}); "
                               f"run: python models/setup_models.py --models {w.name}")
        w.attn_backend = flash_shim.setup_attention(attn, self.encoder_device)
        p.begin("build", f"{w.display_name} · init on meta · encoder {self.encoder_device} {w.precision}, decoder {self.device} "
                         f"{'fp16' if self.device.startswith('cuda') else 'fp32'}")
        model = w.instantiate_meta()
        parts = meshanything_parts(hf_file(HF_REPO, "model.safetensors"), model)
        with following(p):
            w.load_encoder(model)
        return w, parts

    def describe(self) -> dict:
        name = self._torch.cuda.get_device_name(self.device) if self.device.startswith("cuda") else "cpu"
        w, engine = self.wrapper, self.engine.describe()
        return {"backend": "model", "model": w.name, "model_display": w.display_name, "variant": w.variant,
                "device": self.device, "device_name": name, "precision": engine["precision"], "attn": w.attn_backend,
                "load_s": round(self.load_s, 2), "time_budget_s": self.time_budget_s, "input": self.input_kind,
                "points": "surface" if self.surface else "raw", "samples": self.samples,
                "encoder_device": self.encoder_device, "max_batch": self.max_batch, "engine": "rows",
                "positions": engine["positions"], "graphs": engine["graphs"]}

    def state(self) -> dict:
        """For /health: objects being generated now, requests waiting for a place, the scene's encodings."""
        return {"generating": self.worker.running, "waiting": self.worker.waiting(), **self._prepared()}

    def close(self) -> None:
        self.worker.close()

    # ------------------------------------------------------------------ what an object is generated from
    def _cloud(self, key: str, xyz: np.ndarray, normals: Optional[np.ndarray], seed: int) -> _Cloud:
        if key in self._clouds:
            return self._clouds[key]
        cloud = prepare_cloud(self.wrapper, xyz, normals, seed, self.samples if self.surface else 0)
        if self.keep:
            self._clouds[key] = cloud
        return cloud

    def _encode(self, cloud: _Cloud):
        """(samples, 257, 1024), on the CPU: .cpu() waits for the GPU, so encoder_ms is the encoding and not its submission."""
        return self.wrapper.conditions(cloud.xyz, cloud.normals).float().cpu()

    def _entry(self, cloud: _Cloud, conds):
        from mesh_wrappers.race_passes import Entry

        return Entry(conds, self.wrapper.covers(cloud.sent) if cloud.sent is not None else None, self.time_budget_s)

    def _prepare(self, body: bytes, done) -> None:
        xyz, normals = decode_points(body)
        key = cloud_key(xyz, normals, 0)
        cloud = self._cloud(key, xyz, normals, 0)
        self._encoded(key, lambda: self._encode(cloud), background=True)
        done()

    # ------------------------------------------------------------------ requests
    def reconstruct_sketch(self, strokes: np.ndarray, seed: int = 0) -> Reconstruction:
        raise ReconstructionError(f"{self.wrapper.display_name} reconstructs point clouds, not sketches: send format=xyz", 400)

    def reconstruct(self, xyz: np.ndarray, normals: Optional[np.ndarray] = None, seed: int = 0, on_tokens=None,
                    on_start=None) -> Reconstruction:
        """As ModelBackend.reconstruct, with the waits in info["queue_ms"] and the objects per pass in batch_mean, batch_max."""
        from mesh_wrappers.passes import Cancelled
        from mesh_wrappers.pieces import placement, strip_triangles

        torch, w = self._torch, self.wrapper
        t0 = time.perf_counter()
        key = cloud_key(xyz, normals, seed)
        cloud = self._cloud(key, xyz, normals, seed)
        t1 = time.perf_counter()
        centre, scale = placement(cloud.normalizer, w.output_scale, w.pieces_grid)
        followed = None
        if on_tokens is not None:
            followed = _Followed(w.pieces, on_tokens, t0)
            if on_start is not None:
                on_start({"pieces": w.pieces, "centre": centre, "scale": scale})
        try:
            conds, encoder_s = self._encoded(key, lambda: self._encode(cloud))
            t_enc = time.perf_counter()
            fin = self.worker.submit(self._entry(cloud, conds), None, self.max_new_tokens, followed).result()
        except Cancelled as e:
            raise ReconstructionError(str(e), 499) from e
        except (torch.OutOfMemoryError, MemoryError) as e:
            raise ReconstructionError(f"out of memory on {self.device}: {str(e).splitlines()[0][:200]}", 503) from e
        t2 = time.perf_counter()
        result = fin.result
        triangles = strip_triangles(result.best)
        mesh = triangles_to_mesh(triangles)
        mesh = transform_vertices(mesh, lambda v: cloud.normalizer.invert(np.asarray(v) * w.output_scale))
        if len(mesh.faces) == 0:
            raise ReconstructionError("the model produced an empty mesh")
        t3 = time.perf_counter()
        queue_s = (t_enc - t1 - encoder_s) + (fin.t_join - fin.t_submit)
        info = {"normals_source": cloud.normals_source, "resample": cloud.resample, "truncated": bool(result.truncated),
                "samples": result.samples, "sample": result.sample, "tokens": len(result.best), "decode_steps": result.steps,
                "encoder_s": encoder_s, "prefill_s": result.prefill_s, "decode_s": result.decode_s, "queue_ms": queue_s * 1e3,
                "batch_mean": result.rows_mean, "batch_max": result.rows_max}
        if followed is not None:
            info.update(raw_triangles=followed.raw_triangles(triangles, w.pieces_grid), first_triangle_s=followed.first_s,
                        centre=centre, scale=scale)
        return Reconstruction(mesh, {"preprocess": (t1 - t0) * 1e3, "inference": (t2 - t1 - queue_s) * 1e3,
                                     "postprocess": (t3 - t2) * 1e3}, info)
