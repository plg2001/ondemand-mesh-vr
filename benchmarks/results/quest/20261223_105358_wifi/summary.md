# Sessione Quest: 20261223_105358_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.36:8000)
- Durata: 0.8 min (dalle 10:54:23, orologio del PC)
- Orologio del visore - orologio del PC: +21.48 s (misurato con adb)
- Server su un altro PC: MeshAnything V2 su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +21.41 s
- Visore: Quest 2
- Richieste all'Edge: 12; mesh dalla cache: 14

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 140 | mediana 88 (66-142) |
| Caricamento del .glb, ms | 27 | mediana 28 (0-33) |
| Server, ms | 1545 | mediana 11832 (4273-37358) |
| Totale, ms | 1713 | mediana 12000 (4400-37495) |
| Primo pezzo della mesh, ms | 194 | mediana 236 (193-421) |

Provenienza delle richieste secondo il server: 12 da 127.0.0.1 (tunnel SSH da questo PC).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 8 nello stesso passaggio del decoder, in media 6.0 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| box_01 | meshanything | 44 | 1.5 | 0.59 | 0.68 | 0.52 | 0.00016 | 5 | 0.0 |
| table_01 | meshanything | 116 | 4.4 | 0.67 | 0.58 | 0.79 | 0.00022 | 6 | 0.1 |
| laptop_01 | meshanything | 36 | 6.1 | 0.58 | 0.54 | 0.62 | 0.00226 | 8 | 0.0 |
| trashcan_01 | meshanything | 178 | 11.8 | 0.83 | 0.75 | 0.93 | 0.00015 | 8 | 0.0 |
| bookcase_01 | meshanything | 276 | 13.4 | 0.74 | 0.74 | 0.74 | 0.00016 | 8 | 0.0 |
| roundtable_01 | meshanything | 120 | 11.2 | 0.52 | 0.40 | 0.74 | 0.00025 | 8 | 0.0 |
| lamp_01 | meshanything | 56 | 4.3 | 0.89 | 0.93 | 0.86 | 0.00011 | 6 | 0.0 |
| monitor_01 | meshanything | 56 | 5.0 | 0.92 | 0.92 | 0.91 | 0.00010 | 6 | 0.0 |
| microwave_01 | meshanything | 142 | 22.5 | 0.43 | 0.40 | 0.47 | 0.00068 | 8 | 0.0 |
| chair_01 | meshanything | 597 | 35.5 | 0.68 | 0.62 | 0.74 | 0.00053 | 8 | 0.0 |
| cylinder_01 | meshanything | 554 | 37.4 | 0.56 | 0.49 | 0.65 | 0.00162 | 8 | 0.0 |
| bench_01 | meshanything | 270 | 29.2 | 0.61 | 0.53 | 0.70 | 0.00106 | 8 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 32 (28-56) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): box_01 2.0 s, table_01 4.5 s, laptop_01 6.2 s, trashcan_01 12.0 s, bookcase_01 13.5 s, roundtable_01 11.3 s, lamp_01 4.4 s, monitor_01 5.1 s, microwave_01 22.6 s, chair_01 35.6 s, cylinder_01 37.5 s, bench_01 29.4 s
- Primo pezzo (in ordine): box_01 0.19 s, table_01 0.25 s, laptop_01 0.25 s, trashcan_01 0.42 s, bookcase_01 0.19 s, roundtable_01 0.21 s, lamp_01 0.31 s, monitor_01 0.24 s, microwave_01 0.24 s, chair_01 0.20 s, cylinder_01 0.21 s, bench_01 0.22 s
- Dalla cache: mediana 15.5 (1.0-20.6) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 47 s, di cui 0 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- fps a regime: mediana 72 (54-73); secondi sotto il 90% dell'obiettivo: 1 (2%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 62 (54-70); dopo le altre dall'Edge: mediana 72 (71-72); dopo quelle dalla cache: mediana 72 (71-72); lontano dalle mesh: mediana 72 (71-73)
- Frame scartati (Stale) a regime: 31
- Tempo dell'app per frame (App): mediana 7.0 (2.0-7.8) ms
- Uso CPU / GPU: mediana 0.21 (0.13-0.29) / mediana 0.59 (0.24-0.64)
- Temperatura massima: 27 °C
