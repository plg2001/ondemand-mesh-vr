"""MeshInPainting (Claudia's MeshPad fork) integration: pinned code, input, import isolation, architecture on the meta
device (no weights loaded, no GPU). Its agreement with her own pipeline needs the weights: models/check_meshinpainting.py."""
import json
import sys

import numpy as np
import pytest

import setup_models
from mesh_wrappers.loading import LOCK_FILE, count_parameters


def test_meshinpainting_repositories_are_known_and_pinned():
    needed = setup_models.MODEL_REPOS["meshinpainting"]
    assert set(needed) == {"meshinpainting", "meshanything", "radio", "fms_mip", "fms_extras_mip"}
    lock = json.loads(LOCK_FILE.read_text(encoding="utf-8"))
    for key in needed:
        assert len(lock["repos"][key]["commit"]) == 40
    files = setup_models.MESHINPAINTING_GDRIVE
    assert set(files["ss_ctrl"]) == {"addition.pth", "args.yaml"}  # greedy, no speculator
    assert set(files["spec_long"]) == {"addition.pth", "args.yaml", "speculator.pth"}  # joint speculator


def test_registry_knows_meshinpainting():
    from mesh_wrappers.registry import MODEL_NAMES, get_wrapper_class

    assert "meshinpainting" in MODEL_NAMES
    cls = get_wrapper_class("mip")
    assert cls.name == "meshinpainting" and cls.input_kind == "sketch"
    assert cls.default_sampling is False and cls.sketch_attempts == 1  # greedy: one attempt is enough


def test_red_strokes_as_in_her_training_data():
    from mesh_wrappers.sketch import sketch_tensor

    strokes = np.zeros((224, 224), bool)
    strokes[50:60, 20:200] = True
    black, red = sketch_tensor(strokes).numpy(), sketch_tensor(strokes, red=True).numpy()
    assert black.shape == red.shape == (1, 3, 224, 224)
    assert np.all(red[:, 0] == 1.0)  # red channel 1 everywhere: the strokes look red on white
    np.testing.assert_array_equal(red[:, 1:], black[:, 1:])
    assert black[0, 0, 55, 100] == 0.0 and black[0, 0, 0, 0] == 1.0


def test_meshanything_alias_is_the_same_module():
    from mesh_wrappers.loading import THIRD_PARTY
    from mesh_wrappers.meshinpainting import _alias_meshanything

    if not (THIRD_PARTY / "MeshAnythingV2").is_dir():
        pytest.skip("MeshAnythingV2 not cloned")
    _alias_meshanything()
    import third_party.MeshAnythingV2.meshanything_train.models.single_gpt as theirs  # noqa: E402  her import path

    assert theirs is sys.modules["meshanything_train.models.single_gpt"]  # not imported twice


class _GreedySketchWrapper:
    """Stands in for MeshInPaintingWrapper: greedy, its only sequence fails to decode."""
    name, display_name, input_kind, sketch_attempts = "meshinpainting", "MeshInPainting", "sketch", 1

    def __init__(self):
        self.seeds = []

    def generate_sketch(self, strokes, max_new_tokens, seed):
        from mesh_wrappers.base import GenerationResult

        self.seeds.append(seed)
        return GenerationResult(triangles=None, n_tokens=40, extra={"detokenize_error": True})


def test_sketch_backend_tries_a_greedy_model_once():
    import torch

    from benchmarks.profiler import StageTimer
    from edge.reconstruction import ModelBackend, ReconstructionError

    backend = ModelBackend.__new__(ModelBackend)
    wrapper = _GreedySketchWrapper()
    backend.wrapper, backend.input_kind, backend._torch = wrapper, "sketch", torch
    backend.device, backend.time_budget_s, backend.max_new_tokens = "cpu", None, None
    backend.timer = StageTimer("cpu")
    backend.keep, backend.kept, backend._first_try = False, None, {}  # the encoder at each request: the fake has none
    backend._init_encodings()
    with pytest.raises(ReconstructionError) as e:
        backend.reconstruct_sketch(np.ones((224, 224), bool), seed=3)
    assert wrapper.seeds == [3] and "1 attempts" in str(e.value)


def _installed(wrapper_cls) -> bool:
    from mesh_wrappers.meshpad import RADIO_CHECKPOINT

    w = wrapper_cls()
    return w.repo_available() and RADIO_CHECKPOINT.exists()


def test_meshinpainting_architecture_on_meta_device():
    from mesh_wrappers.meshinpainting import WEIGHTS, MeshInPaintingWrapper

    if not (_installed(MeshInPaintingWrapper) and (WEIGHTS / "args.yaml").exists()):
        pytest.skip("MeshInPainting not installed (python models/setup_models.py --models meshinpainting)")
    model = MeshInPaintingWrapper().instantiate_meta()
    assert all(p.device.type == "meta" for p in model.parameters())
    assert 640e6 < count_parameters(model.vision_tower) < 660e6  # the same RADIO v2.5-H as MeshPad
    assert 150e6 < count_parameters(model.transformer) < 152e6  # her Llama decoder (MeshPad's OPT: ~320M)
    cfg = model.transformer.config
    assert (cfg.model_type, cfg.num_hidden_layers, cfg.hidden_size, cfg.num_attention_heads,
            cfg.num_key_value_heads, cfg.vocab_size) == ("shape_llama", 30, 768, 12, 3, 132)
    assert model.cond_length == 199 and model.transformer.token_embed_positions.num_embeddings == 16


def test_meshpad_and_meshinpainting_in_one_process():
    """Both have a top-level package called "meshpad": each wrapper must build its own network."""
    from mesh_wrappers.loading import hf_file
    from mesh_wrappers.meshinpainting import WEIGHTS as MIP_WEIGHTS
    from mesh_wrappers.meshinpainting import MeshInPaintingWrapper
    from mesh_wrappers.meshpad import WEIGHTS as MP_WEIGHTS
    from mesh_wrappers.meshpad import MeshPadWrapper

    if not (_installed(MeshInPaintingWrapper) and _installed(MeshPadWrapper) and (MIP_WEIGHTS / "args.yaml").exists()
            and (MP_WEIGHTS / "args.yaml").exists() and hf_file("facebook/opt-350m", "config.json", local_only=True)):
        pytest.skip("MeshPad and MeshInPainting not both installed")
    kinds = [type(w().instantiate_meta().transformer).__name__
             for w in (MeshInPaintingWrapper, MeshPadWrapper, MeshInPaintingWrapper)]
    assert kinds[0] == kinds[2] == "ShapeLlama" and kinds[1] != "ShapeLlama"


def test_spec_long_uses_ibm_speculator():
    """spec_long was trained with --joint_speculator: its speculator comes from IBM's fms-extras at her README's
    commit (MeshPad's fork stores the projections differently), and loads strictly."""
    from mesh_wrappers.meshinpainting import FMS, FMS_EXTRAS, MeshInPaintingWrapper

    w = MeshInPaintingWrapper(variant="spec_long")
    if not (w.weights_available()[0] and FMS.is_dir() and FMS_EXTRAS.is_dir()):
        pytest.skip("spec_long not installed (python models/setup_models.py --models meshinpainting)")
    assert w.uses_speculator and not MeshInPaintingWrapper(variant="ss_ctrl").uses_speculator
    import argparse

    spec = w.load_speculator(argparse.Namespace(hidden_size=768, n_discrete_size=128))
    assert 20e6 < sum(p.numel() for p in spec.parameters()) < 21e6


def test_each_model_gets_its_own_speculator_class():
    """MeshInPainting's MLPSpeculator is IBM's (third_party/fms-extras-upstream), MeshPad's the authors' fork
    (third_party/fms-extras): loaded in one process, each wrapper must import its own (the folder names share a
    prefix, which once kept the wrong one)."""
    from mesh_wrappers.loading import THIRD_PARTY
    from mesh_wrappers.meshinpainting import FMS, FMS_EXTRAS, _alias_fms_extras
    from mesh_wrappers.meshpad import MeshPadWrapper

    if not (FMS.is_dir() and FMS_EXTRAS.is_dir() and (THIRD_PARTY / "fms-extras").is_dir()
            and MeshPadWrapper().repo_available()):
        pytest.skip("MeshPad's and MeshInPainting's fms-extras not both cloned")
    import inspect
    from pathlib import Path

    ibm = _alias_fms_extras()
    assert Path(inspect.getfile(ibm)).is_relative_to(FMS_EXTRAS)
    _, fork = MeshPadWrapper()._import_upstream()
    assert Path(inspect.getfile(fork)).is_relative_to(THIRD_PARTY / "fms-extras")
    assert Path(inspect.getfile(_alias_fms_extras())).is_relative_to(FMS_EXTRAS)
