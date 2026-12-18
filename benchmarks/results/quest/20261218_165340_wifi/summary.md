# Sessione Quest: 20261218_165340_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.29:8000)
- Durata: 0.3 min (dalle 16:53:49, orologio del PC)
- Orologio del visore - orologio del PC: +16.22 s (misurato con adb)
- Server su un altro PC: MeshPad su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +15.75 s
- Visore: Quest 2
- Richieste all'Edge: 12; mesh dalla cache: 5

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 43 | mediana 46 (20-62) |
| Caricamento del .glb, ms | 28 | mediana 28 (26-30) |
| Server, ms | 676 | mediana 1024 (477-3614) |
| Totale, ms | 748 | mediana 1112 (546-3679) |

Provenienza delle richieste secondo il server: 12 da 127.0.0.1 (tunnel SSH da questo PC).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 5 nello stesso passaggio del decoder, in media 3.0 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| lamp_01 | meshpad | 38 | 0.7 | 0.61 | 0.89 | 0.46 | 0.00106 | 5 | 0.0 |
| laptop_01 | meshpad | 59 | 1.0 | 0.60 | 0.89 | 0.46 | 0.00051 | 5 | 0.1 |
| monitor_01 | meshpad | 148 | 1.9 | 0.33 | 0.34 | 0.32 | 0.00137 | 5 | 0.1 |
| bench_01 | meshpad | 168 | 2.0 | 0.69 | 0.72 | 0.66 | 0.00202 | 5 | 0.1 |
| bookcase_01 | meshpad | 182 | 2.2 | 0.27 | 0.28 | 0.26 | 0.00297 | 5 | 0.1 |
| trashcan_01 | meshpad | 31 | 0.8 | 0.23 | 0.40 | 0.16 | 0.01855 | 2 | 0.0 |
| table_01 | meshpad | 124 | 1.0 | 0.71 | 0.85 | 0.60 | 0.00436 | 2 | 0.0 |
| box_01 | meshpad | 37 | 0.5 | 0.74 | 0.67 | 0.83 | 0.00017 | 4 | 0.0 |
| cylinder_01 | meshpad | 46 | 0.6 | 0.04 | 0.04 | 0.04 | 0.02747 | 4 | 0.0 |
| microwave_01 | meshpad | 24 | 0.8 | 0.39 | 0.66 | 0.27 | 0.02416 | 3 | 0.0 |
| chair_01 | meshpad | 219 | 2.7 | 0.54 | 0.56 | 0.51 | 0.00073 | 4 | 0.0 |
| roundtable_01 | meshpad | 266 | 3.6 | 0.07 | 0.06 | 0.07 | 0.00245 | 4 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 53 (26-259) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): lamp_01 1.0 s, laptop_01 1.1 s, monitor_01 2.0 s, bench_01 2.1 s, bookcase_01 2.3 s, trashcan_01 0.8 s, table_01 1.0 s, box_01 0.5 s, cylinder_01 0.7 s, microwave_01 0.8 s, chair_01 2.8 s, roundtable_01 3.7 s
- Dalla cache: mediana 15.4 (15.0-15.7) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 20 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 60, 69; frame scartati 18
- fps a regime: mediana 72 (51-72); secondi sotto il 90% dell'obiettivo: 1 (6%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 72 (72-72); dopo le altre dall'Edge: mediana 72 (51-72); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (72-72)
- Frame scartati (Stale) a regime: 26
- Tempo dell'app per frame (App): mediana 6.7 (4.5-16.6) ms
- Uso CPU / GPU: mediana 0.17 (0.14-0.23) / mediana 0.61 (0.44-0.66)
- Temperatura massima: 28 °C
