"""MeshInPainting on the headset: the package's reference (models/mesh_wrappers/ondevice_meshinpainting.py) against her
own classes, on a tiny ShapeLlama and a tiny IBM speculator with random weights (no weights, no GPU). The real-size
comparison with her pipeline is models/export_ondevice.py --model meshinpainting --check."""
import json

import numpy as np
import pytest
import torch

from mesh_wrappers import ondevice as od
from mesh_wrappers import ondevice_meshinpainting as mip


def _her_classes():
    from mesh_wrappers.meshinpainting import MeshInPaintingWrapper

    w = MeshInPaintingWrapper()
    if not w.repo_available():
        pytest.skip("MeshInPainting not cloned (python models/setup_models.py --models meshinpainting --skip-weights)")
    w._import_upstream()
    from meshpad.models.shape_llama_addition import ShapeLlama, ShapeLlamaConfig, face_ids_from_sequence

    return ShapeLlama, ShapeLlamaConfig, face_ids_from_sequence


def test_face_ids_match_her_sequence_rule():
    _, _, face_ids_from_sequence = _her_classes()
    rng = np.random.default_rng(0)
    for _ in range(20):
        seq = [od.BOS] + [int(t) for t in rng.choice([3, 50, 100, 130, od.SEP, od.EOS], size=60, p=[.3, .3, .2, .1, .07, .03])]
        faces = mip.FaceIds16()
        mine = [faces.next(t) for t in seq]
        assert mine == face_ids_from_sequence(seq, od.N_DISCRETE)


def _tiny_package(tmp_path, with_speculator: bool):
    ShapeLlama, ShapeLlamaConfig, _ = _her_classes()
    torch.manual_seed(0)
    cfg = ShapeLlamaConfig(vocab_size=od.VOCAB, hidden_size=64, num_hidden_layers=3, intermediate_size=96,
                           num_attention_heads=4, num_key_value_heads=2, max_position_embeddings=256,
                           attn_implementation="eager")
    cfg.n_discrete_size, cfg.max_vertices, cfg.cond_length = od.N_DISCRETE, 800, 5
    model = ShapeLlama(cfg).eval()
    with torch.no_grad():
        for p in model.parameters():
            p.normal_(0, 0.2)
        model.half().float()  # as her loader: every value through fp16
    sd = {f"transformer.{k}": v for k, v in model.state_dict().items()}
    n = cfg.num_hidden_layers
    specs, meta = mip.llama_decoder_parts(sd, "transformer.", cfg, model.model.rotary_emb.inv_freq, cfg.cond_length,
                                          (n - 2, n - 1, n) if with_speculator else ())
    files = {"decoder": od.write_safetensors(tmp_path / "decoder.safetensors", specs, meta)}
    spec = None
    if with_speculator:
        from mesh_wrappers.meshinpainting import FMS, FMS_EXTRAS, _alias_fms_extras

        if not (FMS.is_dir() and FMS_EXTRAS.is_dir()):
            pytest.skip("IBM's fms / fms-extras not cloned (setup_models.py --models meshinpainting --skip-weights)")
        MLPSpeculator = _alias_fms_extras()
        spec = MLPSpeculator(emb_dim=64 * 3, inner_dim=0, vocab_size=od.VOCAB, n_predict=2, tie_weights=False,
                             scale_input=False).eval()
        with torch.no_grad():
            for p in spec.parameters():
                p.normal_(0, 0.3)
            spec.half().float()
        s_specs, s_meta = od.speculator_parts(spec.state_dict())
        s_meta["inds"] = "label_pad"
        files["speculator"] = od.write_safetensors(tmp_path / "speculator.safetensors", s_specs, s_meta)
    man = mip.manifest(files, 400, "tiny", speculator_required=with_speculator)
    (tmp_path / od.MANIFEST).write_text(json.dumps(man), encoding="utf-8")
    return model, spec


def _hf_logits(model, embeds):
    with torch.no_grad():
        out = model(inputs_embeds=embeds[None], use_cache=False, output_hidden_states=True, return_dict=True)
    return out.logits[0, -1], out.hidden_states


def test_reference_decoder_matches_shape_llama(tmp_path):
    model, _ = _tiny_package(tmp_path, with_speculator=False)
    ref = mip.MeshInPaintingReference(tmp_path, parts=("decoder",))
    cond = torch.randn(5, 64)
    emb, face = model.model.embed_tokens.weight, model.token_embed_positions.weight
    ids = torch.tensor([od.BOS, od.EOS, od.BOS])
    prefix = torch.cat([cond, emb[ids] + face[ids]])
    logits, _, kv = ref.prefill(cond)
    want, _ = _hf_logits(model, prefix)
    np.testing.assert_allclose(logits.numpy(), want.numpy(), rtol=1e-4, atol=1e-4)
    # first step: [bos] + three tokens at positions 8.., then one token at a time, attending to the cache
    seq, faces = [], mip.FaceIds16()
    full = prefix
    for new in ([40, 41, 42], [60], [od.SEP], [70, 71, 72]):
        first = ref.prefix_length + len(seq)
        seq += new
        f = [faces.next(t) for t in new]
        bos_first = getattr(ref, "_bos_pending", False)
        logits, _, kv = ref.step(new, first, f, kv)
        fed = ([od.BOS] + new) if bos_first else new
        fed_faces = ([0] + f) if bos_first else f
        full = torch.cat([full, emb[torch.tensor(fed)] + face[torch.tensor(fed_faces)]])
        want, _ = _hf_logits(model, full)  # positions = index in the whole sequence, as her generate
        np.testing.assert_allclose(logits.numpy(), want.numpy(), rtol=1e-4, atol=1e-4)


def test_speculator_reads_pad_for_its_second_head(tmp_path):
    model, spec = _tiny_package(tmp_path, with_speculator=True)
    ref = mip.MeshInPaintingReference(tmp_path, parts=("decoder", "speculator"))
    cond = torch.randn(5, 64)
    logits, state, _ = ref.prefill(cond)
    emb, face = model.model.embed_tokens.weight, model.token_embed_positions.weight
    ids = torch.tensor([od.BOS, od.EOS, od.BOS])
    _, hidden = _hf_logits(model, torch.cat([cond, emb[ids] + face[ids]]))
    her_state = torch.cat([hidden[-3], hidden[-2], hidden[-1]], dim=-1)[:, -1:]  # her hidden_states[-k:] (here 3)
    np.testing.assert_allclose(state.numpy(), her_state[0, 0].numpy(), rtol=1e-4, atol=1e-4)
    for x in (10, 77, 120):
        with torch.no_grad():  # her speculator_append: forward with the label [x, pad, pad], argmax of each head
            preds = spec(her_state, torch.tensor([[x, od.PAD, od.PAD]]))
        want = (int(preds[0][0, 0].argmax()), int(preds[1][0, 0].argmax()))
        assert ref.speculate(state, x) == want


def test_generation_keeps_her_bos_in_the_mesh_tokens(tmp_path):
    _tiny_package(tmp_path, with_speculator=True)
    ref = mip.MeshInPaintingReference(tmp_path, parts=("decoder", "speculator"))
    gen = ref.generate(torch.randn(5, 64), seed=None, max_new_tokens=60)
    toks = od.mesh_tokens([od.BOS] + gen.tokens, 60)
    first = next(t for t in gen.tokens if t not in od.SPECIAL)
    assert toks[0] == (first - 3 if gen.tokens[0] not in (od.BOS, od.EOS, od.PAD) else -1)  # the bos is what is dropped
    assert gen.steps >= 1 and len(gen.tokens) <= 60 + 2  # the speculator may add y and z past the limit, as hers
