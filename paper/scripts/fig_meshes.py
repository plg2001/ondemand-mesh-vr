"""The paper's mesh images, as PNG tiles with a transparent background (main.tex puts them together).

    .venv\Scripts\python.exe paper\scripts\fig_meshes.py            # CPU only, about 6 minutes

figures/mesh_<object>.png       the generated mesh, whole
figures/ref_<object>.png        the object its sketch was drawn from
figures/sketch_<object>.png     the sketch the model receives (the app's own file)
figures/grow_<object>_<pct>.png the same mesh after 25, 50, 75 and 100 % of its tokens

The tokens are MeshInPainting's (spec_long, fp32, greedy) for the 12 objects of demo_room, the ones every processor of the
paper gives: benchmarks/results/analisi_passaggi_20261211/exp3/generations.json."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render import BLUE, GREY, ROOT, clay  # noqa: E402

from generate_pointclouds import canonicalise, load_source  # noqa: E402
from mesh_wrappers.ondevice import StripDecoder  # noqa: E402

FIG = ROOT / "paper" / "figures"
SKETCHES = ROOT / "unity" / "OnDemandMeshVR" / "Assets" / "StreamingAssets" / "Scenes" / "demo_room"
TOKENS = ROOT / "benchmarks" / "results" / "analisi_passaggi_20261211" / "exp3" / "generations.json"
GROWING = ["chair_01", "bench_01", "table_01", "monitor_01"]


def triangles(tokens) -> np.ndarray:
    d = StripDecoder()
    for t in tokens:
        d.add(t)
    return np.array(d.triangles).reshape(-1, 3, 3)


def main(objects) -> None:
    gens = json.loads(TOKENS.read_text())
    scene = yaml.safe_load((ROOT / "data/scenes/demo_room.yaml").read_text("utf-8"))
    shapes = {o["id"]: o["shape"] for o in scene["objects"]}
    for o in objects or list(shapes):
        t0 = time.time()
        ref = canonicalise(load_source(shapes[o]))[0]
        clay(np.asarray(ref.vertices)[np.asarray(ref.faces)], color=GREY).save(FIG / f"ref_{o}.png")
        whole = triangles(gens[o]["tokens"])
        lo, hi = whole.reshape(-1, 3).min(0), whole.reshape(-1, 3).max(0)
        centre, longest = (lo + hi) / 2, float((hi - lo).max())  # as the server's "canonical"
        full = (whole - centre) / longest
        size = float(np.linalg.norm(full.reshape(-1, 3), axis=1).max())
        clay(full, color=BLUE).save(FIG / f"mesh_{o}.png")
        Image.open(SKETCHES / f"{o}_sketch.png").convert("L").save(FIG / f"sketch_{o}.png")
        if o in GROWING:
            for pct in (25, 50, 75, 100):
                part = (triangles(gens[o]["tokens"][: round(len(gens[o]["tokens"]) * pct / 100)]) - centre) / longest
                clay(part, color=BLUE, radius=size, floor=full[..., 1].min()).save(FIG / f"grow_{o}_{pct}.png")
        print(f"{o}: {len(whole)} triangles, {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
