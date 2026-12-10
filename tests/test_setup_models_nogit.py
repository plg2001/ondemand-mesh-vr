"""setup_models on a PC without git (9 Dec 2026, Claudia's PC with the project copied from the external disk): the
copied third_party folders are used as they are instead of crashing on `git rev-parse`."""
import pytest

import setup_models


def test_without_git_a_copied_folder_is_used_as_it_is(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(setup_models.shutil, "which", lambda name: None)
    monkeypatch.setattr(setup_models, "THIRD_PARTY", tmp_path)
    monkeypatch.setattr(setup_models, "git", lambda *a, **k: pytest.fail("git called"))
    key = next(iter(setup_models.REPOS))
    (tmp_path / setup_models.REPOS[key][0]).mkdir()
    lock = {"repos": {key: {"commit": "abc123"}}}
    setup_models.setup_repo(key, lock, update=False)
    assert "git not available" in capsys.readouterr().out
    assert lock["repos"][key] == {"commit": "abc123"}


def test_without_git_a_missing_folder_says_what_to_do(tmp_path, monkeypatch):
    monkeypatch.setattr(setup_models.shutil, "which", lambda name: None)
    monkeypatch.setattr(setup_models, "THIRD_PARTY", tmp_path)
    key = next(iter(setup_models.REPOS))
    with pytest.raises(SystemExit, match="Git for Windows"):
        setup_models.setup_repo(key, {"repos": {}}, update=False)


def test_offline_the_weights_already_here_are_used(tmp_path, monkeypatch, capsys):
    import huggingface_hub

    weights = tmp_path / "model.bin"
    weights.write_bytes(b"x" * 10)

    def download(repo, fname, revision=None, local_files_only=False):
        if not local_files_only:
            raise OSError("no network")
        return str(weights)

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", download)
    key = next(iter(setup_models.HF_WEIGHTS))
    repo, files = setup_models.HF_WEIGHTS[key][0]
    lock = {"repos": {}, "weights": {f"{repo}/{f}": {"revision": "abc"} for f in files}}
    monkeypatch.setattr(setup_models, "HF_WEIGHTS", {key: [(repo, [f for f in files if not f.endswith(".safetensors")] or files[:1])]})
    monkeypatch.setattr(setup_models, "sha256_file", lambda p: "00")
    setup_models.download_hf(key, lock)
    assert "using the copy already on this PC" in capsys.readouterr().out
