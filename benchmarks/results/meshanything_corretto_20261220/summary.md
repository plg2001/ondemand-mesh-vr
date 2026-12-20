# MeshAnything V2 con l'ingresso corretto: i 12 oggetti di demo_room

Ingresso: i 2048 punti che manda il visore. Server Edge su NVIDIA GeForce GT 1030 (fp16), 4 campioni insieme (`mesh_wrappers/surface.py`, `mesh_wrappers/race.py`), una prova per oggetto, `benchmarks/points_scene.py`. "Prima": `ubuntu3090_20261217_160112/mav2`, RTX 3090, stessi punti ripetuti e normali stimate con Open3D.

| Oggetto | Prima: passi | Prima: F-score | Adesso: passi | Adesso: F-score | Adesso: server [s] | Limite [s] |
|---|---|---|---|---|---|---|
| box_01 | 1440 | 0,70 | 223 | 0,59 | 24,9 | 300 |
| chair_01 | 10082 | 0,49 | 843 | 0,60 | 121,8 | 120 |
| table_01 | 10082 | 0,35 | 573 | 0,67 | 62,9 | 300 |
| bookcase_01 | 7305 | 0,23 | 961 | 0,74 | 172,5 | 300 |
| lamp_01 | 7607 | 0,71 | 271 | 0,90 | 28,0 | 300 |
| bench_01 | 9995 | 0,38 | 843 | 0,59 | 121,8 | 120 |
| cylinder_01 | 10082 | 0,63 | 845 | 0,74 | 120,8 | 120 |
| microwave_01 | 10082 | 0,28 | 804 | 0,38 | 120,6 | 120 |
| trashcan_01 | 10082 | 0,69 | 845 | 0,67 | 120,6 | 120 |
| monitor_01 | 3372 | 0,49 | 308 | 0,92 | 32,1 | 300 |
| laptop_01 | 6874 | 0,03 | 192 | 0,58 | 20,4 | 300 |
| roundtable_01 | 10082 | 0,53 | 805 | 0,53 | 120,8 | 120 |
| **stanza** | **97085** | **0,46** | **7513** | **0,66** | | |

Dove il tempo è quello del limite (120 s) nessun campione aveva finito: la mesh è quella che copriva di più i punti, ancora da finire. `confronto.png`: originale, prima, adesso. `grezzi/`: i log delle quattro prove.
