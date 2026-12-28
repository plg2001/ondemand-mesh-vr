# Sessione Quest: 20261228_172525_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.10:8000)
- Durata: 3.0 min (dalle 17:26:23, orologio del PC)
- Orologio del visore - orologio del PC: +26.45 s (misurato con adb)
- Visore: Quest 2
- App: 2 thread di lavoro, core 4-6
- Altri visori sullo stesso Edge: **2 simulati**
- Oggetti a turno: no (`--no-turns`)
- Richieste all'Edge: 12; mesh dalla cache: 12

## Il visore vero tra quelli simulati

Il visore vero ha aspettato per 38,4 s, dal primo oggetto visto all'ultima mesh. Visori simulati (`benchmarks.headsets`) che intanto chiedevano oggetti: **1 su 2**. Ripetono le sessioni registrate, una stanza nuova ogni 120 s in media, finché la sessione finisce; chi ha già visto tutta la sua stanza non chiede niente. Si contano gli oggetti visti in quei secondi, e i tempi partono dall'ingresso nella vista.

| Visore | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|
| vero | 12 | 0,12 | 12,8 | 14,5 | 27,8 | 50% | 42% | 58% | 100% |
| simulati | 6 | 0,18 | 3,6 | 20,7 | 22,8 | 50% | 17% | 33% | 100% |

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 50 | mediana 58 (49-131) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 701 | mediana 17723 (6325-27738) |
| Totale, ms | 753 | mediana 17803 (6382-27792) |
| Primo pezzo della mesh, ms | 97 | mediana 2995 (83-12839) |

Provenienza delle richieste secondo il server: 12 da 192.168.1.11 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 8 nello stesso passaggio del decoder, in media 6.3 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| box_01 | meshinpainting | 12 | 0.7 | 0.35 | 0.34 | 0.37 | 0.00048 | 7 | 0.0 |
| cylinder_01 | meshinpainting | 92 | 6.3 | 0.04 | 0.04 | 0.03 | 0.02571 | 8 | 0.0 |
| table_01 | meshinpainting | 70 | 6.4 | 0.39 | 0.42 | 0.37 | 0.00846 | 8 | 0.0 |
| microwave_01 | meshinpainting | 110 | 8.9 | 0.24 | 0.28 | 0.22 | 0.00189 | 8 | 0.0 |
| roundtable_01 | meshinpainting | 76 | 6.9 | 0.01 | 0.01 | 0.02 | 0.01807 | 8 | 0.0 |
| chair_01 | meshinpainting | 184 | 17.7 | 0.32 | 0.32 | 0.32 | 0.00280 | 8 | 0.0 |
| lamp_01 | meshinpainting | 44 | 14.5 | 0.39 | 0.67 | 0.27 | 0.00055 | 8 | 9.6 |
| trashcan_01 | meshinpainting | 63 | 22.3 | 0.18 | 0.23 | 0.14 | 0.01341 | 8 | 3.0 |
| bookcase_01 | meshinpainting | 38 | 22.4 | 0.06 | 0.10 | 0.04 | 0.00583 | 8 | 2.9 |
| monitor_01 | meshinpainting | 78 | 27.5 | 0.31 | 0.34 | 0.29 | 0.00191 | 8 | 9.2 |
| bench_01 | meshinpainting | 113 | 23.9 | 0.12 | 0.11 | 0.12 | 0.00637 | 8 | 12.7 |
| laptop_01 | meshinpainting | 20 | 27.7 | 0.03 | 0.05 | 0.02 | 0.04182 | 8 | 11.8 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 127 (57-393) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): box_01 1.0 s, cylinder_01 6.4 s, table_01 6.5 s, microwave_01 9.0 s, roundtable_01 6.9 s, chair_01 17.8 s, lamp_01 14.5 s, trashcan_01 22.4 s, bookcase_01 22.5 s, monitor_01 27.7 s, bench_01 23.9 s, laptop_01 27.8 s
- Primo pezzo (in ordine): box_01 0.10 s, cylinder_01 0.12 s, table_01 0.12 s, microwave_01 0.12 s, roundtable_01 0.08 s, chair_01 0.12 s, lamp_01 9.68 s, trashcan_01 3.11 s, bookcase_01 3.00 s, monitor_01 9.33 s, bench_01 12.84 s, laptop_01 11.91 s
- Dalla cache: mediana 0.9 (0.8-2.6) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 178 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 74; frame scartati 60
- fps a regime: mediana 72 (60-73); secondi sotto il 90% dell'obiettivo: 2 (1%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 64 (60-69); dopo le altre dall'Edge: mediana 72 (72-73); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (61-72)
- Frame scartati (Stale) a regime: 48
- Tempo dell'app per frame (App): mediana 7.1 (1.2-7.8) ms
- Uso CPU / GPU: mediana 0.19 (0.12-0.27) / mediana 0.60 (0.21-0.64)
- Temperatura massima: 26 °C
