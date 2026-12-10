# Sessione Quest: 20261210_105947_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.16:8000)
- Durata: 0.3 min (dalle 11:00:20, orologio del PC)
- Orologio del visore - orologio del PC: +7.71 s (misurato con adb)
- Visore: Quest 2
- Richieste all'Edge: 1; mesh dalla cache: 0

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 75 | – |
| Caricamento del .glb, ms | 27 | – |
| Server, ms | 3466 | – |
| Totale, ms | 3570 | – |

Provenienza delle richieste secondo il server: 1 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |
|---|---|---|---|---|---|---|---|
| box_01 | meshinpainting | 12 | 3.5 | 0.35 | 0.34 | 0.37 | 0.00048 |

Il calcolo dell'accuratezza è compreso nel tempo del server: 67 ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): box_01 4.0 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 15 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 48
- fps a regime: mediana 72 (52-74); secondi sotto il 90% dell'obiettivo: 2 (14%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 62 (52-72); dopo le altre dall'Edge: –; dopo quelle dalla cache: –; lontano dalle mesh: mediana 72 (62-74)
- Frame scartati (Stale) a regime: 40
- Tempo dell'app per frame (App): mediana 6.2 (1.1-25.2) ms
- Uso CPU / GPU: mediana 0.15 (0.13-0.22) / mediana 0.51 (0.28-0.59)
- Temperatura massima: 24 °C
