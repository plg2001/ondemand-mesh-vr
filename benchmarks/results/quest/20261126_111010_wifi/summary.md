# Sessione Quest: 20261126_111010_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.5:8000)
- Durata: 2.0 min (dalle 11:10:39, orologio del PC)
- Orologio del visore - orologio del PC: +13.39 s (misurato con adb)
- Visore: Quest 2
- Richieste all'Edge: 6; mesh dalla cache: 3

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 56 | mediana 40 (32-215) |
| Caricamento del .glb, ms | 28 | mediana 28 (28-28) |
| Server, ms | 25139 | mediana 18594 (5177-29012) |
| Totale, ms | 25225 | mediana 18796 (5240-29072) |

Provenienza delle richieste secondo il server: 6 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |
|---|---|---|---|---|---|---|---|
| chair_01 | meshpad | 197 | 25.1 | 0.67 | 0.71 | 0.64 | 0.00096 |
| box_01 | meshpad | 28 | 5.2 | 0.66 | 0.62 | 0.71 | 0.00386 |
| bench_01 | meshpad | 97 | 18.7 | 0.64 | 0.71 | 0.58 | 0.00303 |
| lamp_01 | meshpad | 46 | 8.5 | 0.46 | 0.89 | 0.31 | 0.00132 |
| bookcase_01 | meshpad | 180 | 29.0 | 0.41 | 0.52 | 0.34 | 0.00229 |
| table_01 | meshpad | 116 | 18.6 | 0.49 | 0.62 | 0.41 | 0.00305 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 88 (82-108) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): chair_01 25.5 s, box_01 5.2 s, bench_01 23.9 s, lamp_01 26.3 s, bookcase_01 36.9 s, table_01 18.8 s
- Dalla cache: mediana 15.9 (15.2-16.1) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 117 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 72; frame scartati 59
- fps a regime: mediana 72 (52-73); secondi sotto il 90% dell'obiettivo: 2 (2%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 62 (52-72); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-73); lontano dalle mesh: mediana 72 (63-72)
- Frame scartati (Stale) a regime: 43
- Tempo dell'app per frame (App): mediana 5.5 (1.1-6.5) ms
- Uso CPU / GPU: mediana 0.18 (0.10-0.25) / mediana 0.50 (0.26-0.55)
- Temperatura massima: 26 °C
