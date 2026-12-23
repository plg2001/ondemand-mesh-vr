# Sessione Quest: 20261221_111357_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.34:8000)
- Durata: 2.6 min (dalle 11:14:11, orologio del PC)
- Orologio del visore - orologio del PC: +19.19 s (misurato con adb)
- Server su un altro PC: MeshInPainting (points) su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +19.01 s
- Visore: Quest 2
- Richieste all'Edge: 7; mesh dalla cache: 5

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | mediana 132 (78-219) | mediana 72 (58-109) |
| Caricamento del .glb, ms | mediana 0 (0-31) | mediana 0 (0-0) |
| Server, ms | mediana 69958 (1080-70719) | mediana 1890 (640-5389) |
| Totale, ms | mediana 70091 (1161-70970) | mediana 1958 (750-5458) |
| Primo pezzo della mesh, ms | mediana 365 (84-2618) | mediana 90 (83-97) |

Provenienza delle richieste secondo il server: 7 da 127.0.0.1 (tunnel SSH da questo PC).

## Mesh generate e accuratezza (dal server)

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |
|---|---|---|---|---|---|---|---|
| lamp_01 | meshinpainting_pc | 20 | 1.1 | 0.43 | 0.66 | 0.31 | 0.00078 |
| laptop_01 | meshinpainting_pc | 26 | 0.6 | 0.09 | 0.14 | 0.07 | 0.00263 |
| monitor_01 | meshinpainting_pc | 50 | 70.0 | 0.01 | 0.04 | 0.01 | 0.06972 |
| bookcase_01 | meshinpainting_pc | 13 | 5.4 | 0.02 | 0.10 | 0.01 | 0.28366 |
| trashcan_01 | meshinpainting_pc | 55 | 70.7 | 0.05 | 0.05 | 0.05 | 0.01948 |
| microwave_01 | meshinpainting_pc | 18 | 1.1 | 0.01 | 0.06 | 0.00 | 0.05118 |
| table_01 | meshinpainting_pc | 39 | 2.7 | 0.32 | 0.50 | 0.23 | 0.01210 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 118 (42-420) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): lamp_01 1.6 s, laptop_01 2.4 s, monitor_01 72.6 s, bookcase_01 78.1 s, trashcan_01 76.1 s, microwave_01 10.7 s, table_01 85.5 s
- Primo pezzo (in ordine): lamp_01 0.37 s, laptop_01 1.75 s, monitor_01 2.60 s, bookcase_01 72.77 s, trashcan_01 7.74 s, microwave_01 9.68 s, table_01 82.83 s
- Dalla cache: mediana 1.0 (0.9-1.2) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 153 s, di cui 0 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- fps a regime: mediana 72 (36-73); secondi sotto il 90% dell'obiettivo: 1 (1%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 54 (36-72); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (71-73)
- Frame scartati (Stale) a regime: 43
- Tempo dell'app per frame (App): mediana 7.2 (2.1-8.0) ms
- Uso CPU / GPU: mediana 0.23 (0.20-0.39) / mediana 0.61 (0.33-0.66)
- Temperatura massima: 21 °C
