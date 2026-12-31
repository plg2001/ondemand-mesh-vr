"""The scene's sketches or point clouds through the Edge server as the headset sends them: time from each request to its mesh.

    python -m benchmarks.passes_scene --server-args "--backend model --model meshinpainting" --every 0 --label oggi
    python -m benchmarks.passes_scene --server-args "--backend model --model meshinpainting --batch 8" --every 2 --stream
    python -m benchmarks.passes_scene --server-args "--backend model --model meshanything --batch 8" --stream
    python -m benchmarks.passes_scene --url http://127.0.0.1:8000 --every 2 --stream      # a server already running
    python -m benchmarks.passes_scene --compare DIR_TODAY DIR_NEW

Starts `python -m edge.server <server args>` (or uses the one at --url), waits for /health and for the scene's objects to
be encoded in the background, then posts the app's own PNGs or clouds, whichever the model takes (unity/.../
StreamingAssets/Scenes/<scene>/), all at once (--every 0, as «anche senza guardarli») or one every S seconds (an object
entering the view every S seconds), keeping at most /health max_batch requests open, as the app does. Per object: the
time from its request to its mesh (the headset's "visible to mesh" without the network), tokens, passes, triangles,
F-score; and when the whole scene is ready. --stream asks for the tokens while they are generated (stream=1, as the app
does since 12 December) and adds the time to the first whole triangle, what the headset can show first. Output:
benchmarks/results/passaggi_scena_<label>_<timestamp>/ with results.json, summary.md, server.csv, server.log and meshes/
(git-ignored). --compare writes confronto.md into the second folder.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import random
import shlex
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "benchmarks" / "results"
SKETCHES = ROOT / "unity" / "OnDemandMeshVR" / "Assets" / "StreamingAssets" / "Scenes"  # and the clouds


def get(url: str, timeout: float = 10) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def start_server(server_args: list[str], port: int, scene: str, out: Path, meshes: bool = True) -> subprocess.Popen:
    """meshes: also saves every mesh sent, in out/meshes."""
    cmd = [sys.executable, "-m", "edge.server", *server_args, "--port", str(port), "--scene", scene,
           "--log-csv", str(out / "server.csv"), *(["--save-meshes", str(out / "meshes")] if meshes else [])]
    log = open(out / "server.log", "w", encoding="utf-8")
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    t0 = time.time()
    while time.time() - t0 < 900:
        if proc.poll() is not None:
            raise SystemExit(f"the server stopped at start-up, see {out / 'server.log'}")
        try:
            get(f"http://127.0.0.1:{port}/health", 3)
            return proc
        except (urllib.error.URLError, OSError):
            time.sleep(2)
    proc.kill()
    raise SystemExit("the server did not answer within 15 minutes")


def wait_sketches(base: str, timeout_s: float = 600) -> float:
    """Until the scene's objects are encoded (the server does it in the background at start; not with
    --encode-on-request). Seconds waited."""
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        health = json.loads(get(f"{base}/health"))
        if not health.get("preparing"):
            return time.time() - t0
        time.sleep(1)
    return time.time() - t0


def scene_requests(folder: Path, kind: str, objects=None) -> dict[str, bytes]:
    """What the app sends for each object of the scene: its sketch's PNG or, to a model that takes points, its cloud (N x 3
    float32)."""
    if kind == "points":
        bodies = {p.stem: np.loadtxt(p, dtype="<f4", usecols=(0, 1, 2)).tobytes() for p in sorted(folder.glob("*.xyz"))}
    else:
        bodies = {p.name[: -len("_sketch.png")]: p.read_bytes() for p in sorted(folder.glob("*_sketch.png"))}
    return {k: v for k, v in bodies.items() if not objects or k in objects}


def read_whole(response) -> dict:
    """The .glb answer and the numbers in its headers."""
    h, glb = response.headers, response.read()
    return {"status": "ok", "triangles": int(h["X-Triangles"]), "server_s": float(h["X-Server-Ms"]) / 1e3,
            "fscore": float(h["X-FScore"]) if h["X-FScore"] else None,
            "batch_max": int(h["X-Batch-Max"]) if h["X-Batch-Max"] else 1, "truncated": h["X-Truncated"] == "1",
            "mesh_sha256": hashlib.sha256(glb).hexdigest()}


def read_stream(response, t_sent: float) -> dict:
    """A streamed reconstruction (NDJSON lines, edge/server.py) read to its end: the done line's numbers and
    first_after_sent_s, when the tokens received made a whole triangle."""
    from mesh_wrappers.ondevice import StripDecoder

    decoder, first = StripDecoder(), None
    for raw in response:
        line = json.loads(raw)
        if "t" in line:
            if any([decoder.add(t) for t in line["t"]]) and first is None:
                first = time.perf_counter() - t_sent
        elif "error" in line:
            return {"status": f"errore {line['status']}", "detail": line["error"][:200], "first_after_sent_s": first}
        elif "done" in line:
            d = line["done"]
            return {"status": "ok", "triangles": d["triangles"], "server_s": d["server_ms"] / 1e3,
                    "fscore": d.get("fscore"), "batch_max": d["batch_max"], "truncated": d["truncated"],
                    "first_after_sent_s": first}
    return {"status": "interrotto", "first_after_sent_s": first}


def run(args) -> Path:
    if args.stream and str(ROOT / "models") not in sys.path:
        sys.path.insert(0, str(ROOT / "models"))
        import mesh_wrappers.ondevice  # noqa: F401  before the clock starts
    out = args.out or RESULTS / f"passaggi_scena_{args.label}_{dt.datetime.now():%Y%m%d_%H%M%S}"
    out.mkdir(parents=True, exist_ok=True)
    base = args.url.rstrip("/") if args.url else f"http://127.0.0.1:{args.port}"
    proc = None if args.url else start_server(shlex.split(args.server_args), args.port, args.scene, out)
    rows: dict[str, dict] = {}
    try:
        settle_s = wait_sketches(base)
        health = json.loads(get(f"{base}/health"))
        kind = "points" if health.get("input") == "points" else "sketch"
        bodies = scene_requests(SKETCHES / args.scene, kind, args.objects)
        order = sorted(bodies)
        random.Random(args.seed).shuffle(order)  # the order objects enter the view (same as the simulation in exp6)
        since = float(health.get("server_time") or 0)
        slots = threading.Semaphore(max(1, int(health.get("max_batch", 1))))  # the app keeps max_batch open
        room = uuid.uuid4().hex[:8]  # the server gives an object asked for again the mesh it has (edge/sharing.py)
        t_start = time.perf_counter()

        def send(oid: str, at: float) -> None:
            time.sleep(max(0.0, t_start + at - time.perf_counter()))
            row = rows[oid] = {"object": oid, "request_s": round(time.perf_counter() - t_start, 3)}
            with slots:
                t_sent = time.perf_counter()
                url = (f"{base}/reconstruct?format={'xyz' if kind == 'points' else 'sketch'}&object_id={oid}"
                       f"&room={room}" + ("&stream=1" if args.stream else ""))
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, data=bodies[oid], method="POST"),
                                                timeout=3600) as r:
                        row.update(read_stream(r, t_sent) if args.stream else read_whole(r))
                except urllib.error.HTTPError as err:
                    row.update(status=f"errore {err.code}", detail=err.read().decode("utf-8", "replace")[:200])
            done = time.perf_counter()
            row.update(done_s=round(done - t_start, 3), latency_s=round(done - t_start - row["request_s"], 3),
                       sent_after_s=round(t_sent - t_start - row["request_s"], 3))
            if row.get("first_after_sent_s") is not None:  # from the request, as latency_s
                row["first_s"] = round(row["sent_after_s"] + row["first_after_sent_s"], 3)

        threads = [threading.Thread(target=send, args=(o, i * args.every)) for i, o in enumerate(order)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        log = {r["object_id"]: r for r in csv.DictReader(io.StringIO(get(f"{base}/requests?since={since}").decode("utf-8")))}
        for row in rows.values():  # each object is asked for once
            entry = log.get(row["object"], {})
            saved = out / "meshes" / (entry.get("mesh_file") or "-")
            if "mesh_sha256" not in row and saved.exists():  # streamed: the .glb the server saved, not sent
                row["mesh_sha256"] = hashlib.sha256(saved.read_bytes()).hexdigest()
            for key in ("tokens", "decode_steps", "encoder_ms", "prefill_ms", "decode_ms", "queue_ms", "batch_mean"):
                row[key] = float(entry[key]) if entry.get(key) else None
    finally:
        if proc is not None:
            proc.terminate()
            proc.wait(60)
    ok = [r for r in rows.values() if r["status"] == "ok"]
    meta = {"server_args": args.server_args if proc is not None else base, "scene": args.scene, "every_s": args.every, "label": args.label,
            "order": order, "settle_s": round(settle_s, 1), "health": health,
            "scene_ready_s": max((r["done_s"] for r in ok), default=None),
            "median_latency_s": statistics.median(r["latency_s"] for r in ok) if ok else None,
            "stream": args.stream}
    firsts = [r["first_s"] for r in rows.values() if r.get("first_s") is not None]
    if firsts:
        meta.update(median_first_s=round(statistics.median(firsts), 3), max_first_s=max(firsts))
    result = {"meta": meta, "rows": [rows[o] for o in order]}
    (out / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    write_summary(out, result)
    print(f"scene ready after {meta['scene_ready_s']} s, median {meta['median_latency_s']} s -> {out}")
    return out


def _f(v, spec=".1f"):
    return "–" if v is None else format(v, spec).replace(".", ",")


def write_summary(out: Path, result: dict) -> None:
    m, h = result["meta"], result["meta"]["health"]
    when = "tutti insieme" if not m["every_s"] else f"uno ogni {_f(m['every_s'], 'g')} s"
    engine = f", motore {h['engine']} ({h.get('rows') or h.get('max_batch')} insieme)" if h.get("engine") else ""
    lines = [f"# {h.get('model_display', h.get('model'))} sull'Edge: scena {m['scene']}, {when}", "",
             f"Server: `{m['server_args']}` su {h.get('device_name')}, {h.get('precision')}{engine}. Al più "
             f"{h.get('max_batch', 1)} richieste aperte, come l'app. Scena pronta dopo **{_f(m['scene_ready_s'])} s**, "
             f"attesa mediana per oggetto **{_f(m['median_latency_s'])} s**"
             + (f", primo pezzo dopo **{_f(m['median_first_s'], '.2f')} s** (mediana, al più "
                f"{_f(m['max_first_s'], '.2f')} s)" if m.get("median_first_s") is not None else "") + ".", "",
             "| Oggetto | Richiesto [s] | " + ("Primo pezzo dopo [s] | " if m.get("stream") else "") +
             "Pronto [s] | Attesa [s] | Server [s] | Token | Passaggi | Insieme | Triangoli | F-score |",
             "|---|---|---|---|---|---|---|---|---|---|" + ("---|" if m.get("stream") else "")]
    for r in result["rows"]:
        piece = f"{_f(r.get('first_s'), '.2f')} | " if m.get("stream") else ""
        lines.append(f"| {r['object']} | {_f(r['request_s'])} | {piece}{_f(r.get('done_s'))} | {_f(r.get('latency_s'))} | "
                     f"{_f(r.get('server_s'))} | {_f(r.get('tokens'), '.0f')} | {_f(r.get('decode_steps'), '.0f')} | "
                     f"{r.get('batch_max', '–')} | {r.get('triangles', '–')} | {_f(r.get('fscore'), '.2f')} |")
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def compare(first: Path, second: Path) -> Path:
    a, b = (json.loads((d / "results.json").read_text(encoding="utf-8")) for d in (first, second))
    ra, rb = ({r["object"]: r for r in x["rows"]} for x in (a, b))
    lines = [f"# Confronto: {first.name} contro {second.name}", "",
             f"Scena pronta: {_f(a['meta']['scene_ready_s'])} s contro {_f(b['meta']['scene_ready_s'])} s; attesa "
             f"mediana {_f(a['meta']['median_latency_s'])} s contro {_f(b['meta']['median_latency_s'])} s"
             + (f"; primo pezzo mediano {_f(a['meta'].get('median_first_s', a['meta']['median_latency_s']), '.2f')} s "
                f"contro {_f(b['meta']['median_first_s'], '.2f')} s (senza streaming il primo pezzo è la mesh intera)"
                if b["meta"].get("median_first_s") is not None else "") + ".", "",
             "| Oggetto | Attesa prima [s] | Attesa dopo [s] | Volte più veloce | Stessa mesh | Triangoli | F-score |",
             "|---|---|---|---|---|---|---|"]
    for o in a["meta"]["order"]:
        x, y = ra.get(o, {}), rb.get(o, {})
        ratio = x["latency_s"] / y["latency_s"] if x.get("latency_s") and y.get("latency_s") else None
        same = "sì" if x.get("mesh_sha256") and x.get("mesh_sha256") == y.get("mesh_sha256") else "no"
        lines.append(f"| {o} | {_f(x.get('latency_s'))} | {_f(y.get('latency_s'))} | {_f(ratio)} | {same} | "
                     f"{x.get('triangles', '–')} / {y.get('triangles', '–')} | {_f(x.get('fscore'), '.2f')} / "
                     f"{_f(y.get('fscore'), '.2f')} |")
    path = second / "confronto.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"-> {path}")
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--server-args", default="--backend model --model meshinpainting --batch 8")
    ap.add_argument("--url", default=None, help="a server already running, instead of starting one with --server-args")
    ap.add_argument("--scene", default="demo_room")
    ap.add_argument("--objects", nargs="*", default=None)
    ap.add_argument("--every", type=float, default=0.0, help="seconds between two objects entering the view (0: all)")
    ap.add_argument("--seed", type=int, default=0, help="order in which the objects enter the view")
    ap.add_argument("--stream", action="store_true", help="the meshes piece by piece, as the app asks for them")
    ap.add_argument("--label", default="misura")
    ap.add_argument("--port", type=int, default=8012)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--compare", type=Path, nargs=2, default=None, metavar=("PRIMA", "DOPO"))
    args = ap.parse_args(argv)
    if args.compare:
        compare(*args.compare)
    else:
        run(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
