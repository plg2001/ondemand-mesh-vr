"""On-device packages (models/mesh_wrappers/ondevice.py): file format, and the reference of what the app computes
against MeshPad's own code. No weights needed: the decoder is checked on a tiny ShapeOPT with random weights (same
classes, 24 layers so that the speculator reads the same hidden states), with transformers' own generate loop."""
import time
import types

import numpy as np
import pytest

from mesh_wrappers import ondevice


def _upstream():
    """MeshPad's classes (third_party), or skip."""
    from mesh_wrappers import flash_shim
    from mesh_wrappers.meshpad import MeshPadWrapper

    w = MeshPadWrapper()
    if not w.repo_available():
        pytest.skip("MeshPad code not installed (python models/setup_models.py --models meshpad --skip-weights)")
    flash_shim.install()  # the decoder hard-wires flash_attention_2, as on the edge server
    _, speculator_cls = w._import_upstream()
    return speculator_cls


def test_safetensors_round_trip_and_standard_reader(tmp_path):
    a = np.arange(12, dtype=np.float32).reshape(3, 4)
    b = (np.arange(6, dtype=np.float16) / 3).reshape(2, 3)
    c = np.array([7, -1, 3], dtype=np.int32)
    specs = [ondevice.TensorSpec("a", "F32", a.shape, lambda: a), ondevice.TensorSpec("b.w", "F16", b.shape, lambda: b),
             ondevice.TensorSpec("c", "I32", c.shape, lambda: c)]
    info = ondevice.write_safetensors(tmp_path / "x.safetensors", specs, {"layers": 3})
    assert info["tensors"] == 3 and info["sha256"] == ondevice.file_sha256(tmp_path / "x.safetensors")
    f = ondevice.SafetensorsFile(tmp_path / "x.safetensors")
    assert f.meta_int("layers") == 3 and f.names() == ["a", "b.w", "c"]
    np.testing.assert_array_equal(f.numpy("a"), a)
    np.testing.assert_array_equal(f.numpy("b.w"), b)
    np.testing.assert_array_equal(f.numpy("c"), c)
    from safetensors.numpy import load_file  # the reference implementation reads it too

    loaded = load_file(str(tmp_path / "x.safetensors"))
    np.testing.assert_array_equal(loaded["b.w"], b)
    with pytest.raises(ValueError):
        ondevice.write_safetensors(tmp_path / "y.safetensors", [ondevice.TensorSpec("a", "F32", (2,), lambda: a)])


def test_splitmix64_matches_the_published_sequence():
    rng = ondevice.SplitMix64(0)
    assert [rng.next_u64() for _ in range(3)] == [0xE220A8397B1DCDAF, 0x6E789E6AA1B965F4, 0x06C45D188009454F]
    u = [ondevice.SplitMix64(42).uniform() for _ in range(5)]
    assert all(0 <= x < 1 for x in u)


def test_sampling_probs_match_transformers_warpers():
    import torch
    from transformers.generation.logits_process import TemperatureLogitsWarper, TopKLogitsWarper, TopPLogitsWarper

    rng = np.random.default_rng(1)
    for _ in range(20):
        logits = rng.normal(0, 3, size=ondevice.VOCAB).astype(np.float32)
        s = torch.from_numpy(logits)[None].double()
        for warper in (TemperatureLogitsWarper(0.5), TopKLogitsWarper(10), TopPLogitsWarper(0.8)):
            s = warper(None, s)
        expected = torch.softmax(s, dim=-1)[0].numpy()
        np.testing.assert_allclose(ondevice.sampling_probs(logits), expected, atol=1e-12)
    flat = np.zeros(ondevice.VOCAB, np.float32)
    assert ondevice.sample_token(flat, None) == 0  # greedy: first index on ties


def test_sampled_tokens_follow_the_distribution():
    logits = np.zeros(ondevice.VOCAB, np.float32)
    logits[[5, 9, 40]] = [3.0, 2.5, 2.0]
    p = ondevice.sampling_probs(logits)
    rng = ondevice.SplitMix64(7)
    draws = np.bincount([ondevice.sample_token(logits, rng) for _ in range(4000)], minlength=ondevice.VOCAB)
    assert set(np.flatnonzero(draws)) <= set(np.flatnonzero(p))
    np.testing.assert_allclose(draws / 4000, p, atol=0.03)


def test_face_ids_follow_meshpads_loop_embedding():
    import torch

    _upstream()
    from meshpad.models.base import OPTLoopEmbedding

    emb = OPTLoopEmbedding(10, 1, ondevice.N_DISCRETE)
    with torch.no_grad():
        emb.weight[:, 0] = torch.arange(10, dtype=torch.float32)  # the embedding of face id f is f itself
    emb.init_state(torch.zeros(1, 1))
    seq = [0, 131, *range(3, 12), 20, 21, 22, 30, 31, 32, 131, 40, 41, 42, 43, 44, 45, 46, 47, 48, 50, 1]
    chunks = [seq[:2], seq[2:5], seq[5:8], [seq[8]], seq[9:12], seq[12:]]  # 1 or 3 tokens per step, as generation
    expected = []
    for chunk in chunks:
        expected += emb(input_ids=torch.tensor([chunk]))[0, :, 0].round().long().tolist()
    faces = ondevice.FaceIds()
    assert [faces.next(t) for t in seq] == expected


def test_detokenize_matches_meshpads_loop_detokenize():
    import torch

    _upstream()
    from meshpad.models.base import MeshPadBase

    fake = types.SimpleNamespace(args=types.SimpleNamespace(n_max_triangles=1600), pad_id=-1,
                                 n_discrete_size=ondevice.N_DISCRETE, coor_continuous_range=(-0.5, 0.5))
    rng = np.random.default_rng(3)
    strip = lambda n: list(rng.integers(0, 128, size=n))  # noqa: E731
    cases = [
        [128, *strip(9), *strip(3), *strip(3), 128, *strip(9), *strip(3), -1],  # two strips
        [*strip(9), *strip(6), 128, *strip(9), -1, *strip(3)],                  # stops at the first pad
        [*strip(5), -1],                                                        # unfinished triangle: error
        [*strip(9), -1],                                                        # one triangle only: error
        [128, *strip(9), *strip(2), 128, *strip(9), -1],                        # strip cut mid-vertex: error
    ]
    for tokens in cases:
        up = MeshPadBase.loop_detokenize(fake, torch.tensor([tokens]))[0].numpy()
        tri, error = ondevice.detokenize(tokens)
        valid = up[np.all(np.isfinite(up.reshape(-1, 9)), axis=1)]
        np.testing.assert_allclose(tri, valid)
        assert error == bool(np.isfinite(up[-1, -1, -1]) and up[-1, -1, -1] == 0)


def test_mesh_tokens_drop_the_first_and_last_slot():
    assert ondevice.mesh_tokens([0, 131, 10, 11, 1], 8) == [128, 7, 8, -1, -1, -1]
    assert ondevice.mesh_tokens([0, 131, 10, 11, 12, 13], 6) == [128, 7, 8, 9]  # truncated: the last id is dropped


def _tiny_shapeopt(layers=24, hidden=32, heads=4, ffn=64, cond_len=10, seed=0):
    import torch

    speculator_cls = _upstream()
    from meshpad.models.shape_opt_addition import ShapeOPT, ShapeOPTConfig

    cfg = ShapeOPTConfig(vocab_size=ondevice.VOCAB, hidden_size=hidden, num_hidden_layers=layers, ffn_dim=ffn,
                         num_attention_heads=heads, max_position_embeddings=400, max_condition_length=60,
                         do_layer_norm_before=False, word_embed_proj_dim=hidden, dropout=0.0,
                         bos_token_id=0, eos_token_id=1, pad_token_id=2)
    cfg._attn_implementation = "flash_attention_2"
    cfg.n_discrete_size, cfg.face_per_token, cfg.cond_length, cfg.max_vertices = ondevice.N_DISCRETE, 9, cond_len, 800
    torch.manual_seed(seed)
    model = ShapeOPT(cfg).eval()
    spec = speculator_cls(emb_dim=4 * hidden, inner_dim=0, vocab_size=ondevice.VOCAB, n_predict=2, tie_weights=False,
                          scale_input=False).eval()
    with torch.no_grad():
        for p in list(model.parameters()) + list(spec.parameters()):
            p.normal_(0, 0.35 if p.dim() > 1 else 0.1)
            if p.dim() == 1 and p.shape[0] == hidden:
                p.add_(1.0)  # layer-norm-like scales around 1
            p.copy_(p.half().float())  # the package stores fp16 values: give both sides the same numbers
        model.lm_head.weight[:3] = 0  # no bos/eos/pad from random weights: a long sequence to compare
    return cfg, model, spec


def _tiny_package(tmp_path, cfg, model, spec, max_new_tokens):
    dec_specs, dec_meta = ondevice.decoder_parts(model.state_dict(), "", cfg, cfg.cond_length)
    spec_specs, spec_meta = ondevice.speculator_parts(spec.state_dict())
    files = {"decoder": ondevice.write_safetensors(tmp_path / "decoder.safetensors", dec_specs, dec_meta),
             "speculator": ondevice.write_safetensors(tmp_path / "speculator.safetensors", spec_specs, spec_meta)}
    ondevice.write_manifest(tmp_path, ondevice.meshpad_manifest(files, max_new_tokens))
    return ondevice.MeshPadReference(tmp_path, parts=("decoder", "speculator"))


@pytest.mark.parametrize("use_speculator", [False, True])
def test_reference_decoder_matches_meshpad_generate(tmp_path, use_speculator):
    """Prefill, cache split (past keys + this step's keys, one softmax), positions, face ids, post-LN layers and the
    speculator's 3-token steps: the same greedy tokens and logits as MeshPad's _sample in transformers' generate."""
    import torch

    n = 40
    cfg, model, spec = _tiny_shapeopt()
    ref = _tiny_package(tmp_path, cfg, model, spec, n)
    cond = torch.randn(1, cfg.cond_length, cfg.hidden_size)
    ids = torch.tensor([[0, 1]])
    with torch.no_grad():
        out = model.generate(inputs_embeds=cond, max_new_tokens=n, bos_token_id=0, eos_token_id=1, pad_token_id=2,
                             input_conditional_ids=ids, input_conditional_face_ids=ids.clone(),
                             attention_mask=torch.ones((1, 2 + cfg.cond_length), dtype=torch.long),
                             speculator=spec if use_speculator else None, do_sample=False, num_beams=1,
                             return_dict_in_generate=True, output_logits=True)
    expected = out["sequences"][0].tolist()
    gen = ref.generate(cond[0], seed=None, max_new_tokens=n, speculator=use_speculator, keep_logits=True)
    assert gen.tokens == expected
    assert len(gen.logits) == len(out["logits"])
    for mine, theirs in zip(gen.logits, out["logits"]):
        np.testing.assert_allclose(mine, theirs[0].numpy(), rtol=1e-4, atol=1e-4)
    if use_speculator:
        assert gen.steps < len(gen.tokens) - 1  # several 3-token steps really happened
        assert any(s is not None for s in gen.spec)


class _WritesAsMeshPad(ondevice.MeshPadReference):
    """The tiny random decoder repeats one token; this one writes the bos first, as MeshPad does, then coordinates about as
    likely as each other and a separator (a pass of one token) now and then."""

    @staticmethod
    def _shape(logits, first):
        logits = logits * 0.03
        logits[[ondevice.BOS, ondevice.EOS, ondevice.PAD]] = -100.0
        logits[ondevice.BOS if first else ondevice.SEP] = logits.max() + (100.0 if first else 0.0)
        return logits

    def prefill(self, cond):
        logits, state, kv = super().prefill(cond)
        return self._shape(logits, True), state, kv

    def step(self, *args):
        logits, state, kv = super().step(*args)
        return self._shape(logits, False), state, kv

    def speculate(self, state, token):
        return tuple(max(t, 3) for t in super().speculate(state, token))  # coordinates: an eos would end it at once


def _sampled(tmp_path, n=70):
    import torch

    cfg, model, spec = _tiny_shapeopt()
    _tiny_package(tmp_path, cfg, model, spec, n)
    cond = torch.randn(cfg.cond_length, cfg.hidden_size, generator=torch.Generator().manual_seed(4))
    return _WritesAsMeshPad(tmp_path, parts=("decoder", "speculator")), cond


def test_a_sampled_generation_resumes_with_the_draws_it_would_have_made(tmp_path):
    """MeshPad samples: the headset that goes on from the edge's tokens must use the random numbers the edge would have used
    next, one per pass, whatever the pass it was at. The edge does not send the bos the sequence begins with."""
    ref, cond = _sampled(tmp_path)
    for seed in (0, 1):
        whole = ref.sample_tokens(cond, seed=seed, max_new_tokens=70)
        assert whole.tokens[0] == ondevice.BOS and whole.tokens.count(ondevice.SEP) > 2
        assert whole.tokens != ref.sample_tokens(cond, seed=None, max_new_tokens=70).tokens  # really sampled
        ends = [1]
        while ends[-1] < len(whole.tokens):
            ends.append(ends[-1] + (1 if whole.tokens[ends[-1]] in ondevice.SPECIAL else 3))
        for end in ends[1:-1]:
            for received in (whole.tokens[:end], whole.tokens[1:end]):  # with the bos, and as the edge sends them
                got = ref.sample_tokens(cond, seed=seed, max_new_tokens=70, resume=received)
                assert got.tokens == whole.tokens and got.resumed == end, (seed, end)


def test_the_same_weights_are_recognised_on_another_pc(tmp_path):
    """A package written on another PC is another file (RADIO's position table is computed there, and the last digits depend on
    the processor), but it holds the same official weights: that is what an encoding has to match."""
    source = {"addition.pth": "a" * 64, "speculator.pth": "b" * 64, "radio": "c" * 64}
    here = {"id": "1", "source": source}
    there = {"id": "2", "source": dict(reversed(list(source.items())))}
    assert ondevice.weights_id(here) == ondevice.weights_id(there) == "e1f4d4a400a99dee"  # as StreamingSelfTest.Weights
    assert ondevice.weights_id({"source": {**source, "addition.pth": "d" * 64}}) != ondevice.weights_id(here)
    for unknown in ({}, {"source": {}}, {"source": {**source, "radio": None}}):  # nothing to recognise them by
        assert ondevice.weights_id(unknown) == ""


# ----------------------------------------------------------------------------- the app, quest.py and the report agree
UNITY = ondevice.CHECKPOINTS.parent / "unity" / "OnDemandMeshVR" / "Assets"


def _quest():
    import importlib.util

    spec = importlib.util.spec_from_file_location("quest", ondevice.CHECKPOINTS.parent / "tools" / "quest" / "quest.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_file_names_shared_by_the_app_and_quest_py():
    quest = _quest()
    cs = (UNITY / "Scripts" / "OnDevice" / "OnDeviceReconstructor.cs").read_text(encoding="utf-8")
    assert f'FileName = "{quest.ONDEVICE_FILE}"' in cs
    assert f'Timings = "{quest.ONDEVICE_RESULTS[0]}", Load = "{quest.ONDEVICE_RESULTS[1]}", ' \
           f'Meshes = "{quest.ONDEVICE_MESHES}"' in cs
    assert f'package = "{quest.ONDEVICE_DIR}/meshpad"' in cs


def test_ondevice_settings_written_by_quest_py_are_read_by_the_app():
    import re

    quest = _quest()
    args = quest.build_parser().parse_args(["ondevice", "push", "--backend", "cpu", "--precision", "fp32",
                                            "--encoder", "pc", "--no-speculator", "--sync-readback",
                                            "--max-new-tokens", "3000", "--time-budget-s", "120",
                                            "--objects", "box_01,lamp_01"])
    settings = quest.ondevice_settings(args)
    assert settings["package"] == "ondevice/meshpad" and settings["speculator"] is False
    assert settings["objects"] == ["box_01", "lamp_01"]
    assert quest.ondevice_settings(quest.build_parser().parse_args(["ondevice", "push"]))["objects"] == []
    cs = (UNITY / "Scripts" / "OnDevice" / "OnDeviceReconstructor.cs").read_text(encoding="utf-8")
    fields = set(re.findall(r"public (?:string|bool|int|float|string\[\]) (\w+)(?: =|;)", cs.split("class DeviceResult")[0]))
    assert set(settings) | {"conditions"} <= fields  # JsonUtility fills the fields with the same names


def test_csv_columns_the_report_reads_are_written_by_the_app():
    cs = (UNITY / "Scripts" / "OnDevice" / "OnDeviceReconstructor.cs").read_text(encoding="utf-8")
    report = (ondevice.CHECKPOINTS.parent / "benchmarks" / "quest_report.py").read_text(encoding="utf-8")
    import re

    timing_header = cs.split("Append(Timings,")[1].split("string.Join")[0]  # the header's string pieces, joined by +
    columns = set("".join(re.findall(r'"([^"]*)"', timing_header)).split(","))
    load_columns = set(re.search(r'"(timestamp,model,backend,precision,encoder,part[^"]*)"', cs).group(1).split(","))
    used = set(re.findall(r"_f\(r, ['\"](\w+)['\"]\)", report.split("def ondevice_lines")[1].split("def write_report")[0]))
    used |= set(re.findall(r"r\.get\(['\"](\w+)['\"]", report.split("def ondevice_lines")[1].split("def write_report")[0]))
    assert used - {"part"} <= columns | load_columns, sorted(used - columns - load_columns)


def test_session_summary_of_a_run_on_the_headset(tmp_path):
    import csv
    import datetime as dt
    import json

    from benchmarks.quest_report import FPS_FIELDS, summarize

    t0 = dt.datetime(2026, 11, 24, 12, 0, 0)
    start = t0.timestamp()

    def write(name, rows):
        with (tmp_path / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    write("ondevice_load.csv", [
        {"timestamp": (t0 + dt.timedelta(seconds=8)).isoformat(timespec="milliseconds"), "model": "meshpad",
         "backend": "gpu", "precision": "fp16", "encoder": "start", "part": "encoder", "seconds": "6.1", "mb": "1210",
         "object": "", "detail": ""},
        {"timestamp": (t0 + dt.timedelta(seconds=9)).isoformat(timespec="milliseconds"), "model": "meshpad",
         "backend": "gpu", "precision": "fp16", "encoder": "start", "part": "encode", "seconds": "0.8", "mb": "0",
         "object": "box_01", "detail": ""}])
    write("ondevice_timings.csv", [
        {"timestamp": (t0 + dt.timedelta(seconds=40)).isoformat(timespec="milliseconds"), "object": "box_01",
         "model": "meshpad", "backend": "gpu", "precision": "fp16", "encoder": "start", "speculator": "1",
         "sync_readback": "0", "attempt": "1", "seed": "0", "encoder_ms": "0", "prefill_ms": "891", "decode_ms": "10882",
         "speculator_ms": "719", "steps": "75", "tokens": "202", "mesh_tokens": "199", "tokens_per_s": "18.6",
         "step_ms_p50": "145", "step_ms_p90": "147", "cache_positions": "401", "triangles": "39",
         "detokenize_error": "0", "truncated": "0", "timed_out": "0", "shown": "1", "total_ms": "11900",
         "rss_mb": "2100", "mesh_file": ""}])
    fps = [{"headset_time": start + s, "pid": 1, "process": "com.x.app", "fps": 20 if 28 <= s <= 40 else 72,
            "fps_target": 72, "stale": 0, "app_ms": 6.0, "temp_c": 30, "free_mb": 1500} for s in range(1, 60)]
    with (tmp_path / "fps.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FPS_FIELDS)
        w.writeheader()
        w.writerows(fps)
    (tmp_path / "session.json").write_text(json.dumps(
        {"link": "device", "package": "com.x.app", "started_pc": start, "ended_pc": start + 60,
         "clock_offset_s": {"start": 0.0, "end": 0.0}, "headset_utc_offset_s": None,
         "ondevice": {"model": "meshpad", "backend": "gpu", "precision": "fp16", "encoder": "start",
                      "speculator": True, "max_new_tokens": 4000, "time_budget_s": 300}}))
    text = summarize(tmp_path)
    assert "nessuno: il modello gira sul visore" in text and "Mesh generate sul visore: 1" in text
    assert "meshpad, Sentis GPU, pesi del decoder in fp16, encoder sul visore, all'avvio (poi liberato)" in text
    assert "encoder 6.1 s (1210 MB)" in text and "codifica degli schizzi 0.8 s ciascuno (1)" in text
    assert "| box_01 | 1 | 202 | 75 | 891 | 10.9 | 18.6 | 145 | 39 | mostrata | – | 11.9 |" in text
    assert "**Mentre il visore genera** (12 s): fps mediana 20" in text


@pytest.mark.parametrize("seeds", [[None, None, None], [0, 1, 2]])
def test_batched_generation_gives_each_object_its_own_tokens(tmp_path, seeds):
    """Several sequences in one decoder pass (models/mesh_wrappers/meshpad_batch.py): each gets the tokens and logits it
    gets alone, greedy and sampled, even when they finish at different passes and leave the batch."""
    import torch

    from mesh_wrappers.meshpad_batch import BatchedMeshPad, BatchStats

    n = 40
    cfg, model, spec = _tiny_shapeopt()
    ref = _tiny_package(tmp_path, cfg, model, spec, n)
    torch.manual_seed(1)
    conds = [torch.randn(cfg.cond_length, cfg.hidden_size) for _ in range(3)]
    alone = [ref.generate(c, seed=s, max_new_tokens=n) for c, s in zip(conds, seeds)]
    stats = BatchStats()
    together = BatchedMeshPad(tmp_path).generate(conds, seeds, max_new_tokens=n, stats=stats)
    for a, t in zip(alone, together):
        assert t.tokens == a.tokens and t.spec == a.spec and t.steps == a.steps
    assert stats.passes == max(a.steps for a in alone)
    assert stats.batch_sizes[0] == 3


def test_batched_sequences_leave_the_batch_when_they_finish(tmp_path):
    import torch

    from mesh_wrappers.meshpad_batch import BatchedMeshPad, BatchStats

    cfg, model, spec = _tiny_shapeopt()
    with torch.no_grad():  # the "&" token as likely as a frequent coordinate: sampled sequences get different lengths
        model.lm_head.weight[ondevice.SEP] = model.lm_head.weight[65]
    ref = _tiny_package(tmp_path, cfg, model, spec, 60)
    torch.manual_seed(0)
    conds = [torch.randn(cfg.cond_length, cfg.hidden_size) for _ in range(2)]
    alone = [ref.generate(c, seed=s, max_new_tokens=60) for c, s in zip(conds, [0, 100])]
    assert alone[0].steps != alone[1].steps
    stats = BatchStats()
    out = BatchedMeshPad(tmp_path).generate(conds, [0, 100], max_new_tokens=60, stats=stats)
    assert [o.tokens for o in out] == [a.tokens for a in alone]
    assert stats.passes == max(a.steps for a in alone) and stats.batch_sizes[-1] == 1  # one left the batch


def test_sequences_joining_a_running_batch_get_their_own_tokens(tmp_path, monkeypatch):
    """The server's --batch: sequences that join after others have run some passes, one that leaves while the others go
    on (the last row moves into its place), the cache growing and dropping the slots nobody sees any more: each
    sequence still gets the tokens it gets alone."""
    import torch

    from mesh_wrappers import meshpad_batch
    from mesh_wrappers.meshpad_batch import Batch, BatchedMeshPad, complete

    monkeypatch.setattr(meshpad_batch, "GROW", 4)  # the cache grows every 4 passes
    drops = []
    resize = Batch._resize

    def spy(self, row_cap, slot_cap, drop_to=None):
        drops.append(drop_to)
        return resize(self, row_cap, slot_cap, drop_to)

    monkeypatch.setattr(Batch, "_resize", spy)
    cfg, model, spec = _tiny_shapeopt()
    ref = _tiny_package(tmp_path, cfg, model, spec, 90)
    torch.manual_seed(2)
    conds = [torch.randn(cfg.cond_length, cfg.hidden_size) for _ in range(3)]
    limits, seeds = [30, 90, 45], [0, 1, None]
    alone = [ref.generate(c, seed=s, max_new_tokens=m) for c, s, m in zip(conds, seeds, limits)]
    batch = Batch(BatchedMeshPad(tmp_path))
    joins = {0: [0], 3: [1], 7: [2]}  # pass -> sequences joining before it
    outs, k = {}, 0
    while len(batch) or k <= max(joins):
        for i in joins.get(k, []):
            batch.add(i, conds[i], seeds[i], limits[i])
        for f in batch.step():
            outs[f.key] = complete(f)
        k += 1
    for i, a in enumerate(alone):
        assert outs[i].tokens == a.tokens and outs[i].spec == a.spec and outs[i].steps == a.steps
    assert any(d is not None for d in drops)  # slots dropped once the first sequence had left
    assert batch.cache is None and batch.length == batch.gen.prefix  # empty: memory released


def test_batch_worker_serves_requests_from_other_threads(tmp_path):
    """BatchWorker (the server's thread): requests join the running batch, at most max_rows at a time, each gets its
    own tokens; one past its time budget is taken out of the batch (BudgetExceeded, what was generated so far)."""
    import torch

    from mesh_wrappers.meshpad_batch import BatchedMeshPad, BatchWorker, BudgetExceeded, complete

    cfg, model, spec = _tiny_shapeopt()
    ref = _tiny_package(tmp_path, cfg, model, spec, 40)
    torch.manual_seed(3)
    conds = [torch.randn(cfg.cond_length, cfg.hidden_size) for _ in range(3)]
    alone = [ref.generate(c, seed=s, max_new_tokens=40) for c, s in zip(conds, [0, 1, 2])]
    worker = BatchWorker(BatchedMeshPad(tmp_path), max_rows=2)
    try:
        futures = [worker.submit(c, s) for c, s in zip(conds, [0, 1, 2])]
        done = [f.result(timeout=120) for f in futures]
        assert [complete(f).tokens for f in done] == [a.tokens for a in alone]
        assert max(f.rows_max for f in done) == 2
        first_end = min(f.key.t_join + f.out.seconds for f in done[:2])
        assert done[2].key.t_join >= first_end - 1e-3  # the third waited for a free row
        late = worker.submit(conds[0], 0, budget_s=1e-6)
        with pytest.raises(BudgetExceeded) as e:
            late.result(timeout=120)
        assert e.value.finished.out.truncated
    finally:
        worker.close()
    assert worker.running == 0


def _sketch_png(side: int) -> bytes:
    import io

    from PIL import Image, ImageDraw

    img = Image.new("L", (224, 224), 255)
    ImageDraw.Draw(img).rectangle([112 - side, 112 - side, 112 + side, 112 + side], outline=0, width=3)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_server_generates_sketch_requests_together(tmp_path, monkeypatch):
    """edge.server --batch: sketch requests are not serialised by the model lock, they are generated in the same batch
    (X-Batch-Max, log batch_max), and /health tells the client how many requests it may keep open."""
    import threading

    import torch
    from fastapi.testclient import TestClient

    from edge.reconstruction import BatchedSketchBackend
    from edge.server import create_app
    from mesh_wrappers import meshpad_batch
    from mesh_wrappers.meshpad_batch import Batch

    cfg, model, spec = _tiny_shapeopt()
    _tiny_package(tmp_path, cfg, model, spec, 60)
    step = Batch.step

    def slow_step(self):  # a few ms per pass: the three requests surely overlap
        time.sleep(0.005)
        return step(self)

    monkeypatch.setattr(Batch, "step", slow_step)
    tetra = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 0, 0], [0, 1, 0], [0, 0, 1]],
                      [[0, 0, 0], [0, 0, 1], [1, 0, 0]], [[1, 0, 0], [0, 1, 0], [0, 0, 1]]], dtype=np.float32) - 0.3
    monkeypatch.setattr(meshpad_batch, "detokenize", lambda toks: (tetra, False))  # random weights draw no mesh

    def encode(strokes):  # the tiny package has no image encoder: one fixed embedding per sketch
        g = torch.Generator().manual_seed(int(strokes.sum()))
        return torch.randn(cfg.cond_length, cfg.hidden_size, generator=g)

    backend = BatchedSketchBackend(3, device="cpu", folder=tmp_path, encode=encode, warm_up=False)
    try:
        with TestClient(create_app(backend, log_csv=None, verbose=False)) as client:
            health = client.get("/health").json()
            assert health["max_batch"] == 3 and health["generating"] == 0 and health["input"] == "sketch"
            pngs = [_sketch_png(s) for s in (40, 60, 80)]
            replies = [None] * 3

            def send(i):
                replies[i] = client.post(f"/reconstruct?format=sketch&object_id=o{i}&seed=0", content=pngs[i])

            threads = [threading.Thread(target=send, args=(i,)) for i in range(3)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            assert [r.status_code for r in replies] == [200] * 3, [r.text for r in replies]
            assert max(int(r.headers["X-Batch-Max"]) for r in replies) >= 2
            rows = client.get("/requests").text.splitlines()
            assert len(rows) == 4 and "batch_max" in rows[0]
    finally:
        backend.close()


def _streaming_backend(tmp_path, monkeypatch, broken=()):
    """BatchedSketchBackend on the tiny package. detokenize is replaced (random weights draw no mesh): two triangles, and
    an error for the calls listed in ``broken``."""
    import torch

    from edge.reconstruction import BatchedSketchBackend
    from mesh_wrappers import meshpad_batch

    cfg, model, spec = _tiny_shapeopt()
    _tiny_package(tmp_path, cfg, model, spec, 60)
    tri = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 0, 0], [0, 1, 0], [0, 0, 4]]], dtype=np.float32)
    calls = []

    def detokenize(tokens):
        calls.append(list(tokens))
        return tri, len(calls) in broken

    monkeypatch.setattr(meshpad_batch, "detokenize", detokenize)
    cond = torch.randn(cfg.cond_length, cfg.hidden_size, generator=torch.Generator().manual_seed(1))
    return BatchedSketchBackend(3, device="cpu", folder=tmp_path, encode=lambda strokes: cond, warm_up=False), cond


def test_meshpad_tokens_are_streamed_while_generated(tmp_path, monkeypatch):
    """stream=1 with MeshPad: the tokens of each pass as they come, without the bos it starts with (the app's decoder
    would stop there), and at the end how to place their triangles in the mesh's frame."""
    import json

    from fastapi.testclient import TestClient

    from edge.server import create_app

    backend, cond = _streaming_backend(tmp_path, monkeypatch)
    try:
        whole = backend.decoder.generate([cond], [0])[0].tokens
        want = whole[1:] if whole[0] == ondevice.BOS else whole
        with TestClient(create_app(backend, log_csv=None, verbose=False)) as client:
            assert client.get("/health").json()["stream"] is True
            r = client.post("/reconstruct?format=sketch&stream=1&object_id=o&seed=0", content=_sketch_png(60))
            lines = [json.loads(line) for line in r.text.splitlines()]
            assert lines[0] == {"start": {"seed": 0}}  # the draws of this attempt: the headset may have to go on with them
            pieces = [line["t"] for line in lines if "t" in line]
            assert len(pieces) > 1 and sum(pieces, []) == want
            done = lines[-1]["done"]
            assert done["raw_triangles"] == 2 and done["centre"] == [0.5, 0.5, 2.0] and done["scale"] == 0.25
            assert done["tokens"] == len(whole)
    finally:
        backend.close()


def test_meshpad_sequence_that_fails_after_its_pieces_were_shown(tmp_path, monkeypatch):
    """Pieces already shown cannot be taken back: the request ends with a 503 (the app forgets them and asks again) and
    the same sketch then starts from the next attempt. Without streaming the attempts follow each other as before."""
    from edge.reconstruction import ReconstructionError

    strokes = np.zeros((224, 224), bool)
    strokes[50:60] = True
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()
    backend, cond = _streaming_backend(tmp_path / "a", monkeypatch, broken=(1,))
    try:
        with pytest.raises(ReconstructionError) as e:
            backend.reconstruct_sketch(strokes, 0, on_tokens=lambda ids: True)
        assert e.value.status_code == 503
        got, said = [], []
        rec = backend.reconstruct_sketch(strokes, 0, on_tokens=lambda ids: got.extend(ids), on_start=said.append)
        assert said == [{"seed": 1}]
        second = backend.decoder.generate([cond], [1])[0].tokens
        assert rec.info["attempts"] == 2 and got == (second[1:] if second[0] == ondevice.BOS else second)
    finally:
        backend.close()
    backend, _ = _streaming_backend(tmp_path / "b", monkeypatch, broken=(1,))
    try:
        assert backend.reconstruct_sketch(strokes, 0).info["attempts"] == 2
    finally:
        backend.close()


def test_meshpad_drops_the_object_of_a_client_that_left(tmp_path, monkeypatch):
    from edge.reconstruction import ReconstructionError

    backend, _ = _streaming_backend(tmp_path, monkeypatch)
    try:
        with pytest.raises(ReconstructionError) as e:
            backend.reconstruct_sketch(np.ones((224, 224), bool), 0, on_tokens=lambda ids: False)
        assert e.value.status_code == 499
        assert backend.reconstruct_sketch(np.ones((224, 224), bool), 0).info["tokens"] > 0  # the others go on
        assert (backend.state()["generating"], backend.state()["waiting"]) == (0, 0)
    finally:
        backend.close()


def test_the_server_gives_meshpads_encodings_too(tmp_path, monkeypatch):
    """POST /condition with MeshPad and --batch: what the headset's decoder needs to make the mesh, or to finish it, by
    itself; with the identity of the weights, the same on every PC."""
    import json

    from fastapi.testclient import TestClient

    from edge.server import create_app

    backend, cond = _streaming_backend(tmp_path, monkeypatch)
    manifest = json.loads((tmp_path / ondevice.MANIFEST).read_text(encoding="utf-8"))
    backend.manifest["source"] = {"addition.pth": "a" * 64}
    try:
        with TestClient(create_app(backend, log_csv=None, verbose=False)) as client:
            assert client.get("/health").json()["condition"] is True
            r = client.post("/condition?object_id=o", content=_sketch_png(60))
            assert r.status_code == 200, r.text
            got = np.frombuffer(r.content, "<f2").reshape(int(r.headers["X-Rows"]), int(r.headers["X-Hidden"]))
            np.testing.assert_array_equal(got, cond.numpy().astype("<f2"))
            assert r.headers["X-Package"] == manifest["id"]
            assert r.headers["X-Weights"] == ondevice.weights_id(backend.manifest) != ""
            assert client.get("/health").json()["weights"] == r.headers["X-Weights"]
    finally:
        backend.close()


def test_sketches_are_encoded_on_the_gpu_only_when_it_has_room(monkeypatch):
    """The GT 1030 (2 GB) keeps RADIO on the CPU, the lab's RTX 3090 runs it on the GPU; a chosen device is kept."""
    import types

    import torch

    from mesh_wrappers.loading import radio_device

    for gb, want in ((2, "cpu"), (24, "cuda")):
        monkeypatch.setattr(torch.cuda, "get_device_properties", lambda d, gb=gb: types.SimpleNamespace(total_memory=gb * 2**30))
        assert radio_device("cuda") == want
        assert radio_device("cuda", "cpu") == "cpu" and radio_device("cuda", "cuda") == "cuda"
    assert radio_device("cpu") == "cpu"


def test_strip_decoder_matches_loop_detokenize():
    """StripDecoder (the growing mesh: triangles as their tokens arrive) against detokenize on whole sequences and on
    prefixes, broken strips and specials included: a break that stops loop_detokenize stops it for good."""
    rng = np.random.default_rng(0)
    for _ in range(40):
        seq = []
        for _ in range(rng.integers(1, 10)):
            n = 3 * int(rng.integers(3, 9)) if rng.random() < 0.85 else int(rng.integers(1, 20))
            seq += [int(c) for c in rng.integers(3, 131, n)] + [ondevice.SEP]
        if rng.random() < 0.3:
            seq.insert(int(rng.integers(0, len(seq))), ondevice.PAD)
        seq.append(ondevice.EOS)
        for k in {len(seq), *(int(i) for i in rng.integers(0, len(seq) + 1, 4))}:
            want, _ = ondevice.detokenize(ondevice.mesh_tokens([ondevice.BOS] + seq[:k] + [ondevice.EOS], k + 3))
            first_strip = next((i for i, t in enumerate(seq[:k]) if t in ondevice.SPECIAL), k)
            if first_strip < 9:  # loop_detokenize then returns one triangle of its own start values: not a mesh
                want = want[:0]
            decoder = ondevice.StripDecoder()
            completed = [decoder.add(t) for t in seq[:k]]
            got = np.asarray(decoder.triangles, np.float32).reshape(-1, 3, 3)
            assert np.array_equal(got, want)
            assert sum(completed) == len(want)  # add() says when a triangle is complete
