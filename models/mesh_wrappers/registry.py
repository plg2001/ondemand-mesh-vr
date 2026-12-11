"""Model name -> wrapper class (imports are lazy: only the selected model's upstream code is loaded)."""
from __future__ import annotations

import importlib

_REGISTRY = {
    "meshanything": ("meshanything_v2", "MeshAnythingV2Wrapper"),
    "fastmesh": ("fastmesh", "FastMeshWrapper"),
    "treemeshgpt": ("treemeshgpt", "TreeMeshGPTWrapper"),
    "meshpad": ("meshpad", "MeshPadWrapper"),  # sketch image -> mesh (input_kind = "sketch")
    "meshinpainting": ("meshinpainting", "MeshInPaintingWrapper"),  # Claudia's MeshPad fork, sketch -> mesh
    "meshinpainting_pc": ("meshinpainting_pc", "MeshInPaintingPCWrapper"),  # the same decoder, point cloud -> mesh
}
ALIASES = {"meshanythingv2": "meshanything", "mav2": "meshanything", "tmg": "treemeshgpt", "mip": "meshinpainting",
           "mip_pc": "meshinpainting_pc"}
MODEL_NAMES = tuple(_REGISTRY)


def get_wrapper_class(name: str):
    key = ALIASES.get(name.lower(), name.lower())
    if key not in _REGISTRY:
        raise KeyError(f"unknown model {name!r}; available: {', '.join(MODEL_NAMES)}")
    module, cls = _REGISTRY[key]
    return getattr(importlib.import_module(f"mesh_wrappers.{module}"), cls)
