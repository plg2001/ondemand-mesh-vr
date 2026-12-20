"""A mesh followed while a model generates it (mesh_wrappers.pieces) and an encoder that runs once per object
(mesh_wrappers.kept): the parts the edge server uses for every model, checked without weights."""
import numpy as np
import pytest
import torch

from mesh_wrappers import ondevice as od
from mesh_wrappers import pieces
from mesh_wrappers.kept import KeptCalls
from mesh_wrappers.pointcloud import Normalizer


def tiny_opt(vocab=132, seed=0):
    from transformers import OPTConfig, OPTForCausalLM

    torch.manual_seed(seed)
    return OPTForCausalLM(OPTConfig(vocab_size=vocab, hidden_size=32, num_hidden_layers=1, num_attention_heads=2, ffn_dim=64,
                                    max_position_embeddings=600, word_embed_proj_dim=32, bos_token_id=0, eos_token_id=1,
                                    pad_token_id=2)).eval()


def sample(model, seed=3, n=40, **kwargs):
    torch.manual_seed(seed)
    return model.generate(max_new_tokens=n, do_sample=True, pad_token_id=2, eos_token_id=1, **kwargs)


# ----------------------------------------------------------------------------- tokens while they are generated
def test_the_tokens_followed_are_the_generated_ones():
    model, prompt = tiny_opt(), torch.zeros(1, 4, 32)
    want = sample(model, inputs_embeds=prompt)[0].tolist()
    told = []
    with pieces.following_tokens(model, lambda ids: told.append(list(ids))):
        got = sample(model, inputs_embeds=prompt)[0].tolist()
    assert got == want  # following changes nothing
    assert [t for ids in told for t in ids] == want and len(told) >= len(want) - 1  # pass by pass, not at the end
    told.clear()
    sample(model, inputs_embeds=prompt)
    assert not told  # over: the model is as before


def test_a_prompt_and_the_models_own_bos_are_not_pieces():
    """MeshInPainting's generate is given a bos as prompt; MeshPad and MeshAnything V2 generate theirs."""
    model, told = tiny_opt(), []
    with pieces.following_tokens(model, told.extend):
        out = sample(model, input_ids=torch.tensor([[0, 7]]), bad_words_ids=[[0]])[0].tolist()
    assert told == out[2:]
    got = []
    teller = pieces.Teller(got.extend)  # drops a bos only when it comes first
    teller([0])
    teller([5, 0, 6])
    assert got == [5, 0, 6]


def test_tokens_a_speculator_adds_are_followed_too():
    """MeshPad's and MeshInPainting's loops append y and z after x by themselves: what is followed is the sequence,
    not the token each pass chose."""
    from transformers import StoppingCriteriaList

    class Loop:  # their _sample, as far as following goes: three tokens per pass, the criteria asked with all of them
        def generate(self, input_ids=None, stopping_criteria=None, **_):
            ids = input_ids
            for k in range(3):
                ids = torch.cat([ids, torch.tensor([[10 + k, 20 + k, 30 + k]])], dim=1)
                if StoppingCriteriaList(stopping_criteria)(ids, None).all():
                    break
            return ids

    loop, told = Loop(), []
    with pieces.following_tokens(loop, lambda ids: told.append(list(ids))):
        loop.generate(input_ids=torch.tensor([[0]]))
    assert told == [[10, 20, 30], [11, 21, 31], [12, 22, 32]]


def test_a_listener_that_leaves_stops_the_generation():
    model, heard = tiny_opt(), []

    def leave_after_five(ids):
        heard.extend(ids)
        return len(heard) < 5

    with pytest.raises(pieces.Stopped):
        with pieces.following_tokens(model, leave_after_five):
            sample(model, inputs_embeds=torch.zeros(1, 4, 32), suppress_tokens=[1])
    assert len(heard) == 5
    assert "generate" not in vars(model)  # left as it was


# ----------------------------------------------------------------------------- triangles and vertices
def test_whole_triangles_as_strips():
    """TreeMeshGPT makes a triangle per step: told in the vocabulary of the others, one strip each."""
    faces = [[[0, 1, 2], [127, 5, 6], [7, 8, 9]], [[1, 1, 1], [2, 2, 2], [3, 3, 0]]]
    decoder = od.StripDecoder()
    complete = [decoder.add(t) for t in pieces.strips_of(faces)]
    got = (np.asarray(decoder.triangles).reshape(-1, 3, 3) + 0.5) * 128
    assert np.array_equal(got, np.asarray(faces, float)) and sum(complete) == 2


def test_vertices_one_token_at_a_time():
    """FastMesh's tokens: the same vertices as its detokenize, each as soon as its token arrives."""
    from mesh_wrappers.ondevice_fastmesh import detokenize_vertices

    rng = np.random.default_rng(0)
    ids = [0]  # its own bos first
    for _ in range(30):
        ids += [int(rng.integers(0, 512)) + 3] + [int(t) + 515 for t in rng.integers(0, 4096, rng.integers(1, 5))]
    ids.append(1)
    decoder = pieces.VertexDecoder()
    complete = sum(decoder.add(t) for t in ids)
    want = detokenize_vertices([t - 3 if t > 2 else -1 for t in ids])
    got = np.asarray(decoder.vertices, np.float32).reshape(-1, 3)
    assert np.array_equal(got, want) and complete == len(want)
    assert not decoder.add(600)  # nothing after the end


def test_a_leading_bos_does_not_stop_the_strips():
    decoder = od.StripDecoder()
    for t in (0, 10, 10, 10, 20, 10, 10, 10, 20, 10):
        decoder.add(t)
    assert len(decoder.triangles) == 9
    stopped = od.StripDecoder()
    for t in (10, 10, 10, 0, 20, 10, 10, 10, 20, 10):
        stopped.add(t)
    assert not stopped.triangles


@pytest.mark.parametrize("grid, vertex", [((0.0, 1.0), lambda q: q / 128 - 0.5),             # MeshAnything V2's
                                          ((-1 / 256, 128 / 127), lambda q: q / 127 - 0.5)])  # TreeMeshGPT's
def test_pieces_are_placed_where_the_mesh_will_be(grid, vertex):
    normalizer = Normalizer(np.array([0.1, -0.2, 0.3], np.float32), 1.7)
    q = np.array([[0, 64, 127], [3, 9, 100]], float)
    centre, scale = pieces.placement(normalizer, 2.0, grid)
    token = q / 128 - 0.5  # as the decoders read it
    assert np.allclose((token - centre) * scale, normalizer.invert(vertex(q) * 2.0), atol=1e-6)


# ----------------------------------------------------------------------------- the encoder, once per object
class Net(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.calls = []

    def features(self, x):
        self.calls.append("features")
        return x * 2, [x + 1]

    def project(self, f):
        self.calls.append("project")
        return f[0] + f[1][0]

    def generate(self, x):
        return self.project(self.features(x)) * 10


def test_an_object_known_skips_the_encoder():
    net = Net()
    kept = KeptCalls([(net, "features"), (net, "project")])
    a, b = torch.tensor([1.0]), torch.tensor([5.0])
    with kept.of("a"):
        first = net.generate(a)
    with kept.of("b"):
        net.generate(b)
    assert net.calls == ["features", "project"] * 2
    with kept.of("a"):
        assert torch.equal(net.generate(a), first)
        assert torch.equal(net.generate(a), first)  # another attempt on the same object
    assert net.calls == ["features", "project"] * 2 and kept.knows("a") and not kept.knows("c")
    assert float(net.generate(b)) == 160.0 and len(net.calls) == 6  # outside: as if nothing was kept
    kept.close()
    assert "features" not in vars(net) and "project" not in vars(net)


def test_what_is_kept_leaves_the_gpu_and_comes_back():
    net = Net()
    kept = KeptCalls([(net, "features")])
    with kept.of("a"):
        net.features(torch.ones(2))
    (values,) = kept.kept["a"].values()
    assert isinstance(values[0], tuple) and values[0][0].device.type == "cpu" and not values[0][0].requires_grad
    if torch.cuda.is_available():
        with kept.of("g"):
            net.features(torch.ones(2, device="cuda"))
        with kept.of("g"):
            pair = net.features(None)
        assert pair[0].device.type == "cuda" and pair[1][0].device.type == "cuda"


# ----------------------------------------------------------------------------- TreeMeshGPT's own loop
def test_treemeshgpt_tells_each_triangle():
    """Its generate() is followed without a copy of its logic: the triangles told are those it returns, in order."""
    from mesh_wrappers.treemeshgpt import TreeMeshGPTWrapper

    w = TreeMeshGPTWrapper()
    if not w.repo_available():
        pytest.skip("TreeMeshGPT not cloned")
    cls = w._cls()
    torch.manual_seed(0)
    w.model = cls(quant_bit=7, max_seq_len=60, dim=1024, attn_depth=1, attn_heads=2).eval()
    cloud = np.random.default_rng(0).uniform(-0.4, 0.4, (64, 3)).astype(np.float32)
    plain = w.generate(cloud, None, 60, seed=1).triangles
    told = []
    with w.listening(lambda ids: told.append(list(ids))):
        followed = w.generate(cloud, None, 60, seed=1).triangles
    assert np.array_equal(plain, followed) and len(plain) > 5
    decoder = od.StripDecoder()
    for ids in told:
        for t in ids:
            decoder.add(t)
    centre, scale = pieces.placement(Normalizer(), 1.0, w.pieces_grid)
    got = (np.asarray(decoder.triangles).reshape(-1, 3, 3) - centre) * scale
    assert np.allclose(got, plain, atol=1e-6) and len(told) > len(plain) / 2  # while it goes, not all at the end
    assert "check_duplicate" not in vars(w.model)
