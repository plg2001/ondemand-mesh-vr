# MeshInPainting su schizzi (2026-12-03 11:05)

- Dispositivo: decoder **cuda** (NVIDIA GeForce GT 1030), encoder RADIO **cpu**, precisione fp16-full, attenzione sdpa-shim
- Caricamento del modello: 14.4 s (picco RAM 3.65 GB)
- Vista degli schizzi: azimut 45°, elevazione 30°; generazione greedy; limite 180 s
- Accuratezza rispetto alla nuvola densa della mesh originale (F-score all'1% della diagonale, Chamfer-L2), sia com'è uscita sia ruotata nel modo migliore attorno all'asse verticale (il modello sceglie da solo il davanti di un oggetto).

| Forma | Seme | Esito | Triangoli | Token | Passi decoder | Encoder [s] | Generazione [s] | ms/passo (p50) | Totale [s] | VRAM picco [MiB] | F-score com'è | F-score ruotata | rotazione | Chamfer-L2 ruotata |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| scatola | 0 | ok | 12 | 42 | 42 | 2.74 | 3.1 | 60 | 7.0 | 344 | 0.59 | 0.59 | 0° | 0.00025 |
| cylinder | 0 | ok | 92 | 359 | 359 | 2.11 | 22.1 | 59 | 25.1 | 347 | 0.04 | 0.24 | 270° | 0.00479 |
| lampada | 0 | ok | 44 | 222 | 222 | 1.87 | 14.2 | 61 | 16.6 | 344 | 0.44 | 0.51 | 300° | 0.00067 |
| microonde | 0 | ok | 111 | 479 | 479 | 1.99 | 29.2 | 57 | 32.3 | 353 | 0.25 | 0.23 | 30° | 0.00635 |
| cestino | 0 | ok | 132 | 640 | 640 | 1.73 | 38.9 | 58 | 42.1 | 363 | 0.04 | 0.08 | 270° | 0.01737 |
| monitor | 0 | ok | 131 | 595 | 595 | 1.81 | 35.0 | 57 | 38.1 | 360 | 0.33 | 0.38 | 180° | 0.00096 |
| portatile | 0 | ok | 28 | 139 | 139 | 2.36 | 8.5 | 59 | 11.2 | 344 | 0.63 | 0.63 | 0° | 0.00044 |
| tavolo tondo | 0 | ok | 27 | 527 | 527 | 2.14 | 34.6 | 64 | 38.0 | 356 | 0.01 | 0.01 | 60° | 0.03009 |
