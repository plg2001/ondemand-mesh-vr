# Sessione Quest: 20261126_110650_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.5:8000)
- Durata: 1.3 min (dalle 11:07:05, orologio del PC)
- Orologio del visore - orologio del PC: +13.39 s (misurato con adb)
- Visore: Quest 2
- Richieste all'Edge: 6; mesh dalla cache: 4

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 39 | mediana 51 (25-107) |
| Caricamento del .glb, ms | 28 | mediana 28 (27-29) |
| Server, ms | 8430 | mediana 34268 (11672-42973) |
| Totale, ms | 8498 | mediana 34404 (11752-43063) |

Provenienza delle richieste secondo il server: 6 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 3 nello stesso passaggio del decoder, in media 2.4 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| box_01 | meshpad | 37 | 8.4 | 0.74 | 0.67 | 0.83 | 0.00017 | 3 | 0.4 |
| table_01 | meshpad | 124 | 19.9 | 0.71 | 0.85 | 0.60 | 0.00436 | 3 | 0.0 |
| bench_01 | meshpad | 168 | 34.6 | 0.69 | 0.72 | 0.66 | 0.00202 | 3 | 0.0 |
| chair_01 | meshpad | 217 | 43.0 | 0.53 | 0.56 | 0.51 | 0.00073 | 3 | 0.0 |
| lamp_01 | meshpad | 38 | 11.7 | 0.61 | 0.89 | 0.46 | 0.00106 | 3 | 0.0 |
| bookcase_01 | meshpad | 182 | 34.3 | 0.27 | 0.28 | 0.26 | 0.00297 | 3 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 95 (55-184) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): box_01 8.7 s, table_01 22.2 s, bench_01 34.7 s, chair_01 43.1 s, lamp_01 20.1 s, bookcase_01 34.7 s
- Dalla cache: mediana 16.0 (15.4-29.0) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 73 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 29
- fps a regime: mediana 72 (52-73); secondi sotto il 90% dell'obiettivo: 2 (3%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 62 (52-72); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (62-73)
- Frame scartati (Stale) a regime: 44
- Tempo dell'app per frame (App): mediana 5.6 (1.0-6.6) ms
- Uso CPU / GPU: mediana 0.16 (0.11-0.24) / mediana 0.50 (0.25-0.55)
- Temperatura massima: 25 °C
