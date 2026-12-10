"""FastMesh on the headset (models/mesh_wrappers/ondevice_fastmesh.py), checked without the real weights: the input
against the edge server's own functions, the vertex tokens, the triangles of the adjacency and the mesh clean-up
against FastMesh's and trimesh's own code, and the package's reference against FastMesh's own classes (point encoders,
ShapeOPT with the block embedding and clamped positions, VertRefine, FaceGen) at a tiny size with random weights."""
import functools
from pathlib import Path

import numpy as np
import pytest

from mesh_wrappers import ondevice, point_input
from mesh_wrappers import ondevice_fastmesh as fm

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / "unity" / "OnDemandMeshVR" / "Assets" / "StreamingAssets" / "Scenes" / "demo_room"


@functools.lru_cache(maxsize=None)
def _cloud(name: str) -> np.ndarray:
    return np.loadtxt(SCENE / f"{name}.xyz", dtype=np.float32, ndmin=2)


@functools.lru_cache(maxsize=None)
def _upstream_code() -> None:
    """FastMesh's own code importable (its package "models"), the flash shim installed: once per session."""
    fm.meta_model()


# ----------------------------------------------------------------------------- the input, as the server prepares it
def test_prepared_input_is_what_the_server_feeds_fastmesh():
    """The rows, normals and normalisation of ModelBackend.reconstruct for FastMesh (longest side 1.9), and the way
    back to the object's frame (the server: Normalizer.invert of the vertices times the wrapper's output_scale, 2)."""
    from mesh_wrappers.pointcloud import estimate_normals, normalizer_fastmesh, resample

    xyz = _cloud("chair_01")
    normals = estimate_normals(xyz)
    rx, rn, _ = resample(xyz, normals, point_input.MODEL_POINTS, "repeat", np.random.default_rng(0))
    norm = normalizer_fastmesh(rx)
    expected = np.concatenate([norm.apply(rx), rn], axis=1).astype(np.float32)
    got = point_input.prepare(xyz, seed=0, normals=normals, normalizer=normalizer_fastmesh)
    assert np.array_equal(got.pc, expected)
    v = np.array([[0.5, -0.5, 0.25], [0.1, 0.2, -0.3]], np.float32)
    from mesh_wrappers.fastmesh import FastMeshWrapper

    k = FastMeshWrapper.output_scale
    assert fm.OUTPUT_SCALE == k == 2.0  # the headset maps back as the server does
    assert np.array_equal(got.to_object(v, fm.OUTPUT_SCALE), norm.invert(np.asarray(v, np.float64) * k))


# ----------------------------------------------------------------------------- vertices, triangles, clean-up
def _detokenizer():
    """SingleGPT.detokenize without building the network: the method only reads these attributes."""
    _upstream_code()
    from models.single_gpt import SingleGPT

    g = SingleGPT.__new__(SingleGPT)
    g.pad_id, g.block_size, g.offset_size = -1, 8, 16
    return g


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_vertex_tokens_are_fastmesh_detokenize(seed):
    import torch

    rng = np.random.default_rng(seed)
    toks = rng.integers(0, 4608, size=300)
    blocks = rng.random(300) < 0.15
    toks[blocks] = rng.integers(0, 512, int(blocks.sum()))  # block changes
    toks[rng.random(300) < 0.1] = -1                        # specials, wherever they are
    theirs = _detokenizer().detokenize(torch.tensor(toks).reshape(1, -1))[0].numpy()
    mine = fm.detokenize_vertices(toks.tolist())
    assert mine.dtype == np.float32 and np.array_equal(mine, theirs)


@pytest.mark.parametrize("density", [0.1, 0.3, 0.6])
def test_triangles_are_fastmesh_postprocess(density):
    """FaceGen.adj_matrix_to_faces: networkx's edges and common neighbours, the same triangles in the same order."""
    import networkx as nx

    _upstream_code()
    from models.face_gen import postprocess

    rng = np.random.default_rng(int(density * 10))
    n = 40
    upper = np.triu(rng.random((n, n)) < density, 1)
    adj = upper | upper.T
    theirs = np.array(postprocess(nx.from_numpy_array(adj.astype(int))), dtype=np.int64).reshape(-1, 3)
    mine = fm.triangles_of(adj)
    assert len(mine) > 0 and np.array_equal(mine, theirs)


def _trimesh_clean(vertices, faces, fix_normals=False):
    """What FaceGen and the edge server do with the triangles (Trimesh(...), FaceGen's steps, mesh_io.cleanup)."""
    import trimesh

    mesh = trimesh.Trimesh(vertices=vertices, faces=faces)
    mesh.merge_vertices()
    mesh.update_faces(mesh.nondegenerate_faces())
    mesh.update_faces(mesh.unique_faces())
    mesh.remove_unreferenced_vertices()
    if fix_normals:
        mesh.fix_normals()
    return np.asarray(mesh.vertices, np.float32), np.asarray(mesh.faces, np.int64)


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_mesh_clean_up_is_trimeshs(seed):
    """Duplicated vertices (a vertex token sampled twice), collinear vertices on the 1/128 grid, repeated and
    degenerate faces, unused vertices: the same vertices and faces, in the same order."""
    rng = np.random.default_rng(seed)
    v = (rng.integers(0, 12, size=(60, 3)) / 128 - 0.5).astype(np.float32)   # a coarse grid: many collinear triples
    v[rng.integers(0, 60, 10)] = v[rng.integers(0, 60, 10)]                  # duplicated positions
    f = np.sort(rng.integers(0, 60, size=(200, 3)), axis=1)
    f = np.concatenate([f, f[:20], f[:5, [0, 0, 1]]])                        # repeated faces, two equal indices
    mine_v, mine_f = fm.clean_mesh(v, f)
    theirs_v, theirs_f = _trimesh_clean(v, f)
    assert len(mine_f) > 0 and np.array_equal(mine_v, theirs_v) and np.array_equal(mine_f, theirs_f)
    fixed_v, fixed_f = _trimesh_clean(v, f, fix_normals=True)               # it only turns faces over
    assert np.array_equal(fixed_v, mine_v)
    assert sorted(map(tuple, np.sort(fixed_f, 1))) == sorted(map(tuple, np.sort(mine_f, 1)))


# ----------------------------------------------------------------------------- the networks, on a tiny FastMesh
WIDTH, HIDDEN, REFINE, FACE = 64, 32, 32, 48


def _tiny_fastmesh(max_positions: int = 300, seed: int = 0, specials: bool = False):
    """FastMesh's own classes (MeshGen, SingleGPT with its ShapeOPT, VertRefine, FaceGen, Michelangelo's perceiver from
    FastMesh's shapevae-256.yaml) at a tiny size, random weights rounded to fp16 values (what a package stores), the
    refiner's encoder a copy of the face generator's (as in the released weights). max_positions: the decoder's
    max_position_embeddings, small so that a short sequence reaches FastMesh's position clamp."""
    import torch
    from omegaconf import OmegaConf
    from torch import nn
    from transformers import AutoModelForCausalLM

    from mesh_wrappers import ondevice_meshanything as mav2
    from mesh_wrappers.fastmesh import FastMeshWrapper
    from mesh_wrappers.loading import pushd

    _upstream_code()
    from models.face_gen import FaceGen
    from models.mesh_gen import MeshGen
    from models.miche.michelangelo.utils.misc import instantiate_from_config
    from models.modules.transformers import AdaLNSelfAttn
    from models.pc_encoder import PointEmbed
    from models.shape_opt import ShapeOPTConfig
    from models.single_gpt import SingleGPT
    from models.vert_refine import VertRefine

    with pushd(FastMeshWrapper(device="cpu").repo_dir):
        cfg = OmegaConf.load("models/miche/configs/aligned_shape_latents/shapevae-256.yaml").model
    p = cfg.params.shape_module_cfg.params
    p.width, p.heads, p.num_encoder_layers, p.num_decoder_layers, p.embed_dim = WIDTH, 4, 1, 2, 8

    def encoder():
        return instantiate_from_config(cfg, ckpt_path=None).eval()

    def blocks(width, n):
        return nn.ModuleList([AdaLNSelfAttn(block_idx=i, embed_dim=width, norm_layer=nn.LayerNorm, num_heads=4,
                                            mlp_ratio=4., drop=0, attn_drop=0, drop_path=0, last_drop_p=0,
                                            attn_l2_norm=False, flash_if_available=True, fused_if_available=True,
                                            only_flash=True, use_scale=True) for i in range(n)])

    args = {"temp": 1.2, "top_k": 100, "top_p": 0.9, "use_refine": True, "max_vertices": 40,
            "gen_n_max_triangles": 1512, "face_threshold": 0.5, "layer_num": 2}
    vg = SingleGPT.__new__(SingleGPT)
    nn.Module.__init__(vg)
    vg.args, vg.cond_length, vg.cond_dim, vg.block_size, vg.offset_size = args, 257, WIDTH, 8, 16
    vg.n_discrete_size, vg.pad_id, vg.max_vertices = 8 ** 3 + 16 ** 3, -1, 40
    vg.max_length, vg.gen_max_length = max_positions, 1512 + 257 + 2
    vg.point_encoder = encoder()
    ocfg = ShapeOPTConfig(vocab_size=vg.n_discrete_size + 3, hidden_size=HIDDEN, num_hidden_layers=2,
                          ffn_dim=2 * HIDDEN, num_attention_heads=4, max_position_embeddings=max_positions,
                          do_layer_norm_before=False, word_embed_proj_dim=HIDDEN, dropout=0.0,
                          activation_function="relu", bos_token_id=0, eos_token_id=1, pad_token_id=2)
    ocfg._attn_implementation = "flash_attention_2"
    ocfg.n_discrete_size, ocfg.cond_length, ocfg.max_vertices = vg.n_discrete_size, 257, 40
    vg.config = ocfg
    vg.bos_token_id, vg.eos_token_id, vg.pad_token_id = 0, 1, 2
    vg.transformer = AutoModelForCausalLM.from_config(config=ocfg)
    vg.cond_head_proj, vg.cond_proj = nn.Linear(WIDTH, HIDDEN), nn.Linear(2 * WIDTH, HIDDEN)
    vg.use_refine = True
    r = VertRefine.__new__(VertRefine)
    nn.Module.__init__(r)
    r.cond_dim, r.feat_dim, r.layer_num, r.cond_length, r.pad_id = WIDTH, REFINE, 2, 257, -1
    r.point_encoder = encoder()
    r.cond_head_proj, r.cond_proj = nn.Linear(WIDTH, REFINE), nn.Linear(2 * WIDTH, REFINE)
    r.offset_transformers = blocks(REFINE, 2)
    r.offset_head = nn.Linear(REFINE, 3)
    r.point_embed = PointEmbed(hidden_dim=48, dim=REFINE)
    vg.refine_net = r
    f = FaceGen.__new__(FaceGen)
    nn.Module.__init__(f)
    f.args, f.cond_length, f.cond_dim, f.feat_dim, f.layer_num, f.num_heads = args, 257, WIDTH, FACE, 2, 4
    f.threshold, f.n_discrete_size, f.pad_id, f.max_length = 0.5, 512, -1, 40
    f.coord_embed = nn.Embedding(513, FACE // 3, padding_idx=512)
    f.xyz_embed = nn.Embedding(4, FACE // 3, padding_idx=3)
    f.vert_proj = nn.Linear(FACE, FACE)
    f.cond_proj, f.cond_head_proj = nn.Linear(2 * WIDTH, FACE), nn.Linear(WIDTH, FACE)
    f.layers = blocks(FACE, 2)
    f.grad_checkpointing, f.post_process = False, False
    f.last_dim, f.hidd_dim = 8, 4
    f.last_head = nn.Linear(FACE, f.last_dim * 6, bias=False)
    f.refine_layer = nn.Sequential(nn.Linear(f.last_dim, f.hidd_dim), nn.GELU(), nn.Linear(f.hidd_dim, 1, bias=False))
    f.point_encoder = encoder()
    m = MeshGen.__new__(MeshGen)
    nn.Module.__init__(m)
    m.vert_args, m.face_args = {**args, "n_discrete_size": 128}, {**args, "n_discrete_size": 512}
    m.vert_gen, m.face_gen = vg, f
    m.eval()
    gen = torch.Generator().manual_seed(seed)
    with torch.no_grad():
        for mname, module in m.named_modules():
            for pname, param in module.named_parameters(recurse=False):
                name = f"{mname}.{pname}" if mname else pname
                v = torch.from_numpy(mav2._random_values(name, tuple(param.shape), module, gen))
                if specials and name.endswith("lm_head.weight"):  # bos/eos/pad logits 3x wider: they win at times
                    v[:3] = 3 * torch.randn(v[:3].shape, generator=gen) / np.sqrt(HIDDEN)
                param.copy_(v.half().float())
        r.point_encoder.load_state_dict(f.point_encoder.state_dict())
    return m


@functools.lru_cache(maxsize=None)
def _prepared(name: str = "chair_01") -> point_input.PreparedCloud:
    from mesh_wrappers.pointcloud import normalizer_fastmesh

    return point_input.prepare(_cloud(name), seed=0, normalizer=normalizer_fastmesh)


def _threshold_between(values: np.ndarray) -> float:
    """A face threshold halfway between two sigmoid values near the median, far from both (random weights give no
    meaningful adjacency: this makes about half of the pairs edges, none of them a near-tie)."""
    s = np.sort(1 / (1 + np.exp(-values.astype(np.float64))))
    mid = len(s) // 2
    lo = mid - len(s) // 8 + int(np.argmax(np.diff(s[mid - len(s) // 8: mid + len(s) // 8])))
    return float((s[lo] + s[lo + 1]) / 2)


def _check(tmp_path, model, n, tokens=None):
    pc = _prepared().pc
    up = fm.upstream_stages(model, pc, n, tokens=tokens)
    if tokens is None and "pair_logits" in up:  # the face threshold, where the random pair logits split in two
        model.face_gen.threshold = _threshold_between(up["pair_logits"])
        up = fm.upstream_stages(model, pc, n)
    fm.export_fastmesh(tmp_path, sd=model.state_dict(), model=model, log=lambda *_: None)
    ref = fm.FastMeshReference(tmp_path)
    conds = ref.conditions(point_input.features(pc))
    for k, theirs in (("cond", up["cond"]), ("refine", up["refine_cond"]), ("face", up["face_cond"])):
        np.testing.assert_allclose(conds[k].numpy(), theirs.numpy(), rtol=1e-4, atol=1e-4, err_msg=k)
    return up, ref


def test_reference_matches_fastmesh(tmp_path):
    """Two encoders and three projections, the vertex decoder (257 condition embeddings, OPT's position offset, the
    block embedding, positions clamped at max_position_embeddings - 2), greedy tokens and logits, the vertices,
    VertRefine's offsets, FaceGen's pair logits, its triangles and the cleaned mesh: FastMesh's own numbers."""
    n = 80  # past the clamp: 257 + 80 > 300 - 2
    model = _tiny_fastmesh()
    up, ref = _check(tmp_path, model, n)
    conds = {"cond": up["cond"], "refine": up["refine_cond"], "face": up["face_cond"]}
    gen = ref.generate_mesh(conds, seed=None, max_new_tokens=n, keep_logits=True)
    assert gen.tokens == up["tokens"] and len(gen.tokens) == n
    assert any(t < 515 for t in gen.tokens) and any(t >= 515 for t in gen.tokens)  # both embeddings used
    for mine, theirs in zip(gen.logits, up["logits"]):
        np.testing.assert_allclose(mine, theirs, rtol=1e-4, atol=1e-4)
    assert np.array_equal(gen.vertices, up["vertices"])
    np.testing.assert_allclose(gen.refined, up["refined"], atol=1e-6)
    # the face network on FastMesh's own refined vertices (a 1e-7 difference could move a vertex to the next bin)
    logits = ref.pair_logits(up["refined"], conds["face"])
    np.testing.assert_allclose(logits[np.triu_indices(len(logits), 1)], up["pair_logits"], rtol=1e-4, atol=1e-4)
    verts, faces = fm.clean_mesh(up["refined"], fm.triangles_of(ref.adjacency(logits)))
    assert len(faces) > 10
    assert np.array_equal(verts, np.asarray(up["mesh"].vertices, np.float32))
    assert sorted(map(tuple, np.sort(faces, 1))) == sorted(map(tuple, np.sort(up["mesh"].faces, 1)))


@pytest.mark.parametrize("seed", [1, 3])  # seeds whose greedy sequence has specials (seed 2 loops on two ids)
def test_reference_matches_fastmesh_with_special_tokens(tmp_path, seed):
    """bos/eos/pad possible: the reference stops where transformers' generate stops, the vertices skip them."""
    n = 60
    model = _tiny_fastmesh(seed=seed, specials=True)
    up, ref = _check(tmp_path, model, n)
    gen = ref.sample_tokens(up["cond"], seed=None, max_new_tokens=n, speculator=False, keep_logits=True)
    assert gen.tokens == up["tokens"] and any(t in (0, 1, 2) for t in gen.tokens)
    toks = ondevice.mesh_tokens(gen.tokens, n)
    assert np.array_equal(fm.detokenize_vertices(toks), up["vertices"])


def test_sampled_tokens_through_fastmeshs_refiner_and_faces(tmp_path):
    """Tokens sampled as the headset samples them (SplitMix64, FastMesh's temperature 1.2, top-k 100, top-p 0.9),
    then FastMesh's own detokenize, refiner and face network on them: the reference's mesh."""
    n = 60
    model = _tiny_fastmesh(seed=5)
    up, ref = _check(tmp_path, model, n)
    conds = {"cond": up["cond"], "refine": up["refine_cond"], "face": up["face_cond"]}
    gen = ref.generate_mesh(conds, seed=7, max_new_tokens=n)
    assert ref.manifest["generation"]["temperature"] == 1.2 and not ref.manifest["generation"]["greedy"]
    up2 = fm.upstream_stages(model, _prepared().pc, n, tokens=gen.tokens)
    assert np.array_equal(gen.vertices, up2["vertices"])
    np.testing.assert_allclose(gen.refined, up2["refined"], atol=1e-6)
    logits = ref.pair_logits(up2["refined"], conds["face"])
    verts, faces = fm.clean_mesh(up2["refined"], fm.triangles_of(ref.adjacency(logits)))
    assert np.array_equal(verts, np.asarray(up2["mesh"].vertices, np.float32))
    assert sorted(map(tuple, np.sort(faces, 1))) == sorted(map(tuple, np.sort(up2["mesh"].faces, 1)))


def test_export_refuses_a_third_encoder(tmp_path):
    """The package has two encoders because the refiner's and the face network's copies are the same."""
    import torch

    model = _tiny_fastmesh()
    with torch.no_grad():
        next(model.vert_gen.refine_net.point_encoder.parameters()).add_(1.0)
    with pytest.raises(ValueError, match="third encoder"):
        fm.export_fastmesh(tmp_path, sd=model.state_dict(), model=model, log=lambda *_: None)


def test_package_files_and_manifest(tmp_path):
    model = _tiny_fastmesh()
    m = fm.export_fastmesh(tmp_path, sd=model.state_dict(), model=model, log=lambda *_: None)
    assert set(m["files"]) == {"encoder", "encoder2", "decoder", "refine", "face"}
    assert m["model"] == "fastmesh" and m["input"] == "points" and m["points"]["normalise"] == "longest"
    assert m["generation"] == {"greedy": False, "temperature": 1.2, "top_k": 100, "top_p": 0.9, "attempts": 1,
                               "max_new_tokens": 1514}
    dec = ondevice.SafetensorsFile(tmp_path / m["files"]["decoder"]["name"])
    assert dec.metadata["face_rule"] == "block:515" and dec.meta_int("pos_clamp") == 298
    assert dec.meta_int("pos_offset") == 2 and dec.meta_ints("cond_ids") == [] and dec.meta_int("vocab") == 4611
    face = ondevice.SafetensorsFile(tmp_path / m["files"]["face"]["name"])
    assert face.meta_int("n_discrete") == 512 and face.meta_int("last_dim") == 8


def test_scene_conditions_hold_the_three_sets(tmp_path):
    model = _tiny_fastmesh()
    fm.export_fastmesh(tmp_path, sd=model.state_dict(), model=model, log=lambda *_: None)
    info = fm.export_cloud_conditions(tmp_path, SCENE, log=lambda *_: None)
    f = ondevice.SafetensorsFile(tmp_path / info["name"])
    ids = [o for o in ("box_01", "chair_01") if o in f]
    assert ids and all(f"{o}.refine" in f and f"{o}.face" in f for o in ids)
    assert f.numpy(ids[0]).shape == (257, HIDDEN) and f.numpy(ids[0] + ".refine").shape == (257, REFINE)
    assert f.numpy(ids[0] + ".face").shape == (257, FACE)


# ----------------------------------------------------------------------------- quest.py, the app and the report agree
UNITY = ROOT / "unity" / "OnDemandMeshVR" / "Assets"


def _quest():
    import importlib.util

    spec = importlib.util.spec_from_file_location("quest", ROOT / "tools" / "quest" / "quest.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_quest_py_settings_for_fastmesh():
    """One attempt and no speculator, as the server; the app and EdgeControl know the model."""
    quest = _quest()
    args = quest.build_parser().parse_args(["ondevice", "push", "--model", "fastmesh", "--encoder", "pc", "--seed", "3"])
    s = quest.ondevice_settings(args)
    assert s["model"] == "fastmesh" and s["package"] == "ondevice/fastmesh"
    assert s["speculator"] is False and s["attempts"] == 1 and s["seed"] == 3
    cs = (UNITY / "Scripts" / "OnDevice" / "OnDeviceReconstructor.cs").read_text(encoding="utf-8")
    assert '"fastmesh"' in cs and '"FastMesh"' in cs
    page = (ROOT / "tools" / "control" / "src" / "SessionPage.cs").read_text(encoding="utf-8")  # the model keys
    assert 'new Choice("fastmesh", "FastMesh"' in page


def test_app_reads_what_the_package_writes():
    """The names the C# side reads (metadata, tensors, condition keys) are the ones the export writes."""
    runtime = (UNITY / "Scripts" / "OnDevice" / "MeshPadRuntime.cs").read_text(encoding="utf-8")
    nets = (UNITY / "Scripts" / "OnDevice" / "FastMeshNetworks.cs").read_text(encoding="utf-8")
    point_input_cs = (UNITY / "Scripts" / "OnDevice" / "PointInput.cs").read_text(encoding="utf-8")
    recon = (UNITY / "Scripts" / "OnDevice" / "OnDeviceReconstructor.cs").read_text(encoding="utf-8")
    for key in ("pos_clamp", "face_rule", "cond_length", "last_dim", "n_discrete", "threshold", '"encoder2"', '"refine"',
                '"face"'):
        assert key in runtime, key
    for name in ("pe.basis", "pe.mlp.weight", "offset_head.weight", "offset_div", "attn_scale", "coord_embed",
                 "xyz_embed", "vert_proj.weight", "last_head.weight", "pair0.weight", "pair2.weight", '"refine."'):
        assert name in nets, name
    assert '"longest"' in point_input_cs and '"normalise_value"' in point_input_cs
    assert '".refine"' in recon and '".face"' in recon
    m = fm.fastmesh_manifest({"a": {"sha256": "0"}}, {"block_size": 8, "offset_size": 16, "max_new_tokens": 1514,
                                                       "sampling": {"temperature": 1.2, "top_k": 100, "top_p": 0.9}})
    assert m["kind"] == "fastmesh" and m["points"]["normalise"] == "longest" and m["points"]["normalise_value"] == 1.9


def test_session_summary_of_fastmesh_on_the_headset(tmp_path):
    import csv
    import datetime as dt
    import json

    from benchmarks import quest_report

    t0 = dt.datetime(2026, 11, 30, 12, 0, 0)
    stamp = (t0 + dt.timedelta(seconds=30)).isoformat(timespec="milliseconds")

    def write(name, rows):
        with (tmp_path / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    write("ondevice_load.csv", [
        {"timestamp": stamp, "model": "fastmesh", "backend": "gpu", "precision": "fp16", "encoder": "pc",
         "part": "conditions", "seconds": "0.4", "mb": "8.3", "object": "", "detail": "1 objects"}])
    write("ondevice_timings.csv", [
        {"timestamp": stamp, "object": "box_01", "model": "fastmesh", "backend": "gpu", "precision": "fp16",
         "encoder": "pc", "speculator": "0", "sync_readback": "0", "attempt": "1", "seed": "0", "prepare_ms": "",
         "encoder_ms": "", "prefill_ms": "900", "decode_ms": "90000", "speculator_ms": "0", "steps": "420",
         "tokens": "421", "mesh_tokens": "419", "tokens_per_s": "4.7", "step_ms_p50": "210", "step_ms_p90": "240",
         "cache_positions": "678", "triangles": "1623", "detokenize_error": "0", "truncated": "0", "timed_out": "0",
         "shown": "1", "total_ms": "95000", "rss_mb": "2600", "mesh_file": "", "vertices": "349",
         "refine_ms": "800", "faces_ms": "2500"}])
    (tmp_path / "session.json").write_text(json.dumps(
        {"link": "device", "package": "com.x.app", "started_pc": t0.timestamp(), "ended_pc": t0.timestamp() + 200,
         "clock_offset_s": {"start": 0.0, "end": 0.0}, "headset_utc_offset_s": None,
         "ondevice": {"model": "fastmesh", "backend": "gpu", "precision": "fp16", "encoder": "pc",
                      "speculator": False, "max_new_tokens": 4000, "time_budget_s": 600, "scene": "demo_room"}}))
    text = quest_report.summarize(tmp_path)
    assert "vertici campionati (temperatura 1,2, top-k 100, top-p 0,9), poi rifinitura e facce" in text
    assert "Un tentativo per oggetto, come sul server." in text and "| box_01 | 1 | 421 | 420 |" in text
    assert "FastMesh dopo il decoder: 349 vertici generati, rifinitura 800 ms, rete delle facce e triangoli 2500 ms" in text
