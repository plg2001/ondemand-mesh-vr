"""The time of a pass for every size of the server's engine (benchmarks/pass_times.py), and what the queue's calculation reads of it."""
import json

import pytest
import torch

from benchmarks import edge_model as em
from benchmarks import pass_times
from test_passes import _tiny_package


def test_every_size_of_the_engine_is_timed(tmp_path):
    _tiny_package(tmp_path / "package")
    out = tmp_path / "times"
    options = ["--folder", str(tmp_path / "package"), "--device", "cpu", "--rows", "3", "--n", "2", "--out", str(out)]
    assert pass_times.main(options) == 0
    found = json.loads((out / "passes.json").read_text("utf-8"))
    assert found["engine"]["rows"] == 3 and found["gpu"] == "cpu"
    shapes = [(t["objects"], t["positions"]) for t in found["passes"]]
    assert shapes == [(b, c) for b in (1, 2, 3) for c in (512, 1024, 1152, 1280, 1536, 2048)] and all(t["ms"] > 0 for t in found["passes"])
    with pytest.raises(SystemExit):  # a measure is never overwritten
        pass_times.main(options)


@pytest.mark.skipif(not torch.cuda.is_available(), reason="needs CUDA")
def test_a_small_gpu_can_time_the_sizes_of_a_big_one(tmp_path):
    """To see there how a pass grows with the positions it covers: its own rows end at 1280."""
    _tiny_package(tmp_path / "package")
    out = tmp_path / "times"
    assert pass_times.main(["--folder", str(tmp_path / "package"), "--rows", "1", "--n", "2", "--long", "--out", str(out)]) == 0
    assert [t["positions"] for t in json.loads((out / "passes.json").read_text("utf-8"))["passes"]] == [512, 1024, 1152, 1280, 1536, 2048]


def test_the_calculation_reads_the_longer_and_shorter_passes_too(tmp_path):
    ms = {(1, 512): 27.0, (1, 1024): 30.0, (1, 1280): 33.0, (4, 512): 36.0, (4, 1024): 45.0, (4, 1280): 54.0,
          (8, 512): 44.0, (8, 1024): 55.0, (8, 1280): 66.0}
    (tmp_path / "passes.json").write_text(json.dumps({"gpu": "Test GPU", "passes": [
        {"objects": b, "positions": c, "ms": v} for (b, c), v in ms.items()]}), "utf-8")
    pass_s, stretch = em.pass_times(tmp_path / "passes.json", rows=4), em.stretches(tmp_path / "passes.json", rows=4)
    assert pass_s == {1: 0.03, 4: 0.045}
    assert stretch == {512: {1: pytest.approx(0.9), 4: pytest.approx(0.8)}, 1280: {1: pytest.approx(1.1), 4: pytest.approx(1.2)}}
    edge = em.EdgeModel(pass_s, {"a": 10}, rows=4, places=4, stretch=stretch)
    assert edge.cost(3, 1280) == pytest.approx(0.054) and edge.cost(1) == 0.03 and edge.sizes == [512, 1024, 1280]
