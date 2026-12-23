"""All the tables for Claudia (21 Dec 2026) in one template: one PDF, one Excel, one markdown, in Italian.

1-4: server call time of every model with the RTX 3090 as Edge (benchmarks/claudia_chiamata.py, from the Quest 2 sessions).
5-11: the paper's tables, read from paper/main.tex, paper/generated/table_edge.tex and the macros of
paper/generated/edge.tex (so their numbers are the paper's, which paper/scripts/check_numbers.py checks), in Italian.
A cell of the paper with English text and no translation below stops the script.

    python -m benchmarks.claudia_tabelle             # docs/tabelle_claudia_21dic.md + docs/incontro/tabelle_claudia_21dic.pdf
    py -3 benchmarks/claudia_tabelle.py --xlsx        # docs/incontro/tabelle_claudia_21dic.xlsx (openpyxl is not in .venv)
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"
WORK = ROOT / "benchmarks" / "results" / "claudia_tabelle_21dic"   # JSON, TeX and LaTeX's own files
NAME = "tabelle_claudia_21dic"
MD = ROOT / "docs" / f"{NAME}.md"
PDF = ROOT / "docs" / "incontro" / f"{NAME}.pdf"
XLSX = ROOT / "docs" / "incontro" / f"{NAME}.xlsx"


# ----------------------------------------------------------------------------- the paper's tables
def macros() -> dict[str, str]:
    text = (PAPER / "generated" / "edge.tex").read_text(encoding="utf-8")
    out = dict(re.findall(r"\\newcommand\{\\(\w+)\}\{([^}]*)\}", text))
    out.update({"mip": "MeshInPainting", "fps": "frames/s"})
    return out


def tabular_of(label: str) -> str:
    """The tabular of the paper's table with this \\label (or of the sidebar with this title)."""
    main = (PAPER / "main.tex").read_text(encoding="utf-8")
    if label.startswith("sidebar:"):
        env = re.search(r"\\begin\{sidebar\}\{" + re.escape(label[8:]) + r"\}(.*?)\\end\{sidebar\}", main, re.S).group(1)
    else:
        env = next(t for t in re.findall(r"\\begin\{table\*?\}.*?\\end\{table\*?\}", main, re.S)
                   if rf"\label{{{label}}}" in t)
    env = env.replace(r"\input{generated/table_edge}", (PAPER / "generated" / "table_edge.tex").read_text(encoding="utf-8"))
    return re.search(r"\\begin\{tabular\*?\}.*?\\end\{tabular\*?\}", env, re.S).group(0)


def body_rows(tabular: str) -> list[list[str]]:
    """The rows between \\midrule and \\bottomrule, cells still in LaTeX."""
    body = tabular.split(r"\midrule", 1)[1].split(r"\bottomrule", 1)[0]
    rows = []
    for line in re.split(r"\\\\", body):
        line = line.replace(r"\midrule", "").strip()
        if line:
            rows.append([c.strip() for c in line.split("&")])
    return rows


def plain(cell: str, m: dict[str, str]) -> tuple[str, str]:
    """A LaTeX cell as text, and its footnote mark (a, b, c) if it has one."""
    mark = ""
    sup = re.search(r"\\textsuperscript\{(\w)\}", cell)
    if sup:
        mark, cell = sup.group(1), cell.replace(sup.group(0), "")
    group = re.match(r"\\multicolumn\{\d+\}\{(?:[^{}]|\{\})*\}\{(.*)\}$", cell, re.S)
    if group:
        cell = group.group(1)
    cell = re.sub(r"\\(\w+)\{\}", lambda g: m.get(g.group(1), g.group(0)), cell)  # macros first: \textbf{\X{} s}
    for _ in range(3):
        cell = re.sub(r"\\(?:textbf|emph|textit)\{([^{}]*)\}", r"\1", cell)
    cell = re.sub(r"\\(\w+)", lambda g: m.get(g.group(1), g.group(0)), cell)
    cell = cell.replace("$\\sim$", "∼").replace("~", " ").replace("--", "–").replace("\\quad", "").strip()
    return cell, mark


# English text of the paper's cells -> Italian (numbers are converted apart)
IT = {
    # what travels
    "Sketch (PNG)": "Schizzo (PNG)", "Encoder output, 16 bits per value": "Uscita dell'encoder, 16 bit per valore",
    "Decoder cache after the prompt, 16 bits": "Cache del decoder dopo il prompt, 16 bit",
    "and for every further token": "   e per ogni token in più", "Tokens of the whole mesh": "Token della mesh intera",
    "Finished mesh (glTF)": "Mesh finita (glTF)",
    # fewer bits
    "None: Edge alone, Edge in a group, headset": "Nessuno: Edge da solo, Edge in gruppo, visore",
    "Decoder computed with 16 bits (Edge)": "Decoder calcolato a 16 bit (Edge)",
    "Encoder output sent with 8 bits": "Uscita dell'encoder inviata a 8 bit",
    "Decoder weights stored with 8 bits": "Pesi del decoder salvati a 8 bit",
    "Decoder weights stored with 4 bits": "Pesi del decoder salvati a 4 bit",
    # the room on the Edge
    "One at a time, as before": "Server di partenza, uno alla volta", "Pass engine, 1 place": "Motore a passaggi, 1 posto",
    "2 places": "   2 posti", "4 places": "   4 posti", "8 places": "   8 posti", "12 places": "   12 posti",
    "as the mesh": "come la mesh",
    # the headset
    "First piece": "Primo pezzo", "Complete mesh": "Mesh completa", "Whole room": "Stanza intera",
    "Most objects together": "Oggetti insieme, al più", "Display": "Display [fps]",
    # the Edge lost
    "killed after 5 s": "spento dopo 5 s", "killed after 2 s": "spento dopo 2 s", "silent after 5 s": "muto dopo 5 s",
    "killed, back after 5 s": "spento, torna dopo 5 s",
    # where encoder and decoder run
    "Headset alone": "Visore da solo", "Fixed split": "Divisione fissa", "Edge, one at a time": "Edge, uno alla volta",
    "Our system": "Il nostro sistema", "headset's CPU": "CPU del visore", "Edge's CPU": "CPU dell'Edge",
    "Edge's GPU": "GPU dell'Edge", "Edge's GPU, then headset's CPU": "GPU dell'Edge, poi CPU del visore",
    "no change": "nessun cambiamento", "no new sketch": "nessuno schizzo nuovo", "all stops": "si ferma tutto",
    "the headset goes on": "il visore continua",
    # other models
    "sketch": "schizzo", "points": "nuvola",
}
LETTERS = re.compile(r"[A-Za-z]{3,}")
KEEP = re.compile(r"^(?:[\d.,–∼ ()]+(?:s|KB|MB|bytes)?|\d+ of \d+|GT 1030.*|RTX 3090.*|MeshInPainting|MeshPad|"
                  r"MeshAnything V2|FastMesh)$")


def italian(cell: str) -> str:
    if cell in IT:
        out = IT[cell]
    elif not LETTERS.search(cell) or KEEP.match(cell):
        out = cell.replace(" of ", " su ").replace("bytes", "byte")
    else:
        raise SystemExit(f"no Italian for the paper's cell {cell!r}: add it to IT in benchmarks/claudia_tabelle.py")
    return re.sub(r"(\d)\.(\d)", r"\1,\2", out)


def paper_rows(label: str, m: dict[str, str]) -> list[list[str]]:
    rows = []
    for raw in body_rows(tabular_of(label)):
        cells = [plain(c, m) for c in raw]
        if rows and cells[0][0] == "" and any(c for c, _ in cells[1:]):   # a cell continued on the next line
            for i, (c, _) in enumerate(cells[1:], start=1):
                if c:
                    rows[-1][i] = f"{rows[-1][i]} {c}".strip()
            continue
        rows.append([cells[0]] + [c for c, _ in cells[1:]])  # the first cell keeps its footnote mark
    width = max(len(r) for r in rows)
    out = []
    for r in rows:
        first, mark = r[0]
        cells = [italian(c) if c else "" for c in r[1:]]
        out.append([italian(first) + (f" ({mark})" if mark else "")] + cells + [""] * (width - len(r)))
    return out


def paper_tables() -> dict:
    m = macros()
    stanza_head = ["Server"] + [f"{a}: {b}" for a in ("Tutti insieme", "Uno ogni 2 s", "Giro registrato")
                                for b in ("primo pezzo [s]", "attesa [s]", "stanza [s]")]
    res = ROOT / "benchmarks" / "results"
    mav2 = (res / "meshanything_corretto_20261220" / "summary.md").read_text(encoding="utf-8")
    mip = (res / "meshinpainting_pc_superficie_20261221" / "tabella.md").read_text(encoding="utf-8")
    m1 = re.search(r"\*\*stanza\*\* \| \*\*\d+\*\* \| \*\*([\d,]+)\*\* \| \*\*\d+\*\* \| \*\*([\d,]+)\*\*", mav2)
    m2 = re.search(r"\*\*media\*\* \| \*\*([\d,]+)\*\* \| \*\*([\d,]+)\*\*", mip)
    models = paper_rows("sidebar:Other Models on the Same GPU", m)
    for r in models:  # the same name for both inputs in the paper: here as in tables 1-4
        if r[0] == "MeshInPainting" and r[1] == "nuvola":
            r[0] = "MeshInPainting punti"
    return {
        "modelli": (
            "5. Modelli da schizzo e da nuvola sulla stessa GPU (RTX 3090)",
            ["Modello", "Ingresso", "Secondi per oggetto", "Passo [ms]", "F-score", "Fermati al limite"],
            models,
            ["I 12 oggetti della stanza, uno alla volta, pesi e calcoli a 16 bit. I modelli da nuvola partono dalla "
             "nuvola rada di ogni oggetto, 2048 punti con le normali stimate dal server. Mediane sugli oggetti: secondi "
             "per oggetto, passaggio del decoder, F-score. Fermati al limite = oggetti fermati al limite di token, con "
             "la mesh incompleta. Per i modelli da nuvola i secondi sono quelli del server, normali e F-score compresi.",
             f"(a) Il bidone va fuori controllo fino a {m['TrashTokensBig']} token e non si decodifica. (b) Tre semi: 35 "
             "mesh e una vuota. (c) Passaggi del suo decoder dei vertici; le facce arrivano in un solo passo.",
             "Misure del 17-18 dicembre, con l'ingresso di allora per i modelli da nuvola. Dopo (20-21 dicembre) "
             "l'ingresso è stato corretto sul server: facce trovate nella nuvola e punti presi su di esse, più "
             "campioni insieme per MeshAnything V2. F medio sulla stanza, misurato sulla GT 1030: MeshAnything V2 "
             f"{m1.group(1)} → {m1.group(2)}, MeshInPainting punti {m2.group(1)} → {m2.group(2)}. I tempi con l'ingresso "
             "corretto sono nelle tabelle 1-4."], None),
        "stanza": (
            "6. La stanza di 12 oggetti sull'Edge, GT 1030 e RTX 3090",
            stanza_head, paper_rows("tab:edge", m),
            ["Secondi: mediana (più lungo) del primo pezzo e dell'attesa della mesh completa, poi il tempo finché tutta "
             "la stanza è pronta, per tre modi di arrivo degli oggetti. Medie di cinque prove con 8 e 12 posti, di due "
             "nelle altre. Server di partenza = quello senza motore a passaggi, un oggetto alla volta, decoder a 16 bit.",
             f"(a) {m['TrashBig']} s sono del bidone, che questo server a 16 bit scrive con {m['TrashTokensBig']} token "
             "su questa GPU."], "più lungo"),
        "visore": (
            "7. Tre sessioni sul Quest 2 in Wi-Fi (Edge GT 1030)",
            ["", "Uno alla volta", "Motore a passaggi", "Sistema completo"], paper_rows("tab:quest", m),
            ["12 oggetti, la persona libera di guardarsi intorno. Secondi: mediana (più lungo); display: mediana "
             "(minimo) dei frame al secondo."], "più lungo (display: minimo)"),
        "strategie": (
            "8. Dove girano encoder e decoder",
            ["", "Encoder", "Decoder", "Primo pezzo", "Stanza pronta", "Guadagno", "Display [fps]", "Se si perde l'Edge"],
            paper_rows("tab:strategies", m),
            ["La stessa stanza con lo stesso modello (MeshInPainting), i 12 oggetti chiesti insieme. Guadagno = quante "
             "volte prima la stanza è pronta rispetto al visore da solo.",
             "(a) Composto dal tempo di ogni oggetto nella sessione con la divisione fissa, dove la persona si guardava "
             "intorno; la panca, mai in vista, ha il tempo del visore da solo. (b) Tempi misurati sul PC (tabella 6, GT "
             "1030); il display è quello delle sessioni della tabella 7. Primo pezzo: mediana sugli oggetti."], None),
        "riserva": (
            "9. L'Edge che sparisce mentre genera 12 oggetti",
            ["L'Edge è", "Finite dal visore", "Fatte dal visore", "Ripresa", "Mesh identiche"], paper_rows("tab:lost", m),
            ["Editor di Unity con il server vero. Finite = mesh completate dal visore partendo dai token dell'Edge; "
             "fatte = generate dal visore da zero; ripresa = tempo mediano dal turno di un oggetto interrotto al suo "
             "token nuovo successivo."], None),
        "byte": (
            "10. Cosa può viaggiare fra Edge e visore, per oggetto",
            ["Dato", "Dimensione"], paper_rows("tab:bytes", m), ["Per i 12 oggetti della stanza, MeshInPainting."], None),
        "bit": (
            "11. Oggetti su 12 che tengono esattamente gli stessi token con meno bit",
            ["Cambiamento", "Stessi token"], paper_rows("tab:same", m),
            ["MeshInPainting, i 12 oggetti della stanza: quanti hanno gli stessi token del riferimento quando qualcosa "
             "è calcolato o salvato con meno bit."], None),
    }


# ----------------------------------------------------------------------------- all the tables
def all_tables() -> dict:
    """key -> (title, head, rows, notes, what the number in brackets is, for the Excel)."""
    from benchmarks import claudia_chiamata as cc
    models = cc.data()
    t, nt = cc.tables(models), cc.notes(models)
    out = {}
    for key, title in (("chiamata", "1. Tempo di chiamata al server con la RTX 3090 (mediane sugli oggetti)"),
                       ("oggetti", "2. Tempo di chiamata per oggetto [s]"),
                       ("primo", "3. Primo pezzo per oggetto [s]"),
                       ("rete", "4. Rete per oggetto [s] (chiamata − tempo del server)")):
        head, rows = t[key]
        out[key] = (title, head, rows, nt[key], None)
    out.update(paper_tables())
    return out


SHEETS = {"chiamata": "1 Chiamata", "oggetti": "2 Chiamata per oggetto", "primo": "3 Primo pezzo", "rete": "4 Rete",
          "modelli": "5 Schizzi e nuvole", "stanza": "6 Stanza sull'Edge", "visore": "7 Sessioni Quest 2",
          "strategie": "8 Encoder e decoder", "riserva": "9 Edge perso", "byte": "10 Dati", "bit": "11 Meno bit"}


def markdown(tabs: dict) -> str:
    out = ["# Tabelle per Claudia (21 dicembre 2026)", "",
           "Generato da `python -m benchmarks.claudia_tabelle` (non modificare a mano). In `docs/incontro/`: lo stesso "
           "come PDF ed Excel. Tabelle 1-4: tempi di chiamata con la RTX 3090. Tabelle 5-11: le tabelle del paper.", ""]
    for title, head, rows, notes, _ in tabs.values():
        out += [f"## {title}", "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        out += ["| " + " | ".join(r) + " |" for r in rows] + [""] + [f"- {n}" for n in notes] + [""]
    return "\n".join(out)


def latex(tabs: dict) -> str:
    def esc(x: str) -> str:
        return (x.replace("--", "-{}-").replace("%", r"\%").replace("&", r"\&").replace("_", r"\_").replace("∼", r"$\sim$")
                .replace("–", "--").replace("−", "$-$").replace("→", r"$\to$").replace("   ", r"\quad "))

    def head_cell(x: str) -> str:
        x = esc(x)
        if " [" in x or ": " in x:
            x = r"\makecell{" + x.replace(": ", r":\\{}").replace(" [", r"\\{}[") + "}"
        return rf"\textbf{{{x}}}"

    out = [r"\documentclass[9pt]{extarticle}", r"\usepackage[a4paper,landscape,margin=1.3cm]{geometry}",
           r"\usepackage[T1]{fontenc}", r"\usepackage[utf8]{inputenc}", r"\usepackage[italian]{babel}",
           r"\usepackage{lmodern,booktabs,makecell,adjustbox,needspace,enumitem}", r"\setlength{\parindent}{0pt}",
           r"\begin{document}", r"{\Large\bfseries Tabelle per Claudia}\par\smallskip",
           r"21 dicembre 2026. Tabelle 1-4: tempo di chiamata al server con la RTX 3090, dalle sessioni con il Quest 2. "
           r"Tabelle 5-11: le tabelle del paper.\par\medskip"]
    for title, head, rows, notes, _ in tabs.values():
        cols = "l" + "c" * (len(head) - 1)
        out += [r"\needspace{" + str(min(len(rows) + 9, 32)) + r"\baselineskip}", rf"\section*{{{esc(title)}}}",
                r"\begin{center}\small\setlength{\tabcolsep}{4pt}", r"\begin{adjustbox}{max width=\linewidth}",
                r"\begin{tabular}{" + cols + "}", r"\toprule", " & ".join(head_cell(h) for h in head) + r" \\", r"\midrule"]
        for r in rows:
            if all(c == "" for c in r[1:]):   # a group of rows (the GPU in table 6)
                out.append(rf"\multicolumn{{{len(head)}}}{{l}}{{\emph{{{esc(r[0])}}}}} \\")
            else:
                out.append(" & ".join(esc(c) for c in r) + r" \\")
        out += [r"\bottomrule", r"\end{tabular}", r"\end{adjustbox}", r"\end{center}",
                r"\begin{itemize}[leftmargin=*,itemsep=1pt]\footnotesize"]
        out += [rf"\item {esc(n)}" for n in notes] + [r"\end{itemize}"]
    return "\n".join(out + [r"\end{document}", ""])


# ----------------------------------------------------------------------------- Excel
def number(cell: str):
    """'2,5' -> 2.5, '0,7–3,9' -> (0.7, 3.9), '105,9 (213)' -> (105.9, 213), '1,9 s' -> 1.9; text stays text."""
    c = cell.strip()
    if c in ("", "–"):
        return None
    f = lambda s: float(s.replace(",", "."))  # noqa: E731
    try:
        if re.fullmatch(r"[\d,]+–[\d,]+", c):
            a, b = c.split("–")
            return f(a), f(b)
        if re.fullmatch(r"[\d,]+ \([\d,]+\)", c):
            a, b = c[:-1].split(" (")
            return f(a), f(b)
        return f(re.sub(r" s$", "", c))
    except ValueError:
        return cell


def numeric(tabs: dict) -> dict:
    """For claudia_xlsx.build: numbers as numbers; a range or 'median (longest)' column becomes two columns."""
    out = {}
    for key, (title, head, rows, notes, bracket) in tabs.items():
        # a column with some "a (b)" or "a–b" cells becomes two columns; its text cells ("come la mesh") stay in the first
        split = [i > 0 and any(isinstance(number(r[i]), tuple) for r in rows) for i in range(len(head))]
        new_head = []
        for h, sp in zip(head, split):
            if not sp:
                new_head.append(h)
            elif "min–max" in h:
                new_head += [h.replace("min–max", "min"), h.replace("min–max", "max")]
            else:
                new_head += [h + " mediana", h + f" {bracket or 'tra parentesi'}"]
        new_rows = []
        for r in rows:
            nr = []
            for c, sp in zip(r, split):
                v = number(c)
                nr += (list(v) if isinstance(v, tuple) else [v, None]) if sp else [v if not isinstance(v, tuple) else c]
            new_rows.append(nr)
        out[SHEETS[key]] = (new_head, new_rows, [title] + notes)
    return out


def xlsx() -> None:
    sys.path.insert(0, str(ROOT / "benchmarks"))
    from claudia_xlsx import build
    from openpyxl import load_workbook
    build(json.loads((WORK / f"{NAME}.json").read_text(encoding="utf-8")), XLSX)
    wb = load_workbook(XLSX)
    for ws in wb:  # claudia_xlsx writes the 10 Dec tables' source under each sheet: this one's instead
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("Celle vuote: non misurato."):
                    c.value = ("Celle vuote: non misurato. Fonte: python -m benchmarks.claudia_tabelle (tabelle 1-4: "
                               "sessioni in benchmarks/results/quest; 5-11: le tabelle del paper).")
    wb.save(XLSX)
    print("written", XLSX)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xlsx", action="store_true", help="only the Excel, from the JSON (run with py -3)")
    ap.add_argument("--no-pdf", action="store_true")
    a = ap.parse_args(argv)
    if a.xlsx:
        xlsx()
        return 0
    tabs = all_tables()
    WORK.mkdir(parents=True, exist_ok=True)
    MD.write_text(markdown(tabs), encoding="utf-8")
    (WORK / f"{NAME}.json").write_text(json.dumps(numeric(tabs), ensure_ascii=False, indent=1), encoding="utf-8")
    tex = WORK / f"{NAME}.tex"
    tex.write_text(latex(tabs), encoding="utf-8")
    print("written", MD, "and", tex)
    if not a.no_pdf:
        r = subprocess.run(["latexmk", "-pdf", "-interaction=nonstopmode", "-norc", tex.name], cwd=WORK,
                           capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"latexmk failed: see {WORK / (NAME + '.log')}")
        shutil.copyfile(WORK / f"{NAME}.pdf", PDF)
        print("written", PDF)
    return 0


if __name__ == "__main__":
    sys.exit(main())
