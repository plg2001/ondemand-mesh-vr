# Sessione Quest: 20261218_163232_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.29:8000)
- Durata: 0.3 min (dalle 16:32:48, orologio del PC)
- Orologio del visore - orologio del PC: +16.18 s (misurato con adb)
- Server su un altro PC: MeshInPainting su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +15.75 s
- Visore: Quest 2
- Mesh dall'Edge: 12; finite o fatte dal visore, senza Edge: 0; dalla cache: 9

## Riserva sul visore

- Decoder sul visore: meshinpainting, Sentis CPU, fp32, al più 4 ms per fotogramma; l'encoder resta sull'Edge
- Non è servita: l'Edge ha generato tutte le mesh.

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 85 | mediana 68 (44-89) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 672 | mediana 2001 (181-3498) |
| Totale, ms | 759 | mediana 2088 (238-3581) |
| Primo pezzo della mesh, ms | 88 | mediana 98 (41-101) |

Provenienza delle richieste secondo il server: 12 da 127.0.0.1 (tunnel SSH da questo PC).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 7 nello stesso passaggio del decoder, in media 5.2 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| lamp_01 | meshinpainting | 44 | 0.7 | 0.39 | 0.67 | 0.27 | 0.00055 | 7 | 0.0 |
| table_01 | meshinpainting | 70 | 1.2 | 0.39 | 0.42 | 0.37 | 0.00846 | 7 | 0.0 |
| bench_01 | meshinpainting | 113 | 2.0 | 0.12 | 0.11 | 0.12 | 0.00637 | 7 | 0.0 |
| bookcase_01 | meshinpainting | 38 | 3.1 | 0.06 | 0.10 | 0.04 | 0.00583 | 7 | 0.0 |
| trashcan_01 | meshinpainting | 63 | 3.1 | 0.18 | 0.23 | 0.14 | 0.01341 | 7 | 0.0 |
| monitor_01 | meshinpainting | 78 | 3.2 | 0.31 | 0.34 | 0.29 | 0.00191 | 7 | 0.0 |
| box_01 | meshinpainting | 12 | 0.2 | 0.35 | 0.34 | 0.37 | 0.00048 | 3 | 0.0 |
| laptop_01 | meshinpainting | 20 | 3.5 | 0.03 | 0.05 | 0.02 | 0.04182 | 7 | 0.0 |
| roundtable_01 | meshinpainting | 76 | 1.0 | 0.01 | 0.01 | 0.02 | 0.01807 | 3 | 0.0 |
| cylinder_01 | meshinpainting | 92 | 1.1 | 0.04 | 0.04 | 0.03 | 0.02571 | 2 | 0.0 |
| microwave_01 | meshinpainting | 110 | 1.5 | 0.24 | 0.27 | 0.22 | 0.00188 | 2 | 0.0 |
| chair_01 | meshinpainting | 184 | 3.0 | 0.32 | 0.32 | 0.32 | 0.00280 | 2 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 66 (44-228) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): lamp_01 0.8 s, table_01 1.2 s, bench_01 2.1 s, bookcase_01 3.2 s, trashcan_01 3.2 s, monitor_01 3.3 s, box_01 0.2 s, laptop_01 3.6 s, roundtable_01 1.1 s, cylinder_01 1.1 s, microwave_01 1.5 s, chair_01 3.0 s
- Primo pezzo (in ordine): lamp_01 0.09 s, table_01 0.10 s, bench_01 0.10 s, bookcase_01 0.10 s, trashcan_01 0.10 s, monitor_01 0.10 s, box_01 0.09 s, laptop_01 0.10 s, roundtable_01 0.06 s, cylinder_01 0.04 s, microwave_01 0.04 s, chair_01 0.06 s
- Dalla cache: mediana 1.0 (0.8-2.5) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 21 s, di cui 0 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- fps a regime: mediana 72 (70-73); secondi sotto il 90% dell'obiettivo: 0 (0%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 71 (70-72); dopo le altre dall'Edge: mediana 72 (71-73); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (72-73)
- Frame scartati (Stale) a regime: 8
- Tempo dell'app per frame (App): mediana 6.8 (2.0-8.3) ms
- Uso CPU / GPU: mediana 0.16 (0.11-0.20) / mediana 0.56 (0.24-0.68)
- Temperatura massima: 27 °C
