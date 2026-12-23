"""MeshAnything V2 with several objects per decoder pass (models/mesh_wrappers/row_decoder.py, race_passes.py) on the real
weights: the tokens of every sample of every object, all generated together, against the authors' own generate(), one object at
a time.

    python models/check_races.py                                                # three objects, 3-4 min on a GT 1030
    python models/check_races.py --objects box_01 chair_01 --samples 2 --tokens 600

On a GPU both run in fp16, each with its own order of operations. Where two choices are almost equal they may take one each, and
from there on they write two different meshes, both the model's. The decoder in fp32 on the CPU then says how far apart the two
choices were. Exit code 1 if a sample parts where the choice was not a near tie (--near)."""
from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "models"), str(ROOT)]


def authors_tokens(w, cloud, limit: int) -> tuple[object, list[list[int]]]:
    """The conditions of the cloud's samples, and what the authors' network writes from them."""
    import torch

    from mesh_wrappers.ondevice import EOS

    model, made = w.model.transformer, {}
    generate = model.generate

    def kept(*args, **options):
        made["conds"], made["ids"] = options["inputs_embeds"].float().cpu(), generate(*args, **options)
        return made["ids"]

    w.model.max_length = w.model.cond_length + limit
    model.generate = kept
    try:
        with torch.no_grad(), w.autocast():
            w.model(w.cloud_tensor(cloud.xyz, cloud.normals), sampling=False)
    finally:
        del model.generate
    rows = made["ids"].tolist()
    return made["conds"], [r[:r.index(EOS) + 1] if EOS in r else r for r in rows]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scene", default="demo_room")
    ap.add_argument("--objects", nargs="+", default=["lamp_01", "box_01", "chair_01"])
    ap.add_argument("--samples", type=int, default=4)
    ap.add_argument("--tokens", type=int, default=250, help="of each sample, at most")
    ap.add_argument("--near", type=float, default=0.1, help="two choices whose scores in fp32 are closer than this are a near tie")
    ap.add_argument("--device", default="auto")
    args = ap.parse_args(argv)

    import mesh_wrappers.loading  # noqa: F401  (points HF_HUB_CACHE at checkpoints/ before transformers loads)
    import torch

    from edge.reconstruction import pick_device, prepare_cloud
    from mesh_wrappers import flash_shim
    from mesh_wrappers.loading import hf_file
    from mesh_wrappers.meshanything_v2 import HF_REPO, MeshAnythingV2Wrapper
    from mesh_wrappers.pointcloud import load_pointcloud
    from mesh_wrappers.race_passes import Entry, RaceEngine
    from mesh_wrappers.row_decoder import RowDecoder, meshanything_parts

    device = pick_device(torch, args.device)
    w = MeshAnythingV2Wrapper(device=device, precision="fp16-full" if device.startswith("cuda") else "fp32")
    w.attn_backend = flash_shim.setup_attention("auto", device)
    w.load()
    folder = ROOT / "data" / "scenes" / args.scene
    points = {o["id"]: o["points"] for o in json.loads((folder / "scene.json").read_text(encoding="utf-8"))["objects"]}
    conds, want = {}, {}
    for name in args.objects:
        cloud = prepare_cloud(w, load_pointcloud(folder / points[name])[0], None, 0, args.samples)
        t0 = time.perf_counter()
        conds[name], want[name] = authors_tokens(w, cloud, args.tokens)
        n = max(map(len, want[name]))
        print(f"  authors' generate(), {name}: {len(want[name])} samples, {n} passes in {time.perf_counter() - t0:.0f} s", flush=True)
    w.model = None
    gc.collect()
    if device.startswith("cuda"):
        torch.cuda.empty_cache()

    parts = meshanything_parts(hf_file(HF_REPO, "model.safetensors"))
    decoder = RowDecoder(parts, device, rows=sum(map(len, want.values())))
    engine, objects = RaceEngine(decoder, len(want)), {}
    t0 = time.perf_counter()
    for name in want:  # nobody covers anything, so nobody wins: every sample goes on to its end or to the limit
        if engine.join(name, Entry(conds[name], covers=lambda ids: 0.0), args.tokens) is None:
            objects[name] = engine._objects[-1]
    passes = 0
    while len(engine):
        engine.step()
        passes += 1
    print(f"  together: {len(want)} objects, {passes} passes in {time.perf_counter() - t0:.0f} s ({decoder.describe()})", flush=True)
    del engine, decoder
    judge, wrong, same = None, 0, 0
    for name, samples in want.items():
        for k, (theirs, s) in enumerate(zip(samples, objects[name].samples)):
            n = min(len(theirs), len(s.tokens))  # a sample whose row was needed by others may have stopped earlier
            at = next((i for i in range(n) if theirs[i] != s.tokens[i]), None)
            if at is None:
                same += 1
                print(f"  {name} #{k}: {n} tokens, the same" + ("" if n == len(theirs) else f" (the authors' has {len(theirs)})"))
                continue
            judge = judge or RowDecoder(parts, "cpu", rows=1)
            scores = judge.scores(conds[name][k:k + 1], 0, theirs[:at], s.faces[:at])[0]
            apart = float((scores[theirs[at]] - scores[s.tokens[at]]).abs())
            wrong += apart > args.near
            print(f"  {name} #{k}: {at} tokens the same of {n}, then {theirs[at]} (the authors') and {s.tokens[at]}: {apart:.3f} apart "
                  f"in fp32{'' if apart > args.near else ', a near tie'}", flush=True)
    print(f"{same} samples of {sum(map(len, want.values()))} are the same to the last token; {wrong} part where they should not")
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
