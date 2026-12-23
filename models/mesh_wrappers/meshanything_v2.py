"""MeshAnything V2 (buaacyw) wrapper — point cloud with normals -> artist-like mesh (<=1600 faces)."""
from __future__ import annotations

from typing import Callable, Optional

import numpy as np
import torch

from . import flash_shim
from .base import GenerationResult, MeshModelWrapper
from .loading import hf_file, pushd, put_upstream_on_path, stream_load_safetensors
from .pieces import strip_triangles
from .pointcloud import normalizer_meshanything
from .progress import Part
from .race import LONGEST, Race, racing
from .surface import covered

HF_REPO = "Yiwen-ntu/meshanythingv2"
COVERED = 0.02  # a point is covered by the mesh within 2% of the object's longest side (the grid's step is 0.8%)


class MeshAnythingV2Wrapper(MeshModelWrapper):
    name = "meshanything"
    display_name = "MeshAnything V2"
    repo_dirname = "MeshAnythingV2"
    spec_file = "meshanything_v2.yaml"
    variants = ("default",)
    weight_parts = (Part("encoder", "Michelangelo encoder", ("point_encoder.",)), Part("decoder", "ShapeOPT decoder"))
    native_points = 8192
    needs_normals = True
    wants_surface = True
    races = True
    downsample = "random"
    pieces = "strips"
    output_scale = 0.9995 / 0.5  # pc max-abs -> 0.9995 (main.py) while the mesh lives in [-0.5, 0.5]
    weights_file: Optional[str] = None  # another checkpoint with the same keys (export_ondevice.py --random-weights)

    def weights_available(self):
        if self.weights_file:
            from pathlib import Path

            ok = Path(self.weights_file).is_file()
            return ok, (self.weights_file if ok else f"{self.weights_file} not found")
        p = hf_file(HF_REPO, "model.safetensors", local_only=True)
        ok = p is not None
        return ok, (p if ok else f"{HF_REPO} not in HF cache (run models/setup_models.py)")

    def normalizer(self, xyz):
        return normalizer_meshanything(xyz)

    def _cls(self):
        flash_shim.neutralize_bettertransformer()
        put_upstream_on_path(self.repo_dir, ("MeshAnything",))
        from MeshAnything.models.meshanything_v2 import MeshAnythingV2  # noqa: E402

        return MeshAnythingV2

    @staticmethod
    def _no_device_move():
        """Upstream ``miche.encode.load_model`` does ``model.to("cuda" if available)``: that breaks
        meta-device construction and would silently put the encoder on the GPU in CPU runs.
        Rebind it (in the module that imported it) to a version that builds the encoder in place."""
        import contextlib
        import sys

        @contextlib.contextmanager
        def ctx():
            enc = sys.modules["MeshAnything.miche.encode"]
            host = sys.modules["MeshAnything.models.meshanything_v2"]

            def load_model(ckpt_path=None):
                cfg = enc.OmegaConf.load("MeshAnything/miche/shapevae-256.yaml")
                cfg = cfg.model if hasattr(cfg, "model") else cfg
                return enc.instantiate_from_config(cfg, ckpt_path=ckpt_path).eval()

            original = host.load_model
            host.load_model = load_model
            try:
                yield
            finally:
                host.load_model = original

        return ctx()

    def instantiate_meta(self):
        from accelerate import init_empty_weights

        cls = self._cls()
        with pushd(self.repo_dir), self._no_device_move(), init_empty_weights(include_buffers=False):
            return cls()

    def load(self) -> dict:
        from accelerate import init_empty_weights

        cls = self._cls()
        with pushd(self.repo_dir), self._no_device_move(), init_empty_weights(include_buffers=False):
            model = cls()  # reads MeshAnything/miche/shapevae-256.yaml (relative path)
        path = self.weights_file or hf_file(HF_REPO, "model.safetensors")
        # tied embeddings: the HF checkpoint stores only lm_head.weight
        info = stream_load_safetensors(model, path, self.device, self.weight_dtype(), aliases={
            "transformer.model.decoder.embed_tokens.weight": "transformer.lm_head.weight"}, parts=self.weight_parts)
        model.eval()
        self.model = model
        return info

    def load_encoder(self, model=None) -> dict:
        """The point encoder without the decoder, which runs elsewhere (race_passes.py): conditions() works, generate() does
        not. model: instantiate_meta()'s, when there is one already (it loses its decoder)."""
        model = model if model is not None else self.instantiate_meta()
        del model.transformer
        path = self.weights_file or hf_file(HF_REPO, "model.safetensors")
        info = stream_load_safetensors(model, path, self.device, self.weight_dtype(), parts=(Part("encoder", "Michelangelo encoder"),))
        model.eval()
        self.model = model
        return info

    def stage_targets(self):
        m = self.model
        return [("encoder", m.point_encoder, "encode_latents"),
                ("decoder_step", m.transformer.model.decoder, "forward"),
                ("detokenize", m, "adjacent_detokenize")]

    def encoder_calls(self):
        m = self.model
        return [(m.point_encoder, "encode_latents"), (m, "process_point_feature")]

    def conditions(self, xyz, normals) -> torch.Tensor:
        """What the decoder starts from, a sequence per sample: (samples, 257, 1024)."""
        m = self.model
        with torch.no_grad(), self.autocast():
            return m.process_point_feature(m.point_encoder.encode_latents(self.cloud_tensor(xyz, normals)))

    def encode(self, xyz, normals) -> None:
        self.conditions(xyz, normals)

    def covers(self, sent: np.ndarray) -> Callable[[list], float]:
        """For the race: the share of these points (normalised) that the mesh of a sequence's tokens covers."""
        within = COVERED * float(np.ptp(sent, axis=0).max())
        return lambda ids: covered(strip_triangles(ids) * self.output_scale, sent, within)

    def generate(self, xyz, normals, max_new_tokens: Optional[int], seed: int, sent=None, until=None) -> GenerationResult:
        """xyz, normals: (8192, 3). Or (samples, 8192, 3) with ``sent``, the points the client sent in the same frame: the
        samples are generated together and the first that ends and covers those points is the mesh; nobody has by ``until``
        (time.perf_counter()) or after race.LONGEST passes: the one that covers most, as it is (race.py)."""
        m = self.model
        torch.manual_seed(seed)
        full = int(m.n_max_triangles * m.face_per_token * m.max_seq_ratio + 3 + m.cond_length)
        m.max_length = full if not max_new_tokens else min(full, m.cond_length + int(max_new_tokens))
        extra = {"max_new_tokens": m.max_length - m.cond_length}
        if sent is None:
            with self.autocast():
                out = m(self.cloud_tensor(xyz, normals), sampling=False)  # greedy, as main.py default
            return GenerationResult(triangles=out[0].float().cpu().numpy(), n_tokens=-1, truncated=False,  # (nf, 3, 3), NaN padding
                                    extra=extra)
        race = Race(self.covers(sent), m.eos_token_id, LONGEST if len(xyz) > 1 else None, until)
        with racing(m.transformer, race), self.autocast():
            out = m(self.cloud_tensor(xyz, normals), sampling=False)
        best = race.best()
        extra.update(n_tokens=race.tokens(best), sample=best)
        return GenerationResult(triangles=out[best].float().cpu().numpy(), n_tokens=race.tokens(best),
                                truncated=not race.ended(best), extra=extra)
