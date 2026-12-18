# Sessione Quest: 20261218_163816_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.29:8000)
- Durata: 0.4 min (dalle 16:38:25, orologio del PC)
- Orologio del visore - orologio del PC: +16.19 s (misurato con adb)
- Server su un altro PC: MeshPad su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +15.75 s
- Visore: Quest 2
- Richieste all'Edge: 12; mesh dalla cache: 6

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 49 | mediana 54 (23-95) |
| Caricamento del .glb, ms | 29 | mediana 28 (27-28) |
| Server, ms | 2165 | mediana 3512 (1188-6038) |
| Totale, ms | 2244 | mediana 3637 (1241-6126) |

Provenienza delle richieste secondo il server: 12 da 127.0.0.1 (tunnel SSH da questo PC).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 4 nello stesso passaggio del decoder, in media 1.9 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| microwave_01 | meshpad | 24 | 2.2 | 0.39 | 0.66 | 0.27 | 0.02416 | 2 | 0.7 |
| cylinder_01 | meshpad | 46 | 2.8 | 0.04 | 0.04 | 0.04 | 0.02747 | 2 | 1.4 |
| chair_01 | meshpad | 223 | 3.3 | 0.54 | 0.56 | 0.51 | 0.00073 | 2 | 0.0 |
| table_01 | meshpad | 124 | 1.7 | 0.71 | 0.85 | 0.60 | 0.00436 | 2 | 0.0 |
| trashcan_01 | meshpad | 31 | 1.7 | 0.23 | 0.40 | 0.16 | 0.01855 | 2 | 0.2 |
| box_01 | meshpad | 37 | 1.2 | 0.74 | 0.67 | 0.83 | 0.00017 | 1 | 0.0 |
| laptop_01 | meshpad | 59 | 3.5 | 0.60 | 0.89 | 0.46 | 0.00051 | 4 | 1.6 |
| lamp_01 | meshpad | 38 | 3.7 | 0.61 | 0.89 | 0.46 | 0.00106 | 4 | 2.2 |
| bench_01 | meshpad | 168 | 4.1 | 0.69 | 0.72 | 0.66 | 0.00202 | 4 | 1.0 |
| roundtable_01 | meshpad | 237 | 4.6 | 0.06 | 0.05 | 0.07 | 0.00248 | 4 | 0.6 |
| monitor_01 | meshpad | 109 | 5.0 | 0.40 | 0.37 | 0.43 | 0.00095 | 3 | 2.8 |
| bookcase_01 | meshpad | 182 | 6.0 | 0.27 | 0.28 | 0.26 | 0.00297 | 2 | 3.4 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 53 (33-255) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): microwave_01 2.5 s, cylinder_01 2.9 s, chair_01 3.4 s, table_01 1.8 s, trashcan_01 1.8 s, box_01 1.2 s, laptop_01 3.6 s, lamp_01 3.8 s, bench_01 4.2 s, roundtable_01 4.7 s, monitor_01 5.1 s, bookcase_01 6.1 s
- Dalla cache: mediana 15.2 (5.3-15.9) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 22 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 68; frame scartati 19
- fps a regime: mediana 72 (63-73); secondi sotto il 90% dell'obiettivo: 1 (5%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 68 (63-72); dopo le altre dall'Edge: mediana 72 (69-72); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (72-73)
- Frame scartati (Stale) a regime: 26
- Tempo dell'app per frame (App): mediana 5.8 (1.8-7.1) ms
- Uso CPU / GPU: mediana 0.16 (0.14-0.21) / mediana 0.49 (0.22-0.59)
- Temperatura massima: 28 °C
