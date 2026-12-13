"""Experiment 3: progressive meshes. Greedy MeshInPainting (spec_long) on the 12 demo_room objects with the fast
decoder (same tokens as the reference), every token with its time; then, for growing prefixes, the partial mesh's
precision / recall / F-score against the reference, in the final mesh's canonical frame (final mesh's best yaw)."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import torch  # noqa: E402

from fastdec import FastMIP, Graphed, generate, load_conds  # noqa: E402
from mesh_wrappers import ondevice as od  # noqa: E402
from mesh_wrappers.mesh_io import quality_best_yaw, quality_metrics, rotate_y, triangles_to_mesh  # noqa: E402

OUT = Path(str(Path(__file__).resolve().parent / "exp3"))
OUT.mkdir(exist_ok=True)
SCENE = Path(__file__).resolve().parents[3] / "data" / "scenes" / "demo_room"

conds = load_conds()
objs = sys.argv[1:] or sorted(conds)

gen_file = OUT / "generations.json"
gens = json.loads(gen_file.read_text()) if gen_file.exists() else {}
todo = [o for o in objs if o not in gens]
if todo:
    m = FastMIP(dtype=torch.float32, capacity=2048)
    fns = {}
    for T in (1, 3, 4):
        fn, inp = m.make_step(T)
        g = Graphed(fn)
        fns[T] = (lambda g=g: g(), inp)
    for o in todo:
        r = generate(m, conds[o], fns, max_new=1800)
        gens[o] = {"tokens": r["tokens"], "steps": r["steps"], "seconds": r["seconds"], "prefill_s": r["prefill_s"],
                   "times": r["times"]}
        print(f"{o}: {len(r['tokens'])} tokens, {r['steps']} steps, {r['seconds']:.1f} s", flush=True)
        gen_file.write_text(json.dumps(gens))
    del m
    torch.cuda.empty_cache()


def triangles_of(tokens):
    toks = od.mesh_tokens([od.BOS] + list(tokens), len(tokens) + 2)
    tri, _ = od.detokenize(toks)
    return tri


def partial_triangles(tokens, k):
    """Triangles complete within the first k generated tokens (the detokenizer keeps only complete ones; a dangling
    vertex is cut so the strip state is consistent)."""
    pre = [t for t in tokens[:k] if t not in (od.EOS,)]
    # drop an incomplete vertex at the end (x without y, z)
    toks = od.mesh_tokens([od.BOS] + pre + [od.EOS], len(pre) + 3)
    coords = [t for t in toks if t != -1]
    # count coordinates since the last separator; cut to a multiple of 3
    tail = 0
    for t in reversed(coords):
        if t == od.N_DISCRETE:
            break
        tail += 1
    cut = tail % 3
    if cut:
        coords = coords[:-cut]
    tri, _ = od.detokenize(coords + [-1])
    return tri


rows = []
for o in objs:
    g = gens[o]
    toks, times = g["tokens"], g["times"]
    ref = np.load(SCENE / f"{o}_ref.npy")[:, :3]
    final = triangles_to_mesh(triangles_of(toks))
    if len(final.faces) == 0:
        print(o, "no final mesh")
        continue
    aligned, qf = quality_best_yaw(final, ref)
    yaw = qf["yaw_deg"]
    # the final mesh's canonical transform (computed on the rotated final mesh), applied to every prefix
    rot = rotate_y(np.asarray(final.vertices), yaw)
    lo, hi = rot.min(0), rot.max(0)
    centre, scale = (lo + hi) / 2, max(float((hi - lo).max()), 1e-9)
    tf = lambda v: (rotate_y(v, yaw) - centre) / scale  # noqa: E731
    total_t = times[-1][1]
    curve = []
    for frac in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0):
        k = max(1, int(round(frac * len(toks))))
        tri = partial_triangles(toks, k)
        mesh = triangles_to_mesh(tri) if len(tri) else None
        t_k = next((t for n, t in times if n >= k), total_t)
        if mesh is None or len(mesh.faces) == 0:
            curve.append({"frac_tokens": frac, "t_s": round(t_k, 2), "triangles": 0, "recall": 0.0, "precision": 0.0,
                          "f": 0.0})
            continue
        mesh.vertices = tf(np.asarray(mesh.vertices))
        q = quality_metrics(mesh, ref, n_samples=8000)
        curve.append({"frac_tokens": frac, "t_s": round(t_k, 2), "triangles": int(len(mesh.faces)),
                      "recall": round(q["recall"], 3), "precision": round(q["precision"], 3),
                      "f": round(q["fscore@0.01"], 3)})
    # time to first triangle
    first_tri_k = next((k for k in range(9, len(toks) + 1) if len(partial_triangles(toks, k))), None)
    t_first = next((t for n, t in times if first_tri_k and n >= first_tri_k), None)
    # growth axis: centroid of each triangle in generation order, correlation with axes (gen frame y-up)
    tri_all = triangles_of(toks)
    cen = tri_all.mean(1)
    order = np.arange(len(cen))
    corr = [float(np.corrcoef(order, cen[:, a])[0, 1]) if len(cen) > 2 and np.std(cen[:, a]) > 0 else 0.0
            for a in range(3)]
    rows.append({"object": o, "tokens": len(toks), "steps": g["steps"], "seconds": round(g["seconds"], 2),
                 "prefill_s": round(g["prefill_s"], 2), "first_triangle_s": round(t_first, 2) if t_first else None,
                 "final_f": round(qf["fscore@0.01"], 3), "yaw": yaw, "growth_corr_xyz": [round(c, 2) for c in corr],
                 "curve": curve})
    print(json.dumps({k: v for k, v in rows[-1].items() if k != "curve"}), flush=True)
    print("   ", [(c["frac_tokens"], c["t_s"], c["recall"], c["f"]) for c in curve], flush=True)

(OUT / "progressive.json").write_text(json.dumps(rows, indent=1))
