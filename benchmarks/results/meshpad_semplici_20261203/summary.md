# MeshPad su schizzi (2026-12-03 11:09)

- Dispositivo: decoder **cuda** (NVIDIA GeForce GT 1030), encoder RADIO **cpu**, precisione fp16-full, attenzione sdpa-shim
- Caricamento del modello: 8.6 s (picco RAM 3.08 GB)
- Vista degli schizzi: azimut 45°, elevazione 30°; generazione campionata come nella demo (top-k 10, top-p 0,8, temperatura 0,5); limite 180 s
- Accuratezza rispetto alla nuvola densa della mesh originale (F-score all'1% della diagonale, Chamfer-L2), sia com'è uscita sia ruotata nel modo migliore attorno all'asse verticale (il modello sceglie da solo il davanti di un oggetto).

| Forma | Seme | Esito | Triangoli | Token | Passi decoder | Encoder [s] | Generazione [s] | ms/passo (p50) | Totale [s] | VRAM picco [MiB] | F-score com'è | F-score ruotata | rotazione | Chamfer-L2 ruotata |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| scatola | 0 | ok | 28 | 132 | 49 | 2.65 | 3.5 | 62 | 7.8 | 756 | 0.67 | 0.67 | 0° | 0.00393 |
| scatola | 1 | ok | 20 | 122 | 47 | 1.93 | 2.8 | 62 | 5.0 | 754 | 0.72 | 0.72 | 180° | 0.00023 |
| scatola | 2 | ok | 37 | 211 | 78 | 3.60 | 5.1 | 64 | 9.2 | 771 | 0.75 | 0.75 | 0° | 0.00017 |
| cylinder | 0 | ok | 50 | 233 | 86 | 2.53 | 7.2 | 81 | 10.5 | 775 | 0.05 | 0.51 | 270° | 0.00550 |
| cylinder | 1 | ok | 46 | 214 | 79 | 2.80 | 5.7 | 64 | 9.1 | 771 | 0.04 | 0.30 | 270° | 0.00992 |
| cylinder | 2 | ok | 44 | 229 | 86 | 4.74 | 5.4 | 63 | 10.6 | 774 | 0.03 | 0.31 | 270° | 0.00987 |
| lampada | 0 | ok | 46 | 263 | 100 | 3.13 | 7.3 | 74 | 11.3 | 781 | 0.46 | 0.46 | 180° | 0.00132 |
| lampada | 1 | ok | 309 | 1450 | 531 | 3.30 | 42.4 | 83 | 49.4 | 1014 | 0.71 | 0.71 | 90° | 0.00057 |
| lampada | 2 | ok | 112 | 643 | 238 | 3.56 | 15.9 | 68 | 21.0 | 854 | 0.63 | 0.63 | 270° | 0.00098 |
| microonde | 0 | timeout | – | – | 1258 | 2.32 | 170.4 | 112 | 180.1 | 1360 | – | – | –° | – |
| microonde | 1 | ok | 68 | 421 | 156 | 2.46 | 9.7 | 65 | 13.0 | 815 | 0.16 | 0.16 | 0° | 0.02524 |
| microonde | 2 | ok | 120 | 607 | 222 | 1.64 | 14.4 | 67 | 17.2 | 846 | 0.09 | 0.09 | 345° | 0.02842 |
| cestino | 0 | ok | 99 | 673 | 256 | 1.62 | 16.4 | 67 | 19.5 | 858 | 0.28 | 0.40 | 120° | 0.00236 |
| cestino | 1 | ok | 81 | 590 | 225 | 2.80 | 13.8 | 66 | 18.3 | 842 | 0.34 | 0.35 | 15° | 0.00533 |
| cestino | 2 | ok | 26 | 209 | 78 | 1.69 | 4.9 | 62 | 7.0 | 771 | 0.12 | 0.13 | 225° | 0.01380 |
| monitor | 0 | ok | 336 | 1513 | 548 | 1.67 | 46.5 | 75 | 51.1 | 1015 | 0.41 | 0.41 | 0° | 0.00066 |
| monitor | 1 | ok | 34 | 412 | 153 | 1.62 | 9.5 | 64 | 12.0 | 813 | 0.58 | 0.58 | 0° | 0.00079 |
| monitor | 2 | ok | 26 | 140 | 53 | 1.61 | 3.2 | 62 | 5.1 | 758 | 0.44 | 0.44 | 0° | 0.00075 |
| portatile | 0 | ok | 107 | 600 | 225 | 1.64 | 14.0 | 66 | 16.9 | 845 | 0.33 | 0.28 | 345° | 0.00390 |
| portatile | 1 | ok | 61 | 373 | 140 | 1.62 | 8.5 | 64 | 10.8 | 808 | 0.47 | 0.47 | 0° | 0.00045 |
| portatile | 2 | ok | 68 | 431 | 162 | 1.72 | 10.1 | 65 | 12.7 | 815 | 0.28 | 0.28 | 0° | 0.00054 |
| tavolo tondo | 0 | ok | 377 | 2667 | 1012 | 1.65 | 131.0 | 128 | 138.5 | 1232 | 0.10 | 0.62 | 165° | 0.00172 |
| tavolo tondo | 1 | ok | 235 | 1378 | 521 | 1.63 | 40.8 | 74 | 45.3 | 990 | 0.06 | 0.78 | 75° | 0.00046 |
| tavolo tondo | 2 | ok | 66 | 435 | 164 | 1.63 | 10.1 | 65 | 12.7 | 816 | 0.06 | 0.49 | 255° | 0.00150 |
