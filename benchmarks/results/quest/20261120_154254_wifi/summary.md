# Sessione Quest: 20261120_154254_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.5:8000)
- Durata: 0.6 min (dalle 15:43:23, orologio del PC)
- Orologio del visore - orologio del PC: +9.40 s (misurato con adb)
- Visore: Quest 2
- Richieste all'Edge: 1; mesh dalla cache: 0

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 126 | – |
| Caricamento del .glb, ms | 28 | – |
| Server, ms | 25342 | – |
| Totale, ms | 25497 | – |

Provenienza delle richieste secondo il server: 1 da 192.168.1.10 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |
|---|---|---|---|---|---|---|---|
| chair_01 | meshpad | 197 | 25.3 | 0.67 | 0.71 | 0.64 | 0.00096 |

Il calcolo dell'accuratezza è compreso nel tempo del server: 82 ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): chair_01 25.5 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 36 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 72; frame scartati 58
- fps a regime: mediana 72 (53-72); secondi sotto il 90% dell'obiettivo: 1 (3%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 62 (53-72); dopo le altre dall'Edge: –; dopo quelle dalla cache: –; lontano dalle mesh: mediana 72 (66-72)
- Frame scartati (Stale) a regime: 43
- Tempo dell'app per frame (App): mediana 5.7 (1.4-24.5) ms
- Uso CPU / GPU: mediana 0.17 (0.13-0.21) / mediana 0.55 (0.35-0.68)
- Temperatura massima: 25 °C
