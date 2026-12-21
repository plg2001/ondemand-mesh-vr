"""Common interface of the three model wrappers."""
from __future__ import annotations

import abc
import contextlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Optional

import numpy as np
import torch
import yaml

from .loading import SPECS_DIR, THIRD_PARTY
from .pointcloud import Normalizer


@dataclass
class GenerationResult:
    triangles: Optional[np.ndarray]  # (F,3,3) in *model* space, None if not produced
    n_tokens: int                    # autoregressive steps actually executed
    truncated: bool = False          # stopped by --max-new-tokens before EOS
    extra: dict = field(default_factory=dict)
    mesh: object = None              # optional trimesh.Trimesh already built by upstream code (model space)


def deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in override.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


class MeshModelWrapper(abc.ABC):
    name: str = ""            # CLI key
    display_name: str = ""
    repo_dirname: str = ""    # folder under third_party/
    spec_file: str = ""       # models/specs/<file>.yaml
    variants: tuple[str, ...] = ("default",)
    native_points: int = 8192
    needs_normals: bool = True
    # Trained on points sampled from a mesh: a sparse cloud with flat faces is made into that first (surface.py).
    wants_surface: bool = False
    # Generates several samples of one object together and keeps the first good one (race.py): generate(..., sent=, until=).
    races: bool = False
    # The decoders emit vertices in [-0.5, 0.5]; the point encoders were trained on clouds normalised to a
    # different range. output_scale maps model-output coordinates into the *normalised input* frame.
    output_scale: float = 1.0
    # The networks in the weight file (progress.Part), for whoever follows the load: () = one step for the whole file.
    weight_parts: tuple = ()
    # What the tokens of a mesh shown while it grows are (listening, pieces.py): "strips" = MeshAnything V2's vocabulary,
    # "vertices" = FastMesh's; None = the mesh only comes whole.
    pieces: Optional[str] = None
    pieces_grid: tuple = (0.0, 1.0)  # pieces.placement: the model's coordinates are (p - grid[0]) * grid[1]

    def __init__(self, variant: Optional[str] = None, device: str = "cpu", precision: str = "fp32",
                 attn_backend: str = "sdpa-shim", max_seq_len: Optional[int] = None):
        self.variant = variant or self.variants[0]
        if self.variant not in self.variants:
            raise ValueError(f"{self.name}: unknown variant {self.variant!r}, choose from {self.variants}")
        self.device = device
        self.precision = precision
        self.attn_backend = attn_backend
        self.max_seq_len = max_seq_len
        self.model: Optional[torch.nn.Module] = None

    # ------------------------------------------------------------------ metadata
    @property
    def repo_dir(self) -> Path:
        return THIRD_PARTY / self.repo_dirname

    def spec(self) -> dict:
        data = yaml.safe_load((SPECS_DIR / self.spec_file).read_text(encoding="utf-8"))
        var = (data.get("variants") or {}).get(self.variant, {})
        return deep_merge({k: v for k, v in data.items() if k != "variants"}, var)

    def repo_available(self) -> bool:
        return self.repo_dir.is_dir()

    @abc.abstractmethod
    def weights_available(self) -> tuple[bool, str]:
        """(ok, human readable path or reason)."""

    # ------------------------------------------------------------------ pipeline
    @abc.abstractmethod
    def normalizer(self, xyz: np.ndarray) -> Normalizer: ...

    @abc.abstractmethod
    def load(self) -> dict:
        """Build the official network on self.device with real weights. Returns load info."""

    @abc.abstractmethod
    def stage_targets(self) -> list[tuple[str, object, str]]:
        """(stage, object, attribute) callables to time. Stage 'decoder_step' = one AR step per call
        (its first call is the prefill of the condition tokens)."""

    @abc.abstractmethod
    def generate(self, xyz: np.ndarray, normals: Optional[np.ndarray], max_new_tokens: Optional[int],
                 seed: int) -> GenerationResult:
        """xyz/normals already resampled to native_points and normalised to model space."""

    # ------------------------------------------------------------------ once per object, piece by piece (edge server)
    def encoder_calls(self) -> list[tuple[object, str]]:
        """(object, attribute) of the network's methods whose result depends only on the object: kept (kept.KeptCalls),
        a generation of an object already known starts from the decoder."""
        return [(obj, attr) for stage, obj, attr in self.stage_targets() if stage == "encoder"]

    def encoder_name(self) -> str:
        """For the headset's line about the scene's preparation."""
        return next((p.label for p in self.weight_parts if p.phase == "encoder"), "encoder")

    def encode(self, xyz: np.ndarray, normals: Optional[np.ndarray]) -> None:
        """Runs encoder_calls' methods on this cloud, prepared as for generate(), and nothing else."""
        raise NotImplementedError

    def token_model(self) -> torch.nn.Module:
        """The transformers model whose generate() makes the tokens."""
        return self.model.transformer

    @contextlib.contextmanager
    def listening(self, on_tokens) -> Iterator[None]:
        """While inside, a generation tells its new tokens after every pass (pieces.following_tokens)."""
        from .pieces import following_tokens

        with following_tokens(self.token_model(), on_tokens):
            yield

    def instantiate_meta(self) -> torch.nn.Module:
        """Official architecture with parameters on the meta device (no memory, no weights)."""
        raise NotImplementedError

    def autocast(self):
        if self.device.startswith("cuda") and self.precision != "fp32":
            dt = torch.bfloat16 if self.precision.startswith("bf16") else torch.float16
            return torch.autocast("cuda", dtype=dt)
        return contextlib.nullcontext()

    def weight_dtype(self) -> Optional[torch.dtype]:
        """fp16/bf16 = upstream behaviour (fp32 weights + autocast); *-full also casts the weights."""
        return {"fp16-full": torch.float16, "bf16-full": torch.bfloat16}.get(self.precision)

    def cloud_tensor(self, xyz: np.ndarray, normals: np.ndarray) -> torch.Tensor:
        """(1, N, 6), or (samples, N, 6) from (samples, N, 3): points and normals as Michelangelo's encoder takes them, in
        the weights' precision."""
        dtype = self.weight_dtype() or (torch.float16 if self.device.startswith("cuda") and self.precision != "fp32"
                                        else torch.float32)
        pc = np.concatenate([xyz, normals], axis=-1).astype(np.float32)
        return torch.from_numpy(pc if pc.ndim == 3 else pc[None]).to(self.device, dtype=dtype)
