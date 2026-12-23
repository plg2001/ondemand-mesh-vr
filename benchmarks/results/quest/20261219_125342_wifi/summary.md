# Sessione Quest: 20261219_125342_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.29:8000)
- Durata: 2.7 min (dalle 12:54:00, orologio del PC)
- Orologio del visore - orologio del PC: +17.31 s (misurato con adb)
- Visore: Quest 2
- Richieste all'Edge: 12; mesh dalla cache: 12

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 100 | mediana 124 (57-174) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 8843 | mediana 64725 (23558-142547) |
| Totale, ms | 8948 | mediana 64828 (23687-142605) |
| Primo pezzo della mesh, ms | 2525 | mediana 12505 (5098-21287) |

Provenienza delle richieste secondo il server: 12 da 192.168.1.31 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 10 nello stesso passaggio del decoder, in media 5.4 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| lamp_01 | meshpad | 38 | 8.8 | 0.61 | 0.89 | 0.46 | 0.00106 | 3 | 0.0 |
| laptop_01 | meshpad | 59 | 23.6 | 0.60 | 0.89 | 0.46 | 0.00051 | 7 | 4.5 |
| monitor_01 | meshpad | 103 | 41.9 | 0.40 | 0.37 | 0.43 | 0.00095 | 10 | 2.1 |
| trashcan_01 | meshpad | 31 | 42.3 | 0.23 | 0.40 | 0.16 | 0.01855 | 10 | 3.9 |
| microwave_01 | meshpad | 24 | 45.2 | 0.39 | 0.66 | 0.27 | 0.02416 | 10 | 5.5 |
| table_01 | meshpad | 124 | 76.3 | 0.71 | 0.85 | 0.60 | 0.00436 | 10 | 11.9 |
| box_01 | meshpad | 37 | 64.7 | 0.74 | 0.67 | 0.83 | 0.00017 | 10 | 14.1 |
| cylinder_01 | meshpad | 46 | 57.4 | 0.04 | 0.04 | 0.04 | 0.02747 | 10 | 5.7 |
| bench_01 | meshpad | 173 | 109.1 | 0.79 | 0.80 | 0.78 | 0.00036 | 10 | 9.4 |
| bookcase_01 | meshpad | 182 | 113.5 | 0.27 | 0.28 | 0.26 | 0.00297 | 10 | 6.9 |
| chair_01 | meshpad | 217 | 128.1 | 0.53 | 0.56 | 0.51 | 0.00073 | 10 | 9.0 |
| roundtable_01 | meshpad | 266 | 142.5 | 0.07 | 0.06 | 0.07 | 0.00245 | 10 | 10.8 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 117 (58-525) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): lamp_01 9.2 s, laptop_01 23.7 s, monitor_01 42.1 s, trashcan_01 42.4 s, microwave_01 45.3 s, table_01 76.4 s, box_01 64.8 s, cylinder_01 57.6 s, bench_01 109.3 s, bookcase_01 113.7 s, chair_01 128.2 s, roundtable_01 142.6 s
- Primo pezzo (in ordine): lamp_01 2.53 s, laptop_01 8.50 s, monitor_01 5.10 s, trashcan_01 8.63 s, microwave_01 10.55 s, table_01 15.61 s, box_01 21.29 s, cylinder_01 15.05 s, bench_01 12.51 s, bookcase_01 10.06 s, chair_01 13.94 s, roundtable_01 15.65 s
- Dalla cache: mediana 0.9 (0.9-187.8) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 163 s, di cui 0 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- fps a regime: mediana 72 (41-73); secondi sotto il 90% dell'obiettivo: 3 (2%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 64 (55-72); dopo le altre dall'Edge: mediana 72 (72-73); dopo quelle dalla cache: mediana 72 (57-73); lontano dalle mesh: mediana 72 (41-73)
- Frame scartati (Stale) a regime: 89
- Tempo dell'app per frame (App): mediana 7.4 (1.8-9.0) ms
- Uso CPU / GPU: mediana 0.22 (0.15-0.36) / mediana 0.62 (0.22-0.72)
- Temperatura massima: 24 °C
