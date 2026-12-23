# MeshAnything V2 sull'Edge: scena demo_room, tutti insieme

Server: `http://127.0.0.1:8011` su NVIDIA GeForce GT 1030, fp16, motore rows (8 insieme). Al più 8 richieste aperte, come l'app. Scena pronta dopo **351,8 s**, attesa mediana per oggetto **225,3 s**, primo pezzo dopo **3,39 s** (mediana, al più 85,66 s).

| Oggetto | Richiesto [s] | Primo pezzo dopo [s] | Pronto [s] | Attesa [s] | Server [s] | Token | Passaggi | Insieme | Triangoli | F-score |
|---|---|---|---|---|---|---|---|---|---|---|
| bookcase_01 | 0,0 | 3,10 | 222,9 | 222,9 | 222,8 | 962 | 2764 | 8 | 276 | 0,74 |
| roundtable_01 | 0,0 | 3,16 | 227,6 | 227,6 | 227,5 | 823 | 2577 | 8 | 176 | 0,55 |
| monitor_01 | 0,0 | 3,21 | 53,7 | 53,7 | 53,6 | 309 | 581 | 8 | 56 | 0,92 |
| lamp_01 | 0,0 | 3,26 | 52,5 | 52,5 | 52,4 | 306 | 578 | 8 | 62 | 0,90 |
| table_01 | 0,0 | 3,31 | 84,3 | 84,3 | 84,2 | 419 | 946 | 8 | 116 | 0,67 |
| box_01 | 0,0 | 3,37 | 44,2 | 44,2 | 44,1 | 224 | 496 | 8 | 44 | 0,59 |
| chair_01 | 0,0 | 3,42 | 299,6 | 299,6 | 299,5 | 1401 | 3803 | 8 | 369 | 0,70 |
| microwave_01 | 0,0 | 3,48 | 282,4 | 282,4 | 282,3 | 755 | 3540 | 8 | 142 | 0,43 |
| cylinder_01 | 0,0 | 45,51 | 341,6 | 341,6 | 297,5 | 1536 | 3829 | 8 | 405 | 0,89 |
| bench_01 | 0,0 | 54,55 | 350,4 | 350,4 | 297,9 | 1230 | 3834 | 8 | 340 | 0,61 |
| trashcan_01 | 0,0 | 54,77 | 351,8 | 351,8 | 298,1 | 1476 | 3832 | 8 | 280 | 0,76 |
| laptop_01 | 0,0 | 85,66 | 118,8 | 118,8 | 34,5 | 319 | 380 | 8 | 64 | 0,53 |
