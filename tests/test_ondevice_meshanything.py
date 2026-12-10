"""MeshAnything V2 on the headset (models/mesh_wrappers/ondevice_meshanything.py, point_input.py), checked without the
real weights: the input preparation against the edge server's own functions (Open3D, numpy), the package's reference
against MeshAnything V2's own code on a tiny MeshAnything V2 with random weights built from the upstream classes."""
import functools
from pathlib import Path

import numpy as np
import pytest

from mesh_wrappers import ondevice, point_input
from mesh_wrappers import ondevice_meshanything as mav2

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / "unity" / "OnDemandMeshVR" / "Assets" / "StreamingAssets" / "Scenes" / "demo_room"


@functools.lru_cache(maxsize=None)
def _cloud(name: str) -> np.ndarray:
    return np.loadtxt(SCENE / f"{name}.xyz", dtype=np.float32, ndmin=2)


@functools.lru_cache(maxsize=None)
def _prepared_box() -> point_input.PreparedCloud:
    return point_input.prepare(_cloud("box_01"), seed=0)


# ----------------------------------------------------------------------------- the input, as the server prepares it
@pytest.mark.parametrize("seed", [0, 1, 42, 2**40 + 7])
def test_numpy_generator_is_reproduced(seed):
    for n, size in ((2048, 6144), (1000, 7192), (500, 50), (3000, 5192), (7, 9)):  # powers of two and rejections
        assert np.array_equal(point_input.NumpyRandom(seed).choice(n, size),
                              np.random.default_rng(seed).choice(n, size, replace=True))


def test_rows_are_the_servers_resample():
    from mesh_wrappers.pointcloud import resample

    xyz = _cloud("chair_01")
    nrm = np.random.default_rng(1).normal(size=xyz.shape).astype(np.float32)
    rx, rn, _ = resample(xyz, nrm, point_input.MODEL_POINTS, "repeat", np.random.default_rng(0))
    idx = point_input.resample_index(len(xyz), point_input.MODEL_POINTS, 0)
    assert np.array_equal(rx, xyz[idx]) and np.array_equal(rn, nrm[idx])


def test_prepared_input_is_what_the_server_feeds_the_model():
    """With the server's own normals (Open3D), prepare gives exactly the rows, normals and normalisation of
    ModelBackend.reconstruct (edge/reconstruction.py)."""
    from mesh_wrappers.pointcloud import estimate_normals, normalizer_meshanything, resample

    xyz = _cloud("table_01")
    normals = estimate_normals(xyz)
    rx, rn, _ = resample(xyz, normals, point_input.MODEL_POINTS, "repeat", np.random.default_rng(0))
    norm = normalizer_meshanything(rx)
    expected = np.concatenate([norm.apply(rx), rn], axis=1).astype(np.float32)
    got = point_input.prepare(xyz, seed=0, normals=normals)
    assert np.array_equal(got.pc, expected)
    assert np.allclose(got.to_object(np.array([[0.5, -0.5, 0.25]])), norm.invert(np.array([[0.5, -0.5, 0.25]]) * 1.999))


@pytest.mark.parametrize("name", ["box_01", "chair_01", "bench_01"])
def test_normal_directions_are_open3ds(name):
    """The PCA of the 30 nearest neighbours: Open3D's directions (up to the sign) on every point."""
    from mesh_wrappers.pointcloud import estimate_normals

    xyz = _cloud(name)
    nb = point_input.knn(xyz, point_input.K_NORMALS)
    dots = np.abs(np.sum(point_input.pca_normals(xyz, nb) * estimate_normals(xyz), 1))
    assert dots.min() > 1 - 1e-6


@pytest.mark.parametrize("name", ["box_01", "chair_01", "bench_01"])
def test_open3d_orientation_leaves_out_its_delaunay_edges(name):
    """Why the headset's orientation differs from the server's: Open3D's orient_normals_consistent_tangent_plane
    skips every nearest-neighbour edge that is an edge of its Delaunay tetrahedralisation. The twin with those edges
    left out (scipy's Qhull) gives Open3D's normals on every point."""
    pytest.importorskip("scipy")
    from mesh_wrappers.pointcloud import estimate_normals

    xyz = _cloud(name)
    twin = point_input.estimate_normals(xyz, exclude=point_input.delaunay_edges(xyz))
    assert np.sum(twin * estimate_normals(xyz), 1).min() > 1 - 1e-6


def test_headset_normals_match_the_server_on_a_convex_object():
    from mesh_wrappers.pointcloud import estimate_normals

    xyz = _cloud("box_01")
    assert np.sum(point_input.estimate_normals(xyz) * estimate_normals(xyz), 1).min() > 1 - 1e-6


def test_features_are_michelangelos_fourier_embedding():
    import torch

    mav2.meta_model()  # puts the upstream code on the path
    from MeshAnything.miche.michelangelo.models.modules.embedder import FourierEmbedder

    pc = _prepared_box().pc[:500]
    fe = FourierEmbedder(num_freqs=8, include_pi=False)
    expected = torch.cat([fe(torch.from_numpy(pc[:, :3])), torch.from_numpy(pc[:, 3:])], dim=-1).numpy()
    np.testing.assert_allclose(point_input.features(pc), expected, rtol=0, atol=2e-6)


# ----------------------------------------------------------------------------- the reference against MeshAnything V2
def _tiny_meshanything(max_new_tokens: int, seed: int = 0, specials: bool = False, width: int = 64, heads: int = 4,
                       hidden: int = 32, layers: int = 2):
    """MeshAnything V2's own classes (Michelangelo's perceiver from shapevae-256.yaml, ShapeOPT, the two projections,
    MeshAnythingV2's forward) at a tiny size, with random weights rounded to fp16 values (what a package stores)."""
    import torch
    from omegaconf import OmegaConf
    from transformers import AutoModelForCausalLM

    from mesh_wrappers.loading import pushd

    mav2.meta_model()  # flash shim + upstream code on the path
    from MeshAnything.miche.michelangelo.utils.misc import instantiate_from_config
    from MeshAnything.models.meshanything_v2 import MeshAnythingV2
    from MeshAnything.models.shape_opt import ShapeOPTConfig

    from mesh_wrappers.meshanything_v2 import MeshAnythingV2Wrapper

    with pushd(MeshAnythingV2Wrapper(device="cpu").repo_dir):
        cfg = OmegaConf.load("MeshAnything/miche/shapevae-256.yaml").model
    p = cfg.params.shape_module_cfg.params
    p.width, p.heads, p.num_encoder_layers, p.num_decoder_layers, p.embed_dim = width, heads, 1, 2, 8
    m = MeshAnythingV2.__new__(MeshAnythingV2)
    torch.nn.Module.__init__(m)
    m.point_encoder = instantiate_from_config(cfg, ckpt_path=None).eval()
    m.n_discrete_size, m.max_seq_ratio, m.face_per_token, m.cond_length = 128, 0.70, 9, 257
    m.cond_dim, m.pad_id, m.n_max_triangles = width, -1, 1600
    m.max_length = m.cond_length + max_new_tokens
    m.coor_continuous_range = (-0.5, 0.5)
    ocfg = ShapeOPTConfig(vocab_size=ondevice.VOCAB, hidden_size=hidden, num_hidden_layers=layers, ffn_dim=2 * hidden,
                          num_attention_heads=4, max_position_embeddings=m.max_length, do_layer_norm_before=False,
                          word_embed_proj_dim=hidden, dropout=0.0, activation_function="relu",
                          bos_token_id=0, eos_token_id=1, pad_token_id=2)
    ocfg._attn_implementation = "flash_attention_2"
    ocfg.n_discrete_size, ocfg.face_per_token, ocfg.cond_length = 128, 9, 257
    m.config = ocfg
    m.bos_token_id, m.eos_token_id, m.pad_token_id = 0, 1, 2
    m.transformer = AutoModelForCausalLM.from_config(config=ocfg)
    m.cond_head_proj = torch.nn.Linear(width, hidden)
    m.cond_proj = torch.nn.Linear(width * 2, hidden)
    m.eval()
    gen = torch.Generator().manual_seed(seed)
    with torch.no_grad():
        for mname, module in m.named_modules():
            for pname, param in module.named_parameters(recurse=False):
                name = f"{mname}.{pname}" if mname else pname
                v = torch.from_numpy(mav2._random_values(name, tuple(param.shape), module, gen))
                if specials and name.endswith("lm_head.weight"):
                    v[:3] = torch.randn(v[:3].shape, generator=gen) / np.sqrt(hidden)
                param.copy_(v.half().float())
    return m


def _compare(tmp_path, model, n):
    pc = _prepared_box().pc
    up = mav2.upstream_greedy(model, pc, n)
    mav2.export_meshanything(tmp_path, sd=model.state_dict(), model=model, log=lambda *_: None)
    ref = mav2.MeshAnythingReference(tmp_path)
    cond = ref.encode(point_input.features(pc))
    np.testing.assert_allclose(cond.numpy(), up["cond"].numpy(), rtol=1e-4, atol=1e-4)
    gen = ref.generate(up["cond"], seed=None, max_new_tokens=n, keep_logits=True)
    assert gen.tokens == up["tokens"]
    assert len(gen.logits) == len(up["logits"])
    for mine, theirs in zip(gen.logits, up["logits"]):
        np.testing.assert_allclose(mine, theirs, rtol=1e-4, atol=1e-4)
    tri, _ = ondevice.detokenize(ondevice.mesh_tokens(gen.tokens, n))
    assert tri.shape == up["triangles"].shape and np.allclose(tri, up["triangles"])
    return gen


def test_reference_matches_meshanything_v2(tmp_path):
    """Encoder (Fourier features, cross-attention over the 8192 rows, the two block stacks, the KL mean, the
    projections), prefill of 257 embeddings with OPT's position offset, one-token steps, face ids, greedy choice and
    adjacent_detokenize: the reference gives MeshAnything V2's condition embeddings, tokens, logits and triangles."""
    n = 40
    gen = _compare(tmp_path, _tiny_meshanything(n), n)
    assert len(gen.tokens) == n and not any(t in (0, 1, 2) for t in gen.tokens)  # a long sequence, no specials


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_reference_matches_with_special_tokens(tmp_path, seed):
    """bos/eos/pad possible: a sequence may stop early (eos) or restart its face ids (bos, pad) on both sides."""
    _compare(tmp_path, _tiny_meshanything(60, seed=seed, specials=True), 60)


def test_export_from_a_checkpoint_file_is_the_same(tmp_path):
    """The real export reads Hugging Face's model.safetensors through a memory map, where the tied embed_tokens is not
    stored: the package is byte for byte the one exported from the module's state dict."""
    model = _tiny_meshanything(20)
    sd = {k: v for k, v in model.state_dict().items() if not k.endswith("model.decoder.embed_tokens.weight")}
    specs = [ondevice.TensorSpec(k, "F32", tuple(v.shape), lambda v=v: v.numpy()) for k, v in sd.items()]
    ondevice.write_safetensors(tmp_path / "model.safetensors", specs)
    a = mav2.export_meshanything(tmp_path / "a", sd=model.state_dict(), model=model, log=lambda *_: None)
    b = mav2.export_meshanything(tmp_path / "b", model=model, checkpoint=tmp_path / "model.safetensors",
                                 log=lambda *_: None)
    assert [f["sha256"] for f in a["files"].values()] == [f["sha256"] for f in b["files"].values()]
    assert b["input"] == "points" and b["generation"]["greedy"] and b["generation"]["max_new_tokens"] == 10083
    dec = ondevice.SafetensorsFile(tmp_path / "b" / "decoder.safetensors")
    assert dec.meta_ints("cond_ids") == [] and dec.meta_int("pos_offset") == 2 and dec.meta_ints("spec_hidden") == []
    assert "embed_cond_positions" not in dec


def test_scene_conditions_use_the_servers_input(tmp_path):
    import json
    import shutil

    from mesh_wrappers.pointcloud import estimate_normals

    model = _tiny_meshanything(10)
    mav2.export_meshanything(tmp_path / "pkg", sd=model.state_dict(), model=model, log=lambda *_: None)
    scene = tmp_path / "tiny_room"
    scene.mkdir()
    for oid in ("box_01", "lamp_01"):
        shutil.copy(SCENE / f"{oid}.xyz", scene / f"{oid}.xyz")
    (scene / "scene.json").write_text(json.dumps({"objects": [{"id": "box_01", "points": "box_01.xyz"},
                                                              {"id": "lamp_01", "points": "lamp_01.xyz"}]}))
    info = mav2.export_cloud_conditions(tmp_path / "pkg", scene, log=lambda *_: None)
    assert info["name"] == "cond_tiny_room.safetensors" and info["tensors"] == 2
    f = ondevice.SafetensorsFile(tmp_path / "pkg" / info["name"])
    ref = mav2.MeshAnythingReference(tmp_path / "pkg", parts=("encoder",))
    lamp = _cloud("lamp_01")
    expected, _ = ref.encode_cloud(lamp, 0, normals=estimate_normals(lamp))
    np.testing.assert_allclose(f.numpy("lamp_01").astype(np.float32), expected.numpy(), rtol=2e-3, atol=2e-3)
    assert ondevice.read_manifest(tmp_path / "pkg")["conditions"]["tiny_room"]["sha256"] == info["sha256"]


# ----------------------------------------------------------------------------- quest.py, the app and the report agree
UNITY = ROOT / "unity" / "OnDemandMeshVR" / "Assets"


def _quest():
    import importlib.util

    spec = importlib.util.spec_from_file_location("quest", ROOT / "tools" / "quest" / "quest.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_quest_py_settings_for_meshanything():
    quest = _quest()
    args = quest.build_parser().parse_args(["ondevice", "push", "--model", "meshanything", "--backend", "cpu",
                                            "--precision", "fp32", "--encoder", "demand", "--objects", "box_01"])
    s = quest.ondevice_settings(args)
    assert s["package"] == "ondevice/meshanything" and s["speculator"] is False and s["attempts"] == 1
    assert s["seed"] == 0 and s["objects"] == ["box_01"]
    cs = (UNITY / "Scripts" / "OnDevice" / "OnDeviceReconstructor.cs").read_text(encoding="utf-8")
    assert all(f'"{m}"' in cs for m in quest.ONDEVICE_MODELS)  # the app knows every model quest.py can set
    page = (ROOT / "tools" / "control" / "src" / "SessionPage.cs").read_text(encoding="utf-8")  # the model keys
    assert all(f'new Choice("{m}", "{name}"' in page for m, name in quest.ONDEVICE_MODELS.items())
    session = quest.build_parser().parse_args(["session", "device", "--model", "meshanything"])
    assert quest.ondevice_settings(session)["model"] == "meshanything"


def test_quest_py_never_copies_random_weights(tmp_path, monkeypatch, capsys):
    import json

    quest = _quest()
    folder = tmp_path / "meshanything"
    folder.mkdir()
    (folder / "manifest.json").write_text(json.dumps({"model": "meshanything", "random_weights": True, "files": {}}))
    monkeypatch.setattr(quest, "ONDEVICE_PACKAGES", tmp_path)

    class NoAdb:
        def __getattr__(self, name):
            raise AssertionError("the headset must not be touched")

    args = quest.build_parser().parse_args(["ondevice", "push", "--model", "meshanything"])
    assert quest.push_package(NoAdb(), args, "com.x.app") is None
    assert "random weights" in capsys.readouterr().out


def test_session_summary_of_meshanything_on_the_headset(tmp_path):
    """The OBJ of a MeshAnything V2 run is in the object's frame (its header says so): its accuracy is computed as
    the server's for point clouds, without the canonical frame MeshPad's meshes need."""
    import csv
    import datetime as dt
    import json

    import trimesh

    from benchmarks import quest_report

    t0 = dt.datetime(2026, 11, 29, 12, 0, 0)
    stamp = (t0 + dt.timedelta(seconds=30)).isoformat(timespec="milliseconds")

    def write(name, rows):
        with (tmp_path / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    write("ondevice_load.csv", [
        {"timestamp": stamp, "model": "meshanything", "backend": "cpu", "precision": "fp32", "encoder": "start",
         "part": "encode", "seconds": "3.4", "mb": "0", "object": "box_01",
         "detail": "8192 rows; normals 95 ms; input 97 ms"}])
    # the box itself, in its frame, a little smaller than the reference: an F-score well above 0
    ref_file = ROOT / "data" / "scenes" / "demo_room" / "box_01_ref.npy"
    if not ref_file.exists():
        pytest.skip("data/scenes/demo_room not built: python data/scenes/build_scene.py")
    ref = np.load(ref_file)[:, :3]
    lo, hi = ref.min(0), ref.max(0)
    box = trimesh.creation.box(extents=(hi - lo) * 0.99)
    box.apply_translation((lo + hi) / 2)
    tri = box.vertices[box.faces].reshape(-1, 3)
    (tmp_path / "meshes").mkdir()
    name = "20261129_120030_box_01_a1.obj"
    (tmp_path / "meshes" / name).write_text(
        "# MeshAnything V2 on the headset: box_01, attempt 1, frame object\n"
        + "".join(f"v {x!r} {y!r} {z!r}\n" for x, y, z in tri)
        + "".join(f"f {3 * f + 1} {3 * f + 2} {3 * f + 3}\n" for f in range(len(tri) // 3)), encoding="utf-8")
    write("ondevice_timings.csv", [
        {"timestamp": stamp, "object": "box_01", "model": "meshanything", "backend": "cpu", "precision": "fp32",
         "encoder": "start", "speculator": "0", "sync_readback": "0", "attempt": "1", "seed": "0", "prepare_ms": "",
         "encoder_ms": "", "prefill_ms": "2100", "decode_ms": "330000", "speculator_ms": "0", "steps": "1439",
         "tokens": "1440", "mesh_tokens": "1437", "tokens_per_s": "4.36", "step_ms_p50": "229", "step_ms_p90": "260",
         "cache_positions": "1697", "triangles": "12", "detokenize_error": "0", "truncated": "0", "timed_out": "0",
         "shown": "1", "total_ms": "332500", "rss_mb": "2000", "mesh_file": name}])
    (tmp_path / "session.json").write_text(json.dumps(
        {"link": "device", "package": "com.x.app", "started_pc": t0.timestamp(), "ended_pc": t0.timestamp() + 400,
         "clock_offset_s": {"start": 0.0, "end": 0.0}, "headset_utc_offset_s": None,
         "ondevice": {"model": "meshanything", "backend": "cpu", "precision": "fp32", "encoder": "start",
                      "speculator": False, "max_new_tokens": 4000, "time_budget_s": 600, "scene": "demo_room"}}))
    q = quest_report.ondevice_quality(tmp_path, "demo_room")[name]
    assert q["fscore@0.01"] > 0.9  # in the object's frame: no rescaling to the canonical box
    text = quest_report.summarize(tmp_path)
    assert "meshanything, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), " \
           "ingresso: le nuvole degli oggetti" in text
    assert "normali, punti e codifica delle nuvole 3.4 s ciascuno (1)" in text and "di cui normali 95 ms" in text
    assert "greedy: uno per oggetto" in text and "| box_01 | 1 | 1440 | 1439 |" in text


def test_random_checkpoint_has_the_keys_the_wrapper_loads(tmp_path, monkeypatch):
    """The full-size random checkpoint (export_ondevice.py --random-weights) must load through the wrapper's own
    strict loader as the real one does: checked on the key list and shapes (no 2 GB written here)."""
    model = mav2.meta_model()
    expected = {k: tuple(v.shape) for k, v in model.state_dict().items()}
    written = {}

    def fake_write(path, specs, metadata=None):
        written.update({s.name: tuple(s.shape) for s in specs})
        return {"name": Path(path).name, "bytes": 0, "sha256": "", "tensors": len(specs)}

    monkeypatch.setattr(ondevice, "write_safetensors", fake_write)
    mav2.random_checkpoint(tmp_path / "x.safetensors", log=lambda *_: None)
    tied = {k for k in expected if k.endswith("model.decoder.embed_tokens.weight")}
    assert set(written) == set(expected) - tied and all(written[k] == expected[k] for k in written)
