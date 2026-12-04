"""benchmarks/thesis_table.py builds the thesis table from the committed Quest sessions."""
from benchmarks import thesis_table


def test_table_has_every_run_and_the_measured_numbers():
    text = thesis_table.build()
    for model, place, folder in thesis_table.RUNS:
        assert f"| {model} | {place} |" in text and folder in text
    assert "| scatola | " in text and "3,3 s, F 0,35" in text  # MeshInPainting on the Quest CPU, 4 Dec
