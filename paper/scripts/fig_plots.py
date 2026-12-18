r"""The paper's charts, as vector PDFs, from the raw measurements (nothing is typed in here).

    py -3 paper\scripts\fig_plots.py           # matplotlib is not in the project's .venv

fig_pass.pdf      what a decoder pass costs as it carries more objects (GT 1030, i5-9400; exp2b, exp5)
fig_timeline.pdf  the 12 objects asked for at once: one at a time against the pass engine (paper_edge_20261214)
fig_fidelity.pdf  how the fidelity of a mesh grows with its tokens, the 12 objects (exp3)
fig_frames.pdf    the headset's frame rate while its own CPU generates, 4 and 14 December, and the CPU level's effect"""
from __future__ import annotations

import csv
import datetime as dt
import json
import statistics as st
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "benchmarks" / "results"
FIG = ROOT / "paper" / "figures"
BLUE, ORANGE, PURPLE = "#006BA3", "#D97706", "#7A4E9E"  # validated: CVD and contrast on white
GREY, INK, SOFT, GRID = "#9AA0A6", "#222222", "#555555", "#E3E5E8"
COLUMN, PAGE = 3.02, 6.28  # inches: a column and the text width of cgamag.cls

plt.rcParams.update({
    "font.family": "Arial", "font.size": 7.2, "axes.labelsize": 7.2, "axes.titlesize": 7.6, "xtick.labelsize": 6.8,
    "ytick.labelsize": 6.8, "legend.fontsize": 6.8, "pdf.fonttype": 42, "axes.edgecolor": "#B8BCC2", "axes.linewidth": 0.6,
    "axes.labelcolor": INK, "text.color": INK, "xtick.color": SOFT, "ytick.color": SOFT, "xtick.major.width": 0.6,
    "ytick.major.width": 0.6, "xtick.major.size": 2.5, "ytick.major.size": 2.5, "axes.spines.top": False,
    "axes.spines.right": False, "savefig.bbox": "tight", "savefig.pad_inches": 0.01,
})
NAMES = {"box": "box", "cylinder": "cylinder", "lamp": "lamp", "table": "table", "roundtable": "round table",
         "microwave": "microwave", "bench": "bench", "bookcase": "bookcase", "chair": "chair", "monitor": "monitor",
         "laptop": "laptop", "trashcan": "trash can"}


def name(object_id: str) -> str:
    return NAMES[object_id.rsplit("_", 1)[0]]


def rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------- what a pass costs
WEIGHTS_GB = 653.6 * 2**20 / 1e9  # decoder + speculator in fp32, as the app and the engine load them (ondevice_load.csv)
BANDWIDTH = {"gt1030": 48.0, "i5": 21.3, "quest2": 34.1,  # GB/s, peak of the memory: benchmarks/device_profiles.yaml
             "rtx3090": 936.0}  # 24 GB GDDR6X at 19.5 Gbps on a 384-bit bus: NVIDIA's RTX 3090 specifications


def device_steps(session: str) -> float:
    """Median over the objects of the median pass (ms) of one headset session (MeshInPainting)."""
    d = RES / "quest" / session
    s = json.loads((d / "session.json").read_text("utf-8"))
    start = dt.datetime.fromtimestamp(s["started_pc"], dt.timezone(dt.timedelta(seconds=s["headset_utc_offset_s"])))
    r = [x for x in rows(d / "ondevice_timings.csv") if x["timestamp"] >= start.strftime("%Y-%m-%dT%H:%M:%S")
         and x["model"] == "meshinpainting"]
    return st.median(float(x["step_ms_p50"]) for x in r)


def passes() -> dict:
    d = RES / "analisi_passaggi_20261211"
    gpu = {r["batch"]: r["wall_ms"] for r in json.loads((d / "exp2b.json").read_text())}
    cpu = {r["batch"]: r["pass_ms"] for r in json.loads((d / "exp5.json").read_text())}
    before = st.median(float(r["decode_ms"]) / float(r["decode_steps"])
                       for r in rows(RES / "edge_stadi_20261210" / "edge_requests_meshinpainting.csv"))
    big = json.loads((RES / "analisi_passaggi_rtx3090" / "exp2b.json").read_text())
    return {"gpu": gpu, "cpu": cpu, "before": before, "quest_cpu": device_steps("20261204_152416_device"),
            "quest_gpu": device_steps("20261204_170827_device"),
            "big": {r["batch"]: r["wall_ms"] for r in big if r["label"].startswith("graph")},
            "big_eager": {r["batch"]: r["wall_ms"] for r in big if r["label"].startswith("eager")},
            "big_before": json.loads((RES / "analisi_passaggi_rtx3090" / "before_step.json").read_text())["median_ms_per_step"]}


def fig_pass() -> None:
    m = passes()
    fig, (a, b) = plt.subplots(2, 1, figsize=(COLUMN, 3.35), gridspec_kw={"hspace": 0.5, "height_ratios": [1.2, 1.15]})
    for data, colour, label, at, dx, dy, ha in ((m["gpu"], BLUE, "GT 1030", 8, 4, 5, "right"),
                                                (m["cpu"], ORANGE, "desktop CPU", 8, 6, 1, "left"),
                                                (m["big"], PURPLE, "RTX 3090", 12, 4, -11, "right")):
        n = sorted(data)
        a.plot(n, [data[k] / data[1] for k in n], color=colour, lw=1.6, marker="o", ms=4.6, mec="white", mew=0.9)
        a.annotate(f"{label}: {data[at] / data[1]:.1f}", (at, data[at] / data[1]), xytext=(dx, dy), textcoords="offset points",
                   ha=ha, fontsize=7)
    a.plot([1, 5], [1, 5], color=SOFT, lw=0.9, dashes=(5, 3))
    a.text(4.05, 4.5, "a pass for each object", color=SOFT, fontsize=6.8, va="center", ha="right")
    a.set(xlabel="objects carried by one pass", ylabel="duration of the pass\n(one object = 1)", xlim=(0.6, 12.4),
          ylim=(0, 5), xticks=[1, 2, 4, 6, 8, 12], yticks=range(6))
    a.grid(axis="y", color=GRID, lw=0.6)
    a.set_axisbelow(True)
    a.set_title("(a)", loc="left", fontsize=7.4, fontweight="bold", pad=3)

    lines = [("Quest 2 GPU", m["quest_gpu"], WEIGHTS_GB / BANDWIDTH["quest2"]),
             ("Quest 2 CPU", m["quest_cpu"], WEIGHTS_GB / BANDWIDTH["quest2"]),
             ("desktop CPU", m["cpu"][1], WEIGHTS_GB / BANDWIDTH["i5"]),
             ("GT 1030, before", m["before"], WEIGHTS_GB / 2 / BANDWIDTH["gt1030"]),
             ("GT 1030, replayed", m["gpu"][1], WEIGHTS_GB / BANDWIDTH["gt1030"]),
             ("RTX 3090, before", m["big_before"], WEIGHTS_GB / 2 / BANDWIDTH["rtx3090"]),
             ("RTX 3090, replayed", m["big"][1], WEIGHTS_GB / BANDWIDTH["rtx3090"])]
    for y, (label, ms, floor) in enumerate(reversed(lines)):
        floor *= 1000
        b.plot([floor, ms], [y, y], color="#C9CED4", lw=2.2, solid_capstyle="butt", zorder=1)
        b.plot(floor, y, marker="|", ms=8, mew=1.6, color=SOFT, zorder=2)
        b.plot(ms, y, marker="o", ms=5, color=BLUE, mec="white", mew=0.9, zorder=3)
        b.text(ms * 1.16, y, f"{ms:.0f} ms", va="center", fontsize=6.8)
    b.set(xscale="log", xlim=(0.3, 1900), ylim=(-0.6, len(lines) - 0.4), xticks=[1, 10, 100, 1000],
          xlabel="one pass with one object (ms, log scale)")
    b.set_xticklabels(["1", "10", "100", "1000"])
    b.set_yticks(range(len(lines)), [x[0] for x in reversed(lines)])
    b.tick_params(axis="y", length=0, labelcolor=INK)
    b.spines["left"].set_visible(False)
    b.grid(axis="x", color=GRID, lw=0.6)
    b.set_axisbelow(True)
    b.minorticks_off()
    b.set_title("(b)", loc="left", fontsize=7.4, fontweight="bold", pad=3, x=-0.02)
    fig.savefig(FIG / "fig_pass.pdf")
    plt.close(fig)


# ---------------------------------------------------------------- the mesh while it grows
def partial() -> dict[str, list[float]]:
    """Object -> F-score of its mesh after 10%, 20%, ... 100% of its tokens, as a share of the final one."""
    data = json.loads((RES / "analisi_passaggi_20261211" / "exp3" / "progressive.json").read_text())
    return {o["object"]: [c["f"] / o["curve"][-1]["f"] for c in o["curve"]] for o in data}


def fig_fidelity() -> None:
    lines, x = partial(), range(10, 101, 10)
    fig, ax = plt.subplots(figsize=(COLUMN, 1.55))
    ax.plot([0, 100], [0, 100], color=SOFT, lw=0.9, dashes=(5, 3), zorder=1)
    for y in lines.values():
        ax.plot(x, [100 * v for v in y], color="#B9BEC4", lw=0.8, zorder=2)
    middle = [100 * st.median(y[i] for y in lines.values()) for i in range(10)]
    ax.plot(x, middle, color=BLUE, lw=1.9, marker="o", ms=3.8, mec="white", mew=0.7, zorder=3)
    thin = {"arrowstyle": "-", "color": SOFT, "lw": 0.6, "shrinkA": 1, "shrinkB": 2}
    ax.annotate("median of the 12 objects", (60, middle[5]), (56, 129), fontsize=6.8, color=INK, ha="left", va="center", arrowprops=thin)
    ax.annotate("in proportion to the tokens", (45, 45), (53, 20), fontsize=6.8, color=SOFT, ha="left", va="center", arrowprops=thin)
    ax.text(32, 145, "round table", fontsize=6.8, color=SOFT, ha="left", va="center")
    ax.set(xlabel="tokens written (% of the sequence)", ylabel="F-score\n(% of the final one)", xlim=(8, 101), ylim=(0, 152),
           xticks=range(20, 101, 20), yticks=[0, 50, 100, 150])
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    fig.savefig(FIG / "fig_fidelity.pdf")
    plt.close(fig)


# ---------------------------------------------------------------- frames while the headset generates
def session_rows(folder: str):
    """Its objects (start, end on the headset's clock, the CSV row) and the app's frame-rate samples."""
    d = RES / "quest" / folder
    s = json.loads((d / "session.json").read_text("utf-8"))
    zone = dt.timezone(dt.timedelta(seconds=s["headset_utc_offset_s"]))
    offset = st.mean(s["clock_offset_s"].values())
    objects = []
    for r in rows(d / "ondevice_timings.csv"):
        end = dt.datetime.fromisoformat(r["timestamp"]).replace(tzinfo=zone).timestamp()
        if s["started_pc"] - 5 <= end - offset <= s["ended_pc"] + 30 and r["model"] == "meshinpainting":
            objects.append((end - float(r["total_ms"]) / 1000, end, r))
    frames = [(float(r["headset_time"]), int(r["fps"]), int(r["cpu_level"])) for r in rows(d / "fps.csv")
              if "VRTemplate" in r["process"] and r["fps"]]
    return objects, frames


# the headset alone: the main thread waiting for every pass; never waiting; and also asking the system for a high CPU level
BEFORE, AFTER, STEADY = "20261204_152416_device", "20261214_115623_device", "20261214_124446_device"


def generating(folder: str):
    """(seconds of generation so far, fps, level, object row) for every sample taken while a mesh was being generated."""
    objects, frames = session_rows(folder)
    out, done = [], 0.0
    for start, end, r in objects:
        out += [(done + t - start, fps, level, r) for t, fps, level in frames if start <= t <= end]
        done += end - start
    return out, objects


def fig_frames() -> None:
    fig, (a, b) = plt.subplots(1, 2, figsize=(PAGE, 1.75), gridspec_kw={"width_ratios": [2.3, 1], "wspace": 0.27})
    for folder, colour in ((BEFORE, GREY), (STEADY, BLUE)):
        g, _ = generating(folder)
        a.plot([x[0] for x in g], [x[1] for x in g], color=colour, lw=1.1)
    a.text(133, 19, "before: the main thread waits for every pass", fontsize=7, va="center")
    a.text(168, 48, "after: it never waits", fontsize=7, va="center", ha="center")
    a.axhline(72, color=SOFT, lw=0.8, dashes=(5, 3), zorder=0)
    a.text(337, 76, "72-Hz display", fontsize=6.6, color=SOFT, ha="right")
    a.set(xlabel="seconds spent generating on the headset", ylabel="frames per second", xlim=(0, 338), ylim=(0, 83),
          yticks=[0, 18, 36, 54, 72])
    a.grid(axis="y", color=GRID, lw=0.6)
    a.set_axisbelow(True)
    a.set_title("(a)", loc="left", fontsize=7.4, fontweight="bold", pad=3)
    for folder, colour, marker in ((BEFORE, GREY, "o"), (AFTER, ORANGE, "o"), (STEADY, BLUE, "o")):
        g, objects = generating(folder)
        x = [st.mean(s[2] for s in g if s[3] is r) for _, _, r in objects]
        y = [float(r["step_ms_p50"]) for _, _, r in objects]
        b.scatter(x, y, s=20, color=colour, marker=marker, edgecolor="white", linewidth=0.8, zorder=3)
    b.text(4.9, 104, "before", fontsize=7, ha="right", va="center")
    b.text(3.12, 161, "after, level left\nto the system", fontsize=7, ha="left", va="center")
    b.text(5.16, 129, "after,\nhigh level\nrequested", fontsize=7, ha="left", va="center")
    b.set(xlabel="mean CPU level during an object", ylabel="median pass (ms)", xlim=(1.8, 6.15), ylim=(90, 175),
          xticks=[2, 3, 4, 5])
    b.grid(axis="y", color=GRID, lw=0.6)
    b.set_axisbelow(True)
    b.set_title("(b)", loc="left", fontsize=7.4, fontweight="bold", pad=3)
    fig.savefig(FIG / "fig_frames.pdf")
    plt.close(fig)


# ---------------------------------------------------------------- the room on the Edge
EDGE = RES / "paper_edge_20261214"  # the GT 1030
BIG = RES / "paper_edge_rtx3090"     # the RTX 3090 (lab PC, 18 Dec), same script with --out
ORDER = ["before", "rows1", "rows2", "rows4", "rows8"]
ORDER_BIG = ORDER + ["rows12"]


def runs(config: str, pattern: str, edge: Path = EDGE) -> list[dict]:
    """Every run measured for a server and an arrival pattern (edge_runs.py)."""
    return [r for r in json.loads((edge / f"{config}.json").read_text("utf-8"))["runs"] if r["pattern"] == pattern]


def mean(config: str, pattern: str, key: str, edge: Path = EDGE) -> float:
    return st.mean(r[key] for r in runs(config, pattern, edge))


def middle(config: str, pattern: str) -> dict:
    """The repetition whose room time is the median one."""
    r = sorted(runs(config, pattern), key=lambda x: x["room_s"])
    return r[len(r) // 2]


def fig_timeline() -> None:
    old, new = ({r["object"]: r for r in middle(c, "all")["rows"]} for c in ("before", "rows8"))
    order = sorted(old, key=lambda o: old[o]["wait_s"], reverse=True)
    fig, (a, b) = plt.subplots(1, 2, figsize=(PAGE, 2.12), sharey=True, gridspec_kw={"width_ratios": [1.75, 1], "wspace": 0.06})
    for y, o in enumerate(order):
        begin, end = old[o]["wait_s"] - old[o]["server_s"], old[o]["wait_s"]  # one at a time: the server's time is its turn
        a.plot([0, begin], [y + 0.17] * 2, color="#CFD3D8", lw=0.8)
        a.barh(y + 0.17, end - begin, left=begin, height=0.34, color=GREY)
        place = new[o]["first_s"]
        for ax in (a, b):
            ax.barh(y - 0.2 if ax is a else y, new[o]["wait_s"] - place, left=place, height=0.34 if ax is a else 0.5, color=BLUE)
        b.plot([0, place], [y, y], color=BLUE, lw=0.8)
        b.plot(place, y, "o", ms=3.6, color=BLUE, mec="white", mew=0.7, zorder=4)
        b.text(new[o]["wait_s"] + 0.35, y, f"{new[o]['wait_s']:.1f}", va="center", fontsize=6.4)
        a.text(end + 2, y + 0.17, f"{end:.0f}", va="center", fontsize=6.4)
    a.set_yticks(range(len(order)), [name(o) for o in order])
    a.tick_params(axis="y", length=0, labelcolor=INK)
    a.set(xlim=(0, 222), xlabel="seconds since the 12 objects were requested")
    b.set(xlim=(-0.4, 28), xlabel="the pass engine, enlarged (s)")
    for ax in (a, b):
        ax.spines["left"].set_visible(False)
        ax.grid(axis="x", color=GRID, lw=0.6)
        ax.set_axisbelow(True)
        ax.tick_params(axis="y", length=0)
    fig.savefig(FIG / "fig_timeline.pdf")
    plt.close(fig)


def short(x: float) -> str:
    """A time in seconds with the digits it deserves."""
    return f"{x:.2f}" if x < 1 else f"{x:.1f}" if x < 10 else f"{x:.0f}"


def table_edge() -> None:
    """generated/table_edge.tex: means over the repetitions of the times that the app's user feels, one block per GPU."""
    names = {"before": "One at a time, as before", "rows1": "Pass engine, 1 place", "rows2": "\\quad 2 places", "rows4": "\\quad 4 places",
             "rows8": "\\quad 8 places", "rows12": "\\quad 12 places"}
    out = ["\\begin{tabular*}{\\textwidth}{@{\\extracolsep{\\fill}}l" + "rrr" * 3 + "@{}}", "\\toprule",
           " & \\multicolumn{3}{c}{All at once} & \\multicolumn{3}{c}{One every 2 s} & \\multicolumn{3}{c}{Recorded tour} \\\\",
           "\\cmidrule(lr){2-4}\\cmidrule(lr){5-7}\\cmidrule(lr){8-10}",
           "Server" + " & First piece & Wait & Room" * 3 + " \\\\"]
    for edge, order, title in ((EDGE, ORDER, "GT~1030 (2~GB, 48~GB/s)"), (BIG, ORDER_BIG, "RTX~3090 (24~GB, 936~GB/s)")):
        out += ["\\midrule", f"\\multicolumn{{10}}{{@{{}}l}}{{\\emph{{{title}}}}} \\\\"]
        lines, best = {}, {}
        for c in order:
            lines[c] = []
            for p in ("all", "every2", "tour"):
                first, late, wait, last, room = (mean(c, p, k, edge) for k in ("median_first_s", "max_first_s", "median_wait_s", "max_wait_s",
                                                                                "room_s"))
                lines[c] += [("as the mesh" if c == "before" else f"{short(first)} ({short(late)})", (round(first, 2), late)),
                             (f"{wait:.1f} ({last:.0f})", (wait, last)), (f"{room:.1f}", (room,))]
            for i, (_, value) in enumerate(lines[c]):
                best[i] = min(best.get(i, (value, c)), (value, c))
        top = {i: lines[c][i][0] for i, (_, c) in best.items()}  # the best cell of each column, as printed
        for c, cells in lines.items():  # in bold the best of each column within the GPU's block, ties included
            mark = "\\textsuperscript{a}" if edge is BIG and c == "before" else ""
            out.append(" & ".join([names[c] + mark] + [f"\\textbf{{{x}}}" if x == top[i] else x for i, (x, _) in enumerate(cells)])
                       + " \\\\")
    out += ["\\bottomrule", "\\end{tabular*}"]
    (ROOT / "paper" / "generated" / "table_edge.tex").write_text("\n".join(out) + "\n", encoding="utf-8")


def text_edge() -> None:
    """generated/edge.tex: the numbers of the Edge's runs that the text quotes, as macros."""
    before, one, ours = (mean(c, "all", "room_s") for c in ("before", "rows1", "rows8"))
    servers = [r["server_s"] for x in runs("before", "all") for r in x["rows"]]
    spread = max((max(x["room_s"] for x in r) - min(x["room_s"] for x in r)) / st.mean(x["room_s"] for x in r)
                 for c in ORDER for p in ("all", "every2", "tour") for r in [runs(c, p)])
    macros = {"RoomBefore": f"{before:.0f}", "RoomOne": f"{one:.0f}", "RoomOurs": f"{ours:.1f}", "RoomTimes": f"{before / ours:.1f}",
              "GainPass": f"{before / one:.1f}", "GainFill": f"{one / ours:.1f}",
              "WaitBefore": f"{mean('before', 'all', 'median_wait_s'):.0f}", "FirstOurs": f"{mean('rows8', 'all', 'median_first_s'):.2f}",
              "FirstLast": f"{mean('rows8', 'all', 'max_first_s'):.0f}", "WaitTwo": f"{mean('rows8', 'every2', 'median_wait_s'):.1f}",
              "TourBefore": f"{mean('before', 'tour', 'median_wait_s'):.0f}", "TourOurs": f"{mean('rows8', 'tour', 'median_wait_s'):.1f}",
              "TourFour": f"{mean('rows4', 'tour', 'median_wait_s'):.1f}", "TourFirstOurs": f"{mean('rows8', 'tour', 'max_first_s'):.1f}",
              "TourFirstFour": f"{mean('rows4', 'tour', 'max_first_s'):.0f}", "RoomSpread": f"{int(100 * spread) + 1}",
              "ObjectShort": f"{min(servers):.0f}", "ObjectLong": f"{max(servers):.0f}"}
    # the RTX 3090: the old 16-bit server writes the trash can with ten times its tokens there, so its room is quoted apart
    trash = [r for x in runs("before", "all", BIG) for r in x["rows"] if r["object"] == "trashcan_01"]
    rest = [sum(r["server_s"] for r in x["rows"] if r["object"] != "trashcan_01") for x in runs("before", "all", BIG)]
    macros |= {"RoomBeforeBig": f"{mean('before', 'all', 'room_s', BIG):.0f}", "TrashBig": f"{st.mean(r['server_s'] for r in trash):.0f}",
               "TrashTokensBig": f"{trash[0]['tokens']:.0f}", "RestBig": f"{st.mean(rest):.1f}",
               "RoomOneBig": f"{mean('rows1', 'all', 'room_s', BIG):.1f}", "RoomEightBig": f"{mean('rows8', 'all', 'room_s', BIG):.1f}",
               "RoomTwelveBig": f"{mean('rows12', 'all', 'room_s', BIG):.1f}",
               "FirstLastEightBig": f"{mean('rows8', 'all', 'max_first_s', BIG):.1f}",
               "FirstLastTwelveBig": f"{mean('rows12', 'all', 'max_first_s', BIG):.2f}",
               "WaitTourBig": f"{mean('rows8', 'tour', 'median_wait_s', BIG):.1f}", "RoomTourBig": f"{mean('rows8', 'tour', 'room_s', BIG):.0f}"}
    out = ["% Written by scripts/fig_plots.py from benchmarks/results/paper_edge_20261214 and paper_edge_rtx3090: do not edit."]
    out += [f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in macros.items()]
    (ROOT / "paper" / "generated" / "edge.tex").write_text("\n".join(out) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- the Edge killed in the middle
def fig_lost() -> None:
    d = RES / "riserva_scena_20261213" / "edge_ucciso_dopo_5s"
    seen = {r["object"]: r for r in rows(d / "objects.csv")}
    reserve = {r["object"]: r for r in rows(d / "reserve_events.csv")}
    spans = {}
    for o, r in reserve.items():  # its turn, the first new token, the end; seconds since the first request
        end = float(seen[o]["end_s"])
        new = end - float(r["rest_ms"]) / 1000
        spans[o] = (new - float(r["restart_ms"]) / 1000, new, end)
    lost = min(spans[o][0] - (float(reserve[o]["turn_ms"]) + float(reserve[o]["silent_ms"])) / 1000
               for o in spans if int(reserve[o]["edge_tokens"]))
    order = sorted(seen, key=lambda o: float(seen[o]["end_s"]), reverse=True)
    fig, ax = plt.subplots(figsize=(COLUMN, 2.15))
    for y, o in enumerate(order):
        first, end = float(seen[o]["first_s"]), float(seen[o]["end_s"])
        if first < lost:
            ax.barh(y, min(end, lost) - first, left=first, height=0.56, color=BLUE, zorder=3)
        if o in spans:
            turn, new, end = spans[o]
            ax.plot([lost if first < lost else 0, turn], [y, y], color="#CFD3D8", lw=0.8, zorder=1)
            ax.barh(y, new - turn, left=turn, height=0.56, color="#F2C48D", zorder=3)
            ax.barh(y, end - new, left=new, height=0.56, color=ORANGE, zorder=3)
            n, k = int(reserve[o]["edge_tokens"]), int(reserve[o]["device_tokens"])
            left = turn - 2 > 60
            ax.text(turn - 2 if left else end + 2, y, f"{n} + {k}", va="center", ha="right" if left else "left", fontsize=6.2,
                    bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.6}, zorder=2)
    ax.axvline(lost, color=INK, lw=0.8, zorder=4)
    ax.text(lost + 2, len(order) - 0.38, "server killed", fontsize=6.6, va="bottom")
    ax.set_yticks(range(len(order)), [name(o) for o in order])
    ax.tick_params(axis="y", length=0, labelcolor=INK)
    ax.set(xlim=(0, 171), ylim=(-0.6, len(order) + 0.35), xlabel="seconds since the first request")
    ax.spines["left"].set_visible(False)
    ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    fig.savefig(FIG / "fig_lost.pdf")
    plt.close(fig)


if __name__ == "__main__":
    fig_pass()
    fig_fidelity()
    fig_frames()
    fig_lost()
    fig_timeline()
    table_edge()
    text_edge()
