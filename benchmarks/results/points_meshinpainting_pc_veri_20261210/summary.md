# MeshInPainting (points): oggetti di demo_room

Ingresso: 8192 true points + normals. Server Edge su NVIDIA GeForce GT 1030, fp16-full, limite 180 s per oggetto, seme 0.

| Oggetto | Esito | Server [s] | Token | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|
| box_01 | ok | 7.2 | 221 | 9 | 0.11 | 0.17 | 0.08 |
| chair_01 | ok | 25.0 | 881 | 56 | 0.21 | 0.25 | 0.17 |
| table_01 | ok | 11.0 | 382 | 46 | 0.16 | 0.18 | 0.14 |
| bookcase_01 | ok | 13.2 | 466 | 11 | 0.20 | 0.47 | 0.13 |
| lamp_01 | ok | 16.6 | 578 | 15 | 0.25 | 0.62 | 0.16 |
| bench_01 | errore 504 | 180.2 | – | – | – | – | – |
| cylinder_01 | errore 504 | 180.2 | – | – | – | – | – |
| microwave_01 | ok | 13.1 | 479 | 111 | 0.29 | 0.32 | 0.27 |
| trashcan_01 | ok | 15.1 | 524 | 30 | 0.20 | 0.23 | 0.17 |
| monitor_01 | ok | 5.9 | 206 | 48 | 0.27 | 0.27 | 0.28 |
| laptop_01 | ok | 3.6 | 119 | 22 | 0.50 | 0.52 | 0.47 |
| roundtable_01 | errore 504 | 180.1 | – | – | – | – | – |
