"""Package a generative model for the headset (the app runs it with Unity Sentis, no edge server) and check it.

    python models/export_ondevice.py                      # MeshPad -> checkpoints/ondevice/meshpad/ (~2 GB, ~1 min)
    python models/export_ondevice.py --scene demo_room    # + the encoder's output for the scene's sketches
    python models/export_ondevice.py --check              # the package's reference vs MeshPad itself (CPU, minutes)
    python models/export_ondevice.py --fixtures           # data for the app's self-test (Unity: Tools > On-device)

    python models/export_ondevice.py --model meshanything [--scene demo_room] [--check] [--fixtures]
                                                          # MeshAnything V2 -> checkpoints/ondevice/meshanything/ (~1 GB)
    python models/export_ondevice.py --model meshanything --random-weights --check --fixtures
                                                          # the same steps without the real weights (see below)
    python models/export_ondevice.py --model fastmesh [--scene demo_room] [--check] [--fixtures]
    python models/export_ondevice.py --model meshinpainting [--variant spec_long|ss_ctrl] [--scene demo_room] [--check]
                                                          # Claudia's model -> checkpoints/ondevice/meshinpainting/
                                                          # FastMesh V1K -> checkpoints/ondevice/fastmesh/ (~2.2 GB)

What a package holds and how the app uses it: models/mesh_wrappers/ondevice.py (MeshPad), ondevice_meshanything.py
(MeshAnything V2) and ondevice_fastmesh.py (FastMesh). tools/quest/quest.py ondevice push copies it to the headset (EdgeControl: page Sul visore).

--check runs the model as the edge server does (upstream code) and the package's reference implementation on the same
input, then compares the encoder's output, the decoder's logits at every step and the greedy token sequence. MeshPad:
CPU, fp32 (RAM: MeshPad ~2.6 GB first, then the reference ~2 GB; never loaded together). MeshAnything V2: the box's
cloud prepared exactly as the server prepares it (Open3D's normals), the model on the GPU in fp16 as the server runs it
when there is one (--check-device cpu: fp32, ~2.5 GB of RAM), then the reference on the CPU.
FastMesh: the same input (its own normalisation), FastMesh loaded one network at a time (4.4 GB in fp32 would not fit
next to the reference), the greedy tokens compared step by step, then a sequence sampled as the headset samples it
through FastMesh's own refiner and face network (offsets, pair logits, mesh).

--random-weights (MeshAnything V2 only): its weights are not on this PC (external disk). This writes
checkpoints/random/meshanythingv2_random.safetensors, a checkpoint with exactly the keys and shapes of Hugging Face's
model.safetensors and random values (2 GB), and exports it to checkpoints/ondevice/meshanything_random/ (marked
random_weights: quest.py never copies it to the headset). --check then loads it into MeshAnything V2 through the
wrapper's own loader, and --fixtures gives the app's self-test the same data as the real weights would: every step is
checked except the meshes themselves, which only the trained weights decide.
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
APP_SCENE = ROOT / "unity" / "OnDemandMeshVR" / "Assets" / "StreamingAssets" / "Scenes" / "demo_room"
DEFAULT_SKETCH = APP_SCENE / "box_01_sketch.png"
DEFAULT_CLOUD = APP_SCENE / "box_01.xyz"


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


# ----------------------------------------------------------------------------- MeshAnything V2
def check_meshanything(folder: Path, checkpoint, cloud: Path, max_new_tokens: int, device: str = "auto",
                       log=print) -> bool:
    """The package's reference against MeshAnything V2 itself, loaded by the wrapper as the edge server loads it (from
    the real weights, or from --random-weights' checkpoint), on the input the server prepares from the cloud."""
    import torch

    from mesh_wrappers import flash_shim, point_input
    from mesh_wrappers import ondevice_meshanything as mav2
    from mesh_wrappers.meshanything_v2 import MeshAnythingV2Wrapper
    from mesh_wrappers.pointcloud import estimate_normals, load_pointcloud

    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    precision = "fp16-full" if device.startswith("cuda") else "fp32"  # as the edge server's ModelBackend (auto)
    xyz, _ = load_pointcloud(cloud)
    prepared = point_input.prepare(xyz, seed=mav2.SEED, normals=estimate_normals(xyz))  # exactly the server's input
    w = MeshAnythingV2Wrapper(device=device, precision=precision)
    if checkpoint:
        w.weights_file = str(checkpoint)
    w.attn_backend = flash_shim.setup_attention("auto", device)
    t0 = time.perf_counter()
    w.load()
    log(f"MeshAnything V2 loaded on {device} ({precision}, {w.attn_backend}) in {time.perf_counter() - t0:.0f} s"
        + (" from the RANDOM checkpoint" if checkpoint else ""))
    dtype = w.weight_dtype() or (torch.float16 if device.startswith("cuda") and precision != "fp32" else torch.float32)
    up = mav2.upstream_greedy(w.model, prepared.pc, max_new_tokens, device, dtype, w.autocast())
    log(f"upstream: encoder {up['encoder_s']:.1f} s, {len(up['tokens'])} tokens in {up['decoder_s']:.1f} s, "
        f"{len(up['triangles'])} triangles")
    del w
    gc.collect()
    if device.startswith("cuda"):
        torch.cuda.empty_cache()
    ref = mav2.MeshAnythingReference(folder)
    t0 = time.perf_counter()
    cond = ref.encode(point_input.features(prepared.pc))
    d = (cond - up["cond"]).abs()
    enc_rel = float(d.max() / up["cond"].abs().max())
    log(f"encoder: reference {time.perf_counter() - t0:.1f} s, max |diff| {float(d.max()):.2e} (relative "
        f"{enc_rel:.2e}), mean {float(d.mean()):.2e}")
    gen = ref.generate(up["cond"], seed=None, max_new_tokens=max_new_tokens, keep_logits=True)
    log(f"decoder: reference {len(gen.tokens)} tokens in {gen.seconds:.1f} s")
    first = next((i for i, (a, b) in enumerate(zip(gen.tokens, up["tokens"])) if a != b), None)
    same = first is None and len(gen.tokens) == len(up["tokens"])
    n = min(len(gen.logits), len(up["logits"]), first + 1 if first is not None else len(gen.logits))
    diffs = [float(np.abs(gen.logits[i] - up["logits"][i]).max()) for i in range(n)]
    log(f"tokens: reference {len(gen.tokens)}, upstream {len(up['tokens'])}, "
        + ("identical" if same else f"first difference at {first}"))
    log(f"logits: {n} steps compared, max |diff| {max(diffs):.2e}, median {float(np.median(diffs)):.2e}")
    fp32 = precision == "fp32"
    near_tie = False
    if first is not None and first < len(up["logits"]):
        top = np.sort(up["logits"][first])[::-1]
        near_tie = (top[0] - top[1]) < 4 * max(diffs)  # fp16 on the GPU: a choice within the rounding of the logits
        log(f"at the first difference the upstream's two best logits differ by {top[0] - top[1]:.3f}"
            + (" (a near-tie within fp16's rounding)" if near_tie else ""))
    tri, _ = ondevice.detokenize(ondevice.mesh_tokens(gen.tokens, max_new_tokens))
    tri_ok = same and tri.shape == up["triangles"].shape and np.allclose(tri, up["triangles"])
    log(f"triangles: reference {len(tri)}, upstream {len(up['triangles'])}{', identical' if tri_ok else ''}")
    if fp32:
        ok = enc_rel < 1e-3 and same and max(diffs) < 1e-2 and tri_ok
    else:  # the upstream in fp16 (as the server on the GPU), the reference in fp32
        ok = enc_rel < 5e-2 and max(diffs) < 1.0 and ((same and tri_ok) or near_tie)
    log("CHECK " + ("PASSED" if ok else "FAILED") + ("" if fp32 else " (upstream in fp16 on the GPU, reference in fp32)"))
    return ok


def fixtures_meshanything(folder: Path, cloud: Path, max_new_tokens: int, log=print) -> Path:
    """selftest/ in the package: an object's cloud and what the reference computes from it as the headset does
    (normals, rows, normalisation, features, encoder, greedy tokens and logits, triangles in the object's frame)."""
    from mesh_wrappers import point_input
    from mesh_wrappers import ondevice_meshanything as mav2
    from mesh_wrappers.pointcloud import load_pointcloud

    ref = mav2.MeshAnythingReference(folder)
    xyz, _ = load_pointcloud(cloud)
    t0 = time.perf_counter()
    pc = ref.prepare(xyz, seed=mav2.SEED)
    log(f"input: {len(xyz)} points -> {len(pc.pc)} rows, normals in {time.perf_counter() - t0:.1f} s")
    feats = point_input.features(pc.pc)
    t0 = time.perf_counter()
    cond = ref.encode(feats)
    log(f"encoder: {time.perf_counter() - t0:.1f} s")
    greedy = ref.generate(cond, seed=None, max_new_tokens=max_new_tokens, keep_logits=True)
    log(f"greedy: {len(greedy.tokens)} tokens, {greedy.steps} steps, {greedy.seconds:.1f} s")
    tri, error = ondevice.detokenize(ondevice.mesh_tokens(greedy.tokens, max_new_tokens))
    out = folder / "selftest"
    out.mkdir(exist_ok=True)
    (out / "cloud.xyz").write_bytes(Path(cloud).read_bytes())
    arrays = {"xyz": xyz.astype(np.float32), "normals": pc.normals.astype(np.float32),
              "index": pc.index.astype(np.int32), "pc": pc.pc.astype(np.float32), "features": feats,
              "cond": cond.numpy().astype(np.float32), "greedy_tokens": np.array(greedy.tokens, np.int32),
              "greedy_logits": np.stack(greedy.logits).astype(np.float32),
              "greedy_triangles": tri.reshape(-1, 9).astype(np.float32),
              "object_triangles": pc.to_object(tri.reshape(-1, 3)).reshape(-1, 9).astype(np.float32)}
    specs = [ondevice.TensorSpec(k, ondevice._NAMES[np.dtype(a.dtype)], a.shape, lambda a=a: a) for k, a in arrays.items()]
    ondevice.write_safetensors(out / "expected.safetensors", specs,
                               {"max_new_tokens": max_new_tokens, "cloud": Path(cloud).name, "seed": mav2.SEED,
                                "greedy_steps": greedy.steps, "greedy_error": int(error),
                                "center": ",".join(repr(float(c)) for c in pc.center), "scale": repr(float(pc.scale))})
    log(f"fixtures written to {out}")
    return out


def main_meshanything(args) -> int:
    from mesh_wrappers import ondevice_meshanything as mav2

    checkpoint = None
    if args.random_weights:
        folder = Path(args.out) if args.out else mav2.RANDOM_PACKAGE
        checkpoint = mav2.RANDOM_CHECKPOINT
        if args.force or not checkpoint.exists():
            mav2.random_checkpoint(checkpoint)
    else:
        folder = Path(args.out) if args.out else mav2.PACKAGE
    if args.force or not (folder / ondevice.MANIFEST).exists():
        try:
            mav2.export_meshanything(folder, checkpoint=checkpoint, random_weights=args.random_weights)
        except FileNotFoundError as e:  # the weights are not on this PC (external disk)
            print(f"{e}\nPut them back first: python tools/setup_pc.py --checkpoints-from <folder of the checkpoints> "
                  "--skip-weights (EdgeControl: page Strumenti, 'Pesi da').")
            return 2
    else:
        m = ondevice.read_manifest(folder)
        print(f"package already in {folder} (id {m['id']}, {m['created']}): --force writes it again")
    for scene in args.scene:
        print(f"condition tokens for {scene} (from the input the edge server prepares):")
        info = mav2.export_cloud_conditions(folder, SCENES / scene)
        print(f"  {info['name']}: {info['tensors']} objects, {info['bytes'] / 1024:.0f} KB")
    ok = True
    if args.check:
        ok = check_meshanything(folder, checkpoint, Path(args.cloud), args.max_new_tokens, args.check_device)
    if args.fixtures:
        fixtures_meshanything(folder, Path(args.cloud), args.max_new_tokens)
    return 0 if ok else 1


def _fastmesh_quality(vertices: np.ndarray, faces: np.ndarray, cloud: Path) -> str:
    """F-score@1% and Chamfer of a mesh in the object's frame against the object's dense reference, when the scene
    was built on this PC (data/scenes/<scene>/<id>_ref.npy), as the edge server reports them."""
    import trimesh

    from mesh_wrappers.mesh_io import quality_metrics

    ref_file = SCENES / Path(cloud).parent.name / f"{Path(cloud).stem}_ref.npy"
    if not ref_file.exists() or len(faces) == 0:
        return ""
    q = quality_metrics(trimesh.Trimesh(vertices=vertices, faces=faces, process=False), np.load(ref_file)[:, :3])
    return f", F-score {q['fscore@0.01']:.3f}, Chamfer-L2 {q['chamfer_l2']:.2e}" if q else ""


def check_fastmesh(folder: Path, cloud: Path, max_new_tokens: int, device: str = "auto", original: bool = False,
                   log=print) -> bool:
    """The package's reference against FastMesh itself, one network at a time (FastMesh in fp32 is 4.4 GB, never
    loaded whole): the input the server prepares from the cloud, the three condition sets, the greedy tokens and logits
    of max_new_tokens steps, then a sequence sampled as the headset samples it (seed 0, FastMesh's settings) through
    FastMesh's own detokenize, refiner and face network: vertices, offsets, pair logits and the mesh. On the CPU
    FastMesh computes with the package's fp16 values (the same numbers: what is compared is the computation);
    original: with the checkpoint's own fp32 values instead (what the fp16 storage changes; reported, not judged)."""
    import torch

    from mesh_wrappers import point_input
    from mesh_wrappers import ondevice_fastmesh as fm
    from mesh_wrappers.fastmesh import FastMeshWrapper
    from mesh_wrappers.pointcloud import estimate_normals, load_pointcloud, normalizer_fastmesh

    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device.startswith("cuda") else torch.float32  # fp16-full on the GPU, as the server
    fp32 = dtype == torch.float32
    xyz, _ = load_pointcloud(cloud)
    prepared = point_input.prepare(xyz, seed=fm.SEED, normals=estimate_normals(xyz), normalizer=normalizer_fastmesh)
    ok_w, path = FastMeshWrapper(device="cpu").weights_available()
    if not ok_w:
        raise FileNotFoundError(path)
    sd = ondevice.MappedStateDict(Path(path))
    model = fm.meta_model()
    rounded = fp32 and not original
    up = fm.upstream_stages(model, prepared.pc, max_new_tokens, device, dtype, sd=sd, fp16_values=rounded)
    log(f"upstream on {device} ({str(dtype).replace('torch.', '')}"
        + (", the package's fp16 values" if rounded else ", the checkpoint's values") + "), one network at a time: "
        + ", ".join(f"{k} {v:.1f} s" for k, v in up["seconds"].items()))
    ref = fm.FastMeshReference(folder)
    t0 = time.perf_counter()
    conds = ref.conditions(point_input.features(prepared.pc))
    rel = {}
    for k, u in (("cond", "cond"), ("refine", "refine_cond"), ("face", "face_cond")):
        rel[k] = float((conds[k] - up[u]).abs().max() / up[u].abs().max())
    log(f"conditions: reference {time.perf_counter() - t0:.1f} s, max relative |diff| "
        + ", ".join(f"{k} {v:.2e}" for k, v in rel.items()))
    greedy = ref.sample_tokens(up["cond"], seed=None, max_new_tokens=max_new_tokens, speculator=False, keep_logits=True)
    first = next((i for i, (a, b) in enumerate(zip(greedy.tokens, up["tokens"])) if a != b), None)
    same = first is None and len(greedy.tokens) == len(up["tokens"])
    n = min(len(greedy.logits), len(up["logits"]), first + 1 if first is not None else len(greedy.logits))
    diffs = [float(np.abs(greedy.logits[i] - up["logits"][i]).max()) for i in range(n)]
    log(f"greedy: reference {len(greedy.tokens)} tokens in {greedy.seconds:.1f} s, upstream {len(up['tokens'])}, "
        + ("identical" if same else f"first difference at {first}")
        + f"; logits of {n} steps, max |diff| {max(diffs):.2e}, median {float(np.median(diffs)):.2e}")
    near_tie = False
    if first is not None and first < len(up["logits"]):
        top = np.sort(up["logits"][first])[::-1]
        near_tie = (top[0] - top[1]) < 4 * max(diffs)
        log(f"at the first difference the upstream's two best logits differ by {top[0] - top[1]:.3f}"
            + (" (a near-tie within the rounding)" if near_tie else ""))
    # the rest of the pipeline on a sampled sequence: realistic vertices
    up_conds = {"cond": up["cond"], "refine": up["refine_cond"], "face": up["face_cond"]}
    limit = int(ref.manifest["generation"]["max_new_tokens"])
    sampled = ref.generate_mesh(up_conds, seed=0)
    log(f"sampled (seed 0, the headset's sampling): {len(sampled.tokens)} tokens in {sampled.seconds:.1f} s, "
        f"{len(sampled.vertices)} vertices" + ("" if sampled.refined is None else
                                                f", refined in {sampled.seconds_refine:.1f} s, faces in "
                                                f"{sampled.seconds_faces:.1f} s: {len(sampled.cliques)} triangles, "
                                                f"{len(sampled.faces)} after the clean-up"))
    if sampled.refined is None:
        log("CHECK FAILED: the sampled sequence has fewer than 3 vertices")
        return False
    up2 = fm.upstream_stages(model, prepared.pc, limit, device, dtype, sd=sd, tokens=sampled.tokens,
                             fp16_values=rounded)
    vert_ok = np.array_equal(sampled.vertices, up2["vertices"])
    d_ref = float(np.abs(sampled.refined - up2["refined"]).max())
    logits = ref.pair_logits(up2["refined"], up_conds["face"])
    upper = logits[np.triu_indices(len(logits), 1)]
    d_pair = float(np.abs(upper - up2["pair_logits"]).max())
    verts, faces = fm.clean_mesh(up2["refined"], fm.triangles_of(ref.adjacency(logits)))
    mesh = up2["mesh"]
    mine = set(map(tuple, np.sort(faces, 1)))
    theirs = set(map(tuple, np.sort(np.asarray(mesh.faces), 1)))
    same_v = len(verts) == len(mesh.vertices) and np.allclose(verts, np.asarray(mesh.vertices), atol=1e-6)
    mesh_ok = same_v and mine == theirs
    log(f"vertices {'identical' if vert_ok else 'DIFFERENT'}; refiner max |diff| {d_ref:.2e}; "
        f"pair logits ({len(upper)}) max |diff| {d_pair:.2e}, edges: reference {int((upper > 0).sum())}, "
        f"upstream {int((up2['pair_logits'] > 0).sum())}")
    log(f"mesh on FastMesh's refined vertices: reference {len(verts)} vertices {len(faces)} faces, upstream "
        f"{len(mesh.vertices)} vertices {len(mesh.faces)} faces" + (", identical" if mesh_ok else
                                                                     f", {len(mine ^ theirs)} faces differ"))
    obj = prepared.to_object(sampled.mesh_vertices, fm.OUTPUT_SCALE)
    log(f"the headset's mesh in the object's frame: {len(sampled.faces)} faces"
        + _fastmesh_quality(obj, sampled.faces, cloud))
    if original:
        log("CHECK (the checkpoint's own values: differences are the package's fp16 storage, not judged)")
        return True
    if fp32:
        ok = (max(rel.values()) < 1e-3 and same and max(diffs) < 1e-2 and vert_ok and d_ref < 1e-5
              and d_pair < 1e-2 and mesh_ok)
    else:  # FastMesh in fp16 (as the server on the GPU), the reference in fp32
        ok = (max(rel.values()) < 5e-2 and max(diffs) < 1.0 and (same or near_tie) and vert_ok and d_ref < 2e-3
              and len(mine ^ theirs) <= max(2, len(theirs) // 50))
    log("CHECK " + ("PASSED" if ok else "FAILED") + ("" if fp32 else " (FastMesh in fp16 on the GPU, reference in fp32)"))
    return ok


def fixtures_fastmesh(folder: Path, cloud: Path, max_new_tokens: int, log=print) -> Path:
    """selftest/ in the package: an object's cloud and what the reference computes from it as the headset does
    (normals, rows, normalisation, features, the three condition sets, greedy tokens and logits, then a sequence
    sampled with seed 0 and its vertices, offsets, pair logits, triangles and cleaned mesh)."""
    from mesh_wrappers import point_input
    from mesh_wrappers import ondevice_fastmesh as fm
    from mesh_wrappers.pointcloud import load_pointcloud

    ref = fm.FastMeshReference(folder)
    xyz, _ = load_pointcloud(cloud)
    t0 = time.perf_counter()
    pc = ref.prepare(xyz, seed=fm.SEED)
    log(f"input: {len(xyz)} points -> {len(pc.pc)} rows, normals in {time.perf_counter() - t0:.1f} s")
    feats = point_input.features(pc.pc)
    t0 = time.perf_counter()
    conds = ref.conditions(feats)
    log(f"encoders: {time.perf_counter() - t0:.1f} s")
    greedy = ref.sample_tokens(conds["cond"], seed=None, max_new_tokens=max_new_tokens, speculator=False,
                               keep_logits=True)
    log(f"greedy: {len(greedy.tokens)} tokens, {greedy.seconds:.1f} s")
    sampled = ref.generate_mesh(conds, seed=0)
    if sampled.refined is None:
        raise RuntimeError("the sampled sequence has fewer than 3 vertices: no fixtures")
    log(f"sampled: {len(sampled.tokens)} tokens, {len(sampled.vertices)} vertices, {len(sampled.faces)} faces, "
        f"{sampled.seconds:.1f} + {sampled.seconds_refine:.1f} + {sampled.seconds_faces:.1f} s")
    out = folder / "selftest"
    out.mkdir(exist_ok=True)
    (out / "cloud.xyz").write_bytes(Path(cloud).read_bytes())
    obj = pc.to_object(sampled.mesh_vertices, fm.OUTPUT_SCALE)
    arrays = {"xyz": xyz.astype(np.float32), "normals": pc.normals.astype(np.float32),
              "index": pc.index.astype(np.int32), "pc": pc.pc.astype(np.float32), "features": feats,
              "cond": conds["cond"].numpy().astype(np.float32), "refine_cond": conds["refine"].numpy().astype(np.float32),
              "face_cond": conds["face"].numpy().astype(np.float32),
              "greedy_tokens": np.array(greedy.tokens, np.int32),
              "greedy_logits": np.stack(greedy.logits).astype(np.float32),
              "sampled_tokens": np.array(sampled.tokens, np.int32), "vertices": sampled.vertices.astype(np.float32),
              "refined": sampled.refined.astype(np.float32), "pair_logits": sampled.pair_logits.astype(np.float32),
              "cliques": sampled.cliques.astype(np.int32), "mesh_vertices": sampled.mesh_vertices.astype(np.float32),
              "faces": sampled.faces.astype(np.int32), "object_vertices": obj.astype(np.float32)}
    specs = [ondevice.TensorSpec(k, ondevice._NAMES[np.dtype(a.dtype)], a.shape, lambda a=a: a) for k, a in arrays.items()]
    ondevice.write_safetensors(out / "expected.safetensors", specs,
                               {"max_new_tokens": max_new_tokens, "cloud": Path(cloud).name, "seed": fm.SEED,
                                "sample_seed": 0, "greedy_steps": greedy.steps,
                                "center": ",".join(repr(float(c)) for c in pc.center), "scale": repr(float(pc.scale))})
    log(f"fixtures written to {out}")
    return out


def main_fastmesh(args) -> int:
    from mesh_wrappers import ondevice_fastmesh as fm

    if args.random_weights:
        print("--random-weights is for --model meshanything (FastMesh's checks without weights: "
              "tests/test_ondevice_fastmesh.py, on a tiny FastMesh)")
        return 2
    folder = Path(args.out) if args.out else fm.PACKAGE
    if args.force or not (folder / ondevice.MANIFEST).exists():
        try:
            fm.export_fastmesh(folder)
        except FileNotFoundError as e:  # the weights are not on this PC (external disk)
            print(f"{e}\nPut them back first: python tools/setup_pc.py --checkpoints-from <folder of the checkpoints> "
                  "--skip-weights (EdgeControl: page Strumenti, 'Pesi da').")
            return 2
    else:
        m = ondevice.read_manifest(folder)
        print(f"package already in {folder} (id {m['id']}, {m['created']}): --force writes it again")
    for scene in args.scene:
        print(f"condition embeddings for {scene} (from the input the edge server prepares):")
        info = fm.export_cloud_conditions(folder, SCENES / scene)
        print(f"  {info['name']}: {info['tensors'] // 3} objects, {info['bytes'] / 1024:.0f} KB")
    ok = True
    if args.check:
        ok = check_fastmesh(folder, Path(args.cloud), args.max_new_tokens, args.check_device,
                            original=args.original_weights)
    if args.fixtures:
        fixtures_fastmesh(folder, Path(args.cloud), args.max_new_tokens)
    return 0 if ok else 1


# ----------------------------------------------------------------------------- MeshInPainting
def check_meshinpainting(folder: Path, sketch: Path, max_new_tokens: int, variant, log=print) -> bool:
    """Reference vs her pipeline (our wrapper on the CPU in fp32, bit for bit her generate): encoder output, mesh
    tokens, triangles."""
    from mesh_wrappers import ondevice_meshinpainting as mip
    from mesh_wrappers.sketch import load_sketch

    strokes = load_sketch(sketch)
    up = mip.upstream_greedy(variant, strokes, max_new_tokens, log)
    gc.collect()
    ref = mip.MeshInPaintingReference(folder)
    t0 = time.perf_counter()
    cond = ref.encode(up["image"])
    d = (cond - up["cond"]).abs()
    enc_rel = float(d.max() / up["cond"].abs().max())
    log(f"encoder: reference {time.perf_counter() - t0:.1f} s, max |diff| {float(d.max()):.2e} (relative {enc_rel:.2e})")
    gen = ref.generate(up["cond"], seed=None, max_new_tokens=max_new_tokens)
    toks = ondevice.mesh_tokens([ondevice.BOS] + gen.tokens, max_new_tokens)  # her input_ids start with the bos
    same = next((i for i, (a, b) in enumerate(zip(toks, up["mesh_tokens"])) if a != b), None)
    log(f"decoder: reference {len(gen.tokens)} tokens in {gen.seconds:.1f} s ({gen.steps} steps after the prefill), "
        f"{gen.n_mesh_tokens} mesh tokens; upstream {sum(1 for t in up['mesh_tokens'] if t != -1)}: "
        + ("identical" if same is None and len(toks) == len(up["mesh_tokens"]) else f"first difference at {same}"))
    tri_ok = gen.triangles is not None and len(gen.triangles) == len(up["triangles"]) and \
        np.allclose(gen.triangles.reshape(-1, 9), up["triangles"].reshape(-1, 9))
    log(f"triangles: reference {0 if gen.triangles is None else len(gen.triangles)}, upstream {len(up['triangles'])}"
        f"{', identical' if tri_ok else ''}")
    ok = enc_rel < 1e-3 and same is None and len(toks) == len(up["mesh_tokens"]) and tri_ok
    log("CHECK " + ("PASSED" if ok else "FAILED"))
    return ok


def fixtures_meshinpainting(folder: Path, sketch: Path, max_new_tokens: int, log=print) -> Path:
    """selftest/: the sketch and what the reference computes from it (greedy: her decoding), as fixtures()."""
    from mesh_wrappers import ondevice_meshinpainting as mip
    from mesh_wrappers.sketch import load_sketch, sketch_tensor

    ref = mip.MeshInPaintingReference(folder)
    image = sketch_tensor(load_sketch(sketch), red=True)[0]
    t0 = time.perf_counter()
    cond = ref.encode(image)
    log(f"encoder: {time.perf_counter() - t0:.1f} s")
    greedy = ref.generate(cond, seed=None, max_new_tokens=max_new_tokens, keep_logits=True)
    log(f"greedy: {len(greedy.tokens)} tokens, {greedy.steps} steps, {greedy.seconds:.1f} s")
    out = folder / "selftest"
    out.mkdir(exist_ok=True)
    (out / "sketch.png").write_bytes(Path(sketch).read_bytes())
    spec = np.array([s if s else [-1, -1] for s in greedy.spec], dtype=np.int32)
    tri = greedy.triangles if greedy.triangles is not None else np.zeros((0, 3, 3), np.float32)
    # "image": a channel holding the strokes (green: the red one is all white), as MeshPad's fixtures hold red
    arrays = {"image": image[1].numpy().astype(np.float32), "cond": cond.numpy().astype(np.float32),
              "greedy_tokens": np.array(greedy.tokens, np.int32), "greedy_logits": np.stack(greedy.logits).astype(np.float32),
              "greedy_spec": spec, "greedy_triangles": tri.reshape(-1, 9).astype(np.float32)}
    specs = [ondevice.TensorSpec(k, ondevice._NAMES[np.dtype(a.dtype)], a.shape, lambda a=a: a) for k, a in arrays.items()]
    ondevice.write_safetensors(out / "expected.safetensors", specs,
                               {"max_new_tokens": max_new_tokens, "sketch": Path(sketch).name, "model": "meshinpainting",
                                "greedy_steps": greedy.steps, "greedy_error": int(greedy.detokenize_error)})
    log(f"fixtures written to {out}")
    return out


def main_meshinpainting(args) -> int:
    from mesh_wrappers import ondevice_meshinpainting as mip

    if args.random_weights:
        print("--random-weights is for --model meshanything (MeshInPainting's checks without weights: "
              "tests/test_ondevice_meshinpainting.py, on a tiny ShapeLlama)")
        return 2
    folder = Path(args.out) if args.out else mip.DEFAULT
    m = ondevice.read_manifest(folder) if (folder / ondevice.MANIFEST).exists() else None
    if args.force or m is None or (args.variant and m.get("variant") != args.variant):
        try:
            mip.export_meshinpainting(folder, args.variant)
        except FileNotFoundError as e:
            print(f"{e}\nDownload them first: python models/setup_models.py --models meshinpainting")
            return 2
    else:
        print(f"package already in {folder} ({m.get('variant')}, id {m['id']}, {m['created']}): --force writes it again")
    variant = ondevice.read_manifest(folder).get("variant")
    for scene in args.scene:
        print(f"condition tokens for {scene}:")
        info = ondevice.export_conditions(folder, SCENES / scene, mip.MeshInPaintingReference(folder, parts=("encoder",)))
        print(f"  {info['name']}: {info['tensors']} objects, {info['bytes'] / 1024:.0f} KB")
    ok = True
    if args.check:
        ok = check_meshinpainting(folder, Path(args.sketch), args.max_new_tokens, variant)
    if args.fixtures:
        fixtures_meshinpainting(folder, Path(args.sketch), args.max_new_tokens)
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="meshpad", choices=["meshpad", "meshanything", "fastmesh", "meshinpainting"],
                    help="model to package")
    ap.add_argument("--out", default=None, help="package folder (default checkpoints/ondevice/<model>)")
    ap.add_argument("--force", action="store_true", help="write the package again even if it exists")
    ap.add_argument("--scene", action="append", default=[],
                    help="also store the encoder's output for the objects of data/scenes/<scene> (repeatable)")
    ap.add_argument("--check", action="store_true", help="compare the package's reference with the model itself")
    ap.add_argument("--fixtures", action="store_true", help="write selftest/ for the app's self-test")
    ap.add_argument("--sketch", default=str(DEFAULT_SKETCH), help="MeshPad: sketch for --check / --fixtures (the box)")
    ap.add_argument("--cloud", default=str(DEFAULT_CLOUD),
                    help="MeshAnything V2, FastMesh: cloud for --check / --fixtures (the box)")
    ap.add_argument("--max-new-tokens", type=int, default=600, help="limit for --check / --fixtures (default 600)")
    ap.add_argument("--random-weights", action="store_true",
                    help="MeshAnything V2 without its weights: a random checkpoint with the same architecture")
    ap.add_argument("--original-weights", action="store_true",
                    help="FastMesh --check on the CPU: the checkpoint's fp32 values instead of the package's fp16 ones "
                         "(shows what the fp16 storage changes)")
    ap.add_argument("--variant", default=None, help="MeshInPainting: spec_long (default) | ss_ctrl")
    ap.add_argument("--check-device", default="auto", choices=["auto", "cpu", "cuda"],
                    help="MeshAnything V2, FastMesh --check: where the model runs (auto: the GPU in fp16, as the "
                         "server; cpu: fp32, the exact comparison)")
    args = ap.parse_args(argv)
    if args.model == "meshanything":
        return main_meshanything(args)
    if args.model == "fastmesh":
        return main_fastmesh(args)
    if args.model == "meshinpainting":
        return main_meshinpainting(args)
    if args.random_weights:
        ap.error("--random-weights is for --model meshanything")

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
