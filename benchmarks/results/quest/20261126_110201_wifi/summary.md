# Sessione Quest: 20261126_110201_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.5:8000)
- Durata: 1.7 min (dalle 11:02:13, orologio del PC)
- Orologio del visore - orologio del PC: +13.38 s (misurato con adb)
- Visore: Quest 2
- Richieste all'Edge: 4; mesh dalla cache: 2

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 23 | mediana 149 (67-181) |
| Caricamento del .glb, ms | 28 | mediana 28 (28-28) |
| Server, ms | 15422 | mediana 69128 (39717-92391) |
| Totale, ms | 15474 | mediana 69338 (39814-92570) |

Provenienza delle richieste secondo il server: 4 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 3 nello stesso passaggio del decoder, in media 2.9 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| box_01 | meshpad | 37 | 15.4 | 0.74 | 0.67 | 0.83 | 0.00017 | 3 | 0.0 |
| table_01 | meshpad | 124 | 39.7 | 0.71 | 0.85 | 0.60 | 0.00436 | 3 | 1.2 |
| bench_01 | meshpad | 168 | 69.1 | 0.69 | 0.72 | 0.66 | 0.00202 | 3 | 0.1 |
| chair_01 | meshpad | 217 | 92.4 | 0.53 | 0.56 | 0.51 | 0.00073 | 3 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 112 (85-276) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): box_01 15.7 s, table_01 39.8 s, bench_01 78.1 s, chair_01 92.7 s
- Dalla cache: mediana 16.1 (15.9-16.3) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 100 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 73; frame scartati 61
- fps a regime: mediana 72 (52-72); secondi sotto il 90% dell'obiettivo: 2 (2%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 62 (52-72); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (61-72)
- Frame scartati (Stale) a regime: 46
- Tempo dell'app per frame (App): mediana 5.4 (0.6-6.3) ms
- Uso CPU / GPU: mediana 0.18 (0.09-0.24) / mediana 0.48 (0.19-0.55)
- Temperatura massima: 24 °C
