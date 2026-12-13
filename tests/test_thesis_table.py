"""benchmarks/thesis_table.py builds the thesis table from the committed Quest sessions."""
import csv
import json

from benchmarks import thesis_table


def test_table_has_every_run_and_the_measured_numbers():
    text = thesis_table.build()
    for model, place, folder in thesis_table.RUNS:
        assert f"| {model} | {place} |" in text and folder in text
    assert "| scatola | " in text and "3,3 s, F 0,35" in text  # MeshInPainting on the Quest CPU, 4 Dec


def _write(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def _edge_session(folder, firsts):
    folder.mkdir()
    (folder / "session.json").write_text(json.dumps({"link": "wifi"}), encoding="utf-8")
    (folder / "summary.md").write_text("- fps a regime: mediana 72 (60-72)\n", encoding="utf-8")
    ids = ("box_01", "chair_01", "lamp_01")
    _write(folder / "ondemand_events.csv", [
        {"timestamp": f"2026-12-16T10:00:{10 + i}.000", "object": o, "source": "edge", "round_trip_ms": str(1000 * (i + 2))}
        for i, o in enumerate(ids)])
    _write(folder / "edge_requests.csv", [{"object_id": o, "status": "ok", "fscore": "0.5"} for o in ids])
    rows = [{"timestamp": f"2026-12-16T10:00:{10 + i}.000", "label": o, "source": "on-demand",
             "total_ms": str(1000 * (i + 2) + 10)} for i, o in enumerate(ids)]
    for row, first in zip(rows, firsts or ()):
        row["first_ms"] = first
    _write(folder / "edge_timings.csv", rows)


def test_run_data_reads_the_first_piece_of_streamed_meshes(tmp_path):
    _edge_session(tmp_path / "20261216_100000_wifi", ("600", "3010", "800"))  # the chair's came whole
    d = thesis_table.run_data(tmp_path / "20261216_100000_wifi")
    assert {k: v.get("first") for k, v in d["objects"].items()} == {"box_01": 0.6, "chair_01": None, "lamp_01": 0.8}


def test_first_piece_column_only_when_a_run_has_it(tmp_path, monkeypatch):
    _edge_session(tmp_path / "20261216_100000_wifi", ("600", "700", "800"))
    _edge_session(tmp_path / "20261126_111010_wifi", None)  # an app older than 12 December
    monkeypatch.setattr(thesis_table, "QUEST", tmp_path)
    old = ("MeshPad", "Edge", "20261126_111010_wifi")
    monkeypatch.setattr(thesis_table, "RUNS", (old,))
    assert "Primo pezzo" not in thesis_table.build()
    monkeypatch.setattr(thesis_table, "RUNS", (old, ("MeshInPainting", "Edge, insieme", "20261216_100000_wifi")))
    text = thesis_table.build()
    assert "| Tempo per oggetto [s] | Primo pezzo [s] | Passo [ms] |" in text
    assert "| MeshPad | Edge | 3 | 2,0-4,0 | – | – |" in text
    assert "| MeshInPainting | Edge, insieme | 3 | 2,0-4,0 | 0,70 | – |" in text
