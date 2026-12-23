# Sessione Quest: 20261220_191334_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.34:8000)
- Durata: 1.8 min (dalle 19:13:49, orologio del PC)
- Orologio del visore - orologio del PC: +19.63 s (misurato con adb)
- Server su un altro PC: MeshAnything V2 su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +18.39 s
- Visore: Quest 2
- Richieste all'Edge: 12; mesh dalla cache: 38

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 241 | mediana 276 (104-471) |
| Caricamento del .glb, ms | 14 | mediana 28 (28-29) |
| Server, ms | 1839 | mediana 6740 (1289-24201) |
| Totale, ms | 2097 | mediana 7132 (1451-24508) |
| Primo pezzo della mesh, ms | 241 | mediana 167 (153-482) |

Provenienza delle richieste secondo il server: 12 da 127.0.0.1 (tunnel SSH da questo PC).

## Mesh generate e accuratezza (dal server)

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |
|---|---|---|---|---|---|---|---|
| lamp_01 | meshanything | 60 | 1.8 | 0.90 | 0.93 | 0.87 | 0.00011 |
| monitor_01 | meshanything | 56 | 2.1 | 0.92 | 0.92 | 0.91 | 0.00010 |
| bookcase_01 | meshanything | 276 | 7.1 | 0.74 | 0.74 | 0.74 | 0.00016 |
| trashcan_01 | meshanything | 178 | 6.7 | 0.83 | 0.75 | 0.93 | 0.00015 |
| table_01 | meshanything | 116 | 3.5 | 0.67 | 0.59 | 0.79 | 0.00022 |
| microwave_01 | meshanything | 142 | 12.5 | 0.43 | 0.40 | 0.47 | 0.00070 |
| chair_01 | meshanything | 559 | 24.2 | 0.63 | 0.59 | 0.69 | 0.00060 |
| bench_01 | meshanything | 412 | 12.8 | 0.64 | 0.56 | 0.74 | 0.00033 |
| roundtable_01 | meshanything | 120 | 4.3 | 0.52 | 0.40 | 0.74 | 0.00025 |
| box_01 | meshanything | 44 | 1.6 | 0.59 | 0.68 | 0.52 | 0.00016 |
| laptop_01 | meshanything | 36 | 1.3 | 0.58 | 0.54 | 0.62 | 0.00226 |
| cylinder_01 | meshanything | 390 | 13.7 | 0.80 | 0.79 | 0.82 | 0.00012 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 29 (25-53) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): lamp_01 2.4 s, monitor_01 5.0 s, bookcase_01 12.6 s, trashcan_01 17.7 s, table_01 23.5 s, microwave_01 12.6 s, chair_01 25.9 s, bench_01 28.6 s, roundtable_01 32.8 s, box_01 34.6 s, laptop_01 36.4 s, cylinder_01 14.1 s
- Primo pezzo (in ordine): lamp_01 0.24 s, monitor_01 2.85 s, bookcase_01 5.17 s, trashcan_01 10.75 s, table_01 20.13 s, microwave_01 0.17 s, chair_01 1.60 s, bench_01 15.52 s, roundtable_01 28.56 s, box_01 33.03 s, laptop_01 35.13 s, cylinder_01 0.29 s
- Dalla cache: mediana 15.7 (15.1-22.1) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 110 s, di cui 0 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- fps a regime: mediana 72 (54-72); secondi sotto il 90% dell'obiettivo: 1 (1%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 63 (54-72); dopo le altre dall'Edge: mediana 72 (71-72); dopo quelle dalla cache: mediana 72 (71-72); lontano dalle mesh: mediana 72 (71-72)
- Frame scartati (Stale) a regime: 37
- Tempo dell'app per frame (App): mediana 7.2 (2.3-8.1) ms
- Uso CPU / GPU: mediana 0.20 (0.14-0.31) / mediana 0.61 (0.43-0.66)
- Temperatura massima: 28 °C
