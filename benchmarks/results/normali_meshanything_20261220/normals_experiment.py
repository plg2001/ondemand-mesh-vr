"""MeshAnything V2 through the server's own ModelBackend (GT 1030, fp16) on the very points the headset sends, changing
only the normals. Stops by itself as soon as a headset session or an Edge server starts on this PC."""
import json, sys, threading, time
from pathlib import Path
import numpy as np, psutil
ROOT = Path.cwd(); sys.path[:0] = [str(ROOT / "models"), str(ROOT)]
OUT = Path(sys.argv[1]); BUDGET = float(sys.argv[2])
busy = threading.Event()
def watch():
    while not busy.is_set():
        for p in psutil.process_iter(["cmdline", "name"]):
            c = " ".join(p.info["cmdline"] or [])
            if (p.info["name"] or "").lower().startswith("python") and any(k in c for k in ("quest.py session", "quest.py\" session", "edge.remote", "edge.server", "edge\\server.py")):
                print("a session or a server started on this PC: stopping", flush=True); busy.set(); return
            if (p.info["name"] or "").lower() == "unity.exe":
                print("Unity started: stopping", flush=True); busy.set(); return
        time.sleep(3)
threading.Thread(target=watch, daemon=True).start()
from edge.reconstruction import ModelBackend
from mesh_wrappers.mesh_io import quality_metrics
from mesh_wrappers.pointcloud import estimate_normals
Z = np.load(sys.argv[3])
SC = ROOT / "data/scenes/demo_room"
def ref(o): return np.load(SC / f"{o}_ref.npy")
def cloud(o, what):
    xyz, true, est = Z[f"{o}/xyz"], Z[f"{o}/true"], Z[f"{o}/est"]
    if what == "true2048": return xyz, true
    if what == "side2048": return xyz, est * np.where((est * true).sum(1, keepdims=True) < 0, -1, 1).astype(np.float32)
    if what == "est8192":
        r = ref(o); p = r[np.random.default_rng(0).choice(len(r), 8192, replace=False), :3].astype(np.float32)
        return p, estimate_normals(p)
    raise ValueError(what)
jobs = [("bookcase_01", w) for w in ("true2048", "side2048", "est8192")] + [(o, "true2048") for o in
        "monitor_01 lamp_01 box_01 laptop_01 table_01 roundtable_01 microwave_01 bench_01 trashcan_01 chair_01 cylinder_01".split()]
t0 = time.time()
b = ModelBackend("meshanything", device="cuda", time_budget_s=BUDGET, keep=False)
print(f"loaded in {time.time() - t0:.0f} s, {b.precision}", flush=True)
with open(OUT / "results.jsonl", "a", encoding="utf-8") as f:
    for o, what in jobs:
        if busy.is_set(): break
        xyz, nrm = cloud(o, what); n = [0]
        def on_tokens(ids): n[0] += len(ids); return not busy.is_set()
        t0 = time.time(); row = {"object": o, "normals": what}
        try:
            r = b.reconstruct(xyz, nrm, 0, on_tokens=on_tokens)
            q = quality_metrics(r.mesh, ref(o)[:, :3])
            row.update(status="ok", triangles=len(r.mesh.faces), steps=r.info["decode_steps"], truncated=r.info["truncated"], **{k: (round(float(v), 4) if isinstance(v, (int, float, np.floating)) else v) for k, v in q.items()})
            r.mesh.export(OUT / f"{what}_{o}.glb")
        except Exception as e:
            row.update(status=f"{type(e).__name__}: {e}"[:160])
        row.update(tokens=n[0], seconds=round(time.time() - t0, 1))
        print(json.dumps(row), flush=True); f.write(json.dumps(row) + "\n"); f.flush()
print("end", flush=True)
