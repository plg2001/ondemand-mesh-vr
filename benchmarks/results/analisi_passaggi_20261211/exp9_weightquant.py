"""Experiment 9: what the headset would lose with compressed decoder weights. The decoder's and the speculator's matrices
quantized and dequantized (simulated storage) as a phone runtime would keep them: int8 per output channel, or 4 bits in
blocks of 32 along the input (llama.cpp's Q4_0 scheme: one scale per block, values -8..7). Embeddings, lm_head, norms
and biases stay as they are. Greedy generation of the 12 demo_room objects: same tokens as fp32? F-score (best yaw,
like the server's sketch meshes) of fp32 and of each variant."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np  # noqa: E402
import torch  # noqa: E402

from fastdec import FastMIP, Graphed, generate, load_conds  # noqa: E402
from mesh_wrappers import ondevice as od  # noqa: E402
from mesh_wrappers.mesh_io import quality_best_yaw, triangles_to_mesh  # noqa: E402

SCENE = HERE.parents[2] / "data" / "scenes" / "demo_room"
gens = json.loads((HERE / "exp3" / "generations.json").read_text())
conds = load_conds()


def q_int8(w):  # w (in, out): one scale per output column
    s = w.abs().amax(0, keepdim=True).clamp_min(1e-12) / 127
    return torch.round(w / s).clamp(-127, 127) * s


def q_q4(w, block=32):  # blocks of 32 along the input dimension, symmetric 4 bits
    i, o = w.shape
    b = w.reshape(i // block, block, o)
    s = b.abs().amax(1, keepdim=True).clamp_min(1e-12) / 8
    return (torch.round(b / s).clamp(-8, 7) * s).reshape(i, o)


def quantize(m, fn):
    for lay in m.layers:
        for k in ("qkv", "o", "gu", "down"):
            lay[k] = fn(lay[k].float()).to(lay[k].dtype)
    for i in range(2):
        for k in (f"proj.{i}.weight", f"head.{i}.weight"):
            m.spec[k] = fn(m.spec[k].float()).to(m.spec[k].dtype)


def f_score(tokens, oid):
    toks = od.mesh_tokens([od.BOS] + list(tokens), len(tokens) + 2)
    tri, _ = od.detokenize(toks)
    mesh = triangles_to_mesh(tri)
    if len(mesh.faces) == 0:
        return 0.0
    ref = np.load(SCENE / f"{oid}_ref.npy")[:, :3]
    return float(quality_best_yaw(mesh, ref)[1]["fscore@0.01"])


rows = {o: {"fp32_tokens": len(gens[o]["tokens"]), "fp32_f": round(f_score(gens[o]["tokens"], o), 3)} for o in sorted(conds)}
for name, fn in (("int8", q_int8), ("q4", q_q4)):
    m = FastMIP(dtype=torch.float32, capacity=2048)
    quantize(m, fn)
    fns = {}
    for T in (1, 3, 4):
        f, inp = m.make_step(T)
        g = Graphed(f)
        fns[T] = (lambda g=g: g(), inp)
    same = 0
    for o in sorted(conds):
        r = generate(m, conds[o], fns, max_new=1800, keep_times=False)
        ok = r["tokens"] == gens[o]["tokens"]
        same += ok
        rows[o][f"{name}_same"] = ok
        rows[o][f"{name}_tokens"] = len(r["tokens"])
        rows[o][f"{name}_f"] = rows[o]["fp32_f"] if ok else round(f_score(r["tokens"], o), 3)
        print(name, o, rows[o], flush=True)
    print(f"{name}: {same}/{len(conds)} objects with the same tokens; mean F fp32 "
          f"{np.mean([r['fp32_f'] for r in rows.values()]):.3f}, {name} {np.mean([r[f'{name}_f'] for r in rows.values()]):.3f}",
          flush=True)
    del m, fns
    torch.cuda.empty_cache()
(HERE / "exp9.json").write_text(json.dumps(rows, indent=1))
