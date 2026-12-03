# Sessione Quest: 20261203_113626_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.11:8000)
- Durata: 5.5 min (dalle 11:37:06, orologio del PC)
- Orologio del visore - orologio del PC: +1.44 s (misurato con adb)
- Visore: Quest 2
- Richieste all'Edge: 12; mesh dalla cache: 25

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 165 | mediana 51 (24-148) |
| Caricamento del .glb, ms | 28 | mediana 28 (27-28) |
| Server, ms | 41986 | mediana 23889 (5029-40640) |
| Totale, ms | 42187 | mediana 24060 (5085-40756) |

Provenienza delle richieste secondo il server: 12 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |
|---|---|---|---|---|---|---|---|
| chair_01 | meshinpainting | 127 | 42.0 | 0.27 | 0.31 | 0.24 | 0.00172 |
| microwave_01 | meshinpainting | 111 | 31.1 | 0.25 | 0.28 | 0.22 | 0.00187 |
| table_01 | meshinpainting | 20 | 10.4 | 0.20 | 0.25 | 0.17 | 0.04088 |
| trashcan_01 | meshinpainting | 132 | 40.6 | 0.04 | 0.05 | 0.03 | 0.01896 |
| bookcase_01 | meshinpainting | 28 | 20.5 | 0.08 | 0.10 | 0.07 | 0.00915 |
| monitor_01 | meshinpainting | 131 | 37.3 | 0.33 | 0.31 | 0.36 | 0.00131 |
| lamp_01 | meshinpainting | 44 | 15.3 | 0.44 | 0.65 | 0.34 | 0.00051 |
| laptop_01 | meshinpainting | 28 | 10.5 | 0.62 | 0.60 | 0.65 | 0.00044 |
| bench_01 | meshinpainting | 36 | 35.6 | 0.08 | 0.12 | 0.06 | 0.01840 |
| roundtable_01 | meshinpainting | 27 | 33.6 | 0.01 | 0.01 | 0.00 | 0.03200 |
| box_01 | meshinpainting | 12 | 5.0 | 0.60 | 0.59 | 0.61 | 0.00025 |
| cylinder_01 | meshinpainting | 92 | 23.9 | 0.04 | 0.04 | 0.04 | 0.02340 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 157 (53-504) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): chair_01 42.7 s, microwave_01 42.2 s, table_01 19.8 s, trashcan_01 40.8 s, bookcase_01 60.9 s, monitor_01 55.8 s, lamp_01 32.4 s, laptop_01 37.4 s, bench_01 37.0 s, roundtable_01 71.4 s, box_01 77.7 s, cylinder_01 45.3 s
- Dalla cache: mediana 15.6 (14.9-17.3) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 329 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 62
- fps a regime: mediana 72 (38-73); secondi sotto il 90% dell'obiettivo: 3 (1%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 54 (38-69); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-73); lontano dalle mesh: mediana 72 (60-73)
- Frame scartati (Stale) a regime: 74
- Tempo dell'app per frame (App): mediana 5.8 (0.8-7.4) ms
- Uso CPU / GPU: mediana 0.20 (0.13-0.30) / mediana 0.51 (0.27-0.72)
- Temperatura massima: 23 °C
