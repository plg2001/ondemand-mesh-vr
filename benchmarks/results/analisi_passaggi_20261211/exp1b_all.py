"""Experiment 1b: the fast decoder's tokens (exp3/generations.json) against MeshInPaintingReference (CPU, fp32) on
every object of demo_room."""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fastdec import PKG, load_conds  # noqa: E402
from mesh_wrappers.ondevice_meshinpainting import MeshInPaintingReference  # noqa: E402

gens = json.loads((HERE / "exp3" / "generations.json").read_text())
conds = load_conds()
ref = MeshInPaintingReference(PKG, parts=("decoder", "speculator"))
same = 0
for o in sorted(conds):
    t0 = time.perf_counter()
    g = ref.sample_tokens(conds[o], seed=None, max_new_tokens=1800)
    ok = g.tokens == gens[o]["tokens"]
    same += ok
    print(f"{o}: reference {len(g.tokens)} tokens in {time.perf_counter() - t0:.0f} s, fast {len(gens[o]['tokens'])}: "
          f"{'same' if ok else 'DIFFERENT'}", flush=True)
print(f"{same}/{len(conds)} objects with the same tokens")
