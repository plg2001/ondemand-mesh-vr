# Sessione Quest: 20261218_161031_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.29:8000)
- Durata: 0.6 min (dalle 16:11:27, orologio del PC)
- Orologio del visore - orologio del PC: +16.15 s (misurato con adb)
- Visore: Quest 2
- Mesh dall'Edge: 12; finite o fatte dal visore, senza Edge: 0; dalla cache: 9

## Riserva sul visore

- Decoder sul visore: meshinpainting, Sentis CPU, fp32, al più 4 ms per fotogramma; l'encoder resta sull'Edge
- Non è servita: l'Edge ha generato tutte le mesh.

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 58 | mediana 56 (46-111) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 707 | mediana 14368 (5325-20362) |
| Totale, ms | 767 | mediana 14426 (5404-20413) |
| Primo pezzo della mesh, ms | 111 | mediana 140 (124-166) |

Provenienza delle richieste secondo il server: 12 da 192.168.1.31 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 8 nello stesso passaggio del decoder, in media 5.7 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| box_01 | meshinpainting | 12 | 0.7 | 0.35 | 0.34 | 0.37 | 0.00048 | 4 | 0.0 |
| cylinder_01 | meshinpainting | 92 | 5.3 | 0.04 | 0.04 | 0.03 | 0.02571 | 6 | 0.0 |
| roundtable_01 | meshinpainting | 76 | 7.0 | 0.01 | 0.01 | 0.02 | 0.01807 | 8 | 0.0 |
| table_01 | meshinpainting | 70 | 8.5 | 0.39 | 0.42 | 0.37 | 0.00846 | 8 | 0.0 |
| lamp_01 | meshinpainting | 44 | 5.3 | 0.39 | 0.67 | 0.27 | 0.00055 | 8 | 0.0 |
| microwave_01 | meshinpainting | 110 | 11.1 | 0.24 | 0.27 | 0.22 | 0.00188 | 8 | 0.0 |
| chair_01 | meshinpainting | 184 | 17.8 | 0.32 | 0.32 | 0.32 | 0.00280 | 8 | 0.0 |
| bench_01 | meshinpainting | 113 | 14.4 | 0.12 | 0.11 | 0.12 | 0.00637 | 8 | 0.1 |
| trashcan_01 | meshinpainting | 63 | 20.1 | 0.18 | 0.23 | 0.14 | 0.01341 | 8 | 0.0 |
| bookcase_01 | meshinpainting | 38 | 20.2 | 0.06 | 0.10 | 0.04 | 0.00583 | 8 | 0.0 |
| laptop_01 | meshinpainting | 20 | 20.4 | 0.03 | 0.05 | 0.02 | 0.04182 | 8 | 0.0 |
| monitor_01 | meshinpainting | 78 | 17.2 | 0.31 | 0.34 | 0.29 | 0.00191 | 8 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 128 (73-439) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): box_01 0.8 s, cylinder_01 5.5 s, roundtable_01 7.1 s, table_01 8.5 s, lamp_01 6.5 s, microwave_01 11.2 s, chair_01 17.9 s, bench_01 14.4 s, trashcan_01 20.1 s, bookcase_01 20.3 s, laptop_01 20.4 s, monitor_01 21.6 s
- Primo pezzo (in ordine): box_01 0.11 s, cylinder_01 0.14 s, roundtable_01 0.15 s, table_01 0.13 s, lamp_01 1.27 s, microwave_01 0.15 s, chair_01 0.17 s, bench_01 0.17 s, trashcan_01 0.14 s, bookcase_01 0.14 s, laptop_01 0.14 s, monitor_01 4.46 s
- Dalla cache: mediana 0.9 (0.9-1.3) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 37 s, di cui 0 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- fps a regime: mediana 72 (59-73); secondi sotto il 90% dell'obiettivo: 2 (5%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 72 (71-72); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (59-73)
- Frame scartati (Stale) a regime: 35
- Tempo dell'app per frame (App): mediana 6.1 (1.7-6.8) ms
- Uso CPU / GPU: mediana 0.20 (0.15-0.27) / mediana 0.53 (0.22-0.57)
- Temperatura massima: 23 °C
