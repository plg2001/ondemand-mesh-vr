# Sessione Quest: 20261215_102607_wifi

- Etichetta: **Test Finale prima dell incontro**
- Collegamento: **Wi-Fi** (server http://192.168.1.16:8000)
- Durata: 0.7 min (dalle 10:26:45, orologio del PC)
- Orologio del visore - orologio del PC: +13.03 s (misurato con adb)
- Visore: Quest 2
- Mesh dall'Edge: 12; finite o fatte dal visore, senza Edge: 0; dalla cache: 16

## Riserva sul visore

- Decoder sul visore: meshinpainting, Sentis CPU, fp32, al più 4 ms per fotogramma; l'encoder resta sull'Edge
- Caricato in 2,0 s (654 MB) mentre l'app disegna; primo giro a vuoto 1,9 s
- Non è servita: l'Edge ha generato tutte le mesh.

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 100 | mediana 95 (46-247) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 3873 | mediana 11549 (885-18906) |
| Totale, ms | 3975 | mediana 11796 (932-19023) |
| Primo pezzo della mesh, ms | 181 | mediana 179 (97-196) |

Provenienza delle richieste secondo il server: 12 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 7 nello stesso passaggio del decoder, in media 6.2 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| lamp_01 | meshinpainting | 44 | 3.9 | 0.39 | 0.67 | 0.27 | 0.00055 | 7 | 0.0 |
| table_01 | meshinpainting | 70 | 6.4 | 0.39 | 0.42 | 0.37 | 0.00846 | 7 | 0.0 |
| box_01 | meshinpainting | 12 | 0.9 | 0.35 | 0.34 | 0.37 | 0.00048 | 7 | 0.1 |
| bench_01 | meshinpainting | 113 | 11.5 | 0.12 | 0.11 | 0.12 | 0.00637 | 7 | 0.0 |
| roundtable_01 | meshinpainting | 76 | 7.2 | 0.01 | 0.01 | 0.02 | 0.01807 | 7 | 0.0 |
| trashcan_01 | meshinpainting | 63 | 17.3 | 0.18 | 0.23 | 0.14 | 0.01341 | 7 | 0.0 |
| bookcase_01 | meshinpainting | 38 | 17.5 | 0.06 | 0.10 | 0.04 | 0.00583 | 7 | 0.0 |
| monitor_01 | meshinpainting | 78 | 17.9 | 0.31 | 0.34 | 0.29 | 0.00191 | 7 | 0.0 |
| laptop_01 | meshinpainting | 20 | 18.9 | 0.03 | 0.05 | 0.02 | 0.04182 | 7 | 0.0 |
| microwave_01 | meshinpainting | 110 | 9.1 | 0.24 | 0.27 | 0.22 | 0.00188 | 7 | 0.0 |
| cylinder_01 | meshinpainting | 92 | 6.3 | 0.04 | 0.04 | 0.03 | 0.02571 | 7 | 0.1 |
| chair_01 | meshinpainting | 184 | 13.2 | 0.32 | 0.32 | 0.32 | 0.00280 | 7 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 118 (56-411) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): lamp_01 4.0 s, table_01 6.5 s, box_01 0.9 s, bench_01 11.8 s, roundtable_01 7.2 s, trashcan_01 17.4 s, bookcase_01 17.6 s, monitor_01 18.0 s, laptop_01 19.0 s, microwave_01 9.1 s, cylinder_01 6.3 s, chair_01 13.3 s
- Primo pezzo (in ordine): lamp_01 0.18 s, table_01 0.18 s, box_01 0.17 s, bench_01 0.18 s, roundtable_01 0.10 s, trashcan_01 0.19 s, bookcase_01 0.18 s, monitor_01 0.10 s, laptop_01 0.19 s, microwave_01 0.17 s, cylinder_01 0.15 s, chair_01 0.20 s
- Dalla cache: mediana 0.8 (0.8-2.1) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 37 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 1; frame scartati 62
- fps a regime: mediana 72 (37-74); secondi sotto il 90% dell'obiettivo: 3 (9%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 72 (71-72); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-73); lontano dalle mesh: mediana 72 (37-74)
- Frame scartati (Stale) a regime: 78
- Tempo dell'app per frame (App): mediana 6.4 (1.2-10.8) ms
- Uso CPU / GPU: mediana 0.16 (0.12-0.85) / mediana 0.56 (0.26-0.66)
- Temperatura massima: 26 °C
