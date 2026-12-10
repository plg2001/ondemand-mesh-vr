"""The tables for Claudia as an Excel file: one sheet per table, the numbers as numbers (min and max in their own
columns) so they can be copied, the notes under each table.

It reads the JSON that `python -m benchmarks.claudia_tables` writes and needs only openpyxl, so it can run with any
Python that has it (the project's .venv does not):

    py -3 benchmarks/claudia_xlsx.py            # docs/incontro/tabelle_claudia.json -> docs/incontro/tabelle_claudia.xlsx
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build(data: dict, out: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    font = Font(name="Arial", size=10)
    bold = Font(name="Arial", size=10, bold=True)
    small = Font(name="Arial", size=9, color="555555")
    fill = PatternFill("solid", start_color="E6E8E3")
    line = Side(style="thin", color="B2B6B0")
    wb = Workbook()
    wb.remove(wb.active)
    for name, (head, rows, notes) in data.items():
        ws = wb.create_sheet(name)
        ws.append(head)
        for c in ws[1]:
            c.font, c.fill = bold, fill
            c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
            c.border = Border(bottom=line)
        for row in rows:
            ws.append(row)
        for r in ws.iter_rows(min_row=2, max_row=1 + len(rows)):
            for c in r:
                c.font = font
                if isinstance(c.value, (int, float)):
                    c.number_format = "0.000" if abs(c.value) < 1 else "0.0" if c.value < 100 else "0"
                    c.alignment = Alignment(horizontal="right")
        ws.row_dimensions[1].height = 42
        for i, h in enumerate(head, start=1):
            width = max(len(str(h)) * 0.55, max((len(str(r[i - 1])) for r in rows if r[i - 1] is not None), default=4))
            ws.column_dimensions[get_column_letter(i)].width = max(9, min(18, width + 2))
        ws.freeze_panes = "B2"
        for k, note in enumerate(notes):
            c = ws.cell(row=len(rows) + 3 + k, column=1, value=note)
            c.font = small
        ws.cell(row=len(rows) + 4 + len(notes), column=1,
                value="Celle vuote: non misurato. Fonte: python -m benchmarks.claudia_tables (sessioni in "
                      "benchmarks/results/quest e benchmarks/results/edge_stadi_20261210).").font = small
    wb.save(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", type=Path, default=ROOT / "docs" / "incontro" / "tabelle_claudia.json")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "incontro" / "tabelle_claudia.xlsx")
    args = ap.parse_args(argv)
    build(json.loads(args.json.read_text(encoding="utf-8")), args.out)
    print(f"written {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
