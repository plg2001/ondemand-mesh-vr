# Riepilogo benchmark

## Inferenza reale

Run *troncati*: 64 token AR per misurare i ms/token; la colonna *Stima completa* li estrapola a una mesh da 800 facce. Vertici, triangoli e qualità solo per generazioni complete.

*Normali*: quelle vere della mesh originale (*dalla mesh*) oppure stimate dai punti come fa il server per il visore, che manda solo i punti (*stimate*).

| Modello | Device | Prec. | Shape | Punti | Normali | Stato | Inferenza [s] | ms/token (p50) | Token | Stima completa [s] | Picco VRAM [MB] | Picco RAM privata [MB] | Vertici | Triangoli | Chamfer-L2 | F-score@1% |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| meshanything default | cuda | fp16-full | box | 2048 | stimate | ok (troncato) | 180.15 | 53.37 | 2567 | 192.66 | 1512 | 4124 | — | — | — | — |
| meshanything default | cuda | fp16-full | bunny | 2048 | stimate | ok (troncato) | 180.01 | 52.70 | 2525 | 190.26 | 1503 | 4103 | — | — | — | — |
| meshanything default | cuda | fp16-full | fastmesh_001 | 2048 | stimate | ok (troncato) | 180.09 | 53.16 | 2570 | 191.89 | 1513 | 4123 | — | — | — | — |
| meshanything default | cuda | fp16-full | mav2_wand | 2048 | stimate | ok (troncato) | 180.17 | 53.21 | 2570 | 192.17 | 1513 | 4102 | — | — | — | — |
| meshanything default | cuda | fp16-full | sphere | 2048 | stimate | ok (troncato) | 180.02 | 53.26 | 2570 | 192.26 | 1513 | 4103 | — | — | — | — |
| meshanything default | cuda | fp16-full | tmg_cat | 2048 | stimate | ok (troncato) | 180.00 | 53.06 | 2559 | 191.54 | 1510 | 4122 | — | — | — | — |
| meshinpainting_pc spec_point_cloud_cong | cuda | fp16-full | box | 2048 | stimate | ok | 3.16 | 67.87 | 16 | — | 1062 | 3156 | 5 | 3 | 0.02579 | 0.099 |
| meshinpainting_pc spec_point_cloud_cong | cuda | fp16-full | bunny | 2048 | stimate | ok | 30.66 | 66.52 | 415 | — | 1062 | 3155 | 92 | 72 | 0.01086 | 0.111 |
| meshinpainting_pc spec_point_cloud_cong | cuda | fp16-full | fastmesh_001 | 2048 | stimate | ok | 49.13 | 68.31 | 634 | — | 1062 | 3158 | 50 | 33 | 0.09928 | 0.020 |
| meshinpainting_pc spec_point_cloud_cong | cuda | fp16-full | mav2_wand | 2048 | stimate | ok | 16.91 | 63.70 | 232 | — | 1062 | 3156 | 92 | 106 | 0.00626 | 0.284 |
| meshinpainting_pc spec_point_cloud_cong | cuda | fp16-full | sphere | 2048 | stimate | ok (troncato) | 180.17 | 101.65 | 1632 | 137.81 | 1062 | 3157 | — | — | — | — |
| meshinpainting_pc spec_point_cloud_cong | cuda | fp16-full | tmg_cat | 2048 | stimate | ok | 88.03 | 78.34 | 986 | — | 1062 | 3158 | 196 | 141 | 0.01270 | 0.059 |

## Stima su visore standalone (roofline, fp16 nominale | int4 best case)

| Modello | Visore | Memoria richiesta [MB] | Budget app [MB] | Entra in memoria | Latenza [s] | Latenza int4 best [s] | Batteria/mesh [%] | Offload edge [s] |
|---|---|---|---|---|---|---|---|---|
| meshinpainting_pc | quest2 | 1079 | 4506 | sì | 0.6 | 0.2 | 0.01 | 0.08 |
| meshinpainting_pc | quest3s | 1079 | 5888 | sì | 0.4 | 0.1 | 0.00 | 0.08 |
| meshanything | quest2 | 1706 | 4506 | sì | 218.9 | 33.7 | 2.61 | 18.35 |
| meshanything | quest3s | 1706 | 5888 | sì | 146.6 | 28.7 | 1.70 | 18.35 |

