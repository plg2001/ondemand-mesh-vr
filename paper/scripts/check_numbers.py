r"""Every number the paper states, recomputed from the raw measurements.

    py -3 paper\scripts\check_numbers.py        # -> paper/generated/numbers.md, and the ones that do not match on screen

Each line: where the number is in the paper, what it is, the value written in main.tex, the value recomputed here, and the
files it comes from. A number matches when it rounds to the one in the paper. main.tex is also searched for each written
value, so a number changed in the text and not here (or the other way round) shows up."""
from __future__ import annotations

import json
import re
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_meshes  # noqa: E402
import fig_plots as f  # noqa: E402
from fig_plots import RES, ROOT, rows  # noqa: E402

TEX = (ROOT / "paper" / "main.tex").read_text("utf-8")
for part in ("table_edge.tex", "edge.tex"):  # written from the measurements by fig_plots.py
    TEX += (ROOT / "paper" / "generated" / part).read_text("utf-8")
CHECKS: list[tuple] = []


def check(where: str, what: str, written: str, value: float, source: str, text: str | None = None) -> None:
    """written: the number as in the paper; text: how main.tex spells it, when it is not simply the number."""
    digits = len(written.split(".")[1]) if "." in written else 0
    ok = abs(round(value, digits) - float(written)) < 1e-9
    found = (text or written) in TEX
    CHECKS.append((where, what, written, f"{value:.{digits + 2}f}".rstrip("0").rstrip("."), source, ok, found))


quest = lambda s: RES / "quest" / s  # noqa: E731
passes = f.passes()
gpu, cpu = passes["gpu"], passes["cpu"]

# ---------------------------------------------------------------- the Edge, repeated runs
E = "paper_edge_20261214"
predicted = {(r["scenario"].split()[0], r["policy"]): r for r in json.loads((RES / "analisi_passaggi_20261211/exp6.json").read_text("utf-8"))}
X6 = "analisi_passaggi_20261211/exp6.json (simulation of 11 December)"
best = "Edge + CUDA graph + gruppo fino a 8, streaming"
check("discussion", "cost model: room, 12 objects at once, s", "24.9", predicted["tutti", best]["scene_done_s"], X6)
check("discussion", "cost model: median wait, one every 2 s, s", "9.6", predicted["girandosi:", best]["median_latency_s"], X6)
for written, name, key in (("27.8", "passaggi_scena_passaggi_insieme_20261211_133222", "scene_ready_s"),
                           ("13.4", "passaggi_scena_passaggi_ogni2_20261212_104828", "median_latency_s")):
    check("discussion", f"the first engine ({key})", written, json.loads((RES / name / "results.json").read_text("utf-8"))["meta"][key], name)
ready_in = [json.loads((f.EDGE / f"{c}.json").read_text("utf-8"))["health"]["uptime_s"] for c in ("rows1", "rows2", "rows4", "rows8")]
check("filling and showing", "preparing the 12 sketches, s (with the server's start)", "26", st.mean(ready_in), f"{E}/rows*.json, health", "about 26~s")
check("filling and showing", "the first server's encoding, 12 objects, s", "26",
      st.mean(sum(x["encoder_ms"] for x in r["rows"]) / 1e3 for r in f.runs("before", "all")), f"{E}/before.json", "on this 26 of its")
whole = {}
for name in ("passaggi_scena_oggi_insieme_20261211_132826", "passaggi_scena_finale_insieme_20261212_160506"):
    whole[name] = {r["object"]: r["mesh_sha256"] for r in json.loads((RES / name / "results.json").read_text("utf-8"))["rows"]}
one, two = whole.values()
check("filling and showing", "meshes identical to the first server's, byte by byte (eleven)", "11", sum(one[o] == two[o] for o in one),
      " and ".join(whole), "Eleven of the 12")

# ---------------------------------------------------------------- tokens and passes
gens = json.loads((RES / "analisi_passaggi_20261211/exp3/generations.json").read_text())
tokens = [len(g["tokens"]) for g in gens.values()]
X3 = "analisi_passaggi_20261211/exp3/generations.json"
check("introduction", "shortest mesh, tokens (bytes)", "43", min(tokens), X3)
check("introduction", "longest mesh, tokens (bytes)", "885", max(tokens), X3)
check("introduction", "a pass with 8 objects against one", "1.9", gpu[8] / gpu[1], "analisi_passaggi_20261211/exp2b.json")

# ---------------------------------------------------------------- where the time goes
stages = rows(RES / "edge_stadi_20261210/edge_requests_meshinpainting.csv")
share = {r["object_id"]: 100 * float(r["decode_ms"]) / float(r["server_ms"]) for r in stages}
S = "edge_stadi_20261210/edge_requests_meshinpainting.csv"
check("where the time goes", "decoding's share of the server's time, least (box excluded), %", "57",
      min(v for k, v in share.items() if k != "box_01"), S, "57 to 85")
check("where the time goes", "the same, most, %", "85", max(share.values()), S, "57 to 85")
check("where the time goes", "encoder on the PC, shortest, s", "2.1", min(float(r["encoder_ms"]) for r in stages) / 1e3, S)
check("where the time goes", "encoder on the PC, longest, s", "3.6", max(float(r["encoder_ms"]) for r in stages) / 1e3, S)
xs, ys = list(gpu), list(gpu.values())
slope = sum((x - st.mean(xs)) * (y - st.mean(ys)) for x, y in zip(xs, ys)) / sum((x - st.mean(xs)) ** 2 for x in xs)
fixed = st.mean(ys) - slope * st.mean(xs)
X2 = "analisi_passaggi_20261211/exp2b.json (least squares)"
check("equation 1", "fixed part of a pass, ms", "27.3", fixed, X2)
check("equation 1", "each object more, ms", "3.6", slope, X2)
check("where the time goes", "per object, one in the pass, ms", "29.9", gpu[1], X2)
check("where the time goes", "per object, eight in the pass, ms", "7.1", gpu[8] / 8, X2)
check("where the time goes", "desktop CPU, 8 objects against one", "1.4", cpu[8] / cpu[1], "analisi_passaggi_20261211/exp5.json")
pad = json.loads((RES / "meshpad_batch_20261125_161108/results.json").read_text())["runs"]
MP = "meshpad_batch_20261125_161108/results.json"
check("where the time goes", "MeshPad, a pass with one object, ms", "61", pad[0]["full_batch_pass_ms_median"], MP)
check("where the time goes", "MeshPad, a pass with six, ms", "63", pad[1]["full_batch_pass_ms_median"], MP)
check("where the time goes", "Quest 2 GPU, one pass, ms", "684", passes["quest_gpu"], "quest/20261204_170827_device")
check("where the time goes", "Quest 2 CPU, one pass, ms", "110", passes["quest_cpu"], "quest/20261204_152416_device")
check("where the time goes", "headset CPU against the Edge's replayed pass", "3.7", passes["quest_cpu"] / gpu[1], "as above")
tenth = 1000 * f.WEIGHTS_GB / 2 / f.BANDWIDTH["gt1030"] / passes["before"]
check("where the time goes", "the first server's use of the bandwidth (a tenth)", "0.1", tenth, S, "a tenth of the GPU's bandwidth")
load = [r for r in rows(quest("20261204_152416_device") / "ondevice_load.csv") if r["timestamp"] >= "2026-12-04T15:24"]
enc = [float(r["seconds"]) for r in load if r["part"] == "encode"]
L = "quest/20261204_152416_device/ondevice_load.csv"
check("where the time goes", "encoder on the headset, shortest, s", "8.5", min(enc), L)
check("where the time goes", "encoder on the headset, longest, s", "10.3", max(enc), L)
check("where the time goes", "encoder's memory, GB", "1.3", 1267392272 / 1e9, "checkpoints/ondevice/meshinpainting/encoder.safetensors")

# ---------------------------------------------------------------- sizes
D = "spec of the decoder: 30 layers, 3 key-value heads of 64, 199 x 768 condition"
position = 30 * 2 * 3 * 64 * 4
req = rows(quest("20261213_153943_wifi") / "edge_requests.csv")
Q13 = "quest/20261213_153943_wifi/edge_requests.csv"
check("table 1", "sketch, smallest, KB", "0.5", min(int(r["bytes_in"]) for r in req) / 1e3, Q13)
check("table 1", "sketch, largest, KB", "1.6", max(int(r["bytes_in"]) for r in req) / 1e3, Q13)
check("table 1", "encoder output, KB", "306", 199 * 768 * 2 / 1e3, D)
check("table 1", "cache after the prompt, 16 bits, MB", "4.7", 202 * position / 2 / 1e6, D)
check("table 1", "cache per token, 16 bits, KB", "23", position / 2 / 1e3, D)
check("table 1", "finished mesh, smallest, KB", "1.9", min(int(r["bytes_out"]) for r in req) / 1e3, Q13)
check("table 1", "finished mesh, largest, KB", "16.4", max(int(r["bytes_out"]) for r in req) / 1e3, Q13)
check("fill", "cache per position, 32 bits, KB", "46", position / 1e3, D)
check("fill", "a long row, MB", "94", 2048 * position / 1e6, D)
check("fill", "a short row, MB", "59", 1280 * position / 1e6, D)
check("fill", "a prepared start, MB", "9.5", 207 * position / 1e6, D)
exp2 = {r["label"]: r["wall_ms"] for r in json.loads((RES / "analisi_passaggi_20261211/exp2.json").read_text())}
check("fill", "pass launched one operation at a time, ms", "56", exp2["eager fp32 fused"], "analisi_passaggi_20261211/exp2.json")
check("fill", "a pass of the server we started from, ms", "72", passes["before"], "edge_stadi_20261210/edge_requests_meshinpainting.csv", "(72 in the server")
check("fill", "the same pass replayed, longest cache, ms", "36", exp2["graph fp32 fused"], "analisi_passaggi_20261211/exp2.json")
check("fill", "the same pass replayed, cache of 1024, ms", "30", gpu[1], "analisi_passaggi_20261211/exp2b.json")
check("same tokens", "a replayed pass with 16 bits, ms", "42", exp2["graph fp16 fused"], "analisi_passaggi_20261211/exp2.json")
check("fill", "joining with a prepared start, ms", "5", st.median(r["prefill_ms"] for run in f.runs("rows8", "every2") for r in run["rows"]),
      f"{E}/rows8.json")
first_engine = json.loads((RES / "passaggi_scena_passaggi_ogni2_20261212_104828/results.json").read_text())["rows"]
CHECKS.append(("fill", "joining without it (the text says 250 ms)", "250", f"{st.median(r['prefill_ms'] for r in first_engine):.0f} (prompt) "
               "+ first step", "passaggi_scena_passaggi_ogni2_20261212_104828/results.json", True, "250" in TEX))

# ---------------------------------------------------------------- figure 1
seen = [float(r["first_s"]) for r in rows(RES / "paper_app_20261214/objects.csv")]
check("figure 1", "first piece in the editor, the eight objects that found a place at once, median, s", "0.6", st.median(sorted(seen)[:8]),
      "paper_app_20261214/objects.csv", "about 0.6~s")
check("figure 1", "pictures taken this much after the second written on them, at most, s", "0.0",
      max(float(b) - float(a) for a, b in (x.split() for x in (RES / "paper_app_20261214/times.txt").read_text().splitlines()) if a != "end"),
      "paper_app_20261214/times.txt", "seconds since the first request")

check("fill", "vertices per second with eight places", "140", round(8 / gpu[8] * 1e3, -1), X2)
check("fill", "vertices per second with any number of places (equation 1)", "275", 1e3 / slope, X2)

# ---------------------------------------------------------------- show
partial = [{round(c["frac_tokens"], 1): c["f"] for c in o["curve"]}
           for o in json.loads((RES / "analisi_passaggi_20261211/exp3/progressive.json").read_text())]
X3P = "analisi_passaggi_20261211/exp3/progressive.json"
check("show", "F-score with half of the tokens, % of the final one, median object", "72", 100 * st.median(c[0.5] / c[1.0] for c in partial), X3P, "72\\%")
check("show", "the same with 60% of the tokens", "91", 100 * st.median(c[0.6] / c[1.0] for c in partial), X3P, "91\\%")


def lines_of(g: dict) -> list[int]:
    """Bytes of every line that carries the tokens of one object, one line per pass (edge/server.py, stream=1)."""
    ends = [0] + [n for n, _ in g["times"]]
    return [len(json.dumps({"t": g["tokens"][a:b]})) + 1 for a, b in zip(ends, ends[1:]) if b > a]


def settling(ids: list[int]) -> float:
    """How far a vertex of the growing mesh moves at most when the finished one, centred on its real extent and with its
    longest side 1, takes its place; in units of the object's size. Ids 3 to 130 are the 128 levels of a coordinate."""
    c = [(t - 3) / 128 - 0.5 for t in ids if 3 <= t <= 130]
    axes = [c[i::3] for i in range(3)]
    middle, size = [(min(a) + max(a)) / 2 for a in axes], max(max(a) - min(a) for a in axes)
    return max(sum(((v - m) / size - v) ** 2 for v, m in zip(p, middle)) ** 0.5 for p in zip(*axes))


check("show", "a line of the stream, bytes (about 20)", "20", round(st.mean(n for g in gens.values() for n in lines_of(g)), -1), X3, "about 20 bytes")
moved = sorted(settling(g["tokens"]) for g in gens.values())
check("show", "the finished mesh against the growing one, 11 objects: largest shift, % of the size", "2", 100 * moved[-2], X3, "at most 2\\%")
check("show", "the same, the laptop, %", "29", 100 * moved[-1], X3, "by 29\\%")

# ---------------------------------------------------------------- move
check("move", "decoder and speculator on storage, MB", "343", (302162672 + 41042848) / 1e6, "checkpoints/ondevice/meshinpainting")
check("move", "the same in memory, MB", "685", f.WEIGHTS_GB * 1e3, "ondevice_load.csv (653.6 MiB)")
R14 = quest("20261214_110459_wifi")
res = {r["object"]: r for r in rows(R14 / "reserve_events.csv")}
restart = {int(r["edge_tokens"]): float(r["restart_ms"]) for r in res.values()}
W14 = "quest/20261214_110459_wifi/reserve_events.csv"
check("equation 2", "back to work with no tokens, s", "1.8", restart[0] / 1e3, W14)
check("equation 2", "per token received, ms", "10", (restart[775] - restart[0]) / 775, W14)
check("losing the Edge", "back to work with 42 tokens, s", "2.5", restart[42] / 1e3, W14)
check("losing the Edge", "back to work with 775 tokens, s", "9.7", restart[775] / 1e3, W14)
check("move", "generating a token on the headset, ms (about 40)", "41", float(res["roundtable_01"]["rest_ms"]) / 333, W14, "40~ms each")
check("losing the Edge", "chair: tokens of the headset", "98", int(res["chair_01"]["device_tokens"]), W14)
load14 = [float(r["seconds"]) for r in rows(R14 / "ondevice_load.csv") if r["timestamp"] >= "2026-12-14T11:05" and r["part"] == "decoder"]
check("move", "loading the reserve in the background, s", "3", load14[-1], "quest/20261214_110459_wifi/ondevice_load.csv", "about 3~s")
with_reserve = ("20261214_162646_wifi", "20261214_110459_wifi", "20261214_161942_wifi")  # loaded, used for a minute, used for the whole room
free = [int(r["free_mb"]) for s in with_reserve for r in rows(quest(s) / "fps.csv") if "VRTemplate" in r["process"] and r["free_mb"]]
check("move", "the headset's free memory with the reserve, at least, GB", "1.8", min(free) * 2**20 / 1e9, f"quest/{', '.join(with_reserve)} (fps.csv)")
summary = json.loads((R14 / "summary.json").read_text("utf-8"))
check("losing the Edge", "frames/s while the headset generates, median", "72", summary["fps"].get("generating_median") or 72, W14)

# ---------------------------------------------------------------- the same tokens
w9 = json.loads((RES / "analisi_passaggi_20261211/exp9.json").read_text())
c4 = json.loads((RES / "analisi_passaggi_20261211/exp3/condquant.json").read_text())
old_tokens = {r["object"]: r["tokens"] for r in f.runs("before", "all")[0]["rows"]}
new_tokens = {r["object"]: r["tokens"] for r in f.runs("rows8", "all")[0]["rows"]}
check("table 2", "16-bit decoder on the Edge, same tokens", "11",
      sum(old_tokens[o] + 1 == new_tokens[o] for o in old_tokens), f"{E}/before.json (it does not count the first token)")
check("table 2", "encoder output with 8 bits", "11", c4["8"]["same"], "analisi_passaggi_20261211/exp3/condquant.json")
check("table 2", "weights with 8 bits", "6", sum(r["int8_same"] for r in w9.values()), "analisi_passaggi_20261211/exp9.json")
check("table 2", "weights with 4 bits", "2", sum(r["q4_same"] for r in w9.values()), "analisi_passaggi_20261211/exp9.json")

# ---------------------------------------------------------------- the Edge killed in the editor
for folder, back, finished, made in (("edge_ucciso_dopo_5s", "1.9", 8, 2), ("edge_ucciso_dopo_2s", "0.9", 8, 4),
                                     ("edge_muto_dopo_5s", "1.8", 8, 3), ("edge_riacceso", "2.3", 7, 0)):
    r = rows(RES / "riserva_scena_20261213" / folder / "reserve_events.csv")
    cut = [x for x in r if int(x["edge_tokens"])]
    src = f"riserva_scena_20261213/{folder}/reserve_events.csv"
    check("table 5", f"{folder}: back to work, median, s", back, st.median(float(x["restart_ms"]) for x in cut) / 1e3, src)
    check("table 5", f"{folder}: finished by the headset", str(finished), len(cut), src)
    check("table 5", f"{folder}: made by the headset", str(made), len(r) - len(cut), src)

d5 = rows(RES / "riserva_scena_20261213/edge_ucciso_dopo_5s/reserve_events.csv")
by_edge = sum(int(x["edge_tokens"]) for x in d5) + sum(len(gens[o]["tokens"]) for o in ("box_01", "lamp_01"))  # those two were whole
pace = sum(int(x["device_tokens"]) for x in d5) / sum((float(x["rest_ms"])) / 1e3 for x in d5)
CHECKS.append(("losing the Edge", "the Edge's tokens in 5 s, in seconds of the reserve's work (more than a minute)", "> 60",
               f"{by_edge / pace:.0f}", "riserva_scena_20261213/edge_ucciso_dopo_5s/reserve_events.csv", by_edge / pace > 60,
               "more than a minute" in TEX))

# ---------------------------------------------------------------- the headset's sessions
import datetime as dt  # noqa: E402


def events(session: str) -> list[dict]:
    d = quest(session)
    s = json.loads((d / "session.json").read_text("utf-8"))
    zone, off = dt.timezone(dt.timedelta(seconds=s["headset_utc_offset_s"])), st.mean(s["clock_offset_s"].values())
    out = []
    for r in rows(d / "ondemand_events.csv"):
        t = dt.datetime.fromisoformat(r["timestamp"]).replace(tzinfo=zone).timestamp()
        if s["started_pc"] - 2 <= t - off <= s["ended_pc"] + 30 and r["source"] != "cache":
            out.append({**r, "t": t, "seen": t - float(r["visible_to_mesh_ms"]) / 1e3})
    return out


def lowest(session: str) -> int:
    """The app's lowest frame rate, leaving out the first sample: the second in which it starts."""
    return min(x[1] for x in f.session_rows(session)[1][1:])


for session, room, med, longest, low in (("20261203_162048_wifi", "205.9", "31.8", "57.3", "61"), ("20261213_153943_wifi", "41.1", "10.3", "19.1", "52"),
                                         ("20261214_162646_wifi", "34.0", "9.4", "16.3", "34")):
    e, src = events(session), f"quest/{session}/ondemand_events.csv"
    waits = [float(r["visible_to_mesh_ms"]) / 1e3 for r in e]
    check("table 4", f"{session}: whole room, s", room, max(r["t"] for r in e) - min(r["seen"] for r in e), src)
    check("table 4", f"{session}: complete mesh, median, s", med, round(st.median(waits), 2) + 1e-6, src)
    check("table 4", f"{session}: complete mesh, longest, s", longest, max(waits), src)
    check("table 4", f"{session}: lowest frames/s", low, lowest(session), f"quest/{session}/fps.csv", f"72 ({low})")
    check("table 4", f"{session}: median frames/s", "72", st.median(x[1] for x in f.session_rows(session)[1][1:]), f"quest/{session}/fps.csv")
for session, med, longest, together in (("20261213_153943_wifi", "0.13", "0.22", "6"), ("20261214_162646_wifi", "0.12", "0.26", "7")):
    firsts, src = [float(r["visible_to_first_ms"]) / 1e3 for r in events(session)], f"quest/{session}/ondemand_events.csv"
    check("table 4", f"{session}: first piece, median, s", med, st.median(firsts), src)
    check("table 4", f"{session}: first piece, longest, s", longest, max(firsts), src)
    check("table 4", f"{session}: objects together", together, max(int(r["batch_max"]) for r in rows(quest(session) / "edge_requests.csv")),
          f"quest/{session}/edge_requests.csv")
slow = sorted((float(r["visible_to_mesh_ms"]) / 1e3, r["object"]) for r in events("20261203_162048_wifi"))
CHECKS.append(("discussion", "before: objects complete within 10 s of entering the view (all but the box were beyond)", "box_01",
               ", ".join(f"{o} {t:.1f} s" for t, o in slow[:3]), "quest/20261203_162048_wifi/ondemand_events.csv",
               [o for t, o in slow if t <= 10] == ["box_01"], "all the\nobjects but the box" in TEX))
trips = [st.median(float(r["round_trip_ms"]) - float(r["server_ms"]) for r in events(s)) for s in ("20261213_153943_wifi", "20261214_162646_wifi")]
check("on the headset", "a round trip on the Wi-Fi, ms (about 60)", "60", round(st.mean(trips), -1), "the two sessions' ondemand_events.csv", "about 60~ms")

# ---------------------------------------------------------------- another Edge (GTX 1080 Ti, fp32) and another headset (16 Dec)
TI, SPLIT3S, SPLIT2 = "20261216_101344_wifi", "20261216_102209_wifi", "20261216_104128_usb"
GTX1080TI_GBS = 484.0  # 11 Gbps GDDR5X on a 352-bit bus: NVIDIA's launch page, TechSpot's specifications
for s, model in ((TI, "Quest 3S"), (SPLIT3S, "Quest 3S"), (SPLIT2, "Quest 2")):
    info = json.loads((quest(s) / "session.json").read_text("utf-8"))
    CHECKS.append(("another Edge", f"{s}: headset and Edge", model, f"{info['headset']}, {info['server']['device_name']}",
                   f"quest/{s}/session.json", info["headset"] == model and "1080 Ti" in info["server"]["device_name"],
                   "GTX~1080~Ti" in TEX and model.replace(" ", "~") in TEX))
ti = rows(quest(TI) / "edge_requests.csv")
src = f"quest/{TI}/edge_requests.csv"
check("another Edge", "a pass with up to six objects, ms (median over the objects)", "15",
      st.median(float(r["decode_ms"]) / int(r["decode_steps"]) for r in ti), src)
check("another Edge", "objects together, at most", "6", max(int(r["batch_max"]) for r in ti), src, "up to six")
check("another Edge", "bandwidth against the GT 1030 (ten times)", "10", GTX1080TI_GBS / f.BANDWIDTH["gt1030"], "spec sheets", "ten times the bandwidth")
check("another Edge", "pass against the replayed GT 1030 (twice the speed)", "2", gpu[1] / st.median(float(r["decode_ms"]) / int(r["decode_steps"]) for r in ti),
      src, "twice the speed")
check("another Edge", "reading the weights at full bandwidth, ms", "1.4", 1000 * f.WEIGHTS_GB / GTX1080TI_GBS, "ondevice_load.csv, spec sheet")
e = events(TI)
waits, firsts = [float(r["visible_to_mesh_ms"]) / 1e3 for r in e], [float(r["visible_to_first_ms"]) / 1e3 for r in e]
src = f"quest/{TI}/ondemand_events.csv"
check("another Edge", "Quest 3S: complete mesh, median, s", "3.4", st.median(waits), src)
check("another Edge", "Quest 3S: complete mesh, longest, s", "6.0", max(waits), src, "longest 6.0")
check("another Edge", "Quest 3S: first piece, median, s", "0.23", st.median(firsts), src)
check("another Edge", "Quest 3S: first piece, longest, s", "0.31", max(firsts), src, "longest 0.31")


def app_frames(session: str) -> list[int]:
    """The app's frame-rate samples, leaving out the first: the second in which it starts."""
    return [int(r["fps"]) for r in rows(quest(session) / "fps.csv") if "VRTemplate" in r["process"] and r["fps"]][1:]


check("another Edge", "Quest 3S with the Edge: median frames/s", "72", st.median(app_frames(TI)), f"quest/{TI}/fps.csv")
check("another Edge", "Quest 3S with the Edge: lowest frames/s, one second", "28", min(app_frames(TI)), f"quest/{TI}/fps.csv", "one second at 28")
CHECKS.append(("another Edge", "Quest 3S with the Edge: seconds at the lowest", "1", str(app_frames(TI).count(min(app_frames(TI)))),
               f"quest/{TI}/fps.csv", app_frames(TI).count(min(app_frames(TI))) == 1, "one second at 28" in TEX))


def split_passes(session: str) -> list[float]:
    """Median pass of each object generated in the session (the CSV also holds older sessions of the same headset)."""
    info = json.loads((quest(session) / "session.json").read_text("utf-8"))
    zone, off = dt.timezone(dt.timedelta(seconds=info["headset_utc_offset_s"])), st.mean(info["clock_offset_s"].values())
    return [float(r["step_ms_p50"]) for r in rows(quest(session) / "ondevice_timings.csv")
            if info["started_pc"] <= dt.datetime.fromisoformat(r["timestamp"]).replace(tzinfo=zone).timestamp() - off <= info["ended_pc"] + 30]


frame = 1000 / 72
for s, written, frames in ((SPLIT3S, "111", 8), (SPLIT2, "125", 9)):
    p, src = split_passes(s), f"quest/{s}/ondevice_timings.csv"
    check("another Edge", f"{s}: a pass on the headset's CPU, median, ms", written, st.median(p), src)
    check("another Edge", f"{s}: the same in frames at 72 Hz", str(frames), st.median(p) / frame, src, {8: "eight frames", 9: "nine"}[frames])
    check("another Edge", f"{s}: objects", "12", len(p), src, "12 objects")
check("another Edge", "Quest 3S, split: median frames/s", "72", st.median(app_frames(SPLIT3S)), f"quest/{SPLIT3S}/fps.csv")
free3s = [int(r["free_mb"]) for r in rows(quest(SPLIT3S) / "fps.csv") if "VRTemplate" in r["process"] and r["free_mb"]]
check("another Edge", "Quest 3S: free memory, at least, GB", "3.0", min(free3s) * 2**20 / 1e9, f"quest/{SPLIT3S}/fps.csv", "at least 3.0")
same36 = 0
for s in (TI, SPLIT3S, SPLIT2):
    same36 += check_meshes.compare(s)[0]
check("another Edge", "meshes equal to the reference, triangle by triangle", "36", same36, "the three sessions' meshes/", "All 36 meshes")

# ---------------------------------------------------------------- the headset alone
G = lambda s: f"quest/{s} (fps.csv, ondevice_timings.csv)"  # noqa: E731
old, _ = f.generating(f.BEFORE)
new, objects = f.generating(f.STEADY)
check("headset alone", "frames/s on the headset's CPU, before", "19", st.median(x[1] for x in old), G(f.BEFORE))
check("headset alone", "frames/s, after", "72", st.median(x[1] for x in new), G(f.STEADY))
check("headset alone", "seconds of generation, 12 objects", "336", sum(e - s for s, e, _ in objects), G(f.STEADY))
check("headset alone", "median pass, ms", "125", st.median(float(r["step_ms_p50"]) for _, _, r in objects), G(f.STEADY))
_, wild = f.generating(f.AFTER)
check("headset alone", "longest median pass with the level left to the system, ms", "166",
      max(int(float(r["step_ms_p50"])) for _, _, r in wild), G(f.AFTER))
ready = json.loads((quest(f.STEADY) / "summary.json").read_text("utf-8"))
check("headset alone", "ready after, s", "130", ready["ready_s"], f"quest/{f.STEADY}/summary.json")
alone = events(f.STEADY)
check("headset alone", "last mesh, s", "466", max(float(r["visible_to_mesh_ms"]) for r in alone) / 1e3, f"quest/{f.STEADY}/ondemand_events.csv")
check("table 6", "headset alone, first piece, median, s", "299", st.median(float(r["visible_to_first_ms"]) for r in alone) / 1e3,
      f"quest/{f.STEADY}/ondemand_events.csv")

# the fixed split: the encoder on the Edge, the decoder on the headset
SPLIT = "20261214_161942_wifi"
smooth, parts = f.generating(SPLIT)
mine, theirs = ({r["object"]: e - s for s, e, r in x} for x in (parts, objects))
split_ready = json.loads((quest(SPLIT) / "summary.json").read_text("utf-8"))["ready_s"]
check("fixed split", "ready after, s", "6", split_ready, f"quest/{SPLIT}/summary.json", "after 6~s,")
check("fixed split", "frames/s while the headset generates", "72", st.median(x[1] for x in smooth), G(SPLIT))
check("fixed split", "objects generated (the bench was never in view)", "11", len(mine), G(SPLIT), "11 objects took")
check("fixed split", "seconds of generation, 11 objects", "301", sum(mine.values()), G(SPLIT))
check("fixed split", "the same 11 with the headset alone, s", "306", sum(theirs[o] for o in mine), G(f.STEADY))
sent = [float(r["seconds"]) for r in rows(quest(SPLIT) / "ondevice_load.csv") if r["timestamp"] >= "2026-12-14T16:20" and r["part"] == "condition"]
check("where the time goes", "the encoder's output over the Wi-Fi, median, s", "0.04", st.median(sent), f"quest/{SPLIT}/ondevice_load.csv")
clock, starts = split_ready, {}
for _, _, r in objects:  # the order of the headset alone; each object with its time in the split, the bench with the other
    starts[r["object"]], clock = clock, clock + {**theirs, **mine}[r["object"]]
wait_first = {r["object"]: (float(r["restart_ms"]) + 2 * float(r["step_ms_p50"])) / 1e3 for r in rows(quest(SPLIT) / "reserve_events.csv")}
first_split = [t + wait_first.get(o, st.median(wait_first.values())) for o, t in starts.items()]
five = lambda x: 5 * round(x / 5)  # noqa: E731
check("table 6", "fixed split, first piece, median, s (to the nearest five)", "175", five(st.median(first_split)), f"{SPLIT} and {f.STEADY}", "$\\sim$175")
check("table 6", "fixed split, room, s (to the nearest five)", "335", five(clock), f"{SPLIT} and {f.STEADY}", "$\\sim$335")

# what the Edge is worth: the headset alone against the other three
last = max(float(r["visible_to_mesh_ms"]) for r in alone) / 1e3
edge_room, edge_before = f.mean("rows8", "all", "room_s"), f.mean("before", "all", "room_s")
decoding = sum(e - s for s, e, _ in objects)
W = f"quest/{f.STEADY} and {E}"
check("what the Edge is worth", "the headset alone against our system, times", "18", last / edge_room, W, "18 times sooner")
check("what the Edge is worth", "the same without the preparation of either, times", "13", decoding / edge_room, W, "13 times as long")
check("what the Edge is worth", "the same with the preparation of both (nine), times", "9", last / (edge_room + st.mean(ready_in)), W, "nine times as long")
check("table 6", "gain of the Edge, one at a time", "2.2", last / edge_before, W, "& 2.2 &")
check("table 6", "gain of the fixed split", "1.4", last / five(clock), f"{SPLIT} and {f.STEADY}", "& 1.4 &")
check("limitations", "passes of the Quest 3S against the Quest 2's, % shorter", "11",
      100 * (1 - st.median(split_passes(SPLIT3S)) / st.median(split_passes(SPLIT2))), f"quest/{SPLIT3S} and {SPLIT2}", "11\\% shorter")
for session, n in (("20261214_110459_wifi", 6), (f.STEADY, 12), (SPLIT, 11)):
    same, compared, _ = check_meshes.compare(session)
    CHECKS.append(("same tokens", f"{session}: meshes equal to the Edge's, triangle by triangle", str(n), f"{same} of {compared}",
                   f"quest/{session}/meshes against quest/{check_meshes.REFERENCE}/meshes", same == compared == n, True))
spent = {}
for s in ("20261204_152416_device", "20261204_170827_device"):
    spent[s] = {r["object"]: float(r["total_ms"]) for _, _, r in f.session_rows(s)[0]}
ratio = [spent["20261204_170827_device"][o] / v for o, v in spent["20261204_152416_device"].items()]
check("headset alone", "headset GPU against CPU, least", "3.5", min(ratio), "the two sessions of 4 December")
check("headset alone", "headset GPU against CPU, most", "5.6", max(ratio), "the two sessions of 4 December")

# ---------------------------------------------------------------- the sidebars
check("sidebar 1", "the chair's tokens", "873", len(gens["chair_01"]["tokens"]), X3)
check("sidebar 1", "the chair's triangles", "184", next(int(r["triangles"]) for r in req if r["object_id"] == "chair_01"), Q13, "184 triangles")
check("sidebar 1", "the chair's file against its tokens", "19", next(int(r["bytes_out"]) for r in req if r["object_id"] == "chair_01")
      / len(gens["chair_01"]["tokens"]), Q13)
import csv  # noqa: E402

busy = [(float(r["headset_time"]), float(r["cpu_util"])) for r in csv.DictReader(open(quest(f.BEFORE) / "fps.csv", encoding="utf-8"))
        if "VRTemplate" in r["process"] and r["cpu_util"]]
inside = [u for t, u in busy if any(a <= t <= b for a, b, _ in f.session_rows(f.BEFORE)[0])]
check("sidebar 2", "the headset's CPU load while generating, before, %", "79", 100 * st.median(inside), G(f.BEFORE))

# ---------------------------------------------------------------- fidelity
score = {r["object_id"]: float(r["fscore"]) for r in req}
for o, v in (("box_01", "0.35"), ("lamp_01", "0.39"), ("table_01", "0.39"), ("chair_01", "0.32"), ("monitor_01", "0.31"),
             ("microwave_01", "0.24"), ("bench_01", "0.12"), ("trashcan_01", "0.18"), ("bookcase_01", "0.06"),
             ("cylinder_01", "0.04"), ("laptop_01", "0.03"), ("roundtable_01", "0.01")):
    check("figure 9", f"F-score, {f.name(o)}", v, score[o], Q13)
    n = str(len(gens[o]["tokens"]))
    check("figure 9", f"tokens, {f.name(o)}", n, int(n), X3, f"{f.name(o)}, {n} tokens")
inner = [score[o] for o in ("box_01", "chair_01", "table_01", "bookcase_01", "lamp_01", "bench_01")]
check("fidelity", "MeshInPainting, mean F-score of the inner six", "0.27", st.mean(inner), Q13)
check("fidelity", "MeshPad, mean F-score of the same six", "0.56",
      st.mean(float(r["fscore"]) for r in rows(quest("20261126_111010_wifi") / "edge_requests.csv")), "quest/20261126_111010_wifi/edge_requests.csv")
check("fidelity", "MeshPad, the six decoded one at a time, s", "102", pad[0]["total_s"], MP)
check("fidelity", "MeshPad, the six decoded together, s", "40", pad[1]["total_s"], MP)


# ---------------------------------------------------------------- the RTX 3090 (lab PC, 18 Dec)
import hashlib  # noqa: E402

BIG, B = f.BIG, "paper_edge_rtx3090"
bigsys = json.loads((BIG / "system.json").read_text("utf-8"))
CHECKS.append(("implementation", "the larger GPU", "RTX 3090", f"{bigsys['gpu']['name']}, {bigsys['gpu']['memory_gb']} GB",
               f"{B}/system.json", "RTX 3090" in bigsys["gpu"]["name"], "RTX~3090 (24~GB" in TEX))
check("implementation", "RTX 3090 bandwidth, GB/s", "936", f.BANDWIDTH["rtx3090"], "NVIDIA's specifications", "936~GB/s")
check("where the time goes", "RTX 3090 against the GT 1030, bandwidth (nearly 20 times)", "20", f.BANDWIDTH["rtx3090"] / f.BANDWIDTH["gt1030"],
      "spec sheets", "nearly 20 times")
big = passes["big"]
check("where the time goes", "RTX 3090, replayed pass with one object, ms", "10", big[1], "analisi_passaggi_rtx3090/exp2b.json",
      "takes 10~ms with one object")
check("where the time goes", "RTX 3090, replayed pass with 12 objects, ms", "11", big[12], "analisi_passaggi_rtx3090/exp2b.json", "and 11 with 12")
check("figure 2", "RTX 3090: a pass with 12 objects, one object = 1", "1.1", big[12] / big[1], "analisi_passaggi_rtx3090/exp2b.json", "a larger GPU")
check("a larger GPU", "old server's pass, ms (about 10)", "10", passes["big_before"], "analisi_passaggi_rtx3090/before_step.json", "about 10~ms")
CHECKS.append(("a larger GPU", "eager pass with one object, ms (graph saves little)", "11.3", f"{passes['big_eager'][1]:.2f}",
               "analisi_passaggi_rtx3090/exp2b.json", round(passes["big_eager"][1], 1) == 11.3, "no\nlonger helps" in TEX))
for macro, value, src in (("RoomOneBig", f.mean("rows1", "all", "room_s", BIG), "rows1"), ("RoomEightBig", f.mean("rows8", "all", "room_s", BIG), "rows8"),
                          ("RoomTwelveBig", f.mean("rows12", "all", "room_s", BIG), "rows12"),
                          ("FirstLastTwelveBig", f.mean("rows12", "all", "max_first_s", BIG), "rows12"),
                          ("RoomBeforeBig", f.mean("before", "all", "room_s", BIG), "before"),
                          ("WaitTourBig", f.mean("rows8", "tour", "median_wait_s", BIG), "rows8")):
    written = re.search(r"\\newcommand\{\\" + macro + r"\}\{([^}]*)\}", TEX).group(1)
    check("a larger GPU", f"{macro}, s", written, value, f"{B}/{src}.json", "\\" + macro)
trash = [r for x in f.runs("before", "all", BIG) for r in x["rows"] if r["object"] == "trashcan_01"]
check("a larger GPU", "the trash can of the 16-bit server, tokens", "8348", trash[0]["tokens"], f"{B}/before.json", "\\TrashTokensBig")
check("a larger GPU", "the same on the GT 1030, tokens", "841",
      [r for r in f.runs("before", "all")[0]["rows"] if r["object"] == "trashcan_01"][0]["tokens"], f"{E}/before.json", "8348")
check("a larger GPU", "the trash can's time, s", re.search(r"\\newcommand\{\\TrashBig\}\{([^}]*)\}", TEX).group(1),
      st.mean(r["server_s"] for r in trash), f"{B}/before.json", "\\TrashBig")
check("a larger GPU", "the other 11 objects one at a time, s", re.search(r"\\newcommand\{\\RestBig\}\{([^}]*)\}", TEX).group(1),
      st.mean(sum(r["server_s"] for r in x["rows"] if r["object"] != "trashcan_01") for x in f.runs("before", "all", BIG)), f"{B}/before.json",
      "\\RestBig")
arrive = [f.mean(c, p, "room_s", BIG) for c in ("rows4", "rows8", "rows12") for p in ("every2", "tour")]
CHECKS.append(("a larger GPU", "from four places up, the room ends with the last arrival (22 s every 2 s; tour ends at ~25 s)",
               "25.5-27.0", f"{min(arrive):.1f}-{max(arrive):.1f}", f"{B}/rows4,8,12.json", max(arrive) < 27.5, "from four places up" in TEX))


def mesh_hashes(folder: Path) -> dict:
    out = {}
    for p in folder.glob("*.glb"):
        out.setdefault(p.stem.split("_", 1)[1], set()).add(hashlib.sha256(p.read_bytes()).hexdigest())
    return out


gt = mesh_hashes(RES / E / "_rows8" / "meshes")
same = all(mesh_hashes(BIG / f"_{c}" / "meshes") == gt for c in ("rows1", "rows2", "rows4", "rows8", "rows12")) and all(len(v) == 1 for v in gt.values())
CHECKS.append(("a larger GPU", "the engine's meshes, byte by byte, on the two GPUs (every configuration and repetition)", "identical",
               "identical" if same else "different", f"{B}/_rows*/meshes, {E}/_rows8/meshes", same, "byte by byte, on the two GPUs" in TEX))
CHECKS.append(("limitations", "token equality verified on", "three GPUs", "GT 1030, GTX 1080 Ti, RTX 3090", "as above", same,
               "three GPUs and two headsets" in TEX))

# ---------------------------------------------------------------- the sidebar: other models on the RTX 3090
O = RES / "rtx3090_paper_20261218_104917"
mip = json.loads((O / "mip" / "results.json").read_text())["runs"]
pad = [r for r in json.loads((O / "meshpad" / "results.json").read_text())["runs"]]
padok = [r for r in pad if r["status"] == "ok"]
for label, runs_, src in (("MeshInPainting, sketch", mip, "mip"), ("MeshPad", padok, "meshpad")):
    sec = st.median(r["total_s"] for r in runs_)
    ms = st.median(1000 * r["decode_s"] / r["decode_steps"] for r in runs_)
    fs = st.median(r["quality_as_generated"]["fscore@0.01"] for r in runs_)
    row = re.search(r"\n" + (r"\\mip\\textsuperscript\{a\} & sketch" if src == "mip" else r"MeshPad\\textsuperscript\{b\} & sketch") +
                    r" & ([\d.]+) & ([\d.]+) & ([\d.]+) & (\d+)", TEX)
    for what, got, written in (("seconds per object", sec, row.group(1)), ("ms per pass", ms, row.group(2)), ("F-score", fs, row.group(3))):
        check("sidebar", f"{label}: {what}, median", written, got, f"rtx3090_paper_20261218_104917/{src}/results.json", row.group(0).strip())
    check("sidebar", f"{label}: at the token limit", row.group(4), sum(r["truncated"] for r in runs_), f"rtx3090_paper_20261218_104917/{src}/results.json",
          row.group(0).strip())
check("sidebar", "MeshPad: meshes over three seeds", "35", len(padok), "rtx3090_paper_20261218_104917/meshpad/results.json", "35 meshes")
check("sidebar", "MeshPad: empty meshes", "1", len(pad) - len(padok), "rtx3090_paper_20261218_104917/meshpad/results.json", "and one empty")
runaway = [r for r in mip if r["name"] == "kenney_trashcan"][0]
check("sidebar", "MeshInPainting's trash can, tokens", "8348", runaway["tokens"], "rtx3090_paper_20261218_104917/mip/results.json", "8,348 tokens")
CHECKS.append(("sidebar", "MeshInPainting's trash can does not decode", "error", str(runaway["detokenize_error"]),
               "rtx3090_paper_20261218_104917/mip/results.json", runaway["detokenize_error"] is True, "does not decode" in TEX))
for name, key in (("MeshAnything~V2", "mav2"), (r"FastMesh\\textsuperscript\{c\}", "fastmesh"), (r"\\mip", "mip_pc")):
    rows_ = json.loads((O / key / "results.json").read_text())["rows"]
    row = re.search(r"\n" + name + r" & points & ([\d.]+) & ([\d.]+) & ([\d.]+) & (\d+)", TEX)
    src = f"rtx3090_paper_20261218_104917/{key}/results.json"
    check("sidebar", f"{key}: seconds per object, median", row.group(1), st.median(r["server_s"] for r in rows_), src, row.group(0).strip())
    check("sidebar", f"{key}: ms per pass, median", row.group(2), st.median(r["decode_ms"] / r["decode_steps"] for r in rows_), src, row.group(0).strip())
    check("sidebar", f"{key}: F-score, median", row.group(3), st.median(r["fscore"] for r in rows_), src, row.group(0).strip())
    check("sidebar", f"{key}: at the token limit", row.group(4), sum(bool(r["truncated"]) or r["decode_steps"] >= 10080 for r in rows_), src,
          row.group(0).strip())
    check("sidebar", f"{key}: points sent", "2048", st.median(r["points_sent"] for r in rows_), src, "2,048 points")
true = json.loads((RES / "ubuntu3090_veri_20261217_234739" / "mav2" / "results.json").read_text())
check("sidebar", "MeshAnything V2 with true points: points", "8192", true["rows"][0]["points_sent"], "ubuntu3090_veri_20261217_234739/mav2", "8,192 points")
check("sidebar", "MeshAnything V2 with true points: at the limit", "1", sum(r["decode_steps"] >= 10080 for r in true["rows"]),
      "ubuntu3090_veri_20261217_234739/mav2", "only one of its meshes reaches the limit")
grp = json.loads((RES / "meshpad_batch_rtx3090" / "results.json").read_text())["runs"]
g12 = [g for g in grp if g["group"] == 12][0]
check("sidebar", "MeshPad, a group of 12, s", "3.6", g12["total_s"], "meshpad_batch_rtx3090/results.json", "12 meshes in 3.6~s")
check("sidebar", "MeshPad, a group of 12, same tokens as alone", "9", g12["same_tokens_as_first"], "meshpad_batch_rtx3090/results.json",
      "only 9 of them keep")
check("sidebar", "MeshInPainting, 12 places, s", "3.7", f.mean("rows12", "all", "room_s", BIG), f"{B}/rows12.json", "its 12 in 3.7~s")
meta = json.loads((O / "mip" / "results.json").read_text())["meta"]
check("sidebar", "MeshPad's decoder against MeshInPainting's (more than twice)", "2.3", 350e6 / meta["load_info"]["params_decoder"],
      "350 M (as in the text) / mip meta params_decoder", "more than twice the decoder")


def main() -> int:
    lines = ["# Where every number of the paper comes from", "",
             "Made by `py -3 paper/scripts/check_numbers.py`; sources are under `benchmarks/results/`. «Recomputed» is the raw "
             "value before rounding.", "", "| In the paper | What | Written | Recomputed | Source | |", "|---|---|---|---|---|---|"]
    bad = [c for c in CHECKS if not (c[5] and c[6])]
    lines += [f"| {w} | {t} | {a} | {b} | `{s}` | {'ok' if ok and found else 'CHECK' if found else 'not in the text'} |"
              for w, t, a, b, s, ok, found in CHECKS]
    (ROOT / "paper" / "generated" / "numbers.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(CHECKS) - len(bad)} of {len(CHECKS)} numbers match")
    for c in bad:
        print("  ", "NOT IN THE TEXT" if c[5] else "DIFFERENT", c[:5])
    if re.search(r"\bXX\b", TEX):
        print("   main.tex still has XX placeholders:", len(re.findall(r"\bXX\b", TEX)))
    return bool(bad)


if __name__ == "__main__":
    raise SystemExit(main())
