# Sessione Quest: 20261228_172249_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.10:8000)
- Durata: 1.0 min (dalle 17:23:51, orologio del PC)
- Orologio del visore - orologio del PC: +26.45 s (misurato con adb)
- Visore: Quest 2
- App: 2 thread di lavoro, core 4-6
- Altri visori sullo stesso Edge: **2 simulati**
- Richieste all'Edge: 12; mesh dalla cache: 11

## Il visore vero tra quelli simulati

Il visore vero ha aspettato per 35,6 s, dal primo oggetto visto all'ultima mesh. Visori simulati (`benchmarks.headsets`) che intanto chiedevano oggetti: **1 su 2**. Ripetono le sessioni registrate, una stanza nuova ogni 120 s in media, finché la sessione finisce; chi ha già visto tutta la sua stanza non chiede niente. Si contano gli oggetti visti in quei secondi, e i tempi partono dall'ingresso nella vista.

| Visore | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|
| vero | 12 | 0,12 | 0,14 | 14,5 | 30,8 | 100% | 33% | 67% | 75% |
| simulati | 6 | 0,14 | 0,17 | 20,9 | 28,9 | 100% | 17% | 33% | 100% |

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 52 | mediana 55 (50-104) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 727 | mediana 15401 (6520-30712) |
| Totale, ms | 781 | mediana 15456 (6576-30770) |
| Primo pezzo della mesh, ms | 126 | mediana 125 (57-140) |

Provenienza delle richieste secondo il server: 12 da 192.168.1.11 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 8 nello stesso passaggio del decoder, in media 7.2 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Gli oggetti erano più dei posti: 8 su 12 hanno lasciato il posto ad altri e ripreso dopo (`mesh_wrappers/turns.py`), 7.7 s in mediana e 12.7 al massimo, compresi in «Attesa».

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| box_01 | meshinpainting | 12 | 0.7 | 0.35 | 0.34 | 0.37 | 0.00048 | 7 | 0.0 |
| cylinder_01 | meshinpainting | 92 | 6.5 | 0.04 | 0.04 | 0.03 | 0.02571 | 8 | 0.0 |
| roundtable_01 | meshinpainting | 76 | 7.0 | 0.01 | 0.01 | 0.02 | 0.01807 | 8 | 0.1 |
| microwave_01 | meshinpainting | 110 | 9.2 | 0.24 | 0.27 | 0.22 | 0.00188 | 8 | 0.0 |
| bench_01 | meshinpainting | 113 | 15.4 | 0.12 | 0.11 | 0.12 | 0.00637 | 8 | 2.2 |
| table_01 | meshinpainting | 70 | 13.9 | 0.39 | 0.42 | 0.37 | 0.00846 | 8 | 5.8 |
| chair_01 | meshinpainting | 184 | 18.3 | 0.32 | 0.32 | 0.32 | 0.00280 | 8 | 0.0 |
| lamp_01 | meshinpainting | 44 | 14.4 | 0.39 | 0.67 | 0.27 | 0.00055 | 8 | 9.3 |
| laptop_01 | meshinpainting | 20 | 27.5 | 0.03 | 0.05 | 0.02 | 0.04182 | 8 | 6.0 |
| trashcan_01 | meshinpainting | 63 | 30.3 | 0.18 | 0.23 | 0.14 | 0.01341 | 8 | 11.9 |
| bookcase_01 | meshinpainting | 38 | 30.4 | 0.06 | 0.10 | 0.04 | 0.00583 | 8 | 12.2 |
| monitor_01 | meshinpainting | 78 | 30.7 | 0.31 | 0.34 | 0.29 | 0.00191 | 8 | 12.8 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 120 (57-396) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): box_01 1.0 s, cylinder_01 6.6 s, roundtable_01 7.1 s, microwave_01 9.3 s, bench_01 15.5 s, table_01 13.9 s, chair_01 18.4 s, lamp_01 14.5 s, laptop_01 27.6 s, trashcan_01 30.3 s, bookcase_01 30.5 s, monitor_01 30.8 s
- Primo pezzo (in ordine): box_01 0.13 s, cylinder_01 0.12 s, roundtable_01 0.11 s, microwave_01 0.12 s, bench_01 0.13 s, table_01 0.14 s, chair_01 0.06 s, lamp_01 0.13 s, laptop_01 0.10 s, trashcan_01 0.12 s, bookcase_01 0.14 s, monitor_01 0.14 s
- Dalla cache: mediana 0.9 (0.7-1.1) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 56 s, di cui 3 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 75, 72; frame scartati 74
- fps a regime: mediana 72 (57-72); secondi sotto il 90% dell'obiettivo: 2 (4%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 66 (61-72); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (57-72)
- Frame scartati (Stale) a regime: 52
- Tempo dell'app per frame (App): mediana 7.0 (1.1-16.7) ms
- Uso CPU / GPU: mediana 0.17 (0.10-0.27) / mediana 0.61 (0.18-0.66)
- Temperatura massima: 24 °C
