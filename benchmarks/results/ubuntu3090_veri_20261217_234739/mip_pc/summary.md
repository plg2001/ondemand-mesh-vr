# MeshInPainting (points): oggetti di demo_room

Ingresso: 8192 true points + normals. Server Edge su NVIDIA GeForce RTX 3090, fp16-full, limite 180 s per oggetto, seme 0.

| Oggetto | Esito | Server [s] | Token | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|
| box_01 | ok | 1.2 | 221 | 9 | 0.11 | 0.17 | 0.08 |
| chair_01 | ok | 4.1 | 1017 | 68 | 0.18 | 0.23 | 0.15 |
| table_01 | ok | 1.7 | 382 | 46 | 0.16 | 0.18 | 0.14 |
| bookcase_01 | ok | 2.0 | 466 | 11 | 0.20 | 0.47 | 0.13 |
| lamp_01 | ok | 2.4 | 578 | 15 | 0.25 | 0.62 | 0.16 |
| bench_01 | ok | 69.6 | 10081 | 15 | 0.06 | 0.45 | 0.03 |
| cylinder_01 | ok | 69.1 | 10081 | 9 | 0.15 | 0.15 | 0.14 |
| microwave_01 | ok | 1.9 | 479 | 111 | 0.29 | 0.32 | 0.27 |
| trashcan_01 | ok | 2.3 | 524 | 30 | 0.20 | 0.23 | 0.17 |
| monitor_01 | ok | 0.9 | 206 | 48 | 0.27 | 0.27 | 0.28 |
| laptop_01 | ok | 0.5 | 119 | 22 | 0.50 | 0.52 | 0.47 |
| roundtable_01 | ok | 68.7 | 10081 | 101 | 0.07 | 0.08 | 0.07 |
