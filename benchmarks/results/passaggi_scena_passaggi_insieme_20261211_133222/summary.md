# MeshInPainting sull'Edge: scena demo_room, tutti insieme

Server: `--backend model --model meshinpainting --batch 8 --time-budget-s 300` su NVIDIA GeForce GT 1030, fp32, motore passes (8 insieme). Al più 8 richieste aperte, come l'app. Scena pronta dopo **27,8 s**, attesa mediana per oggetto **15,9 s**.

| Oggetto | Richiesto [s] | Pronto [s] | Attesa [s] | Server [s] | Token | Passaggi | Insieme | Triangoli | F-score |
|---|---|---|---|---|---|---|---|---|---|
| bookcase_01 | 0,0 | 21,3 | 21,3 | 21,3 | 856 | 321 | 8 | 38 | 0,06 |
| roundtable_01 | 0,0 | 8,1 | 8,1 | 8,1 | 333 | 120 | 8 | 76 | 0,01 |
| monitor_01 | 0,0 | 21,8 | 21,8 | 21,8 | 863 | 328 | 8 | 78 | 0,31 |
| lamp_01 | 0,0 | 5,8 | 5,8 | 5,8 | 223 | 82 | 8 | 44 | 0,39 |
| table_01 | 0,0 | 8,9 | 8,9 | 8,9 | 350 | 129 | 8 | 70 | 0,39 |
| box_01 | 0,0 | 2,5 | 2,5 | 2,5 | 43 | 14 | 8 | 12 | 0,35 |
| chair_01 | 0,0 | 21,3 | 21,3 | 21,3 | 873 | 320 | 8 | 184 | 0,32 |
| microwave_01 | 0,0 | 11,8 | 11,8 | 11,7 | 480 | 173 | 8 | 110 | 0,24 |
| cylinder_01 | 0,0 | 10,0 | 10,0 | 7,5 | 360 | 127 | 8 | 92 | 0,04 |
| bench_01 | 0,0 | 20,1 | 20,1 | 14,3 | 591 | 220 | 8 | 113 | 0,12 |
| trashcan_01 | 0,0 | 26,6 | 26,6 | 18,5 | 842 | 315 | 8 | 63 | 0,18 |
| laptop_01 | 0,0 | 27,8 | 27,8 | 18,9 | 885 | 342 | 8 | 20 | 0,03 |
