"""Clay renders of small meshes for the paper's figures: ray casting on the CPU (Open3D's Embree), flat shading, ambient
occlusion, the triangles' edges drawn thin, a soft contact shadow. The camera is the sketches' (models/mesh_wrappers/
sketch.py: same view, distance and field of view), so a sketch, its reference and the generated mesh can be compared at
a glance.

Used by fig_meshes.py (project .venv: needs open3d and the project's modules, no GPU)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import open3d as o3d
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "models"), str(ROOT / "data" / "inputs")]
from mesh_wrappers.sketch import YFOV, camera_location  # noqa: E402

BLUE = (0.62, 0.81, 0.93)     # the generated meshes
GREY = (0.80, 0.80, 0.80)     # the reference meshes
EDGE = (0.16, 0.27, 0.36)


def _scene(tri: np.ndarray) -> o3d.t.geometry.RaycastingScene:
    scene = o3d.t.geometry.RaycastingScene()
    v = o3d.core.Tensor(np.asarray(tri, dtype=np.float32).reshape(-1, 3))
    f = o3d.core.Tensor(np.arange(len(tri) * 3, dtype=np.uint32).reshape(-1, 3))
    scene.add_triangles(v, f)
    return scene


def _hemisphere(normals: np.ndarray, count: int, rng: np.random.Generator) -> np.ndarray:
    """count cosine-weighted directions around each normal: (N, count, 3)."""
    n = len(normals)
    a = np.where(np.abs(normals[:, :1]) > 0.9, np.array([[0.0, 1.0, 0.0]]), np.array([[1.0, 0.0, 0.0]]))
    t = np.cross(normals, a)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    b = np.cross(normals, t)
    # the same stratified pattern for every point, turned by a random angle: smooth occlusion with few rays
    i = np.arange(count) + 0.5
    r, phi = np.sqrt(i / count), np.pi * (1 + 5 ** 0.5) * i
    turn = rng.uniform(0, 2 * np.pi, size=(n, 1))
    x, y, z = r * np.cos(phi + turn), r * np.sin(phi + turn), np.sqrt(np.maximum(0.0, 1 - r ** 2)) * np.ones((n, 1))
    return x[..., None] * t[:, None] + y[..., None] * b[:, None] + z[..., None] * normals[:, None]


def _open_sky(scene, points, normals, count, radius, rng, chunk=200_000) -> np.ndarray:
    """Share of the hemisphere above each point that nothing hides within radius."""
    out = np.ones(len(points), dtype=np.float32)
    for k in range(0, len(points), chunk):
        p, n = points[k:k + chunk], normals[k:k + chunk]
        d = _hemisphere(n, count, rng)
        o = np.broadcast_to((p + n * 2e-3)[:, None], d.shape)
        rays = np.concatenate([o, d], -1).astype(np.float32).reshape(-1, 6)
        t = scene.cast_rays(o3d.core.Tensor(rays))["t_hit"].numpy().reshape(len(p), count)
        near = np.clip(1 - t / radius, 0, 1)
        out[k:k + chunk] = 1 - np.where(np.isfinite(t), near ** 0.5, 0).mean(1)
    return out


def clay(tri: np.ndarray, color=BLUE, size: int = 640, samples: int = 3, azimuth: float = 45.0,
         elevation: float = 30.0, radius: float | None = None, floor: float | None = None, line_px: float = 1.1,
         ao_rays: int = 40, shadow: float = 0.42, seed: int = 0) -> Image.Image:
    """RGBA image (size x size) of triangles (N, 3, 3) in a +Y-up frame. radius: the farthest vertex, which sets the
    scale as in the sketches (None: this mesh's); floor: height of the ground that receives the shadow."""
    tri = np.asarray(tri, dtype=np.float64)
    rng = np.random.default_rng(seed)
    scale = 1.0 / max(2 * (radius or float(np.linalg.norm(tri.reshape(-1, 3), axis=1).max())), 1.0)
    tri = tri * scale
    ground = (tri[..., 1].min() if floor is None else floor * scale) - 1e-4
    eye = camera_location(elevation, azimuth)
    forward = -eye / np.linalg.norm(eye)
    right = np.cross(forward, [0.0, 1.0, 0.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    s = size * samples
    f = 0.5 * s / np.tan(0.5 * YFOV)
    u, v = np.meshgrid(np.arange(s) + 0.5, np.arange(s) + 0.5)
    dirs = ((u - s / 2) / f)[..., None] * right + (-(v - s / 2) / f)[..., None] * up + forward
    rays = np.concatenate([np.broadcast_to(eye, dirs.shape), dirs], -1).astype(np.float32)
    scene = _scene(tri)
    hit = scene.cast_rays(o3d.core.Tensor(rays))
    t = hit["t_hit"].numpy()
    inside = np.isfinite(t)
    rgb, alpha = np.zeros((s, s, 3), np.float32), np.zeros((s, s), np.float32)

    # the mesh
    p = eye + dirs[inside] * t[inside][:, None]
    n = hit["primitive_normals"].numpy()[inside].astype(np.float64)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    n = np.where(((n * dirs[inside]).sum(1) > 0)[:, None], -n, n)  # both sides are drawn, as the app does
    sky = _open_sky(scene, p, n, ao_rays, 0.45, rng)
    key = np.array([0.15, 0.85, 0.50]) @ np.stack([right, up, -forward])
    key /= np.linalg.norm(key)
    fill = np.array([-0.8, 0.25, 0.55]) @ np.stack([right, up, -forward])
    fill /= np.linalg.norm(fill)
    light = (0.66 + 0.36 * np.clip(n @ key, 0, 1) + 0.20 * np.clip(n @ fill, 0, 1)) * (0.50 + 0.50 * sky)
    shade = np.asarray(color)[None] * light[:, None]
    # the triangles' edges: distance of the point from its triangle's sides, in pixels
    ids = hit["primitive_ids"].numpy()[inside].astype(np.int64)
    uv = hit["primitive_uvs"].numpy()[inside].astype(np.float64)
    w = np.stack([1 - uv.sum(1), uv[:, 0], uv[:, 1]], 1)
    e = np.stack([np.linalg.norm(tri[:, 2] - tri[:, 1], axis=1), np.linalg.norm(tri[:, 0] - tri[:, 2], axis=1),
                  np.linalg.norm(tri[:, 1] - tri[:, 0], axis=1)], 1)
    area2 = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    height = area2[:, None] / np.maximum(e, 1e-12)
    px = (w * height[ids]).min(1) * f / t[inside] / samples
    line = np.clip(line_px - px, 0, 1)[:, None] * 0.75
    rgb[inside] = np.clip(shade * (1 - line) + np.asarray(EDGE)[None] * line, 0, 1)
    alpha[inside] = 1

    # the ground's contact shadow
    if shadow > 0:
        down = dirs[..., 1] < -1e-6
        tg = np.where(down, (ground - eye[1]) / np.where(down, dirs[..., 1], -1), np.inf)
        q = eye + dirs * np.where(np.isfinite(tg), tg, 0)[..., None]
        reach = np.abs(tri.reshape(-1, 3)[:, [0, 2]]).max(0) + 0.35
        near = ~inside & down & (np.abs(q[..., 0]) < reach[0]) & (np.abs(q[..., 2]) < reach[1])
        pts = q[near]
        if len(pts):
            open_ = _open_sky(scene, pts, np.broadcast_to([0.0, 1.0, 0.0], pts.shape).copy(), ao_rays, 0.40, rng)
            alpha[near] = np.clip((1 - open_) * shadow * 1.8, 0, 0.6)
    # average of the samples, premultiplied
    pre = np.concatenate([rgb * alpha[..., None], alpha[..., None]], -1)
    pre = pre.reshape(size, samples, size, samples, 4).mean((1, 3))
    a = pre[..., 3:]
    out = np.concatenate([np.where(a > 0, pre[..., :3] / np.maximum(a, 1e-6), 0), a], -1)
    return Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")


def canonical(tri: np.ndarray) -> np.ndarray:
    """Bounding box centred, longest side 1 (the scene objects' local frame, as mesh_io.canonical)."""
    v = np.asarray(tri, dtype=np.float64).reshape(-1, 3)
    lo, hi = v.min(0), v.max(0)
    return ((v - (lo + hi) / 2) / max(float((hi - lo).max()), 1e-9)).reshape(-1, 3, 3)
