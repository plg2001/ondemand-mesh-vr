# Sessione Quest: 20261219_130656_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.29:8000)
- Durata: 0.2 min (dalle 13:07:05, orologio del PC)
- Orologio del visore - orologio del PC: +17.33 s (misurato con adb)
- Server su un altro PC: MeshPad su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +16.95 s
- Visore: Quest 2
- Richieste all'Edge: 12; mesh dalla cache: 3

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 91 | mediana 77 (42-94) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 749 | mediana 1329 (653-3795) |
| Totale, ms | 842 | mediana 1419 (712-3887) |
| Primo pezzo della mesh, ms | 284 | mediana 181 (111-379) |

Provenienza delle richieste secondo il server: 12 da 127.0.0.1 (tunnel SSH da questo PC).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 6 nello stesso passaggio del decoder, in media 4.1 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| lamp_01 | meshpad | 38 | 0.7 | 0.61 | 0.89 | 0.46 | 0.00106 | 6 | 0.0 |
| laptop_01 | meshpad | 59 | 1.1 | 0.60 | 0.89 | 0.46 | 0.00051 | 6 | 0.0 |
| table_01 | meshpad | 124 | 1.3 | 0.71 | 0.85 | 0.60 | 0.00436 | 6 | 0.2 |
| monitor_01 | meshpad | 148 | 2.1 | 0.33 | 0.34 | 0.32 | 0.00137 | 6 | 0.1 |
| bench_01 | meshpad | 168 | 2.2 | 0.69 | 0.72 | 0.66 | 0.00202 | 6 | 0.1 |
| bookcase_01 | meshpad | 182 | 2.5 | 0.27 | 0.28 | 0.26 | 0.00297 | 6 | 0.2 |
| trashcan_01 | meshpad | 31 | 1.1 | 0.23 | 0.40 | 0.16 | 0.01855 | 4 | 0.0 |
| microwave_01 | meshpad | 24 | 0.7 | 0.39 | 0.66 | 0.27 | 0.02416 | 4 | 0.0 |
| chair_01 | meshpad | 219 | 2.6 | 0.54 | 0.56 | 0.51 | 0.00073 | 4 | 0.0 |
| box_01 | meshpad | 37 | 0.7 | 0.74 | 0.67 | 0.83 | 0.00017 | 4 | 0.0 |
| cylinder_01 | meshpad | 46 | 0.7 | 0.04 | 0.04 | 0.04 | 0.02747 | 4 | 0.0 |
| roundtable_01 | meshpad | 266 | 3.8 | 0.07 | 0.06 | 0.07 | 0.00245 | 4 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 55 (27-270) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): lamp_01 1.1 s, laptop_01 1.2 s, table_01 1.4 s, monitor_01 2.2 s, bench_01 2.3 s, bookcase_01 2.6 s, trashcan_01 1.1 s, microwave_01 0.8 s, chair_01 2.7 s, box_01 0.7 s, cylinder_01 0.8 s, roundtable_01 3.9 s
- Primo pezzo (in ordine): lamp_01 0.29 s, laptop_01 0.38 s, table_01 0.33 s, monitor_01 0.31 s, bench_01 0.33 s, bookcase_01 0.33 s, trashcan_01 0.14 s, microwave_01 0.18 s, chair_01 0.14 s, box_01 0.14 s, cylinder_01 0.11 s, roundtable_01 0.14 s
- Dalla cache: mediana 0.8 (0.8-1.1) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 14 s, di cui 5 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 59, 66, 71, 71, 52; frame scartati 50
- fps a regime: mediana 72 (72-72); secondi sotto il 90% dell'obiettivo: 0 (0%)
- fps nei 2 s dopo la prima mesh dall'Edge: –; dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: 72
- Frame scartati (Stale) a regime: 0
- Tempo dell'app per frame (App): mediana 6.4 (6.0-8.3) ms
- Uso CPU / GPU: mediana 0.17 (0.15-0.20) / mediana 0.56 (0.53-0.66)
- Temperatura massima: 27 °C
