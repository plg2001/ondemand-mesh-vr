"""Session labels, the measures table and preparing another headset (no headset needed)."""
import csv
import importlib.util
import json
from pathlib import Path

from benchmarks import measures
from benchmarks.quest_report import session_data, set_label, summarize

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("quest_tool_m", ROOT / "tools" / "quest" / "quest.py")
quest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quest)


def _write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def _device_session(root: Path) -> Path:
    d = root / "20261216_100000_device"
    d.mkdir(parents=True)
    start = 1797415200.0  # 2026-12-16 10:00:00 UTC
    (d / "session.json").write_text(json.dumps({
        "link": "device", "label": "Claudia, Quest 3", "headset": "Quest 3", "package": "p", "started_pc": start,
        "ended_pc": start + 60, "clock_offset_s": {"start": 0.0, "end": 0.0}, "headset_utc_offset_s": 0,
        "ondevice": {"model": "meshpad", "backend": "cpu", "precision": "fp32", "scene": "demo_room"}}),
        encoding="utf-8")
    base = {"attempt": "1", "rss_mb": "900", "mesh_file": ""}
    _write_csv(d / "ondevice_timings.csv", [
        {"timestamp": "2026-12-16T10:00:20", "object": "box_01", "tokens": "42", "steps": "14", "triangles": "12",
         "shown": "1", "timed_out": "0", "total_ms": "3500", **base},
        {"timestamp": "2026-12-16T10:00:40", "object": "chair_01", "tokens": "700", "steps": "300", "triangles": "0",
         "shown": "0", "timed_out": "1", "total_ms": "9000", **base}])
    return d


def test_session_command_takes_a_label():
    args = quest.build_parser().parse_args(["session", "device", "--label", "Claudia, Quest 3"])
    assert args.label == "Claudia, Quest 3"
    assert quest.build_parser().parse_args(["session", "wifi"]).label == ""


def test_label_is_in_the_summary_and_can_be_changed(tmp_path):
    d = _device_session(tmp_path)
    assert "Etichetta: **Claudia, Quest 3**" in summarize(d)
    data = session_data(d)
    assert (data["label"], data["headset"]) == ("Claudia, Quest 3", "Quest 3")
    set_label(d, "seconda prova")
    assert json.loads((d / "session.json").read_text(encoding="utf-8"))["label"] == "seconda prova"
    assert json.loads((d / "summary.json").read_text(encoding="utf-8"))["label"] == "seconda prova"


def test_measures_table_has_one_explicit_row_per_object_failed_ones_too(tmp_path):
    _device_session(tmp_path)
    out = tmp_path / "misure.csv"
    assert measures.write(tmp_path, out) == 2
    with out.open(encoding="utf-8-sig", newline="") as f:
        box, chair = list(csv.DictReader(f, delimiter=";"))
    assert box["etichetta"] == "Claudia, Quest 3" and box["visore"] == "Quest 3"
    assert (box["dove"], box["modello"], box["calcolo"], box["precisione"]) == ("visore", "MeshPad", "CPU", "fp32")
    assert (box["oggetto"], box["esito"], box["secondi"], box["token"], box["triangoli"]) == \
        ("box_01", "ok", "3,5", "42", "12")
    assert (chair["oggetto"], chair["esito"], chair["triangoli"]) == ("chair_01", "tempo scaduto", "")


def test_measures_say_if_the_objects_took_turns(tmp_path):
    """The same session with the server's two rules, and one of a server that knows neither."""
    from test_quest_report import _streamed_session
    for name, server in (("20261229_100000_usb", {"turns": True}), ("20261229_110000_usb", {"turns": False}), ("20261220_100000_usb", {})):
        (tmp_path / name).mkdir()
        folder = _streamed_session(tmp_path / name)
        session = json.loads((folder / "session.json").read_text("utf-8"))
        (folder / "session.json").write_text(json.dumps({**session, "server": {**(session.get("server") or {}), **server}}), "utf-8")
    measures.write(tmp_path, tmp_path / "misure.csv")
    with (tmp_path / "misure.csv").open(encoding="utf-8-sig", newline="") as f:
        found = {(r["sessione"], r["a_turno"]) for r in csv.DictReader(f, delimiter=";")}
    assert found == {("20261229_100000_usb", "si"), ("20261229_110000_usb", "no"), ("20261220_100000_usb", "")}


def test_measures_say_how_many_simulated_headsets_shared_the_edge(tmp_path):
    from test_quest_report import _shared_session, _streamed_session
    for name, build in (("20261228_100000_usb", _streamed_session), ("20261228_110000_usb", _shared_session)):
        (tmp_path / name).mkdir()
        build(tmp_path / name)
    assert measures.write(tmp_path, tmp_path / "misure.csv") == 8  # the simulated ones have no rows of their own
    with (tmp_path / "misure.csv").open(encoding="utf-8-sig", newline="") as f:
        found = {(r["sessione"], r["visori_simulati"]) for r in csv.DictReader(f, delimiter=";")}
    assert found == {("20261228_100000_usb", ""), ("20261228_110000_usb", "3")}


def test_prepare_installs_and_copies_every_package_without_changing_the_mode(tmp_path, monkeypatch):
    packages = tmp_path / "ondevice"
    for model, extra in (("meshpad", {}), ("fastmesh", {}), ("meshanything", {"random_weights": True})):
        folder = packages / model
        folder.mkdir(parents=True)
        (folder / "weights.bin").write_bytes(b"x" * 10)
        (folder / "manifest.json").write_text(json.dumps(
            {"id": model, "model": model, "files": {"w": {"name": "weights.bin"}}, **extra}), encoding="utf-8")
    apk = tmp_path / "app.apk"
    apk.write_bytes(b"apk")
    pushed, calls = [], []
    monkeypatch.setattr(quest, "ONDEVICE_PACKAGES", packages)
    monkeypatch.setattr(quest.subprocess, "call", lambda cmd, **kw: pushed.append(Path(cmd[-1]).parent.name) or 0)
    monkeypatch.setattr(quest.time, "sleep", lambda s: None)

    class Done:
        returncode, stdout, stderr = 0, "Success", ""

    class FakeAdb:
        path = "adb"

        def device(self):
            return "device", "SERIAL"

        def shell(self, *args):
            calls.append(args)
            if args[:2] == ("getprop", "ro.product.model"):
                return "Quest 3"
            if args[:2] == ("getprop", "ro.build.version.sdk"):
                return "34"
            if args[0] == "df":
                return "Filesystem 1K-blocks Used Available\n/dev 100 1 90000000"
            return ""

        def run(self, *args, **kw):
            calls.append(args)
            return Done()

    args = quest.build_parser().parse_args(["prepare", "--apk", str(apk)])
    assert quest.cmd_prepare(FakeAdb(), args) == 0
    assert sorted(pushed) == ["fastmesh", "meshpad"]  # the random-weights package stays on the PC
    assert any(c[0] == "install" for c in calls)
    assert not any(quest.ONDEVICE_FILE in str(c) for c in calls)  # preparing does not switch the app's mode


def test_prepare_pc_only_needs_no_headset(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(quest, "ONDEVICE_PACKAGES", tmp_path / "none")
    args = quest.build_parser().parse_args(["prepare", "--pc-only", "--apk", str(tmp_path / "missing.apk")])
    assert quest.cmd_prepare(None, args) == 1
    assert "APK" in capsys.readouterr().out
