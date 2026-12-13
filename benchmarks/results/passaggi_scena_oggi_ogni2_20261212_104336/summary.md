# MeshInPainting sull'Edge: scena demo_room, uno ogni 2 s

Server: `--backend model --model meshinpainting --time-budget-s 300` su NVIDIA GeForce GT 1030, fp16-full. Al più 1 richieste aperte, come l'app. Scena pronta dopo **251,0 s**, attesa mediana per oggetto **109,8 s**.

| Oggetto | Richiesto [s] | Pronto [s] | Attesa [s] | Server [s] | Token | Passaggi | Insieme | Triangoli | F-score |
|---|---|---|---|---|---|---|---|---|---|
| bookcase_01 | 0,0 | 32,5 | 32,5 | 32,4 | 1043 | 393 | 1 | 45 | 0,07 |
| roundtable_01 | 2,0 | 46,1 | 44,1 | 13,6 | 332 | 120 | 1 | 76 | 0,01 |
| monitor_01 | 4,0 | 76,4 | 72,4 | 30,2 | 862 | 328 | 1 | 78 | 0,31 |
| lamp_01 | 6,0 | 87,5 | 81,5 | 11,2 | 222 | 82 | 1 | 44 | 0,39 |
| table_01 | 8,0 | 100,8 | 92,8 | 13,2 | 349 | 129 | 1 | 70 | 0,39 |
| box_01 | 10,0 | 104,9 | 94,9 | 4,1 | 42 | 14 | 1 | 12 | 0,35 |
| chair_01 | 12,0 | 136,6 | 124,6 | 31,7 | 872 | 320 | 1 | 184 | 0,32 |
| microwave_01 | 14,0 | 157,1 | 143,1 | 20,4 | 479 | 173 | 1 | 110 | 0,24 |
| cylinder_01 | 16,0 | 172,6 | 156,6 | 15,3 | 359 | 127 | 1 | 92 | 0,04 |
| bench_01 | 18,0 | 193,1 | 175,1 | 20,5 | 590 | 220 | 1 | 113 | 0,12 |
| trashcan_01 | 20,0 | 220,2 | 200,2 | 27,0 | 841 | 315 | 1 | 63 | 0,18 |
| laptop_01 | 22,0 | 251,0 | 229,0 | 30,7 | 884 | 342 | 1 | 20 | 0,03 |
