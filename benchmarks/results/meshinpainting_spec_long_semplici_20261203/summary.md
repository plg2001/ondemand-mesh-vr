# MeshInPainting spec_long su schizzi (2026-12-03 15:47)

- Dispositivo: decoder **cuda** (NVIDIA GeForce GT 1030), encoder RADIO **cpu**, precisione fp16-full, attenzione sdpa-shim
- Caricamento del modello: 12.7 s (picco RAM 3.82 GB)
- Vista degli schizzi: azimut 45°, elevazione 30°; generazione greedy; limite 180 s
- Accuratezza rispetto alla nuvola densa della mesh originale (F-score all'1% della diagonale, Chamfer-L2), sia com'è uscita sia ruotata nel modo migliore attorno all'asse verticale (il modello sceglie da solo il davanti di un oggetto).

| Forma | Seme | Esito | Triangoli | Token | Passi decoder | Encoder [s] | Generazione [s] | ms/passo (p50) | Totale [s] | VRAM picco [MiB] | F-score com'è | F-score ruotata | rotazione | Chamfer-L2 ruotata |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| scatola | 0 | ok | 12 | 42 | 14 | 2.62 | 1.5 | 73 | 5.7 | 460 | 0.36 | 0.36 | 180° | 0.00048 |
| cylinder | 0 | ok | 92 | 359 | 127 | 2.11 | 8.6 | 65 | 11.5 | 462 | 0.04 | 0.23 | 270° | 0.00598 |
| lampada | 0 | ok | 44 | 222 | 82 | 1.80 | 6.1 | 71 | 8.4 | 460 | 0.38 | 0.50 | 240° | 0.00071 |
| microonde | 0 | ok | 110 | 479 | 173 | 2.28 | 11.6 | 65 | 14.9 | 469 | 0.25 | 0.24 | 210° | 0.00599 |
| cestino | 0 | ok | 63 | 841 | 315 | 1.83 | 21.0 | 66 | 24.9 | 490 | 0.18 | 0.25 | 240° | 0.01206 |
| monitor | 0 | ok | 78 | 862 | 328 | 1.86 | 22.1 | 67 | 26.1 | 491 | 0.31 | 0.31 | 0° | 0.00192 |
| portatile | 0 | ok | 20 | 884 | 342 | 2.01 | 22.9 | 67 | 27.1 | 492 | 0.03 | 0.06 | 180° | 0.04091 |
| tavolo tondo | 0 | ok | 76 | 332 | 120 | 1.79 | 8.2 | 65 | 10.7 | 461 | 0.01 | 0.26 | 60° | 0.00649 |
