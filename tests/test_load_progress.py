"""What a model's load tells whoever follows it (mesh_wrappers.progress): the edge server's StartupStatus, hence the
headset's loading screen. Every model, network by network, with sizes and counts; nobody following, nothing changes."""
import numpy as np
import pytest
import torch

from mesh_wrappers import loading, progress
from mesh_wrappers.progress import Part
from mesh_wrappers.registry import MODEL_NAMES, get_wrapper_class


class Recorder:
    def __init__(self):
        self.steps = []  # [phase, text, done, total]

    def begin(self, phase, text="", total=None):
        self.steps.append([phase, text, 0 if total else None, total])

    def advance(self, done=None, text=None):
        if done is not None:
            self.steps[-1][2] = done
        if text is not None:
            self.steps[-1][1] = text

    @property
    def phases(self):
        return [s[0] for s in self.steps]


class Net(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = torch.nn.Linear(256, 1024)
        self.decoder = torch.nn.Linear(1024, 8)


PARTS = (Part("encoder", "small encoder", ("encoder.",)), Part("decoder", "small decoder"))


def _meta_net():
    from accelerate import init_empty_weights

    with init_empty_weights(include_buffers=False):
        return Net()


def test_keys_are_grouped_by_network_and_none_is_lost():
    keys = ["b.x", "enc.1", "a", "enc.0", "face.z"]
    groups = progress.by_part(keys, (Part("face", "", ("face.",)), Part("rest", ""), Part("encoder", "", ("enc.",)),
                                     Part("absent", "", ("nothing.",))))
    assert [(p.phase, names) for p, names in groups] == [("face", ["face.z"]), ("rest", ["b.x", "a"]),
                                                         ("encoder", ["enc.1", "enc.0"])]
    assert progress.by_part(keys) == [(progress.WHOLE_FILE[0], keys)]


def test_a_safetensors_load_tells_each_network(tmp_path):
    from safetensors.torch import save_file

    source = Net().state_dict()
    path = tmp_path / "model.safetensors"
    save_file({**source, "unknown": torch.zeros(3)}, str(path))
    recorder, model = Recorder(), _meta_net()
    with progress.following(recorder):
        info = loading.stream_load_safetensors(model, path, "cpu", torch.float16, parts=PARTS)
    assert recorder.steps == [["encoder", "model.safetensors 1 MB · small encoder 0.3 M · cpu fp16", 2, 2],
                              ["decoder", "model.safetensors 32 KB · small decoder 0.0 M · cpu fp16", 2, 2]]
    assert info["unexpected"] == ["unknown"] and not info["missing"]
    for name, value in model.state_dict().items():
        assert torch.equal(value, source[name].half()), name
    alone = _meta_net()  # nobody follows, networks not named: the same weights, as stored
    loading.stream_load_safetensors(alone, path, "cpu", None)
    assert all(torch.equal(v, source[k]) for k, v in alone.state_dict().items()) and len(recorder.steps) == 2


def test_a_state_dict_load_tells_each_network():
    source = {k: v.clone() for k, v in Net().state_dict().items()}
    state = {**{k: v.clone() for k, v in source.items()}, "unknown": torch.zeros(3)}
    recorder, model = Recorder(), _meta_net()
    with progress.following(recorder):
        info = loading.load_state_dict_lowmem(model, state, "cpu", None, file="net.pt", parts=PARTS)
    assert recorder.steps == [["encoder", "net.pt 1 MB · small encoder 0.3 M · cpu fp32", 2, 2],
                              ["decoder", "net.pt 32 KB · small decoder 0.0 M · cpu fp32", 2, 2]]
    assert not state and not info["missing"]
    assert all(torch.equal(v, source[k]) for k, v in model.state_dict().items())


@pytest.mark.parametrize("name", MODEL_NAMES)
def test_every_model_names_the_networks_of_its_weights(name):
    parts = get_wrapper_class(name).weight_parts
    assert len(parts) >= 2 and "encoder" in [p.phase for p in parts] and "decoder" in [p.phase for p in parts]
    assert len({p.phase for p in parts}) == len(parts)
    assert [p.prefixes for p in parts].count(()) == 1 and all(p.label for p in parts)  # one takes the keys left


def test_meshpad_batch_tells_each_step(tmp_path):
    from edge.reconstruction import BatchedSketchBackend
    from test_ondevice import _tiny_package, _tiny_shapeopt

    cfg, model, spec = _tiny_shapeopt()
    _tiny_package(tmp_path, cfg, model, spec, 40)
    recorder = Recorder()
    backend = BatchedSketchBackend(2, device="cpu", folder=tmp_path, warm_up=False, progress=recorder,
                                   encode=lambda strokes: torch.zeros(10, 32))
    backend.close()
    assert recorder.phases == ["package", "decoder", "speculator"]
    package, decoder, speculator = recorder.steps
    assert package[1].startswith("package meshpad") and "2 safetensors" in package[1]
    assert decoder[1].startswith("decoder.safetensors") and decoder[1].endswith("24 layers · cpu fp32")
    assert decoder[2] == decoder[3] == len(backend.decoder.w) and speculator[2] == speculator[3] == len(backend.decoder.s)


def test_a_model_alone_tells_its_build_and_its_weights(monkeypatch):
    from edge import reconstruction
    from mesh_wrappers import registry

    class Wrapper:
        name, display_name, input_kind = "fake", "Fake", "points"

        def __init__(self, variant=None, device="cpu", precision="fp32"):
            self.variant, self.device, self.precision = variant or "default", device, precision

        def repo_available(self):
            return True

        def weights_available(self):
            return True, ""

        def load(self):
            progress.begin("encoder", "its weights", total=2)
            progress.advance(2)

        def stage_targets(self):
            return []

        pieces, needs_normals, wants_surface = None, False, False

        def encoder_calls(self):
            return []

        def encoder_name(self):
            return "fake"

    monkeypatch.setattr(registry, "get_wrapper_class", lambda name: Wrapper)
    recorder = Recorder()
    reconstruction.ModelBackend("fake", device="cpu", progress=recorder)
    assert recorder.phases == ["build", "encoder"]
    assert recorder.steps[0][1].startswith("Fake · init on meta · fp32")
    assert recorder.steps[1][1:] == ["its weights", 2, 2]
    reconstruction.ModelBackend("fake", device="cpu")  # nobody follows
    assert len(recorder.steps) == 2
