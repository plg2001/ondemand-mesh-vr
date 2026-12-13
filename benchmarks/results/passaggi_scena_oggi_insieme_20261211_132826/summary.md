# MeshInPainting sull'Edge: scena demo_room, tutti insieme

Server: `--backend model --model meshinpainting --time-budget-s 300` su NVIDIA GeForce GT 1030, fp16-full. Al più 1 richieste aperte, come l'app. Scena pronta dopo **206,1 s**, attesa mediana per oggetto **103,8 s**.

| Oggetto | Richiesto [s] | Pronto [s] | Attesa [s] | Server [s] | Token | Passaggi | Insieme | Triangoli | F-score |
|---|---|---|---|---|---|---|---|---|---|
| bookcase_01 | 0,1 | 31,6 | 31,5 | 31,4 | 1043 | 393 | 1 | 45 | 0,07 |
| roundtable_01 | 0,1 | 42,8 | 42,7 | 11,2 | 332 | 120 | 1 | 76 | 0,01 |
| monitor_01 | 0,2 | 92,0 | 91,9 | 25,9 | 862 | 328 | 1 | 78 | 0,31 |
| lamp_01 | 0,2 | 50,8 | 50,7 | 8,0 | 222 | 82 | 1 | 44 | 0,39 |
| table_01 | 0,2 | 63,0 | 62,8 | 12,1 | 349 | 129 | 1 | 70 | 0,39 |
| box_01 | 0,2 | 66,1 | 66,0 | 3,2 | 42 | 14 | 1 | 12 | 0,35 |
| chair_01 | 0,2 | 115,8 | 115,6 | 23,8 | 872 | 320 | 1 | 184 | 0,32 |
| microwave_01 | 0,2 | 129,6 | 129,4 | 13,7 | 479 | 173 | 1 | 110 | 0,24 |
| cylinder_01 | 0,2 | 140,3 | 140,1 | 10,7 | 359 | 127 | 1 | 92 | 0,04 |
| bench_01 | 0,2 | 157,1 | 156,9 | 16,7 | 590 | 220 | 1 | 113 | 0,12 |
| trashcan_01 | 0,2 | 180,6 | 180,4 | 23,4 | 841 | 315 | 1 | 63 | 0,18 |
| laptop_01 | 0,2 | 206,1 | 205,8 | 25,5 | 884 | 342 | 1 | 20 | 0,03 |
