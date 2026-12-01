"""MeshAnything V2's input prepared on the headset, as the edge server prepares it.

The server receives an object's cloud (xyz only, the object's local frame) and does (edge/reconstruction.py,
ModelBackend.reconstruct): normals estimated with Open3D (pointcloud.estimate_normals), the cloud brought to the
model's 8192 points by repeating random points (pointcloud.resample with numpy's default_rng(seed)), normalised
(pointcloud.normalizer_meshanything). The app does the same on the headset, in C# (Assets/Scripts/OnDevice/
PointInput.cs); this module is the Python twin of that C# code, step for step, and tests/test_point_input.py checks it
against the server's own functions:

- normals: the PCA of the 30 nearest neighbours exactly as Open3D's estimate_normals (its FastEigen3x3: the same
  directions on every point of the scene's clouds), oriented as in orient_normals_consistent_tangent_plane(30) (Hoppe
  et al.): a minimum spanning tree over the Euclidean minimum spanning tree plus the 30-nearest-neighbour graph,
  weighted by 1 - |n_i . n_j|, walked from the highest point (largest z), whose normal is turned towards +z; then
  pointcloud.estimate_normals' own rule, most normals pointing away from the centroid. One difference: Open3D builds
  the Euclidean tree from a Delaunay tetrahedralisation (Qhull) and, by the way its code marks the edges already seen,
  also leaves out every nearest-neighbour edge that is an edge of that tetrahedralisation. With those edges left out
  (``exclude``, from scipy's Delaunay) this twin gives Open3D's normals on every point (tests); the headset has no
  Delaunay, so it keeps all the nearest-neighbour edges: the same orientation on convex objects, a different one on
  part of the points of the others (where, on the scene's thin furniture boards, neither orientation is reliable);
- the points: numpy's generator reproduced exactly (SeedSequence, PCG64, Lemire's bounded integers), so the headset
  repeats the same points as the server with the same seed;
- the encoder's input features: Michelangelo's FourierEmbedder (coordinates, then sin and cos of the coordinates times
  2^0..2^7, frequency by frequency for x, then y, then z) followed by the normals: 3 + 24 + 24 + 3 = 54 per point.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import numpy as np

from .pointcloud import normalizer_meshanything, unit

K_NORMALS = 30          # pointcloud.estimate_normals' k
MODEL_POINTS = 8192     # MeshAnythingV2Wrapper.native_points
NUM_FREQS = 8           # shapevae-256.yaml: num_freqs 8, include_pi false
FEATURES = 3 + 3 * 2 * NUM_FREQS + 3


# ----------------------------------------------------------------------------- normals, as Open3D computes them
def knn(xyz: np.ndarray, k: int) -> np.ndarray:
    """The k nearest points of every point, itself first, nearest first (ties: lower index): (N, k) indices."""
    p = np.asarray(xyz, dtype=np.float64)
    d = ((p[:, None, :] - p[None, :, :]) ** 2).sum(-1)
    return np.argsort(d, axis=1, kind="stable")[:, :k]


def _dot(a, b) -> float:
    """3-vectors, in this order: what PointInput.cs computes, bit for bit (no BLAS, no fused multiply-add)."""
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b) -> tuple:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def covariance(points) -> tuple:
    """Open3D's ComputeCovariance from the cumulants (sums of x, y, z and of their products, divided by the count),
    in the neighbours' order: (c00, c01, c02, c11, c12, c22)."""
    s = [0.0] * 9
    for x, y, z in points:
        s[0] += x
        s[1] += y
        s[2] += z
        s[3] += x * x
        s[4] += x * y
        s[5] += x * z
        s[6] += y * y
        s[7] += y * z
        s[8] += z * z
    n = float(len(points))
    s = [v / n for v in s]
    return (s[3] - s[0] * s[0], s[4] - s[0] * s[1], s[5] - s[0] * s[2],
            s[6] - s[1] * s[1], s[7] - s[1] * s[2], s[8] - s[2] * s[2])


def _eigenvector0(a, eval0: float) -> tuple:
    (a00, a01, a02), (_, a11, a12), (_, _, a22) = a
    r0, r1, r2 = (a00 - eval0, a01, a02), (a01, a11 - eval0, a12), (a02, a12, a22 - eval0)
    c = [_cross(r0, r1), _cross(r0, r2), _cross(r1, r2)]
    d = [_dot(v, v) for v in c]
    imax = 0
    if d[1] > d[imax]:
        imax = 1
    if d[2] > d[imax]:
        imax = 2
    s = math.sqrt(d[imax])
    return (c[imax][0] / s, c[imax][1] / s, c[imax][2] / s)


def _eigenvector1(a, evec0, eval1: float) -> tuple:
    (a00, a01, a02), (_, a11, a12), (_, _, a22) = a
    if abs(evec0[0]) > abs(evec0[1]):
        inv = 1 / math.sqrt(evec0[0] * evec0[0] + evec0[2] * evec0[2])
        u = (-evec0[2] * inv, 0.0, evec0[0] * inv)
    else:
        inv = 1 / math.sqrt(evec0[1] * evec0[1] + evec0[2] * evec0[2])
        u = (0.0, evec0[2] * inv, -evec0[1] * inv)
    v = _cross(evec0, u)
    au = (a00 * u[0] + a01 * u[1] + a02 * u[2], a01 * u[0] + a11 * u[1] + a12 * u[2], a02 * u[0] + a12 * u[1] + a22 * u[2])
    av = (a00 * v[0] + a01 * v[1] + a02 * v[2], a01 * v[0] + a11 * v[1] + a12 * v[2], a02 * v[0] + a12 * v[1] + a22 * v[2])
    m00 = u[0] * au[0] + u[1] * au[1] + u[2] * au[2] - eval1
    m01 = u[0] * av[0] + u[1] * av[1] + u[2] * av[2]
    m11 = v[0] * av[0] + v[1] * av[1] + v[2] * av[2] - eval1
    if abs(m00) >= abs(m11):
        if max(abs(m00), abs(m01)) > 0:
            if abs(m00) >= abs(m01):
                m01 /= m00
                m00 = 1 / math.sqrt(1 + m01 * m01)
                m01 *= m00
            else:
                m00 /= m01
                m01 = 1 / math.sqrt(1 + m00 * m00)
                m00 *= m01
            return (m01 * u[0] - m00 * v[0], m01 * u[1] - m00 * v[1], m01 * u[2] - m00 * v[2])
        return u
    if max(abs(m11), abs(m01)) > 0:
        if abs(m11) >= abs(m01):
            m01 /= m11
            m11 = 1 / math.sqrt(1 + m01 * m01)
            m01 *= m11
        else:
            m11 /= m01
            m01 = 1 / math.sqrt(1 + m11 * m11)
            m11 *= m01
        return (m11 * u[0] - m01 * v[0], m11 * u[1] - m01 * v[1], m11 * u[2] - m01 * v[2])
    return u


def fast_eigen3x3(cov) -> tuple:
    """Open3D's FastEigen3x3 (Geometric Tools' robust symmetric 3x3 solver) on (c00, c01, c02, c11, c12, c22): the
    eigenvector of the smallest eigenvalue, the normal of a neighbourhood; (0, 0, 0) for a zero matrix."""
    c00, c01, c02, c11, c12, c22 = cov
    max_coeff = max(c00, c01, c02, c01, c11, c12, c02, c12, c22)
    if max_coeff == 0:
        return (0.0, 0.0, 0.0)
    a00, a01, a02, a11, a12, a22 = (x / max_coeff for x in (c00, c01, c02, c11, c12, c22))
    a = ((a00, a01, a02), (a01, a11, a12), (a02, a12, a22))
    norm = a01 * a01 + a02 * a02 + a12 * a12
    if norm > 0:
        q = (a00 + a11 + a22) / 3
        b00, b11, b22 = a00 - q, a11 - q, a22 - q
        p = math.sqrt((b00 * b00 + b11 * b11 + b22 * b22 + norm * 2) / 6)
        d00 = b11 * b22 - a12 * a12
        d01 = a01 * b22 - a12 * a02
        d02 = a01 * a12 - b11 * a02
        det = (b00 * d00 - a01 * d01 + a02 * d02) / (p * p * p)
        half_det = min(max(det * 0.5, -1.0), 1.0)
        angle = math.acos(half_det) / 3.0
        two_thirds_pi = 2.09439510239319549
        beta2 = math.cos(angle) * 2
        beta0 = math.cos(angle + two_thirds_pi) * 2
        beta1 = -(beta0 + beta2)
        ev0, ev1, ev2 = q + p * beta0, q + p * beta1, q + p * beta2
        if half_det >= 0:
            e2 = _eigenvector0(a, ev2)
            if ev2 < ev0 and ev2 < ev1:
                return e2
            e1 = _eigenvector1(a, e2, ev1)
            if ev1 < ev0 and ev1 < ev2:
                return e1
            return _cross(e1, e2)
        e0 = _eigenvector0(a, ev0)
        if ev0 < ev1 and ev0 < ev2:
            return e0
        e1 = _eigenvector1(a, e0, ev1)
        if ev1 < ev0 and ev1 < ev2:
            return e1
        return _cross(e0, e1)
    if a00 < a11 and a00 < a22:
        return (1.0, 0.0, 0.0)
    if a11 < a00 and a11 < a22:
        return (0.0, 1.0, 0.0)
    return (0.0, 0.0, 1.0)


def pca_normals(xyz: np.ndarray, neighbours: np.ndarray) -> np.ndarray:
    """Open3D's EstimateNormals on a cloud without normals: one PCA normal per point (unoriented); (0, 0, 1) where the
    neighbourhood gives none, as Open3D."""
    p = np.asarray(xyz, dtype=np.float64).tolist()
    out = np.empty((len(p), 3))
    for i, nb in enumerate(neighbours):
        n = fast_eigen3x3(covariance([p[j] for j in nb])) if len(nb) >= 3 else (0.0, 0.0, 0.0)
        out[i] = n if (n[0] != 0 or n[1] != 0 or n[2] != 0) else (0.0, 0.0, 1.0)
    return out


def euclidean_mst(xyz: np.ndarray) -> list[tuple[int, int, float]]:
    """Prim's minimum spanning tree of the complete graph (squared distances): (i, j, d2) with i < j, in the order
    Kruskal would add them (ascending d2, ties by (i, j))."""
    p = np.asarray(xyz, dtype=np.float64)
    n = len(p)
    best = ((p - p[0]) ** 2).sum(1)
    parent = np.zeros(n, dtype=np.int64)
    done = np.zeros(n, dtype=bool)
    done[0] = True
    best[0] = np.inf
    edges = []
    for _ in range(n - 1):
        j = int(np.argmin(np.where(done, np.inf, best)))
        i = int(parent[j])
        edges.append((min(i, j), max(i, j), float(best[j])))
        done[j] = True
        d = ((p - p[j]) ** 2).sum(1)
        closer = (~done) & (d < best)
        best[closer] = d[closer]
        parent[closer] = j
    return sorted(edges, key=lambda e: (e[2], e[0], e[1]))


class DisjointSet:
    def __init__(self, n: int):
        self.parent = list(range(n))
        self.size = [1] * n

    def find(self, x: int) -> int:
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: int, b: int) -> None:
        a, b = self.find(a), self.find(b)
        if a == b:
            return
        if self.size[a] < self.size[b]:
            a, b = b, a
        self.parent[b] = a
        self.size[a] += self.size[b]


def orient_consistent(xyz: np.ndarray, normals: np.ndarray, neighbours: np.ndarray,
                      exclude: Optional[set] = None) -> np.ndarray:
    """OrientNormalsConsistentTangentPlane(k) (lambda 0): flips normals so that neighbours agree. exclude: (i, j)
    edges (i < j) not to add from the nearest neighbours (Open3D: the edges of its Delaunay tetrahedralisation)."""
    p = np.asarray(xyz, dtype=np.float64)
    nrm = np.array(normals, dtype=np.float64)
    n = len(p)

    def weight(a: int, b: int) -> float:
        return 1.0 - abs(_dot(nrm[a], nrm[b]))

    edges, seen = [], set(exclude or ())
    for i, j, _ in euclidean_mst(p):  # Riemannian graph = Euclidean MST + k nearest neighbours
        edges.append((i, j, weight(i, j)))
        seen.add((i, j))
    for i in range(n):
        for j in neighbours[i][1:]:
            j = int(j)
            if j == i:
                continue
            key = (min(i, j), max(i, j))
            if key not in seen:
                edges.append((i, j, weight(i, j)))
                seen.add(key)
    edges.sort(key=lambda e: e[2])  # stable: ties keep the order above
    ds = DisjointSet(n)
    tree = [[] for _ in range(n)]
    for i, j, _ in edges:
        if ds.find(i) != ds.find(j):
            ds.union(i, j)
            tree[i].append(j)
            tree[j].append(i)
    root = int(np.argmax(p[:, 2]))  # first of the highest points
    if nrm[root][2] < 0:  # Open3D: dot with (0, 0, 1)
        nrm[root] *= -1
    visited = np.zeros(n, dtype=bool)
    queue = [root]
    head = 0
    while head < len(queue):
        v = queue[head]
        head += 1
        visited[v] = True
        for u in tree[v]:
            if not visited[u]:
                queue.append(u)
                if _dot(nrm[v], nrm[u]) < 0:
                    nrm[u] *= -1
    return nrm


def delaunay_edges(xyz: np.ndarray) -> set:
    """The edges (i < j) of the Delaunay tetrahedralisation (scipy's Qhull), which Open3D's orientation leaves out of
    the nearest-neighbour graph (tests only: the headset has none)."""
    from scipy.spatial import Delaunay

    edges = set()
    for t in Delaunay(np.asarray(xyz, dtype=np.float64)).simplices:
        for a in range(4):
            for b in range(a + 1, 4):
                i, j = int(t[a]), int(t[b])
                edges.add((min(i, j), max(i, j)))
    return edges


def estimate_normals(xyz: np.ndarray, k: int = K_NORMALS, exclude: Optional[set] = None) -> np.ndarray:
    """pointcloud.estimate_normals without Open3D: what the headset computes (PointInput.EstimateNormals); with
    exclude=delaunay_edges(xyz), what Open3D computes."""
    p = np.asarray(xyz, dtype=np.float64)
    k = int(max(3, min(k, len(p) - 1)))
    nb = knn(p, k)
    nrm = orient_consistent(p, pca_normals(p, nb), nb, exclude)
    outward = p - p.mean(0, keepdims=True)
    if np.mean(np.sum(nrm * outward, 1) > 0) < 0.5:
        nrm = -nrm
    return unit(nrm.astype(np.float32))


# ----------------------------------------------------------------------------- numpy's default_rng, reproduced
_M32, _M64, _M128 = (1 << 32) - 1, (1 << 64) - 1, (1 << 128) - 1
_INIT_A, _MULT_A, _INIT_B, _MULT_B = 0x43B0D7E5, 0x931E8875, 0x8B51F9DD, 0x58F38DED
_MIX_MULT_L, _MIX_MULT_R = 0xCA01F9DD, 0x4973F715
_PCG_MULT = 0x2360ED051FC65DA44385DF649FCCF645


def seed_sequence_words(seed: int, n_words64: int = 4) -> list[int]:
    """numpy.random.SeedSequence(seed).generate_state(n_words64, np.uint64) (pool of 4 words, no spawn key)."""
    entropy = [0] if seed == 0 else []
    s = int(seed)
    while s > 0:
        entropy.append(s & _M32)
        s >>= 32
    hash_const = _INIT_A

    def hashmix(value: int) -> int:
        nonlocal hash_const
        value = (value ^ hash_const) & _M32
        hash_const = (hash_const * _MULT_A) & _M32
        value = (value * hash_const) & _M32
        return value ^ (value >> 16)

    def mix(x: int, y: int) -> int:
        r = (_MIX_MULT_L * x - _MIX_MULT_R * y) & _M32
        return r ^ (r >> 16)

    pool = [hashmix(entropy[i] if i < len(entropy) else 0) for i in range(4)]
    for i_src in range(4):
        for i_dst in range(4):
            if i_src != i_dst:
                pool[i_dst] = mix(pool[i_dst], hashmix(pool[i_src]))
    for i_src in range(4, len(entropy)):
        for i_dst in range(4):
            pool[i_dst] = mix(pool[i_dst], hashmix(entropy[i_src]))
    hc, words = _INIT_B, []
    for i in range(2 * n_words64):
        v = (pool[i % 4] ^ hc) & _M32
        hc = (hc * _MULT_B) & _M32
        v = (v * hc) & _M32
        words.append(v ^ (v >> 16))
    return [words[2 * i] | (words[2 * i + 1] << 32) for i in range(n_words64)]


class NumpyRandom:
    """numpy.random.default_rng(seed) (PCG64 seeded by SeedSequence), only what pointcloud.resample uses."""

    def __init__(self, seed: int):
        w = seed_sequence_words(seed, 4)
        initstate, initseq = (w[0] << 64) | w[1], (w[2] << 64) | w[3]
        self.inc = ((initseq << 1) | 1) & _M128
        self.state = 0
        self._step()
        self.state = (self.state + initstate) & _M128
        self._step()
        self._half: Optional[int] = None

    def _step(self) -> None:
        self.state = (self.state * _PCG_MULT + self.inc) & _M128

    def next_u64(self) -> int:
        self._step()
        hi, lo = self.state >> 64, self.state & _M64
        x, rot = hi ^ lo, hi >> 58
        return ((x >> rot) | (x << ((64 - rot) & 63))) & _M64

    def next_u32(self) -> int:
        if self._half is not None:
            h, self._half = self._half, None
            return h
        x = self.next_u64()
        self._half = x >> 32
        return x & _M32

    def bounded(self, high: int) -> int:
        """An integer in [0, high) with Lemire's method on 32-bit draws (numpy's buffered_bounded_lemire_uint32)."""
        rng_excl = high
        m = self.next_u32() * rng_excl
        leftover = m & _M32
        if leftover < rng_excl:
            threshold = (_M32 - (high - 1)) % rng_excl
            while leftover < threshold:
                m = self.next_u32() * rng_excl
                leftover = m & _M32
        return m >> 32

    def choice(self, n: int, size: int) -> np.ndarray:
        """Generator.choice(n, size, replace=True): integers(0, n, size) for n < 2^32."""
        if not 0 < n <= _M32:
            raise ValueError("n out of range")
        return np.array([self.bounded(n) for _ in range(size)], dtype=np.int64)


# ----------------------------------------------------------------------------- the whole input
@dataclass
class PreparedCloud:
    pc: np.ndarray          # (M, 6) float32: normalised coordinates and unit normals, the model's input
    index: np.ndarray       # (M,) which stored point each row is
    normals: np.ndarray     # (N, 3) float32: the normals of the stored points
    center: np.ndarray      # normalizer_meshanything's centre (float32) ...
    scale: float            # ... and scale: x_model = (x - center) * scale

    def to_object(self, v: np.ndarray, output_scale: float = 0.9995 / 0.5) -> np.ndarray:
        """Model output ([-0.5, 0.5]) -> the object's frame, as the server (Normalizer.invert of v * output_scale)."""
        return (np.asarray(v, dtype=np.float64) * output_scale / self.scale + self.center).astype(np.float32)


def resample_index(n: int, target: int, seed: int) -> np.ndarray:
    """pointcloud.resample's rows for N <= target points ("repeat"): every point once, then random repeats."""
    if n > target:
        raise ValueError(f"{n} points: more than the model's {target} (the headset only repeats points)")
    extra = NumpyRandom(seed).choice(n, target - n) if n < target else np.zeros(0, np.int64)
    return np.concatenate([np.arange(n), extra])


def prepare(xyz: np.ndarray, seed: int = 0, normals: Optional[np.ndarray] = None, target: int = MODEL_POINTS,
            k: int = K_NORMALS, normalizer=normalizer_meshanything) -> PreparedCloud:
    """The model's input from a stored cloud (float32 xyz, the object's frame), as the server: normals (estimated
    if not given; given ones are used as they are, like the server's own estimate), 8192 rows, normalised (MeshAnything
    V2: max |coordinate| 0.9995; FastMesh: pointcloud.normalizer_fastmesh, longest side 1.9)."""
    xyz = np.asarray(xyz, dtype=np.float32)
    nrm = estimate_normals(xyz, k) if normals is None else np.asarray(normals, dtype=np.float32)
    idx = resample_index(len(xyz), target, seed)
    rx, rn = xyz[idx], nrm[idx]
    norm = normalizer(rx)
    pc = np.concatenate([norm.apply(rx), rn], axis=1).astype(np.float32)
    return PreparedCloud(pc=pc, index=idx, normals=nrm, center=norm.center, scale=norm.scale)


def features(pc: np.ndarray, num_freqs: int = NUM_FREQS) -> np.ndarray:
    """Michelangelo's FourierEmbedder(num_freqs, include_pi=False) of the coordinates, then the normals: (M, 54)."""
    x = np.asarray(pc[:, :3], dtype=np.float32)
    freqs = (2.0 ** np.arange(num_freqs)).astype(np.float32)
    e = (x[:, :, None] * freqs).reshape(len(x), -1)  # exact: powers of two
    return np.concatenate([x, np.sin(e), np.cos(e), np.asarray(pc[:, 3:6], np.float32)], axis=1).astype(np.float32)
