"""MeshInPainting from point clouds (spec_point_cloud_cong, `meshinpainting_pc`): registry, pinned weights, input
normalisation, spec, architecture on the meta device, generate(). No weights loaded, no GPU. Its agreement with the
author's own pipeline needs the weights: models/check_meshinpainting_pc.py."""
import json
import os
import sys

import numpy as np
import pytest

import setup_models
from mesh_wrappers.loading import LOCK_FILE, THIRD_PARTY, count_parameters


def _repos_cloned():
    return all((THIRD_PARTY / d).is_dir() for d in ("MeshInPainting", "MeshAnythingV2", "fms-extras-upstream",
                                                     "foundation-model-stack-upstream"))


def test_registry_knows_the_point_cloud_model():
    from mesh_wrappers.registry import MODEL_NAMES, get_wrapper_class

    assert "meshinpainting_pc" in MODEL_NAMES
    cls = get_wrapper_class("mip_pc")
    assert cls.name == "meshinpainting_pc" and cls.input_kind == "points"
    assert cls.native_points == 8192 and cls.needs_normals
    assert cls.default_sampling is False
    assert cls.output_scale == pytest.approx(1.999)  # cloud's longest side 1.999, her meshes' longest side 1


def test_repositories_and_weights_are_declared():
    needed = setup_models.MODEL_REPOS["meshinpainting_pc"]
    assert set(needed) == {"meshinpainting", "meshanything", "fms_mip", "fms_extras_mip"}  # no RADIO
    assert set(setup_models.MESHINPAINTING_PC_GDRIVE) == {"addition.pth", "args.yaml", "speculator.pth"}
    lock = json.loads(LOCK_FILE.read_text(encoding="utf-8"))
    for name in setup_models.MESHINPAINTING_PC_GDRIVE:
        entry = lock["weights"][f"meshinpainting/spec_point_cloud_cong/{name}"]
        assert len(entry["sha256"]) == 64


def test_input_is_normalised_as_in_her_training():
    """Her meshpad/models/point_encoder.point_cloud_from_mesh: bbox centre, largest |coordinate| 0.9995."""
    from mesh_wrappers.registry import get_wrapper_class

    xyz = np.random.default_rng(0).uniform([-1, 0, 2], [3, 1, 3], size=(500, 3)).astype(np.float32)
    out = get_wrapper_class("meshinpainting_pc")().normalizer(xyz).apply(xyz)
    assert np.abs(out).max() == pytest.approx(0.9995, abs=1e-5)
    np.testing.assert_allclose(out.max(0) + out.min(0), 0.0, atol=1e-5)


def test_spec_counts_the_llama_key_value_cache():
    from benchmarks.flops import estimate_workload
    from mesh_wrappers.registry import get_wrapper_class

    spec = get_wrapper_class("meshinpainting_pc")().spec()
    work = estimate_workload(spec, n_faces=300)
    assert work.cond_tokens == 257
    assert work.kv_bytes_per_token["fp16"] == 2 * 30 * 192 * 2  # 30 layers, 3 key-value heads of 64


@pytest.mark.skipif(not _repos_cloned(), reason="repositories not cloned")
def test_architecture_on_meta():
    from mesh_wrappers.registry import get_wrapper_class

    w = get_wrapper_class("meshinpainting_pc")()
    if not (w.weights_dir / "args.yaml").exists():
        pytest.skip("weights not downloaded (args.yaml holds the architecture)")
    model = w.instantiate_meta()
    assert not hasattr(model, "vision_tower")  # RADIO is never built
    assert count_parameters(model.point_encoder) == 185249409  # MeshAnything V2's encoder
    assert model.cond_length == 257 and model.cond_proj.in_features == 1536


def test_generate_sends_xyz_and_normals_and_reports_the_tokens():
    import torch

    from mesh_wrappers.meshinpainting_pc import MeshInPaintingPCWrapper

    seen = {}

    class Model:
        pad_id, cond_length, face_per_token, max_seq_ratio = -1, 257, 9, 0.7

        class args:
            gen_n_max_triangles = 1600

        def generate(self, data, speculator=None, **kwargs):
            seen.update(data=dict(data), env=os.environ.get("MESHPAD_SPECULATOR"), kwargs=kwargs,
                        length=self.max_generation_length)
            data["gen_sequence"] = torch.tensor([[1, 2, 3, 4, 5, -1, -1]])
            return torch.zeros(1, 4, 3, 3) + torch.arange(36.0).reshape(1, 4, 3, 3)

    w = MeshInPaintingPCWrapper()
    w.model, w.speculator = Model(), object()
    xyz = np.zeros((8192, 3), np.float32)
    normals = np.ones((8192, 3), np.float32)
    old = os.environ.get("MESHPAD_SPECULATOR")
    res = w.generate(xyz, normals, max_new_tokens=100, seed=0)

    assert seen["data"]["point_cloud"].shape == (1, 8192, 6)
    assert seen["data"]["point_cloud"][0, 0].tolist() == [0, 0, 0, 1, 1, 1]
    assert seen["data"]["image"].shape[0] == 1  # her generate() takes the batch size from data["image"]
    assert seen["env"] == "1" and seen["length"] == 257 + 100
    assert os.environ.get("MESHPAD_SPECULATOR") == old  # restored
    assert res.n_tokens == 5 and res.extra["n_tokens"] == 5 and res.triangles.shape == (4, 3, 3)

    # her training stops sequences at args.yaml's max_token: a longer one has lost its way, it is cut there
    w.longest = lambda: 1790
    for asked, cut in ((None, 1790), (20000, 1790), (1000, 1000)):
        w.generate(xyz, normals, max_new_tokens=asked, seed=0)
        assert seen["length"] == 257 + cut


def test_the_longest_sequence_is_her_trainings(tmp_path, monkeypatch):
    import mesh_wrappers.meshinpainting_pc as pc

    w = pc.MeshInPaintingPCWrapper()
    monkeypatch.setattr(pc, "WEIGHTS_ROOT", tmp_path)
    (tmp_path / w.variant).mkdir()
    assert w.longest() == pc.LONGEST                       # no args.yaml: the default
    (tmp_path / w.variant / "args.yaml").write_text("max_token: 1234\ncond_mode: point_cloud\n", encoding="utf-8")
    assert w.longest() == 1234
