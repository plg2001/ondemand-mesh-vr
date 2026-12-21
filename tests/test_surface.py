"""The sparse points the headset keeps, made into what MeshAnything V2 was trained on (mesh_wrappers/surface.py): 8192 points
spread evenly on the surface, each with the surface's normal. Its authors' main.py refuses fewer points and their README wants
the normals; until 20 December 2026 the server repeated the points and estimated each normal from its neighbours, which mixes
the two faces of a thin board."""
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial import cKDTree

from mesh_wrappers import surface
from mesh_wrappers.pointcloud import estimate_normals
from mesh_wrappers.registry import get_wrapper_class

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "data" / "inputs"))
from generate_pointclouds import canonicalise, load_source, sample  # noqa: E402

COS30 = np.cos(np.radians(30))


def shape(name, seed=5):
    """The headset's points of a shape, their true normals, and a dense cloud of its surface with the normals."""
    mesh, _ = canonicalise(load_source(name))
    return (*sample(mesh, 2048, seed), *sample(mesh, 40000, seed + 1))


def board(n=2048, size=(1.0, 0.03, 0.4), seed=0):
    """Points spread on a thin board centred in the origin, with their normals."""
    rng, size = np.random.default_rng(seed), np.asarray(size)
    areas = np.repeat([size[1] * size[2], size[0] * size[2], size[0] * size[1]], 2)
    face = rng.choice(6, n, p=areas / areas.sum())
    xyz, normals = rng.uniform(-0.5, 0.5, (n, 3)) * size, np.zeros((n, 3))
    axis, side = face // 2, np.where(face % 2, 1.0, -1.0)
    xyz[np.arange(n), axis] = side * size[axis] / 2
    normals[np.arange(n), axis] = side
    return xyz.astype(np.float32), normals.astype(np.float32), areas / areas.sum()


def right(points, normals, dense, dense_normals):
    """Share of the points whose normal is the surface's there (on an edge, that of either face)."""
    near = cKDTree(dense).query(points, k=8)[1]
    return float((np.einsum("nkc,nc->nk", dense_normals[near], normals) > COS30).any(1).mean())


# shelves, a table top, a screen a few centimetres thick, a desk with drawers, and the simplest solid
@pytest.mark.parametrize("name, share", [("kenney_bookcaseOpen", 0.97), ("kenney_table", 0.97), ("kenney_computerScreen", 0.97),
                                         ("kenney_desk", 0.90), ("box", 0.99)])
def test_every_point_has_the_normal_of_its_face(name, share):
    xyz, _, dense, dense_normals = shape(name)
    made = surface.surface_cloud(xyz)
    assert made.xyz.shape == made.normals.shape == (8192, 3)
    assert made.xyz.dtype == made.normals.dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(made.normals, axis=1), 1.0, atol=1e-5)
    now, before = (right(p, n, dense, dense_normals) for p, n in ((made.xyz, made.normals), (xyz, estimate_normals(xyz))))
    assert now > share and now > before


def test_the_two_sides_of_a_thin_board_each_with_its_share_of_points():
    xyz, _, areas = board()
    made = surface.surface_cloud(xyz)
    assert (np.abs(made.normals).max(1) > 0.9999).all()  # exact: no normal bent between two faces
    for face, area in enumerate(areas):
        axis, side = face // 2, 1 if face % 2 else -1
        on = made.normals[:, axis] * side > 0.9999
        assert on.mean() == pytest.approx(area, abs=0.02)
        assert (made.xyz[on, axis] * side > 0).all()     # outwards, on its own side of the board


def test_the_points_are_different_ones_spread_on_the_surface():
    xyz, _, dense, _ = shape("kenney_bookcaseOpen")
    made = surface.surface_cloud(xyz)
    assert len(np.unique(made.xyz, axis=0)) > 8000
    assert np.quantile(cKDTree(dense).query(made.xyz)[0], 0.99) < 0.012  # the dense cloud's own spacing is about half of it
    empty = [np.quantile(cKDTree(c).query(dense)[0], 0.95) for c in (made.xyz, xyz)]
    assert empty[0] < 0.8 * empty[1]


def test_the_same_cloud_gives_the_same_points_wherever_and_however_big_it_is():
    xyz, _, dense, dense_normals = shape("kenney_table")
    a, b = surface.surface_cloud(xyz), surface.surface_cloud(xyz.copy())
    assert np.array_equal(a.xyz, b.xyz) and np.array_equal(a.normals, b.normals)
    assert not np.array_equal(a.xyz, surface.surface_cloud(xyz, seed=1).xyz)
    far = surface.surface_cloud(xyz * 40 + np.array([3, -2, 10], np.float32))
    assert right((far.xyz - [3, -2, 10]) / 40, far.normals, dense, dense_normals) > 0.97


def test_any_number_of_points_may_be_asked_for():
    xyz, _, _ = board()
    for n in (64, 2048, 16384):
        made = surface.surface_cloud(xyz, target=n)
        assert made.xyz.shape == (n, 3) and (np.abs(made.normals).max(1) > 0.9999).all()


@pytest.mark.parametrize("name", ["sphere", "capsule"])
def test_curved_shapes_are_left_to_the_estimate(name):
    assert surface.surface_cloud(shape(name)[0]) is None


def test_a_noisy_scan_is_left_to_the_estimate():
    xyz, _, _, _ = shape("kenney_table")
    assert surface.surface_cloud(xyz + np.random.default_rng(0).normal(0, 0.005, xyz.shape).astype(np.float32)) is None


@pytest.mark.parametrize("xyz", [np.zeros((2048, 3)), np.linspace([0, 0, 0], [1, 1, 1], 2048), np.eye(3),
                                 np.random.default_rng(0).uniform(size=(150, 3)), np.random.default_rng(0).uniform(size=(2048, 3))],
                         ids=["one point", "a line", "three points", "a few points", "a solid block"])
def test_clouds_without_faces_are_left_to_the_estimate(xyz):
    assert surface.surface_cloud(xyz.astype(np.float32)) is None


def test_who_asks_for_it_and_who_races():
    """MeshInPainting from points takes the same encoder's input; her generate() makes one object at a time."""
    wants = {name: (get_wrapper_class(name).wants_surface, get_wrapper_class(name).races)
             for name in ("meshanything", "meshinpainting_pc", "fastmesh", "treemeshgpt")}
    assert wants == {"meshanything": (True, True), "meshinpainting_pc": (True, False), "fastmesh": (False, False),
                     "treemeshgpt": (False, False)}
