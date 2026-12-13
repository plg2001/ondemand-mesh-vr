# Sessione Quest: 20261213_153943_wifi

- Etichetta: **Primo test con la svolta interessante**
- Collegamento: **Wi-Fi** (server http://192.168.1.16:8000)
- Durata: 1.0 min (dalle 15:40:31, orologio del PC)
- Orologio del visore - orologio del PC: +12.42 s (misurato con adb)
- Visore: Quest 2
- Richieste all'Edge: 12; mesh dalla cache: 13

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 45 | mediana 68 (41-169) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 692 | mediana 11966 (3525-19022) |
| Totale, ms | 739 | mediana 12016 (3593-19073) |
| Primo pezzo della mesh, ms | 111 | mediana 129 (55-221) |

Provenienza delle richieste secondo il server: 12 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 6 nello stesso passaggio del decoder, in media 3.6 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| box_01 | meshinpainting | 12 | 0.7 | 0.35 | 0.34 | 0.37 | 0.00048 | 3 | 0.0 |
| cylinder_01 | meshinpainting | 92 | 5.2 | 0.04 | 0.04 | 0.03 | 0.02571 | 3 | 0.0 |
| table_01 | meshinpainting | 70 | 6.8 | 0.39 | 0.42 | 0.37 | 0.00846 | 3 | 0.0 |
| microwave_01 | meshinpainting | 110 | 8.4 | 0.24 | 0.27 | 0.22 | 0.00188 | 3 | 0.0 |
| chair_01 | meshinpainting | 184 | 14.1 | 0.32 | 0.32 | 0.32 | 0.00280 | 3 | 0.0 |
| roundtable_01 | meshinpainting | 76 | 3.5 | 0.01 | 0.01 | 0.02 | 0.01807 | 1 | 0.0 |
| lamp_01 | meshinpainting | 44 | 4.2 | 0.39 | 0.67 | 0.27 | 0.00055 | 6 | 0.0 |
| bench_01 | meshinpainting | 113 | 12.0 | 0.12 | 0.11 | 0.12 | 0.00637 | 6 | 0.0 |
| bookcase_01 | meshinpainting | 38 | 18.0 | 0.06 | 0.10 | 0.04 | 0.00583 | 6 | 0.0 |
| laptop_01 | meshinpainting | 20 | 19.0 | 0.03 | 0.05 | 0.02 | 0.04182 | 6 | 0.0 |
| monitor_01 | meshinpainting | 78 | 18.3 | 0.31 | 0.34 | 0.29 | 0.00191 | 6 | 0.0 |
| trashcan_01 | meshinpainting | 63 | 17.4 | 0.18 | 0.23 | 0.14 | 0.01341 | 6 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 124 (71-446) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): box_01 1.0 s, cylinder_01 5.4 s, table_01 6.8 s, microwave_01 8.5 s, chair_01 14.2 s, roundtable_01 3.6 s, lamp_01 4.4 s, bench_01 12.0 s, bookcase_01 18.2 s, laptop_01 19.1 s, monitor_01 18.3 s, trashcan_01 17.6 s
- Primo pezzo (in ordine): box_01 0.11 s, cylinder_01 0.13 s, table_01 0.11 s, microwave_01 0.09 s, chair_01 0.17 s, roundtable_01 0.07 s, lamp_01 0.21 s, bench_01 0.06 s, bookcase_01 0.21 s, laptop_01 0.18 s, monitor_01 0.22 s, trashcan_01 0.13 s
- Dalla cache: mediana 1.0 (0.8-2.7) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 57 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 74; frame scartati 62
- fps a regime: mediana 72 (52-73); secondi sotto il 90% dell'obiettivo: 2 (4%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 62 (52-72); dopo le altre dall'Edge: mediana 72 (71-72); dopo quelle dalla cache: mediana 72 (72-73); lontano dalle mesh: mediana 72 (61-72)
- Frame scartati (Stale) a regime: 44
- Tempo dell'app per frame (App): mediana 5.5 (1.1-7.1) ms
- Uso CPU / GPU: mediana 0.18 (0.12-0.26) / mediana 0.50 (0.25-0.58)
- Temperatura massima: 24 °C
