"""Quest session report: VrApi parsing, clock offset, matching app requests to server rows (no headset needed)."""
import csv
import datetime as dt
import json
import shutil
from pathlib import Path

import pytest

from benchmarks.quest_report import (FPS_FIELDS, estimate_offset, match_server_rows, parse_vrapi_line, session_data,
                                     split_startup, summarize, write_report)

REAL_CPU_SESSION = Path(__file__).resolve().parents[1] / "benchmarks" / "results" / "quest" / "20261204_152416_device"

# a real line from a Quest 2 (adb logcat -v epoch -s VrApi), shortened at the end
LINE = ("         1794393384.004  8362  9205 I VrApi   : FPS=72/72,Prd=35ms,Tear=0,Early=0,Stale=0,"
        "Stale2/5/10/max=0/0/0/0,VSnc=1,Lat=-1,Fov=0,CPU4/GPU=2/3,1171/441MHz,OC=FF,TA=0/70/70,SP=N/N/N,"
        "Mem=1804MHz,Free=2455MB,PLS=0,Temp=23.0C/0.0C,TW=2.25ms,App=6.31ms,GD=0.00ms,CPU&GPU=13.14ms,"
        "LCnt=2(DR72,LM2),GPU%=0.64,CPU%=0.19(W0.23),CFL=12.33/18.11,ICFLp95=15.47,LD=0,SF=1.00,LP=0,DVFS=0")


def test_parse_vrapi_line():
    row = parse_vrapi_line(LINE)
    assert row == {"headset_time": 1794393384.004, "pid": 8362, "fps": 72, "fps_target": 72, "stale": 0,
                   "app_ms": 6.31, "cpu_gpu_ms": 13.14, "cpu_level": 2, "gpu_level": 3, "cpu_util": 0.19,
                   "gpu_util": 0.64, "temp_c": 23.0, "free_mb": 2455}
    assert set(row) | {"process"} == set(FPS_FIELDS)


def test_parse_vrapi_ignores_other_lines():
    assert parse_vrapi_line("--------- beginning of main") is None
    assert parse_vrapi_line("  1794393384.004  8362  9205 I VrApi   : Kill pid 123") is None
    assert parse_vrapi_line("11-11 11:16:34.004  8362  9205 I VrApi   : FPS=72/72") is None  # not -v epoch


T0 = dt.datetime(2026, 11, 11, 11, 14, 30)
OFFSET = 14.1  # headset clock ahead of the PC


def _iso(t: dt.datetime) -> str:
    return t.isoformat(timespec="milliseconds")


def _rows(n=4, offset=OFFSET):
    """App rows (headset clock, logged after the load) and the server rows of the same requests (PC clock)."""
    app, server = [], []
    for i in range(n):
        received = T0 + dt.timedelta(seconds=2.1 * i)
        server.append({"timestamp": _iso(received), "object_id": f"obj{i}", "status": "ok", "client": "127.0.0.1"})
        logged = received + dt.timedelta(seconds=offset + (2010 + 25 + 28) / 1e3)
        app.append({"timestamp": _iso(logged), "label": f"obj{i}", "source": "on-demand", "server_ms": "2010",
                    "network_ms": "50", "load_ms": "28", "total_ms": "2088"})
    return app, server


def test_estimate_offset_and_match():
    app, server = _rows()
    server.insert(0, {"timestamp": _iso(T0 - dt.timedelta(minutes=8)), "object_id": "obj0", "status": "ok"})  # editor
    assert abs(estimate_offset(app, server) - OFFSET) < 0.01
    matched = match_server_rows(app, server, OFFSET)
    assert [m["object_id"] for m in matched] == ["obj0", "obj1", "obj2", "obj3"]
    assert all(m["client"] == "127.0.0.1" for m in matched)
    assert match_server_rows(app, server, OFFSET + 30) == [None] * 4  # wrong clock: nothing matches


def _write(path, rows, fields=None):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields or list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def test_summarize_session_folder(tmp_path):
    app, server = _rows()
    _write(tmp_path / "edge_timings.csv", app)
    _write(tmp_path / "edge_requests.csv", server)
    start = T0.timestamp() - 5
    fps = [{"headset_time": start + OFFSET + 1 + s, "pid": 1, "process": "com.x.app", "fps": 72 if s % 4 else 60,
            "fps_target": 72, "stale": 1 if s == 3 else 0, "app_ms": 6.0, "temp_c": 30} for s in range(20)]
    fps.append({"headset_time": start + OFFSET + 2, "pid": 2, "process": "com.oculus.vrshell", "fps": 90,
                "fps_target": 90})
    _write(tmp_path / "fps.csv", fps, FPS_FIELDS)
    (tmp_path / "session.json").write_text(json.dumps(
        {"link": "usb", "package": "com.x.app", "started_pc": start, "ended_pc": start + 30,
         "clock_offset_s": {"start": OFFSET, "end": OFFSET}}))
    text = summarize(tmp_path)
    assert "cavo USB" in text and "+14.10 s (misurato con adb)" in text
    assert "4 da 127.0.0.1" in text
    assert "Obiettivo 72 fps; campioni: 20 s, di cui 1 di avvio" in text  # the shell's 90 Hz line is left out
    assert "- Avvio: fps 60; frame scartati 0" in text
    assert "secondi sotto il 90% dell'obiettivo: 4 (21%)" in text
    assert "Frame scartati (Stale) a regime: 1" in text


def test_split_startup_keeps_the_launch_apart():
    # first seconds of the app on the Quest 2: one black frame, then stale frames, then steady 72 fps
    rows = [{"fps": "1", "stale": "43"}, {"fps": "75", "stale": "15"}, {"fps": "72", "stale": "0"},
            {"fps": "50", "stale": "24"}, {"fps": "72", "stale": "0"}]
    startup, steady = split_startup(rows, 72)
    assert len(startup) == 2 and len(steady) == 3  # a later dip stays in the steady part
    assert split_startup(rows[:2], 72) == (rows[:2], [])


def test_summarize_old_folder_without_session(tmp_path):
    app, _ = _rows(2)
    _write(tmp_path / "edge_timings.csv", app)
    text = summarize(tmp_path)
    assert "non registrato" in text and "gli fps si registrano solo con" in text


def test_summarize_warns_when_a_clock_jumps(tmp_path):
    app, _ = _rows(2)
    _write(tmp_path / "edge_timings.csv", app)
    session = {"link": "wifi", "started_pc": T0.timestamp() - 5, "ended_pc": T0.timestamp() + 30,
               "clock_offset_s": {"start": OFFSET, "end": OFFSET}}
    (tmp_path / "session.json").write_text(json.dumps(session))
    assert "Attenzione" not in summarize(tmp_path)
    session["clock_offset_s"] = {"start": OFFSET, "end": 0.05}  # PC clock resynchronised during the session
    (tmp_path / "session.json").write_text(json.dumps(session))
    assert "+14.10 s all'inizio, +0.05 s alla fine" in summarize(tmp_path)


def test_summary_lists_accuracy_and_failures(tmp_path):
    app, server = _rows(2)
    server[0].update(status="ok", model="meshanything", triangles="340", server_ms="66400", fscore="0.7011",
                     precision="0.5968", recall="0.8496", chamfer_l2="0.001010", quality_ms="82.0")
    server[1].update(status="error 504", server_ms="121672.5")
    _write(tmp_path / "edge_timings.csv", app[:1])
    _write(tmp_path / "edge_requests.csv", server, list(server[0].keys()))
    text = summarize(tmp_path)
    assert "| obj0 | meshanything | 340 | 66.4 | 0.70 | 0.60 | 0.85 | 0.00101 |" in text
    assert "82 ms" in text and "obj1 (error 504, dopo 121.7 s)" in text


def test_summary_tells_which_meshes_were_there_already(tmp_path):
    """A server left running: it gives what it made in the session before (edge/sharing.py), in no time."""
    app, server = _rows(3)
    for r, made_for in zip(server, ("", "0a1b2c3d", "44556677")):
        r.update(made_for=made_for, server_ms="20000")
    _write(tmp_path / "edge_timings.csv", app)
    _write(tmp_path / "edge_requests.csv", server, list(server[0].keys()))
    assert "già generate per un'altra richiesta: **2 su 3** (obj1, obj2)" in summarize(tmp_path)
    # EdgeControl forecasts the next session from these: not from the ones that were ready
    assert [o.get("shared") for o in session_data(tmp_path)["objects"]] == [None, True, True]
    _write(tmp_path / "edge_requests.csv", [{**r, "made_for": ""} for r in server])
    assert "già generate" not in summarize(tmp_path)


def test_summary_tells_which_objects_were_generated_together(tmp_path):
    """Server --batch N: the log's batch_max / batch_mean / queue_ms become two more columns and a line."""
    app, server = _rows(2)
    for r, (mx, mean, queue) in zip(server, [("3", "2.4", "1800.0"), ("2", "1.6", "250.0")]):
        r.update(status="ok", model="meshpad", triangles="120", server_ms="20000", fscore="0.7", precision="0.6",
                 recall="0.8", chamfer_l2="0.001", batch_max=mx, batch_mean=mean, queue_ms=queue)
    _write(tmp_path / "edge_timings.csv", app)
    _write(tmp_path / "edge_requests.csv", server, list(server[0].keys()))
    text = summarize(tmp_path)
    assert "fino a 3 nello stesso passaggio del decoder, in media 2.0 per oggetto" in text
    assert "| obj0 | meshpad | 120 | 20.0 | 0.70 | 0.60 | 0.80 | 0.00100 | 3 | 1.8 |" in text


REAL_SPLIT_SESSION = REAL_CPU_SESSION.parent / "20261216_102209_wifi"  # Quest 3S: the edge encodes, the headset makes all


def test_summary_says_how_many_job_threads_the_app_had(tmp_path):
    """With one, a model on the headset leaves no thread to the frames: 15-23 fps whatever the model (23 December)."""
    folder = tmp_path / REAL_SPLIT_SESSION.name
    shutil.copytree(REAL_SPLIT_SESSION, folder)
    assert "thread di lavoro" not in summarize(folder)  # the sessions before did not write it
    assert session_data(folder)["job_threads"] is None
    session = json.loads((folder / "session.json").read_text(encoding="utf-8"))
    for threads, warned in ((2, False), (1, True)):
        session["app"] = {"job_threads": threads, "cores": "4-6"}
        (folder / "session.json").write_text(json.dumps(session), encoding="utf-8")
        line = next(r for r in summarize(folder).splitlines() if "thread di lavoro" in r)
        assert f"{threads} thread di lavoro" in line and "4-6" in line and ("**Attenzione**" in line) is warned
        assert session_data(folder)["job_threads"] == threads


def test_summary_says_when_the_objects_were_made_without_looking(tmp_path):
    """«anche senza guardarli» (all_objects), on the headset alone or with the split: the visible-to-mesh times start when
    the room opens, so the summary says so; with the objects in view (16 Dec) nothing changes."""
    folder = tmp_path / REAL_SPLIT_SESSION.name
    shutil.copytree(REAL_SPLIT_SESSION, folder)
    note = "Tutti gli oggetti, anche senza guardarli"
    assert note not in summarize(folder)
    session = json.loads((folder / "session.json").read_text(encoding="utf-8"))
    session["reserve"]["all_objects"] = True
    (folder / "session.json").write_text(json.dumps(session), encoding="utf-8")
    text = summarize(folder)
    assert note in text and text.index(note) > text.index("## Dall'ingresso in vista alla mesh")
    session["reserve"]["split"] = False  # a reserve only finishes what the edge was making
    (folder / "session.json").write_text(json.dumps(session), encoding="utf-8")
    assert note not in summarize(folder)


def test_clocks_line_up_a_server_on_another_pc_in_another_time_zone(tmp_path):
    from benchmarks.quest_report import Clocks

    headset_tz = 3600.0                      # the headset writes local times at UTC+1
    server_ahead = 7.5                       # the lab PC's clock is 7.5 s ahead of this PC
    app, server = _rows(3, offset=0.0)       # app rows logged on the headset clock = PC clock here
    clocks = Clocks(headset_utc_offset_s=headset_tz, server_offset_s=server_ahead)
    for s in server:                         # the server logs its own clock as t_epoch, and a UTC local time
        t_pc = Clocks(headset_utc_offset_s=headset_tz).app(s["timestamp"])
        s["t_epoch"] = f"{t_pc + server_ahead:.3f}"
        s["timestamp"] = "2000-01-01T00:00:00.000"   # nonsense: must not be used when t_epoch is there
    matched = match_server_rows(app, server, 0.0, clocks=clocks)
    assert [m["object_id"] for m in matched] == ["obj0", "obj1", "obj2"]
    assert abs(estimate_offset(app, server, clocks=clocks)) < 0.01


def test_summary_of_a_session_with_the_server_on_another_pc(tmp_path):
    app, server = _rows(2)
    _write(tmp_path / "edge_timings.csv", app)
    (tmp_path / "session.json").write_text(json.dumps(
        {"link": "wifi", "server_remote": True, "server_clock_offset_s": {"start": 2.0, "end": 2.2},
         "server": {"label": "MeshAnything V2", "device_name": "NVIDIA GeForce RTX 4090"}}))
    text = summarize(tmp_path)
    assert "Server su un altro PC: MeshAnything V2 su NVIDIA GeForce RTX 4090" in text and "+2.10 s" in text


def test_session_data_reads_the_real_cpu_session(tmp_path):
    folder = tmp_path / REAL_CPU_SESSION.name
    shutil.copytree(REAL_CPU_SESSION, folder)
    d = session_data(folder)
    assert (d["session"], d["link"], d["where"]) == (REAL_CPU_SESSION.name, "device", "headset")
    assert (d["model"], d["backend"], d["precision"]) == ("meshinpainting", "cpu", "fp32")
    assert [o["id"] for o in d["objects"]] == ["lamp_01", "bench_01", "box_01", "bookcase_01", "table_01", "chair_01"]
    box = next(o for o in d["objects"] if o["id"] == "box_01")
    assert round(box["seconds"], 1) == 3.3 and box["tokens"] == 43 and box["steps"] == 14 and box["triangles"] == 12
    assert box["mesh"] == "meshes/20261204_152613_box_01_a1.obj"
    assert d["fps"]["generating_median"] == 19
    assert round(d["ready_s"], 1) == 62.8


def _edge_session(tmp_path):
    app, server = _rows()
    for i, row in enumerate(server):
        row.update(model="meshpad", triangles=str(10 + i), fscore=f"0.{i + 5}", server_ms="2010", decode_steps="70",
                   mesh_file=f"abc{i}_obj{i}.glb")
    _write(tmp_path / "edge_timings.csv", app)
    _write(tmp_path / "edge_requests.csv", server)
    start = T0.timestamp() - 5
    (tmp_path / "session.json").write_text(json.dumps(
        {"link": "usb", "package": "com.x.app", "started_pc": start, "ended_pc": start + 30,
         "clock_offset_s": {"start": OFFSET, "end": OFFSET}}))
    return tmp_path


def test_session_data_of_an_edge_session(tmp_path):
    d = session_data(_edge_session(tmp_path))
    assert (d["link"], d["where"], d["model"], d["backend"]) == ("usb", "edge", "meshpad", None)
    assert [o["id"] for o in d["objects"]] == ["obj0", "obj1", "obj2", "obj3"]
    assert [o["triangles"] for o in d["objects"]] == [10, 11, 12, 13]
    assert [o["fscore"] for o in d["objects"]] == [0.5, 0.6, 0.7, 0.8]
    assert d["objects"][0]["mesh"] == "meshes/abc0_obj0.glb" and d["objects"][0]["steps"] == 70
    assert round(d["objects"][0]["seconds"], 3) == 2.088


def _streamed_session(tmp_path, firsts=("612.0", "2088", "988.0", "1500.0")):
    """An Edge session whose meshes came piece by piece (first_ms: the request -> the first piece shown), but the
    second one, which came whole: first_ms = total_ms."""
    folder = _edge_session(tmp_path)
    with (folder / "edge_timings.csv").open(encoding="utf-8", newline="") as f:
        app = list(csv.DictReader(f))
    for row, first in zip(app, firsts):
        row["first_ms"] = first
    _write(folder / "edge_timings.csv", app)
    _write(folder / "ondemand_events.csv", [
        {"timestamp": row["timestamp"], "object": row["label"], "source": "edge",
         "visible_to_mesh_ms": str(float(row["total_ms"]) + 400), "visible_to_first_ms": str(float(first) + 400)}
        for row, first in zip(app, firsts)])
    return folder


def _turns_session(tmp_path, pauses, **session):
    """An Edge session with --batch 8 whose server put objects aside for others: pauses = (times, ms) of each."""
    folder = _edge_session(tmp_path)
    with (folder / "edge_requests.csv").open(encoding="utf-8", newline="") as f:
        server = list(csv.DictReader(f))
    for row, (times, ms) in zip(server, pauses):
        row.update(batch_max="8", batch_mean="7.5", queue_ms=str(ms + 100), paused_ms=str(ms), pauses=str(times))
    _write(folder / "edge_requests.csv", server)
    saved = json.loads((folder / "session.json").read_text(encoding="utf-8"))
    (folder / "session.json").write_text(json.dumps({**saved, **session}), encoding="utf-8")
    return folder


def test_objects_that_took_turns(tmp_path):
    text = summarize(_turns_session(tmp_path, [(0, 0.0), (1, 1200.0), (2, 3400.0), (0, 0.0)]))
    assert "2 su 4 hanno lasciato il posto ad altri e ripreso dopo (`mesh_wrappers/turns.py`), 2.3 s in mediana e 3.4 al massimo" in text


def test_a_session_whose_server_did_not_take_turns(tmp_path):
    text = summarize(_turns_session(tmp_path, [(0, 0.0)] * 4, server_args="--backend model --model meshinpainting --batch 8 --no-turns"))
    assert "- Oggetti a turno: no (`--no-turns`)" in text and "lasciato il posto" not in text


def test_first_piece_of_streamed_meshes(tmp_path):
    folder = _streamed_session(tmp_path)
    d = session_data(folder)
    assert [o["first_s"] for o in d["objects"]] == [0.612, None, 0.988, 1.5]
    assert d["first_s"] == 0.988  # the median of the streamed ones
    text = summarize(folder)
    assert "| Primo pezzo della mesh, ms | 612 | mediana 1244 (988-1500) |" in text
    assert "- Primo pezzo (in ordine): obj0 1.01 s, obj2 1.39 s, obj3 1.90 s" in text


def test_no_first_piece_without_streaming(tmp_path):
    folder = _edge_session(tmp_path)  # an app older than 12 December: no such columns
    assert session_data(folder)["first_s"] is None
    assert all(o["first_s"] is None for o in session_data(folder)["objects"])
    assert "Primo pezzo" not in summarize(folder)
    folder = _streamed_session(tmp_path, ("2088",) * 4)  # a new app with a server that does not stream
    assert session_data(folder)["first_s"] is None and "Primo pezzo" not in summarize(folder)


def _shared_session(tmp_path, missing=True, others=None):
    """The real headset (it waits from 4.6 to 13.4 s, 2.488 s for each mesh, first pieces 1.012, whole, 1.388, 1.9; missing: and
    for the laptop until the end, at 30 s) and three simulated ones, the third with its room already seen."""
    folder = _streamed_session(tmp_path)
    session = json.loads((folder / "session.json").read_text(encoding="utf-8"))
    start = session["started_pc"]
    (folder / "session.json").write_text(json.dumps({**session, "simulated": {"headsets": 3, "room_s": 120.0}}), encoding="utf-8")
    row = lambda at, first, mesh, outcome="done", headset=3: {  # noqa: E731
        "seen_epoch": start + at, "headset": headset, "object": "box_01", "first_s": first, "mesh_s": mesh, "outcome": outcome}
    _write(folder / "simulated.csv", [
        row(-9, 50.0, 90.0), row(4, 50.0, 90.0),  # seen before the real headset saw anything
        *([row(*r) for r in others] if others is not None else
          [*(row(4.8 + i, 0.1 * i, 2.0 * i, headset=1 + i % 2) for i in range(1, 9)), row(20, 0.4, "", "left", 1)])])
    (folder / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in [
        {"t": start, "object": "obj0", "event": "requested"}, {"t": start + 2, "object": "obj0", "event": "done"},
        *([{"t": start + 9, "object": "laptop_01", "event": "requested"}] if missing else [])]), encoding="utf-8")
    return folder


def test_the_real_headset_among_the_simulated_ones(tmp_path):
    """quest.py session --simulated 3: the same measures of both, over the seconds in which the real one waited, side by side."""
    folder = _shared_session(tmp_path)
    shared = session_data(folder)["simulated"]
    assert (shared["headsets"], shared["room_s"], shared["asking"]) == (3, 120.0, 2)
    assert shared["window_s"] == pytest.approx(30 - 4.575)  # the laptop never came
    assert shared["real"]["objects"] == 4 and shared["others"]["objects"] == 9
    assert shared["real"]["mesh_s"]["median"] == 2.488 and shared["real"]["first_s"] == {"median": 1.388, "p95": 2.488}
    assert shared["others"]["mesh_s"] == {"median": 10.0, "p95": None}  # one left the room without its mesh
    assert shared["others"]["in_time"]["10"] == 5 / 9 and shared["others"]["left"] == 1
    text = summarize(folder)
    assert "- Altri visori sullo stesso Edge: **3 simulati**" in text
    assert "| vero | 4 | 1,4 | 2,5 | 2,5 | 2,5 | 0% | 100% | 100% | 100% |" in text  # no first piece within 1 s, every mesh within 10
    assert "| simulati | 9 | 0,40 | 0,80 | 10,0 | mai | 100% | 56% | 89% | 89% |" in text
    assert "che intanto chiedevano oggetti: **2 su 3**" in text
    assert shared["missing"] == ["laptop_01"]  # not among the real one's waits: said, or a busy Edge would look better
    assert "Chiesti dal visore vero e non ancora arrivati alla fine: laptop_01." in text


def test_simulated_headsets_that_ask_when_the_real_one_has_finished(tmp_path):
    """They go from room to room until the session ends, and one whose room is all seen asks for nothing: what they waited
    before or after says nothing of the Edge the real headset had."""
    shared = session_data(_shared_session(tmp_path, missing=False, others=[(13.0, 0.1, 5.0), (13.5, 0.2, 7.0), (25, 0.3, 9.0)]))["simulated"]
    assert (shared["asking"], shared["others"]["objects"], shared["missing"]) == (1, 1, [])  # the last mesh came at 13.4 s
    assert shared["window_s"] == pytest.approx(13.363 - 4.575)
    folder = _shared_session(tmp_path, missing=False, others=[(25, 0.3, 9.0)])
    text = summarize(folder)
    assert "che intanto chiedevano oggetti: **0 su 3**" in text and "| simulati | 0 | – | – | – | – | – | – | – | – |" in text
    assert "mai" not in text  # nobody waited for ever


def test_a_session_alone_says_nothing_of_other_headsets(tmp_path):
    folder = _streamed_session(tmp_path)
    assert session_data(folder)["simulated"] is None and "simulati" not in summarize(folder)


def test_write_report_writes_summary_json(tmp_path):
    folder = _edge_session(tmp_path)
    write_report(folder)
    assert (folder / "summary.md").exists()
    assert json.loads((folder / "summary.json").read_text(encoding="utf-8")) == session_data(folder)


def test_a_session_whose_headset_helped_a_full_edge(tmp_path):
    """One mesh from the edge and one the headset finished while the edge made others: for the server that is a request like the
    others, not one that failed; the wearer waited for it as for any other."""
    app, server = _rows(1)
    done = dict(server[0], object_id="chair_01", status="by headset", detail="finished on the headset, after 30 tokens here", triangles="",
                server_ms="21000", t_epoch=str(T0.timestamp() + 8))
    _write(tmp_path / "edge_timings.csv", app)
    _write(tmp_path / "edge_requests.csv", [{**dict.fromkeys(done, ""), **server[0]}, done])
    at = lambda s: _iso(T0 + dt.timedelta(seconds=OFFSET + s))  # noqa: E731
    _write(tmp_path / "ondemand_events.csv", [
        {"timestamp": app[0]["timestamp"], "object": "obj0", "source": "edge", "visible_to_mesh_ms": "2100", "visible_to_first_ms": "150"},
        {"timestamp": at(30), "object": "chair_01", "source": "help", "visible_to_mesh_ms": "25000", "visible_to_first_ms": "140"}])
    _write(tmp_path / "reserve_events.csv", [
        {"timestamp": at(30), "object": "chair_01", "edge_tokens": "30", "device_tokens": "843", "silent_ms": "1010", "turn_ms": "0",
         "restart_ms": "2100", "rest_ms": "21000", "step_ms_p50": "108", "held_ms": "900", "longest_hold_ms": "6.5", "reason": "full"}])
    _write(tmp_path / "ondevice_timings.csv", [
        {"model": "meshinpainting", "backend": "cpu", "precision": "fp32", "encoder": "edge", "attempt": "1", "shown": "1", "timestamp": at(30),
         "object": "chair_01", "tokens": "873", "steps": "310", "triangles": "184", "total_ms": "23100"}])
    start = T0.timestamp() - 5
    (tmp_path / "session.json").write_text(json.dumps({
        "link": "wifi", "server_url": "http://192.168.1.50:8000", "package": "com.example.app", "started_pc": start, "ended_pc": start + 50,
        "clock_offset_s": {"start": OFFSET, "end": OFFSET}, "headset_utc_offset_s": None,
        "reserve": {"model": "meshinpainting", "backend": "cpu", "precision": "fp32", "frame_ms": 4, "help": True}}), encoding="utf-8")
    data = session_data(tmp_path)
    assert {o["id"]: o["by"] for o in data["objects"]} == {"obj0": "edge", "chair_01": "help"}
    assert (data["reserve"]["finished"], data["reserve"]["helped"]) == (0, 1)
    write_report(tmp_path)
    text = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert "finite dal visore con l'Edge pieno: 1" in text and "Richieste non riuscite" not in text
    assert "chair_01 25.0 s (visore)" in text


def test_a_session_whose_edge_was_lost(tmp_path):
    """Phase 3: two meshes from the edge, one it had begun finished by the headset, one made by the headset alone. The
    report says who made what, how long the user waited for the headset to go on, and the fps meanwhile."""
    app, server = _rows(2)
    _write(tmp_path / "edge_timings.csv", app)
    _write(tmp_path / "edge_requests.csv", server)
    start = T0.timestamp() - 5
    at = lambda s: _iso(T0 + dt.timedelta(seconds=OFFSET + s))  # noqa: E731  headset clock
    events = [{"timestamp": r["timestamp"], "object": r["label"], "source": "edge", "visible_to_mesh_ms": "2100",
               "visible_to_first_ms": "150"} for r in app]
    events += [{"timestamp": at(30), "object": "chair_01", "source": "reserve", "visible_to_mesh_ms": "25000", "visible_to_first_ms": "140"},
               {"timestamp": at(40), "object": "lamp_01", "source": "reserve", "visible_to_mesh_ms": "18000", "visible_to_first_ms": "9000"}]
    _write(tmp_path / "ondemand_events.csv", events)
    _write(tmp_path / "reserve_events.csv", [
        {"timestamp": _iso(T0 - dt.timedelta(days=1)), "object": "box_01", "edge_tokens": "6", "device_tokens": "37", "silent_ms": "0",
         "turn_ms": "1", "restart_ms": "1", "rest_ms": "1", "step_ms_p50": "1", "held_ms": "1", "longest_hold_ms": "1"},  # another day
        {"timestamp": at(30), "object": "chair_01", "edge_tokens": "300", "device_tokens": "573", "silent_ms": "2010", "turn_ms": "100",
         "restart_ms": "4400", "rest_ms": "21000", "step_ms_p50": "108", "held_ms": "900", "longest_hold_ms": "6.5"},
        {"timestamp": at(40), "object": "lamp_01", "edge_tokens": "0", "device_tokens": "223", "silent_ms": "0", "turn_ms": "0",
         "restart_ms": "1800", "rest_ms": "8000", "step_ms_p50": "105", "held_ms": "300", "longest_hold_ms": "6.1"}])
    row = {"model": "meshinpainting", "backend": "cpu", "precision": "fp32", "encoder": "edge", "attempt": "1", "shown": "1"}
    _write(tmp_path / "ondevice_timings.csv", [
        {**row, "timestamp": at(30), "object": "chair_01", "tokens": "873", "steps": "210", "triangles": "184", "total_ms": "25400"},
        {**row, "timestamp": at(40), "object": "lamp_01", "tokens": "223", "steps": "82", "triangles": "44", "total_ms": "9800"}])
    _write(tmp_path / "ondevice_load.csv", [{"timestamp": at(-4), "model": "meshinpainting", "part": "decoder", "seconds": "6.1", "mb": "654"}])
    fps = [{"headset_time": start + OFFSET + 1 + i, "pid": 1, "process": "com.example.app", "fps_target": 72, "stale": 0,
            "fps": 60 if 4.6 + 5 <= i + 1 <= 45 else 72} for i in range(48)]
    _write(tmp_path / "fps.csv", fps)
    session = {"link": "wifi", "server_url": "http://192.168.1.50:8000", "package": "com.example.app", "started_pc": start,
               "ended_pc": start + 50, "clock_offset_s": {"start": OFFSET, "end": OFFSET}, "headset_utc_offset_s": None,
               "reserve": {"model": "meshinpainting", "backend": "cpu", "precision": "fp32", "frame_ms": 4},
               "edge_off": {"off_pc": T0.timestamp() + 2, "back_pc": None}}
    (tmp_path / "session.json").write_text(json.dumps(session), encoding="utf-8")

    data = session_data(tmp_path)
    assert data["where"] == "edge"
    by = {o["id"]: o for o in data["objects"]}
    assert [o["id"] for o in data["objects"]] == ["obj0", "obj1", "chair_01", "lamp_01"]
    assert (by["obj0"]["by"], by["chair_01"]["by"], by["chair_01"]["edge_tokens"]) == ("edge", "reserve", 300)
    assert by["chair_01"]["triangles"] == 184 and by["lamp_01"]["edge_tokens"] == 0
    assert data["reserve"]["finished"] == 1 and data["reserve"]["made"] == 1
    assert data["reserve"]["restart_s"] == 4.4  # of the meshes it took over, from its turn to its first tokens
    assert data["reserve"]["fps_median"] == 60 and data["fps"]["idle_median"] == 72
    text = summarize(tmp_path)
    assert "## Riserva sul visore" in text and "spento" in text
    assert "Decoder sul visore: meshinpainting, Sentis CPU, fp32, al più 4 ms" in text
    session["reserve"].update(model="meshpad", split=True, speculator=False)  # the split may do without: another measure
    (tmp_path / "session.json").write_text(json.dumps(session), encoding="utf-8")
    assert "Decoder sul visore: meshpad, Sentis CPU, fp32, senza speculatore, al più 4 ms" in summarize(tmp_path)
    session["reserve"].update(model="meshinpainting", split=False, speculator=True)
    (tmp_path / "session.json").write_text(json.dumps(session), encoding="utf-8")
    chair = next(line for line in text.splitlines() if line.startswith("| chair_01 "))
    assert "300" in chair and "573" in chair and "4,4" in chair
    assert "box_01" not in text and "## Generazione sul visore (nessun server)" not in text

    from benchmarks import measures

    where = {r["oggetto"]: r["dove"] for r in measures.session_rows(tmp_path)}
    assert where == {"obj0": "edge", "obj1": "edge", "chair_01": "visore (riserva)", "lamp_01": "visore (riserva)"}
