# Sessione Quest: 20261218_170957_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.29:8000)
- Durata: 0.2 min (dalle 17:10:07, orologio del PC)
- Orologio del visore - orologio del PC: +16.26 s (misurato con adb)
- Server su un altro PC: MeshPad su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +15.75 s
- Visore: Quest 2
- Richieste all'Edge: 12; mesh dalla cache: 3

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 130 | mediana 106 (59-269) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 640 | mediana 1330 (666-3237) |
| Totale, ms | 770 | mediana 1463 (725-3373) |
| Primo pezzo della mesh, ms | 390 | mediana 377 (112-448) |

Provenienza delle richieste secondo il server: 12 da 127.0.0.1 (tunnel SSH da questo PC).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 8 nello stesso passaggio del decoder, in media 4.7 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| box_01 | meshpad | 37 | 0.6 | 0.74 | 0.67 | 0.83 | 0.00017 | 8 | 0.2 |
| lamp_01 | meshpad | 38 | 0.8 | 0.61 | 0.89 | 0.46 | 0.00106 | 8 | 0.0 |
| laptop_01 | meshpad | 59 | 1.2 | 0.60 | 0.89 | 0.46 | 0.00051 | 8 | 0.0 |
| table_01 | meshpad | 124 | 1.3 | 0.71 | 0.85 | 0.60 | 0.00436 | 8 | 0.2 |
| monitor_01 | meshpad | 80 | 1.4 | 0.38 | 0.35 | 0.41 | 0.00105 | 8 | 0.1 |
| bench_01 | meshpad | 168 | 2.2 | 0.69 | 0.72 | 0.66 | 0.00202 | 8 | 0.1 |
| bookcase_01 | meshpad | 188 | 3.1 | 0.65 | 0.62 | 0.68 | 0.00036 | 8 | 0.1 |
| roundtable_01 | meshpad | 237 | 3.2 | 0.06 | 0.05 | 0.07 | 0.00248 | 8 | 0.2 |
| trashcan_01 | meshpad | 31 | 0.9 | 0.23 | 0.40 | 0.16 | 0.01855 | 3 | 0.0 |
| microwave_01 | meshpad | 24 | 0.7 | 0.39 | 0.66 | 0.27 | 0.02416 | 3 | 0.0 |
| cylinder_01 | meshpad | 46 | 0.7 | 0.04 | 0.04 | 0.04 | 0.02747 | 2 | 0.0 |
| chair_01 | meshpad | 217 | 2.5 | 0.53 | 0.56 | 0.51 | 0.00073 | 3 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 42 (27-266) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): box_01 1.0 s, lamp_01 1.1 s, laptop_01 1.3 s, table_01 1.5 s, monitor_01 1.5 s, bench_01 2.3 s, bookcase_01 3.2 s, roundtable_01 3.4 s, trashcan_01 1.0 s, microwave_01 0.8 s, cylinder_01 0.7 s, chair_01 2.6 s
- Primo pezzo (in ordine): box_01 0.40 s, lamp_01 0.34 s, laptop_01 0.45 s, table_01 0.40 s, monitor_01 0.38 s, bench_01 0.38 s, bookcase_01 0.38 s, roundtable_01 0.40 s, trashcan_01 0.14 s, microwave_01 0.18 s, cylinder_01 0.11 s, chair_01 0.14 s
- Dalla cache: mediana 1.7 (1.1-3.1) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 12 s, di cui 0 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- fps a regime: mediana 72 (52-72); secondi sotto il 90% dell'obiettivo: 1 (8%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 62 (52-71); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: –; lontano dalle mesh: mediana 72 (72-72)
- Frame scartati (Stale) a regime: 26
- Tempo dell'app per frame (App): mediana 7.0 (2.3-8.4) ms
- Uso CPU / GPU: mediana 0.20 (0.15-0.29) / mediana 0.62 (0.41-0.71)
- Temperatura massima: 28 °C
