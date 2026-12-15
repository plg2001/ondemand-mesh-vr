# Sessione Quest: 20261215_104311_wifi

- Etichetta: **Test Finale prima dell incontro**
- Collegamento: **Wi-Fi** (server http://192.168.1.16:8000)
- Durata: 0.8 min (dalle 10:43:49, orologio del PC)
- Orologio del visore - orologio del PC: +13.06 s (misurato con adb)
- Visore: Quest 2
- Mesh dall'Edge: 11; finite o fatte dal visore, senza Edge: 0; dalla cache: 11

## Riserva sul visore

- Decoder sul visore: meshinpainting, Sentis CPU, fp32, al più 4 ms per fotogramma; l'encoder resta sull'Edge
- Caricato in 2,1 s (654 MB) mentre l'app disegna; primo giro a vuoto 1,9 s
- Non è servita: l'Edge ha generato tutte le mesh.

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 218 | mediana 58 (49-222) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 5216 | mediana 8783 (650-15627) |
| Totale, ms | 5434 | mediana 8921 (711-15680) |
| Primo pezzo della mesh, ms | 274 | mediana 97 (83-274) |

Provenienza delle richieste secondo il server: 11 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 5 nello stesso passaggio del decoder, in media 3.5 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| cylinder_01 | meshinpainting | 92 | 5.2 | 0.04 | 0.04 | 0.03 | 0.02571 | 4 | 0.0 |
| table_01 | meshinpainting | 70 | 5.4 | 0.39 | 0.42 | 0.37 | 0.00846 | 4 | 0.0 |
| microwave_01 | meshinpainting | 110 | 6.9 | 0.24 | 0.27 | 0.22 | 0.00188 | 4 | 0.0 |
| box_01 | meshinpainting | 12 | 0.7 | 0.35 | 0.34 | 0.37 | 0.00048 | 3 | 0.0 |
| chair_01 | meshinpainting | 184 | 13.1 | 0.32 | 0.32 | 0.32 | 0.00280 | 4 | 0.0 |
| roundtable_01 | meshinpainting | 76 | 5.6 | 0.01 | 0.01 | 0.02 | 0.01807 | 3 | 0.0 |
| lamp_01 | meshinpainting | 44 | 4.9 | 0.39 | 0.67 | 0.27 | 0.00055 | 5 | 0.0 |
| bench_01 | meshinpainting | 113 | 10.7 | 0.12 | 0.11 | 0.12 | 0.00637 | 5 | 0.0 |
| trashcan_01 | meshinpainting | 63 | 15.5 | 0.18 | 0.23 | 0.14 | 0.01341 | 5 | 0.0 |
| bookcase_01 | meshinpainting | 38 | 15.5 | 0.06 | 0.10 | 0.04 | 0.00583 | 5 | 0.0 |
| monitor_01 | meshinpainting | 78 | 15.6 | 0.31 | 0.34 | 0.29 | 0.00191 | 5 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 114 (60-327) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): cylinder_01 5.4 s, table_01 5.5 s, microwave_01 7.1 s, box_01 0.7 s, chair_01 13.3 s, roundtable_01 5.7 s, lamp_01 4.9 s, bench_01 10.7 s, trashcan_01 15.5 s, bookcase_01 15.6 s, monitor_01 15.7 s
- Primo pezzo (in ordine): cylinder_01 0.28 s, table_01 0.10 s, microwave_01 0.28 s, box_01 0.08 s, chair_01 0.23 s, roundtable_01 0.10 s, lamp_01 0.14 s, bench_01 0.08 s, trashcan_01 0.08 s, bookcase_01 0.08 s, monitor_01 0.10 s
- Dalla cache: mediana 0.8 (0.8-2.4) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 42 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 65
- fps a regime: mediana 72 (36-73); secondi sotto il 90% dell'obiettivo: 3 (7%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 72 (72-72); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-73); lontano dalle mesh: mediana 72 (36-73)
- Frame scartati (Stale) a regime: 81
- Tempo dell'app per frame (App): mediana 6.0 (1.5-7.6) ms
- Uso CPU / GPU: mediana 0.17 (0.11-0.85) / mediana 0.54 (0.41-0.62)
- Temperatura massima: 28 °C
