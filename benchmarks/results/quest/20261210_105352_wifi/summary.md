# Sessione Quest: 20261210_105352_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.16:8000)
- Durata: 1.2 min (dalle 10:54:36, orologio del PC)
- Orologio del visore - orologio del PC: +7.70 s (misurato con adb)
- Visore: Quest 2
- Richieste all'Edge: 3; mesh dalla cache: 3

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 160 | mediana 79 (77-82) |
| Caricamento del .glb, ms | 25 | mediana 28 (28-28) |
| Server, ms | 26323 | mediana 12974 (3832-22116) |
| Totale, ms | 26514 | mediana 13082 (3943-22222) |

Provenienza delle richieste secondo il server: 3 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |
|---|---|---|---|---|---|---|---|
| chair_01 | meshinpainting | 184 | 26.3 | 0.32 | 0.32 | 0.32 | 0.00280 |
| box_01 | meshinpainting | 12 | 3.8 | 0.35 | 0.34 | 0.37 | 0.00048 |
| bench_01 | meshinpainting | 113 | 22.1 | 0.12 | 0.11 | 0.12 | 0.00637 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 117 (57-131) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): chair_01 26.8 s, box_01 4.1 s, bench_01 22.2 s
- Dalla cache: mediana 15.3 (15.3-15.9) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 68 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 58
- fps a regime: mediana 72 (60-74); secondi sotto il 90% dell'obiettivo: 2 (3%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 65 (60-70); dopo le altre dall'Edge: mediana 72 (72-73); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (63-74)
- Frame scartati (Stale) a regime: 49
- Tempo dell'app per frame (App): mediana 5.6 (1.2-6.8) ms
- Uso CPU / GPU: mediana 0.17 (0.09-0.25) / mediana 0.49 (0.23-0.58)
- Temperatura massima: 22 °C
