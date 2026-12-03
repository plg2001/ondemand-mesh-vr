# MeshInPainting spec_long su schizzi (2026-12-03 15:49)

- Dispositivo: decoder **cuda** (NVIDIA GeForce GT 1030), encoder RADIO **cpu**, precisione fp16-full, attenzione sdpa-shim
- Caricamento del modello: 11.2 s (picco RAM 4.06 GB)
- Vista degli schizzi: azimut 45°, elevazione 30°; generazione greedy; limite 180 s
- Accuratezza rispetto alla nuvola densa della mesh originale (F-score all'1% della diagonale, Chamfer-L2), sia com'è uscita sia ruotata nel modo migliore attorno all'asse verticale (il modello sceglie da solo il davanti di un oggetto).

| Forma | Seme | Esito | Triangoli | Token | Passi decoder | Encoder [s] | Generazione [s] | ms/passo (p50) | Totale [s] | VRAM picco [MiB] | F-score com'è | F-score ruotata | rotazione | Chamfer-L2 ruotata |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| scatola | 0 | ok | 12 | 42 | 14 | 2.32 | 1.4 | 68 | 5.2 | 460 | 0.36 | 0.36 | 180° | 0.00048 |
| sedia tonda | 0 | ok | 184 | 872 | 320 | 1.81 | 24.4 | 75 | 28.0 | 491 | 0.32 | 0.32 | 0° | 0.00277 |
| tavolo | 0 | ok | 70 | 349 | 129 | 1.81 | 8.7 | 66 | 11.1 | 462 | 0.40 | 0.40 | 0° | 0.00843 |
| libreria | 0 | ok | 45 | 1043 | 393 | 1.75 | 29.4 | 73 | 33.2 | 501 | 0.07 | 0.13 | 165° | 0.00571 |
| lampada | 0 | ok | 44 | 222 | 82 | 1.77 | 5.8 | 66 | 8.0 | 460 | 0.38 | 0.50 | 240° | 0.00071 |
| panca | 0 | ok | 113 | 590 | 220 | 1.85 | 15.2 | 69 | 18.2 | 475 | 0.12 | 0.10 | 15° | 0.00649 |
