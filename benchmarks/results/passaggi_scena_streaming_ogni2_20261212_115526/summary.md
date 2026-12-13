# MeshInPainting sull'Edge: scena demo_room, uno ogni 2 s

Server: `--backend model --model meshinpainting --batch 8` su NVIDIA GeForce GT 1030, fp32, motore passes (8 insieme). Al più 8 richieste aperte, come l'app. Scena pronta dopo **37,8 s**, attesa mediana per oggetto **11,9 s**, primo pezzo dopo **0,09 s** (mediana, al più 0,15 s).

| Oggetto | Richiesto [s] | Primo pezzo dopo [s] | Pronto [s] | Attesa [s] | Server [s] | Token | Passaggi | Insieme | Triangoli | F-score |
|---|---|---|---|---|---|---|---|---|---|---|
| bookcase_01 | 0,0 | 0,10 | 14,2 | 14,2 | 14,1 | 856 | 321 | 5 | 38 | 0,06 |
| roundtable_01 | 2,0 | 0,06 | 7,4 | 5,4 | 5,4 | 333 | 120 | 4 | 76 | 0,01 |
| monitor_01 | 4,0 | 0,09 | 22,4 | 18,4 | 18,3 | 863 | 328 | 7 | 78 | 0,31 |
| lamp_01 | 6,0 | 0,10 | 10,4 | 4,4 | 4,4 | 223 | 82 | 5 | 44 | 0,39 |
| table_01 | 8,0 | 0,08 | 15,2 | 7,2 | 7,2 | 350 | 129 | 5 | 70 | 0,39 |
| box_01 | 10,0 | 0,12 | 10,9 | 0,9 | 0,9 | 43 | 14 | 5 | 12 | 0,35 |
| chair_01 | 12,0 | 0,09 | 30,5 | 18,5 | 18,5 | 873 | 320 | 7 | 184 | 0,32 |
| microwave_01 | 14,0 | 0,08 | 24,6 | 10,6 | 10,5 | 480 | 173 | 7 | 110 | 0,24 |
| cylinder_01 | 16,0 | 0,07 | 24,2 | 8,2 | 8,2 | 360 | 127 | 7 | 92 | 0,04 |
| bench_01 | 18,0 | 0,11 | 31,2 | 13,2 | 13,2 | 591 | 220 | 7 | 113 | 0,12 |
| trashcan_01 | 20,0 | 0,12 | 36,0 | 16,0 | 15,9 | 842 | 315 | 7 | 63 | 0,18 |
| laptop_01 | 22,0 | 0,15 | 37,8 | 15,8 | 15,8 | 885 | 342 | 7 | 20 | 0,03 |
