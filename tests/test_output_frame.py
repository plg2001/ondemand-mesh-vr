"""The decoders emit vertices in [-0.5, 0.5]; their point encoders see clouds normalised differently.

A vertex at the edge of what the model's training meshes fill along the longest axis must map back onto the input
cloud's bounding box: this is what `output_scale` + `Normalizer.invert` guarantee. MeshAnything V2's meshes fill
[-0.5, 0.5] (its cloud: max |coordinate| 0.9995); FastMesh's fill 95% of it (its cloud: longest side 1.9, and its
generated vertices come out at half of that: ratio 0.49-0.50 on every axis, measured on the scene's objects on
1 Dec 2026, docs/stato_progetto.md 0.7), hence its output_scale 2.
"""
import numpy as np
import pytest

from mesh_wrappers.fastmesh import FastMeshWrapper
from mesh_wrappers.meshanything_v2 import MeshAnythingV2Wrapper


@pytest.mark.parametrize("cls, edge", [(MeshAnythingV2Wrapper, 0.5), (FastMeshWrapper, 0.95 / 2)])
def test_output_frame_maps_to_input_bbox(cls, edge):
    rng = np.random.default_rng(0)
    xyz = (rng.uniform(-1, 1, size=(4096, 3)) * np.array([3.0, 1.0, 0.5]) + np.array([2.0, -1.0, 4.0])).astype(np.float32)
    w = cls.__new__(cls)  # no model needed: only the normalisation conventions
    norm = w.normalizer(xyz)
    lo, hi = xyz.min(0), xyz.max(0)
    axis = int(np.argmax(hi - lo))
    v = np.zeros((2, 3), np.float32)
    v[0, axis], v[1, axis] = edge, -edge  # extremes of what the model fills along the longest axis
    back = norm.invert(v * w.output_scale)
    np.testing.assert_allclose(back[0, axis], hi[axis], rtol=0, atol=2e-3 * (hi - lo)[axis])
    np.testing.assert_allclose(back[1, axis], lo[axis], rtol=0, atol=2e-3 * (hi - lo)[axis])
