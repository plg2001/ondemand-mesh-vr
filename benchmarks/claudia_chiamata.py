"""Server call time of every model with the RTX 3090 as Edge, from the Quest 2 sessions over Wi-Fi (for Claudia, 21 Dec 2026).

Call time = from the start of sending the request (sketch PNG or points ready) to the last byte of the answer (the .glb, or
the stream's last line), as the app timed it (`edge_timings.csv` round_trip_ms). It is split with the server's own log of
the same request (`edge_requests.csv`): network = call - server time, wait, encoding, prefill, decoding, rest of the
server; the F-score the server computes for our tables is inside the server time but is not service, so it has its own
column. First piece = when the app showed the first piece of a streamed mesh (first_ms).

The data and the tables 1-4 of benchmarks/claudia_tabelle.py, which writes the PDF, the Excel and the markdown:

    python -m benchmarks.claudia_tabelle
"""
from __future__ import annotations

import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEST = ROOT / "benchmarks" / "results" / "quest"

# model, input, how the server ran, session (the latest with each model and today's code)
SESSIONS = (
    ("MeshPad", "schizzo", "a gruppi (--batch 12), fp16", "20261219_130656_wifi"),
    ("MeshInPainting", "schizzo", "motore a passaggi (--batch 8), fp32", "20261218_163232_wifi"),
    ("MeshAnything V2", "nuvola", "uno alla volta, ingresso corretto, 8 campioni", "20261220_191334_wifi"),
    ("FastMesh V1K", "nuvola", "uno alla volta", "20261220_191606_wifi"),
    ("TreeMeshGPT", "nuvola", "uno alla volta", "20261220_161722_wifi"),
    ("MeshInPainting punti", "nuvola", "uno alla volta", "20261221_115040_wifi"),
)
SCENE = ("box_01", "chair_01", "table_01", "bookcase_01", "lamp_01", "bench_01", "cylinder_01", "microwave_01",
         "trashcan_01", "monitor_01", "laptop_01", "roundtable_01")
NAMES = {"box_01": "scatola", "chair_01": "sedia", "table_01": "tavolo", "bookcase_01": "libreria",
         "lamp_01": "lampada", "bench_01": "panca", "cylinder_01": "cilindro", "microwave_01": "microonde",
         "trashcan_01": "bidone", "monitor_01": "monitor", "laptop_01": "portatile", "roundtable_01": "tavolo tondo"}


# ----------------------------------------------------------------------------- data
def f(row: dict, key: str):
    v = (row or {}).get(key)
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def match(app: list[dict], server: list[dict]) -> list[dict | None]:
    """The server row of each app request: same object, and the server time the app received equals the logged one.
    (quest_report matches by expected time, which a long download over the VPN shifts: FastMesh's meshes.)"""
    used, out = set(), []
    for a in app:
        sm, best, best_d = f(a, "server_ms"), None, 1.0
        for i, s in enumerate(server):
            if i in used or s.get("object_id") != a.get("label") or s.get("status") != "ok" or sm is None:
                continue
            d = abs((f(s, "server_ms") or -1e9) - sm)
            if d <= best_d:
                best, best_d = i, d
        if best is not None:
            used.add(best)
        out.append(server[best] if best is not None else None)
    return out


def request(a: dict, s: dict) -> dict:
    """One request in seconds."""
    ms = lambda row, k: f(row, k)  # noqa: E731
    server, queue, enc = ms(s, "server_ms"), ms(s, "queue_ms") or 0.0, ms(s, "encoder_ms") or 0.0
    pre, dec, qual = ms(s, "prefill_ms"), ms(s, "decode_ms"), ms(s, "quality_ms") or 0.0
    gen = server - queue - enc - qual
    joint = dec is None  # MeshPad's group server does not split prefill and decoding: all of it goes in decoding
    rest = None if joint else gen - (pre or 0.0) - dec
    first, total = ms(a, "first_ms"), ms(a, "total_ms")
    tokens = ms(s, "tokens") or ms(s, "decode_steps")
    return {"call": ms(a, "round_trip_ms") / 1e3, "server": server / 1e3, "network": ms(a, "round_trip_ms") / 1e3 - server / 1e3,
            "queue": queue / 1e3, "encode": enc / 1e3, "prefill": None if joint else (pre or 0.0) / 1e3,
            "decode": (gen if joint else dec) / 1e3, "rest": None if rest is None else rest / 1e3, "quality": qual / 1e3,
            "first": first / 1e3 if first is not None and total is not None and first < total else None,
            "kb": (ms(a, "bytes_down") or 0) / 1024, "triangles": ms(s, "triangles"), "tokens": tokens,
            "f": ms(s, "fscore"), "together": ms(s, "batch_max"), "joint": joint}


def session_rows(name: str) -> tuple[dict, dict, list[str]]:
    sys.path.insert(0, str(ROOT))
    from benchmarks.quest_report import _load
    ses = _load(QUEST / name)
    rows, missing = {}, []
    for a, s in zip(ses.app, match(ses.app, ses.server)):
        if s is None:
            missing.append(a.get("label"))
            continue
        rows.setdefault(a["label"], request(a, s))  # the first request of each object (a retry would not be a call)
    return ses.session, rows, missing


def data() -> list[dict]:
    out = []
    for model, kind, how, name in SESSIONS:
        session, rows, missing = session_rows(name)
        out.append({"model": model, "input": kind, "how": how, "session": name, "rows": rows, "missing": missing,
                    "args": session.get("server_args") or (session.get("server") or {}).get("args", ""),
                    "date": f"{name[6:8]}/{name[4:6]}/{name[:4]}"})
    return out


# ----------------------------------------------------------------------------- tables
def med(v):
    v = [x for x in v if x is not None]
    return statistics.median(v) if v else None


def mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def num(x, d=1) -> str:
    return "–" if x is None else f"{x:.{d}f}".replace(".", ",")


def rng(v, d=1) -> str:
    v = [x for x in v if x is not None]
    if not v:
        return "–"
    return num(v[0], d) if len(v) == 1 or min(v) == max(v) else f"{num(min(v), d)}–{num(max(v), d)}"


def tables(models: list[dict]) -> dict:
    t = {}
    rows = []
    for m in models:
        o = list(m["rows"].values())
        g = lambda k: [x[k] for x in o]  # noqa: E731
        rows.append([m["model"], m["input"], m["how"], str(len(o)), num(med(g("call")), 2), rng(g("call"), 1),
                     num(med(g("first")), 2), num(med(g("network")), 2), num(med(g("queue")), 2),
                     num(med(g("encode")), 2), num(med(g("prefill")), 2), num(med(g("decode")), 2),
                     num(med(g("rest")), 2), num(med(g("quality")), 2), num(med(g("kb")), 0), num(mean(g("f")), 2)])
    t["chiamata"] = (["Modello", "Ingresso", "Server", "Oggetti", "Chiamata [s]", "Chiamata min–max [s]",
                      "Primo pezzo [s]", "Rete [s]", "Attesa [s]", "Encoding [s]", "Prefill [s]", "Decoding [s]",
                      "Altro server [s]", "F-score [s]", "Risposta [KB]", "F medio"], rows)
    for key, field, d in (("oggetti", "call", 1), ("primo", "first", 2), ("rete", "network", 2)):
        rows = [[NAMES[oid]] + [num(m["rows"][oid][field], d) if oid in m["rows"] else "–" for m in models]
                for oid in SCENE]
        t[key] = (["Oggetto"] + [m["model"] for m in models], rows)
    return t




def notes(models: list[dict]) -> dict:
    fast = next(m for m in models if m["model"].startswith("FastMesh"))
    kb = [x["kb"] for x in fast["rows"].values()]
    return {
        "chiamata": [
            "Edge = il PC Ubuntu del laboratorio con la RTX 3090 (24 GB), server in Docker; visore = Quest 2. Sessioni "
            "del 18-21 dicembre, la stanza demo_room con 12 oggetti, la persona libera di guardarsi intorno.",
            "Tempo di chiamata = dall'inizio dell'invio della richiesta (schizzo PNG o punti già pronti) all'ultimo byte "
            "della risposta (il .glb o l'ultima riga dello streaming), misurato dall'app sul visore. Fuori: preparazione "
            "dell'ingresso, caricamento della mesh nell'app, attesa prima dell'invio.",
            "Rete = chiamata − tempo del server. Il visore era a casa: Wi-Fi fino al PC di casa, poi VPN e tunnel SSH "
            "fino al laboratorio. Non è una rete locale: in laboratorio la rete sarebbe più corta.",
            "Attesa = coda sul server. Encoding: dal 19 dicembre il server codifica gli oggetti della scena all'avvio, "
            "prima che il visore entri nella stanza, quindi nella chiamata vale quasi zero; il motore a passaggi di "
            "MeshInPainting lo faceva già. MeshPad (server a gruppi) codifica lo schizzo alla richiesta, sulla GPU. "
            "Altro server = preparazione dell'ingresso (per MeshAnything V2 e MeshInPainting punti: le facce trovate "
            "nella nuvola), detokenizzazione, export del .glb; per FastMesh anche le facce, che fa in un solo passaggio "
            "a fine generazione. F-score = il calcolo dell'accuratezza che il server fa per le "
            "nostre misure: è dentro il tempo del server, ma non è servizio.",
            "Primo pezzo = quando l'app mostra il primo pezzo della mesh che cresce (streaming). MeshPad e MeshInPainting "
            "da schizzo generano più oggetti insieme (fino a 8-12 per passaggio); i modelli da nuvola uno alla volta "
            "(l'app manda la richiesta successiva quando arriva la mesh, quindi la loro attesa è fuori dalla chiamata).",
            "MeshPad: il server a gruppi non separa prefill e decoding, sono insieme nella colonna Decoding. "
            f"FastMesh: la rete è grande perché la mesh lo è ({num(min(kb), 0)}–{num(max(kb), 0)} KB, fino a decine "
            "di migliaia di triangoli) e passa per la VPN. Risposta = byte ricevuti dall'app. F = F-score all'1% della "
            "diagonale contro la mesh originale.",
            "MeshAnything V2 e MeshInPainting punti con l'ingresso corretto del 20-21 dicembre (facce trovate nella "
            "nuvola, punti presi su di esse; MeshAnything V2 con 8 campioni insieme, vince il primo che finisce).",
        ],
        "oggetti": ["Secondi, una richiesta per oggetto (la prima della sessione). –: oggetto non chiesto nella "
                    "sessione (MeshInPainting punti: il microonde)."],
        "primo": ["Secondi dall'invio al primo pezzo mostrato. –: la mesh è arrivata intera."],
        "rete": ["Secondi: Wi-Fi + VPN + tunnel SSH, andata e ritorno, compreso il trasferimento della risposta."],
    }
