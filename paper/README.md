# Paper: Edge-Assisted Autoregressive Mesh Generation for Standalone VR: Batched Decoding, Token Streaming, and On-Device Fallback

Feature article for **IEEE Computer Graphics and Applications** (the magazine of `CG_A_Claudia_Melis_Tonti.pdf`, the model
for its layout). PDF: `build/main.pdf`.

## The magazine's rules (author information page, read on 14 December 2026)

- At most **14 pages** with everything in them; abstract up to **150 words**; at most **20 references** (those cited only in
  a sidebar do not count). At submission the magazine asks for its own template; ours is `cgamag.cls`, by choice.
- Text, figures, or code made with AI must be disclosed in the acknowledgments: the system, the sections, the extent.
- Biographies of the authors; sidebars of 200-500 words are welcome, and so is a 2-3 minute video.

## Build

```powershell
latexmk
```

from `paper/` (Git Bash, or VS Code with LaTeX Workshop, as for `thesis/`). The template is ours: `cgamag.cls`, written from
scratch to look like the magazine.

## Where things come from

| File | What |
|---|---|
| `scripts/edge_runs.py` | the repeated measurements on the Edge -> `benchmarks/results/paper_edge_20261214/` |
| `scripts/fig_plots.py` | the charts and the table of the Edge, from the raw measurements (`py -3`, matplotlib) |
| `scripts/fig_meshes.py`, `render.py` | the mesh images (ray casting on the CPU, project `.venv`) |
| `scripts/app_frames.py`, `PaperFrames.cs` | runs the real app (Unity editor) with the real server and takes its pictures -> `benchmarks/results/paper_app_20261214/` (about 4 min, Unity closed) |
| `scripts/fig_app.py` | cuts Figure 1 out of those pictures |
| `scripts/check_numbers.py` | recomputes every number of the text -> `generated/numbers.md` |
| `scripts/check_meshes.py` | are the headset's meshes the Edge's, triangle by triangle (`py -3`, numpy); `check_numbers.py` runs it too |
| `figures/system.tex`, `figures/strip.tex` | the two drawings (TikZ) |
| `references.bib` | 20 references, each with the page it was checked on |
| `references_extra.bib` | 10 more (17 Dec, see "Extra references"), each with the page it was checked on |

After a change to the measurements: `py -3 scripts/fig_plots.py`, `py -3 scripts/check_numbers.py`, `latexmk`.

## Extra references (17 Dec 2026)

Claudia asked for at least 30 references, so 10 were added in `references_extra.bib` (30 in all). CG&A's author information
page (re-read on 17 Dec) allows **20** in a non-survey article and 40 in a survey, and says a first submission above that
"will not proceed". **Claudia confirmed the 30 on 18 Dec.** Should the editor ask for 20: in `main.tex` set `\bibliography{references}` and
remove the citations `transformer`, `occnet` (introduction), `edgecomputing` (the Edge), `polygen`, `meshxl`, `speculative`,
`progressive`, `flashback`, `edgear`, `vllm` (Related Work), with the sentences that introduce PolyGen, MeshXL, FlashBack,
Liu et al. and vLLM. Citations in a sidebar do not count toward the limit.

## To confirm before submitting

1. Authors, their order, affiliations, biographies, and contacts (`% TO CONFIRM` in `main.tex`).
2. The AI disclosure in the acknowledgments, after the authors have reviewed the text.

The central point, decided on 18 Dec: **a standalone headset without an Edge is hardly worth it when an Edge is within reach**
(466 s against 25.5 for the room, same meshes). It opens the abstract and the introduction, it is the first contribution, and
Table 6 (where encoder and decoder run) and the section "With and without an Edge" carry the evidence.

Decided on 18 Dec: no funding is acknowledged; our code and measurements are public (footnote with the repository's
link in Implementation Details); nothing is said about the availability of MeshInPainting's weights, which are Claudia's.

## The sessions of 16 December

Labelled «quest 3», they ran with another Edge, a PC with a GTX 1080 Ti (engine in fp32): `quest/20261216_101344_wifi` (Quest 3S, all from
the Edge), `20261216_102209_wifi` (Quest 3S, encoder on the Edge, decoder on the headset), `20261216_104128_usb` (the same
with a Quest 2: `getprop ro.product.model` says so, despite the label). The headset is a Quest 3S, not a Quest 3. In the
paper: «Another Edge, another headset» (On the headset) and the limitations; the session of 102209 also had a clock jump
and a 143 s chair, so its room time is not used.

## The RTX 3090 (lab PC, 18 Dec)

Measured by the other chat with the same scripts (`edge_runs.py --out`, `step_timing.py`, `check_passes.py`,
`test_meshpad_batch.py`, `points_scene.py`); every folder has a `system.json`. In the paper: the lower half of Table 3
(`fig_plots.py` reads `paper_edge_rtx3090` as `BIG`), the RTX 3090 in Figure 2 (`analisi_passaggi_rtx3090`), «A larger GPU»
in Experiments, the comparison with Say It, See It in the Discussion, the limitations, and the sidebar «Other Models on the
Same GPU» (`rtx3090_paper_20261218_104917/{mip,meshpad,mav2,fastmesh,mip_pc}`, `meshpad_batch_rtx3090`,
`ubuntu3090_veri_20261217_234739/mav2`). The old 16-bit server on the RTX 3090 writes the trash can with 8,348 tokens
(841 on the GT 1030): its room time is quoted with that said, and the other 11 objects apart. The engine's meshes are
byte-identical on the two GPUs. FastMesh (arXiv) is cited only in the sidebar, so it does not count toward the 30.

## Still worth adding

- Pictures or a video recorded in the headset. Figure 1 comes from the Unity editor; the magazine also takes a 2-3 minute video.
