# Sessione Quest: 20261215_104116_wifi

- Etichetta: **Test Finale prima dell incontro**
- Collegamento: **Wi-Fi** (server http://192.168.1.16:8000)
- Durata: 0.7 min (dalle 10:41:57, orologio del PC)
- Orologio del visore - orologio del PC: +13.05 s (misurato con adb)
- Visore: Quest 2
- Mesh dall'Edge: 12; finite o fatte dal visore, senza Edge: 0; dalla cache: 10

## Riserva sul visore

- Decoder sul visore: meshinpainting, Sentis CPU, fp32, al più 4 ms per fotogramma; l'encoder resta sull'Edge
- Caricato in 2,0 s (654 MB) mentre l'app disegna; primo giro a vuoto 1,9 s
- Non è servita: l'Edge ha generato tutte le mesh.

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 98 | mediana 58 (48-146) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 5579 | mediana 10454 (687-16255) |
| Totale, ms | 5678 | mediana 10514 (738-16306) |
| Primo pezzo della mesh, ms | 312 | mediana 112 (81-314) |

Provenienza delle richieste secondo il server: 12 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 5 nello stesso passaggio del decoder, in media 4.6 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| cylinder_01 | meshinpainting | 92 | 5.6 | 0.04 | 0.04 | 0.03 | 0.02571 | 5 | 0.2 |
| table_01 | meshinpainting | 70 | 5.6 | 0.39 | 0.42 | 0.37 | 0.00846 | 5 | 0.2 |
| box_01 | meshinpainting | 12 | 0.7 | 0.35 | 0.34 | 0.37 | 0.00048 | 5 | 0.0 |
| microwave_01 | meshinpainting | 110 | 7.6 | 0.24 | 0.27 | 0.22 | 0.00188 | 5 | 0.2 |
| roundtable_01 | meshinpainting | 76 | 5.9 | 0.01 | 0.01 | 0.02 | 0.01807 | 5 | 0.0 |
| chair_01 | meshinpainting | 184 | 14.5 | 0.32 | 0.32 | 0.32 | 0.00280 | 5 | 0.0 |
| lamp_01 | meshinpainting | 44 | 4.0 | 0.39 | 0.67 | 0.27 | 0.00055 | 5 | 0.0 |
| trashcan_01 | meshinpainting | 63 | 14.7 | 0.18 | 0.23 | 0.14 | 0.01341 | 5 | 0.0 |
| bench_01 | meshinpainting | 113 | 10.5 | 0.12 | 0.11 | 0.12 | 0.00637 | 5 | 0.0 |
| laptop_01 | meshinpainting | 20 | 16.3 | 0.03 | 0.05 | 0.02 | 0.04182 | 5 | 0.0 |
| bookcase_01 | meshinpainting | 38 | 13.6 | 0.06 | 0.10 | 0.04 | 0.00583 | 5 | 0.0 |
| monitor_01 | meshinpainting | 78 | 13.4 | 0.31 | 0.34 | 0.29 | 0.00191 | 5 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 123 (57-410) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): cylinder_01 5.7 s, table_01 5.7 s, box_01 3.7 s, microwave_01 7.7 s, roundtable_01 7.2 s, chair_01 14.6 s, lamp_01 7.2 s, trashcan_01 14.7 s, bench_01 11.2 s, laptop_01 16.3 s, bookcase_01 13.6 s, monitor_01 14.3 s
- Primo pezzo (in ordine): cylinder_01 0.32 s, table_01 0.32 s, box_01 3.08 s, microwave_01 0.32 s, roundtable_01 1.44 s, chair_01 0.27 s, lamp_01 3.25 s, trashcan_01 0.12 s, bench_01 0.77 s, laptop_01 0.11 s, bookcase_01 0.10 s, monitor_01 1.00 s
- Dalla cache: mediana 0.8 (0.8-1.1) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 39 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 31
- fps a regime: mediana 72 (36-73); secondi sotto il 90% dell'obiettivo: 3 (8%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 72 (72-72); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (36-73)
- Frame scartati (Stale) a regime: 82
- Tempo dell'app per frame (App): mediana 6.2 (1.1-10.0) ms
- Uso CPU / GPU: mediana 0.17 (0.10-0.90) / mediana 0.53 (0.24-0.61)
- Temperatura massima: 27 °C
