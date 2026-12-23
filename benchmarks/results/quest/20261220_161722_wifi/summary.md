# Sessione Quest: 20261220_161722_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.34:8000)
- Durata: 0.6 min (dalle 16:17:37, orologio del PC)
- Orologio del visore - orologio del PC: +19.30 s (misurato con adb)
- Server su un altro PC: TreeMeshGPT su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +18.32 s
- Visore: Quest 2
- Richieste all'Edge: 12; mesh dalla cache: 22

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 634 | mediana 394 (148-623) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 1027 | mediana 1510 (218-4268) |
| Totale, ms | 1666 | mediana 1978 (614-4680) |
| Primo pezzo della mesh, ms | 745 | mediana 431 (265-611) |

Provenienza delle richieste secondo il server: 12 da 127.0.0.1 (tunnel SSH da questo PC).

## Mesh generate e accuratezza (dal server)

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |
|---|---|---|---|---|---|---|---|
| lamp_01 | treemeshgpt | 56 | 1.0 | 1.00 | 1.00 | 1.00 | 0.00003 |
| laptop_01 | treemeshgpt | 50 | 0.7 | 0.98 | 0.98 | 0.98 | 0.00007 |
| monitor_01 | treemeshgpt | 61 | 1.1 | 0.95 | 0.91 | 0.99 | 0.00007 |
| bookcase_01 | treemeshgpt | 96 | 1.6 | 0.98 | 0.98 | 0.98 | 0.00006 |
| trashcan_01 | treemeshgpt | 87 | 1.5 | 0.99 | 0.99 | 0.99 | 0.00004 |
| table_01 | treemeshgpt | 128 | 2.1 | 0.98 | 0.98 | 0.99 | 0.00005 |
| bench_01 | treemeshgpt | 175 | 2.3 | 0.96 | 0.95 | 0.97 | 0.00010 |
| roundtable_01 | treemeshgpt | 76 | 1.0 | 1.00 | 1.00 | 1.00 | 0.00004 |
| box_01 | treemeshgpt | 12 | 0.2 | 0.98 | 0.98 | 0.98 | 0.00006 |
| microwave_01 | treemeshgpt | 107 | 1.5 | 0.85 | 0.85 | 0.85 | 0.00025 |
| chair_01 | treemeshgpt | 271 | 3.7 | 0.99 | 0.99 | 0.99 | 0.00005 |
| cylinder_01 | treemeshgpt | 274 | 4.3 | 0.98 | 0.99 | 0.97 | 0.00005 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 27 (24-28) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): lamp_01 2.2 s, laptop_01 3.3 s, monitor_01 4.8 s, bookcase_01 6.8 s, trashcan_01 3.7 s, table_01 11.4 s, bench_01 2.5 s, roundtable_01 4.0 s, box_01 4.7 s, microwave_01 2.0 s, chair_01 5.9 s, cylinder_01 4.9 s
- Primo pezzo (in ordine): lamp_01 0.75 s, laptop_01 2.58 s, monitor_01 3.64 s, bookcase_01 5.25 s, trashcan_01 2.40 s, table_01 9.30 s, bench_01 0.40 s, roundtable_01 3.05 s, box_01 4.54 s, microwave_01 0.42 s, chair_01 2.47 s, cylinder_01 0.81 s
- Dalla cache: mediana 0.9 (0.9-4.1) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 34 s, di cui 0 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- fps a regime: mediana 72 (68-72); secondi sotto il 90% dell'obiettivo: 0 (0%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 70 (68-71); dopo le altre dall'Edge: mediana 72 (70-72); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (71-72)
- Frame scartati (Stale) a regime: 48
- Tempo dell'app per frame (App): mediana 6.6 (2.3-7.8) ms
- Uso CPU / GPU: mediana 0.21 (0.16-0.36) / mediana 0.58 (0.46-0.65)
- Temperatura massima: 26 °C
