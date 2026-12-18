# MeshInPainting (points): oggetti di demo_room

Ingresso: sparse scene cloud, normals estimated by the server. Server Edge su NVIDIA GeForce RTX 3090, fp16-full, limite 180 s per oggetto, seme 0.

| Oggetto | Esito | Server [s] | Token | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|
| box_01 | ok | 1.6 | 151 | 17 | 0.44 | 0.38 | 0.51 |
| chair_01 | ok | 5.2 | 1172 | 50 | 0.14 | 0.20 | 0.11 |
| table_01 | ok | 2.9 | 631 | 39 | 0.32 | 0.50 | 0.23 |
| bookcase_01 | ok | 5.6 | 1217 | 13 | 0.02 | 0.10 | 0.01 |
| lamp_01 | ok | 1.1 | 221 | 20 | 0.43 | 0.66 | 0.31 |
| bench_01 | ok | 70.5 | 10081 | 97 | 0.08 | 0.10 | 0.06 |
| cylinder_01 | ok | 1.5 | 302 | 15 | 0.08 | 0.09 | 0.07 |
| microwave_01 | ok | 1.1 | 227 | 18 | 0.01 | 0.06 | 0.00 |
| trashcan_01 | ok | 70.3 | 10081 | 55 | 0.05 | 0.05 | 0.05 |
| monitor_01 | ok | 70.2 | 10081 | 50 | 0.01 | 0.04 | 0.01 |
| laptop_01 | ok | 0.7 | 139 | 26 | 0.09 | 0.14 | 0.07 |
| roundtable_01 | ok | 1.7 | 326 | 22 | 0.01 | 0.04 | 0.00 |
