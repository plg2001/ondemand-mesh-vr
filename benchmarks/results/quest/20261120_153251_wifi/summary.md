# Sessione Quest: 20261120_153251_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.5:8000)
- Durata: 2.3 min (dalle 15:33:17, orologio del PC)
- Orologio del visore - orologio del PC: +9.37 s (misurato con adb)
- Visore: Quest 2
- Richieste all'Edge: 6; mesh dalla cache: 4

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 80 | mediana 70 (19-142) |
| Caricamento del .glb, ms | 28 | mediana 28 (28-28) |
| Server, ms | 24971 | mediana 18559 (5293-29454) |
| Totale, ms | 25081 | mediana 18658 (5435-29520) |

Provenienza delle richieste secondo il server: 6 da 192.168.1.10 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |
|---|---|---|---|---|---|---|---|
| chair_01 | meshpad | 197 | 25.0 | 0.67 | 0.71 | 0.64 | 0.00096 |
| box_01 | meshpad | 28 | 5.3 | 0.66 | 0.62 | 0.71 | 0.00386 |
| bench_01 | meshpad | 97 | 18.6 | 0.64 | 0.71 | 0.58 | 0.00303 |
| lamp_01 | meshpad | 46 | 8.5 | 0.46 | 0.89 | 0.31 | 0.00132 |
| bookcase_01 | meshpad | 180 | 29.5 | 0.41 | 0.52 | 0.34 | 0.00229 |
| table_01 | meshpad | 116 | 18.7 | 0.49 | 0.62 | 0.41 | 0.00305 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 90 (81-109) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): chair_01 25.1 s, box_01 5.4 s, bench_01 23.8 s, lamp_01 26.1 s, bookcase_01 35.3 s, table_01 50.4 s
- Dalla cache: mediana 15.4 (2.2-15.7) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 121 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 58
- fps a regime: mediana 72 (52-74); secondi sotto il 90% dell'obiettivo: 3 (2%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 62 (52-72); dopo le altre dall'Edge: mediana 72 (72-73); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (57-74)
- Frame scartati (Stale) a regime: 53
- Tempo dell'app per frame (App): mediana 5.5 (1.6-8.5) ms
- Uso CPU / GPU: mediana 0.18 (0.12-0.30) / mediana 0.51 (0.39-0.83)
- Temperatura massima: 24 °C
