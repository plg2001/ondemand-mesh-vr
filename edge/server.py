"""Edge server prototype: receives a sparse point cloud, answers with the reconstructed mesh as .glb.

Run from the repository root:
    python -m edge.server                                      # mock backend (convex hull): no weights, no GPU
    python -m edge.server --mock-delay-s 3                     # mock + 3 s of simulated inference per request
    python -m edge.server --backend model --model meshanything # real model (weights in checkpoints/)
    python -m edge.server --backend model --model meshanything --batch 8   # the same, up to 8 requests generated together
    python -m edge.server --backend classical --method ball_pivoting   # classical reconstruction, milliseconds
    python -m edge.server --backend model --model meshpad      # MeshPad: sketch image in (format=sketch), mesh out
    python -m edge.server --backend model --model meshpad --batch 3   # MeshPad, up to 3 requests generated together
    python -m edge.server --backend model --model meshinpainting      # MeshInPainting (Claudia's model), sketches
    python -m edge.server --backend model --model meshinpainting --batch 8   # the same, up to 8 together, streamed
    python -m edge.server --backend model --model meshinpainting_pc   # the same from point clouds
    python -m edge.server --host 0.0.0.0                       # reachable from other devices on the LAN (Quest)
    python -m edge.server --save-meshes out/meshes             # also keep every mesh sent, as .glb

Interactive API docs (try every endpoint from the browser): http://127.0.0.1:8000/docs

Protocol
    GET  /health                          JSON: backend, model, device, requests served; weights: which official ones, for
                                          a headset that kept the encodings of an earlier run. While the model loads: HTTP 503
                                          {"status": "starting", "phase", "detail", "elapsed_s"} (edge/startup.py)
    POST /reconstruct?format=xyz|xyzn     body = little-endian float32, N x 3 (xyz) or N x 6 (xyz + normals)
         &object_id=<label>&seed=<int>    -> 200 model/gltf-binary, or JSON {"detail": ...} with 4xx/5xx
    POST /reconstruct?format=sketch       body = a sketch image (PNG, black strokes on white; MeshPad, MeshInPainting,
                                          or the mock's unit box). /health "input" says what the backend takes: points | sketch | both
         &stream=1                        (any format, when /health "stream" is true: every model) -> 200
                                          application/x-ndjson, the mesh while it is generated (see below)
         &room=<label>                    the mesh is shared only with the requests of the same room (see below)
    GET  /shapes                          point clouds stored on the edge (data/inputs/manifest.json)
    GET  /shapes/{name}/points?points=N   float32 xyz of a stored cloud (scenario: the edge holds the scene)
    POST /condition                       body = a sketch: the encoder's output for it (fp16, X-Rows x X-Hidden; when /health
                                          "condition" is true: MeshInPainting and MeshPad with --batch): what the headset
                                          needs to go on when this server is lost, or to make the whole mesh by itself
    POST /help?client=<name>&state=on     the headset makes by itself, too, the object of the streamed request that said the same
                              |off|done   client=<name> (see below)
    GET  /shapes/{name}/mesh?points=N     .glb reconstructed from a stored cloud
    GET  /requests?since=<unix time>      CSV of the requests logged since then (sessions on another PC fetch it)
    GET  /meshes/{file}                   a mesh saved with --save-meshes

Coordinates: points are expressed in the frame of the files in data/inputs (right-handed, +Y up, the glTF
frame); the mesh is returned in the same frame and glTFast converts it to Unity's frame on import. A mesh made from a
sketch is returned in the object's local frame of the scene (bounding box centred, longest side 1, +Y up), facing the
way the model (MeshPad, MeshInPainting) generated it.

Several objects at once (--batch N, MeshPad, MeshInPainting and MeshAnything V2): requests are no longer served one at a
time: one that arrives while others are generating joins them between two decoder passes, up to N together
(reconstruction.BatchedSketchBackend, PassesBackend, RacesBackend);
/health max_batch says how many requests a client may keep open (1 without --batch), generating / waiting how many
are being generated now and how many wait for a place. MeshInPainting takes turns when the objects are more than the N of a
pass (/health rows, turns; --no-turns: no): a new one has its first piece at once, in the place of another, which is paused
(/health paused; log paused_ms, part of queue_ms, and pauses) and goes on later with the same mesh; the client may then keep
open 2 N requests. X-Batch-Mean / X-Batch-Max (log batch_mean, batch_max) how many
objects were generated together with this one, on average and at most.

One mesh for everybody (edge/sharing.py; every generative model, /health share): requests with the same sketch, or the same
points and seed, have one mesh made. Who asks while it is being made gets the tokens made so far at once and then the others as
they come; who asks when it is finished gets it whole; it goes on for as long as somebody waits for it. Such a request has
"shared": true in its last line (X-Shared: 1 with the .glb) and, in the log, made_for: the request that had the mesh made, the
only one with the times of the GPU's work (encoder_ms, prefill_ms, decode_ms, paused_ms); its own inference_ms is how long it
waited. room=<label>: whoever measures the same scene again and again (benchmarks/) says another room each time, and its meshes
are made anew. --no-share: a mesh for every request, as until 30 December 2026; so does --encode-on-request.

The headset helps (/health help: MeshInPainting taking turns): a headset with the same model goes on by itself with an object that
waits for its turn, from the tokens it has, and says so (POST /help, state on; off: it has given up). If everybody who waits for
that mesh does, it comes after all the others here, with the places nobody else needs. Whoever finishes first: the server, as
always; or the headset, which says done and hangs up (status "by headset" in the log, not an error).

The scene before anyone asks: every model encodes the objects of --scene (sketches or point clouds; only those of
--objects when given) in the background at start, once each, and keeps what its encoder made of them: their requests
start from the decoder (encoder_ms 0 in the log). /health preparing: how many are left, of preparing_total; preparing_text:
the headset's line about it. --encode-on-request: the encoder runs for each request instead, to measure it.

The mesh while it is generated (stream=1): one JSON object per line. From point clouds first {"start": {"pieces", "centre",
"scale"}}: what the tokens are, "strips" (triangles, mesh_wrappers.ondevice.StripDecoder) or "vertices" (FastMesh,
mesh_wrappers.pieces.VertexDecoder), and where they go in the cloud's frame, (p - centre) * scale; a sketch's tokens are
strips in the model's frame, and MeshPad with --batch, which samples, says {"start": {"seed"}}: the headset can go on with
the random numbers this server would have drawn. Then {"t": [token ids]} after every decoder pass, {"wait": requests waiting} after a second
without tokens, and at the end {"done": {...}}: what the headers of the .glb answer say, and the transform of the tokens'
triangles to the mesh's frame, for the first raw_triangles of them, or "glb" (base64) when the finished mesh is not made
of them (FastMesh); or {"error": message, "status": HTTP status} if it fails in the middle. A client that leaves frees its
object's place, unless others wait for the same mesh.

Timing headers, in milliseconds: X-Queue-Ms (waiting for the model: one reconstruction at a time; with --batch,
waiting for the encoder and for a place in the batch),
X-Preprocess-Ms, X-Inference-Ms, X-Postprocess-Ms, X-Export-Ms and X-Server-Ms (total, from the moment the
request body has been received to the moment the response is ready). On the client,
round-trip time - X-Server-Ms = network transfer + HTTP overhead.

Accuracy: when the object id is one of the scene's objects (--scene, default demo_room) the server compares the mesh
with the original one, i.e. with the dense reference cloud that data/scenes/build_scene.py samples from it
(data/scenes/<scene>/<id>_ref.npy, same local frame as the points and the mesh). Headers X-FScore (F-score at 1% of
the bounding-box diagonal), X-Precision, X-Recall, X-Chamfer-L2 and X-Quality-Ms: the time of this evaluation, which
is included in X-Server-Ms (subtract it for the latency of the reconstruction alone; --no-quality turns it off).
/health also gives typical_s (median server time of the last meshes, or the mock delay) and budget_s (time budget,
0 = none): the client's inputs for estimating how long a request will take; cpu_s, the processor time this program has
used, so that whoever measures it can tell when the program is what is full, not the GPU (benchmarks/headsets.py); and
server_time (seconds since 1970), so that a client on another PC can measure the difference between the two clocks.
Every log row has t_epoch, the same kind of time: unlike the local "timestamp" it does not depend on the server's time
zone.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import contextlib
import csv
import datetime as dt
import functools
import io
import json
import re
import statistics
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
import numpy as np

from edge import ROOT  # also puts models/ on sys.path for the mesh_wrappers imports below
from edge.startup import StartupStatus
from edge import sharing
from edge.reconstruction import (BatchedSketchBackend, ClassicalBackend, MockBackend, ModelBackend, PassesBackend,
                                 RacesBackend, Reconstruction, ReconstructionError, cloud_key, decode_points,
                                 decode_sketch, encode_points, export_glb, sketch_key)
from edge.sharing import Client, Made, Making, json_line
from mesh_wrappers.mesh_io import quality_metrics
from mesh_wrappers.ondevice import weights_id
from mesh_wrappers.pointcloud import load_pointcloud

DATA_INPUTS = ROOT / "data" / "inputs"
DEFAULT_LOG = ROOT / "benchmarks" / "results" / "tmp" / "edge_requests.csv"
SCENES = ROOT / "data" / "scenes"
LOG_FIELDS = ["timestamp", "request_id", "source", "object_id", "status", "backend", "model", "points_in",
              "bytes_in", "bytes_out", "vertices", "triangles", "queue_ms", "preprocess_ms", "inference_ms",
              "postprocess_ms", "export_ms", "server_ms", "decode_steps", "detail", "client", "user_agent",
              "quality_ms", "fscore", "precision", "recall", "chamfer_l2", "mesh_file", "t_epoch", "batch_mean",
              "batch_max", "encoder_ms", "prefill_ms", "decode_ms", "tokens", "first_triangle_ms", "paused_ms", "pauses",
              "made_for"]
MESH_FILE = re.compile(r"^[A-Za-z0-9_.-]+\.glb$")
KEEP_ROWS = 10000  # requests kept in memory for GET /requests
REQUEST_THREADS = 512  # meshes on their way at a time: each holds a thread while its object waits and is generated
SILENCE_S = 1.0  # a streamed request hears from the server at least this often


class RequestLog:
    """One CSV row per request (git-ignored by default): raw material for the thesis tables.

    `client` is the address the request came from: 127.0.0.1 for the Unity editor on this PC and for a headset
    connected through the USB cable (adb reverse), the headset's LAN address over Wi-Fi.
    A log written with other columns (older version) is renamed aside instead of being mixed with the new rows.
    """

    def __init__(self, path: Optional[Path]):
        self.path = path
        self._lock = threading.Lock()

    def write(self, row: dict) -> None:
        if self.path is None:
            return
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            new = not self.path.exists()
            if not new:
                with self.path.open(encoding="utf-8") as f:
                    header = f.readline().strip()
                if header != ",".join(LOG_FIELDS):
                    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
                    self.path.rename(self.path.with_name(f"{self.path.stem}_old_{stamp}{self.path.suffix}"))
                    new = True
            with self.path.open("a", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=LOG_FIELDS, extrasaction="ignore")
                if new:
                    w.writeheader()
                w.writerow(row)


def _ms(x: Optional[float]) -> str:
    return "" if x is None else f"{x:.1f}"


def load_references(scene_dir: Path) -> dict[str, np.ndarray]:
    """object id -> dense reference cloud (N x 3) sampled from the object's original mesh by build_scene.py."""
    return {f.name[:-len("_ref.npy")]: np.load(f)[:, :3] for f in sorted(scene_dir.glob("*_ref.npy"))}


def scene_bodies(scene_dir: Path, kind: str, only: Optional[set[str]] = None) -> list[bytes]:
    """What the headset sends for the scene's objects (kind "sketch": their PNG; "points": their sparse cloud as float32),
    in the scene's order: what a backend prepares at start. only: the objects served (--objects)."""
    manifest = scene_dir / "scene.json"
    if not manifest.exists():
        return []
    bodies = []
    for o in json.loads(manifest.read_text(encoding="utf-8")).get("objects", []):
        name = o.get("sketch" if kind == "sketch" else "points")
        if not name or (only and o["id"] not in only) or not (scene_dir / name).exists():
            continue
        bodies.append((scene_dir / name).read_bytes() if kind == "sketch"
                      else encode_points(load_pointcloud(scene_dir / name)[0]))
    return bodies


def _safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", text)[:60] or "mesh"


def create_app(backend, inputs_dir: Path = DATA_INPUTS, log_csv: Optional[Path] = DEFAULT_LOG,
               verbose: bool = True, objects: Optional[set[str]] = None,
               references: Optional[dict[str, np.ndarray]] = None, save_meshes: Optional[Path] = None,
               startup: Optional[dict] = None, share: bool = True) -> FastAPI:
    """objects: if given, POST /reconstruct serves only these object ids and refuses the others at once (HTTP 409,
    not logged), so that on a slow edge the client's queue is not blocked by objects that cannot finish.
    startup: StartupStatus.summary(), what the start loaded and how long each step took: in /health ("steps", "facts",
    "startup_s") for a headset that connects after the start.
    references: object id -> dense reference cloud of the original mesh: the accuracy of each mesh sent is measured.
    save_meshes: folder where every mesh sent is also written, as <request id>_<object id>.glb.
    share: one mesh for all the requests of the same object (edge/sharing.py; the generative models, which stream)."""
    app = FastAPI(title="ondemand-mesh-vr edge server", version="0.1.0",
                  description="Sparse point cloud in, reconstructed mesh (.glb) out.")
    model_lock = asyncio.Lock()  # one reconstruction at a time: the model owns the GPU
    streams = bool(getattr(backend, "streams", False))  # POST /reconstruct?...&stream=1: the mesh while it grows
    conditions = hasattr(backend, "condition")  # POST /condition: the encoder's output, for a model on the headset
    weights = weights_id(backend.manifest) if conditions else ""  # and which official weights it belongs to
    helps = bool(getattr(backend, "helps", False))  # POST /help: a headset that makes an object by itself meanwhile
    batching = bool(getattr(backend, "batching", False))  # --batch: the backend runs several at once, queues the rest
    share = share and streams  # not the mock, whose requests must each take their time, nor the classical methods
    shared = sharing.Shared(sharing.KEPT if share else 0)
    named: dict[str, Client] = {}  # the requests under way that said a name (client=)
    # The requests' own threads. asyncio's pool has a handful (CPUs + 4): with many headsets the objects waiting for a
    # place held them all, and a finished mesh waited behind them to be exported and sent
    request_threads = ThreadPoolExecutor(REQUEST_THREADS, thread_name_prefix="request")
    log = RequestLog(log_csv)
    state = {"served": 0, "started": time.time(), "durations": [], "rows": [], "current": None}
    describe = backend.describe()
    label = describe.get("model_display", describe["model"])
    budget_s = getattr(backend, "time_budget_s", None) or 0.0

    async def generate(function, *args, **kwargs):
        call = functools.partial(function, *args, **kwargs)
        return await asyncio.get_running_loop().run_in_executor(request_threads, call)

    def record(row: dict) -> None:
        log.write(row)
        state["rows"] = (state["rows"] + [row])[-KEEP_ROWS:]

    async def make(making: Making, xyz, normals, sketch, object_id: str, seed: int, told: bool) -> Made:
        """One mesh, for all the requests that want it. told: the model says the tokens while it generates them."""
        async with (contextlib.nullcontext() if batching else model_lock):
            began = time.perf_counter()
            state["current"] = {"object": object_id, "started": time.time()}  # for /health: what is being generated
            try:
                extra = {"on_tokens": making.on_tokens, "on_start": making.on_start} if told else {}
                if helps:
                    extra["helped"] = making.helped
                if sketch is not None:
                    rec: Reconstruction = await generate(backend.reconstruct_sketch, sketch, seed, **extra)
                else:
                    rec = await generate(backend.reconstruct, xyz, normals, seed, **extra)
                t_export = time.perf_counter()
                glb = await asyncio.to_thread(export_glb, rec.mesh, getattr(backend, "flat_shading", False))
                return Made(rec, glb, began, (time.perf_counter() - t_export) * 1e3)
            finally:
                state["current"] = None

    def ask(xyz, normals, *, source: str, object_id: str, seed: int, bytes_in: int, request: Optional[Request] = None,
            sketch: Optional[np.ndarray] = None, stream: bool = False, room: str = "",
            name: str = "") -> tuple[Client, dict, Making]:
        """A request arrives: who asks, its row for the log as far as it goes, and its mesh, which the model starts now unless
        it is already making it, or has made it, for another. xyz/normals: a point cloud; or xyz=None and sketch = (224, 224)
        bool strokes (format=sketch)."""
        client = Client(uuid.uuid4().hex[:8], stream)
        if name:
            named[name] = client
        row = {"timestamp": dt.datetime.now().isoformat(timespec="milliseconds"), "t_epoch": f"{time.time():.3f}",
               "request_id": client.id,
               "source": source, "object_id": object_id, "backend": describe["backend"],
               "model": describe["model"], "points_in": 0 if xyz is None else len(xyz), "bytes_in": bytes_in}
        if request is not None:
            row.update(client=request.client.host if request.client else "",
                       user_agent=request.headers.get("user-agent", ""))
        same = (room, sketch_key(sketch) if sketch is not None else cloud_key(xyz, normals, seed), seed)
        making = shared.join(same if share else client.id, client,
                             lambda making: make(making, xyz, normals, sketch, object_id, seed, told=share or stream))
        row["made_for"] = "" if making.maker == client.id else making.maker
        return client, row, making

    def no_mesh(client: Client, row: dict, status: int, detail: str) -> None:
        row.update(status=f"error {status}", detail=detail, server_ms=_ms((time.perf_counter() - client.asked) * 1e3))
        record(row)

    async def answer(client: Client, row: dict, making: Making) -> tuple[Reconstruction, bytes, dict]:
        """The mesh of a request once it is finished, logged: the mesh, its .glb and the X-* headers; HTTPException when it
        failed."""
        try:
            made: Made = await asyncio.shield(making.end)
        except ReconstructionError as e:
            no_mesh(client, row, e.status_code, str(e))
            raise HTTPException(e.status_code, str(e)) from e
        except Exception as e:  # unexpected failure inside the model: report it instead of a bare 500
            detail = f"{type(e).__name__}: {str(e).splitlines()[0][:300] if str(e) else ''}"
            no_mesh(client, row, 500, detail)
            print(f"[edge] {client.id} failed: {detail}", file=sys.stderr, flush=True)
            raise HTTPException(500, detail) from e
        follows = bool(row["made_for"])
        if follows:
            made = made.seen_by(client)
        rec, glb, object_id = made.rec, made.glb, row["object_id"]
        # outside the model lock: the next reconstruction does not wait for the evaluation
        quality, quality_ms = None, None
        reference = references.get(object_id) if references else None
        if reference is not None:
            t_quality = time.perf_counter()
            if object_id not in making.accuracy:
                making.accuracy[object_id] = asyncio.ensure_future(asyncio.to_thread(quality_metrics, rec.mesh, reference))
            quality = await asyncio.shield(making.accuracy[object_id])
            quality_ms = (time.perf_counter() - t_quality) * 1e3
        mesh_file = ""
        if save_meshes is not None:
            save_meshes.mkdir(parents=True, exist_ok=True)
            mesh_file = f"{client.id}_{_safe_name(object_id or row['source'])}.glb"
            (save_meshes / mesh_file).write_bytes(glb)
        server_ms = (time.perf_counter() - client.asked) * 1e3
        # waited_ms: the model was still preparing the scene
        queue_ms = rec.info.get("queue_ms", (made.began - client.asked) * 1e3 + rec.info.get("waited_ms", 0.0))
        tm = rec.timings_ms
        together = {}  # --batch: with how many others it was generated
        if "batch_max" in rec.info:
            together = {"batch_mean": f"{rec.info['batch_mean']:.1f}", "batch_max": str(rec.info["batch_max"])}
        state["served"] += 1
        if not follows:  # typical_s is how long a mesh takes
            state["durations"] = (state["durations"] + [server_ms / 1e3])[-10:]
        row.update(status="ok", bytes_out=len(glb), vertices=len(rec.mesh.vertices), triangles=len(rec.mesh.faces),
                   queue_ms=_ms(queue_ms), preprocess_ms=_ms(tm["preprocess"]), inference_ms=_ms(tm["inference"]),
                   postprocess_ms=_ms(tm["postprocess"]), export_ms=_ms(made.export_ms), server_ms=_ms(server_ms),
                   decode_steps=rec.info.get("decode_steps") or "", quality_ms=_ms(quality_ms), mesh_file=mesh_file,
                   tokens=rec.info.get("tokens") or "", **together)
        for stage in ("encoder", "prefill", "decode"):  # the model's own stages (sketch models: encoding vs decoding)
            if rec.info.get(f"{stage}_s") is not None:
                row[f"{stage}_ms"] = _ms(rec.info[f"{stage}_s"] * 1e3)
        if rec.info.get("first_triangle_s") is not None:
            row["first_triangle_ms"] = _ms(rec.info["first_triangle_s"] * 1e3)
        if "pauses" in rec.info:
            row.update(paused_ms=_ms(rec.info["paused_s"] * 1e3), pauses=rec.info["pauses"])
        if quality:
            row.update(fscore=f"{quality['fscore@0.01']:.4f}", precision=f"{quality['precision']:.4f}",
                       recall=f"{quality['recall']:.4f}", chamfer_l2=f"{quality['chamfer_l2']:.6f}")
        record(row)
        if verbose:
            name = object_id or row["source"]
            accuracy = f", F-score {quality['fscore@0.01']:.2f}" if quality else ""
            what = "sketch" if row["points_in"] == 0 else f"{row['points_in']} points"
            others = rec.info.get("batch_max", 1) - 1
            with_others = f", generated with up to {others} other{'s' if others > 1 else ''}" if others > 0 else ""
            print(f"[edge] {client.id} {name}: {what} -> {len(rec.mesh.faces)} triangles ({len(glb) / 1024:.1f} KB) | "
                  + (f"the mesh of {making.maker}, " if follows else
                     f"queue {queue_ms:.0f} ms, inference {tm['inference']:.0f} ms, ")
                  + f"total {server_ms:.0f} ms{accuracy}{'' if follows else with_others}", flush=True)
        headers = {
            "X-Request-Id": client.id, "X-Backend": describe["backend"], "X-Model": describe["model"],
            "X-Model-Label": label,
            "X-Points-In": str(row["points_in"]), "X-Vertices": str(len(rec.mesh.vertices)),
            "X-Triangles": str(len(rec.mesh.faces)), "X-Queue-Ms": f"{queue_ms:.2f}",
            "X-Preprocess-Ms": f"{tm['preprocess']:.2f}", "X-Inference-Ms": f"{tm['inference']:.2f}",
            "X-Postprocess-Ms": f"{tm['postprocess']:.2f}", "X-Export-Ms": f"{made.export_ms:.2f}",
            "X-Server-Ms": f"{server_ms:.2f}",
        }
        if follows:
            headers["X-Shared"] = "1"
        if rec.info.get("decode_steps"):
            headers["X-Decode-Steps"] = str(rec.info["decode_steps"])
        if rec.info.get("truncated"):
            headers["X-Truncated"] = "1"
        if together:
            headers.update({"X-Batch-Mean": together["batch_mean"], "X-Batch-Max": together["batch_max"]})
        if quality:
            headers.update({"X-FScore": f"{quality['fscore@0.01']:.4f}", "X-Precision": f"{quality['precision']:.4f}",
                            "X-Recall": f"{quality['recall']:.4f}", "X-Chamfer-L2": f"{quality['chamfer_l2']:.6f}",
                            "X-Quality-Ms": f"{quality_ms:.2f}"})
        return rec, glb, headers

    async def reconstruct_and_reply(xyz, normals, **kwargs) -> Response:
        _, glb, headers = await answer(*ask(xyz, normals, **kwargs))
        return Response(content=glb, media_type="model/gltf-binary", headers=headers)

    def done_line(rec: Reconstruction, glb: bytes, headers: dict) -> dict:
        """The last line of a streamed reconstruction: what the .glb's headers say, and how to put the tokens'
        triangles in the mesh's frame ((p - centre) * scale, the first raw_triangles of them), or the .glb itself when it is
        not made of them."""
        i = rec.info
        first_s = i.get("first_triangle_s")
        done = {"server_ms": float(headers["X-Server-Ms"]), "queue_ms": float(headers["X-Queue-Ms"]),
                "inference_ms": float(headers["X-Inference-Ms"]), "backend": describe["backend"],
                "model": describe["model"], "label": label,
                "tokens": i["tokens"] or i["decode_steps"] or 0, "steps": i["decode_steps"] or 0,
                "triangles": len(rec.mesh.faces), "vertices": len(rec.mesh.vertices),
                "raw_triangles": i["raw_triangles"] or 0, "centre": i["centre"], "scale": i["scale"],
                "truncated": bool(i.get("truncated")), "batch_max": int(i.get("batch_max", 1)),
                "first_triangle_ms": None if first_s is None else round(first_s * 1e3, 1),
                "paused_ms": round(i.get("paused_s", 0.0) * 1e3, 1), "pauses": i.get("pauses", 0),
                "shared": "X-Shared" in headers}
        for key, name in (("fscore", "X-FScore"), ("precision", "X-Precision"), ("recall", "X-Recall"),
                          ("chamfer_l2", "X-Chamfer-L2")):
            if name in headers:
                done[key] = float(headers[name])
        if i["raw_triangles"] is None:
            done["glb"] = base64.b64encode(glb).decode("ascii")
        return done

    async def stream_reconstruction(xyz, normals, **kwargs):
        """NDJSON: {"start": {...}} (point clouds: what the tokens are and where they go; MeshPad with --batch: the seed of
        this sequence), {"t": [ids]} after each decoder pass, {"wait": n requests waiting} after a second of silence, and at
        the end {"done": {...}} or {"error": ..., "status": ...}. A client that leaves (499 in the log) drops its object, if
        nobody else waits for it."""
        client, row, making = ask(xyz, normals, stream=True, **kwargs)
        name = kwargs.get("name")
        try:
            while (lines := await client.lines(SILENCE_S)) is not None:
                state_now = {} if lines or not hasattr(backend, "state") else backend.state()
                yield lines or json_line({"wait": state_now.get("waiting", 0)})
            try:
                last = {"done": done_line(*await answer(client, row, making))}
            except HTTPException as e:
                last = {"error": str(e.detail), "status": e.status_code}
            except Exception as e:  # the stream must end with a line the client understands
                last = {"error": f"{type(e).__name__}: {e}", "status": 500}
            yield json_line(last)
        except (asyncio.CancelledError, GeneratorExit):
            if "status" not in row and client.finished:
                row.update(status="by headset", detail=f"finished on the headset, after {len(making.ids)} tokens here",
                           server_ms=_ms((time.perf_counter() - client.asked) * 1e3))
                record(row)
            elif "status" not in row:
                no_mesh(client, row, 499, f"the client left after {len(making.ids)} tokens")
            raise
        finally:
            shared.leave(making, client)
            if named.get(name) is client:
                del named[name]

    def load_stored_cloud(name: str, points: int):
        manifest_path = inputs_dir / "manifest.json"
        if not manifest_path.exists():
            raise HTTPException(404, f"no {manifest_path.name} in {inputs_dir}: run python data/inputs/generate_pointclouds.py")
        shapes = json.loads(manifest_path.read_text(encoding="utf-8")).get("shapes", {})
        if name not in shapes:
            raise HTTPException(404, f"unknown shape {name!r}; available: {', '.join(sorted(shapes))}")
        clouds = shapes[name].get("clouds", {})
        if str(points) not in clouds:
            raise HTTPException(404, f"{name}: no cloud with {points} points; available: {', '.join(clouds)}")
        files = clouds[str(points)].get("files", {})
        for kind in ("npy", "ply", "xyz"):  # npy/ply also carry the true normals
            entry = files.get(kind)
            if entry and (inputs_dir / entry["path"]).exists():
                path = inputs_dir / entry["path"]
                xyz, normals = load_pointcloud(path)
                return xyz, normals, path
        raise HTTPException(404, f"{name} n={points}: files listed in the manifest but missing on disk; "
                                 f"run python data/inputs/generate_pointclouds.py")

    @app.get("/health")
    async def health() -> dict:
        durations = state["durations"]
        typical_s = statistics.median(durations) if durations else describe.get("simulated_inference_s", 0.0)
        busy = backend.state() if hasattr(backend, "state") else {}
        now = state["current"]
        current = None if now is None else {
            "object": now["object"], "elapsed_s": round(time.time() - now["started"], 1),
            "steps": backend.progress().get("steps") if hasattr(backend, "progress") else None}
        return {"status": "ok", "max_batch": 1, **describe, **busy, "label": label, "current": current,
                "stream": streams, "share": share, "help": helps, "condition": conditions, "weights": weights,
                "requests_served": state["served"], "uptime_s": round(time.time() - state["started"], 1),
                "objects": sorted(objects) if objects is not None else "all",
                "typical_s": round(float(typical_s), 1), "budget_s": float(budget_s), "server_time": time.time(),
                "cpu_s": round(time.process_time(), 2),
                "accuracy_objects": sorted(references) if references else [], **(startup or {})}

    @app.post("/reconstruct", response_class=Response,
              responses={200: {"content": {"model/gltf-binary": {}}, "description": "the reconstructed mesh"}})
    async def reconstruct(request: Request, fmt: str = Query("xyz", alias="format"), object_id: str = "",
                          seed: int = 0, stream: int = 0, room: str = "", client: str = "") -> Response:
        """Body: the point cloud as raw little-endian float32 (N x 3, or N x 6 with format=xyzn), or with
        format=sketch an image file (PNG) of the object's sketch. stream=1 (when /health says "stream"): NDJSON lines with
        the tokens while the mesh is generated instead of the .glb at the end. room: the mesh is shared (when /health says
        "share") only with the requests that say the same. client: a name for this request, for POST /help (with stream=1)."""
        if stream and not streams:
            raise HTTPException(400, f"this server does not stream meshes ({label} makes them whole)")
        if objects is not None and object_id not in objects:
            raise HTTPException(409, f"object {object_id!r} is not served by this server "
                                     f"(--objects {','.join(sorted(objects))})")
        body = await request.body()
        xyz = normals = strokes = None
        try:
            if fmt == "sketch":
                strokes = decode_sketch(body)
            else:
                xyz, normals = decode_points(body, fmt)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        what = dict(source="client", object_id=object_id, seed=seed, bytes_in=len(body), request=request, sketch=strokes,
                    room=room)
        if stream:
            return StreamingResponse(stream_reconstruction(xyz, normals, name=client, **what), media_type="application/x-ndjson")
        return await reconstruct_and_reply(xyz, normals, **what)

    @app.post("/help")
    async def help_with(state: Literal["on", "off", "done"], client: str = "") -> dict:
        """The headset that asked for a mesh, waiting for its turn, makes it by itself too (on), has given up (off), or has
        finished it (done: it hangs up). While it does, and if nobody else waits for that mesh, the others come first."""
        found = named.get(client) if helps else None
        if found is None:
            raise HTTPException(404, f"no request under way is called {client!r}" if helps else "this server takes no help")
        found.helps, found.finished = state != "off", state == "done"
        return {"state": state}

    @app.post("/condition", response_class=Response,
              responses={200: {"content": {"application/octet-stream": {}}, "description": "fp16, rows x hidden"}})
    async def condition(request: Request, object_id: str = "") -> Response:
        """Body: a sketch (image file). The encoder's output for it, little-endian fp16, X-Rows x X-Hidden: with it the
        decoder on the headset can go on when this server disappears. X-Package: the package it was made with, X-Weights:
        the official weights in it, the same for a package written on another PC. Encoded once per sketch, as for
        /reconstruct; X-Encoder-Ms: what that took, now or before."""
        if not conditions:
            raise HTTPException(400, "this server has no conditions to give (it does with MeshInPainting or MeshPad and --batch)")
        try:
            strokes = decode_sketch(await request.body())
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        cond, _ = await asyncio.to_thread(backend.condition, strokes)
        values = cond.float().cpu().numpy().astype("<f2")
        return Response(content=values.tobytes(), media_type="application/octet-stream",
                        headers={"X-Rows": str(values.shape[0]), "X-Hidden": str(values.shape[1]),
                                 "X-Package": str(backend.manifest.get("id", "")), "X-Weights": weights,
                                 "X-Encoder-Ms": f"{1e3 * backend.encode_s.get(backend.sketch_key(strokes), 0.0):.1f}"})

    @app.get("/requests", response_class=PlainTextResponse)
    async def requests_since(since: float = 0.0) -> PlainTextResponse:
        """The requests logged since a unix time, as CSV with the log's columns: a session run on another PC
        fetches its own rows this way (the server's log file stays on this PC)."""
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=LOG_FIELDS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(r for r in state["rows"] if float(r.get("t_epoch") or 0) >= since)
        return PlainTextResponse(out.getvalue(), media_type="text/csv")

    @app.get("/meshes/{name}", response_class=Response,
             responses={200: {"content": {"model/gltf-binary": {}}, "description": "a mesh saved with --save-meshes"}})
    async def saved_mesh(name: str) -> Response:
        path = save_meshes / name if save_meshes is not None and MESH_FILE.match(name) else None
        if path is None or not path.is_file():
            raise HTTPException(404, f"no saved mesh {name!r} (is the server started with --save-meshes?)")
        return Response(content=path.read_bytes(), media_type="model/gltf-binary")

    @app.get("/shapes")
    async def shapes() -> dict:
        manifest_path = inputs_dir / "manifest.json"
        if not manifest_path.exists():
            return {"shapes": {}}
        data = json.loads(manifest_path.read_text(encoding="utf-8")).get("shapes", {})
        return {"shapes": {name: sorted(int(n) for n in entry.get("clouds", {})) for name, entry in data.items()}}

    @app.get("/shapes/{name}/points", response_class=Response)
    async def shape_points(name: str, points: int = 2048) -> Response:
        xyz, _, _ = load_stored_cloud(name, points)
        return Response(content=encode_points(xyz), media_type="application/octet-stream",
                        headers={"X-Points": str(len(xyz)), "X-Format": "xyz"})

    @app.get("/shapes/{name}/mesh", response_class=Response,
             responses={200: {"content": {"model/gltf-binary": {}}, "description": "the reconstructed mesh"}})
    async def shape_mesh(request: Request, name: str, points: int = 2048, seed: int = 0) -> Response:
        xyz, normals, _ = load_stored_cloud(name, points)
        return await reconstruct_and_reply(xyz, normals, source="stored", object_id=f"{name}_n{points}", seed=seed,
                                           bytes_in=0, request=request)

    return app


# ============================================================================ CLI
def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--backend", choices=("mock", "model", "classical"), default="mock",
                   help="mock = convex hull (no weights); model = MeshAnything V2 / FastMesh / TreeMeshGPT / MeshPad / "
                        "MeshInPainting; "
                        "classical = hull / alpha shape / Ball Pivoting / Poisson (--method)")
    p.add_argument("--method", default="ball_pivoting", help="classical: hull | alpha | ball_pivoting | poisson")
    p.add_argument("--target-faces", type=int, default=None,
                   help="classical: decimate every mesh to this many triangles (e.g. 1000)")
    p.add_argument("--model", default="meshanything",
                   help="meshanything | fastmesh | treemeshgpt | meshinpainting_pc (point clouds) | meshpad | meshinpainting "
                        "(sketch images)")
    p.add_argument("--encoder-device", default="auto",
                   help="MeshPad, MeshInPainting, MeshAnything V2 with --batch: device of the encoder; auto = CPU when the GPU "
                        "has less than 6 GB")
    p.add_argument("--variant", default=None,
                   help="FastMesh: V1K | V4K; TreeMeshGPT: 7bit | 9bit; MeshInPainting: spec_long (default, with its speculator) | ss_ctrl")
    p.add_argument("--device", default="auto", help="auto | cpu | cuda")
    p.add_argument("--precision", default="auto",
                   choices=("auto", "fp32", "fp16", "bf16", "fp16-full", "bf16-full"),
                   help="auto = fp16-full on GPU, fp32 on CPU")
    p.add_argument("--attn", default="auto", choices=("auto", "sdpa", "flash"))
    p.add_argument("--time-budget-s", type=float, default=None,
                   help="abort a generation after S seconds (HTTP 504) instead of blocking the queue")
    p.add_argument("--max-new-tokens", type=int, default=None, help="truncate generation (partial meshes)")
    p.add_argument("--batch", type=int, default=None, metavar="N",
                   help="MeshPad, MeshInPainting, MeshAnything V2: generate up to N requests together (a request arriving "
                        "while others are generating joins them); MeshInPainting then runs its pass engine (fp32, CUDA "
                        "graphs, the headset's tokens), MeshAnything V2 one for the samples of all the objects (fp16); "
                        "without it one at a time, as before. With the mock: N requests at once")
    p.add_argument("--no-turns", action="store_true",
                   help="MeshInPainting with --batch: an object that has a place in the passes keeps it until its mesh is finished, "
                        "as until 28 December 2026, instead of leaving it for a while to one that has just arrived "
                        "(mesh_wrappers/turns.py): to measure what the turns change")
    p.add_argument("--no-share", action="store_true",
                   help="a mesh for every request, as until 30 December 2026, instead of one for all those of the same object "
                        "(edge/sharing.py): to measure what sharing changes")
    p.add_argument("--mock-delay-s", type=float, default=0.0, help="mock: simulated inference time per request")
    p.add_argument("--host", default="127.0.0.1", help="127.0.0.1 = this PC only; 0.0.0.0 = whole LAN")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--log-csv", type=Path, default=DEFAULT_LOG, help="per-request CSV log")
    p.add_argument("--no-log", action="store_true", help="do not write the CSV log")
    p.add_argument("--scene", default="demo_room",
                   help="scene whose objects are encoded at start and get an accuracy measure (data/scenes/<scene>)")
    p.add_argument("--encode-on-request", action="store_true",
                   help="the encoder runs for each request, as when one measures it, instead of once per object, the "
                        "scene's ones at start (MeshInPainting with --batch: nothing prepared at start, kept once encoded)")
    p.add_argument("--raw-points", action="store_true",
                   help="MeshAnything V2: the client's points as they are, repeated up to 8192 and with estimated normals, as "
                        "until 20 December 2026, instead of points spread on the faces found in them (mesh_wrappers/surface.py)")
    p.add_argument("--samples", type=int, default=None, metavar="N",
                   help="MeshAnything V2: random samples of the object's surface generated together, until the first that ends "
                        "with a mesh that covers the cloud (mesh_wrappers/race.py); default 8, 4 on a GPU under 6 GB, 1 on the CPU")
    p.add_argument("--no-quality", action="store_true", help="do not measure the accuracy of the meshes")
    p.add_argument("--save-meshes", type=Path, default=None, help="also write every mesh sent to this folder")
    p.add_argument("--objects", default=None,
                   help="comma-separated object ids to serve (e.g. box_01); the others are refused at once, so a "
                        "slow model does not block the client's queue with objects it cannot finish")
    return p.parse_args(argv)


def shares(args: argparse.Namespace) -> bool:
    """One mesh for all the requests of the same object; not when each request is to be measured."""
    return not args.no_share and not args.encode_on_request


def make_backend(args: argparse.Namespace, log=print, progress=None):
    """The backend the options ask for; RuntimeError with the reason when it cannot start. progress: StartupStatus
    (begin / advance), told what is being loaded."""
    from mesh_wrappers.registry import ALIASES

    if args.backend == "mock":
        return MockBackend(args.mock_delay_s, args.batch)
    if args.backend == "classical":
        if progress is not None:
            progress.begin("warmup", f"Open3D · {args.method} · warm-up on 512 points")
        return ClassicalBackend(args.method, args.target_faces)
    model = ALIASES.get(args.model.lower(), args.model.lower())
    if args.batch is not None:
        if model not in ("meshpad", "meshinpainting", "meshanything") or args.batch < 1:
            raise RuntimeError("--batch N (N >= 1) is for --model meshpad, meshinpainting or meshanything")
        if model == "meshanything":
            log(f"[edge] loading MeshAnything V2 on {args.device}, up to {args.batch} objects together...")
            return RacesBackend(args.batch, args.device, args.time_budget_s, args.max_new_tokens, args.encoder_device, args.attn,
                                log=log, progress=progress, keep=not args.encode_on_request, raw_points=args.raw_points,
                                samples=args.samples)
        if model == "meshinpainting":
            if args.variant not in (None, "spec_long"):
                raise RuntimeError("--batch with MeshInPainting runs the spec_long package (no --variant ss_ctrl)")
            log(f"[edge] loading MeshInPainting's pass engine on {args.device}, up to {args.batch} objects together...")
            return PassesBackend(args.batch, args.device, args.time_budget_s, args.max_new_tokens, log=log,
                                 progress=progress, turns=not args.no_turns)
        log(f"[edge] loading MeshPad on {args.device}, up to {args.batch} objects together...")
        return BatchedSketchBackend(args.batch, args.device, args.time_budget_s, args.max_new_tokens, log=log,
                                    encoder_device=args.encoder_device, progress=progress, keep=not args.encode_on_request)
    log(f"[edge] loading {args.model} on {args.device} (this takes a while)...")
    return ModelBackend(args.model, args.variant, args.device, args.precision, args.attn, args.time_budget_s,
                        args.max_new_tokens, encoder_device=args.encoder_device, progress=progress, log=log,
                        keep=not args.encode_on_request, raw_points=args.raw_points, samples=args.samples)


def torch_step(startup: StartupStatus, device: str) -> None:
    """The first step of a model's start: torch imported and CUDA initialised, with the versions and the GPU."""
    startup.begin("torch", "import torch")
    import torch

    text = f"torch {torch.__version__}" + (f" · CUDA {torch.version.cuda}" if torch.version.cuda else "")
    startup.fact("torch", torch.__version__)
    if device != "cpu" and torch.cuda.is_available():
        props = torch.cuda.get_device_properties(0)
        gpu = f"{props.name} {props.total_memory / 2**30:.1f} GB"
        startup.fact("gpu", gpu)
        text += f" · {gpu} · sm{props.major}{props.minor}"
    startup.advance(text=text)


def main(argv=None) -> int:
    import uvicorn

    args = parse_args(argv)
    # the port is taken at once: until the app below exists /health answers 503 "starting" with what is being loaded
    # (the headset's loading screen), and another server already on this port is found now, not after the model
    try:
        startup = StartupStatus(args.host, args.port, backend=args.backend, model=args.model,
                                device=args.device).start()
    except OSError as e:
        print(f"[edge] cannot start: port {args.port} on {args.host} is not free ({e}): is another edge server "
              f"running?", file=sys.stderr)
        return 1

    def log(message: str) -> None:
        print(message, flush=True)
        startup.note(message)

    try:
        if args.backend == "model":
            torch_step(startup, args.device)
        backend = make_backend(args, log=log, progress=startup)
    except RuntimeError as e:
        print(f"[edge] cannot start: {e}", file=sys.stderr)
        startup.close()
        return 1
    except BaseException:
        startup.close()
        raise
    objects = {o.strip() for o in args.objects.split(",") if o.strip()} if args.objects else None
    if hasattr(backend, "prefetch") and not args.encode_on_request:  # the scene is known: encoded now, in the background
        bodies = scene_bodies(SCENES / args.scene, backend.input_kind, objects)
        if bodies:
            backend.prefetch(bodies)
            print(f"[edge] encoding {len(bodies)} objects of '{args.scene}' in the background", flush=True)
    info = backend.describe()
    print("[edge] backend: " + ", ".join(f"{k}={v}" for k, v in info.items()), flush=True)
    log_csv = None if args.no_log else args.log_csv
    if log_csv:
        print(f"[edge] request log: {log_csv}", flush=True)
    print(f"[edge] API docs: http://{'127.0.0.1' if args.host == '0.0.0.0' else args.host}:{args.port}/docs",
          flush=True)
    if args.host == "0.0.0.0":
        from edge.netinfo import lan_ipv4_addresses

        addresses = lan_ipv4_addresses()
        for ip in addresses:
            print(f"[edge] reachable from the local network (e.g. the headset) at http://{ip}:{args.port}", flush=True)
        if addresses:
            print("[edge] if a firewall asks, allow it (Windows: Python on PRIVATE networks; Linux with ufw: "
                  f"sudo ufw allow {args.port}/tcp), or the headset cannot connect", flush=True)
    if objects:
        print(f"[edge] serving only: {', '.join(sorted(objects))} (other objects are refused at once)", flush=True)
    references = None
    if not args.no_quality:
        startup.begin("references", f"reference clouds {args.scene}")
        references = load_references(SCENES / args.scene) or None
        if references:
            points = sum(len(r) for r in references.values())
            startup.advance(text=f"reference clouds {args.scene} · {len(references)} objects · {points:,} points")
            print(f"[edge] accuracy measured for the objects of '{args.scene}': {', '.join(references)}", flush=True)
        else:
            print(f"[edge] no reference clouds in {SCENES / args.scene}: accuracy off "
                  f"(build them with: python data/scenes/build_scene.py)", flush=True)
    if args.save_meshes:
        print(f"[edge] meshes saved in {args.save_meshes}", flush=True)
    startup.begin("api", f"FastAPI + uvicorn · {args.host}:{args.port}")
    app = create_app(backend, log_csv=log_csv, objects=objects, references=references, save_meshes=args.save_meshes,
                     startup=startup.summary(), share=shares(args))
    server = uvicorn.Server(uvicorn.Config(app, host=args.host, port=args.port, log_level="info", access_log=False))
    server.run(sockets=[startup.handover()])  # the same listening socket: nobody finds the port closed meanwhile
    return 0


if __name__ == "__main__":
    sys.exit(main())
