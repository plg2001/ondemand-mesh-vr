"""Tables for Claudia: every model's performance on the Edge and on the Quest 2, with the sketch encoding separated from
the decoding for MeshPad and MeshInPainting.

Three tables (and one per object for the two sketch models):
- Edge: the server on this PC (GeForce GT 1030, PyTorch) with MeshPad / MeshInPainting, the six sketches sent one at
  a time (benchmarks/results/edge_stadi_20261210/, the server's log with encoder, prefill and decoding per object), plus
  the network and app time measured in the Wi-Fi sessions with the headset (app round trip minus server time);
- headset: the sessions on the Quest 2 (Sentis, CPU and GPU), cut to their own time window as quest_report does:
  encoding of the sketches / clouds at start (ondevice_load.csv), prefill / decoding / speculator per object
  (ondevice_timings.csv), fps, temperature, CPU and GPU use, free memory (fps.csv, VrApi), F-score from the saved meshes;
- summary: time per object in the three places and the F-score.

    python -m benchmarks.claudia_tables            # -> docs/tabella_claudia.md and docs/incontro/tabelle_claudia.tex
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.quest_report import _generating, _load, ondevice_quality  # noqa: E402
from benchmarks.thesis_table import NAMES, OBJECTS, run_data  # noqa: E402

QUEST = ROOT / "benchmarks" / "results" / "quest"
EDGE_STAGES = ROOT / "benchmarks" / "results" / "edge_stadi_20261210"

# model, Edge stage log, Wi-Fi session with the headset (network time)
EDGE = (("MeshPad", "meshpad", "20261126_111010_wifi"),
        ("MeshInPainting", "meshinpainting", "20261203_162048_wifi"))
# model, compute, session on the headset
HEADSET = (("MeshPad", "CPU fp32", "20261204_165340_device"),
           ("MeshPad", "GPU fp32", "20261204_173014_device"),
           ("MeshInPainting", "CPU fp32", "20261204_152416_device"),
           ("MeshInPainting", "GPU fp32", "20261204_170827_device"),
           ("FastMesh", "CPU fp32", "20261204_161423_device"),
           ("MeshAnything V2", "CPU fp32", "20261130_113012_device"))


def f(row: dict, key: str) -> float | None:
    try:
        return float(row.get(key) or "")
    except ValueError:
        return None


def med(values) -> float | None:
    v = [x for x in values if x is not None]
    return statistics.median(v) if v else None


def mean(values) -> float | None:
    v = [x for x in values if x is not None]
    return statistics.mean(v) if v else None


def num(v, digits=1, none="–") -> str:
    return none if v is None else f"{v:.{digits}f}".replace(".", ",")


def rng(values, digits=1) -> str:
    v = [x for x in values if x is not None]
    if not v:
        return "–"
    lo, hi = min(v), max(v)
    return num(lo, digits) if abs(hi - lo) < 10 ** -digits else f"{num(lo, digits)}–{num(hi, digits)}"


# ----------------------------------------------------------------------------- data
def edge_data(model: str, key: str, session: str) -> dict:
    rows = [r for r in csv.DictReader((EDGE_STAGES / f"edge_requests_{key}.csv").open(encoding="utf-8"))
            if r["status"] == "ok" and r["object_id"] in OBJECTS]
    objects = {}
    for r in rows:
        dec, steps, tokens = f(r, "decode_ms"), f(r, "decode_steps"), f(r, "tokens")
        objects[r["object_id"]] = {
            "encode": f(r, "encoder_ms") / 1e3, "prefill": f(r, "prefill_ms") / 1e3, "decode": dec / 1e3,
            "server": f(r, "server_ms") / 1e3, "tokens": tokens, "steps": steps, "f": f(r, "fscore"),
            "step_ms": dec / steps if steps else None, "tok_s": tokens / (dec / 1e3) if tokens and dec else None}
    # in the Wi-Fi session with the headset: the network time and the loading of the mesh in the app (its own
    # timings, edge_timings.csv), and everything the app adds to the server's time (round trip minus server)
    app = [r for r in _load(QUEST / session).app if r.get("label") in OBJECTS]
    net = med(f(r, "network_ms") for r in app)
    load = med(f(r, "load_ms") for r in app)
    extra = med((f(r, "total_ms") or 0) - (f(r, "server_ms") or 0) for r in app) or 0
    for o in objects.values():
        o["total"] = o["server"] + extra / 1e3
    return {"model": model, "objects": objects, "network": net, "load": load, "session": session}


def headset_data(model: str, compute: str, session: str) -> dict:
    s = _load(QUEST / session)
    quality = ondevice_quality(s.folder, "demo_room")
    last = {}
    for r in s.device_rows:  # the last attempt of each object
        last[r["object"]] = r
    objects = {}
    for oid, r in last.items():
        q = quality.get(r.get("mesh_file") or "")
        dec, steps, tokens = f(r, "decode_ms"), f(r, "steps"), f(r, "tokens")
        objects[oid] = {"prefill": (f(r, "prefill_ms") or 0) / 1e3, "decode": (dec or 0) / 1e3,
                        "spec": (f(r, "speculator_ms") or 0) / 1e3, "total": (f(r, "total_ms") or 0) / 1e3,
                        "tokens": tokens, "steps": steps, "step_ms": f(r, "step_ms_p50"),
                        "tok_s": f(r, "tokens_per_s"), "rss": f(r, "rss_mb"),
                        "f": q["fscore@0.01"] if q else None}
    encode = [f(r, "seconds") for r in s.device_load if r.get("part") == "encode"]
    for r in s.device_load:  # each object's encoding at start (its sketch or cloud)
        if r.get("part") == "encode" and r.get("object") in objects:
            objects[r["object"]]["encode"] = f(r, "seconds")
    ready = [f(r, "seconds") for r in s.device_load if r.get("part") == "ready"]
    gen = [r for r in s.app_fps if _generating(s.spans, r)]
    done = max((b for _, b in s.spans), default=None)  # at rest: after the last mesh, the headset only draws
    idle = [r for r in s.app_fps if done is not None and float(r["headset_time"]) > done + 2]
    temps = [f(r, "temp_c") for r in s.app_fps if f(r, "temp_c")]
    return {"model": model, "compute": compute, "session": session, "objects": objects,
            "encode": med(encode), "encode_n": len(encode), "ready": ready[-1] if ready else None,
            "fps_gen": med(f(r, "fps") for r in gen), "fps_idle": med(f(r, "fps") for r in idle),
            "cpu": med(f(r, "cpu_util") for r in gen), "gpu": med(f(r, "gpu_util") for r in gen),
            "temp_start": temps[0] if temps else None, "temp_max": max(temps) if temps else None,
            "free_min": min((f(r, "free_mb") for r in gen if f(r, "free_mb")), default=None),
            "rss": max((o["rss"] for o in objects.values() if o["rss"]), default=None)}


# ----------------------------------------------------------------------------- tables
def tables(edge: list[dict], headset: list[dict]) -> dict[str, tuple[list[str], list[list[str]]]]:
    t = {}
    t["edge"] = (["Modello", "Encoding [s]", "Prefill [s]", "Decoding [s]", "Passo [ms]", "Token/s", "Server [s]",
                  "Rete [ms]", "Carica mesh [ms]", "Totale [s]", "F medio"],
                 [[e["model"],
                   rng([o["encode"] for o in e["objects"].values()]),
                   rng([o["prefill"] for o in e["objects"].values()], 2),
                   rng([o["decode"] for o in e["objects"].values()]),
                   num(med(o["step_ms"] for o in e["objects"].values()), 0),
                   num(med(o["tok_s"] for o in e["objects"].values())),
                   rng([o["server"] for o in e["objects"].values()]),
                   num(e["network"], 0), num(e["load"], 0),
                   rng([o["total"] for o in e["objects"].values()]),
                   num(mean(o["f"] for o in e["objects"].values()), 2)] for e in edge])
    t["headset"] = (["Modello", "Calcolo", "Encoding [s]", "Prefill [s]", "Decoding [s]", "Specul.",
                     "Passo [ms]", "Token/s", "Totale [s]", "fps gen. / riposo", "CPU / GPU",
                     "Temp. [°C]", "App [GB]", "Libera [MB]", "F medio"],
                    [[h["model"], h["compute"],
                      num(h["encode"]) + ("" if h["encode_n"] >= 1 else ""),
                      rng([o["prefill"] for o in h["objects"].values()]),
                      rng([o["decode"] for o in h["objects"].values()]),
                      (num(100 * sum(o["spec"] for o in h["objects"].values()) /
                           max(1e-9, sum(o["decode"] for o in h["objects"].values())), 0) + " %")
                      if any(o["spec"] for o in h["objects"].values()) else "–",
                      num(med(o["step_ms"] for o in h["objects"].values()), 0),
                      num(med(o["tok_s"] for o in h["objects"].values())),
                      rng([o["total"] for o in h["objects"].values()]),
                      f"{num(h['fps_gen'], 0)} / {num(h['fps_idle'], 0)}",
                      f"{num(100 * h['cpu'], 0) if h['cpu'] is not None else '–'} / "
                      f"{num(100 * h['gpu'], 0) if h['gpu'] is not None else '–'} %",
                      f"{num(h['temp_start'], 0)} → {num(h['temp_max'], 0)}",
                      num(h["rss"] / 1024 if h["rss"] else None),
                      num(h["free_min"], 0),
                      num(mean(o["f"] for o in h["objects"].values()), 2)] for h in headset])
    models = ["MeshPad", "MeshInPainting", "FastMesh", "MeshAnything V2"]
    rows = []
    for m in models:
        e = next((x for x in edge if x["model"] == m), None)
        cpu = next((x for x in headset if x["model"] == m and x["compute"].startswith("CPU")), None)
        gpu = next((x for x in headset if x["model"] == m and x["compute"].startswith("GPU")), None)
        cell = lambda d: rng([o["total"] for o in d["objects"].values()]) if d else "–"  # noqa: E731
        fsc = mean(o["f"] for d in (e, cpu, gpu) if d for o in d["objects"].values())
        fps = lambda d: num(d["fps_gen"], 0) if d else "–"  # noqa: E731
        rows.append([m, cell(e), cell(cpu), cell(gpu), f"{fps(cpu)} / {fps(gpu)}", num(fsc, 2)])
    t["summary"] = (["Modello", "Edge [s]", "Visore CPU [s]", "Visore GPU [s]", "fps visore CPU / GPU", "F medio"], rows)
    # per object, the two sketch models: encoding and decoding in the three places
    head = ["Oggetto"]
    for m in ("MeshPad", "MeshInPainting"):
        head += [f"{m} Edge", f"{m} CPU", f"{m} GPU"]
    per = []
    for oid in OBJECTS:
        row = [NAMES[oid]]
        for m in ("MeshPad", "MeshInPainting"):
            e = next(x for x in edge if x["model"] == m)["objects"].get(oid)
            row.append(f"{num(e['encode'])} + {num(e['decode'])}" if e else "–")
            for c in ("CPU", "GPU"):
                h = next((x for x in headset if x["model"] == m and x["compute"].startswith(c)), None)
                o = h["objects"].get(oid) if h else None
                row.append(f"{num(o.get('encode'))} + {num(o['decode'])}" if o else "–")
        per.append(row)
    t["objects"] = (head, per)
    return t


NOTES = {
    "edge": [
        "Edge = il server su questo PC (GeForce GT 1030, 2 GB, PyTorch), i sei schizzi mandati uno alla volta il 10 "
        "dicembre; MeshPad con il seme 0 (le stesse mesh della sessione del 26 novembre), MeshInPainting greedy.",
        "Encoding = l'encoder RADIO su uno schizzo. Su questo PC gira sulla CPU (la GT 1030 ha meno dei 6 GB che "
        "servono): su una GPU vera sarebbe molto più veloce.",
        "Prefill = il primo passaggio del decoder sullo schizzo codificato; decoding = tutti gli altri (per "
        "MeshInPainting comprende lo speculatore). Passo = decoding / passi; token/s = token / decoding.",
        "Rete e carica mesh = misurati dall'app nelle sessioni Wi-Fi con il visore (MeshPad 26 novembre, "
        "MeshInPainting 3 dicembre), mediana sui sei oggetti. Totale = server + quello che l'app aggiunge (rete, "
        "caricamento, attese), mediana.",
        "FastMesh e MeshAnything V2 non sono in tabella: sulla GT 1030 non sono rappresentativi (FastMesh non sta nei "
        "2 GB; MeshAnything V2 supera i 5 minuti quasi su ogni forma). Vanno misurati su una GPU più grande.",
    ],
    "headset": [
        "Visore = Quest 2, l'app genera da sola con Unity Sentis (fp32), sessioni del 4 dicembre (MeshAnything V2: "
        "30 novembre, solo la scatola). Sei oggetti per sessione.",
        "Encoding = all'avvio, per ogni schizzo (MeshPad, MeshInPainting) o nuvola (FastMesh, MeshAnything V2: stima "
        "delle normali compresa), mediana; poi l'encoder viene liberato.",
        "Specul. = la parte del decoding spesa nello speculatore (MeshPad, MeshInPainting); App = memoria massima dell'app (RSS); Libera = memoria libera del visore più bassa mentre genera.",
        "fps = mediana mentre genera e a riposo, cioè dopo l'ultima mesh (obiettivo 72); CPU / GPU = uso mediano mentre genera; temperatura = "
        "all'inizio della sessione e massima (VrApi); memoria app = la massima (RSS); libera min = la memoria libera "
        "del visore più bassa mentre genera.",
        "F = F-score all'1% della diagonale contro la mesh originale, calcolato dalle mesh salvate dal visore.",
    ],
    "summary": [
        "Tempo per oggetto, min–max sui sei oggetti: Edge = server + rete e app (tabella 1), visore = generazione "
        "(tabella 2; gli schizzi sono codificati all'avvio).",
        "F medio sui posti in cui il modello è stato misurato: le mesh sono le stesse (MeshInPainting greedy, MeshPad "
        "con lo stesso seme cambia solo dove fp16 e fp32 campionano in modo diverso).",
    ],
    "objects": [
        "Secondi, encoding + decoding. Edge = sulla GT 1030, a ogni richiesta; visore CPU / GPU = Quest 2: l'encoding "
        "dello schizzo si fa all'avvio dell'app per tutti gli oggetti, il decoding quando l'oggetto è chiesto.",
    ],
}
TITLES = {"edge": "1. Edge (server su questo PC)", "headset": "2. Visore (Quest 2, senza server)",
          "summary": "3. Riassunto: tempo per oggetto", "objects": "Per oggetto: MeshPad e MeshInPainting"}


def markdown(t) -> str:
    out = ["# Tabelle per Claudia: prestazioni sull'Edge e sul visore", "",
           "Generate da `python -m benchmarks.claudia_tables` (non modificarle a mano). Oggetti: i sei della scena "
           "`demo_room` (scatola, lampada, tavolo, panca, libreria, sedia).", ""]
    for key in ("edge", "headset", "summary", "objects"):
        head, rows = t[key]
        out += [f"## {TITLES[key]}", "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        out += ["| " + " | ".join(r) + " |" for r in rows]
        out += [""] + [f"- {n}" for n in NOTES[key]] + [""]
    return "\n".join(out)


def latex(t) -> str:
    def esc(s: str) -> str:
        return s.replace("%", r"\%").replace("&", r"\&").replace("→", r"$\to$").replace("–", "--")
    out = []
    for key in ("edge", "headset", "summary", "objects"):
        head, rows = t[key]
        size = r"\scriptsize\setlength{\tabcolsep}{2.6pt}" if key == "headset" else r"\footnotesize\setlength{\tabcolsep}{3.5pt}"
        out += [rf"\section*{{{esc(TITLES[key])}}}", r"\begin{center}" + size,
                r"\begin{tabular}{" + "l" * (2 if key == "headset" else 1) + "c" * (len(head) - (2 if key == "headset" else 1)) + "}",
                r"\toprule", " & ".join(rf"\textbf{{{esc(h)}}}" for h in head) + r" \\", r"\midrule"]
        out += [" & ".join(esc(c) for c in r) + r" \\" for r in rows]
        out += [r"\bottomrule", r"\end{tabular}", r"\end{center}", r"\begin{itemize}\footnotesize"]
        out += [rf"\item {esc(n)}" for n in NOTES[key]] + [r"\end{itemize}"]
    return "\n".join(out)


def numeric(edge: list[dict], headset: list[dict]) -> dict:
    """The same tables as numbers (min and max in their own columns), for a spreadsheet (benchmarks/claudia_xlsx.py)."""
    def lo(v):
        v = [x for x in v if x is not None]
        return round(min(v), 3) if v else None

    def hi(v):
        v = [x for x in v if x is not None]
        return round(max(v), 3) if v else None

    def r(x, d=3):
        return None if x is None else round(x, d)

    out = {}
    head = ["Modello", "Encoding min [s]", "Encoding max [s]", "Prefill min [s]", "Prefill max [s]", "Decoding min [s]",
            "Decoding max [s]", "Passo [ms]", "Token/s", "Server min [s]", "Server max [s]", "Rete [ms]",
            "Carica mesh [ms]", "Totale min [s]", "Totale max [s]", "F medio"]
    rows = []
    for e in edge:
        o = list(e["objects"].values())
        rows.append([e["model"], lo(x["encode"] for x in o), hi(x["encode"] for x in o), lo(x["prefill"] for x in o),
                     hi(x["prefill"] for x in o), lo(x["decode"] for x in o), hi(x["decode"] for x in o),
                     r(med(x["step_ms"] for x in o), 1), r(med(x["tok_s"] for x in o), 2), lo(x["server"] for x in o),
                     hi(x["server"] for x in o), r(e["network"], 1), r(e["load"], 1), lo(x["total"] for x in o),
                     hi(x["total"] for x in o), r(mean(x["f"] for x in o))])
    out["Edge"] = (head, rows, NOTES["edge"])
    head = ["Modello", "Calcolo", "Encoding [s]", "Prefill min [s]", "Prefill max [s]", "Decoding min [s]",
            "Decoding max [s]", "Speculatore [% del decoding]", "Passo [ms]", "Token/s", "Totale min [s]",
            "Totale max [s]", "fps mentre genera", "fps a riposo", "CPU [%]", "GPU [%]", "Temperatura inizio [°C]",
            "Temperatura max [°C]", "Memoria app [MB]", "Memoria libera min [MB]", "F medio"]
    rows = []
    for h in headset:
        o = list(h["objects"].values())
        dec = sum(x["decode"] for x in o)
        spec = sum(x["spec"] for x in o)
        rows.append([h["model"], h["compute"], r(h["encode"]), lo(x["prefill"] for x in o), hi(x["prefill"] for x in o),
                     lo(x["decode"] for x in o), hi(x["decode"] for x in o), r(100 * spec / dec, 1) if spec else None,
                     r(med(x["step_ms"] for x in o), 1), r(med(x["tok_s"] for x in o), 2), lo(x["total"] for x in o),
                     hi(x["total"] for x in o), r(h["fps_gen"], 1), r(h["fps_idle"], 1),
                     r(100 * h["cpu"], 1) if h["cpu"] is not None else None,
                     r(100 * h["gpu"], 1) if h["gpu"] is not None else None, r(h["temp_start"], 1),
                     r(h["temp_max"], 1), r(h["rss"], 0), r(h["free_min"], 0), r(mean(x["f"] for x in o))])
    out["Visore"] = (head, rows, NOTES["headset"])
    head = ["Modello", "Edge min [s]", "Edge max [s]", "Visore CPU min [s]", "Visore CPU max [s]", "Visore GPU min [s]",
            "Visore GPU max [s]", "fps visore CPU", "fps visore GPU", "F medio"]
    rows = []
    for m in ("MeshPad", "MeshInPainting", "FastMesh", "MeshAnything V2"):
        e = next((x for x in edge if x["model"] == m), None)
        cpu = next((x for x in headset if x["model"] == m and x["compute"].startswith("CPU")), None)
        gpu = next((x for x in headset if x["model"] == m and x["compute"].startswith("GPU")), None)
        cells = []
        for d in (e, cpu, gpu):
            o = list(d["objects"].values()) if d else []
            cells += [lo(x["total"] for x in o), hi(x["total"] for x in o)]
        rows.append([m] + cells + [r(cpu["fps_gen"], 1) if cpu else None, r(gpu["fps_gen"], 1) if gpu else None,
                                   r(mean(x["f"] for d in (e, cpu, gpu) if d for x in d["objects"].values()))])
    out["Riassunto"] = (head, rows, NOTES["summary"])
    head = ["Oggetto"]
    for m in ("MeshPad", "MeshInPainting"):
        for place in ("Edge", "visore CPU", "visore GPU"):
            head += [f"{m} {place} encoding [s]", f"{m} {place} decoding [s]"]
    rows = []
    for oid in OBJECTS:
        row = [NAMES[oid]]
        for m in ("MeshPad", "MeshInPainting"):
            places = [next(x for x in edge if x["model"] == m)] + \
                [next((x for x in headset if x["model"] == m and x["compute"].startswith(c)), None) for c in ("CPU", "GPU")]
            for d in places:
                o = d["objects"].get(oid) if d else None
                row += [r(o.get("encode")) if o else None, r(o["decode"]) if o else None]
        rows.append(row)
    out["Per oggetto"] = (head, rows, NOTES["objects"])
    return out


def main(argv=None) -> int:
    import json

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "tabella_claudia.md")
    ap.add_argument("--tex", type=Path, default=ROOT / "docs" / "incontro" / "tabelle_claudia.tex")
    ap.add_argument("--json", type=Path, default=ROOT / "docs" / "incontro" / "tabelle_claudia.json",
                    help="the numbers, for benchmarks/claudia_xlsx.py")
    args = ap.parse_args(argv)
    edge = [edge_data(*e) for e in EDGE]
    headset = [headset_data(*h) for h in HEADSET]
    t = tables(edge, headset)
    args.out.write_text(markdown(t), encoding="utf-8")
    args.tex.parent.mkdir(parents=True, exist_ok=True)
    args.tex.write_text(latex(t), encoding="utf-8")
    args.json.write_text(json.dumps(numeric(edge, headset), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"written {args.out}, {args.tex} and {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
