"""Experiment 5: does a CPU decoder pass get cheaper per object with a batch (proxy for the headset's CPU)?
PyTorch eager on this PC's i5-9400 (fp32), one pass of 3 new tokens per row, cache 600 positions."""
import json
import sys
from pathlib import Path
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import torch  # noqa: E402

from fastdec import FastMIP, load_conds  # noqa: E402

torch.set_num_threads(6)
conds = load_conds()
out = []
for B in (1, 2, 4, 8):
    m = FastMIP(device="cpu", dtype=torch.float32, capacity=1024, batch=B, fuse=True)
    for r in range(B):
        m.prefill(conds["chair_01"], row=r)
    fn, inp = m.make_step(3)
    inp["ids"].fill_(60)
    inp["faces"].copy_(torch.tensor([4, 5, 6]).expand(B, 3))
    inp["pos"].copy_(torch.arange(600, 603).expand(B, 3))
    with torch.no_grad():
        for _ in range(3):
            fn()
        t0 = time.perf_counter()
        n = 15
        for _ in range(n):
            fn()
        ms = (time.perf_counter() - t0) / n * 1000
    out.append({"batch": B, "pass_ms": round(ms, 1), "per_object_ms": round(ms / B, 1)})
    print(out[-1], flush=True)
    del m
json.dump(out, open(str(Path(__file__).resolve().parent) + r"\exp5.json", "w"))
