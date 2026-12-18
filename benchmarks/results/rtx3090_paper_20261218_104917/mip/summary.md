# MeshInPainting spec_long su schizzi (2026-12-18 10:22)

- Dispositivo: decoder **cuda** (NVIDIA GeForce RTX 3090), encoder RADIO **cuda**, precisione fp16-full, attenzione sdpa-shim
- Caricamento del modello: 1.6 s (picco RAM 5.00 GB)
- Vista degli schizzi: azimut 45°, elevazione 30°; generazione greedy; limite 180 s
- Accuratezza rispetto alla nuvola densa della mesh originale (F-score all'1% della diagonale, Chamfer-L2), sia com'è uscita sia ruotata nel modo migliore attorno all'asse verticale (il modello sceglie da solo il davanti di un oggetto).

| Forma | Seme | Esito | Triangoli | Token | Passi decoder | Encoder [s] | Generazione [s] | ms/passo (p50) | Totale [s] | VRAM picco [MiB] | F-score com'è | F-score ruotata | rotazione | Chamfer-L2 ruotata |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| scatola | 0 | ok | 12 | 42 | 14 | 0.04 | 0.2 | 10 | 0.3 | 1724 | 0.36 | 0.36 | 180° | 0.00048 |
| sedia tonda | 0 | ok | 184 | 872 | 320 | 0.01 | 3.2 | 10 | 3.6 | 1742 | 0.32 | 0.32 | 0° | 0.00277 |
| tavolo | 0 | ok | 70 | 349 | 129 | 0.01 | 1.3 | 10 | 1.5 | 1737 | 0.40 | 0.40 | 0° | 0.00843 |
| libreria | 0 | ok | 38 | 855 | 321 | 0.01 | 3.2 | 10 | 3.6 | 1741 | 0.06 | 0.13 | 165° | 0.00610 |
| lampada | 0 | ok | 44 | 222 | 82 | 0.01 | 0.8 | 10 | 0.9 | 1736 | 0.38 | 0.50 | 240° | 0.00071 |
| panca | 0 | ok | 113 | 590 | 220 | 0.01 | 2.2 | 10 | 2.4 | 1729 | 0.12 | 0.10 | 15° | 0.00649 |
| cylinder | 0 | ok | 92 | 359 | 127 | 0.01 | 1.3 | 10 | 1.4 | 1733 | 0.04 | 0.23 | 270° | 0.00598 |
| microonde | 0 | ok | 110 | 479 | 173 | 0.01 | 1.7 | 10 | 1.9 | 1731 | 0.25 | 0.24 | 210° | 0.00599 |
| cestino | 0 | ok | 76 | 8348 | 3288 | 0.01 | 46.8 | 12 | 51.3 | 2165 | 0.01 | 0.02 | 210° | 0.04215 |
| monitor | 0 | ok | 78 | 862 | 328 | 0.01 | 3.3 | 10 | 3.8 | 1824 | 0.31 | 0.31 | 0° | 0.00192 |
| portatile | 0 | ok | 57 | 740 | 284 | 0.01 | 2.8 | 10 | 3.1 | 1737 | 0.29 | 0.30 | 15° | 0.00430 |
| tavolo tondo | 0 | ok | 76 | 332 | 120 | 0.01 | 1.2 | 10 | 1.4 | 1735 | 0.01 | 0.26 | 60° | 0.00649 |
