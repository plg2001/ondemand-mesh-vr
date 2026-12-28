"""Thousands of visits to one Edge, computed in seconds.

    python -m benchmarks.edge_model benchmarks/results/visori_gt1030_20261228 --room-s 60 120 240
    python -m benchmarks.edge_model benchmarks/results/visori_gt1030_20261228 --on "NVIDIA GeForce RTX 3090" --rows 12

A measure with the real server (benchmarks.headsets) lasts minutes and holds a handful of visits: with few headsets, the
waits depend on whether two of them happen to enter a room together. What the server does is regular, though: a pass of
the decoder takes a time that depends on how many objects it carries, and an object always takes the same number of
passes (greedy decoding). With both measured, its queue can be computed pass by pass (serve()) for the same simulated
headsets, with the same rules: also who makes the next pass is decided by the server's own code (mesh_wrappers.turns), when
the server measured had its objects take turns.

It is worth what it finds again: first it repeats the measure in the folder given, same headsets, same instants, object by
object. Then it says how many headsets the Edge holds, from --visits visits for each number of them, one line per --room-s;
if the objects took turns, also how many it would hold without. With --on the same for another GPU whose passes were timed,
before any measure there: a forecast. With --sessions, instead, it repeats sessions of a real headset among simulated ones
(tools/quest/quest.py session --simulated N): what the real one waited, measured and computed.

Output, in the measure's folder: model.md and model.json (forecast_<gpu>_<rows> with --on, sessions with --sessions).
"""
from __future__ import annotations

import argparse
import csv
import heapq
import itertools
import json
import math
import statistics
import sys
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Iterable, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "models")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from benchmarks.headsets import (LIMITS, QUEST, SHARE, Look, Tour, _f, at_least, figures, held, in_a_pass, limit_cells, percent,  # noqa: E402
                                 read_tour, recorded_tours, rooms, spoken, still, text, tours_for, two_waits)
from benchmarks.passes_scene import RESULTS  # noqa: E402
from mesh_wrappers.turns import Turns  # noqa: E402

# The time of a pass on each GPU, measured on its own (docs/analisi_svolta.md, paper/scripts/step_timing.py)
PASS_TIMES = {"NVIDIA GeForce GT 1030": RESULTS / "analisi_passaggi_20261211" / "exp2b.json",
              "NVIDIA GeForce RTX 3090": RESULTS / "analisi_passaggi_rtx3090" / "exp2b.json"}
GRAPHS = (1, 2, 4, 8, 16, 32, 64)  # objects the server has a CUDA graph for (mesh_wrappers.passes.BATCH_BUCKETS)
JOIN_S = 0.005  # a sketch whose start is ready joins the others (README 9.3b)
# To move what an object has so far out of its place, or back: a fixed part, and one for every pass it has made. On the GT 1030,
# through the CPU, 18 us for each of its positions, which are 210 and then 2.4 a pass (4.1 ms with 210, 20.9 with 1200)
SWAP_S = {"NVIDIA GeForce GT 1030": (0.0038, 0.000043)}
SPARE_S = (0.0005, 0.0)  # inside a GPU with memory to spare. 1 ms on the GT 1030, whose memory is 20 times slower than the RTX 3090's
MOST = 400  # headsets tried


@dataclass(frozen=True)
class EdgeModel:
    pass_s: dict[int, float]  # seconds of a pass, by the objects it has room for
    passes: dict[str, int]    # that every object takes, once it has joined
    rows: int                 # objects in a pass, at most
    places: int               # requests a headset may have open
    join_s: float = JOIN_S
    turns: bool = False       # the objects take turns when they are more than the rows (mesh_wrappers.turns), else in order
    swap_s: tuple[float, float] = SPARE_S

    def cost(self, objects: int) -> float:
        return self.pass_s[min(n for n in self.pass_s if n >= objects)]

    def slower(self, times: float) -> EdgeModel:
        return replace(self, pass_s={n: s * times for n, s in self.pass_s.items()})


def pass_times(path: Path, rows: int) -> dict[int, float]:
    """From the measures of the decoder alone: the CUDA graphs of the sizes the server captures with this many rows."""
    sizes = {n for n in GRAPHS if n < rows} | {rows}
    return {e["batch"]: e["wall_ms"] / 1e3 for e in json.loads(Path(path).read_text(encoding="utf-8"))
            if e["label"].startswith("graph") and e["batch"] in sizes}


@dataclass(eq=False)
class _Job:
    row: dict
    half: float  # the network, one way
    left: int    # passes
    joined: float
    made: int = 0
    grew: float = 0.0    # when it made its last pass
    since: float = 0.0   # paused: since when
    paused_s: float = 0.0
    order: int = 0       # these three are written by Turns
    turn: int = 0
    shown: float = 0.0


def serve(edge: EdgeModel, walks: dict[int, Iterable[tuple[float, float, Tour]]]) -> list[dict]:
    """Every object seen by the headsets on their walks ({number: rooms()}), as benchmarks.headsets.Headset's rows. The
    server as in mesh_wrappers.passes.PassWorker: who has arrived joins between two passes, in order, while there is room, or
    with turns in the place of another, which is paused; who has left is dropped there."""
    rows, events, order = [], [], itertools.count()
    now, queue, active, paused = 0.0, deque(), [], []
    turns = Turns() if edge.turns else None
    if turns:
        turns.pass_s = edge.cost(edge.rows)
    open_requests, asking = Counter(), defaultdict(deque)  # by headset; asking: seen, without a request yet

    def later(t: float, what: str, row: dict, half: float) -> None:
        heapq.heappush(events, (t, next(order), what, row, half))

    def free_a_place(headset: int, t: float) -> None:
        if asking[headset]:
            row, half = asking[headset].popleft()
            later(t + half, "arrives", row, half)
        else:
            open_requests[headset] -= 1

    def happens(t: float, what: str, row: dict, half: float) -> None:
        n = row["headset"]
        if what == "seen" and open_requests[n] < edge.places:
            open_requests[n] += 1
            later(t + half, "arrives", row, half)
        elif what == "seen":
            asking[n].append((row, half))
        elif row["outcome"] != "waiting":  # it has its mesh, or its wearer had left
            return
        elif what == "arrives":
            queue.append((row, half))
        elif what == "piece":
            row["first_s"] = t - row["seen_s"]
        elif what == "mesh":
            row.update(outcome="done", mesh_s=t - row["seen_s"])
            free_a_place(n, t)
        elif what == "leaves":
            row["outcome"] = "left"
            if row["first_s"] is not None:
                row["still_s"] = max(row["still_s"] or 0.0, t - row["grew"])
            if (row, half) in asking[n]:
                asking[n].remove((row, half))
            else:
                free_a_place(n, t)

    for headset, walk in walks.items():
        for room, (start, end, tour) in enumerate(walk, 1):
            for look in tour.looks:
                if start + look.at_s >= 0:
                    rows.append({"headset": headset, "room": room, "tour": tour.session, "object": look.object,
                                 "seen_s": start + look.at_s, "outcome": "waiting", "first_s": None, "mesh_s": None,
                                 "still_s": None, "pauses": 0})
                    later(start + look.at_s, "seen", rows[-1], tour.network_s / 2)
                    later(end, "leaves", rows[-1], tour.network_s / 2)

    def pause(job: _Job) -> None:
        nonlocal now
        active.remove(job)
        job.since, now = now, now + edge.swap_s[0] + edge.swap_s[1] * job.made
        job.row["pauses"] += 1
        paused.append(job)

    def go_on(job: _Job) -> None:
        nonlocal now
        paused.remove(job)
        now += edge.swap_s[0] + edge.swap_s[1] * job.made
        job.paused_s += now - job.since
        active.append(job)

    while events or queue or active or paused:
        if not queue and not active and not paused:
            now = max(now, events[0][0])
        while events and events[0][0] <= now:
            t, _, what, row, half = heapq.heappop(events)
            happens(t, what, row, half)
        active = [job for job in active if job.row["outcome"] == "waiting"]
        paused = [job for job in paused if job.row["outcome"] == "waiting"]
        while queue and (turns.room(active, edge.rows) if turns else edge.rows - len(active)):
            row, half = queue.popleft()
            if row["outcome"] == "waiting":
                if len(active) == edge.rows:
                    pause(turns.last(active))
                now += edge.join_s
                active.append(_Job(row, half, edge.passes[row["object"]], now))
                if turns:
                    turns.joins(active[-1], now)
        if paused:
            chosen = turns.choose(active, paused, edge.rows, now)
            for job in [job for job in active if job not in chosen]:
                pause(job)
            for job in [job for job in paused if job in chosen]:
                go_on(job)
        if not active:
            continue
        pass_s, many = edge.cost(len(active)), min(job.left for job in active)
        if not all(job.made for job in active):
            many = 1
        elif events:  # as many passes as end before something happens, and the one in which it does
            many = min(many, max(1, math.ceil((events[0][0] - now) / pass_s)))
        if queue or paused:  # nor beyond the end of a turn, or of somebody's patience
            many = min([many, *(job.turn for job in active if job.turn)])
        if paused:
            many = min(many, max(1, math.ceil((min(job.shown for job in paused) + turns.still_s - now) / pass_s)))
        first, now = now + pass_s, now + many * pass_s
        for job in active:
            if job.made:
                job.row["still_s"] = max(job.row["still_s"] or 0.0, first - job.grew)
            else:  # the kept start and one pass make a triangle
                later(now + job.half, "piece", job.row, job.half)
            job.left, job.made, job.grew = job.left - many, job.made + many, now
            job.row["grew"] = now + job.half
            if turns:
                turns.passed(job, now, many)
            if not job.left:
                job.row["decode_s"] = now - job.joined - job.paused_s
                later(now + job.half, "mesh", job.row, job.half)
        active = [job for job in active if job.left]
    return rows


def compute(edge: EdgeModel, count: int, tours: Sequence[Tour], room_s: float, seed: int = 0, warm_s: float = 30.0,
            window_s: float = 300.0, together: bool = False) -> dict:
    """benchmarks.headsets.measure without the server: the same headsets, the same instants, the same window."""
    end_s = warm_s + window_s
    last = end_s + 1.5 * room_s  # nobody waits longer than a room: until then the others go on
    walks = {n: itertools.takewhile(lambda room: room[0] < last, rooms(n, tours, room_s, seed, together))
             for n in range(1, count + 1)}
    return {"headsets": count, "window_s": window_s,
            "rows": [dict(r, measured=warm_s <= r["seen_s"] < end_s) for r in serve(edge, walks)]}


# ----------------------------------------------------------------------------- against the real server
def _pairs(real: Sequence[dict], mine: Sequence[dict]) -> list[tuple[dict, dict]]:
    key = lambda r: (int(r["headset"]), int(r["room"]), r["object"])  # noqa: E731
    computed = {key(r): r for r in mine}
    return [(r, computed[key(r)]) for r in real if r["measured"]]


def slowness(pairs: Callable[[float], Iterable[tuple[dict, dict]]]) -> float:
    """How many times longer than on their own the passes took (other programs on the same GPU), from what each object took
    once it had joined. pairs(times): every object measured, and the same computed with passes so many times as long."""
    times = 1.0
    for _ in range(5):  # slower passes make the objects meet more often: again with them
        times *= statistics.median([r["decode_s"] / c["decode_s"] for r, c in pairs(times)
                                    if r["outcome"] == c["outcome"] == "done"] or [1.0])
    return times


def fit(edge: EdgeModel, real: Sequence[dict], count: int, tours: Sequence[Tour], **options) -> tuple[float, dict]:
    """The slowness of a measure, and the measure computed with it."""
    run = lambda times: compute(edge.slower(times), count, tours, **options)  # noqa: E731
    slow = slowness(lambda times: _pairs(real, run(times)["rows"]))
    return slow, run(slow)


def against(real: Sequence[dict], mine: Sequence[dict]) -> dict:
    """The objects measured with the real server and the same ones computed."""
    pairs = _pairs(real, mine)
    errors = [abs(r["mesh_s"] - c["mesh_s"]) for r, c in pairs if r["mesh_s"] is not None and c["mesh_s"] is not None]
    return {"objects": len(pairs), "same_outcome": sum(r["outcome"] == c["outcome"] for r, c in pairs),
            "error_s": statistics.median(errors) if errors else None}


def compared(edge: EdgeModel, count: int, real: Sequence[dict], tours: Sequence[Tour], **options) -> dict:
    """One number of headsets: as measured, and as computed."""
    slow, run = fit(edge, real, count, tours, **options)
    return {"headsets": count, "slower": slow, **against(real, run["rows"]), "real": figures(real, options["window_s"]),
            "model": figures(run["rows"], options["window_s"])}


def told(c: dict) -> str:
    s = lambda v, spec=".1f": "never" if v is None else f"{v:{spec}} s"  # noqa: E731
    return (f"{c['headsets']:3d} headsets: mesh {s(c['real']['mesh_s']['median'])} measured, {s(c['model']['mesh_s']['median'])} computed "
            f"(medians); {s(c['error_s'], '.2f')} apart per object, {c['same_outcome']}/{c['objects']} the same outcome; passes "
            f"{c['slower']:.2f} times as long as on their own")


def read_measure(folder: Path) -> tuple[dict, dict[int, list[dict]]]:
    """benchmarks.headsets' folder: what was asked for, and the objects of every number of headsets."""
    meta = json.loads((folder / "results.json").read_text(encoding="utf-8"))["meta"]
    runs: dict[int, list[dict]] = {}
    with (folder / "requests.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            runs.setdefault(int(r["run"]), []).append(
                {**r, "measured": r["measured"] == "1", "first_s": _f(r, "first_s"), "mesh_s": _f(r, "mesh_s"),
                 "still_s": _f(r, "still_s"),
                 "decode_s": (_f(r, "server_ms") - _f(r, "queue_ms")) / 1e3 if r["server_ms"] else None})
    return meta, runs


# ----------------------------------------------------------------------------- against a real headset
def read_session(folder: Path) -> tuple[dict, list[dict]]:
    """A session of a real headset among simulated ones: its session.json, and every request its server had, in order; those
    of the real one are ``measured``. The waits are the server's: from when it has the request (``t``), and the whole mesh
    without its accuracy, worked out afterwards."""
    found = []
    for name in ("edge_requests.csv", "simulated_requests.csv"):
        with (folder / name).open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                s = {k: None if _f(r, k) is None else _f(r, k) / 1e3 for k in ("server_ms", "quality_ms", "first_triangle_ms", "decode_ms")}
                done, ended = r["status"] == "ok", s["server_ms"] - (s["quality_ms"] or 0)
                found.append({"measured": name == "edge_requests.csv", "object": r["object_id"], "t": _f(r, "t_epoch"), "ended_s": ended,
                              "outcome": "done" if done else "left", "first_s": s["first_triangle_ms"],
                              "mesh_s": ended if done else None, "decode_s": s["decode_ms"]})
    return json.loads((folder / "session.json").read_text(encoding="utf-8")), sorted(found, key=lambda r: r["t"])


def again(edge: EdgeModel, requests: Sequence[dict]) -> list[dict]:
    """The same requests at the same instants, computed: serve()'s rows, each request as if its headset had no other (how long
    that waited before asking is in the instant)."""
    began, never = requests[0]["t"], requests[-1]["t"] + 3600
    walks = {n: [(r["t"] - began, (never if r["outcome"] == "done" else r["t"] + r["ended_s"]) - began,
                  Tour("", "", "", 0.0, (Look(r["object"], 0.0),)))] for n, r in enumerate(requests)}
    return [dict(c, measured=r["measured"]) for r, c in zip(requests, sorted(serve(edge, walks), key=lambda c: c["headset"]))]


def beside(edge: EdgeModel, folder: Path) -> dict:
    """What the real headset of a session waited for its server: measured, computed, and computed had the server followed the
    other rule (``other``: in order instead of in turns, or the reverse)."""
    session, requests = read_session(folder)
    edge = replace(edge, turns=bool(session["server"].get("turns")))
    slow = slowness(lambda times: zip(requests, again(edge.slower(times), requests)))
    edge = edge.slower(slow)
    mine, other = again(edge, requests), again(replace(edge, turns=not edge.turns), requests)
    both = [(r, c) for r, c in zip(requests, mine) if r["measured"] and r["outcome"] == c["outcome"] == "done"]
    window = max(r["t"] + r["ended_s"] for r in requests if r["measured"]) - min(r["t"] for r in requests if r["measured"])
    return {"session": folder.name, "gpu": session["server"].get("device_name"), "simulated": session["simulated"]["headsets"],
            "turns": edge.turns, "requests": len(requests), "slower": slow,
            "error_s": statistics.median(abs(r["mesh_s"] - c["mesh_s"]) for r, c in both),
            "worst_s": max(abs(r["mesh_s"] - c["mesh_s"]) for r, c in both),
            **{name: figures(rows, window) for name, rows in (("real", requests), ("model", mine), ("other", other))}}


def capacity(edge: EdgeModel, tours: Sequence[Tour], room_s: float, visits: int, seed: int) -> list[dict]:
    """More headsets each time (one, then a twentieth), until too few whole meshes are in time for every limit: beyond, the
    Edge serves nobody, even if it begins every mesh at once, as it does when the objects take turns."""
    found, count = [], 1
    while count <= MOST:
        run = compute(edge, count, tours, room_s, seed, window_s=visits * room_s / count)
        found.append({"headsets": count, "figures": figures(run["rows"], run["window_s"])})
        if max(found[-1]["figures"]["in_time"][name] for name, (key, _, _) in LIMITS.items() if key == "mesh_s") < SHARE:
            break
        count += max(1, count // 20)
    return found


# ----------------------------------------------------------------------------- what is written
def _figures_row(name: str, f: dict) -> str:
    return (f"| {name} | {f['objects']} | {two_waits(f['first_s'])} | {two_waits(f['mesh_s'])} | {still(f)} | "
            + limit_cells(lambda name, said: percent(f["in_time"][name])) + " |")


def _header() -> str:
    return ("Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | "
            + limit_cells(lambda name, said: said) + " |")


def write_sessions(folder: Path, gpu: str, found: Sequence[dict]) -> None:
    (folder / "sessions.json").write_text(json.dumps({"gpu": gpu, "sessions": found}, indent=2), encoding="utf-8")
    rule = lambda turns: "a turno" if turns else "in ordine"  # noqa: E731
    lines = [f"# Il visore vero tra quelli simulati, misurato e calcolato: {gpu}", "",
             "Sessioni con il Quest indossato e altri visori simulati sullo stesso Edge (`quest.py session --simulated N`): quanto ha "
             "aspettato il visore vero, poi lo stesso calcolato con le stesse richieste negli stessi istanti, anche con l'altra "
             "regola. Sono le attese viste dal server: senza la rete, e senza il tempo per misurare l'accuratezza.", "",
             f"| Visore vero | {_header()} Scarto mediano per oggetto [s] | Scarto massimo [s] | Durata dei passaggi |",
             "|" + "---|" * (10 + len(LIMITS))]
    for s in found:
        lines += [_figures_row(f"{s['session']}, {rule(s['turns'])}: server vero", s["real"]) + " | | |",
                  _figures_row("calcolato", s["model"]) + f" {text(s['error_s'], '.2f')} | {text(s['worst_s'], '.2f')} | {text(s['slower'], '.2f')}x |",
                  _figures_row(f"calcolato, {rule(not s['turns'])}", s["other"]) + " | | |"]
    (folder / "sessions.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _moves(result: dict) -> str:
    """What a pause costs."""
    fixed, each = result["swap_s"]
    least, most = 1e3 * fixed, 1e3 * (fixed + each * max(result["passes"].values()))
    return (f" Mettere in pausa un oggetto, come riprenderlo, richiede {text(least)}" + (f"-{text(most)}" if most > least else "") + " ms, "
            + ("misurato." if result["gpu"] in SWAP_S else "stimato: resta nella memoria della scheda."))


def write(folder: Path, name: str, result: dict) -> None:
    (folder / f"{name}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    header = _header()
    lines = [f"# Quanti visori regge l'Edge, calcolato: {result['gpu']}, {result['rows']} posti", "",
             "Un passaggio del decoder dura quanto misurato per il numero di oggetti che porta, e ogni oggetto richiede sempre gli "
             "stessi passaggi: la coda del server si può calcolare, con gli stessi visori simulati e le stesse regole.", "",
             "Quando gli oggetti sono più dei posti fanno a turno (`mesh_wrappers/turns.py`): chi arriva ha subito il primo pezzo."
             + _moves(result) if result["turns"] else
             "Chi ha un posto lo tiene finché la sua mesh è finita, gli altri aspettano in coda.", "",
             "Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo.", ""]
    if result["check"]:
        lines += ["## Contro il server vero", "",
                  "Gli stessi visori negli stessi istanti: misurati con il server vero (`summary.md`), poi calcolati con i passaggi "
                  "lenti quanto lo sono stati durante la misura (altri programmi usano la stessa GPU).", "",
                  f"| Visori | {header} Scarto mediano per oggetto [s] | Stesso esito | Durata dei passaggi |",
                  "|" + "---|" * (10 + len(LIMITS))]
    else:
        lines += [f"**Previsione, non una misura**: su questa GPU è stata misurata solo la durata dei passaggi. Lo stesso calcolo è "
                  f"stato confrontato con il server vero sulla {result['compared_on']} (`model.md`).", ""]
    for c in result["check"]:
        lines.append(_figures_row(f"{c['headsets']}, server vero", c["real"]) + " | | |")
        lines.append(_figures_row(f"{c['headsets']}, calcolato", c["model"]) +
                     f" {text(c['error_s'], '.2f')} | {c['same_outcome']} su {c['objects']} | x{text(c['slower'], '.2f')} |")
    lines += ["", f"## In {result['visits']} visite", "",
              "Con la durata dei passaggi misurata a GPU libera: " +
              ", ".join(f"{text(1e3 * s)} ms con {n}" for n, s in sorted(result["pass_s"].items())) + " oggetti.", "",
              f"Quanti visori regge l'Edge: finché almeno il {100 * SHARE:.0f}% degli oggetti arriva entro il limite, contato per ogni "
              "limite da solo. Il calcolo si ferma quando le mesh intere sono in ritardo per tutti i limiti; «almeno»: fin lì il primo "
              "pezzo era in tempo.", "",
              f"| Tempo in una stanza [s] | Oggetti | Oggetti al minuto per visore | {limit_cells(lambda name, said: said)} |",
              "|" + "---|" * (3 + len(LIMITS))]
    rule = {True: "a turno", False: "in ordine"}
    for p in result["paces"]:
        lines.append(f"| {text(p['room_s'], 'g')} | {rule[p['turns']]} | {text(p['per_minute'])} | " +
                     limit_cells(lambda name, said: f"**{at_least(p['holds'][name], p['runs'][-1]['headsets'])}**") + " |")
    for p in result["paces"]:
        lines += ["", f"Stanze da {text(p['room_s'], 'g')} s in media, oggetti {rule[p['turns']]}:", "", f"| Visori | {header}",
                  "|" + "---|" * (7 + len(LIMITS))]
        lines += [_figures_row(str(r["headsets"]), r["figures"]) for r in p["runs"]]
    (folder / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("measure", type=Path, help="a folder of benchmarks.headsets (results.json, requests.csv)")
    ap.add_argument("--visits", type=int, default=2000, help="computed for every number of headsets (default 2000)")
    ap.add_argument("--room-s", type=float, nargs="+", default=None, help="mean times in a room (default: the measure's)")
    ap.add_argument("--seed", type=int, default=1, help="of the visits computed (the comparison has the measure's)")
    ap.add_argument("--passes", type=Path, default=None, help="the measured times of a pass (default: this GPU's, in results/)")
    ap.add_argument("--on", metavar="GPU", default=None, help="a forecast for another GPU: " + ", ".join(PASS_TIMES))
    ap.add_argument("--rows", type=int, default=None, help="with --on: objects in a pass there, at most (default: as measured)")
    ap.add_argument("--sessions", type=Path, nargs="+", default=None, metavar="DIR",
                    help="sessions of a real headset among simulated ones (benchmarks/results/quest/...): only these, on this GPU")
    args = ap.parse_args(argv)

    meta, measured = read_measure(args.measure)
    server = meta["server"]
    here, rows, turns = server.get("device_name"), in_a_pass(server), bool(server.get("turns"))
    each = int(server.get("max_batch") or 1) // rows  # how many times the objects of a pass a headset may ask for
    gpu, rows = args.on or here, args.on and args.rows or rows
    if args.passes is None and gpu not in PASS_TIMES:
        ap.error(f"no measured times of a pass on {gpu}: give them with --passes")
    pass_s = pass_times(args.passes or PASS_TIMES[gpu], rows)
    if max(pass_s, default=0) < rows:
        ap.error(f"a pass with {rows} objects was never timed on {gpu}: up to {max(pass_s, default=0)}")
    # the first step is part of the start kept for every sketch
    passes = {r["object"]: int(r["steps"]) - 1 for run in measured.values() for r in run if r["steps"]}
    edge = EdgeModel(pass_s, passes, rows, each * rows, turns=turns, swap_s=SWAP_S.get(gpu, SPARE_S))
    if args.sessions:
        found = [beside(edge, folder) for folder in args.sessions]
        for s in found:
            if s["gpu"] != gpu:
                ap.error(f"{s['session']} was made with {s['gpu']}: its passes are not those of {gpu}")
            print(f"{s['session']}: the real headset's {s['real']['objects']} objects among {s['requests']} requests, the mesh {s['error_s']:.2f} s "
                  f"apart (median; at most {s['worst_s']:.2f}); passes {s['slower']:.2f} times as long as on their own")
        write_sessions(args.measure, gpu, found)
        print(f"-> {args.measure / 'sessions'}.md")
        return 0
    tours = tours_for(recorded_tours(), gpu) if args.on else [read_tour(QUEST / name) for name in meta["tours"]]

    checked = []
    for count, real in {} if args.on else measured.items():
        checked.append(compared(edge, count, real, tours, room_s=meta["room_s"], seed=meta["seed"], warm_s=meta["warm_s"],
                                window_s=meta["window_s"], together=meta["together"]))
        print(told(checked[-1]), flush=True)
    paces = []
    for room_s in args.room_s or [meta["room_s"]]:
        for rule in (edge, replace(edge, turns=False, places=rows))[:1 + turns]:
            runs = capacity(rule, tours, room_s, args.visits, args.seed)
            paces.append({"room_s": room_s, "turns": rule.turns, "holds": held(runs), "runs": runs,
                          "per_minute": 60 * statistics.fmean(len(t.looks) for t in tours) / room_s})
            print(f"rooms of {room_s:g} s, {'taking turns' if rule.turns else 'in order'}, headsets the Edge holds: " +
                  spoken(lambda name: at_least(paces[-1]["holds"][name], runs[-1]["headsets"], "at least")), flush=True)
    name = f"forecast_{gpu.removeprefix('NVIDIA GeForce ').lower().replace(' ', '_')}_{rows}" if args.on else "model"
    write(args.measure, name, {"gpu": gpu, "compared_on": here, "pass_s": pass_s, "passes": passes, "rows": rows, "turns": turns,
                               "join_s": edge.join_s, "swap_s": edge.swap_s, "tours": [t.session for t in tours],
                               "visits": args.visits, "seed": args.seed, "check": checked, "paces": paces})
    print(f"-> {args.measure / name}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
