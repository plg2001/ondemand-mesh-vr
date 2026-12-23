# Sessione Quest: 20261221_115040_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.34:8000)
- Durata: 0.6 min (dalle 11:50:55, orologio del PC)
- Orologio del visore - orologio del PC: +19.25 s (misurato con adb)
- Server su un altro PC: MeshInPainting (points) su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +19.02 s
- Visore: Quest 2
- Richieste all'Edge: 11; mesh dalla cache: 8

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 84 | mediana 73 (51-148) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 1006 | mediana 2651 (310-7775) |
| Totale, ms | 1092 | mediana 2724 (363-7841) |
| Primo pezzo della mesh, ms | 212 | mediana 96 (83-1101) |

Provenienza delle richieste secondo il server: 11 da 127.0.0.1 (tunnel SSH da questo PC).

## Mesh generate e accuratezza (dal server)

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |
|---|---|---|---|---|---|---|---|
| lamp_01 | meshinpainting_pc | 14 | 1.0 | 0.25 | 0.62 | 0.16 | 0.00210 |
| laptop_01 | meshinpainting_pc | 24 | 0.6 | 0.38 | 0.41 | 0.36 | 0.00097 |
| monitor_01 | meshinpainting_pc | 131 | 2.5 | 0.38 | 0.38 | 0.39 | 0.00126 |
| bookcase_01 | meshinpainting_pc | 13 | 1.8 | 0.15 | 0.20 | 0.12 | 0.00494 |
| trashcan_01 | meshinpainting_pc | 4 | 7.8 | 0.00 | 0.00 | 0.00 | 0.09859 |
| table_01 | meshinpainting_pc | 58 | 1.2 | 0.51 | 0.58 | 0.46 | 0.00483 |
| bench_01 | meshinpainting_pc | 7 | 4.2 | 0.25 | 0.56 | 0.16 | 0.03404 |
| roundtable_01 | meshinpainting_pc | 17 | 2.8 | 0.03 | 0.06 | 0.02 | 0.01740 |
| box_01 | meshinpainting_pc | 14 | 0.3 | 0.55 | 0.48 | 0.64 | 0.00926 |
| chair_01 | meshinpainting_pc | 98 | 4.3 | 0.16 | 0.24 | 0.12 | 0.00232 |
| cylinder_01 | meshinpainting_pc | 15 | 5.4 | 0.07 | 0.07 | 0.08 | 0.02411 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 56 (31-105) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): lamp_01 1.3 s, laptop_01 2.1 s, monitor_01 4.7 s, bookcase_01 6.6 s, trashcan_01 10.4 s, table_01 13.2 s, bench_01 4.3 s, roundtable_01 7.0 s, box_01 7.5 s, chair_01 4.4 s, cylinder_01 9.5 s
- Primo pezzo (in ordine): lamp_01 0.21 s, laptop_01 1.46 s, monitor_01 2.19 s, bookcase_01 4.84 s, trashcan_01 3.66 s, table_01 12.01 s, bench_01 0.10 s, roundtable_01 4.22 s, box_01 7.21 s, chair_01 0.08 s, cylinder_01 4.22 s
- Dalla cache: mediana 0.9 (0.8-2.4) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 34 s, di cui 0 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- fps a regime: mediana 72 (52-72); secondi sotto il 90% dell'obiettivo: 1 (3%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 62 (52-72); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (71-72)
- Frame scartati (Stale) a regime: 27
- Tempo dell'app per frame (App): mediana 7.1 (2.0-10.7) ms
- Uso CPU / GPU: mediana 0.17 (0.14-0.24) / mediana 0.61 (0.39-0.66)
- Temperatura massima: 25 °C
