# MeshInPainting sull'Edge: scena demo_room, uno ogni 2 s

Server: `--backend model --model meshinpainting --batch 8` su NVIDIA GeForce GT 1030, fp32, motore passes (8 insieme). Al più 8 richieste aperte, come l'app. Scena pronta dopo **36,1 s**, attesa mediana per oggetto **10,1 s**, primo pezzo dopo **0,10 s** (mediana, al più 0,11 s).

| Oggetto | Richiesto [s] | Primo pezzo dopo [s] | Pronto [s] | Attesa [s] | Server [s] | Token | Passaggi | Insieme | Triangoli | F-score |
|---|---|---|---|---|---|---|---|---|---|---|
| bookcase_01 | 0,0 | 0,07 | 12,7 | 12,7 | 12,7 | 856 | 321 | 4 | 38 | 0,06 |
| roundtable_01 | 2,0 | 0,07 | 7,0 | 5,0 | 5,0 | 333 | 120 | 4 | 76 | 0,01 |
| monitor_01 | 4,0 | 0,10 | 19,4 | 15,4 | 15,3 | 863 | 328 | 5 | 78 | 0,31 |
| lamp_01 | 6,0 | 0,10 | 9,8 | 3,8 | 3,8 | 223 | 82 | 4 | 44 | 0,39 |
| table_01 | 8,0 | 0,09 | 14,2 | 6,2 | 6,1 | 350 | 129 | 4 | 70 | 0,39 |
| box_01 | 10,0 | 0,10 | 10,7 | 0,7 | 0,7 | 43 | 14 | 4 | 12 | 0,35 |
| chair_01 | 12,0 | 0,10 | 27,7 | 15,7 | 15,7 | 873 | 320 | 6 | 184 | 0,32 |
| microwave_01 | 14,0 | 0,11 | 23,0 | 9,0 | 8,9 | 480 | 173 | 6 | 110 | 0,24 |
| cylinder_01 | 16,0 | 0,10 | 23,0 | 7,0 | 7,0 | 360 | 127 | 6 | 92 | 0,04 |
| bench_01 | 18,0 | 0,11 | 29,2 | 11,2 | 11,2 | 591 | 220 | 6 | 113 | 0,12 |
| trashcan_01 | 20,0 | 0,10 | 34,1 | 14,1 | 14,1 | 842 | 315 | 6 | 63 | 0,18 |
| laptop_01 | 22,0 | 0,07 | 36,1 | 14,1 | 14,1 | 885 | 342 | 6 | 20 | 0,03 |
