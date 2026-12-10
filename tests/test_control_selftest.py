"""EdgeControl's own checks (EdgeControl.exe --selftest): the parts that are logic, not looks (parsers, the room's
geometry, the live session's data, the mesh renderer), run by the built exe without opening a window. Windows only,
and only when the exe is the one built from these sources (tests/test_control_app.py says when it is not)."""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("control_build", ROOT / "tools" / "control" / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def _exe_up_to_date() -> bool:
    stamp = build.read_stamp()
    return build.EXE.exists() and stamp.get("sources") == build.sources_digest() and \
        stamp.get("exe") == build.file_digest(build.EXE)


@pytest.mark.skipif(sys.platform != "win32", reason="EdgeControl.exe runs on Windows")
def test_edgecontrol_selftest_passes(tmp_path):
    if not _exe_up_to_date():
        pytest.skip("EdgeControl.exe is older than its sources: python tools/control/build.py")
    report = tmp_path / "selftest.txt"
    run = subprocess.run([str(build.EXE), "--selftest", str(report)], cwd=ROOT, timeout=120)
    lines = report.read_text(encoding="utf-8").splitlines() if report.exists() else []
    failures = [line for line in lines if line.startswith("FAIL")]
    assert not failures, "\n".join(failures)
    assert run.returncode == 0 and any(line.startswith("ok ") for line in lines), lines
