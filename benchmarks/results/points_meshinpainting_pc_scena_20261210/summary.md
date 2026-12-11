# MeshInPainting (points): oggetti di demo_room

Ingresso: sparse scene cloud, normals estimated by the server. Server Edge su NVIDIA GeForce GT 1030, fp16-full, limite 180 s per oggetto, seme 0.

| Oggetto | Esito | Server [s] | Token | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|
| box_01 | ok | 10.0 | 151 | 17 | 0.44 | 0.38 | 0.51 |
| chair_01 | ok | 31.7 | 1073 | 26 | 0.15 | 0.35 | 0.09 |
| table_01 | ok | 18.1 | 631 | 39 | 0.32 | 0.50 | 0.23 |
| bookcase_01 | ok | 36.2 | 1217 | 13 | 0.02 | 0.10 | 0.01 |
| lamp_01 | ok | 10.3 | 221 | 20 | 0.43 | 0.66 | 0.31 |
| bench_01 | errore 504 | 180.3 | – | – | – | – | – |
| cylinder_01 | ok | 9.1 | 302 | 15 | 0.08 | 0.09 | 0.07 |
| microwave_01 | ok | 6.9 | 227 | 18 | 0.01 | 0.06 | 0.00 |
| trashcan_01 | errore 504 | 180.2 | – | – | – | – | – |
| monitor_01 | errore 504 | 180.1 | – | – | – | – | – |
| laptop_01 | ok | 4.5 | 139 | 26 | 0.09 | 0.14 | 0.07 |
| roundtable_01 | ok | 10.1 | 326 | 22 | 0.01 | 0.04 | 0.00 |
