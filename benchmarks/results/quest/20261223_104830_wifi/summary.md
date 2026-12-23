# Sessione Quest: 20261223_104830_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.36:8000)
- Durata: 1.6 min (dalle 10:48:40, orologio del PC)
- Orologio del visore - orologio del PC: +21.48 s (misurato con adb)
- Server su un altro PC: MeshPad su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +21.41 s
- Visore: Quest 2
- Mesh dall'Edge: 1; finite o fatte dal visore, senza Edge: 1; dalla cache: 3

## Riserva sul visore

- Decoder sul visore: meshpad, Sentis CPU, fp32, al più 4 ms per fotogramma; l'encoder resta sull'Edge
- Caricato in 5,3 s (1350 MB) mentre l'app disegna; primo giro a vuoto 6,1 s
- Edge spento dopo 4 s di sessione e non più riacceso
- fps mentre il visore genera: mediana 71

«Silenzio» = da quanto l'Edge non mandava più niente quando è stato dato per perso; «Turno» = attesa degli altri oggetti (il visore ne fa uno alla volta); «Ripresa» = prefill e token ricevuti, fino ai primi token nuovi.

| Oggetto | Token dall'Edge | Token del visore | Silenzio [s] | Turno [s] | Ripresa [s] | Resto [s] | Passaggio [ms] | Blocco massimo [ms] |
|---|---|---|---|---|---|---|---|---|
| box_01 | 0 | 202 | 0,0 | 0,0 | 5,5 | 17,0 | 236 | 6,3 |

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 75 | – |
| Caricamento del .glb, ms | 0 | – |
| Server, ms | 556 | – |
| Totale, ms | 632 | – |
| Primo pezzo della mesh, ms | 102 | – |

Provenienza delle richieste secondo il server: 1 da 127.0.0.1 (tunnel SSH da questo PC).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 2 nello stesso passaggio del decoder, in media 2.0 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| cylinder_01 | meshpad | 46 | 0.6 | 0.04 | 0.04 | 0.04 | 0.02747 | 2 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: 171 ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): cylinder_01 0.9 s, box_01 29.3 s (visore)
- Primo pezzo (in ordine): cylinder_01 0.11 s, box_01 12.85 s
- Dalla cache: mediana 1.0 (0.8-1.2) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 97 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 39; frame scartati 38
- fps a regime: mediana 72 (32-73); secondi sotto il 90% dell'obiettivo: 18 (19%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 63 (54-72); dopo le altre dall'Edge: mediana 56 (42-71); dopo quelle dalla cache: mediana 72 (69-73); lontano dalle mesh: mediana 72 (32-73)
- Frame scartati (Stale) a regime: 632
- Tempo dell'app per frame (App): mediana 6.6 (2.6-8.3) ms
- Uso CPU / GPU: mediana 0.81 (0.39-0.87) / mediana 0.58 (0.23-0.62)
- Temperatura massima: 25 °C
- **Mentre il visore genera** (22 s): fps mediana 71 (38-72), tempo dell'app per frame mediana 6.3 (5.5-6.6) ms, uso CPU / GPU mediana 0.79 (0.69-0.83) / mediana 0.55 (0.33-0.58), memoria libera mediana 1512 (1512-3094) MB
- Quando non genera (72 s): fps mediana 72 (32-73), memoria libera mediana 1508 (1326-3094) MB
