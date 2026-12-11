# Riepilogo benchmark

## Inferenza reale

Run *troncati*: 64 token AR per misurare i ms/token; la colonna *Stima completa* li estrapola a una mesh da 800 facce. Vertici, triangoli e qualità solo per generazioni complete.

*Normali*: quelle vere della mesh originale (*dalla mesh*) oppure stimate dai punti come fa il server per il visore, che manda solo i punti (*stimate*).

| Modello | Device | Prec. | Shape | Punti | Normali | Stato | Inferenza [s] | ms/token (p50) | Token | Stima completa [s] | Picco VRAM [MB] | Picco RAM privata [MB] | Vertici | Triangoli | Chamfer-L2 | F-score@1% |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| fastmesh V1K | cpu | fp32 | box | 2048 | dalla mesh | ok | 70.04 | 119.52 | 409 | — | — | 5726 | 337 | 1552 | 0.00030 | 0.382 |
| fastmesh V1K | cpu | fp32 | bunny | 2048 | dalla mesh | ok | 109.37 | 128.28 | 731 | — | — | 6118 | 579 | 2344 | 0.00019 | 0.654 |
| fastmesh V1K | cpu | fp32 | fastmesh_001 | 2048 | dalla mesh | ok | 196.76 | 141.30 | 1255 | — | — | 6741 | 1112 | 5192 | 0.00015 | 0.750 |
| fastmesh V1K | cpu | fp32 | mav2_wand | 2048 | dalla mesh | ok | 140.88 | 133.14 | 917 | — | — | 6118 | 876 | 4341 | 0.00008 | 0.923 |
| fastmesh V1K | cpu | fp32 | sphere | 2048 | dalla mesh | ok | 150.69 | 135.40 | 979 | — | — | 6118 | 778 | 2571 | 0.00031 | 0.205 |
| fastmesh V1K | cpu | fp32 | tmg_cat | 2048 | dalla mesh | ok | 190.44 | 140.80 | 1217 | — | — | 6718 | 1104 | 6003 | 0.00012 | 0.814 |

## Stima su visore standalone (roofline, fp16 nominale | int4 best case)

| Modello | Visore | Memoria richiesta [MB] | Budget app [MB] | Entra in memoria | Latenza [s] | Latenza int4 best [s] | Batteria/mesh [%] | Offload edge [s] |
|---|---|---|---|---|---|---|---|---|
| fastmesh | quest2 | 2559 | 4506 | sì | 21.5 | 4.0 | 0.26 | 2.01 |
| fastmesh | quest3s | 2559 | 5888 | sì | 14.1 | 3.0 | 0.16 | 2.01 |

