"""MeshAnything V2's decoder over rows of a fixed memory (mesh_wrappers/row_decoder.py): every sequence gets the tokens that
DecoderReference gives it alone (checked against the authors' classes in tests/test_ondevice_meshanything.py), whoever is in
the other rows, wherever its row is moved and however the memory is laid out. A tiny ShapeOPT with random weights, made here
without the authors' code: no clone and no weights needed."""
from types import SimpleNamespace

import pytest
import torch

from mesh_wrappers import ondevice as od
from mesh_wrappers.row_decoder import Parts, RowDecoder, fit_positions

COND, HIDDEN = 5, 32
CAPACITIES = (16, 24, 40, 72)


def tiny_parts(seed=0, layers=3, heads=4, ffn=48, positions=80, common=0.0, ends=0.0):
    """The decoder's tensors and metadata. common: a large part that all the keys share, as in the real weights; ends: how
    likely the sequences are to end by themselves (0: they never do)."""
    g = torch.Generator().manual_seed(seed)
    r = lambda *shape: (torch.randn(*shape, generator=g) / shape[-1] ** 0.5).half().float()  # noqa: E731
    d = "transformer.model.decoder."
    sd = {"transformer.lm_head.weight": 3 * r(od.VOCAB, HIDDEN), d + "token_embed_positions.weight": 4 * r(10, HIDDEN),
          d + "embed_positions.weight": 4 * r(positions + 2, HIDDEN), d + "cond_embed.weight": 4 * r(2, HIDDEN)}
    sd[d + "embed_tokens.weight"] = 4 * r(od.VOCAB, HIDDEN)
    sd["transformer.lm_head.weight"][:3] *= ends
    for i in range(layers):
        p = f"{d}layers.{i}."
        for n in ("q", "k", "v", "out"):
            sd[f"{p}self_attn.{n}_proj.weight"], sd[f"{p}self_attn.{n}_proj.bias"] = 2 * r(HIDDEN, HIDDEN), r(HIDDEN)
        sd[f"{p}self_attn.k_proj.bias"] += common
        for n, shape in (("fc1", (ffn, HIDDEN)), ("fc2", (HIDDEN, ffn))):
            sd[f"{p}{n}.weight"], sd[f"{p}{n}.bias"] = 2 * r(*shape), r(shape[0])
        for n in ("self_attn_layer_norm", "final_layer_norm"):
            sd[f"{p}{n}.weight"], sd[f"{p}{n}.bias"] = 1 + r(HIDDEN), r(HIDDEN)
    cfg = SimpleNamespace(num_hidden_layers=layers, num_attention_heads=heads, hidden_size=HIDDEN, ffn_dim=ffn)
    return od.decoder_parts(sd, "transformer.", cfg, COND, cond_ids=(), pos_offset=2, spec_hidden=())


def reference(folder, specs, meta) -> od.DecoderReference:
    file = od.write_safetensors(folder / "decoder.safetensors", specs, meta)
    generation = {"greedy": True, "top_k": 50, "top_p": 0.95, "temperature": 1.0, "max_new_tokens": 60}
    od.write_manifest(folder, {"files": {"decoder": file}, "generation": generation})
    return od.DecoderReference(folder, ("decoder",))


def conds(n, seed=1):
    return torch.randn(n, COND, HIDDEN, generator=torch.Generator().manual_seed(seed))


class Sequence:
    """A row's sequence, fed as the engine does."""

    def __init__(self, first):
        self.tokens, self.rule, self.faces = [], od.FaceIds(), []
        self.add(first)

    def add(self, token):
        self.tokens.append(token)
        self.faces.append(self.rule.next(token))


def step(decoder, rows):
    chosen = decoder.step([r.tokens[-1] for r in rows], [r.faces[-1] for r in rows], [COND + len(r.tokens) - 1 for r in rows])
    for r, token in zip(rows, chosen):
        r.add(token)


@pytest.fixture
def tiny(tmp_path):
    specs, meta = tiny_parts()
    ref = reference(tmp_path, specs, meta)
    make = lambda rows=4, **kw: RowDecoder(Parts(specs, meta), rows=rows, capacities=CAPACITIES, **kw)  # noqa: E731
    return make, lambda c, n: ref.sample_tokens(c, seed=None, max_new_tokens=n).tokens


def test_rows_together_match_the_reference(tiny):
    make, alone = tiny
    decoder, c = make(positions=4 * 72), conds(3)
    decoder.lay_out(72)
    rows = [Sequence(t) for t in decoder.start(c, 0)]                # their prefills together
    for _ in range(59):
        step(decoder, rows)
    for i, r in enumerate(rows):
        assert r.tokens == alone(c[i], 60)
    assert len({tuple(r.tokens) for r in rows}) == 3                 # the fixture tells the rows apart


def test_a_row_moves_and_another_starts_in_its_place(tiny):
    """Row 0 leaves after 7 passes, the last one takes its place, and a new sequence starts where that was."""
    make, alone = tiny
    decoder, c = make(positions=3 * 40), conds(4, seed=2)
    decoder.lay_out(40)
    rows = [Sequence(t) for i in range(3) for t in decoder.start(c[i:i + 1], i)]
    for _ in range(7):
        step(decoder, rows)
    last = rows.pop()
    decoder.move(2, 0, COND + len(last.tokens) - 1)
    rows[0] = last
    rows.append(Sequence(decoder.start(c[3:4], 2)[0]))
    for _ in range(20):
        step(decoder, rows)
    assert [len(r.tokens) for r in rows] == [28, 28, 21]
    for r, i in zip(rows, (2, 1, 3)):
        assert r.tokens == alone(c[i], len(r.tokens)), i


def test_the_memory_is_laid_out_again_while_they_grow(tiny):
    """Many short rows, then fewer and longer ones, then short again: what the rows hold goes with them."""
    make, alone = tiny
    decoder, c = make(rows=8, positions=3 * 40), conds(5, seed=3)
    assert [decoder.rows(x) for x in CAPACITIES] == [7, 5, 3, 1]
    rows = [Sequence(t) for t in decoder.start(c, 0)]
    seen = []
    for _ in range(30):
        top = COND + max(len(r.tokens) for r in rows) - 1
        capacity = decoder.need(top)
        if capacity != decoder.capacity:
            rows = rows[:decoder.rows(capacity)]                     # some have to leave
            decoder.lay_out(capacity, len(rows), top)
        seen.append((capacity, len(rows)))
        step(decoder, rows)
    assert sorted(set(seen)) == [(16, 5), (24, 5), (40, 3)]
    for i, r in enumerate(rows):
        assert r.tokens == alone(c[i], 31)
    rows = [Sequence(t) for t in decoder.start(c[3:5], 1)]           # beside row 0, which is long
    decoder.lay_out(72, 1, COND + 30)
    decoder.lay_out(40, 1, COND + 30)
    first = Sequence(alone(c[0], 1)[0])
    for t in alone(c[0], 31)[1:]:
        first.add(t)
    step(decoder, [first])
    assert first.tokens == alone(c[0], 32)


@pytest.mark.parametrize("had", [1, 9, 64, 66])
def test_a_sequence_goes_on_from_the_tokens_it_had(tiny, monkeypatch, had):
    from mesh_wrappers import row_decoder

    monkeypatch.setattr(row_decoder, "BLOCK", 7 if had < 64 else 64)
    make, alone = tiny
    decoder, c = make(positions=2 * 72), conds(1, seed=4)
    decoder.lay_out(72)
    whole = Sequence(None)
    whole.tokens, whole.faces, whole.rule = [], [], od.FaceIds()
    had = min(had, 60)
    for t in alone(c[0], had):
        whole.add(t)
    whole.add(decoder.start(c, 1, whole.tokens, whole.faces)[0])     # its first row was another one
    assert whole.tokens == alone(c[0], had + 1)


def test_what_the_keys_share_is_taken_away(tmp_path):
    """The real weights' keys have a large part in common, and the scores overflow fp16: without it they are small, and the
    tokens are the same."""
    specs, meta = tiny_parts(common=60.0)
    alone = reference(tmp_path, specs, meta)
    decoder, c = RowDecoder(Parts(specs, meta), rows=2, capacities=CAPACITIES, positions=144), conds(2, seed=5)
    decoder.lay_out(72)
    rows = [Sequence(t) for t in decoder.start(c, 0)]
    for _ in range(40):
        step(decoder, rows)
    assert float(decoder.K[:, :2, :, :, :COND + 40].abs().max()) < 20 < 60
    assert [r.tokens for r in rows] == [alone.sample_tokens(x, seed=None, max_new_tokens=41).tokens for x in c]


def test_the_rows_the_memory_holds():
    gb = 2 ** 30
    assert fit_positions(20 * gb, 81920, 98304, 3264) == 81920       # room for all
    assert fit_positions(int(0.8 * gb), 40960, 98304, 3264) == (int(0.8 * gb) - 256 * 2 ** 20) // 98304
    assert fit_positions(100 * 2 ** 20, 40960, 98304, 3264) == 3264  # a full GPU: one whole sequence all the same


def test_only_meshanythings_decoder(tmp_path):
    specs, meta = tiny_parts()
    with pytest.raises(ValueError, match="condition ids"):
        RowDecoder(Parts(specs, dict(meta, cond_ids="0,1")), capacities=CAPACITIES)


# ------------------------------------------------------------------------------------------------------- on the GPU
cuda = pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA graphs need a GPU")


@cuda
def test_graphs_and_fp16_give_the_reference_tokens(tmp_path):
    """Replayed from graphs, in fp16, with keys whose scores overflow it: the tokens of fp32 on the CPU."""
    specs, meta = tiny_parts(common=60.0)
    alone = reference(tmp_path, specs, meta)
    decoder, c = RowDecoder(Parts(specs, meta), device="cuda", rows=4, capacities=CAPACITIES, positions=4 * 40, graphs=True), conds(3, seed=6)
    assert decoder.describe() == {"positions": 160, "graphs": 3 + 3 + 3 + 2, "device": "cuda", "precision": "fp16"}
    rows = [Sequence(t) for t in decoder.start(c, 0)]
    for _ in range(30):
        top = COND + len(rows[0].tokens) - 1
        if decoder.need(top) != decoder.capacity:
            decoder.lay_out(decoder.need(top), 3, top)
        step(decoder, rows)
    same = [sum(a == b for a, b in zip(r.tokens, alone.sample_tokens(x, seed=None, max_new_tokens=31).tokens)) for r, x in zip(rows, c)]
    assert min(same) == 31, same


@cuda
def test_graphs_keep_little_memory(tmp_path):
    """On a 2 GB GPU what the graphs keep is taken from the rows."""
    specs, meta = tiny_parts()
    options = dict(device="cuda", rows=4, capacities=CAPACITIES, positions=4 * 72)
    RowDecoder(Parts(specs, meta), graphs=False, **options)
    before = torch.cuda.memory_allocated()
    decoder = RowDecoder(Parts(specs, meta), graphs=True, **options)
    assert decoder.describe()["graphs"] == 4 * 3 and torch.cuda.memory_allocated() - before < 4 * 2 ** 20
