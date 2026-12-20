"""The scene's objects through the Edge server, one point-cloud model at a time: time, tokens, accuracy.

    python -m benchmarks.points_scene --model meshinpainting_pc --time-budget-s 180
    python -m benchmarks.points_scene --model meshinpainting_pc --true-points     # 8192 surface points, true normals
    python -m benchmarks.points_scene --sheet DIR1 DIR2 DIR3                       # picture of several runs

Starts `python -m edge.server --backend model --model M`, posts each object's cloud as the headset does (its sparse
.xyz; the server estimates the normals) and reads time and F-score from the response and tokens from the server's log.
--true-points sends instead 8192 points with the true normals from the object's dense reference cloud (format=xyzn).
Output: benchmarks/results/points_<model>_<timestamp>/ with results.json, summary.md, server.csv, server.log and
meshes/ (git-ignored).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "models"), str(ROOT)]

import numpy as np  # noqa: E402

SCENES = ROOT / "data" / "scenes"
RESULTS = ROOT / "benchmarks" / "results"


def get(url: str, timeout: float = 10) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def cloud_body(scene: Path, entry: dict, true_points: bool, seed: int) -> tuple[bytes, str, int]:
    if true_points:
        ref = np.load(scene / f"{entry['id']}_ref.npy")
        pick = np.random.default_rng(seed).choice(len(ref), 8192, replace=False)
        arr, fmt = ref[pick, :6], "xyzn"
    else:
        arr, fmt = np.loadtxt(scene / entry["points"], dtype=np.float32, ndmin=2), "xyz"
    return np.ascontiguousarray(arr, dtype="<f4").tobytes(), fmt, len(arr)


def start_server(args, out: Path) -> subprocess.Popen:
    cmd = [sys.executable, "-m", "edge.server", "--backend", "model", "--model", args.model, "--port", str(args.port),
           "--time-budget-s", str(args.time_budget_s), "--scene", args.scene, "--log-csv", str(out / "server.csv"),
           "--save-meshes", str(out / "meshes"), "--device", args.device,
           "--encode-on-request"]  # the encoder's time is part of what is measured: not prepared at start
    log = open(out / "server.log", "w", encoding="utf-8")
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    t0 = time.time()
    while time.time() - t0 < 600:
        if proc.poll() is not None:
            raise SystemExit(f"the server stopped at start-up, see {out / 'server.log'}")
        try:
            get(f"http://127.0.0.1:{args.port}/health", 3)
            return proc
        except (urllib.error.URLError, OSError):
            time.sleep(2)
    proc.kill()
    raise SystemExit("the server did not answer within 10 minutes")


def run(args) -> Path:
    scene = SCENES / args.scene
    manifest = json.loads((scene / "scene.json").read_text(encoding="utf-8"))
    entries = [e for e in manifest["objects"] if not args.objects or e["id"] in args.objects]
    kind = "veri" if args.true_points else "scena"
    out = args.out or RESULTS / f"points_{args.model}_{kind}_{dt.datetime.now():%Y%m%d_%H%M%S}"
    out.mkdir(parents=True, exist_ok=True)
    base = f"http://127.0.0.1:{args.port}"
    proc = start_server(args, out)
    rows = []
    try:
        health = json.loads(get(f"{base}/health"))
        for e in entries:
            body, fmt, n = cloud_body(scene, e, args.true_points, args.seed)
            url = f"{base}/reconstruct?format={fmt}&object_id={e['id']}&seed={args.seed}"
            row = {"object": e["id"], "points_sent": n, "format": fmt}
            t0 = time.perf_counter()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=body, method="POST"),
                                            timeout=args.time_budget_s + 600) as r:
                    h = r.headers
                    r.read()
                    row.update(status="ok", triangles=int(h["X-Triangles"]), server_s=float(h["X-Server-Ms"]) / 1e3,
                               fscore=float(h["X-FScore"]) if h["X-FScore"] else None,
                               precision=float(h["X-Precision"]) if h["X-Precision"] else None,
                               recall=float(h["X-Recall"]) if h["X-Recall"] else None,
                               chamfer_l2=float(h["X-Chamfer-L2"]) if h["X-Chamfer-L2"] else None,
                               truncated=h["X-Truncated"] == "1", request_id=h["X-Request-Id"])
            except urllib.error.HTTPError as err:
                row.update(status=f"errore {err.code}", detail=err.read().decode("utf-8", "replace")[:200],
                           server_s=time.perf_counter() - t0)
            rows.append(row)
            print(f"{row['object']:14s} {row['status']:10s} {row.get('server_s', 0):7.1f} s  "
                  f"{row.get('triangles', '-')} tri  F {row.get('fscore', '-')}", flush=True)
        log = {r["request_id"]: r for r in csv.DictReader(io.StringIO(get(f"{base}/requests").decode("utf-8")))}
        for row in rows:
            entry = log.get(row.get("request_id"), {})
            for key in ("tokens", "decode_steps", "encoder_ms", "prefill_ms", "decode_ms"):
                row[key] = float(entry[key]) if entry.get(key) else None
    finally:
        proc.terminate()
        proc.wait(60)
    meta = {"model": args.model, "scene": args.scene, "input": "8192 true points + normals" if args.true_points else
            "sparse scene cloud, normals estimated by the server", "seed": args.seed,
            "time_budget_s": args.time_budget_s, "health": health}
    (out / "results.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=2), encoding="utf-8")
    write_summary(out, meta, rows)
    print(f"-> {out}")
    return out


def write_summary(out: Path, meta: dict, rows: list[dict]) -> None:
    def f(v, spec=".1f"):
        return "–" if v is None else format(v, spec)

    h = meta["health"]
    lines = [f"# {h.get('model_display', meta['model'])}: oggetti di {meta['scene']}", "",
             f"Ingresso: {meta['input']}. Server Edge su {h.get('device_name')}, {h.get('precision')}, limite "
             f"{meta['time_budget_s']:.0f} s per oggetto, seme {meta['seed']}.", "",
             "| Oggetto | Esito | Server [s] | Token | Triangoli | F-score | Precisione | Richiamo |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        tokens = r.get("tokens") or r.get("decode_steps")
        lines.append(f"| {r['object']} | {r['status']} | {f(r.get('server_s'))} | {f(tokens, '.0f')} | "
                     f"{r.get('triangles', '–')} | {f(r.get('fscore'), '.2f')} | {f(r.get('precision'), '.2f')} | "
                     f"{f(r.get('recall'), '.2f')} |")
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# ----------------------------------------------------------------------------- picture
def _shade(triangles: np.ndarray, size: int = 220) -> np.ndarray:
    """Flat-shaded grey picture of an object in its local frame (longest side 1), from azimuth 45 / elevation 30."""
    import open3d as o3d

    az, el = np.radians(45), np.radians(30)
    eye = 2.0 * np.array([np.cos(el) * np.sin(az), np.sin(el), np.cos(el) * np.cos(az)])
    scene = o3d.t.geometry.RaycastingScene()
    v = triangles.reshape(-1, 3).astype(np.float32)
    scene.add_triangles(o3d.core.Tensor(v), o3d.core.Tensor(np.arange(len(v), dtype=np.uint32).reshape(-1, 3)))
    rays = scene.create_rays_pinhole(fov_deg=37.5, center=[0.0, 0.0, 0.0], eye=eye.astype(np.float32),
                                     up=[0.0, -1.0, 0.0], width_px=size, height_px=size)
    hit = scene.cast_rays(rays)
    normals = hit["primitive_normals"].numpy()
    light = eye / np.linalg.norm(eye) + np.array([0.3, 0.6, 0.1])
    light /= np.linalg.norm(light)
    grey = 60 + 170 * np.abs(normals @ light)
    return np.where(np.isfinite(hit["t_hit"].numpy()), grey, 255).clip(0, 255).astype(np.uint8)


def sheet(runs: list[Path], out: Path) -> None:
    """One row per object: the original mesh, then every run's mesh (its folder name on top)."""
    import trimesh
    from PIL import Image, ImageDraw

    sys.path.append(str(ROOT / "data" / "inputs"))
    from generate_pointclouds import canonicalise, load_source
    from mesh_wrappers.mesh_io import canonical

    data = [json.loads((r / "results.json").read_text(encoding="utf-8")) for r in runs]
    scene = SCENES / data[0]["meta"]["scene"]
    entries = {e["id"]: e for e in json.loads((scene / "scene.json").read_text(encoding="utf-8"))["objects"]}
    ids = [r["object"] for r in data[0]["rows"]]
    cell, head = 220, 18
    page = Image.new("L", (cell * (len(runs) + 1) + 120, head + cell * len(ids)), 255)
    draw = ImageDraw.Draw(page)
    for col, (run_dir, d) in enumerate(zip(runs, data)):
        name = d["meta"]["model"] + (" (punti veri)" if "true" in d["meta"]["input"] else "")
        draw.text((120 + cell * (col + 1) + 6, 4), name, fill=0)
    draw.text((126, 4), "originale", fill=0)
    for row, oid in enumerate(ids):
        y = head + cell * row
        draw.text((4, y + cell // 2), oid, fill=0)
        source, _ = canonicalise(load_source(entries[oid]["shape"]))
        page.paste(Image.fromarray(_shade(np.asarray(source.triangles), cell)), (120, y))
        for col, (run_dir, d) in enumerate(zip(runs, data)):
            result = next((r for r in d["rows"] if r["object"] == oid), {})
            files = list((run_dir / "meshes").glob(f"*_{oid}.glb"))
            x = 120 + cell * (col + 1)
            if files:
                mesh = canonical(trimesh.load(files[0], force="mesh"))
                page.paste(Image.fromarray(_shade(np.asarray(mesh.triangles), cell)), (x, y))
                draw.text((x + 4, y + cell - 14), f"F {result.get('fscore', 0):.2f}  {result.get('server_s', 0):.0f} s",
                          fill=0)
            else:
                draw.text((x + 60, y + cell // 2), result.get("status", "non misurato"), fill=0)
    page.save(out)
    print(f"-> {out}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="meshinpainting_pc")
    ap.add_argument("--scene", default="demo_room")
    ap.add_argument("--objects", nargs="*", default=None)
    ap.add_argument("--true-points", action="store_true", help="8192 surface points with the true normals")
    ap.add_argument("--time-budget-s", type=float, default=180)
    ap.add_argument("--device", default="auto")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--port", type=int, default=8011)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--sheet", type=Path, nargs="+", default=None, help="run folders to draw side by side")
    args = ap.parse_args(argv)
    if args.sheet:
        sheet(args.sheet, args.out or args.sheet[0] / "confronto.png")
        return 0
    run(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
