# meshinpainting_pc: piano (eseguito in sessione, senza commit)

Spec: `docs/superpowers/specs/2026-12-10-meshinpainting-points-design.md`

1. `tests/test_meshinpainting_pc.py` (prima): registry (`mip_pc`), repo/pesi in `setup_models`, normalizzazione uguale
   a `point_cloud_from_mesh` di Claudia, spec e cache KV, architettura su meta, `generate` con un modello finto.
2. `meshpad.py`: `_run(data, limit, seed, sampling)` e `finish_encoder(model, enc_dev)` estratti;
   `meshinpainting_pc.py`, `registry.py`, `setup_models.py`, `specs/meshinpainting_pc.yaml`, `flops.py` (`kv_d_model`),
   `test_inference.py` (token del modello quando un passo ne fa più di uno).
3. `edge/`: `tokens` nel log per i modelli da punti, aiuto di `--model`; EdgeControl: «Altro…» e Risultati, rebuild.
4. `models/check_meshinpainting_pc.py`.
5. `benchmarks/points_scene.py` (client del server: tempi, token, F-score, mesh), `test_inference` su `data/inputs`.
6. Stesse misure con MeshAnything V2 e FastMesh (pesi ricopiati da D:), immagini di confronto.
7. `docs/stato_progetto.md`, README, CLAUDE.md. `python -m pytest -q tests` alla fine.
