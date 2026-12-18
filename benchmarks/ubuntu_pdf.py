"""Turn the tabelle.md written by benchmarks.ubuntu_tables into a PDF.

    py -3 benchmarks/ubuntu_pdf.py benchmarks/results/ubuntu3090_<ts> [--out FILE.pdf]

Stdlib only: the markdown (headings, tables, bullet notes) becomes a landscape A4 HTML page,
printed to PDF by Edge or Chrome in headless mode (one of them is on every Windows PC).
Rows marked "limite token" are shaded, the median row is bold.
"""
from __future__ import annotations

import argparse
import html
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "google-chrome", "chromium", "chromium-browser",
]

CSS = """
@page { size: A4 landscape; margin: 11mm 10mm; }
body { font-family: 'Latin Modern Roman', 'Cambria', 'Times New Roman', serif; color: #111; font-size: 9.5pt; }
h1 { font-size: 15pt; font-weight: normal; text-align: center; margin: 0 0 5mm; }
h2 { font-size: 11.5pt; margin: 4mm 0 1.5mm; break-after: avoid; }
section { break-inside: avoid; }
table { border-collapse: collapse; width: 100%; margin-bottom: 1mm; border-top: 1pt solid #000; border-bottom: 1pt solid #000; }
th, td { padding: 0.9mm 1.6mm; text-align: right; white-space: nowrap; }
th { border-bottom: 0.5pt solid #000; font-style: italic; font-weight: normal; font-size: 8.5pt; }
td:first-child, th:first-child { text-align: left; }
td:nth-child(2), th:nth-child(2), td:nth-child(3), th:nth-child(3) { text-align: left; }
tr.med td { font-weight: bold; border-top: 0.4pt solid #000; }
tr.trunc td { background: #fbeccb; }
ul { margin: 0.5mm 0 0 4mm; padding: 0; color: #333; font-size: 8pt; }
"""


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def render(md: str) -> str:
    out: list[str] = []
    lines = md.splitlines()
    i, open_section = 0, False
    while i < len(lines):
        line = lines[i]
        if line.startswith("# "):
            out.append(f"<h1>{html.escape(line[2:])}</h1>")
        elif line.startswith("## "):
            if open_section:
                out.append("</section>")
            out.append(f"<section><h2>{html.escape(line[3:])}</h2>")
            open_section = True
        elif line.startswith("|"):
            head = cells(line)
            i += 2  # skip the |---| row
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(cells(lines[i]))
                i += 1
            wide = " class=\"wide\"" if len(head) > 9 else ""
            t = [f"<table{wide}><tr>" + "".join(f"<th>{html.escape(h)}</th>" for h in head) + "</tr>"]
            for r in rows:
                cls = " class=\"med\"" if r[0] == "mediana" else (
                    " class=\"trunc\"" if any("limite token" in c for c in r) else "")
                t.append(f"<tr{cls}>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>")
            t.append("</table>")
            out.append("".join(t))
            continue
        elif line.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(f"<li>{html.escape(lines[i][2:])}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        i += 1
    if open_section:
        out.append("</section>")
    return f"<!doctype html><meta charset='utf-8'><style>{CSS}</style>" + "\n".join(out)


def find_browser() -> str:
    for b in BROWSERS:
        if os.path.isfile(b) or shutil.which(b):
            return b
    raise SystemExit("no Edge/Chrome found to print the PDF")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    md = (a.run_dir / "tabelle.md").read_text(encoding="utf-8")
    out = (a.out or a.run_dir / "tabelle.pdf").resolve()
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "tabelle.html"
        page.write_text(render(md), encoding="utf-8")
        subprocess.run([find_browser(), "--headless", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={Path(tmp) / 'profile'}",
                        f"--print-to-pdf={out}", page.as_uri()],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
