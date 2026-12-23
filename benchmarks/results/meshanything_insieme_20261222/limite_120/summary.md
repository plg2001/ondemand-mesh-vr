# MeshAnything V2 sull'Edge: scena demo_room, tutti insieme

Server: `http://127.0.0.1:8011` su NVIDIA GeForce GT 1030, fp16, motore rows (8 insieme). Al più 8 richieste aperte, come l'app. Scena pronta dopo **168,1 s**, attesa mediana per oggetto **119,5 s**, primo pezzo dopo **3,37 s** (mediana, al più 76,42 s).

| Oggetto | Richiesto [s] | Primo pezzo dopo [s] | Pronto [s] | Attesa [s] | Server [s] | Token | Passaggi | Insieme | Triangoli | F-score |
|---|---|---|---|---|---|---|---|---|---|---|
| bookcase_01 | 0,0 | 3,10 | 119,0 | 119,0 | 118,9 | 463 | 1500 | 8 | 119 | 0,73 |
| roundtable_01 | 0,0 | 3,15 | 120,0 | 120,0 | 119,9 | 514 | 1500 | 8 | 113 | 0,53 |
| monitor_01 | 0,0 | 3,20 | 49,0 | 49,0 | 49,0 | 309 | 581 | 8 | 56 | 0,92 |
| lamp_01 | 0,0 | 3,25 | 48,0 | 48,0 | 47,9 | 306 | 578 | 8 | 62 | 0,90 |
| table_01 | 0,0 | 3,30 | 75,2 | 75,2 | 75,2 | 419 | 946 | 8 | 116 | 0,67 |
| box_01 | 0,0 | 3,35 | 41,1 | 41,1 | 41,0 | 224 | 496 | 8 | 44 | 0,59 |
| chair_01 | 0,0 | 3,40 | 122,1 | 122,1 | 122,0 | 512 | 1497 | 8 | 127 | 0,52 |
| microwave_01 | 0,0 | 3,44 | 122,0 | 122,0 | 122,0 | 512 | 1496 | 8 | 98 | 0,47 |
| cylinder_01 | 0,0 | 42,22 | 160,3 | 160,3 | 119,2 | 768 | 1582 | 8 | 215 | 0,82 |
| bench_01 | 0,0 | 49,75 | 167,6 | 167,5 | 119,6 | 744 | 1557 | 8 | 206 | 0,59 |
| trashcan_01 | 0,0 | 49,94 | 168,1 | 168,1 | 119,0 | 1024 | 1564 | 8 | 203 | 0,59 |
| laptop_01 | 0,0 | 76,42 | 107,4 | 107,4 | 32,1 | 319 | 380 | 8 | 64 | 0,53 |
