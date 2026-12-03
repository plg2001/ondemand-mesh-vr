# Sessione Quest: 20261203_162048_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.11:8000)
- Durata: 3.9 min (dalle 16:21:21, orologio del PC)
- Orologio del visore - orologio del PC: +1.92 s (misurato con adb)
- Visore: Quest 2
- Richieste all'Edge: 12; mesh dalla cache: 33

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 120 | mediana 84 (26-127) |
| Caricamento del .glb, ms | 28 | mediana 28 (28-29) |
| Server, ms | 25503 | mediana 13780 (3072-29211) |
| Totale, ms | 25653 | mediana 13883 (3204-29355) |

Provenienza delle richieste secondo il server: 12 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |
|---|---|---|---|---|---|---|---|
| chair_01 | meshinpainting | 184 | 25.5 | 0.32 | 0.32 | 0.32 | 0.00280 |
| cylinder_01 | meshinpainting | 92 | 11.9 | 0.04 | 0.04 | 0.03 | 0.02571 |
| box_01 | meshinpainting | 12 | 3.1 | 0.35 | 0.34 | 0.37 | 0.00048 |
| roundtable_01 | meshinpainting | 76 | 10.3 | 0.01 | 0.01 | 0.02 | 0.01807 |
| bench_01 | meshinpainting | 113 | 16.9 | 0.12 | 0.11 | 0.12 | 0.00637 |
| laptop_01 | meshinpainting | 20 | 25.4 | 0.03 | 0.05 | 0.02 | 0.04182 |
| lamp_01 | meshinpainting | 44 | 7.6 | 0.39 | 0.67 | 0.27 | 0.00055 |
| monitor_01 | meshinpainting | 78 | 24.2 | 0.31 | 0.34 | 0.29 | 0.00191 |
| bookcase_01 | meshinpainting | 45 | 29.2 | 0.07 | 0.11 | 0.05 | 0.00532 |
| microwave_01 | meshinpainting | 110 | 13.8 | 0.24 | 0.27 | 0.22 | 0.00188 |
| table_01 | meshinpainting | 70 | 10.7 | 0.39 | 0.42 | 0.37 | 0.00846 |
| trashcan_01 | meshinpainting | 63 | 23.8 | 0.18 | 0.23 | 0.14 | 0.01341 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 125 (57-390) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): chair_01 25.9 s, cylinder_01 37.9 s, box_01 5.9 s, roundtable_01 15.0 s, bench_01 29.6 s, laptop_01 37.8 s, lamp_01 44.4 s, monitor_01 27.9 s, bookcase_01 57.3 s, microwave_01 27.8 s, table_01 54.6 s, trashcan_01 34.0 s
- Dalla cache: mediana 15.8 (15.0-20.3) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 227 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 57
- fps a regime: mediana 72 (61-75); secondi sotto il 90% dell'obiettivo: 1 (0%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 69 (66-72); dopo le altre dall'Edge: mediana 72 (72-73); dopo quelle dalla cache: mediana 72 (72-73); lontano dalle mesh: mediana 72 (61-75)
- Frame scartati (Stale) a regime: 47
- Tempo dell'app per frame (App): mediana 5.9 (1.1-7.7) ms
- Uso CPU / GPU: mediana 0.17 (0.13-0.28) / mediana 0.53 (0.24-0.67)
- Temperatura massima: 22 °C
