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
import sys
import types
from pathlib import Path
from typing import Optional

import numpy as np
import torch

from .loading import CHECKPOINTS, THIRD_PARTY, put_upstream_on_path
from .meshpad import RADIO_CHECKPOINT, MeshPadWrapper, _quiet_build
from .sketch import sketch_tensor

WEIGHTS = CHECKPOINTS / "meshinpainting" / "ss_ctrl"
# generate_meshes.py --sample (not used by default: her reference decoding is greedy)
SAMPLING = {"do_sample": True, "temperature": 0.8, "top_k": 50, "top_p": 0.95}
_ALIAS = "third_party.MeshAnythingV2"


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


class MeshInPaintingWrapper(MeshPadWrapper):
    name = "meshinpainting"
    display_name = "MeshInPainting"
    repo_dirname = "MeshInPainting"
    default_sampling = False  # greedy, her reference decoding
    sketch_attempts = 1       # greedy: another attempt would give the same tokens
    round_fp16 = True

    # ------------------------------------------------------------------ metadata
    def weights_available(self):
        files = [WEIGHTS / "addition.pth", WEIGHTS / "args.yaml", RADIO_CHECKPOINT]
        missing = [str(p) for p in files if not p.exists()]
        if missing:
            return False, "missing " + ", ".join(missing) + " (run models/setup_models.py --models meshinpainting)"
        return True, str(WEIGHTS)

    def repo_available(self) -> bool:
        return all((THIRD_PARTY / d).is_dir() for d in ("MeshInPainting", "MeshAnythingV2", "RADIO"))

    def checkpoint_file(self) -> Path:
        return WEIGHTS / "addition.pth"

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

        return read_args_file(WEIGHTS / "args.yaml")

    def instantiate_meta(self) -> torch.nn.Module:
        from accelerate import init_empty_weights

        MeshPadAdd, _ = self._import_upstream()  # sdpa: no flash-attn shim needed
        args = self._args()
        with self._radio_from_pinned_clone(), init_empty_weights(include_buffers=False), _quiet_build():
            return MeshPadAdd(args)

    def load_speculator(self, args) -> Optional[torch.nn.Module]:
        return None  # her reference model decodes without it (MESHPAD_SPECULATOR is off by default)

    def stage_targets(self):
        m = self.model
        return [("encoder", m.vision_tower, "forward"),
                ("decoder_step", m.transformer.model, "forward"),
                ("detokenize", m, "loop_detokenize")]

    # ------------------------------------------------------------------ generation
    def sketch_image(self, strokes: np.ndarray) -> torch.Tensor:
        return sketch_tensor(strokes, red=True)

    def generate_kwargs(self, sampling: bool) -> dict:
        return dict(SAMPLING) if sampling else {}  # no kwargs = her greedy branch of MeshPadAdd.generate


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
