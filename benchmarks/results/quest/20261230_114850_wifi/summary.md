# Sessione Quest: 20261230_114850_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.10:8000)
- Durata: 2.7 min (dalle 11:49:35, orologio del PC)
- Orologio del visore - orologio del PC: +28.75 s (misurato con adb)
- Server su un altro PC: MeshInPainting su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +28.30 s
- Visore: Quest 2
- App: 2 thread di lavoro, core 4-6
- Altri visori sullo stesso Edge: **59 simulati**
- Richieste all'Edge: 12; mesh dalla cache: 11

## Il visore vero tra quelli simulati

Il visore vero ha aspettato per 10,5 s, dal primo oggetto visto all'ultima mesh. Visori simulati (`benchmarks.headsets`) che intanto chiedevano oggetti: **9 su 59**. Ripetono le sessioni registrate, una stanza nuova ogni 120 s in media, finché la sessione finisce; chi ha già visto tutta la sua stanza non chiede niente. Si contano gli oggetti visti in quei secondi, e i tempi partono dall'ingresso nella vista.

| Visore | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|
| vero | 12 | 0,07 | 0,13 | 2,3 | 4,3 | 100% | 100% | 100% | 100% |
| simulati | 47 | 0,06 | 0,10 | 2,7 | 4,4 | 100% | 100% | 100% | 100% |

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 42 | mediana 57 (42-386) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 1434 | mediana 2551 (155-4278) |
| Totale, ms | 1478 | mediana 2603 (542-4333) |
| Primo pezzo della mesh, ms | 78 | mediana 69 (55-126) |

Provenienza delle richieste secondo il server: 12 da 127.0.0.1 (tunnel SSH da questo PC).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 24 nello stesso passaggio del decoder, in media 14.1 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| box_01 | meshinpainting | 12 | 0.2 | – | – | – | – | 13 | 0.0 |
| cylinder_01 | meshinpainting | 92 | 1.4 | – | – | – | – | 15 | 0.0 |
| roundtable_01 | meshinpainting | 76 | 1.4 | – | – | – | – | 15 | 0.0 |
| chair_01 | meshinpainting | 184 | 3.7 | – | – | – | – | 15 | 0.0 |
| bench_01 | meshinpainting | 113 | 2.6 | – | – | – | – | 15 | 0.0 |
| laptop_01 | meshinpainting | 20 | 4.0 | – | – | – | – | 16 | 0.0 |
| table_01 | meshinpainting | 70 | 1.6 | – | – | – | – | 22 | 0.0 |
| microwave_01 | meshinpainting | 110 | 2.3 | – | – | – | – | 24 | 0.0 |
| lamp_01 | meshinpainting | 44 | 1.2 | – | – | – | – | 24 | 0.0 |
| trashcan_01 | meshinpainting | 63 | 4.2 | – | – | – | – | 24 | 0.0 |
| bookcase_01 | meshinpainting | 38 | 4.2 | – | – | – | – | 24 | 0.0 |
| monitor_01 | meshinpainting | 78 | 4.3 | – | – | – | – | 24 | 0.0 |

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): cylinder_01 1.7 s, box_01 0.5 s, roundtable_01 1.5 s, chair_01 3.7 s, bench_01 2.6 s, laptop_01 4.0 s, table_01 1.7 s, microwave_01 2.3 s, lamp_01 1.3 s, trashcan_01 4.2 s, bookcase_01 4.3 s, monitor_01 4.3 s
- Primo pezzo (in ordine): cylinder_01 0.08 s, box_01 0.13 s, roundtable_01 0.07 s, chair_01 0.09 s, bench_01 0.07 s, laptop_01 0.06 s, table_01 0.06 s, microwave_01 0.06 s, lamp_01 0.07 s, trashcan_01 0.06 s, bookcase_01 0.07 s, monitor_01 0.07 s
- Dalla cache: mediana 0.8 (0.7-2.3) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 156 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 67
- fps a regime: mediana 72 (51-73); secondi sotto il 90% dell'obiettivo: 2 (1%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 62 (51-72); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (59-73)
- Frame scartati (Stale) a regime: 51
- Tempo dell'app per frame (App): mediana 8.3 (0.6-8.5) ms
- Uso CPU / GPU: mediana 0.19 (0.14-0.30) / mediana 0.69 (0.20-0.70)
- Temperatura massima: 24 °C
