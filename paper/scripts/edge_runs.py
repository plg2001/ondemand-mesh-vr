"""The Edge measurements of the paper: the 12 objects of demo_room through the server, as the app asks for them.

    .venv\Scripts\python.exe paper\scripts\edge_runs.py            # every configuration below (about 50 min on a GT 1030)
    .venv\Scripts\python.exe paper\scripts\edge_runs.py rows8 rows1 # only some

Same client as benchmarks/passes_scene.py (the app's own PNGs, at most /health max_batch requests open), with three arrival
patterns: ``all`` (every object asked for at once), ``every2`` (one every 2 s) and ``tour`` (the instants at which the 12
objects entered the view in the Quest 2 session of 13 December, so both servers see the same user). Each configuration
starts its own server and repeats every pattern. Nothing else may use the GPU: a guard kills the run as soon as Unity, a
headset session or another Edge server shows up, and the results measured so far stay.

Output: benchmarks/results/paper_edge_20261214/<configuration>.json, one entry per run, with every object's times.
Another PC / GPU: ``--out benchmarks/results/paper_edge_rtx3090`` (a new folder; the one of 14 December is refused) also
writes system.json there (GPU, driver, torch, precision); a configuration already measured in that folder is not repeated,
so an interrupted run goes on where it stopped. The meshes of every run are in <out>/_<configuration>/meshes."""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import os
import random
import statistics
import sys
import threading
import time
import urllib.request
import uuid
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "models")]
import mesh_wrappers.ondevice  # noqa: E402,F401  before any clock starts
from benchmarks.passes_scene import SKETCHES, get, read_stream, read_whole, start_server, wait_sketches  # noqa: E402
from benchmarks.quest_report import clocks_of, _read_csv, _session_offset  # noqa: E402

OUT = ROOT / "benchmarks" / "results" / "paper_edge_20261214"
TOUR = ROOT / "benchmarks" / "results" / "quest" / "20261213_153943_wifi"
ENGINE = "--backend model --model meshinpainting --batch {}"
CONFIGS = {  # name: (server arguments, streamed, {pattern: repetitions})
    "rows12": (ENGINE.format(12), True, {"all": 5, "every2": 5, "tour": 5}),  # RTX 3090: 24 GB hold 12 rows
    "rows8": (ENGINE.format(8), True, {"all": 5, "every2": 5, "tour": 5}),
    "rows4": (ENGINE.format(4), True, {"all": 2, "every2": 2, "tour": 2}),
    "rows2": (ENGINE.format(2), True, {"all": 2, "every2": 2, "tour": 2}),
    "rows1": (ENGINE.format(1), True, {"all": 2, "every2": 2, "tour": 2}),
    # since 19 December the server encodes the scene at start: here the encoder is part of the request, as it was then
    "before": ("--backend model --model meshinpainting --time-budget-s 300 --encode-on-request", False, {"all": 2, "every2": 2, "tour": 2}),
}
PORT = 8013


def others() -> list[str]:
    """What would share the GPU with the measurement: Unity, a headset session, an Edge server that is not ours."""
    mine, found = os.getpid(), []
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            name, line = p.info["name"] or "", " ".join(p.info["cmdline"] or [])
            if "quest.py session device" in line.replace("\\", "/"):  # the headset works by itself: the PC only reads its log
                continue
            if name == "Unity.exe" or name.startswith("python") and "--help" not in line and (
                    "quest.py session" in line or "edge.server" in line and f"--port {PORT}" not in line):
                if p.info["pid"] != mine:
                    found.append(f"{p.info['name']} {line[:120]}")
        except (psutil.Error, OSError):
            pass
    return found


def tests_running() -> bool:
    """The project's tests take the CPU for a while: the run they touch is thrown away and repeated, the server stays."""
    for p in psutil.process_iter(["name", "cmdline"]):
        if (p.info["name"] or "").startswith("python") and "pytest" in " ".join(p.info["cmdline"] or []):
            return True
    return False


def stop(proc) -> None:
    """The server and its children: the .venv's python.exe is a launcher, the interpreter is its child."""
    if proc is None:
        return
    try:
        family = [psutil.Process(proc.pid), *psutil.Process(proc.pid).children(recursive=True)]
    except psutil.Error:
        return
    for p in family:
        try:
            p.kill()
        except psutil.Error:
            pass
    psutil.wait_procs(family, timeout=30)


class Guard:
    """Stops our server as soon as something else needs the machine; ``seen`` says what it was."""

    def __init__(self):
        self.proc, self.seen, self.tests_at = None, [], 0.0
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            if tests_running():
                self.tests_at = time.time()
            found = others()
            if found and self.proc and not self.seen:
                self.seen = found
                print(f"PAUSE: {found[0]}", flush=True)
                stop(self.proc)
            time.sleep(1.5)

    def wait(self, quiet_s: float = 45) -> None:
        """Until nothing else has run for quiet_s seconds."""
        free = time.time()
        while time.time() - free < quiet_s:
            if others():
                free = time.time()
            time.sleep(3)
        self.seen = []


def tour() -> dict[str, float]:
    """Seconds from the first object to each object's entering the view, in the headset session of 13 December."""
    session = json.loads((TOUR / "session.json").read_text("utf-8"))
    clocks, offset = clocks_of(session), _session_offset(session)
    at = {}
    for r in _read_csv(TOUR / "ondemand_events.csv"):
        t = clocks.app(r["timestamp"]) - offset
        if session["started_pc"] - 2 <= t <= session["ended_pc"] + 30 and r["source"] == "edge":
            at[r["object"]] = t - float(r["visible_to_mesh_ms"]) / 1000
    first = min(at.values())
    return {o: round(t - first, 3) for o, t in sorted(at.items(), key=lambda x: x[1])}


def schedule(pattern: str, pngs: dict) -> dict[str, float]:
    if pattern == "tour":
        return tour()
    order = sorted(pngs)
    random.Random(0).shuffle(order)  # benchmarks/passes_scene.py's order
    return {o: (0.0 if pattern == "all" else 2.0 * i) for i, o in enumerate(order)}


def one_run(base: str, pngs: dict, at: dict, stream: bool, places: int) -> dict:
    slots, rows = threading.Semaphore(places), {}
    room = uuid.uuid4().hex  # every run has its own meshes: the server now gives those it has already (edge/sharing.py)
    since = json.loads(get(f"{base}/health"))["server_time"]
    start = time.perf_counter()

    def send(oid: str) -> None:
        time.sleep(max(0.0, start + at[oid] - time.perf_counter()))
        asked = time.perf_counter() - start
        row = rows[oid] = {"object": oid, "request_s": asked}
        with slots:
            sent = time.perf_counter()
            url = f"{base}/reconstruct?format=sketch&object_id={oid}&room={room}" + ("&stream=1" if stream else "")
            with urllib.request.urlopen(urllib.request.Request(url, data=pngs[oid], method="POST"), timeout=3600) as r:
                row.update(read_stream(r, sent) if stream else read_whole(r))
        row["wait_s"] = time.perf_counter() - start - asked
        row["first_s"] = (sent - start - asked + row["first_after_sent_s"]) if row.get("first_after_sent_s") is not None \
            else row["wait_s"]

    threads = [threading.Thread(target=send, args=(o,)) for o in at]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    log = {r["object_id"]: r for r in csv.DictReader(io.StringIO(get(f"{base}/requests?since={since}").decode("utf-8")))}
    for o, row in rows.items():
        for k in ("tokens", "decode_steps", "encoder_ms", "prefill_ms", "decode_ms", "queue_ms", "quality_ms", "batch_mean"):
            row[k] = float(log[o][k]) if log.get(o, {}).get(k) else None
    waits, firsts = [r["wait_s"] for r in rows.values()], [r["first_s"] for r in rows.values()]
    return {"ok": all(r["status"] == "ok" for r in rows.values()), "room_s": max(r["request_s"] + r["wait_s"] for r in rows.values()),
            "median_wait_s": statistics.median(waits), "max_wait_s": max(waits), "median_first_s": statistics.median(firsts),
            "max_first_s": max(firsts), "rows": [rows[o] for o in at]}


def measure(name: str, guard: Guard, pngs: dict) -> bool:
    """What is left to measure of one configuration. False if it was interrupted: what was measured stays."""
    args, stream, patterns = CONFIGS[name]
    work, file = OUT / f"_{name}", OUT / f"{name}.json"
    work.mkdir(exist_ok=True)
    done = json.loads(file.read_text("utf-8"))["runs"] if file.exists() else []
    left = {p: n - sum(r["pattern"] == p for r in done) for p, n in patterns.items()}
    if not any(n > 0 for n in left.values()):
        print(f"== {name}: measured", flush=True)
        return True
    print(f"== {name}: {args}", flush=True)
    base = f"http://127.0.0.1:{PORT}"
    proc = None
    try:
        proc = start_server(args.split(), PORT, "demo_room", work)
        guard.proc = proc
        settle = wait_sketches(base)
        health = json.loads(get(f"{base}/health"))
        out = {"config": name, "server_args": args, "stream": stream, "date": dt.datetime.now().isoformat(timespec="seconds"),
               "health": health, "runs": done}
        places = max(1, int(health.get("max_batch", 1)))
        print(f"   ready ({settle:.0f} s for the sketches), {places} places, {health.get('precision')}", flush=True)
        for pattern, times in left.items():
            at = schedule(pattern, pngs)
            n = 0
            while n < times:
                time.sleep(4)
                while time.time() - guard.tests_at < 6:
                    time.sleep(1)
                began = time.time()
                r = one_run(base, pngs, at, stream, places)
                if guard.seen:
                    return False
                if guard.tests_at > began:
                    print(f"   {pattern}: thrown away, tests were running", flush=True)
                    continue
                n += 1
                out["runs"].append({"pattern": pattern, **r})
                print(f"   {pattern}: room {r['room_s']:.1f} s, wait {r['median_wait_s']:.1f} (max {r['max_wait_s']:.1f}), "
                      f"first {r['median_first_s']:.3f} (max {r['max_first_s']:.2f}) ok={r['ok']}", flush=True)
                file.write_text(json.dumps(out, indent=1), encoding="utf-8")
        return True
    except (Exception, SystemExit) as e:  # the guard took the server away, or it failed by itself
        if not guard.seen:
            raise
        print(f"   interrupted ({type(e).__name__})", flush=True)
        return False
    finally:
        stop(proc)
        guard.proc = None


def main(names) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    threading.excepthook = lambda a: None  # the requests cut by a pause: one_run's result is thrown away
    pngs = {p.name[: -len("_sketch.png")]: p.read_bytes() for p in sorted((SKETCHES / "demo_room").glob("*_sketch.png"))}
    guard = Guard()
    for name in names or list(CONFIGS):
        guard.wait(5)
        while not measure(name, guard, pngs):
            guard.wait()
    print("done", flush=True)


if __name__ == "__main__":
    argv = sys.argv[1:]
    if "--out" in argv:
        i = argv.index("--out")
        OUT = Path(argv[i + 1]).resolve()
        del argv[i:i + 2]
        if OUT.name == "paper_edge_20261214":
            raise SystemExit("that folder holds the published measurements: use another one")
        import subprocess
        subprocess.run([sys.executable, str(ROOT / "paper" / "scripts" / "system_info.py"), str(OUT)], check=False)
    unknown = [n for n in argv if n not in CONFIGS]
    if unknown:
        raise SystemExit(f"unknown configuration(s) {unknown}; available: {' '.join(CONFIGS)}")
    main(argv)
