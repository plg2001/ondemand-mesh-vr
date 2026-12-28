# MeshInPainting sull'Edge: scena demo_room, tutti insieme

Server: `--backend model --model meshinpainting --batch 8` su NVIDIA GeForce GT 1030, fp32, motore passes (8 insieme). Al più 16 richieste aperte, come l'app. Scena pronta dopo **25,0 s**, attesa mediana per oggetto **14,1 s**, primo pezzo dopo **0,15 s** (mediana, al più 0,47 s).

| Oggetto | Richiesto [s] | Primo pezzo dopo [s] | Pronto [s] | Attesa [s] | Server [s] | Token | Passaggi | Insieme | Triangoli | F-score |
|---|---|---|---|---|---|---|---|---|---|---|
| bookcase_01 | 0,0 | 0,07 | 19,7 | 19,7 | 19,6 | 856 | 321 | 8 | 38 | 0,06 |
| roundtable_01 | 0,0 | 0,15 | 6,8 | 6,8 | 6,8 | 333 | 120 | 8 | 76 | 0,01 |
| monitor_01 | 0,0 | 0,15 | 20,0 | 20,0 | 20,0 | 863 | 328 | 8 | 78 | 0,31 |
| lamp_01 | 0,0 | 0,15 | 4,6 | 4,6 | 4,5 | 223 | 82 | 8 | 44 | 0,39 |
| table_01 | 0,0 | 0,15 | 7,6 | 7,6 | 7,6 | 350 | 129 | 8 | 70 | 0,39 |
| box_01 | 0,0 | 0,15 | 1,3 | 1,2 | 1,2 | 43 | 14 | 8 | 12 | 0,35 |
| chair_01 | 0,0 | 0,15 | 19,9 | 19,9 | 19,8 | 873 | 320 | 8 | 184 | 0,32 |
| microwave_01 | 0,0 | 0,15 | 10,4 | 10,4 | 10,3 | 480 | 173 | 8 | 110 | 0,24 |
| cylinder_01 | 0,0 | 0,36 | 9,0 | 9,0 | 8,9 | 360 | 127 | 8 | 92 | 0,04 |
| bench_01 | 0,0 | 0,47 | 17,8 | 17,8 | 17,7 | 591 | 220 | 8 | 113 | 0,12 |
| trashcan_01 | 0,0 | 0,47 | 23,7 | 23,6 | 23,6 | 842 | 315 | 8 | 63 | 0,18 |
| laptop_01 | 0,0 | 0,47 | 25,0 | 24,9 | 24,9 | 885 | 342 | 8 | 20 | 0,03 |
