# MeshInPainting da nuvole di punti (`meshinpainting_pc`): progetto

**Scopo**: provare `spec_point_cloud_cong` di Claudia come gli altri modelli da nuvole di punti, sul server Edge, e
confrontarlo con MeshAnything V2 e FastMesh. Niente visore. Niente commit né push senza richiesta.

## Il modello

`args.yaml`: `cond_mode: point_cloud`, `joint_speculator: true`. Encoder di MeshAnything V2 congelato (257 token, già
dentro `addition.pth`), niente RADIO, decoder `ShapeLlama` di MeshInPainting, speculatore IBM come `spec_long`.
Codice: `third_party/MeshInPainting` al commit già fissato (`e061b8c`; `e15c494` cambia solo il README).

## Approcci

1. **Modello a parte `meshinpainting_pc`** (scelto): sottoclasse del wrapper di MeshInPainting che prende punti.
2. Variante di `meshinpainting`: meno codice, ma un nome solo per schizzi e punti confonde server e risultati.

## Decisioni

- Ingresso: come MeshAnything V2 (bbox centrato, |coordinata| massima 0,9995, 8192 righe xyz + normale); l'uscita sta in
  [-0,5, 0,5] con lato lungo 1, quindi `output_scale = 0.9995 / 0.5`.
- Confronto alla pari: stessi 2048 punti degli altri. A parte, il caso migliore (8192 punti veri con normali vere).
- Pesi in `checkpoints/meshinpainting/spec_point_cloud_cong/` (3 file, scaricati da `setup_models.py`).
- Verifica: il suo `load_add_model` + `generate()` contro il wrapper, stessi token e triangoli (CPU fp32).
- Server `--backend model --model meshinpainting_pc` (l'app manda punti perché `/health` dice `input points`);
  EdgeControl: nella lista «Altro…» dell'Edge e nei Risultati.
- Adattamenti solo a runtime in `models/mesh_wrappers/`; nessun pacchetto nuovo.
