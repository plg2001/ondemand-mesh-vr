# Thesis (LaTeX, English)

Class **sapthesis** 5.1 (CTAN, Francesco Biccari), the class Sapienza's page "Thesis layout and logo" points
to for LaTeX; it ships with MiKTeX, Sapienza logo included. Manual: `texdoc sapthesis`.
The thesis is written in English; the title page carries the English title only.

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

- `main.tex`: preamble, title page (the title is still to be agreed with the advisor), chapter order
- `frontmatter/`: abstract, acknowledgments
- `chapters/01..08`: one file per chapter, with its sections
- `appendices/a..c`: point clouds (the first phase), the code on the headset, reproducibility
- `figures/`: images (`\includegraphics{name}`, no path)
- `bibliography.bib`: biblatex + biber; entries marked `% TODO verify` must be checked

Since 30 December 2026 the chapters follow the outline of [`docs/indice_tesi.md`](../docs/indice_tesi.md) (in Italian), built on one question: how
many headsets can one Edge serve. **They hold notes, not text yet.** Every section has a `notes` list, to be replaced by the text, which says

- what goes in the section, with its numbers;
- `\source{...}` ("From:" in the PDF): where the content and the numbers are. "Article" is `paper/main.tex`;
- `\todo{...}` (red in the PDF): what is still missing or to be decided.

Chapters 3 to 5 start from the article, chapters 6 and 7 are new. Order of writing: 6 and 7, then 5, 4 and 3, then 2, then 8, 1 and the
abstract.

Model names: `\meshpad`, `\mip`, `\mav`, `\fastmesh`, `\tmg`, `\quest`; files of the repository: `\file{edge/server.py}`.
References with `\cref{chap:how-many}` ("Chapter 7"), `\cref{app:on-device}` ("Appendix B"); numbers with `\num{0.59}`.
The keys of `bibliography.bib` are the article's: text moved from `paper/main.tex` keeps its `\cite`.

## Sapienza's rules ("Thesis layout and logo" page)

Submission as PDF only, with the online graduation application; the logo goes only on the cover and title page,
never separating the cherub from the wordmark and never in a centred layout (sapthesis already complies).
