"""How wrong are the normals the server estimates for what the headset sends? Per object of demo_room, against the true
normals of the very same 2048 points (build_scene samples them and throws them away)."""
import json, sys
from pathlib import Path
import numpy as np, yaml
ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "models"), str(ROOT), str(ROOT / "data" / "inputs")]
from generate_pointclouds import canonicalise, load_source, sample
from mesh_wrappers.pointcloud import estimate_normals
import inspect
SC = ROOT / "data/scenes/demo_room"
man = json.loads((SC / "scene.json").read_text(encoding="utf-8"))
cfg = yaml.safe_load((ROOT / "data/scenes/demo_room.yaml").read_text(encoding="utf-8"))
seed = cfg.get("seed", 0)
out = {}
print(f"{'object':14s} points  same   axis>30deg   wrong side   both right(<30deg)")
for i, (o, c) in enumerate(zip(man["objects"], cfg["objects"])):
    assert o["id"] == c["id"], (o["id"], c["id"])
    xyz = np.loadtxt(SC / o["points"], dtype=np.float32)
    mesh, _ = canonicalise(load_source(o["shape"]))
    pts, nrm = sample(mesh, len(xyz), seed + 7919 * i)
    same = float(np.abs(pts - xyz).max())
    est = estimate_normals(xyz)
    d = (est * nrm).sum(1)
    axis = np.degrees(np.arccos(np.clip(np.abs(d), 0, 1)))
    print(f"{o['id']:14s} {len(xyz):5d}  {same:.0e}  {100*(axis > 30).mean():8.1f} %  {100*(d < 0).mean():9.1f} %  {100*(d > np.cos(np.radians(30))).mean():9.1f} %")
    out[o["id"]] = {"xyz": xyz, "true": nrm.astype(np.float32), "est": est.astype(np.float32)}
np.savez(sys.argv[1], **{f"{k}/{n}": v for k, d in out.items() for n, v in d.items()})
