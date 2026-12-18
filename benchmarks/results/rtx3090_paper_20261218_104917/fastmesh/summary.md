# FastMesh: oggetti di demo_room

Ingresso: sparse scene cloud, normals estimated by the server. Server Edge su NVIDIA GeForce RTX 3090, fp16-full, limite 180 s per oggetto, seme 0.

| Oggetto | Esito | Server [s] | Token | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|
| box_01 | ok | 3.4 | 476 | 1812 | 0.62 | 0.61 | 0.62 |
| chair_01 | ok | 4.3 | 807 | 4121 | 0.67 | 0.71 | 0.64 |
| table_01 | ok | 8.0 | 1513 | 13189 | 0.60 | 0.63 | 0.59 |
| bookcase_01 | ok | 3.9 | 733 | 10681 | 0.65 | 0.65 | 0.65 |
| lamp_01 | ok | 6.8 | 1274 | 20865 | 0.69 | 0.67 | 0.71 |
| bench_01 | ok | 7.0 | 1329 | 8028 | 0.62 | 0.66 | 0.59 |
| cylinder_01 | ok | 3.2 | 583 | 1929 | 0.41 | 0.42 | 0.40 |
| microwave_01 | ok | 8.1 | 1513 | 6344 | 0.25 | 0.26 | 0.24 |
| trashcan_01 | ok | 4.0 | 736 | 2684 | 0.58 | 0.60 | 0.56 |
| monitor_01 | ok | 7.7 | 1457 | 8062 | 0.73 | 0.79 | 0.68 |
| laptop_01 | ok | 8.0 | 1513 | 7623 | 0.46 | 0.54 | 0.40 |
| roundtable_01 | ok | 6.8 | 1270 | 8471 | 0.72 | 0.67 | 0.77 |
