"""Every measure of every Quest session in one table, with explicit columns: benchmarks/results/misure.csv, one row per
object per session (failed ones too). For Excel with Italian settings: ';' between columns, decimal comma.

    python -m benchmarks.measures [--label TEXT] [--out FILE]

`quest.py session` rewrites it at the end of every session; EdgeControl's «Esporta misure» (Risultati) too."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from pathlib import Path

from benchmarks.quest_report import _f, _load, is_split, session_data

ROOT = Path(__file__).resolve().parents[1]
SESSIONS = ROOT / "benchmarks" / "results" / "quest"
TABLE = ROOT / "benchmarks" / "results" / "misure.csv"
COLUMNS = ("etichetta", "sessione", "data", "ora", "visore", "dove", "collegamento", "modello", "calcolo",
           "precisione", "server", "visori_simulati", "a_turno", "oggetto", "esito", "primo_pezzo_s", "secondi", "token", "triangoli", "fscore",
           "fps_generando",
           "fps_altrimenti", "durata_sessione_s", "memoria_app_mb")
MODELS = {"meshpad": "MeshPad", "meshanything": "MeshAnything V2", "fastmesh": "FastMesh",
          "meshinpainting": "MeshInPainting", "meshinpainting_pc": "MeshInPainting punti",
          "treemeshgpt": "TreeMeshGPT", "classical": "classico", "mock": "finto", "convex-hull": "finto",
          **{m: f"classico: {m}" for m in ("hull", "alpha", "ball_pivoting", "poisson")}}
LINKS = {"usb": "cavo USB", "wifi": "Wi-Fi", "device": "-"}


def _number(v, digits: int = 2) -> str:
    if v is None or v == "":
        return ""
    text = f"{float(v):.{digits}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _device_outcome(row: dict) -> str:
    if row.get("shown") == "1":
        return "ok"
    for key, text in (("timed_out", "tempo scaduto"), ("detokenize_error", "non decodificata"),
                      ("truncated", "troncata")):
        if row.get(key) == "1":
            return text
    return "scartata"


def session_rows(folder: Path) -> list[dict]:
    ses = _load(folder)
    session = ses.session
    saved = folder / "summary.json"
    data = json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else session_data(folder)
    on_headset = data.get("where") == "headset"
    server = session.get("server") or {}
    words = (session.get("server_args") or "").split()

    def option(name):
        return words[words.index(name) + 1] if name in words[:-1] else None

    if on_headset:
        compute, precision = (data.get("backend") or "").upper(), data.get("precision") or ""
    else:
        device = server.get("device") or option("--device") or ""
        compute = "GPU" if device == "cuda" else "CPU" if device == "cpu" else ""
        precision = server.get("precision") or option("--precision") or ""
    model = data.get("model") or server.get("model") or option("--model") or option("--backend") or ""
    started = dt.datetime.fromtimestamp(ses.start) if ses.start else None
    if started is None and folder.name[:8].isdigit():
        started = dt.datetime.strptime(folder.name[:15], "%Y%m%d_%H%M%S")
    fps = data.get("fps") or {}
    common = {"etichetta": session.get("label") or "", "sessione": folder.name,
              "data": f"{started:%d/%m/%Y}" if started else "", "ora": f"{started:%H:%M}" if started else "",
              "visore": session.get("headset") or "", "dove": "visore" if on_headset else "edge",
              "collegamento": LINKS.get(session.get("link"), session.get("link") or ""),
              "modello": MODELS.get(model, model), "calcolo": compute, "precisione": precision,
              "server": "" if on_headset else server.get("device_name") or "",
              "visori_simulati": (session.get("simulated") or {}).get("headsets") or "",
              "a_turno": {True: "si", False: "no"}.get(server.get("turns"), ""),
              "fps_generando": _number(fps.get("generating_median"), 0),
              "fps_altrimenti": _number(fps.get("idle_median"), 0),
              "durata_sessione_s": _number(data.get("duration_s"), 0),
              "memoria_app_mb": _number(data.get("app_rss_mb"), 0)}

    outcomes = {}  # headset: the last attempt of each object says how it ended
    for r in ses.device_rows:
        outcomes[r["object"]] = _device_outcome(r)
    rows = []
    for o in data.get("objects") or []:
        outcome = outcomes.get(o["id"], "ok") if on_headset else "ok"
        ok = outcome == "ok"
        rows.append({**common, "oggetto": o["id"], "esito": outcome, "primo_pezzo_s": _number(o.get("first_s")),
                     "secondi": _number(o.get("seconds")),
                     "token": _number(o.get("tokens"), 0), "triangoli": _number(o.get("triangles"), 0) if ok else "",
                     "fscore": _number(o.get("fscore"), 3) if ok else "",
                     **({"dove": "visore (codifica edge)" if is_split(session) else "visore (riserva)"} if o.get("by") == "reserve"
                        else {"dove": "visore (aiuto)"} if o.get("by") == "help" else {})})  # the edge was lost, or full
    if not on_headset:
        for r in ses.server:  # the requests the server could not serve are measures too
            if r.get("status") and r["status"] not in ("ok", "by headset"):
                seconds = _f(r, "server_ms")
                rows.append({**common, "oggetto": r.get("object_id") or "", "esito": r["status"],
                             "secondi": _number(seconds / 1e3 if seconds is not None else None)})
    return rows


def write(sessions: Path = SESSIONS, out: Path = TABLE, label: str | None = None) -> int:
    """Writes the table of every session folder with a session.json (of one label, if given): how many rows."""
    rows = []
    folders = sorted(p for p in Path(sessions).iterdir() if (p / "session.json").exists()) \
        if Path(sessions).is_dir() else []
    for folder in folders:
        try:
            rows += session_rows(folder)
        except (ValueError, KeyError) as e:  # one unreadable session must not lose the others
            print(f"{folder.name}: skipped ({e})", file=sys.stderr)
    if label is not None:
        rows = [r for r in rows if r["etichetta"] == label]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, delimiter=";")
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", default=None, help="only the sessions with this label")
    ap.add_argument("--out", type=Path, default=TABLE)
    args = ap.parse_args(argv)
    try:
        n = write(SESSIONS, args.out, args.label)
    except PermissionError:
        print(f"{args.out} is open (Excel?): close it and run this again.", file=sys.stderr)
        return 1
    print(f"{n} rows -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
