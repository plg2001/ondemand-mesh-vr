# MeshInPainting su schizzi (2026-12-02 11:05)

- Dispositivo: decoder **cuda** (NVIDIA GeForce GT 1030), encoder RADIO **cpu**, precisione fp16-full, attenzione sdpa-shim
- Caricamento del modello: 10.7 s (picco RAM 3.90 GB)
- Vista degli schizzi: azimut 45°, elevazione 30°; generazione greedy; limite 240 s
- Accuratezza rispetto alla nuvola densa della mesh originale (F-score all'1% della diagonale, Chamfer-L2), sia com'è uscita sia ruotata nel modo migliore attorno all'asse verticale (il modello sceglie da solo il davanti di un oggetto).

| Forma | Seme | Esito | Triangoli | Token | Passi decoder | Encoder [s] | Generazione [s] | ms/passo (p50) | Totale [s] | VRAM picco [MiB] | F-score com'è | F-score ruotata | rotazione | Chamfer-L2 ruotata |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| scatola | 0 | ok | 12 | 42 | 42 | 2.46 | 3.2 | 59 | 6.8 | 344 | 0.59 | 0.59 | 0° | 0.00025 |
| sedia tonda | 0 | ok | 127 | 662 | 662 | 2.47 | 37.9 | 56 | 42.1 | 364 | 0.27 | 0.27 | 0° | 0.00172 |
| tavolo | 0 | ok | 20 | 128 | 128 | 1.98 | 8.2 | 58 | 10.5 | 344 | 0.19 | 0.19 | 0° | 0.04104 |
| libreria | 0 | ok | 28 | 306 | 306 | 2.37 | 18.3 | 58 | 21.5 | 344 | 0.08 | 0.11 | 195° | 0.01005 |
| lampada | 0 | ok | 44 | 222 | 222 | 2.11 | 13.4 | 59 | 16.1 | 344 | 0.44 | 0.51 | 300° | 0.00067 |
| panca | 0 | ok | 36 | 558 | 558 | 2.38 | 32.2 | 56 | 36.0 | 358 | 0.08 | 0.09 | 345° | 0.02041 |
