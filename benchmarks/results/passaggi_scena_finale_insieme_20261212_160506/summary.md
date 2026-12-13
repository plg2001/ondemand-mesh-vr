# MeshInPainting sull'Edge: scena demo_room, tutti insieme

Server: `--backend model --model meshinpainting --batch 8` su NVIDIA GeForce GT 1030, fp32, motore passes (8 insieme). Al più 8 richieste aperte, come l'app. Scena pronta dopo **23,6 s**, attesa mediana per oggetto **13,0 s**, primo pezzo dopo **0,15 s** (mediana, al più 6,72 s).

| Oggetto | Richiesto [s] | Primo pezzo dopo [s] | Pronto [s] | Attesa [s] | Server [s] | Token | Passaggi | Insieme | Triangoli | F-score |
|---|---|---|---|---|---|---|---|---|---|---|
| bookcase_01 | 0,0 | 0,15 | 17,9 | 17,9 | 17,9 | 856 | 321 | 8 | 38 | 0,06 |
| roundtable_01 | 0,0 | 0,15 | 6,2 | 6,2 | 6,1 | 333 | 120 | 8 | 76 | 0,01 |
| monitor_01 | 0,0 | 0,15 | 18,2 | 18,2 | 18,2 | 863 | 328 | 8 | 78 | 0,31 |
| lamp_01 | 0,0 | 0,15 | 4,1 | 4,1 | 4,0 | 223 | 82 | 8 | 44 | 0,39 |
| table_01 | 0,0 | 0,08 | 6,6 | 6,6 | 6,6 | 350 | 129 | 8 | 70 | 0,39 |
| box_01 | 0,0 | 0,15 | 0,8 | 0,8 | 0,7 | 43 | 14 | 8 | 12 | 0,35 |
| chair_01 | 0,0 | 0,15 | 17,9 | 17,8 | 17,8 | 873 | 320 | 8 | 184 | 0,32 |
| microwave_01 | 0,0 | 0,15 | 9,1 | 9,1 | 9,1 | 480 | 173 | 8 | 110 | 0,24 |
| cylinder_01 | 0,0 | 0,85 | 7,5 | 7,5 | 6,7 | 360 | 127 | 8 | 92 | 0,04 |
| bench_01 | 0,0 | 4,14 | 16,8 | 16,8 | 12,7 | 591 | 220 | 8 | 113 | 0,12 |
| trashcan_01 | 0,0 | 6,31 | 22,5 | 22,5 | 16,3 | 842 | 315 | 8 | 63 | 0,18 |
| laptop_01 | 0,0 | 6,72 | 23,6 | 23,6 | 17,0 | 885 | 342 | 8 | 20 | 0,03 |
