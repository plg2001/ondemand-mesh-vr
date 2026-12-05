# Thesis (LaTeX, English)

Class **sapthesis** 5.1 (CTAN, Francesco Biccari), the class Sapienza's page "Thesis layout and logo" points
to for LaTeX; it ships with MiKTeX, Sapienza logo included. Manual: `texdoc sapthesis`.
The thesis is written in English, so the title page also carries the Italian title (`\alttitle` in `main.tex`).

## Build

From `thesis/` (MiKTeX installs missing packages by itself):

```powershell
latexmk
```

The PDF and the intermediate files end up in `thesis/build/` (git-ignored): open `build/main.pdf`.
`latexmk -pvc` rebuilds on every save; `latexmk -C` cleans everything.
In VS Code with LaTeX Workshop just open `main.tex`: it uses the same `latexmkrc`. latexmk is a Perl script and
Windows has no Perl on its PATH: `.vscode/settings.json` runs MiKTeX's `latexmk.pl` with Git for Windows' Perl
(`C:\Program Files\Git\usr\bin\perl.exe`); from PowerShell use the same command, or `latexmk` from Git Bash.

## Layout

- `main.tex`: preamble, title page (fields marked `TODO` to fill in), chapter order
- `frontmatter/`: abstract, acknowledgments
- `chapters/01..08`: one file per chapter, with its sections and a `\todo{...}` (red in the PDF) on what goes there
- `appendices/`: reproducibility
- `figures/`: images (`\includegraphics{name}`, no path)
- `bibliography.bib`: biblatex + biber; entries marked `% TODO verify` must be checked

Model names: `\meshpad`, `\mip`, `\mav`, `\fastmesh`, `\tmg`, `\quest`.
References with `\cref{chap:evaluation}` ("Chapter 7"); numbers with `\num{0.59}`.

## Where the content comes from

| Chapter | Source in the repository (docs/ is in Italian) |
|---|---|
| 3 System | `README.md` §8, `CLAUDE.md` (architecture) |
| 4 Point clouds | `docs/metodologia_benchmark.md`, `docs/risultati_benchmark.md`, `docs/requisiti_calcolo.md` |
| 5 Sketches | `docs/stato_progetto.md` §0.1-0.3, §0.8; `README.md` §9, 9.6 |
| 6 On the headset | `docs/stato_progetto.md` §0.4-0.9; `README.md` §9.2-9.7 |
| 7 Evaluation | `docs/tabella_tesi.md` (`python -m benchmarks.thesis_table`) |

## Sapienza's rules ("Thesis layout and logo" page)

Submission as PDF only, with the online graduation application; the logo goes only on the cover and title page,
never separating the cherub from the wordmark and never in a centred layout (sapthesis already complies).
