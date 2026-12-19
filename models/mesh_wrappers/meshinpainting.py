"""MeshInPainting (Allyjuke96/MeshInPainting, Claudia's model) wrapper: sketch image -> mesh, reference model `ss_ctrl`.

A fork of MeshPad (same starting commit as ours): the same frozen RADIO v2.5-H turns the 224x224 sketch into 199
condition tokens (projections + a LayerNorm `vision_norm`), and a new decoder generates MeshAnything V2's tokens
(128 bins, the same detokenisation): `ShapeLlama`, a transformers Llama (hidden 768, 30 layers, MLP 1536, 12 heads /
3 key-value heads, attention and MLP biases, rotary positions; ~151M parameters) with MeshPad's face-id embedding,
16 categories (`face_ids_from_sequence`). Generation is greedy without speculator, as her generate_meshes.py: the same
sketch always gives the same mesh. Trained on ~1000 meshes of at most 300 faces (ShapeNet classes).

Everything runs her code (classes, generate(), loop_detokenize); the adaptations are the ones of MeshPadWrapper
(RADIO from the pinned clone, the network built on the meta device and filled from addition.pth part by part, RADIO
on the CPU when the GPU is small) plus:
* her base.py imports ``third_party.MeshAnythingV2.meshanything_train...`` (her submodule): those names are aliases of
  the modules of our pinned MeshAnythingV2 clone (same commit), so nothing is imported twice;
* her loader (auto_load_model.load_add_model) does ``model.half()`` and generate_meshes.py ``model.float()``: every
  weight and buffer goes through fp16 here too (round_fp16), so fp32 runs compute exactly what hers do;
* the sketch's strokes are red (channel R all 1), as her training data for a generation from scratch
  (engine_addition.postprocess_data_dict) and the MeshPad demo's "Make Strokes Red";
* on a GPU in fp16 the linear layers are fp16 and the residual stream, norms, biases and embeddings fp32 (her run:
  fp32 weights under bf16 autocast, which a GT 1030 cannot do);
* peft (imported by her loader, unused with ``lora: false``) is not needed: her loader is not imported.
"""
from __future__ import annotations

import contextlib
import importlib
import os
import sys
import types
from pathlib import Path
from typing import Optional

import numpy as np
import torch

from .loading import CHECKPOINTS, THIRD_PARTY, bare_package, put_upstream_on_path
from .meshpad import RADIO_CHECKPOINT, MeshPadWrapper, _quiet_build
from .progress import Part
from .sketch import sketch_tensor

WEIGHTS_ROOT = CHECKPOINTS / "meshinpainting"
WEIGHTS = WEIGHTS_ROOT / "ss_ctrl"  # the reference model (her README)
# spec_long (3 Dec): the same network trained with --joint_speculator (500 epochs, sequences up to 1800 tokens): the
# decoder head was never trained on y and z, which come from its speculator (her validate_checkpoint.py and
# profile_resources.py set MESHPAD_SPECULATOR=1 and pass speculator.pth for such runs).
VARIANTS = ("spec_long", "ss_ctrl")  # the first is the default (3 Dec: spec_long, as fast again at the same accuracy)
# generate_meshes.py --sample (not used by default: her reference decoding is greedy)
SAMPLING = {"do_sample": True, "temperature": 0.8, "top_k": 50, "top_p": 0.95}
_ALIAS = "third_party.MeshAnythingV2"
_FMS_ALIAS = "third_party.fms_extras"  # her load_speculator: third_party.fms_extras.fms_extras...


def _alias_meshanything() -> None:
    """``third_party.MeshAnythingV2.meshanything_train.models.single_gpt`` -> our ``meshanything_train`` modules."""
    put_upstream_on_path(THIRD_PARTY / "MeshAnythingV2")
    importlib.import_module("meshanything_train.models.single_gpt")
    for name, path in (("third_party", THIRD_PARTY), (_ALIAS, THIRD_PARTY / "MeshAnythingV2")):
        if name not in sys.modules:
            pkg = types.ModuleType(name)
            pkg.__path__ = [str(path)]
            sys.modules[name] = pkg
    for sub in ("meshanything_train", "meshanything_train.models", "meshanything_train.models.single_gpt"):
        sys.modules[f"{_ALIAS}.{sub}"] = sys.modules[sub]


FMS_EXTRAS = THIRD_PARTY / "fms-extras-upstream"  # IBM's fms-extras at her README's commit (MeshPad uses a fork)
FMS = THIRD_PARTY / "foundation-model-stack-upstream"  # IBM's foundation-model-stack at her README's commit


def _alias_fms_extras():
    """IBM's MLPSpeculator at the commits of her README (the fork MeshPad uses has another projection layout), also
    under her import path ``third_party.fms_extras.fms_extras.models.speculator``.

    speculator.py ends by registering an "hf" checkpoint adapter with fms's older interface (a function), which
    foundation-model-stack at the README's commit no longer accepts (it wants a list of step names): that registration
    only serves fms's model loader, never used here, so it is skipped while the module is imported."""
    bare_package("fms", FMS / "fms")  # skip fms/__init__.py (it needs an installed ibm-fms package)
    put_upstream_on_path(FMS_EXTRAS, ("fms_extras",))
    if "fms_extras.models.speculator" not in sys.modules:
        serialization = importlib.import_module("fms.utils.serialization")
        real = serialization.register_adapter
        serialization.register_adapter = lambda architecture, source, steps: (
            None if callable(steps) else real(architecture, source, steps))
        try:
            importlib.import_module("fms_extras.models.speculator")
        finally:
            serialization.register_adapter = real
    pkg = types.ModuleType(_FMS_ALIAS)
    pkg.__path__ = [str(FMS_EXTRAS)]
    sys.modules[_FMS_ALIAS] = pkg
    for sub in ("fms_extras", "fms_extras.models", "fms_extras.models.speculator"):
        sys.modules[f"{_FMS_ALIAS}.{sub}"] = sys.modules[sub]
    return sys.modules["fms_extras.models.speculator"].MLPSpeculator


class MeshInPaintingWrapper(MeshPadWrapper):
    name = "meshinpainting"
    display_name = "MeshInPainting"
    repo_dirname = "MeshInPainting"
    default_sampling = False  # greedy, her reference decoding
    sketch_attempts = 1       # greedy: another attempt would give the same tokens
    round_fp16 = True
    variants = VARIANTS
    weight_parts = (Part("encoder", "RADIO v2.5-H", ("vision_tower.",)), Part("decoder", "ShapeLlama decoder"))

    @property
    def weights_dir(self) -> Path:
        return WEIGHTS_ROOT / self.variant

    @property
    def uses_speculator(self) -> bool:
        import yaml

        path = self.weights_dir / "args.yaml"
        return path.exists() and bool((yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("joint_speculator"))

    # ------------------------------------------------------------------ metadata
    def weights_available(self):
        w = self.weights_dir
        files = [w / "addition.pth", w / "args.yaml", RADIO_CHECKPOINT] + ([w / "speculator.pth"] if self.uses_speculator else [])
        missing = [str(p) for p in files if not p.exists()]
        if missing:
            return False, ("missing " + ", ".join(missing) + " (run models/setup_models.py --models meshinpainting "
                           f"--meshinpainting-variants {self.variant})")
        return True, str(self.weights_dir)

    def repo_available(self) -> bool:
        need = ("MeshInPainting", "MeshAnythingV2", "RADIO") + (("fms-extras-upstream", "foundation-model-stack-upstream")
                                                                if self.uses_speculator else ())
        return all((THIRD_PARTY / d).is_dir() for d in need)

    def checkpoint_file(self) -> Path:
        return self.weights_dir / "addition.pth"

    def keep_fp32(self, key: str, t: torch.Tensor) -> bool:
        return t.dim() <= 1 or "embed" in key  # norms, biases, token / face-id embeddings

    # ------------------------------------------------------------------ upstream code
    def _import_upstream(self):
        _alias_meshanything()
        put_upstream_on_path(self.repo_dir, ("meshpad",))
        from meshpad.models.meshpad_addition import MeshPadAdd

        return MeshPadAdd, None

    def _args(self):
        from meshpad.utils.checkpoint_config import read_args_file  # her reader (legacy field names)

        return read_args_file(self.weights_dir / "args.yaml")

    def instantiate_meta(self) -> torch.nn.Module:
        from accelerate import init_empty_weights

        MeshPadAdd, _ = self._import_upstream()  # sdpa: no flash-attn shim needed
        args = self._args()
        with self._radio_from_pinned_clone(), init_empty_weights(include_buffers=False), _quiet_build():
            return MeshPadAdd(args)

    def load_speculator(self, args) -> Optional[torch.nn.Module]:
        """ss_ctrl decodes without it; a --joint_speculator model needs it (her load_speculator: fp32 values)."""
        if not self.uses_speculator:
            return None
        MLPSpeculator = _alias_fms_extras()
        spec = MLPSpeculator(emb_dim=getattr(args, "hidden_size", 768) * 4, inner_dim=0,
                             vocab_size=args.n_discrete_size + 4, n_predict=2, tie_weights=False, scale_input=False)
        self._tell_speculator(self.weights_dir / "speculator.pth", spec, "fp32")
        spec.load_state_dict(torch.load(self.weights_dir / "speculator.pth", map_location="cpu", weights_only=True))
        return spec.to(self.device, torch.float32).eval()

    def stage_targets(self):
        m = self.model
        return [("encoder", m.vision_tower, "forward"),
                ("decoder_step", m.transformer.model, "forward"),
                ("detokenize", m, "loop_detokenize")]

    # ------------------------------------------------------------------ generation
    def sketch_image(self, strokes: np.ndarray) -> torch.Tensor:
        return sketch_tensor(strokes, red=True)

    def generate_kwargs(self, sampling: bool) -> dict:
        # no extra kwargs = her greedy branch of MeshPadAdd.generate; speculator is its own parameter
        return {"speculator": self.speculator, **(dict(SAMPLING) if sampling else {})}

    def _run(self, condition, max_new_tokens, seed, sampling):
        """Her _sample uses a speculator only with MESHPAD_SPECULATOR=1 (read at every call)."""
        old = os.environ.get("MESHPAD_SPECULATOR")
        os.environ["MESHPAD_SPECULATOR"] = "1" if self.speculator is not None else "0"
        try:
            return super()._run(condition, max_new_tokens, seed, sampling)
        finally:
            if old is None:
                os.environ.pop("MESHPAD_SPECULATOR", None)
            else:
                os.environ["MESHPAD_SPECULATOR"] = old


@contextlib.contextmanager
def original_loader():
    """Her own loader (meshpad.utils.auto_load_model) importable without peft, which it only needs for LoRA
    checkpoints: for the comparison with the original pipeline (models/check_meshinpainting.py)."""
    stub = "peft" not in sys.modules
    if stub:
        peft = types.ModuleType("peft")
        for n in ("get_peft_model", "LoraConfig", "prepare_model_for_kbit_training"):
            setattr(peft, n, None)
        sys.modules["peft"] = peft
    try:
        yield
    finally:
        if stub:
            sys.modules.pop("peft", None)
