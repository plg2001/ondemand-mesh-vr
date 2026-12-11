# FastMesh: oggetti di demo_room

Ingresso: sparse scene cloud, normals estimated by the server. Server Edge su cpu, fp32, limite 300 s per oggetto, seme 0.

| Oggetto | Esito | Server [s] | Token | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|
| box_01 | ok | 68.2 | 352 | 1177 | 0.60 | 0.66 | 0.55 |
| chair_01 | ok | 123.1 | 818 | 3400 | 0.68 | 0.73 | 0.64 |
| table_01 | ok | 244.0 | 1513 | 11131 | 0.65 | 0.66 | 0.64 |
| bookcase_01 | ok | 71.1 | 468 | 4990 | 0.61 | 0.63 | 0.59 |
| lamp_01 | ok | 253.6 | 1513 | 22832 | 0.68 | 0.69 | 0.66 |
| bench_01 | ok | 178.6 | 1184 | 8778 | 0.67 | 0.72 | 0.62 |
| cylinder_01 | ok | 51.9 | 318 | 763 | 0.39 | 0.39 | 0.38 |
| microwave_01 | ok | 241.3 | 1513 | 8315 | 0.26 | 0.28 | 0.24 |
| trashcan_01 | ok | 110.7 | 731 | 2566 | 0.66 | 0.68 | 0.63 |
| monitor_01 | ok | 240.4 | 1499 | 7897 | 0.72 | 0.79 | 0.66 |
| laptop_01 | ok | 242.3 | 1513 | 7512 | 0.48 | 0.57 | 0.41 |
| roundtable_01 | ok | 175.6 | 1165 | 7061 | 0.76 | 0.75 | 0.78 |
