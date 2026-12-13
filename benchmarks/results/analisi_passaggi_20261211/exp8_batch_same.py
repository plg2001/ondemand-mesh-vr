"""Experiment 8: does a pass with several rows change the numbers? B rows generate the same object in lockstep (same
new tokens at every pass, so one static CUDA graph per T fits); every row's tokens are compared with the B = 1 tokens
of exp3 (fp32). Different batch sizes run different GPU kernels: a near-tie could flip a greedy choice."""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import torch  # noqa: E402

from fastdec import FastMIP, Graphed, load_conds  # noqa: E402
from mesh_wrappers import ondevice as od  # noqa: E402
from mesh_wrappers.ondevice_meshinpainting import FaceIds16  # noqa: E402

B = int(sys.argv[1]) if len(sys.argv) > 1 else 6
objs = sys.argv[2:] or ["chair_01", "bookcase_01", "laptop_01", "monitor_01"]
gens = json.loads((HERE / "exp3" / "generations.json").read_text())
conds = load_conds()
m = FastMIP(dtype=torch.float32, capacity=1536, batch=B)
graphs = {}
for T in (1, 3, 4):
    fn, inp = m.make_step(T)
    graphs[T] = (Graphed(fn), inp)


@torch.no_grad()
def lockstep(cond, max_new=1300):
    logits = state = n = None
    for r in range(B):
        logits, state, n = m.prefill(cond, row=r)
    x = int(logits.argmax())
    new = [x] if x in od.SPECIAL else [x, *map(int, m.speculate(state[None], torch.tensor([x], device=m.dev)))]
    rows = [list(new) for _ in range(B)]
    faces, bos_pending, steps = FaceIds16(), True, 0
    while rows[0][-1] != od.EOS and len(rows[0]) < max_new:
        f = [faces.next(t) for t in new]
        first = n + len(rows[0]) - len(new)
        if bos_pending:
            ids, fs, start, bos_pending = [od.BOS] + new, [od.BOS] + f, first, False
        else:
            ids, fs, start = new, f, first + 1
        g, inp = graphs[len(ids)]
        inp["ids"].copy_(torch.tensor(ids).expand(B, -1))
        inp["faces"].copy_(torch.tensor(fs).expand(B, -1))
        inp["pos"].copy_(torch.arange(start, start + len(ids)).expand(B, -1))
        _, xyz = g()
        xyz = xyz.tolist()
        outs = [[r[0]] if r[0] in od.SPECIAL else r for r in xyz]
        for r in range(B):
            rows[r] += outs[r]
        new = outs[0]
        steps += 1
        if any(o != outs[0] for o in outs):  # rows disagree: stop following row 0
            break
    return rows, steps


for o in objs:
    t0 = time.perf_counter()
    rows, steps = lockstep(conds[o])
    base = gens[o]["tokens"]
    same = [r == base for r in rows]
    first = next((i for i, (a, b) in enumerate(zip(rows[0], base)) if a != b), None)
    print(f"{o}: B={B}, {steps} passes in {time.perf_counter() - t0:.1f} s; rows equal to B=1: {sum(same)}/{B}"
          f"{'' if all(same) else f', first difference at {first}'}", flush=True)
