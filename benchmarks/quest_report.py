"""Summary of a Quest session folder (benchmarks/results/quest/<timestamp>[_usb|_wifi]/) as Markdown.

    python -m benchmarks.quest_report benchmarks/results/quest/20261111_112533
    python -m benchmarks.quest_report benchmarks/results/quest/*_usb benchmarks/results/quest/*_wifi

A folder written by `tools/quest/quest.py session` holds:
    edge_timings.csv, ondemand_events.csv   from the app (headset clock, local time; files are cumulative)
    edge_requests.csv                       server log of the session (PC clock), with the client address
    fps.csv                                 one VrApi line per second per process (headset clock, epoch seconds)
    session.json                            link (usb / wifi), session window (PC clock), headset - PC clock offset
Older folders (only the two app CSVs, from `quest.py pull`) are summarised too: no link, no fps.

Clocks: the headset sets its clock from the network, the PC may not (Windows Time service stopped), so the two
can differ by seconds. session.json stores the measured offset (headset - PC); without it the offset is estimated
by matching each app request with the server row of the same object. The app writes local times without a zone:
session.json also stores the headset's time zone, so the report gives the same result on any machine. With the server
on another PC (session --server) its clock offset (server - PC) is stored too, and its rows carry t_epoch (seconds
since 1970), which does not depend on the server's time zone.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Optional

FPS_FIELDS = ["headset_time", "pid", "process", "fps", "fps_target", "stale", "app_ms", "cpu_gpu_ms",
              "cpu_level", "gpu_level", "cpu_util", "gpu_util", "temp_c", "free_mb"]
SESSION_GAP_S = 60.0  # two app requests further apart than this are taken as different app runs
CLOCK_JUMP_S = 0.5  # headset - PC offset changing more than this between start and end: a clock was reset
MESH_WINDOW_S = 2.0  # fps samples this long after a mesh was shown are attributed to it (dips last 1-2 s)

# "  1794393384.400  8362  9205 I VrApi   : FPS=72/72,Prd=35ms,..."   (adb logcat -v epoch -s VrApi)
_LOGCAT = re.compile(r"^\s*(\d+\.\d+)\s+(\d+)\s+\d+\s+[VDIWEF]\s+VrApi\s*:\s*(.*)$")
_VRAPI = {
    "fps": (r"FPS=(\d+)/\d+", int), "fps_target": (r"FPS=\d+/(\d+)", int), "stale": (r"Stale=(\d+)", int),
    "app_ms": (r"App=([\d.]+)ms", float), "cpu_gpu_ms": (r"CPU&GPU=([\d.]+)ms", float),
    # CPU4: the core it reports, another one on other headsets
    "cpu_level": (r"CPU\d*/GPU=(\d+)/\d+", int), "gpu_level": (r"CPU\d*/GPU=\d+/(\d+)", int),
    "cpu_util": (r"CPU%=(-?[\d.]+)", float), "gpu_util": (r"GPU%=(-?[\d.]+)", float),
    "temp_c": (r"Temp=([\d.]+)C", float), "free_mb": (r"Free=(\d+)MB", int),
}


def parse_vrapi_line(line: str) -> Optional[dict]:
    """One `adb logcat -v epoch -s VrApi` line with FPS=... -> dict (FPS_FIELDS minus process), else None."""
    m = _LOGCAT.match(line)
    if not m or "FPS=" not in m.group(3):
        return None
    row = {"headset_time": float(m.group(1)), "pid": int(m.group(2))}
    for key, (pattern, cast) in _VRAPI.items():
        found = re.search(pattern, m.group(3))
        row[key] = cast(found.group(1)) if found else None
    return row


# ----------------------------------------------------------------------------- loading
def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _epoch(local_iso: str) -> float:
    """Timestamps in the CSVs are local wall-clock time without zone (same zone on PC and headset)."""
    return dt.datetime.fromisoformat(local_iso).timestamp()


def _f(row: dict, key: str) -> Optional[float]:
    try:
        return float(row[key])
    except (KeyError, TypeError, ValueError):
        return None


def _mean_of(values: Optional[dict]) -> Optional[float]:
    vals = [v for v in (values or {}).values() if isinstance(v, (int, float))]
    return statistics.mean(vals) if vals else None


def _session_offset(session: dict) -> Optional[float]:
    return _mean_of(session.get("clock_offset_s"))


@dataclass(frozen=True)
class Clocks:
    """How the logs' times become one time line (seconds since 1970).

    headset_utc_offset_s: the headset's time zone, for the app's local times without zone; None = the zone of the
    machine running this report (right when it is the PC next to the headset). server_offset_s: server clock - PC
    clock, 0 when the server runs on the PC. Server times are moved to the PC clock."""
    headset_utc_offset_s: Optional[float] = None
    server_offset_s: float = 0.0

    def app(self, local_iso: str) -> float:
        t = dt.datetime.fromisoformat(local_iso)
        if self.headset_utc_offset_s is not None and t.tzinfo is None:
            t = t.replace(tzinfo=dt.timezone(dt.timedelta(seconds=self.headset_utc_offset_s)))
        return t.timestamp()

    def server(self, row: dict) -> float:
        t = _f(row, "t_epoch")  # logs since November 2026; before, local time of the PC that ran the server
        return (t if t is not None else _epoch(row["timestamp"])) - self.server_offset_s


NO_INFO = Clocks()


def clocks_of(session: dict) -> Clocks:
    return Clocks(session.get("headset_utc_offset_s"), _mean_of(session.get("server_clock_offset_s")) or 0.0)


def _expected_server_time(h: dict, offset: float, clocks: Clocks = NO_INFO) -> float:
    """PC time at which the server logged the request (body received) of app row h (logged after the load)."""
    after_body_ms = (_f(h, "server_ms") or 0) + (_f(h, "network_ms") or 0) / 2 + (_f(h, "load_ms") or 0)
    return clocks.app(h["timestamp"]) - offset - after_body_ms / 1e3


def estimate_offset(app_rows: list[dict], server_rows: list[dict], window_s: float = 120.0,
                    clocks: Clocks = NO_INFO) -> Optional[float]:
    """headset - PC clock offset from same-object pairs: the densest 1 s cluster of differences, its median."""
    diffs = []
    for h in app_rows:
        for s in server_rows:
            if s.get("object_id") == h.get("label") and s.get("status", "ok") == "ok":
                d = _expected_server_time(h, 0.0, clocks) - clocks.server(s)
                if abs(d) <= window_s:
                    diffs.append(d)
    if not diffs:
        return None
    diffs.sort()
    best = max((sum(1 for d in diffs if a <= d <= a + 1.0), a) for a in diffs)[1]
    return statistics.median([d for d in diffs if best <= d <= best + 1.0])


def match_server_rows(app_rows: list[dict], server_rows: list[dict], offset: float,
                      tolerance_s: float = 1.0, clocks: Clocks = NO_INFO) -> list[Optional[dict]]:
    """For every app request the server row of the same object nearest to the expected time (or None)."""
    used, out = set(), []
    for h in app_rows:
        t = _expected_server_time(h, offset, clocks)
        best, best_d = None, tolerance_s
        for i, s in enumerate(server_rows):
            if i in used or s.get("object_id") != h.get("label"):
                continue
            d = abs(clocks.server(s) - t)
            if d <= best_d:
                best, best_d = i, d
        if best is not None:
            used.add(best)
        out.append(server_rows[best] if best is not None else None)
    return out


# ----------------------------------------------------------------------------- statistics
def _median(vals) -> Optional[float]:
    vals = [v for v in vals if v is not None]
    return statistics.median(vals) if vals else None


def _range(vals, fmt="{:.0f}") -> str:
    vals = [v for v in vals if v is not None]
    if not vals:
        return "–"
    if len(vals) == 1:
        return fmt.format(vals[0])
    return f"mediana {fmt.format(statistics.median(vals))} ({fmt.format(min(vals))}-{fmt.format(max(vals))})"


def first_piece_ms(row: dict, first: str = "first_ms", whole: str = "total_ms") -> Optional[float]:
    """When the first piece of a mesh streamed by the Edge was shown, in an app row (edge_timings.csv; for
    ondemand_events.csv the visible_to_* columns). None: the mesh came whole (the app then writes first = whole), or the
    app is older than 12 December."""
    a, b = _f(row, first), _f(row, whole)
    return a if a is not None and b is not None and a < b else None


def _first_of_run(rows: list[dict]) -> list[bool]:
    flags, prev = [], None
    for r in rows:
        t = _epoch(r["timestamp"])
        flags.append(prev is None or t - prev > SESSION_GAP_S)
        prev = t
    return flags


def link_of(client: str, relayed: bool = False) -> str:
    """relayed: the server ran on another PC behind edge.remote, where every request comes out of the SSH tunnel."""
    if not client:
        return "?"
    if relayed and client.startswith("127."):
        return "tunnel SSH da questo PC"
    return "cavo USB o editor" if client.startswith("127.") or client == "::1" else "Wi-Fi"


def _load(folder: Path) -> SimpleNamespace:
    """A session folder's files, cut to the session's own time window (the app's CSVs are cumulative) and lined up on
    one clock: what summarize and session_data both read."""
    folder = Path(folder)
    session = json.loads((folder / "session.json").read_text(encoding="utf-8")) \
        if (folder / "session.json").exists() else {}
    app = [r for r in _read_csv(folder / "edge_timings.csv") if r.get("source") == "on-demand"]
    events = _read_csv(folder / "ondemand_events.csv")
    server = _read_csv(folder / "edge_requests.csv")
    fps = _read_csv(folder / "fps.csv")
    device_rows = _read_csv(folder / "ondevice_timings.csv")
    device_load = _read_csv(folder / "ondevice_load.csv")
    reserve_rows = _read_csv(folder / "reserve_events.csv")  # meshes the headset took over from a lost edge

    clocks = clocks_of(session)
    offset = _session_offset(session)
    offset_note = "misurato con adb" if offset is not None else None
    if offset is None:
        offset = estimate_offset(app, server, clocks=clocks)
        offset_note = "stimato abbinando le richieste al log del server" if offset is not None else None

    start, end = session.get("started_pc"), session.get("ended_pc")
    if start and end and offset is not None:  # the app CSVs are cumulative: keep this session only
        app = [r for r in app if start + offset <= clocks.app(r["timestamp"]) <= end + offset + 5]
        events = [r for r in events if start + offset <= clocks.app(r["timestamp"]) <= end + offset + 5]
        device_rows = [r for r in device_rows if start + offset <= clocks.app(r["timestamp"]) <= end + offset + 5]
        device_load = [r for r in device_load if start + offset - 5 <= clocks.app(r["timestamp"]) <= end + offset + 5]
        reserve_rows = [r for r in reserve_rows if start + offset <= clocks.app(r["timestamp"]) <= end + offset + 5]

    package = session.get("package")
    app_fps = [r for r in fps if not package or r.get("process") == package]
    if start and end and offset is not None:
        app_fps = [r for r in app_fps if start + offset <= float(r["headset_time"]) <= end + offset]
    target = (_median([_f(r, "fps_target") for r in app_fps]) or 72) if app_fps else 72
    startup, steady = split_startup(app_fps, target) if app_fps else ([], [])
    # the seconds in which the headset was generating a mesh (headset clock)
    spans = [(clocks.app(r["timestamp"]) - (_f(r, "total_ms") or 0) / 1e3, clocks.app(r["timestamp"]))
             for r in device_rows]
    return SimpleNamespace(folder=folder, session=session, app=app, events=events, server=server, fps=fps,
                           device_rows=device_rows, device_load=device_load, reserve_rows=reserve_rows,
                           reserve=bool(session.get("reserve") or reserve_rows), clocks=clocks, offset=offset,
                           offset_note=offset_note, start=start, end=end, link=session.get("link"), package=package,
                           app_fps=app_fps, target=target, startup=startup, steady=steady, spans=spans)


def shared_edge(ses) -> Optional[dict]:
    """quest.py session --simulated N: the waits of the real headset and of the simulated ones over the same seconds, from
    the first object the real one saw to its last mesh (``window_s``), by the same count (benchmarks.headsets.figures).
    ``asking``: how many of the simulated ones asked for something in them: who has its whole room asks for nothing.
    ``missing``: what the real one asked for and did not have yet at the end, not among its waits. None: it had the edge
    for itself."""
    cfg = ses.session.get("simulated")
    if not cfg:
        return None
    from benchmarks.headsets import figures  # which reads the sessions with this module

    seconds = lambda row, key: None if _f(row, key) is None else _f(row, key) / 1e3  # noqa: E731
    mine, log = [e for e in ses.events if e.get("source") in ("edge", "reserve", "help")], ses.folder / "events.jsonl"
    asked = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    missing = {e["object"] for e in asked if e["event"] == "requested"} - {e["object"] for e in ses.events}
    shown = [ses.clocks.app(e["timestamp"]) - (ses.offset or 0) for e in mine]
    first = min((at - seconds(e, "visible_to_mesh_ms") for at, e in zip(shown, mine)), default=ses.start)
    last = max(shown) if shown and not missing else ses.end
    theirs = [r for r in _read_csv(ses.folder / "simulated.csv") if first <= _f(r, "seen_epoch") < last]
    real = [{"first_s": seconds(e, "visible_to_first_ms"), "mesh_s": seconds(e, "visible_to_mesh_ms"), "outcome": "done",
             "measured": True} for e in mine]
    others = [{"first_s": _f(r, "first_s"), "mesh_s": _f(r, "mesh_s"), "outcome": r["outcome"], "measured": True} for r in theirs]
    return {**cfg, "window_s": last - first, "asking": len({r["headset"] for r in theirs}), "real": figures(real, last - first),
            "others": figures(others, last - first), "missing": sorted(missing)}


def shared_lines(shared: dict) -> list[str]:
    from benchmarks.headsets import LIMITS, limit_cells, percent, two_waits, wait

    lines = ["## Il visore vero tra quelli simulati", "",
             f"Il visore vero ha aspettato per {wait(shared['window_s'])} s, dal primo oggetto visto all'ultima mesh. Visori "
             f"simulati (`benchmarks.headsets`) che intanto chiedevano oggetti: **{shared['asking']} su {shared['headsets']}**. "
             f"Ripetono le sessioni registrate, una stanza nuova ogni {shared['room_s']:g} s in media, finché la sessione finisce; "
             "chi ha già visto tutta la sua stanza non chiede niente. Si contano gli oggetti visti in quei secondi, e i tempi "
             "partono dall'ingresso nella vista.", "",
             "| Visore | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | "
             + limit_cells(lambda name, said: said) + " |", "|" + "---|" * (6 + len(LIMITS))]
    for name, key in (("vero", "real"), ("simulati", "others")):
        f = shared[key]
        cells = [two_waits(f["first_s"]), two_waits(f["mesh_s"]), limit_cells(lambda name, said: percent(f["in_time"][name]))]
        lines.append(f"| {name} | {f['objects']} | " + " | ".join(cells if f["objects"] else "–" * (4 + len(LIMITS))) + " |")
    if shared["missing"]:
        lines += ["", f"Chiesti dal visore vero e non ancora arrivati alla fine: {', '.join(shared['missing'])}."]
    return lines + [""]


def _generating(spans, r, margin: float = 0.0) -> bool:
    t = float(r["headset_time"])
    return any(a - margin <= t <= b + margin for a, b in spans)


def summarize(folder: Path) -> str:
    ses = _load(folder)
    folder, session, app, events, server, fps = ses.folder, ses.session, ses.app, ses.events, ses.server, ses.fps
    clocks, offset, offset_note, start, end = ses.clocks, ses.offset, ses.offset_note, ses.start, ses.end

    lines = [f"# Sessione Quest: {folder.name}", ""]
    if session.get("label"):
        lines.append(f"- Etichetta: **{session['label']}**")
    link = session.get("link")
    links = {"usb": "cavo USB", "wifi": "Wi-Fi", "device": "nessuno: il modello gira sul visore"}
    lines.append(f"- Collegamento: **{links.get(link, link) if link else 'non registrato'}**"
                 + (f" (server {session['server_url']})" if session.get("server_url") else ""))
    if start and end:
        lines.append(f"- Durata: {(end - start) / 60:.1f} min (dalle {dt.datetime.fromtimestamp(start):%H:%M:%S}, "
                     "orologio del PC)")
    if offset is not None:
        lines.append(f"- Orologio del visore - orologio del PC: {offset:+.2f} s ({offset_note})")
    if session.get("server_remote"):
        info = session.get("server") or {}
        lines.append(f"- Server su un altro PC: {info.get('label', '?')} su {info.get('device_name', '?')}; "
                     f"orologio del server - orologio del PC: {clocks.server_offset_s:+.2f} s")
    measured = session.get("clock_offset_s") or {}
    if all(isinstance(measured.get(k), (int, float)) for k in ("start", "end")) and \
            abs(measured["end"] - measured["start"]) > CLOCK_JUMP_S:
        lines.append(f"- **Attenzione**: la differenza tra gli orologi è cambiata durante la sessione "
                     f"({measured['start']:+.2f} s all'inizio, {measured['end']:+.2f} s alla fine: un orologio è stato "
                     "risincronizzato?). Gli abbinamenti tra righe del visore e del PC possono essere sbagliati: "
                     "meglio ripetere la sessione.")
    if session.get("headset"):
        lines.append(f"- Visore: {session['headset']}")
    opened = session.get("app") or {}  # what quest.py read when it opened the app (since 23 December 2026)
    if opened.get("job_threads") == 1:
        lines.append(f"- **Attenzione**: l'app ha avuto 1 thread di lavoro solo (core {opened.get('cores')}): un modello sul "
                     "visore lo tiene occupato e i fotogrammi aspettano. Fps e tempi non si confrontano con le altre "
                     "sessioni: meglio ripeterla.")
    elif opened.get("job_threads"):
        lines.append(f"- App: {opened['job_threads']} thread di lavoro, core {opened.get('cores')}")
    shared = shared_edge(ses)
    if shared:
        lines.append(f"- Altri visori sullo stesso Edge: **{shared['headsets']} simulati**")
    if "--no-turns" in (session.get("server_args") or ""):
        lines.append("- Oggetti a turno: no (`--no-turns`)")
    sent = [r for r in server if r.get("status") == "ok"]
    ready = [r["object_id"] for r in sent if r.get("made_for")]
    if ready:
        lines.append(f"- Mesh già generate per un'altra richiesta: **{len(ready)} su {len(sent)}** ({', '.join(ready)}): i loro tempi "
                     "non dicono quanto ci vuole a generarle")
    device_rows, device_load = ses.device_rows, ses.device_load
    if ses.reserve:
        by_headset, helped = (sum(1 for e in events if e.get("source") == source) for source in ("reserve", "help"))
        lines.append(f"- Codifica sull'Edge, mesh generate dal visore: {by_headset}" if is_split(session) else
                     f"- Mesh dall'Edge: {len(app)}; finite o fatte dal visore, senza Edge: {by_headset}; "
                     + (f"finite dal visore con l'Edge pieno: {helped}; " if helped or (session.get("reserve") or {}).get("help") else "") +
                     f"dalla cache: "
                     f"{sum(1 for e in events if e.get('source') == 'cache')}")
    elif device_rows or link == "device":
        lines.append(f"- Mesh generate sul visore: {sum(1 for r in device_rows if r.get('shown') == '1')}; "
                     f"mesh dalla cache: {sum(1 for e in events if e.get('source') == 'cache')}")
    else:
        lines.append(f"- Richieste all'Edge: {len(app)}; mesh dalla cache: "
                     f"{sum(1 for e in events if e.get('source') == 'cache')}")
    lines.append("")
    if shared:
        lines += shared_lines(shared)
    lines += reserve_lines(ses) if ses.reserve else ondevice_lines(folder, session, device_rows, device_load)

    if app:
        first = _first_of_run(app)
        lines += ["## Tempi per richiesta (misurati dall'app)", "",
                  f"Prima richiesta di ogni avvio dell'app (pausa > {SESSION_GAP_S:.0f} s) separata dalle altre.", "",
                  "| Misura | Prima richiesta | Richieste successive |", "|---|---|---|"]
        for key, label in (("network_ms", "Rete (andata e ritorno - server), ms"),
                           ("load_ms", "Caricamento del .glb, ms"), ("server_ms", "Server, ms"),
                           ("total_ms", "Totale, ms")):
            a = [_f(r, key) for r, f in zip(app, first) if f]
            b = [_f(r, key) for r, f in zip(app, first) if not f]
            lines.append(f"| {label} | {_range(a)} | {_range(b)} |")
        pieces = [first_piece_ms(r) for r in app]
        if any(p is not None for p in pieces):  # streamed: the mesh grows in the headset while it is generated
            lines.append(f"| Primo pezzo della mesh, ms | {_range([p for p, f in zip(pieces, first) if f])} | "
                         f"{_range([p for p, f in zip(pieces, first) if not f])} |")
        lines.append("")
        if offset is not None and server:
            matched = match_server_rows(app, server, offset, clocks=clocks)
            clients = {}
            for s in matched:
                key = s.get("client") or "" if s else None
                clients[key] = clients.get(key, 0) + 1
            parts = []
            relayed = bool(session.get("server_remote"))
            for c, n in clients.items():
                if c is None:
                    parts.append(f"{n} senza riga del server")
                elif c == "":
                    parts.append(f"{n} con indirizzo non registrato (server di una versione precedente)")
                else:
                    parts.append(f"{n} da {c} ({link_of(c, relayed)})")
            lines += ["Provenienza delle richieste secondo il server: " + "; ".join(parts) + ".", ""]

    lines += accuracy_lines(server)

    edge_ev = [e for e in events if e.get("source") in ("edge", "device", "reserve", "help")]
    cache_ev = [e for e in events if e.get("source") == "cache"]
    where = "sul visore" if link == "device" else "dall'Edge"
    if events:
        lines += ["## Dall'ingresso in vista alla mesh", ""]
        if all_objects(session):  # every object counted as in view from the moment the room opened
            lines += ["Tutti gli oggetti, anche senza guardarli: per ognuno il tempo parte dall'apertura della stanza "
                      "e comprende l'attesa degli oggetti generati prima.", ""]
        lines += [f"- {where[0].upper() + where[1:]} (in ordine): " +
                  (", ".join(f"{e['object']} {_f(e, 'visible_to_mesh_ms') / 1e3:.1f} s"
                             + (" (visore)" if e.get("source") in ("reserve", "help") else "") for e in edge_ev) or "–"),
                  f"- Dalla cache: {_range([_f(e, 'visible_to_mesh_ms') for e in cache_ev], '{:.1f}')} ms", ""]
        pieces = [(e["object"], first_piece_ms(e, "visible_to_first_ms", "visible_to_mesh_ms")) for e in edge_ev]
        if any(p is not None for _, p in pieces):
            lines.insert(-2, "- Primo pezzo (in ordine): " +
                         ", ".join(f"{o} {p / 1e3:.2f} s" for o, p in pieces if p is not None))

    package, app_fps = ses.package, ses.app_fps
    lines += ["## Frame rate (VrApi, un campione al secondo)", ""]
    if not app_fps:
        if not (folder / "fps.csv").exists():
            note = "Nessun dato: gli fps si registrano solo con `quest.py session`."
        elif not fps:
            note = ("Nessuna riga VrApi registrata: il visore era in standby (non indossato) o il cavo è stato "
                    "staccato durante la sessione.")
        else:
            note = (f"Nessuna riga del processo dell'app ({package}) nella sessione: processi registrati: "
                    f"{', '.join(sorted({r.get('process', '?') for r in fps}))}.")
        lines += [note, ""]
    else:
        target, startup, steady = ses.target, ses.startup, ses.steady
        lines += [f"- Obiettivo {target:.0f} fps; campioni: {len(app_fps)} s, di cui {len(startup)} di avvio "
                  "dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto"]
        if startup:
            lines.append(f"- Avvio: fps {', '.join(str(int(_f(r, 'fps') or 0)) for r in startup)}; frame scartati "
                         f"{sum(int(_f(r, 'stale') or 0) for r in startup)}")
        if steady:
            f_vals = [_f(r, "fps") for r in steady]
            low = sum(1 for v in f_vals if v is not None and v < 0.9 * target)
            edge_t = [clocks.app(e["timestamp"]) for e in edge_ev]
            cache_t = [clocks.app(e["timestamp"]) for e in cache_ev]

            def after(times, r):  # the sample's second overlaps the 2 s after a mesh was shown
                return any(0.0 <= float(r["headset_time"]) - t <= MESH_WINDOW_S for t in times)

            near_first = [_f(r, "fps") for r in steady if after(edge_t[:1], r)]
            near_edge = [_f(r, "fps") for r in steady if after(edge_t[1:], r) and not after(edge_t[:1], r)]
            near_cache = [_f(r, "fps") for r in steady if after(cache_t, r) and not after(edge_t, r)]
            quiet = [_f(r, "fps") for r in steady if not after(edge_t + cache_t, r)]
            lines += [f"- fps a regime: {_range(f_vals)}; secondi sotto il 90% dell'obiettivo: {low} "
                      f"({100 * low / len(steady):.0f}%)",
                      f"- fps nei {MESH_WINDOW_S:.0f} s dopo la prima mesh {where}: {_range(near_first)}; dopo le "
                      f"altre {where}: {_range(near_edge)}; dopo quelle dalla cache: {_range(near_cache)}; "
                      f"lontano dalle mesh: {_range(quiet)}",
                      f"- Frame scartati (Stale) a regime: {sum(int(_f(r, 'stale') or 0) for r in steady)}",
                      f"- Tempo dell'app per frame (App): {_range([_f(r, 'app_ms') for r in steady], '{:.1f}')} ms",
                      f"- Uso CPU / GPU: {_range([_f(r, 'cpu_util') for r in steady], '{:.2f}')} / "
                      f"{_range([_f(r, 'gpu_util') for r in steady], '{:.2f}')}",
                      f"- Temperatura massima: {max((_f(r, 'temp_c') or 0) for r in steady):.0f} °C"]
            if device_rows:  # the seconds in which the headset was generating a mesh, and the others
                gen = [r for r in steady if _generating(ses.spans, r)]
                rest = [r for r in steady if not _generating(ses.spans, r, 1.0)]
                lines += [f"- **Mentre il visore genera** ({len(gen)} s): fps {_range([_f(r, 'fps') for r in gen])}, "
                          f"tempo dell'app per frame {_range([_f(r, 'app_ms') for r in gen], '{:.1f}')} ms, uso CPU / "
                          f"GPU {_range([_f(r, 'cpu_util') for r in gen], '{:.2f}')} / "
                          f"{_range([_f(r, 'gpu_util') for r in gen], '{:.2f}')}, memoria libera "
                          f"{_range([_f(r, 'free_mb') for r in gen])} MB",
                          f"- Quando non genera ({len(rest)} s): fps {_range([_f(r, 'fps') for r in rest])}, memoria "
                          f"libera {_range([_f(r, 'free_mb') for r in rest])} MB"]
        lines.append("")
    return "\n".join(lines)


STARTUP_MAX_S = 15  # one sample per second; launches measured so far: 1-2 s


def split_startup(app_fps: list[dict], target: float) -> tuple[list[dict], list[dict]]:
    """Leading samples of the app's launch (black frames, system shell handing over, a first App time of minutes)
    up to the first second at >= 90% of the target with no stale frame, at most STARTUP_MAX_S samples: an app that
    starts generating at once on the headset (all_objects) never reaches the target until the end."""
    for i, r in enumerate(app_fps[:STARTUP_MAX_S]):
        if (_f(r, "fps") or 0) >= 0.9 * target and not (_f(r, "stale") or 0):
            return app_fps[:i], app_fps[i:]
    n = min(len(app_fps), STARTUP_MAX_S)
    return app_fps[:n], app_fps[n:]


def accuracy_lines(server: list[dict]) -> list[str]:
    """Meshes made by the server with their accuracy vs the original mesh, and the requests it gave up on."""
    ok = [r for r in server if r.get("status") == "ok" and r.get("object_id")]
    failed = [r for r in server if r.get("status", "ok") not in ("ok", "by headset")]
    if not ok and not failed:
        return []
    lines = ["## Mesh generate e accuratezza (dal server)", ""]
    together = [r for r in ok if _f(r, "batch_max") is not None]  # server --batch N: several generated at once
    if together:
        most = max(_f(r, "batch_max") for r in together)
        typical = _median([_f(r, "batch_mean") for r in together]) or most
        lines += [f"Il server genera più oggetti insieme (`--batch`): fino a {most:.0f} nello stesso passaggio del "
                  f"decoder, in media {typical:.1f} per oggetto (mediana). «Insieme» = quanti oggetti erano in "
                  "generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel "
                  "gruppo.", ""]
        paused = [_f(r, "paused_ms") / 1e3 for r in together if _f(r, "pauses")]
        if paused:
            lines += [f"Gli oggetti erano più dei posti: {len(paused)} su {len(together)} hanno lasciato il posto ad altri e ripreso "
                      f"dopo (`mesh_wrappers/turns.py`), {_median(paused):.1f} s in mediana e {max(paused):.1f} al massimo, "
                      "compresi in «Attesa».", ""]
    if ok:
        extra = (" Insieme | Attesa [s] |", "---|---|") if together else ("", "")
        lines += ["Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della "
                  "diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.", "",
                  "| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |"
                  + extra[0], "|---|---|---|---|---|---|---|---|" + extra[1]]
        for r in ok:
            cells = [r["object_id"], r.get("model", ""), r.get("triangles", ""),
                     f"{(_f(r, 'server_ms') or 0) / 1e3:.1f}"]
            cells += [f"{_f(r, k):.2f}" if _f(r, k) is not None else "–" for k in ("fscore", "precision", "recall")]
            cells.append(f"{_f(r, 'chamfer_l2'):.5f}" if _f(r, "chamfer_l2") is not None else "–")
            if together:
                cells += [f"{_f(r, 'batch_max'):.0f}" if _f(r, "batch_max") is not None else "–",
                          f"{(_f(r, 'queue_ms') or 0) / 1e3:.1f}"]
            lines.append("| " + " | ".join(cells) + " |")
        quality_ms = [_f(r, "quality_ms") for r in ok if _f(r, "quality_ms") is not None]
        if quality_ms:
            lines.append(f"\nIl calcolo dell'accuratezza è compreso nel tempo del server: {_range(quality_ms)} ms "
                         "per mesh (da togliere per la latenza della sola ricostruzione).")
        lines.append("")
    if failed:
        lines += ["Richieste non riuscite: " + "; ".join(
            f"{r.get('object_id') or '?'} ({r['status']}, dopo {(_f(r, 'server_ms') or 0) / 1e3:.1f} s)"
            for r in failed) + ".", ""]
    return lines


ENCODER_MODES = {"start": "sul visore, all'avvio (poi liberato)", "demand": "sul visore, a ogni richiesta",
                 "pc": "calcolato sul PC"}


def obj_triangles(path: Path):
    """The triangle soup of an OBJ written by the app (3 'v' lines per triangle)."""
    import numpy as np

    rows = [line.split()[1:4] for line in Path(path).read_text(encoding="utf-8").splitlines() if line.startswith("v ")]
    v = np.asarray(rows, dtype=np.float64)
    return v[: len(v) // 3 * 3].reshape(-1, 3, 3)


def obj_in_object_frame(path: Path) -> bool:
    """The app's OBJ is already in the object's frame (MeshAnything V2, FastMesh: its first line ends with 'frame object'), not
    in MeshPad's (files written before 29 November have no frame: MeshPad's)."""
    with Path(path).open(encoding="utf-8") as f:
        return f.readline().rstrip().endswith("frame object")


def ondevice_quality(folder: Path, scene: str) -> dict:
    """Accuracy of every mesh the app generated, computed here as the edge server does (triangles_to_mesh; MeshPad's
    meshes in the canonical frame, MeshAnything V2's as they are, already mapped to the cloud's frame; quality_metrics
    against data/scenes/<scene>/<id>_ref.npy): {mesh file name: metrics or None}."""
    return {path.name: object_quality(path, scene) for path in sorted((Path(folder) / "meshes").glob("*.obj"))}


def object_quality(path: Path, scene: str) -> Optional[dict]:
    """Accuracy of one OBJ the app generated (yyyyMMdd_HHmmss_<object>_a<attempt>.obj) against
    data/scenes/<scene>/<object>_ref.npy, or None without that reference or without triangles."""
    path = Path(path)
    root = Path(__file__).resolve().parents[1]
    oid = path.stem[16:].rsplit("_a", 1)[0]
    ref = root / "data" / "scenes" / scene / f"{oid}_ref.npy"
    if not ref.exists():
        return None
    import numpy as np

    if str(root / "models") not in sys.path:
        sys.path.insert(0, str(root / "models"))
    from mesh_wrappers.mesh_io import canonical, quality_metrics, triangles_to_mesh

    mesh = triangles_to_mesh(obj_triangles(path))
    if not obj_in_object_frame(path):
        mesh = canonical(mesh)
    return quality_metrics(mesh, np.load(ref)[:, :3]) if len(mesh.faces) else None  # as edge.server.load_references


def _it(v: Optional[float], fmt: str = "{:.1f}") -> str:
    return "–" if v is None else fmt.format(v).replace(".", ",")


def reserve_fps(ses) -> Optional[float]:
    """Median fps in the seconds in which the headset was generating by itself."""
    return _median([_f(r, "fps") for r in ses.steady if _generating(ses.spans, r)])


def is_split(session: dict) -> bool:
    """The edge only encoded the sketches: the headset generated every mesh (quest.py session --split)."""
    return bool((session.get("reserve") or {}).get("split"))


def all_objects(session: dict) -> bool:
    """The headset generated every object one after the other, in view or not (--all-objects: on the headset alone, or
    with the split)."""
    return bool((session.get("ondevice") or {}).get("all_objects") or
                is_split(session) and (session.get("reserve") or {}).get("all_objects"))


def reserve_lines(ses) -> list[str]:
    """The meshes the headset finished or made because the edge was lost, or full (reserve_events.csv)."""
    cfg, rows = ses.session.get("reserve") or {}, ses.reserve_rows
    split = is_split(ses.session)
    lines = ["## Codifica sull'Edge, decodifica sul visore" if split else "## Riserva sul visore", ""]
    if cfg:
        lines.append(f"- Decoder sul visore: {cfg.get('model')}, Sentis {str(cfg.get('backend', '?')).upper()}, "
                     f"{cfg.get('precision')}" + ("" if cfg.get("speculator", True) else ", senza speculatore")
                     + f", al più {_it(_f(cfg, 'frame_ms'), '{:.0f}')} ms per fotogramma; l'encoder resta sull'Edge")
    load = {r.get("part"): r for r in ses.device_load}
    if "decoder" in load:
        lines.append(f"- Caricato in {_it(_f(load['decoder'], 'seconds'))} s ({_f(load['decoder'], 'mb') or 0:.0f} MB) mentre "
                     "l'app disegna" + (f"; primo giro a vuoto {_it(_f(load['warm-up'], 'seconds'))} s" if "warm-up" in load else ""))
    got = [r for r in ses.device_load if r.get("part") == "condition"]
    if got:
        coded = [float(m.group(1)) / 1e3 for r in got for m in [re.search(r"in (\d+) ms", r.get("detail") or "")] if m]
        lines.append(f"- Codifiche ricevute dall'Edge: {len(got)} ({_f(got[0], 'mb') or 0:.1f} MB l'una), "
                     f"{_range([_f(r, 'seconds') or 0 for r in got], '{:.2f}')} s ciascuna"
                     + (f"; l'Edge le aveva calcolate in {_range(coded, '{:.1f}')} s" if coded else ""))
    off = ses.session.get("edge_off") or {}
    if off.get("off_pc") and ses.start:
        lines.append(f"- Edge spento dopo {off['off_pc'] - ses.start:.0f} s di sessione" +
                     (f", riacceso dopo altri {off['back_pc'] - off['off_pc']:.0f} s" if off.get("back_pc") else
                      " e non più riacceso"))
    if not rows:
        return lines + ["- Il visore non ha generato nessuna mesh.", ""] if split else lines + ["- Non è servita: l'Edge ha generato tutte le mesh.", ""]
    fps = reserve_fps(ses)
    if fps is not None:
        lines.append(f"- fps mentre il visore genera: mediana {fps:.0f}")
    lines += ["", "«Silenzio» = da quanto l'Edge non mandava più niente quando è stato dato per perso (o, pieno, "
              "da quanto l'oggetto era fermo); «Turno» = attesa degli altri "
              "oggetti (il visore ne fa uno alla volta); «Ripresa» = prefill e token ricevuti, fino ai primi token nuovi.", "",
              "| Oggetto | Token dall'Edge | Token del visore | Silenzio [s] | Turno [s] | Ripresa [s] | Resto [s] | "
              "Passaggio [ms] | Blocco massimo [ms] |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        seconds = [_it((_f(r, k) or 0) / 1e3) for k in ("silent_ms", "turn_ms", "restart_ms", "rest_ms")]
        lines.append("| " + " | ".join([r["object"], r["edge_tokens"], r["device_tokens"], *seconds,
                                        _it(_f(r, "step_ms_p50"), "{:.0f}"), _it(_f(r, "longest_hold_ms"))]) + " |")
    return lines + [""]


def engine_of(load: list[dict], part: str = "decoder") -> str:
    """What ran a part on the headset: our own GPU kernels (GpuDecoder, GpuEncoder; 23 Dec 2026) or Sentis."""
    details = [r.get("detail") or "" for r in load if r.get("part") == part]
    return "kernel nostri" if details and details[-1].endswith("kernels") else "Sentis"


def ran_on(cfg: dict, first: dict, key: str) -> Optional[str]:
    """backend or precision as asked for, or what the app chose when it was "auto" (its CSV rows say it)."""
    asked = cfg.get(key)
    return asked if asked and asked != "auto" else first.get(key) or asked


def ondevice_lines(folder: Path, session: dict, rows: list[dict], load: list[dict]) -> list[str]:
    """Meshes generated by the headset itself (ondevice_timings.csv): settings, loading, one row per attempt."""
    if not rows and not load:
        return []
    cfg = session.get("ondevice") or {}
    first = rows[0] if rows else {}
    lines = ["## Generazione sul visore (nessun server)", ""]
    model = cfg.get("model") or first.get("model") or (load[0].get("model") if load else None) or "?"
    points = model in ("meshanything", "fastmesh")  # from the points, no speculator, one attempt
    fastmesh = model == "fastmesh"
    mip = model == "meshinpainting"  # from the sketches, greedy, its speculator always on (spec_long)
    ran = first or (load[-1] if load else {})
    backend = (ran_on(cfg, ran, "backend") or "?").upper()
    lines.append(f"- {model}, {engine_of(load)} {backend}, pesi del decoder in {ran_on(cfg, ran, 'precision') or '?'}, "
                 f"encoder {ENCODER_MODES.get(cfg.get('encoder') or first.get('encoder'), '?')}, "
                 + ("ingresso: le nuvole degli oggetti (normali e 8192 punti come il server), "
                    + ("vertici campionati (temperatura 1,2, top-k 100, top-p 0,9), poi rifinitura e facce" if fastmesh
                       else "decodifica greedy")
                    if points else ("decodifica greedy, " if mip else "") + "speculatore "
                    f"{'sì' if str(cfg.get('speculator', first.get('speculator', '1'))).lower() in ('true', '1') else 'no'}")
                 + (f", limite {cfg['max_new_tokens']} token, rinuncia dopo {cfg['time_budget_s']:.0f} s"
                    if cfg.get("max_new_tokens") and cfg.get("time_budget_s") else "")
                 + (", lettura dalla GPU sincrona" if cfg.get("sync_readback") else "")
                 + (f", solo {', '.join(cfg['objects'])}" if cfg.get("objects") else ""))
    parts = {}
    for r in load:
        parts.setdefault(r.get("part", "?"), []).append(r)
    if parts:
        desc = []
        for part, label in (("encoder", "encoder" if not fastmesh else "due encoder"),
                            ("decoder", "decoder, rifinitura e rete delle facce" if fastmesh else
                             "decoder" if points else "decoder e speculatore"),
                            ("conditions", "token delle nuvole" if points else "token degli schizzi")):
            for r in parts.get(part, []):
                desc.append(f"{label} {_f(r, 'seconds') or 0:.1f} s ({_f(r, 'mb') or 0:.0f} MB)")
        enc = [_f(r, "seconds") for r in parts.get("encode", [])]
        if enc:
            desc.append(f"{'normali, punti e codifica delle nuvole' if points else 'codifica degli schizzi'} "
                        f"{_range(enc, '{:.1f}')} s ciascuno ({len(enc)})")
        for r in parts.get("kept", []):  # sketches the headset had encoded in an earlier run
            m = re.match(r"(\d+) of (\d+)", r.get("detail") or "")
            if m:
                desc.append(f"schizzi già codificati in un avvio precedente: {m.group(1)} su {m.group(2)}")
        normals = [float(m.group(1)) for r in parts.get("encode", [])
                   for m in [re.search(r"normals (\d+) ms", r.get("detail") or "")] if m]
        if normals:
            desc.append(f"di cui normali {_range(normals)} ms")
        ready = parts.get("ready", [])
        if ready:
            desc.append(f"pronto {_f(ready[-1], 'seconds') or 0:.1f} s dopo l'avvio")
        lines.append("- Caricamento: " + "; ".join(desc))
    quality = ondevice_quality(folder, cfg.get("scene") or "demo_room")
    if rows:
        lines += ["", ("Un tentativo per oggetto, come sul server." if fastmesh else
                       "Un tentativo per riga (greedy: uno per oggetto, come sul server)." if points or mip else
                       "Un tentativo per riga (una sequenza che non si decodifica viene ricampionata con il seme "
                       "successivo, come sul server).") + " F-score calcolato su questo PC dalla mesh scaricata dal "
                  "visore, come fa il server.", "",
                  "| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] "
                  "(mediana) | Triangoli | Esito | F-score | Totale [s] |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in rows:
            if r.get("shown") == "1":
                outcome = "mostrata"
            elif r.get("timed_out") == "1":
                outcome = "tempo scaduto"
            elif r.get("detokenize_error") == "1":
                outcome = "non decodificata"
            elif r.get("truncated") == "1":
                outcome = "troncata"
            else:
                outcome = "scartata"
            q = quality.get(r.get("mesh_file") or "")
            fs = f"{q['fscore@0.01']:.2f}" if q else "–"
            lines.append("| " + " | ".join([
                r.get("object", "?"), r.get("attempt", ""), r.get("tokens", ""), r.get("steps", ""),
                f"{_f(r, 'prefill_ms') or 0:.0f}", f"{(_f(r, 'decode_ms') or 0) / 1e3:.1f}", f"{_f(r, 'tokens_per_s') or 0:.1f}",
                f"{_f(r, 'step_ms_p50') or 0:.0f}", r.get("triangles", ""), outcome, fs,
                f"{(_f(r, 'total_ms') or 0) / 1e3:.1f}"]) + " |")
        tps = [_f(r, "tokens_per_s") for r in rows]
        rss = [_f(r, "rss_mb") for r in rows]
        lines += ["", f"- Velocità: {_range(tps, '{:.1f}')} token/s; memoria dell'app (RSS) {_range(rss)} MB"]
        if fastmesh:
            verts = [_f(r, "vertices") for r in rows if r.get("vertices")]
            refine = [_f(r, "refine_ms") for r in rows if r.get("refine_ms")]
            faces = [_f(r, "faces_ms") for r in rows if r.get("faces_ms")]
            if verts:
                lines.append(f"- FastMesh dopo il decoder: {_range(verts)} vertici generati, rifinitura {_range(refine)} ms, "
                             f"rete delle facce e triangoli {_range(faces)} ms")
    lines.append("")
    return lines


def write_report(folder: Path) -> Path:
    out = Path(folder) / "summary.md"
    out.write_text(summarize(folder), encoding="utf-8")
    (Path(folder) / "summary.json").write_text(json.dumps(session_data(folder), indent=1, ensure_ascii=False),
                                               encoding="utf-8")
    return out


def set_label(folder: Path, label: str) -> None:
    """Names (or renames) a saved session: session.json and both summaries."""
    path = Path(folder) / "session.json"
    session = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    session["label"] = label.strip()
    path.write_text(json.dumps(session, indent=2), encoding="utf-8")
    write_report(folder)


def _int(row: Optional[dict], key: str) -> Optional[int]:
    v = _f(row or {}, key)
    return int(v) if v is not None else None


def session_data(folder: Path) -> dict:
    """The numbers of summary.md as data (summary.json), for EdgeControl's Results page: what ran where, and one entry
    per object in the order the meshes arrived."""
    s = _load(folder)
    cfg = s.session.get("ondevice") or {}
    first = s.device_rows[0] if s.device_rows else {}
    on_headset = not s.reserve and (s.link == "device" or bool(s.device_rows))
    objects = []
    if on_headset:
        scene = cfg.get("scene") or "demo_room"
        last = {}  # an object asked again (MeshPad's attempts): its last attempt
        for r in sorted(s.device_rows, key=lambda r: s.clocks.app(r["timestamp"])):
            last[r["object"]] = r
        for r in sorted(last.values(), key=lambda r: s.clocks.app(r["timestamp"])):
            name = r.get("mesh_file") or ""
            path = s.folder / "meshes" / name
            q = object_quality(path, scene) if name and path.exists() else None
            objects.append({"id": r["object"], "seconds": (_f(r, "total_ms") or 0) / 1e3, "first_s": None,
                            "tokens": _int(r, "tokens"),
                            "steps": _int(r, "steps"), "step_ms": _f(r, "step_ms_p50"),
                            "triangles": _int(r, "triangles"), "fscore": q["fscore@0.01"] if q else None,
                            "mesh": f"meshes/{name}" if name and path.exists() else None})
        model = cfg.get("model") or first.get("model")
        backend, precision = ran_on(cfg, first, "backend"), ran_on(cfg, first, "precision")
    else:
        matched = match_server_rows(s.app, s.server, s.offset, clocks=s.clocks) if s.offset is not None else []
        models = [m.get("model") for m in matched if m and m.get("model")]
        for a, m in zip(s.app, matched):
            if m is None or m.get("status") != "ok":
                continue
            name = m.get("mesh_file") or ""
            piece = first_piece_ms(a)
            objects.append({"id": m.get("object_id") or a.get("label"), "by": "edge", "at": s.clocks.app(a["timestamp"]),
                            "seconds": (_f(a, "total_ms") or 0) / 1e3,
                            "first_s": piece / 1e3 if piece is not None else None,
                            "tokens": _int(m, "tokens"), "steps": _int(m, "decode_steps"), "step_ms": None,
                            "triangles": _int(m, "triangles"), "fscore": _f(m, "fscore"),
                            "mesh": f"meshes/{name}" if name else None,
                            **({"shared": True} if m.get("made_for") else {})})  # generated for another request
        model = statistics.mode(models) if models else None
        backend = precision = None
        for r in s.reserve_rows:
            made = next((d for d in reversed(s.device_rows) if d["object"] == r["object"]), {})
            event = next((e for e in reversed(s.events) if e["object"] == r["object"] and e.get("source") in ("reserve", "help")), {})
            name = made.get("mesh_file") or ""
            path = s.folder / "meshes" / name
            q = object_quality(path, "demo_room") if name and path.exists() else None
            objects.append({"id": r["object"], "by": "help" if r.get("reason") == "full" else "reserve", "at": s.clocks.app(r["timestamp"]),
                            "edge_tokens": _int(r, "edge_tokens"),
                            "seconds": (_f(event, "visible_to_mesh_ms") or _f(made, "total_ms") or 0) / 1e3,
                            "first_s": (_f(event, "visible_to_first_ms") or 0) / 1e3 if event else None,
                            "tokens": _int(made, "tokens"), "steps": _int(made, "steps"), "step_ms": _f(r, "step_ms_p50"),
                            # the mesh shown: the headset's own count has the repeated triangles it leaves out
                            "triangles": _int(event, "triangles") or _int(made, "triangles"),
                            "fscore": q["fscore@0.01"] if q else None,
                            "mesh": f"meshes/{name}" if name and path.exists() else None})
        objects.sort(key=lambda o: o["at"])
        for o in objects:
            del o["at"]
        if model is None and s.reserve:
            model = (s.session.get("reserve") or {}).get("model")
    ready = [r for r in s.device_load if r.get("part") == "ready"]
    if on_headset and s.steady:
        generating = _median([_f(r, "fps") for r in s.steady if _generating(s.spans, r)])
        idle = _median([_f(r, "fps") for r in s.steady if not _generating(s.spans, r, 1.0)])
    else:
        generating, idle = None, _median([_f(r, "fps") for r in s.steady if not (s.reserve and _generating(s.spans, r, 1.0))])
    reserve = None
    if s.reserve:
        lost = [r for r in s.reserve_rows if r.get("reason") != "full"]
        began = [r for r in lost if (_int(r, "edge_tokens") or 0) > 0]
        restart = _median([_f(r, "restart_ms") for r in began])
        reserve = {"split": is_split(s.session), "finished": len(began), "made": len(lost) - len(began), "helped": len(s.reserve_rows) - len(lost),
                   "restart_s": restart / 1e3 if restart is not None else None, "fps_median": reserve_fps(s)}
    return {"session": s.folder.name, "label": s.session.get("label") or "", "headset": s.session.get("headset"),
            "link": s.link, "where": "headset" if on_headset else "edge", "model": model,
            "backend": backend, "precision": precision,
            "started": dt.datetime.fromtimestamp(s.start).isoformat(timespec="seconds") if s.start else None,
            "duration_s": (s.end - s.start) if s.start and s.end else None,
            "ready_s": _f(ready[-1], "seconds") if ready else None,
            "first_s": _median([o["first_s"] for o in objects]),  # the first piece of the meshes the Edge streamed
            "app_rss_mb": _median([_f(r, "rss_mb") for r in s.device_rows]),
            "job_threads": (s.session.get("app") or {}).get("job_threads"),
            "fps": {"generating_median": generating, "idle_median": idle}, "reserve": reserve, "simulated": shared_edge(s),
            "objects": objects}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+", type=Path)
    ap.add_argument("--print", action="store_true", help="also print the summary")
    ap.add_argument("--label", default=None, help="name (or rename) these sessions")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # Windows console (cp1252)
    for folder in args.folders:
        if not folder.is_dir():
            print(f"not a folder: {folder}", file=sys.stderr)
            return 1
        if args.label is not None:
            set_label(folder, args.label)
        out = write_report(folder)
        print(f"written {out}")
        if args.print:
            print(out.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
