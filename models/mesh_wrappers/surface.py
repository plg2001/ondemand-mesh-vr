"""What the headset keeps of an object, 2048 points without normals, made into what MeshAnything V2 was trained on: 8192
points spread evenly on the surface, each with the surface's normal. Its authors' main.py refuses fewer points, and their
README wants the normals included.

pointcloud.estimate_normals (Open3D: the plane of a point's 30 neighbours, then sides made to agree from one point to the
next) mixes the two faces of a board a few centimetres thick: on the room's furniture 24-55% of the points got the right
normal, and the model wrote meshes many times longer than needed, and broken. Here the faces are found first:

1. the plane of each point: the one, through it and two near neighbours, that most neighbours lie on, from a tight tolerance
   to a loose one; then a point takes the plane of a neighbour when it lies on it and more of its own neighbours agree on it
   (the narrow faces, whose points are fewer than those of the wide face next to them);
2. the faces: neighbours on the same plane, joined, and triangulated in it;
3. the side of each face: a ray that leaves from inside a solid crosses its surface an odd number of times, one from
   outside an even number (or none); the face's points decide together, whatever a ray meets in the gaps between faces;
4. the points: drawn evenly on each face, as many as its share of the cloud, which is its share of the surface.

Only for clouds whose points lie on flat faces (noise up to about 1% of their spacing): for the others, curved shapes and
real scans, surface_cloud answers None and the caller goes on with the estimate."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

NEIGHBOURS = 64                         # of each point: its face is looked for among them
NEAR = 16                               # of them: each pair makes, with the point, a plane to try
TOLERANCES = (0.005, 0.02, 0.06, 0.15)  # how far from a plane its points may be, tightest first (of the cloud's spacing)
ON_PLANE = (5, 6, 10, 16)               # neighbours a plane needs at each tolerance, not to be there by chance
SAME_PLANE = 0.9995                     # cosine between the normals of two points of one face (1.8 degrees)
SURE = 5                                # a face with fewer points is not trusted: they are left out
RAYS = 96                               # from either side of a point, to find the outside
# A cloud has flat faces when FLAT_SHARE of its points have FLAT_POINTS neighbours on their own plane (second tolerance):
# 0.80-1.00 of the points for furniture and boxes, 0.03-0.40 for spheres, animals and figures.
FLAT_POINTS, FLAT_SHARE = 10, 0.6


@dataclass
class Surface:
    xyz: np.ndarray      # (target, 3) float32, or (samples, target, 3)
    normals: np.ndarray  # the same shape, unit, outwards
    faces: int           # the flat faces found
    kept: int            # the cloud's points that lie on them


@dataclass
class _Planes:
    normal: np.ndarray      # (n, 3) of the plane through each point; which side is not known yet
    tolerance: np.ndarray   # (n,) the distance within which the plane's points were counted
    spacing: float          # between the cloud's points: the median distance of the 4th neighbour
    distance: np.ndarray    # (n, NEIGHBOURS)
    neighbour: np.ndarray   # (n, NEIGHBOURS) their indices, nearest first


@dataclass
class _Face:
    points: np.ndarray     # the cloud's points on it (indices)
    normal: np.ndarray     # (3,)
    triangles: np.ndarray  # (m, 3) of those points: its surface
    area: np.ndarray       # (m,)


def surface_cloud(xyz: np.ndarray, target: int = 8192, seed: int = 0) -> Optional[Surface]:
    """target points spread evenly on the faces of the cloud, with their normals; None when it has no flat faces."""
    made = surface_clouds(xyz, 1, target, seed)
    return made and Surface(made.xyz[0], made.normals[0], made.faces, made.kept)


def surface_clouds(xyz: np.ndarray, samples: int, target: int = 8192, seed: int = 0) -> Optional[Surface]:
    """The same, several times (seed, seed + 1, ...): as many random samples of the faces, found once."""
    xyz = np.asarray(xyz, dtype=np.float64)
    if len(xyz) < 4 * NEIGHBOURS:
        return None
    planes = _planes(xyz)
    if planes is None or _flat_share(xyz, planes) < FLAT_SHARE:
        return None
    faces = _faces(xyz, planes)
    if not faces:
        return None
    _turn_outwards(xyz, faces, planes.spacing)
    kept = sum(len(f.points) for f in faces)
    shares = np.diff(np.round(np.cumsum([0] + [len(f.points) for f in faces]) * target / kept).astype(int))
    normals = np.concatenate([np.repeat(f.normal[None], n, 0) for f, n in zip(faces, shares)]).astype(np.float32)
    drawn = []
    for k in range(samples):
        rng = np.random.default_rng(seed + k)
        drawn.append(np.concatenate([_draw(xyz, f, n, rng) for f, n in zip(faces, shares)]))
    return Surface(np.stack(drawn).astype(np.float32), np.repeat(normals[None], samples, 0), len(faces), kept)


def covered(triangles: np.ndarray, xyz: np.ndarray, within: float) -> float:
    """The share of the points that a mesh (n, 3, 3) passes near: how much of the object it covers, without the original."""
    import open3d as o3d

    if not len(triangles):
        return 0.0
    mesh = o3d.t.geometry.RaycastingScene()
    mesh.add_triangles(o3d.core.Tensor(np.asarray(triangles, np.float32).reshape(-1, 3)),
                       o3d.core.Tensor(np.arange(3 * len(triangles), dtype=np.uint32).reshape(-1, 3)))
    return float((mesh.compute_distance(o3d.core.Tensor(np.asarray(xyz, np.float32))).numpy() < within).mean())


# ----------------------------------------------------------------------------------------------- 1. planes
def _planes(xyz: np.ndarray) -> Optional[_Planes]:
    from scipy.spatial import cKDTree

    n = len(xyz)
    distance, neighbour = cKDTree(xyz).query(xyz, k=NEIGHBOURS + 1)
    distance, neighbour = distance[:, 1:], neighbour[:, 1:]
    spacing = float(np.median(distance[:, 3]))
    if not spacing > 1e-9 * float(np.ptp(xyz, axis=0).max()):
        return None  # the same few points many times
    towards = xyz[neighbour] - xyz[:, None]
    nearness = np.exp(-(distance / (4 * spacing)) ** 2)
    normal, tolerance = np.zeros((n, 3)), np.full(n, TOLERANCES[-1] * spacing)
    first, second = np.triu_indices(NEAR, 1)
    for start in range(0, n, 256):  # a few MB at a time
        to, far, near = towards[start:start + 256], distance[start:start + 256], nearness[start:start + 256]
        tried = np.cross(to[:, first], to[:, second])
        length = np.linalg.norm(tried, axis=2)
        valid = length > 0.15 * far[:, first] * far[:, second]  # the two neighbours and the point are not on a line
        tried /= np.maximum(length, 1e-15)[..., None]
        off = np.abs(tried @ to.transpose(0, 2, 1))             # of every neighbour from every plane tried
        rows, missing = np.arange(len(to)), np.ones(len(to), bool)
        for tol, need in zip(TOLERANCES, ON_PLANE):
            on = off < tol * spacing
            score = np.einsum("npk,nk->np", on, near) * (valid & (on.sum(2) >= need))
            best = score.argmax(1)
            now = missing & (score[rows, best] > 0)
            for i in np.flatnonzero(now):
                normal[start + i] = _refined(to[i][on[i, best[i]]], tried[i, best[i]])
                tolerance[start + i] = tol * spacing
            missing &= ~now
        for i in np.flatnonzero(missing):  # no plane: as the estimate, that of its 30 neighbours
            around = np.vstack([to[i][:30], np.zeros(3)])
            normal[start + i] = _smallest_axis(around - around.mean(0))
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    for _ in range(4):
        agree = ((np.abs(np.einsum("nkc,nc->nk", normal[neighbour], normal)) > SAME_PLANE)
                 & (np.abs(np.einsum("nkc,nc->nk", towards, normal)) < 1.5 * np.maximum(tolerance[:, None], tolerance[neighbour])))
        support = (agree * nearness).sum(1)
        lies_on = np.abs(np.einsum("nkc,nkc->nk", towards, normal[neighbour])) < tolerance[neighbour]
        offered = np.where(lies_on, support[neighbour] * nearness, -1.0)
        best = offered.argmax(1)
        better = offered[np.arange(n), best] > 1.15 * support
        if not better.any():
            break
        giver = neighbour[np.arange(n), best][better]
        normal[better], tolerance[better] = normal[giver], tolerance[giver]
    return _Planes(normal, tolerance, spacing, distance, neighbour)


def _smallest_axis(vectors: np.ndarray) -> np.ndarray:
    return np.linalg.eigh(vectors.T @ vectors)[1][:, 0]


def _refined(on_plane: np.ndarray, tried: np.ndarray) -> np.ndarray:
    """The plane through three points, made the one of all the points found on it."""
    normal = _smallest_axis(on_plane)
    return normal if abs(normal @ tried) > 0.95 else tried


def _offsets(xyz: np.ndarray, planes: _Planes) -> np.ndarray:
    """(n, NEIGHBOURS) how far each neighbour is from the point's plane."""
    return np.abs(np.einsum("nkc,nc->nk", xyz[planes.neighbour] - xyz[:, None], planes.normal))


def _flat_share(xyz: np.ndarray, planes: _Planes) -> float:
    on = _offsets(xyz, planes) < TOLERANCES[1] * planes.spacing
    return float((on.sum(1) >= FLAT_POINTS).mean())


# ------------------------------------------------------------------------------------------------ 2. faces
def _faces(xyz: np.ndarray, planes: _Planes) -> list[_Face]:
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    n, same = len(xyz), np.abs(np.einsum("nkc,nc->nk", planes.normal[planes.neighbour], planes.normal)) > SAME_PLANE
    same &= _offsets(xyz, planes) < 1.5 * np.maximum(planes.tolerance[:, None], planes.tolerance[planes.neighbour])
    same &= planes.distance < 3.5 * planes.spacing
    i, k = np.nonzero(same)
    label = connected_components(coo_matrix((np.ones(len(i)), (i, planes.neighbour[i, k])), shape=(n, n)), directed=False)[1]
    faces = []
    for own in np.split(np.argsort(label, kind="stable"), np.cumsum(np.bincount(label))[:-1]):
        if len(own) < SURE:
            continue
        normals = planes.normal[own]
        normal = (normals * np.where(normals @ normals[0] < 0, -1.0, 1.0)[:, None]).mean(0)
        normal /= np.linalg.norm(normal)
        triangles, area = _triangulated(xyz[own], normal, 4 * planes.spacing)
        if len(triangles):
            faces.append(_Face(own, normal, own[triangles], area))
    return faces


def _tangents(normal: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Two unit vectors that make a frame with the normal."""
    u = np.cross(normal, [1.0, 0.0, 0.0] if abs(normal[0]) < 0.9 else [0.0, 1.0, 0.0])
    u /= np.linalg.norm(u)
    return u, np.cross(normal, u)


def _triangulated(xyz: np.ndarray, normal: np.ndarray, longest: float) -> tuple[np.ndarray, np.ndarray]:
    """The Delaunay triangles of a face's points in its plane, without the long ones that close its holes and hollows, and
    their areas. None of them when the points are on a line."""
    from scipy.spatial import Delaunay, QhullError

    u, v = _tangents(normal)
    flat = np.stack([(xyz - xyz[0]) @ u, (xyz - xyz[0]) @ v], 1)
    try:
        triangles = Delaunay(flat).simplices
    except QhullError:
        return np.zeros((0, 3), int), np.zeros(0)
    a, b, c = flat[triangles].transpose(1, 0, 2)
    sides = np.stack([np.linalg.norm(a - b, axis=1), np.linalg.norm(b - c, axis=1), np.linalg.norm(c - a, axis=1)], 1)
    area = 0.5 * np.abs((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0])
    good = (sides.max(1) < longest) & (area > 0)
    return triangles[good], area[good]


# ------------------------------------------------------------------------------------------------ 3. sides
def _turn_outwards(xyz: np.ndarray, faces: list[_Face], spacing: float, seed: int = 0) -> None:
    """Each face's normal towards the outside: of its two sides, the one from which fewer rays (RAYS directions from just off
    each of its points) cross the faces an odd number of times."""
    import open3d as o3d

    walls = o3d.t.geometry.RaycastingScene()
    walls.add_triangles(o3d.core.Tensor(xyz.astype(np.float32)),
                        o3d.core.Tensor(np.concatenate([f.triangles for f in faces]).astype(np.uint32)))
    rng = np.random.default_rng(seed)
    up, turn = rng.uniform(0.15, 1, RAYS), rng.uniform(0, 2 * np.pi, RAYS)
    flat = np.sqrt(1 - up * up)
    for face in faces:
        u, v = _tangents(face.normal)
        along = (flat * np.cos(turn))[:, None] * u + (flat * np.sin(turn))[:, None] * v
        inside = []
        for side in (face.normal, -face.normal):
            eyes = np.repeat(xyz[face.points] + 0.05 * spacing * side, RAYS, 0)
            rays = np.tile(along + up[:, None] * side, (len(face.points), 1))
            crossed = walls.count_intersections(o3d.core.Tensor(np.concatenate([eyes, rays], 1).astype(np.float32)))
            inside.append((crossed.numpy() % 2).mean())
        if inside[0] > inside[1]:
            face.normal = -face.normal


# ----------------------------------------------------------------------------------------------- 4. points
def _draw(xyz: np.ndarray, face: _Face, count: int, rng: np.random.Generator) -> np.ndarray:
    """count points drawn evenly on the face's triangles."""
    a, b, c = xyz[face.triangles[rng.choice(len(face.triangles), count, p=face.area / face.area.sum())]].transpose(1, 0, 2)
    r, s = np.sqrt(rng.random(count))[:, None], rng.random(count)[:, None]
    return (1 - r) * a + r * (1 - s) * b + r * s * c
