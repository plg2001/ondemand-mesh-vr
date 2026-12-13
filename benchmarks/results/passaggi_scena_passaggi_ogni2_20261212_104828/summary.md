# MeshInPainting sull'Edge: scena demo_room, uno ogni 2 s

Server: `--backend model --model meshinpainting --batch 8 --time-budget-s 300` su NVIDIA GeForce GT 1030, fp32, motore passes (8 insieme). Al più 8 richieste aperte, come l'app. Scena pronta dopo **41,7 s**, attesa mediana per oggetto **13,4 s**.

| Oggetto | Richiesto [s] | Pronto [s] | Attesa [s] | Server [s] | Token | Passaggi | Insieme | Triangoli | F-score |
|---|---|---|---|---|---|---|---|---|---|
| bookcase_01 | 0,0 | 17,6 | 17,6 | 17,5 | 856 | 321 | 6 | 38 | 0,06 |
| roundtable_01 | 2,0 | 8,8 | 6,8 | 6,8 | 333 | 120 | 5 | 76 | 0,01 |
| monitor_01 | 4,0 | 25,7 | 21,7 | 21,7 | 863 | 328 | 7 | 78 | 0,31 |
| lamp_01 | 6,0 | 11,3 | 5,3 | 5,3 | 223 | 82 | 5 | 44 | 0,39 |
| table_01 | 8,0 | 16,6 | 8,6 | 8,6 | 350 | 129 | 6 | 70 | 0,39 |
| box_01 | 10,0 | 11,3 | 1,3 | 1,2 | 43 | 14 | 5 | 12 | 0,35 |
| chair_01 | 12,0 | 33,3 | 21,3 | 21,0 | 873 | 320 | 7 | 184 | 0,32 |
| microwave_01 | 14,0 | 26,6 | 12,6 | 12,6 | 480 | 173 | 7 | 110 | 0,24 |
| cylinder_01 | 16,0 | 25,6 | 9,6 | 9,6 | 360 | 127 | 7 | 92 | 0,04 |
| bench_01 | 18,0 | 32,1 | 14,1 | 14,1 | 591 | 220 | 7 | 113 | 0,12 |
| trashcan_01 | 20,0 | 38,6 | 18,6 | 18,6 | 842 | 315 | 7 | 63 | 0,18 |
| laptop_01 | 22,0 | 41,7 | 19,7 | 19,7 | 885 | 342 | 7 | 20 | 0,03 |
