"""The thesis table: each sketch/point model where it was run on the Quest 2 (Edge server on the GT 1030 over Wi-Fi,
or the headset itself with Sentis on its CPU or GPU), from the measured sessions in benchmarks/results/quest/.

Every number comes from the session folders, filtered to the session's own time window as quest_report does (the
app's CSVs are cumulative):
- time per object = the app's round trip (ondemand_events.csv, the first mesh of each object, not from the cache):
  for the Edge the request until the .glb arrives (sketch encoding included), on the headset the generation (the
  sketches were encoded at start);
- first piece = the app's (edge_timings.csv first_ms) for the meshes the Edge streamed while it generated them; the
  column is there only when a session of RUNS has it;
- F-score = the server's (Edge) or computed here from the OBJ the headset saved (quest_report.ondevice_quality);
- step, tokens/s, ready time, memory and fps are the summaries' own (summary.md, written by quest_report).

    python -m benchmarks.thesis_table                 # -> docs/tabella_tesi.md
"""
from __future__ import annotations

import argparse
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.quest_report import (_read_csv, _session_offset, clocks_of, first_piece_ms,  # noqa: E402
                                     ondevice_quality)

QUEST = ROOT / "benchmarks" / "results" / "quest"
OBJECTS = ("box_01", "lamp_01", "table_01", "bench_01", "bookcase_01", "chair_01")
NAMES = {"box_01": "scatola", "lamp_01": "lampada", "table_01": "tavolo", "bench_01": "panca",
         "bookcase_01": "libreria", "chair_01": "sedia"}

# (model, place, session folder): the latest complete session of each combination
RUNS = (
    ("MeshPad", "Edge", "20261126_111010_wifi"),
    ("MeshPad", "Quest CPU fp32", "20261204_165340_device"),
    ("MeshPad", "Quest GPU fp32", "20261204_173014_device"),
    ("MeshPad", "Quest GPU fp16", "20261125_111956_device"),
    ("MeshInPainting", "Edge", "20261203_162048_wifi"),
    ("MeshInPainting", "Quest CPU fp32", "20261204_152416_device"),
    ("MeshInPainting", "Quest GPU fp32", "20261204_170827_device"),
    ("MeshAnything V2", "Edge", "20261111_160430_wifi"),
    ("MeshAnything V2", "Quest CPU fp32", "20261130_113012_device"),
    ("FastMesh", "Quest CPU fp32", "20261204_161423_device"),
)


def _in_session(folder: Path, rows: list[dict]) -> list[dict]:
    import json

    session = json.loads((folder / "session.json").read_text(encoding="utf-8"))
    start, end, offset = session.get("started_pc"), session.get("ended_pc"), _session_offset(session)
    if not (start and end and offset is not None):
        return rows
    clocks = clocks_of(session)
    return [r for r in rows if start + offset <= clocks.app(r["timestamp"]) <= end + offset + 5]


def _num(pattern: str, text: str) -> float | None:
    m = re.search(pattern, text)
    return float(m.group(1)) if m else None


def run_data(folder: Path) -> dict:
    """Per object: time [s] and F-score; and the session's summary numbers."""
    events = [e for e in _in_session(folder, _read_csv(folder / "ondemand_events.csv")) if e.get("source") != "cache"]
    objects: dict[str, dict] = {}
    for e in events:
        if e["object"] in OBJECTS:  # the six objects every session shares (MeshInPainting's Edge run had twelve)
            objects.setdefault(e["object"], {"s": float(e["round_trip_ms"]) / 1e3})
    device = folder.name.endswith("_device")
    if device:
        quality = ondevice_quality(folder, "demo_room")
        for r in _in_session(folder, _read_csv(folder / "ondevice_timings.csv")):
            q = quality.get(r.get("mesh_file"))
            if r["object"] in objects and q and "f" not in objects[r["object"]]:
                objects[r["object"]].update(f=q["fscore@0.01"], tokens=int(r["tokens"]))
    else:
        for r in _read_csv(folder / "edge_requests.csv"):
            if r["status"] != "ok" or r["object_id"] not in objects or "step" in objects[r["object_id"]]:
                continue
            o = objects[r["object_id"]]
            if r.get("fscore"):
                o["f"] = float(r["fscore"])
            o["step"] = None  # the server's inference_ms also holds the sketch's encoding: no step time from it
        for r in _in_session(folder, _read_csv(folder / "edge_timings.csv")):
            piece = first_piece_ms(r)
            if r.get("source") == "on-demand" and r["label"] in objects and piece is not None:
                objects[r["label"]].setdefault("first", piece / 1e3)
    summary = (folder / "summary.md").read_text(encoding="utf-8")
    gen = re.search(r"\*\*Mentre il visore genera\*\*[^\n]*", summary)
    return {
        "objects": objects,
        "device": device,
        "step_ms": _num(r"\| (\d+(?:\.\d+)?) \| \d+ \| mostrata", summary) if device else None,
        "steps": [float(x) for x in re.findall(r"\| (\d+(?:\.\d+)?) \| \d+ \| (?:mostrata|non mostrata)", summary)]
        if device else [],
        "tok_s": _num(r"Velocità: (?:mediana )?(\d+(?:\.\d+)?)", summary),
        "ready_s": _num(r"pronto (\d+(?:\.\d+)?) s dopo l'avvio", summary),
        "rss_mb": _num(r"memoria dell'app \(RSS\) (?:mediana )?(\d+)", summary),
        "fps": _num(r"fps mediana (\d+)", gen.group(0)) if gen else _num(r"fps a regime: mediana (\d+)", summary),
    }


def fmt(v, spec="{:.1f}", none="–") -> str:
    return none if v is None else spec.format(v).replace(".", ",")


def build() -> str:
    data = {(m, p): run_data(QUEST / f) for m, p, f in RUNS}
    streamed = any("first" in o for d in data.values() for o in d["objects"].values())
    out = ["# Tabella per la tesi: Edge contro visore", "",
           "Generata da `python -m benchmarks.thesis_table` dalle sessioni in `benchmarks/results/quest/` (non "
           "modificarla a mano). Visore: Quest 2. Edge: il server su questo PC (GeForce GT 1030, PyTorch), raggiunto "
           "via Wi-Fi. Sul visore: Unity Sentis, senza server. Oggetti: i sei della scena `demo_room`.", "",
           "- **Tempo** = dall'invio della richiesta alla mesh, visto dall'app: per l'Edge comprende rete e codifica "
           "dello schizzo, sul visore solo la generazione (gli schizzi sono codificati all'avvio, vedi «pronto»).",
           "- **F** = F-score all'1% della diagonale contro la mesh originale (calcolato dal server o, per il visore, su "
           "questo PC dalla mesh che il visore ha salvato).",
           "- MeshPad campiona (un seme: mesh diverse tra Edge e visore), MeshInPainting e MeshAnything V2 sono greedy "
           "(stesse mesh, tranne la libreria di MeshInPainting: il server in fp16 gira un quasi-pareggio).",
           *(["- **Primo pezzo** = dall'invio della richiesta al primo pezzo di mesh visibile, mediana sugli oggetti, "
              "quando l'Edge manda la mesh mentre la genera."] if streamed else []), "",
           "## Riassunto", "",
           "| Modello | Dove | Oggetti | Tempo per oggetto [s] | " + ("Primo pezzo [s] | " if streamed else "") +
           "Passo [ms] | Token/s | F medio | fps mentre genera | Pronto dopo [s] | Memoria app [MB] | Sessione |",
           "|---|---|---|---|---|---|---|---|---|---|---|" + ("---|" if streamed else "")]
    for m, p, f in RUNS:
        d = data[(m, p)]
        objs = d["objects"]
        times = [o["s"] for o in objs.values()]
        fs = [o["f"] for o in objs.values() if "f" in o]
        t = f"{fmt(min(times))}-{fmt(max(times))}" if len(times) > 1 else fmt(times[0]) if times else "–"
        step = f"{fmt(min(d['steps']), '{:.0f}')}-{fmt(max(d['steps']), '{:.0f}')}" if len(d["steps"]) > 1 else \
            fmt(d["steps"][0], "{:.0f}") if d["steps"] else "–"
        firsts = [o["first"] for o in objs.values() if "first" in o]
        piece = f"{fmt(statistics.median(firsts), '{:.2f}') if firsts else '–'} | " if streamed else ""
        out.append(f"| {m} | {p} | {len(objs)} | {t} | {piece}{step} | {fmt(d['tok_s'])} | "
                   f"{fmt(statistics.mean(fs), '{:.2f}') if fs else '–'} | {fmt(d['fps'], '{:.0f}')} | "
                   f"{fmt(d['ready_s']) if d['device'] else '–'} | {fmt(d['rss_mb'], '{:.0f}') if d['device'] else '–'} | "
                   f"`{f}` |")
    out += ["", "Passo: la mediana di ogni oggetto sul visore, min-max tra gli oggetti. Il log del server non ha il "
            "passo da solo; misurato sulla stessa GT 1030 fuori sessione: MeshPad 62 ms e 36-38 token/s, MeshInPainting "
            "65-73 ms e 28-42 token/s (`stato_progetto.md` §0.4 e §0.8). fps: l'obiettivo è 72; per l'Edge sono gli fps a regime (il visore non "
            "calcola nulla).", "", "## Per oggetto: tempo [s] e F-score", ""]
    head = "| Oggetto | " + " | ".join(f"{m}, {p}" for m, p, _ in RUNS) + " |"
    out += [head, "|---|" + "---|" * len(RUNS)]
    for oid in OBJECTS:
        cells = []
        for m, p, _ in RUNS:
            o = data[(m, p)]["objects"].get(oid)
            cells.append("–" if o is None else f"{fmt(o['s'])} s" + (f", F {fmt(o['f'], '{:.2f}')}" if "f" in o else ""))
        out.append(f"| {NAMES[oid]} | " + " | ".join(cells) + " |")
    out += ["", "Celle vuote: oggetto non chiesto in quella sessione (MeshAnything V2 e la prova GPU fp16 di MeshPad "
            "solo sulla scatola). FastMesh: solo sulla CPU del visore (per l'Edge vedi sotto).", "",
            "## FastMesh sull'Edge di questo PC: non rappresentativo", "",
            "Prova singola del 5 dicembre, fuori sessione (server sulla GT 1030, PyTorch fp16, scatola): **331 s**, 972 "
            "passi, **0,34 s a passo**, 3588 triangoli. Sul visore, CPU fp32, la scatola richiede 97 s, **0,18 s a passo**: "
            "per passo il visore è quasi due volte più veloce di questo Edge. Il motivo probabile (non misurato) è la "
            "memoria: FastMesh in fp16 supera i 2 GB della GT 1030 e Windows sposta il resto nella RAM del PC; la stessa "
            "GT 1030 con Sentis, i pesi organizzati diversamente, fa 0,16 s a passo. Per FastMesh (e MeshAnything V2, "
            "stesso decoder) questo PC non è un Edge rappresentativo: il confronto va fatto su una GPU con più memoria "
            "(il PC del laboratorio). La sessione con il visore non è stata fatta, per scelta.", "",
            "## MeshAnything V2: solo la scatola", "",
            "Sulla GT 1030 le forme diverse dalla scatola non finivano in tempi utili: a novembre (fase delle nuvole di "
            "punti) la sfera e la bacchetta superavano i 5 minuti (il server rinunciava dopo 300 s, 2971 token per la "
            "bacchetta) e anche la scatola della Fase 1, con le normali stimate, superava i 240 s. Dal 18 novembre la "
            "scena è passata ai mobili di Kenney e agli schizzi, e MeshAnything V2 non è stato provato su questi oggetti. "
            "Sul visore la sola scatola richiede 262 s (CPU fp32). Risultato: con questo hardware MeshAnything V2 non è "
            "adatto all'on-demand, né sull'Edge debole né sul visore; serve una GPU più grande (il PC del laboratorio).", ""]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(ROOT / "docs" / "tabella_tesi.md"))
    args = ap.parse_args(argv)
    text = build()
    Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
