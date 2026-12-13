# MeshInPainting sull'Edge: scena demo_room, tutti insieme

Server: `--backend model --model meshinpainting --batch 8` su NVIDIA GeForce GT 1030, fp32, motore passes (8 insieme). Al più 8 richieste aperte, come l'app. Scena pronta dopo **25,4 s**, attesa mediana per oggetto **13,9 s**, primo pezzo dopo **0,16 s** (mediana, al più 6,92 s).

| Oggetto | Richiesto [s] | Primo pezzo dopo [s] | Pronto [s] | Attesa [s] | Server [s] | Token | Passaggi | Insieme | Triangoli | F-score |
|---|---|---|---|---|---|---|---|---|---|---|
| bookcase_01 | 0,0 | 0,09 | 19,5 | 19,5 | 19,5 | 856 | 321 | 8 | 38 | 0,06 |
| roundtable_01 | 0,0 | 0,16 | 6,3 | 6,3 | 6,2 | 333 | 120 | 8 | 76 | 0,01 |
| monitor_01 | 0,0 | 0,16 | 20,0 | 20,0 | 19,9 | 863 | 328 | 8 | 78 | 0,31 |
| lamp_01 | 0,0 | 0,16 | 4,1 | 4,0 | 4,0 | 223 | 82 | 8 | 44 | 0,39 |
| table_01 | 0,0 | 0,16 | 6,9 | 6,8 | 6,8 | 350 | 129 | 8 | 70 | 0,39 |
| box_01 | 0,0 | 0,16 | 0,9 | 0,9 | 0,8 | 43 | 14 | 8 | 12 | 0,35 |
| chair_01 | 0,0 | 0,16 | 19,5 | 19,5 | 19,4 | 873 | 320 | 8 | 184 | 0,32 |
| microwave_01 | 0,0 | 0,16 | 9,7 | 9,6 | 9,6 | 480 | 173 | 8 | 110 | 0,24 |
| cylinder_01 | 0,0 | 0,97 | 7,9 | 7,9 | 7,0 | 360 | 127 | 8 | 92 | 0,04 |
| bench_01 | 0,0 | 4,13 | 18,3 | 18,2 | 14,2 | 591 | 220 | 8 | 113 | 0,12 |
| trashcan_01 | 0,0 | 6,39 | 24,2 | 24,2 | 17,9 | 842 | 315 | 8 | 63 | 0,18 |
| laptop_01 | 0,0 | 6,92 | 25,4 | 25,4 | 18,6 | 885 | 342 | 8 | 20 | 0,03 |
