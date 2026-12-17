# Sessione Quest: 20261216_101344_wifi

- Etichetta: **quest 3**
- Collegamento: **Wi-Fi** (server http://192.168.1.74:8000)
- Durata: 0.7 min (dalle 10:15:08, orologio del PC)
- Orologio del visore - orologio del PC: -1.72 s (misurato con adb)
- Visore: Quest 3S
- Mesh dall'Edge: 12; finite o fatte dal visore, senza Edge: 0; dalla cache: 18

## Riserva sul visore

- Decoder sul visore: meshinpainting, Sentis CPU, fp32, al più 4 ms per fotogramma; l'encoder resta sull'Edge
- Caricato in 2,1 s (654 MB) mentre l'app disegna; primo giro a vuoto 1,8 s
- Codifiche ricevute dall'Edge: 12 (0.3 MB l'una), mediana 0.04 (0.03-0.12) s ciascuna; l'Edge le aveva calcolate in mediana 5.4 (5.1-5.6) s
- Non è servita: l'Edge ha generato tutte le mesh.

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 143 | mediana 149 (48-260) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 308 | mediana 3472 (1279-5759) |
| Totale, ms | 452 | mediana 3647 (1433-6014) |
| Primo pezzo della mesh, ms | 301 | mediana 152 (56-304) |

Provenienza delle richieste secondo il server: 12 da 192.168.0.148 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 6 nello stesso passaggio del decoder, in media 4.2 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| box_01 | meshinpainting | 12 | 0.3 | 0.35 | 0.34 | 0.37 | 0.00048 | 6 | 0.0 |
| lamp_01 | meshinpainting | 44 | 1.3 | 0.39 | 0.67 | 0.27 | 0.00055 | 6 | 0.0 |
| bench_01 | meshinpainting | 113 | 3.5 | 0.12 | 0.11 | 0.12 | 0.00637 | 6 | 0.0 |
| roundtable_01 | meshinpainting | 76 | 2.3 | 0.01 | 0.01 | 0.02 | 0.01807 | 5 | 0.0 |
| bookcase_01 | meshinpainting | 38 | 5.1 | 0.06 | 0.10 | 0.04 | 0.00583 | 6 | 0.0 |
| monitor_01 | meshinpainting | 78 | 5.2 | 0.31 | 0.34 | 0.29 | 0.00191 | 6 | 0.0 |
| laptop_01 | meshinpainting | 20 | 5.8 | 0.03 | 0.05 | 0.02 | 0.04182 | 6 | 0.0 |
| table_01 | meshinpainting | 70 | 2.0 | 0.39 | 0.42 | 0.37 | 0.00846 | 2 | 0.0 |
| trashcan_01 | meshinpainting | 63 | 5.0 | 0.18 | 0.23 | 0.14 | 0.01341 | 2 | 0.0 |
| chair_01 | meshinpainting | 184 | 5.1 | 0.32 | 0.32 | 0.32 | 0.00280 | 2 | 0.0 |
| microwave_01 | meshinpainting | 110 | 2.8 | 0.24 | 0.27 | 0.22 | 0.00188 | 2 | 0.0 |
| cylinder_01 | meshinpainting | 92 | 1.8 | 0.04 | 0.04 | 0.03 | 0.02571 | 1 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 132 (66-419) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): box_01 0.5 s, lamp_01 1.4 s, bench_01 3.7 s, roundtable_01 2.3 s, bookcase_01 5.3 s, monitor_01 5.4 s, laptop_01 6.0 s, table_01 2.0 s, trashcan_01 5.0 s, chair_01 5.2 s, microwave_01 3.1 s, cylinder_01 1.9 s
- Primo pezzo (in ordine): box_01 0.30 s, lamp_01 0.31 s, bench_01 0.31 s, roundtable_01 0.10 s, bookcase_01 0.31 s, monitor_01 0.31 s, laptop_01 0.31 s, table_01 0.07 s, trashcan_01 0.06 s, chair_01 0.07 s, microwave_01 0.15 s, cylinder_01 0.07 s
- Dalla cache: mediana 0.9 (0.8-1.1) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 39 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 66; frame scartati 51
- fps a regime: mediana 72 (28-73); secondi sotto il 90% dell'obiettivo: 3 (8%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 46 (28-64); dopo le altre dall'Edge: mediana 72 (65-73); dopo quelle dalla cache: mediana 72 (72-73); lontano dalle mesh: mediana 72 (64-73)
- Frame scartati (Stale) a regime: 112
- Tempo dell'app per frame (App): mediana 3.8 (0.8-7.4) ms
- Uso CPU / GPU: mediana 0.19 (0.10-0.79) / mediana 0.43 (0.22-0.53)
- Temperatura massima: 27 °C
