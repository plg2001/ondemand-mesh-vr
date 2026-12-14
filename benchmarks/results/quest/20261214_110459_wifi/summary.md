# Sessione Quest: 20261214_110459_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.16:8000)
- Durata: 1.0 min (dalle 11:05:40, orologio del PC)
- Orologio del visore - orologio del PC: +12.26 s (misurato con adb)
- Visore: Quest 2
- Mesh dall'Edge: 3; finite o fatte dal visore, senza Edge: 3; dalla cache: 11

## Riserva sul visore

- Decoder sul visore: meshinpainting, Sentis CPU, fp32, al più 4 ms per fotogramma; l'encoder resta sull'Edge
- Caricato in 3,1 s (654 MB) mentre l'app disegna; primo giro a vuoto 1,9 s
- Edge spento dopo 20 s di sessione e non più riacceso
- fps mentre il visore genera: mediana 72

«Silenzio» = da quanto l'Edge non mandava più niente quando è stato dato per perso; «Turno» = attesa degli altri oggetti (il visore ne fa uno alla volta); «Ripresa» = prefill e token ricevuti, fino ai primi token nuovi.

| Oggetto | Token dall'Edge | Token del visore | Silenzio [s] | Turno [s] | Ripresa [s] | Resto [s] | Passaggio [ms] | Blocco massimo [ms] |
|---|---|---|---|---|---|---|---|---|
| chair_01 | 775 | 98 | 0,0 | 0,1 | 9,7 | 4,4 | 112 | 13,4 |
| roundtable_01 | 0 | 333 | 0,0 | 0,0 | 1,8 | 13,6 | 111 | 13,8 |
| box_01 | 42 | 1 | 0,0 | 29,7 | 2,5 | 0,0 | 0 | 19,8 |

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 106 | mediana 123 (116-131) |
| Caricamento del .glb, ms | 0 | mediana 0 (0-0) |
| Server, ms | 5263 | mediana 5993 (5278-6707) |
| Totale, ms | 5370 | mediana 6117 (5410-6824) |
| Primo pezzo della mesh, ms | 165 | mediana 165 (164-166) |

Provenienza delle richieste secondo il server: 3 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 4 nello stesso passaggio del decoder, in media 4.0 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| cylinder_01 | meshinpainting | 92 | 5.3 | 0.04 | 0.04 | 0.03 | 0.02571 | 4 | 0.0 |
| table_01 | meshinpainting | 70 | 5.3 | 0.39 | 0.42 | 0.37 | 0.00846 | 4 | 0.0 |
| microwave_01 | meshinpainting | 110 | 6.7 | 0.24 | 0.27 | 0.22 | 0.00188 | 4 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 238 (96-292) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): cylinder_01 5.4 s, table_01 5.4 s, microwave_01 6.8 s, chair_01 24.3 s (visore), roundtable_01 17.3 s (visore), box_01 12.2 s (visore)
- Primo pezzo (in ordine): cylinder_01 0.17 s, table_01 0.17 s, microwave_01 0.17 s, chair_01 0.12 s, roundtable_01 3.89 s, box_01 0.00 s
- Dalla cache: mediana 0.7 (0.6-1.1) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 54 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 32
- fps a regime: mediana 72 (36-75); secondi sotto il 90% dell'obiettivo: 6 (11%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 71 (70-72); dopo le altre dall'Edge: mediana 71 (57-72); dopo quelle dalla cache: mediana 72 (59-72); lontano dalle mesh: mediana 72 (36-75)
- Frame scartati (Stale) a regime: 177
- Tempo dell'app per frame (App): mediana 5.9 (1.0-8.9) ms
- Uso CPU / GPU: mediana 0.76 (0.08-0.85) / mediana 0.52 (0.19-0.57)
- Temperatura massima: 25 °C
- **Mentre il visore genera** (32 s): fps mediana 72 (57-73), tempo dell'app per frame mediana 5.8 (5.5-6.4) ms, uso CPU / GPU mediana 0.78 (0.16-0.84) / mediana 0.52 (0.44-0.54), memoria libera mediana 2007 (1965-2809) MB
- Quando non genera (19 s): fps mediana 72 (36-75), memoria libera mediana 2809 (1965-2809) MB
