"""Experiment 7: what a progressively streamed mesh looks like: partial meshes at 25/50/75/100 % of the tokens (and
the time on this PC's GT 1030 with the fast decoder), for a few objects, flat-shaded, same view for every column."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection  # noqa: E402



class od:  # the bits of mesh_wrappers.ondevice used here (no torch in this interpreter)
    BOS, EOS, PAD, N_DISCRETE = 0, 1, 2, 128

    @staticmethod
    def mesh_tokens(generated, max_new_tokens):
        buf = list(generated[:max_new_tokens]) + [1] * max(0, max_new_tokens - len(generated))
        return [-1 if t in (0, 1, 2) else t - 3 for t in buf[1:-1]]

    @staticmethod
    def detokenize(tokens, n_max_triangles=1600):
        n = n_max_triangles * 3 * 10
        coors = np.full((n, 3), np.nan, dtype=np.float32)
        check = count = 0
        for t in tokens:
            if t == -1:
                break
            if t == 128:
                if check < 9 or check % 3 != 0:
                    break
                check = 0
                continue
            if check % 3 == 0 and check >= 9:
                coors[count] = coors[count - 2]
                coors[count + 1] = coors[count - 1]
                count += 2
            coors[count, check % 3] = t / 128 - 0.5
            if check % 3 == 2:
                count += 1
            check += 1
        tri = coors.reshape(-1, 3, 3)
        return tri[np.all(np.isfinite(tri.reshape(-1, 9)), axis=1)], False


def partial_triangles(tokens, k):
    pre = [t for t in tokens[:k] if t != od.EOS]
    toks = od.mesh_tokens([od.BOS] + pre + [od.EOS], len(pre) + 3)
    coords = [t for t in toks if t != -1]
    tail = 0
    for t in reversed(coords):
        if t == od.N_DISCRETE:
            break
        tail += 1
    if tail % 3:
        coords = coords[:-(tail % 3)]
    tri, _ = od.detokenize(coords + [-1])
    return tri

D = Path(str(Path(__file__).resolve().parent / "exp3"))
gens = json.loads((D / "generations.json").read_text())
objs = sys.argv[1:] or ["chair_01", "table_01", "lamp_01", "monitor_01"]
fracs = (0.25, 0.5, 0.75, 1.0)
light = np.array([0.4, 0.8, 0.45])
light /= np.linalg.norm(light)
fig = plt.figure(figsize=(3.0 * len(fracs), 3.0 * len(objs)), dpi=110)
for r, o in enumerate(objs):
    toks, times = gens[o]["tokens"], gens[o]["times"]
    full = partial_triangles(toks, len(toks))
    lo, hi = full.reshape(-1, 3).min(0), full.reshape(-1, 3).max(0)
    c, s = (lo + hi) / 2, (hi - lo).max()
    for j, f in enumerate(fracs):
        k = max(1, int(round(f * len(toks))))
        tri = partial_triangles(toks, k)
        t_k = next((t for n, t in times if n >= k), times[-1][1])
        ax = fig.add_subplot(len(objs), len(fracs), r * len(fracs) + j + 1, projection="3d")
        if len(tri):
            v = (tri - c) / s
            v = v[:, :, [0, 2, 1]]  # gen frame +Y up -> matplotlib z up
            n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
            n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
            shade = 0.35 + 0.65 * np.abs(n @ light)
            col = np.clip(np.stack([shade * 0.55, shade * 0.62, shade * 0.75], 1), 0, 1)
            ax.add_collection3d(Poly3DCollection(v, facecolors=col, edgecolors=(0.2, 0.2, 0.25, 0.4),
                                                 linewidths=0.3))
        ax.set_xlim(-0.55, 0.55)
        ax.set_ylim(-0.55, 0.55)
        ax.set_zlim(-0.55, 0.55)
        ax.view_init(elev=22, azim=-55)
        ax.set_axis_off()
        ax.set_title(f"{o.replace('_01', '')}  {int(f * 100)}% token\n{len(tri)} triangoli, {t_k:.1f} s", fontsize=8)
fig.suptitle("MeshInPainting (spec_long), mesh mostrata mentre i token arrivano (GT 1030, decoder con CUDA graph)",
             fontsize=9)
fig.tight_layout()
out = D / "progressiva.png"
fig.savefig(out)
print(out)
