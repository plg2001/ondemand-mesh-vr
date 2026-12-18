"""Tables from a run of docker/run_all_models.py: one per model (objects on the rows), models compared, points vs sketches.

    python -m benchmarks.ubuntu_tables benchmarks/results/ubuntu3090_<timestamp> [--baseline FOLDER]

Reads <dir>/{mav2,fastmesh,tmg,mip_pc}/results.json (point clouds through the Edge server, benchmarks/points_scene.py)
and <dir>/{meshpad,mip}/results.json (sketches, models/test_meshpad.py); a folder that is missing or empty (the step
failed) is left out. Writes <dir>/tabelle.md and <dir>/tabelle.xlsx (numbers as numbers, one sheet per table).
--baseline = a MeshInPainting sketch run on another GPU (default: the GT 1030 run of 3 December) for the GPU comparison.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASELINE = ROOT / "benchmarks" / "results" / "meshinpainting_spec_long_scena_20261203"

# a scene object (points runs: scene ids, sketch runs: shape names) -> short key, in the order of the tables
KEYS = {"box_01": "box", "box": "box", "chair_01": "chair", "kenney_chairRounded": "chair",
        "table_01": "table", "kenney_table": "table", "bookcase_01": "bookcase", "kenney_bookcaseOpen": "bookcase",
        "lamp_01": "lamp", "kenney_lampSquareFloor": "lamp", "bench_01": "bench", "kenney_bench": "bench",
        "cylinder_01": "cylinder", "cylinder": "cylinder", "microwave_01": "microwave",
        "kenney_kitchenMicrowave": "microwave", "trashcan_01": "trashcan", "kenney_trashcan": "trashcan",
        "monitor_01": "monitor", "kenney_computerScreen": "monitor", "laptop_01": "laptop",
        "kenney_laptop": "laptop", "roundtable_01": "roundtable", "kenney_tableRound": "roundtable"}
LABELS = {"box": "scatola", "chair": "sedia", "table": "tavolo", "bookcase": "libreria", "lamp": "lampada",
          "bench": "panca", "cylinder": "cilindro", "microwave": "microonde", "trashcan": "cestino",
          "monitor": "monitor", "laptop": "portatile", "roundtable": "tavolo tondo"}
ORDER = list(LABELS)
COMMON = ORDER  # every model is run on the same twelve objects of demo_room

# folder, kind, display name
MODELS = [("mav2", "points", "MeshAnything V2"), ("fastmesh", "points", "FastMesh"),
          ("tmg", "points", "TreeMeshGPT"), ("mip_pc", "points", "MeshInPainting (punti)"),
          ("meshpad", "sketch", "MeshPad"), ("mip", "sketch", "MeshInPainting (schizzo)")]
KIND_NAME = {"points": "punti", "sketch": "schizzo"}
# the models stop at 10083 tokens (MeshAnything V2's context): a sequence that long was cut, not finished
TOKEN_CAP = 10000


# ----------------------------------------------------------------------------- loading
def _num(v):
    return None if v is None or v == "" else float(v)


def _div(a, b):
    return None if a is None or not b else a / b


def points_rows(folder: Path) -> tuple[list[dict], dict]:
    d = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    rows = []
    for r in d["rows"]:
        key = KEYS.get(r["object"])
        if key is None:
            continue
        steps = _num(r.get("decode_steps")) or _num(r.get("tokens"))
        tokens = _num(r.get("tokens")) or steps
        dec = _div(_num(r.get("decode_ms")), 1000)
        rows.append({"key": key, "status": r["status"], "enc": _div(_num(r.get("encoder_ms")), 1000),
                     "pre": _div(_num(r.get("prefill_ms")), 1000), "dec": dec, "tokens": tokens, "steps": steps,
                     "trunc": bool(r.get("truncated")) or (tokens or 0) >= TOKEN_CAP,
                     "step_ms": _div(_num(r.get("decode_ms")), steps),
                     "toks": _div(tokens, dec), "total": _num(r.get("server_s")), "tri": _num(r.get("triangles")),
                     "f": _num(r.get("fscore")), "prec": _num(r.get("precision")), "rec": _num(r.get("recall")),
                     "chamfer": _num(r.get("chamfer_l2")), "vram": None})
    h = d["meta"].get("health", {})
    return rows, {"device": h.get("device_name"), "precision": h.get("precision"), "input": d["meta"].get("input")}


def sketch_rows(folder: Path) -> tuple[list[dict], dict]:
    """One row per shape: the median over the seeds that finished (MeshPad is sampled, MeshInPainting greedy)."""
    d = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    by_key: dict[str, list[dict]] = {}
    for r in d["runs"]:
        key = KEYS.get(r["name"])
        if key is not None:
            by_key.setdefault(key, []).append(r)

    def med(values):
        values = [v for v in values if v is not None]
        return statistics.median(values) if values else None

    rows = []
    for key, runs in by_key.items():
        ok = [r for r in runs if r["status"] == "ok"] or runs
        q = [r.get("quality_best_yaw") or {} for r in ok]  # the model picks an object's front itself: best rotation
        steps = med([_num(r.get("decode_steps")) for r in ok])
        tokens = med([_num(r.get("tokens")) for r in ok])
        dec = med([_num(r.get("decode_s")) for r in ok])
        rows.append({"key": key, "status": ok[0]["status"] if len(ok) == len(runs) else
                     f"{len([r for r in runs if r['status'] == 'ok'])}/{len(runs)} ok",
                     "enc": med([_num(r.get("encoder_s")) for r in ok]),
                     "pre": med([_num(r.get("prefill_s")) for r in ok]), "dec": dec, "tokens": tokens, "steps": steps,
                     "trunc": any(r.get("truncated") for r in ok) or (tokens or 0) >= TOKEN_CAP,
                     "step_ms": med([_num(r.get("ms_per_token_p50")) for r in ok]), "toks": _div(tokens, dec),
                     "total": med([_num(r.get("total_s")) for r in ok]),
                     "tri": med([_num(r.get("triangles")) for r in ok]),
                     "f": med([_num(x.get("fscore@0.01")) for x in q]), "prec": med([_num(x.get("precision")) for x in q]),
                     "rec": med([_num(x.get("recall")) for x in q]),
                     "chamfer": med([_num(x.get("chamfer_l2")) for x in q]),
                     "vram": _div(med([_num(r.get("cuda_peak_allocated_bytes")) for r in ok]), 2 ** 30)})
    m = d["meta"]
    return rows, {"device": m.get("device_name"), "precision": m.get("precision")}


def load(folder: Path, kind: str):
    path = folder / "results.json"
    if not path.is_file():
        return None
    try:
        rows, info = (points_rows if kind == "points" else sketch_rows)(folder)
    except (KeyError, ValueError, json.JSONDecodeError) as e:
        print(f"  {folder.name}: not readable ({e!r}), left out", file=sys.stderr)
        return None
    rows.sort(key=lambda r: ORDER.index(r["key"]))
    return {"rows": rows, **info} if rows else None


# ----------------------------------------------------------------------------- tables
class Table:
    def __init__(self, title: str, header: list[str], formats: list[str], notes: list[str] | None = None):
        self.title, self.header, self.formats, self.notes = title, header, formats, notes or []
        self.rows: list[list] = []

    def add(self, *cells):
        self.rows.append(list(cells))

    def markdown(self) -> str:
        def cell(v, spec):
            return "–" if v is None else (format(v, spec) if isinstance(v, (int, float)) and spec else str(v))

        lines = [f"## {self.title}", "", "| " + " | ".join(self.header) + " |", "|" + "---|" * len(self.header)]
        for r in self.rows:
            lines.append("| " + " | ".join(cell(v, s) for v, s in zip(r, self.formats)) + " |")
        lines += [""] + [f"- {n}" for n in self.notes] + [""]
        return "\n".join(lines)


def _xl_format(spec: str) -> str | None:
    if not spec.endswith("f"):
        return None
    decimals = int(spec[1:-1]) if spec[1:-1] else 6
    return "0" if decimals == 0 else "0." + "0" * decimals


def _stat(values, fn=statistics.median):
    values = [v for v in values if v is not None]
    return fn(values) if values else None


COLS = ["Oggetto", "Esito", "Encoding [s]", "Prefill [s]", "Decoding [s]", "Token", "Passi", "Passo [ms]", "Token/s",
        "Totale [s]", "Triangoli", "F-score", "Precisione", "Richiamo", "Chamfer-L2", "VRAM picco [GB]"]
FMTS = ["", "", ".2f", ".2f", ".1f", ".0f", ".0f", ".1f", ".1f", ".1f", ".0f", ".2f", ".2f", ".2f", ".5f", ".2f"]


def per_model(name: str, kind: str, d: dict) -> Table:
    t = Table(f"{name}: oggetti sulle righe", COLS, FMTS)
    for r in d["rows"]:
        t.add(LABELS[r["key"]], r["status"] + (" (limite token)" if r["trunc"] else ""), r["enc"], r["pre"], r["dec"],
              r["tokens"], r["steps"], r["step_ms"], r["toks"], r["total"], r["tri"], r["f"], r["prec"], r["rec"],
              r["chamfer"], r["vram"])
    rows = d["rows"]
    t.add("mediana", "", *[_stat([r[k] for r in rows]) for k in
                           ("enc", "pre", "dec", "tokens", "steps", "step_ms", "toks", "total", "tri", "f", "prec",
                            "rec", "chamfer", "vram")])
    if kind == "points":
        true_pts = "true" in (d.get("input") or "")
        what = ("nuvola di 8192 punti sulla superficie con le normali vere" if true_pts else
                "nuvola rada della scena come la manda il visore, normali stimate dal server")
    else:
        what = "schizzo (vista a 45° / 30°)"
    t.notes = [f"Ingresso: {what}. "
               f"GPU {d.get('device')}, precisione {d.get('precision')}.",
               "Totale = " + ("tempo del server (encoder + prefill + decoding + controllo di qualità)." if kind == "points"
                              else "tempo dell'intera generazione (mediana sui semi che hanno finito)."),
               "Passi = passaggi del decoder; Passo = decoding / passi; Token/s = token / decoding (con lo speculatore "
               "un passo produce più token, quindi i token sono più dei passi). Limite token = sequenza fermata a 10083 token: "
               "mesh incompleta. "
               "F-score all'1% della diagonale" + ("." if kind == "points" else ", con la rotazione migliore attorno all'asse verticale (il modello sceglie da solo il davanti).")]
    return t


def compare(models: dict, field: str, title: str, fmt: str, note: str) -> Table:
    names = list(models)
    t = Table(title, ["Oggetto", *[f"{n} ({KIND_NAME[models[n]['kind']]})".replace(" (punti) (punti)", " (punti)").replace(" (punti veri) (punti)", " (punti veri)")
                                   .replace(" (schizzo) (schizzo)", " (schizzo)") for n in names]],
              [""] + [fmt] * len(names), [note])
    # only objects that ended in a mesh: a run cut by the time limit would pass its limit off as a time
    by = {n: {r["key"]: r for r in models[n]["rows"] if r["tri"]} for n in names}
    for key in ORDER:
        if any(key in by[n] for n in names):
            t.add(LABELS[key], *[by[n][key][field] if key in by[n] else None for n in names])
    t.add("mediana",
          *[_stat([by[n][k][field] for k in COMMON if k in by[n]]) for n in names])
    return t


def summary(models: dict) -> Table:
    t = Table("Riassunto per modello", ["Modello", "Ingresso", "Oggetti ok", "Totale mediana [s]", "Totale min [s]",
                                         "Totale max [s]", "Token mediana", "Token/s mediana", "Passo mediana [ms]",
                                         "Triangoli mediana", "F-score medio", "Al limite di token", "VRAM picco [GB]"],
              ["", "", "", ".1f", ".1f", ".1f", ".0f", ".1f", ".0f", ".0f", ".2f", ".0f", ".2f"],
              ["Oggetti ok = oggetti con una mesh sul totale di quelli provati; le altre colonne sono calcolate solo su quelli. "
               "Tutti i modelli sono provati sugli stessi dodici oggetti: per il confronto tra punti e schizzi vedi "
               "'Punti contro schizzi' e le tabelle per oggetto."])
    for n, d in models.items():
        rows = [r for r in d["rows"] if r["tri"]]  # statistics over the objects that ended in a mesh
        tot = [r["total"] for r in rows]
        t.add(n, KIND_NAME[d["kind"]], f"{len(rows)}/{len(d['rows'])}", _stat(tot), _stat(tot, min), _stat(tot, max),
              _stat([r["tokens"] for r in rows]), _stat([r["toks"] for r in rows]), _stat([r["step_ms"] for r in rows]),
              _stat([r["tri"] for r in rows]), _stat([r["f"] for r in rows], statistics.fmean),
              sum(r["trunc"] for r in rows), _stat([r["vram"] for r in rows], max))
    return t


OBJ_COLS = ["Modello", "Ingresso", "Esito", "Encoding [s]", "Prefill [s]", "Decoding [s]", "Token", "Passo [ms]",
            "Token/s", "Totale [s]", "Triangoli", "F-score", "Precisione", "Richiamo"]
OBJ_FMTS = ["", "", "", ".2f", ".2f", ".1f", ".0f", ".1f", ".1f", ".1f", ".0f", ".2f", ".2f", ".2f"]


def per_object(key: str, models: dict) -> Table:
    t = Table(f"Oggetto: {LABELS[key]}", OBJ_COLS, OBJ_FMTS,
              ["Totale = tempo del server (modelli a punti) o della generazione (schizzi). Token/s = token / decoding. "
               "Limite token = sequenza fermata a 10083 token, mesh incompleta. F-score all'1% della diagonale."])
    for n, d in models.items():
        r = next((x for x in d["rows"] if x["key"] == key), None)
        if r:
            t.add(n, "punti veri" if n.endswith("(punti veri)") else KIND_NAME[d["kind"]], r["status"] + (" (limite token)" if r["trunc"] else ""), r["enc"], r["pre"],
                  r["dec"], r["tokens"], r["step_ms"], r["toks"], r["total"], r["tri"], r["f"], r["prec"], r["rec"])
    return t


def by_input(models: dict) -> Table:
    t = Table("Punti contro schizzi (stessi dodici oggetti)",
              ["Ingresso", "Modelli", "Totale mediana [s]", "Token/s mediana", "Triangoli mediana", "F-score medio"],
              ["", "", ".1f", ".1f", ".0f", ".2f"],
              ["Statistiche su tutte le coppie modello-oggetto: i dodici oggetti della scena sono gli stessi per tutti i modelli."])
    for kind in ("points", "sketch"):
        sel = {n: d for n, d in models.items() if d["kind"] == kind}
        if not sel:
            continue
        rows = [r for d in sel.values() for r in d["rows"] if r["key"] in COMMON and r["tri"]]
        t.add(KIND_NAME[kind], ", ".join(sel), _stat([r["total"] for r in rows]), _stat([r["toks"] for r in rows]),
              _stat([r["tri"] for r in rows]), _stat([r["f"] for r in rows], statistics.fmean))
    return t


def gpu_comparison(new: dict, base: dict) -> Table:
    t = Table("MeshInPainting da schizzo: GPU di prima contro questa",
              ["Oggetto", f"Encoding {base['device']} [s]", f"Encoding {new['device']} [s]",
               f"Decoding {base['device']} [s]", f"Decoding {new['device']} [s]", f"Totale {base['device']} [s]",
               f"Totale {new['device']} [s]", "Accelerazione", "F-score prima", "F-score ora"],
              ["", ".2f", ".2f", ".1f", ".1f", ".1f", ".1f", ".1f", ".2f", ".2f"],
              ["Accelerazione = totale di prima / totale di ora. Stessi oggetti, stesse impostazioni (greedy con speculatore); "
               "sulla GT 1030 l'encoder RADIO girava in CPU."])
    old = {r["key"]: r for r in base["rows"]}
    for r in new["rows"]:
        o = old.get(r["key"])
        if o:
            t.add(LABELS[r["key"]], o["enc"], r["enc"], o["dec"], r["dec"], o["total"], r["total"],
                  _div(o["total"], r["total"]), o["f"], r["f"])
    return t


# ----------------------------------------------------------------------------- output
def write(tables: list[Table], out: Path, header: str) -> None:
    (out / "tabelle.md").write_text(header + "\n\n" + "\n".join(t.markdown() for t in tables), encoding="utf-8")
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
    except ImportError:
        print("openpyxl is not installed: only tabelle.md written", file=sys.stderr)
        return
    wb = Workbook()
    wb.remove(wb.active)
    for i, t in enumerate(tables, 1):
        name = re.sub(r"[\[\]:*?/\\]", "", t.title.split(":")[0]).strip()  # Excel forbids [ ] : * ? / \
        ws = wb.create_sheet(f"{i:02d} {name}"[:31])
        ws.append([t.title])
        ws["A1"].font = Font(bold=True, size=12)
        ws.append(t.header)
        for c in ws[2]:
            c.font = Font(bold=True)
        for r in t.rows:
            ws.append(r)
        for row in ws.iter_rows(min_row=3):
            for c, spec in zip(row, t.formats):
                if isinstance(c.value, float) and _xl_format(spec):
                    c.number_format = _xl_format(spec)
        ws.append([])
        for n in t.notes:
            ws.append([n])
        ws.column_dimensions["A"].width = 30
        for col in "BCDEFGHIJKLMNO":
            ws.column_dimensions[col].width = 16
    wb.save(out / "tabelle.xlsx")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir", type=Path, help="a ubuntu3090_<timestamp> folder")
    ap.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE, help="MeshInPainting sketch run on another GPU")
    ap.add_argument("--extra", type=Path, help="a run with --true-points (mav2 / mip_pc): added as 'punti veri' rows")
    args = ap.parse_args(argv)

    models = {}
    for folder, kind, name in MODELS:
        d = load(args.dir / folder, kind)
        if d:
            models[name] = {**d, "kind": kind}
        else:
            print(f"  {name}: no results in {args.dir / folder}", file=sys.stderr)
    if args.extra:
        for folder, kind, name in MODELS:
            if folder in ("mav2", "mip_pc"):
                d = load(args.extra / folder, kind)
                if d:
                    models[name.replace(" (punti)", "") + " (punti veri)"] = {**d, "kind": kind}
    if not models:
        print("no results found: nothing to write", file=sys.stderr)
        return 1

    tables = [per_object(k, models) for k in ORDER]
    tables += [summary(models), by_input(models)]
    tables += [compare(models, "total", "Tempo totale per oggetto [s]", ".1f",
                       "Modelli a punti: tempo del server; schizzi: tempo della generazione. Righe vuote = oggetto non provato da quel modello."),
               compare(models, "f", "F-score per oggetto", ".2f", "F-score all'1% della diagonale contro la mesh originale."),
               compare(models, "toks", "Token al secondo per oggetto", ".1f", "Passi del decoder al secondo durante il decoding."),
               compare(models, "tri", "Triangoli per oggetto", ".0f", "Triangoli della mesh finale.")]
    sketch_new = models.get("MeshInPainting (schizzo)")
    if sketch_new and args.baseline.is_dir() and (args.baseline / "results.json").is_file():
        base = load(args.baseline, "sketch")
        if base:
            tables.append(gpu_comparison(sketch_new, base))
    tables += [per_model(n, d["kind"], d) for n, d in models.items()]

    devices = sorted({d["device"] for d in models.values() if d.get("device")})
    write(tables, args.dir, f"# Tabelle: {', '.join(devices)} ({args.dir.name})")
    print(f"-> {args.dir / 'tabelle.md'}\n-> {args.dir / 'tabelle.xlsx'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
