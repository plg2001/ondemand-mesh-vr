"""Package a generative model for the headset (the app runs it with Unity Sentis, no edge server) and check it.

    python models/export_ondevice.py                      # MeshPad -> checkpoints/ondevice/meshpad/ (~2 GB, ~1 min)
    python models/export_ondevice.py --scene demo_room    # + the encoder's output for the scene's sketches
    python models/export_ondevice.py --check              # the package's reference vs MeshPad itself (CPU, minutes)
    python models/export_ondevice.py --fixtures           # data for the app's self-test (Unity: Tools > On-device)

What a package holds and how the app uses it: models/mesh_wrappers/ondevice.py. tools/quest/quest.py ondevice push
copies it to the headset (EdgeControl: page Sul visore). Only MeshPad has an on-device version so far.

--check runs MeshPad as the edge server does (upstream code, CPU, fp32) and the package's reference implementation on
the same sketch, then compares the encoder's output, the decoder's logits at every step and the greedy token sequence.
RAM: MeshPad on the CPU (~2.6 GB) first, then the reference (~2 GB); the two are never loaded together.
"""
from __future__ import annotations

import argparse
import gc
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "models"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import numpy as np  # noqa: E402

from mesh_wrappers import ondevice  # noqa: E402

SCENES = ROOT / "data" / "scenes"
DEFAULT_SKETCH = ROOT / "unity" / "OnDemandMeshVR" / "Assets" / "StreamingAssets" / "Scenes" / "demo_room" / "box_01_sketch.png"


def upstream_greedy(sketch: Path, max_new_tokens: int, log=print) -> dict:
    """MeshPad's own code on the CPU in fp32: condition embeddings, greedy generation with the speculator and the
    logits of every step (transformers' generate with output_logits), and its detokenized triangles."""
    import torch

    from mesh_wrappers.meshpad import MeshPadWrapper
    from mesh_wrappers.sketch import load_sketch, sketch_tensor

    t0 = time.perf_counter()
    w = MeshPadWrapper(device="cpu", precision="fp32")
    w.load()
    m = w.model
    log(f"MeshPad loaded on the CPU in {time.perf_counter() - t0:.0f} s")
    image = sketch_tensor(load_sketch(sketch))
    cond = torch.tensor([[-1]])
    with torch.no_grad():
        ids, faces, cond_attn = m.cut_pad_attn(cond, cond.clone())  # as MeshPadAdd.generate
        attention = torch.cat([cond_attn, torch.ones((1, m.cond_length), dtype=cond_attn.dtype)], dim=1)
        t1 = time.perf_counter()
        embeds = m.process_image(image=image)
        t2 = time.perf_counter()
        out = m.transformer.generate(inputs_embeds=embeds, max_new_tokens=max_new_tokens, bos_token_id=m.bos_token_id,
                                     eos_token_id=m.eos_token_id, pad_token_id=m.pad_token_id, input_conditional_ids=ids,
                                     input_conditional_face_ids=faces, attention_mask=attention, speculator=w.speculator,
                                     do_sample=False, num_beams=1, return_dict_in_generate=True, output_logits=True)
        t3 = time.perf_counter()
        tokens = out["sequences"][0].tolist()
        logits = np.stack([x[0].float().numpy() for x in out["logits"]])
        seq = torch.tensor([ondevice.mesh_tokens(tokens, max_new_tokens)])
        tri = m.loop_detokenize(seq)[0].float().numpy()
    valid = tri[np.all(np.isfinite(tri.reshape(-1, 9)), axis=1)]
    log(f"upstream: encoder {t2 - t1:.1f} s, {len(tokens)} tokens in {t3 - t2:.1f} s, {len(valid)} triangles")
    res = {"cond": embeds[0].float().clone(), "tokens": tokens, "logits": logits, "triangles": valid,
           "image": image[0], "encoder_s": t2 - t1, "decoder_s": t3 - t2}
    del w, m, out
    gc.collect()
    return res


def check(folder: Path, sketch: Path, max_new_tokens: int, log=print) -> bool:
    """Reference vs MeshPad: encoder output, logits step by step, greedy tokens, triangles. True if they agree."""
    up = upstream_greedy(sketch, max_new_tokens, log)
    ref = ondevice.MeshPadReference(folder)
    t0 = time.perf_counter()
    cond = ref.encode(up["image"])
    enc_s = time.perf_counter() - t0
    d = (cond - up["cond"]).abs()
    enc_rel = float(d.max() / up["cond"].abs().max())
    log(f"encoder: reference {enc_s:.1f} s, max |diff| {float(d.max()):.2e} (relative {enc_rel:.2e}), "
        f"mean {float(d.mean()):.2e}")
    gen = ref.generate(up["cond"], seed=None, max_new_tokens=max_new_tokens, keep_logits=True)
    log(f"decoder: reference {len(gen.tokens)} tokens in {gen.seconds:.1f} s ({gen.steps} steps after the prefill)")
    same = next((i for i, (a, b) in enumerate(zip(gen.tokens, up["tokens"])) if a != b), None)
    n = min(len(gen.logits), len(up["logits"]))
    diffs = [float(np.abs(gen.logits[i] - up["logits"][i]).max()) for i in range(n)]
    log(f"tokens: reference {len(gen.tokens)}, upstream {len(up['tokens'])}, "
        + ("identical" if same is None and len(gen.tokens) == len(up["tokens"]) else f"first difference at {same}"))
    log(f"logits: {n} steps compared, max |diff| {max(diffs):.2e}, median {float(np.median(diffs)):.2e}")
    tri_ok = gen.triangles is not None and len(gen.triangles) == len(up["triangles"]) and \
        np.allclose(gen.triangles.reshape(-1, 9), up["triangles"].reshape(-1, 9))
    log(f"triangles: reference {0 if gen.triangles is None else len(gen.triangles)}, upstream {len(up['triangles'])}"
        f"{', identical' if tri_ok else ''}")
    ok = enc_rel < 1e-3 and same is None and len(gen.tokens) == len(up["tokens"]) and max(diffs) < 1e-2 and tri_ok
    log("CHECK " + ("PASSED" if ok else "FAILED"))
    return ok


def fixtures(folder: Path, sketch: Path, max_new_tokens: int, log=print) -> Path:
    """selftest/ in the package: a sketch and what the reference computes from it, greedy and with seed 0. The app's
    self-test (Unity, Tools > On-device > Self-test) runs the same and compares (it is not copied to the headset)."""
    from mesh_wrappers.sketch import load_sketch, sketch_tensor

    ref = ondevice.MeshPadReference(folder)
    image = sketch_tensor(load_sketch(sketch))[0]
    t0 = time.perf_counter()
    cond = ref.encode(image)
    log(f"encoder: {time.perf_counter() - t0:.1f} s")
    greedy = ref.generate(cond, seed=None, max_new_tokens=max_new_tokens, keep_logits=True)
    log(f"greedy: {len(greedy.tokens)} tokens, {greedy.steps} steps, {greedy.seconds:.1f} s")
    sampled = ref.generate(cond, seed=0, max_new_tokens=max_new_tokens)
    log(f"seed 0: {len(sampled.tokens)} tokens, {sampled.steps} steps, {sampled.seconds:.1f} s")
    out = folder / "selftest"
    out.mkdir(exist_ok=True)
    (out / "sketch.png").write_bytes(Path(sketch).read_bytes())
    spec = np.array([s if s else [-1, -1] for s in greedy.spec], dtype=np.int32)
    tri = greedy.triangles if greedy.triangles is not None else np.zeros((0, 3, 3), np.float32)
    arrays = {"image": image[0].numpy().astype(np.float32), "cond": cond.numpy().astype(np.float32),
              "greedy_tokens": np.array(greedy.tokens, np.int32), "greedy_logits": np.stack(greedy.logits).astype(np.float32),
              "greedy_spec": spec, "greedy_triangles": tri.reshape(-1, 9).astype(np.float32),
              "seed0_tokens": np.array(sampled.tokens, np.int32)}
    specs = [ondevice.TensorSpec(k, ondevice._NAMES[np.dtype(a.dtype)], a.shape, lambda a=a: a) for k, a in arrays.items()]
    ondevice.write_safetensors(out / "expected.safetensors", specs,
                               {"max_new_tokens": max_new_tokens, "sketch": Path(sketch).name, "seed": 0,
                                "greedy_steps": greedy.steps, "seed0_steps": sampled.steps,
                                "greedy_error": int(greedy.detokenize_error)})
    log(f"fixtures written to {out}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="meshpad", choices=["meshpad"], help="model to package (only MeshPad so far)")
    ap.add_argument("--out", default=None, help="package folder (default checkpoints/ondevice/<model>)")
    ap.add_argument("--force", action="store_true", help="write the package again even if it exists")
    ap.add_argument("--scene", action="append", default=[],
                    help="also store the encoder's output for the sketches of data/scenes/<scene> (repeatable)")
    ap.add_argument("--check", action="store_true", help="compare the package's reference with MeshPad itself")
    ap.add_argument("--fixtures", action="store_true", help="write selftest/ for the app's self-test")
    ap.add_argument("--sketch", default=str(DEFAULT_SKETCH), help="sketch for --check / --fixtures (default: the box)")
    ap.add_argument("--max-new-tokens", type=int, default=600, help="limit for --check / --fixtures (default 600)")
    args = ap.parse_args(argv)

    folder = Path(args.out) if args.out else ondevice.PACKAGES / args.model
    if args.force or not (folder / ondevice.MANIFEST).exists():
        ondevice.export_meshpad(folder)
    else:
        m = ondevice.read_manifest(folder)
        print(f"package already in {folder} (id {m['id']}, {m['created']}): --force writes it again")
    for scene in args.scene:
        print(f"condition tokens for {scene}:")
        info = ondevice.export_conditions(folder, SCENES / scene)
        print(f"  {info['name']}: {info['tensors']} objects, {info['bytes'] / 1024:.0f} KB")
    ok = True
    if args.check:
        ok = check(folder, Path(args.sketch), args.max_new_tokens)
    if args.fixtures:
        fixtures(folder, Path(args.sketch), args.max_new_tokens)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
