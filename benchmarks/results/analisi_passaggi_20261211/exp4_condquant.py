"""Experiment 4: the split payload. The encoder's output (199 x 768, what the Edge would send to the headset) quantized
to int8 / int4 (per row, symmetric): are the greedy tokens still the same as with the fp16 condition?"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import torch  # noqa: E402

from fastdec import FastMIP, Graphed, generate, load_conds  # noqa: E402

OUT = Path(str(Path(__file__).resolve().parent / "exp3"))
base = json.loads((OUT / "generations.json").read_text())
conds = load_conds()


def quant(c, bits):
    q = 2 ** (bits - 1) - 1
    scale = c.abs().amax(1, keepdim=True) / q
    return (torch.round(c / scale).clamp(-q, q) * scale), scale


m = FastMIP(dtype=torch.float32, capacity=2048)
fns = {}
for T in (1, 3, 4):
    fn, inp = m.make_step(T)
    g = Graphed(fn)
    fns[T] = (lambda g=g: g(), inp)
res = {}
for bits in (8, 6, 4):
    same, rows = 0, []
    for o in sorted(conds):
        cq, _ = quant(conds[o], bits)
        err = float((cq - conds[o]).norm() / conds[o].norm())
        r = generate(m, cq, fns, max_new=1800, keep_times=False)
        ok = r["tokens"] == base[o]["tokens"]
        same += ok
        first = next((i for i, (a, b) in enumerate(zip(r["tokens"], base[o]["tokens"])) if a != b), None)
        rows.append({"object": o, "rel_err": round(err, 4), "same": ok, "tokens": len(r["tokens"]),
                     "base_tokens": len(base[o]["tokens"]), "first_diff": first})
        print(bits, rows[-1], flush=True)
    payload = 199 * 768 * bits / 8 + 199 * 2  # values + one fp16 scale per row
    res[bits] = {"same": same, "of": len(conds), "payload_bytes": int(payload), "rows": rows}
    print(f"int{bits}: {same}/{len(conds)} objects with the same tokens, payload {payload / 1024:.0f} KB", flush=True)
(OUT / "condquant.json").write_text(json.dumps(res, indent=1))
