"""MeshInPainting from point clouds (`spec_point_cloud_cong`, her README of 9 Dec): points + normals -> mesh.

Her decoder and joint speculator (as `spec_long`) conditioned on MeshAnything V2's frozen point-cloud encoder instead of
RADIO (args.yaml ``cond_mode: point_cloud``): 8192 points with normals -> 257 condition tokens. Same code as the sketch
model (third_party/MeshInPainting, same commit); everything runs her classes and generate(). Adaptations, besides the ones
of MeshInPaintingWrapper:
* her load_point_encoder builds MeshAnything V2's encoder from her submodule folder (empty in our clone) and fills it
  from ``external_weights/point_encoder_ma2.pth``: here it is built in our pinned MeshAnythingV2 clone, empty, and
  filled from addition.pth, which holds the same tensors; RADIO is never built (her code skips it);
* her generate() reads the batch size from ``data_dict["image"]`` also for point clouds: a one-row placeholder.

Input frame as her training (meshpad/models/point_encoder.point_cloud_from_mesh): bbox centred, largest |coordinate|
0.9995, 8192 points sampled from the mesh with its face normals. The server makes them from the headset's sparse points
(surface.py, wants_surface); until 21 December 2026 it repeated those points and estimated the normals, and sequences ran to
the 10,083-token limit. Her normals point inwards on half of the faces (her dataset sorts the vertices of every face), so
their side does not decide much: the model itself is weak on our objects, as her README says of point-cloud conditioning.
"""
from __future__ import annotations

import contextlib
from typing import Optional

import numpy as np
import torch

from .loading import THIRD_PARTY, pushd, put_upstream_on_path
from .meshinpainting import WEIGHTS_ROOT, MeshInPaintingWrapper
from .pointcloud import normalizer_meshanything
from .progress import Part

MAV2 = THIRD_PARTY / "MeshAnythingV2"
# Her training stops sequences at args.yaml's max_token (1790 = 2048 positions of her Llama minus the condition's): one
# that goes past it has lost its way (on 21 December the monitor and the trash can ran to 10,083 tokens, 70 s each on the
# RTX 3090). When args.yaml does not say, this.
LONGEST = 1790


class MeshInPaintingPCWrapper(MeshInPaintingWrapper):
    name = "meshinpainting_pc"
    display_name = "MeshInPainting (points)"
    input_kind = "points"
    variants = ("spec_point_cloud_cong",)
    weight_parts = (Part("encoder", "Michelangelo encoder", ("point_encoder.",)), Part("decoder", "ShapeLlama decoder"))
    spec_file = "meshinpainting_pc.yaml"
    native_points = 8192
    needs_normals = True
    wants_surface = True  # one sample: her generate() makes one object at a time
    downsample = "random"
    output_scale = 0.9995 / 0.5  # cloud's largest |coordinate| 0.9995, her meshes in [-0.5, 0.5]

    @property
    def weights_dir(self):
        return WEIGHTS_ROOT / self.variant

    # ------------------------------------------------------------------ metadata
    def weights_available(self):
        w = self.weights_dir
        missing = [str(w / f) for f in ("addition.pth", "args.yaml", "speculator.pth") if not (w / f).exists()]
        if missing:
            return False, "missing " + ", ".join(missing) + " (run models/setup_models.py --models meshinpainting_pc)"
        return True, str(w)

    def repo_available(self) -> bool:
        return all((THIRD_PARTY / d).is_dir() for d in ("MeshInPainting", "MeshAnythingV2", "fms-extras-upstream",
                                                        "foundation-model-stack-upstream"))

    def normalizer(self, xyz):
        return normalizer_meshanything(xyz)

    def resolved_encoder_device(self) -> str:
        return self.device  # a small encoder (185 M): next to the decoder, even on a 2 GB GPU

    # ------------------------------------------------------------------ upstream code
    @contextlib.contextmanager
    def _point_encoder_from_pinned_clone(self):
        """Her load_point_encoder replaced while the network is built: MeshAnything V2's encoder, no weights read."""
        put_upstream_on_path(MAV2, ("MeshAnything",))
        from meshpad.models import point_encoder as hers
        from MeshAnything.miche import encode

        def load_point_encoder(weights=None):
            with pushd(MAV2):  # shapevae-256.yaml is a relative path
                cfg = encode.OmegaConf.load("MeshAnything/miche/shapevae-256.yaml")
                cfg = cfg.model if hasattr(cfg, "model") else cfg
                enc = encode.instantiate_from_config(cfg, ckpt_path=None).eval()  # no .to(): it is on meta
            for p in enc.parameters():
                p.requires_grad_(False)
            return enc

        original = hers.load_point_encoder
        hers.load_point_encoder = load_point_encoder
        try:
            yield
        finally:
            hers.load_point_encoder = original

    def instantiate_meta(self) -> torch.nn.Module:
        from accelerate import init_empty_weights

        from . import flash_shim

        flash_shim.neutralize_bettertransformer()  # as for MeshAnything V2, whose encoder code this is
        MeshPadAdd, _ = self._import_upstream()
        args = self._args()
        with self._point_encoder_from_pinned_clone(), init_empty_weights(include_buffers=False):
            return MeshPadAdd(args)

    def finish_encoder(self, model, enc_dev: str) -> torch.nn.Module:
        return model.point_encoder

    def stage_targets(self):
        m = self.model
        return [("encoder", m, "process_points"),
                ("decoder_step", m.transformer.model, "forward"),
                ("detokenize", m, "loop_detokenize")]

    # ------------------------------------------------------------------ generation
    def generate_sketch(self, strokes, max_new_tokens=None, seed=0, sampling=None):
        raise NotImplementedError("MeshInPainting (points) is conditioned on a point cloud: use generate()")

    def _cloud(self, xyz: np.ndarray, normals: np.ndarray) -> torch.Tensor:
        return torch.from_numpy(np.concatenate([xyz, normals], axis=1).astype(np.float32)).unsqueeze(0).to(self.device)

    def encode(self, xyz: np.ndarray, normals: Optional[np.ndarray]) -> None:
        with torch.no_grad(), self.autocast():
            self.model.process_points(self._cloud(xyz, normals))

    def longest(self) -> int:
        """The longest sequence of her training (args.yaml max_token)."""
        path = self.weights_dir / "args.yaml"
        if path.exists():
            import yaml

            return int((yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("max_token") or LONGEST)
        return LONGEST

    def generate(self, xyz: np.ndarray, normals: Optional[np.ndarray], max_new_tokens: Optional[int],
                 seed: int):
        data = {"point_cloud": self._cloud(xyz, normals),
                "image": torch.zeros(1, 1, device=self.device)}  # only its batch size is read
        longest = self.longest()
        out = self._run(data, min(int(max_new_tokens or longest), longest), seed, None)
        out.extra["n_tokens"] = out.n_tokens
        return out
