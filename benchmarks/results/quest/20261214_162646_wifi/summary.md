# Sessione Quest: 20261214_162646_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.16:8000)
- Durata: 0.8 min (dalle 16:27:43, orologio del PC)
- Orologio del visore - orologio del PC: +12.84 s (misurato con adb)
- Visore: Quest 2
- Mesh dall'Edge: 12; finite o fatte dal visore, senza Edge: 0; dalla cache: 4

## Riserva sul visore

- Decoder sul visore: meshinpainting, Sentis CPU, fp32, al più 4 ms per fotogramma; l'encoder resta sull'Edge
- Caricato in 3,3 s (654 MB) mentre l'app disegna; primo giro a vuoto 2,0 s
- Non è servita: l'Edge ha generato tutte le mesh.

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 138 | mediana 57 (40-169) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 5366 | mediana 11342 (785-16095) |
| Totale, ms | 5506 | mediana 11406 (837-16265) |
| Primo pezzo della mesh, ms | 199 | mediana 124 (97-264) |

Provenienza delle richieste secondo il server: 12 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 7 nello stesso passaggio del decoder, in media 4.3 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| cylinder_01 | meshinpainting | 92 | 5.4 | 0.04 | 0.04 | 0.03 | 0.02571 | 4 | 0.0 |
| microwave_01 | meshinpainting | 110 | 7.1 | 0.24 | 0.27 | 0.22 | 0.00188 | 4 | 0.0 |
| table_01 | meshinpainting | 70 | 5.7 | 0.39 | 0.42 | 0.37 | 0.00846 | 4 | 0.0 |
| box_01 | meshinpainting | 12 | 0.8 | 0.35 | 0.34 | 0.37 | 0.00048 | 5 | 0.0 |
| lamp_01 | meshinpainting | 44 | 4.9 | 0.39 | 0.67 | 0.27 | 0.00055 | 7 | 0.0 |
| chair_01 | meshinpainting | 184 | 15.0 | 0.32 | 0.32 | 0.32 | 0.00280 | 7 | 0.0 |
| roundtable_01 | meshinpainting | 76 | 7.0 | 0.01 | 0.01 | 0.02 | 0.01812 | 7 | 0.0 |
| bench_01 | meshinpainting | 113 | 11.3 | 0.12 | 0.11 | 0.12 | 0.00637 | 7 | 0.0 |
| trashcan_01 | meshinpainting | 63 | 15.9 | 0.18 | 0.23 | 0.14 | 0.01341 | 7 | 0.0 |
| bookcase_01 | meshinpainting | 38 | 15.9 | 0.06 | 0.10 | 0.04 | 0.00583 | 7 | 0.0 |
| monitor_01 | meshinpainting | 78 | 16.1 | 0.31 | 0.34 | 0.29 | 0.00191 | 7 | 0.0 |
| laptop_01 | meshinpainting | 20 | 12.1 | 0.03 | 0.05 | 0.02 | 0.04182 | 4 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 123 (61-396) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): cylinder_01 5.5 s, microwave_01 7.3 s, table_01 5.8 s, box_01 0.8 s, lamp_01 5.0 s, chair_01 15.2 s, roundtable_01 7.0 s, bench_01 11.4 s, trashcan_01 15.9 s, bookcase_01 16.0 s, monitor_01 16.3 s, laptop_01 12.2 s
- Primo pezzo (in ordine): cylinder_01 0.21 s, microwave_01 0.21 s, table_01 0.11 s, box_01 0.12 s, lamp_01 0.10 s, chair_01 0.16 s, roundtable_01 0.10 s, bench_01 0.12 s, trashcan_01 0.11 s, bookcase_01 0.14 s, monitor_01 0.26 s, laptop_01 0.10 s
- Dalla cache: mediana 0.9 (0.8-1.1) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 41 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 33
- fps a regime: mediana 72 (34-74); secondi sotto il 90% dell'obiettivo: 3 (8%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 69 (67-71); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (34-74)
- Frame scartati (Stale) a regime: 86
- Tempo dell'app per frame (App): mediana 6.0 (1.1-9.8) ms
- Uso CPU / GPU: mediana 0.16 (0.09-0.84) / mediana 0.53 (0.23-0.56)
- Temperatura massima: 33 °C
