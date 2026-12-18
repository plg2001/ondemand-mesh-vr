# MeshAnything V2: oggetti di demo_room

Ingresso: sparse scene cloud, normals estimated by the server. Server Edge su NVIDIA GeForce RTX 3090, fp16-full, limite 180 s per oggetto, seme 0.

| Oggetto | Esito | Server [s] | Token | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|
| box_01 | ok | 8.1 | 1440 | 340 | 0.70 | 0.60 | 0.85 |
| chair_01 | ok | 59.3 | 10082 | 2072 | 0.49 | 0.51 | 0.47 |
| table_01 | ok | 59.0 | 10082 | 1814 | 0.35 | 0.43 | 0.29 |
| bookcase_01 | ok | 39.6 | 7305 | 1094 | 0.23 | 0.48 | 0.15 |
| lamp_01 | ok | 41.5 | 7607 | 1306 | 0.71 | 0.65 | 0.79 |
| bench_01 | ok | 58.7 | 9995 | 2126 | 0.38 | 0.48 | 0.32 |
| cylinder_01 | ok | 59.0 | 10082 | 2214 | 0.63 | 0.75 | 0.54 |
| microwave_01 | ok | 59.3 | 10082 | 1474 | 0.28 | 0.25 | 0.31 |
| trashcan_01 | ok | 58.0 | 10082 | 1798 | 0.69 | 0.77 | 0.63 |
| monitor_01 | ok | 17.0 | 3372 | 689 | 0.49 | 0.64 | 0.39 |
| laptop_01 | ok | 36.5 | 6874 | 1089 | 0.03 | 0.05 | 0.02 |
| roundtable_01 | ok | 59.4 | 10082 | 1668 | 0.53 | 0.81 | 0.39 |
