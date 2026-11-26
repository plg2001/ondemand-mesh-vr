# Sessione Quest: 20261126_111436_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.5:8000)
- Durata: 2.1 min (dalle 11:14:52, orologio del PC)
- Orologio del visore - orologio del PC: +13.40 s (misurato con adb)
- Visore: Quest 2
- Richieste all'Edge: 6; mesh dalla cache: 6

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 127 | mediana 36 (23-120) |
| Caricamento del .glb, ms | 28 | mediana 28 (28-28) |
| Server, ms | 30554 | mediana 12857 (6250-32907) |
| Totale, ms | 30712 | mediana 12910 (6342-32970) |

Provenienza delle richieste secondo il server: 6 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Il server genera più oggetti insieme (`--batch`): fino a 1 nello stesso passaggio del decoder, in media 1.0 per oggetto (mediana). «Insieme» = quanti oggetti erano in generazione al massimo con questo (lui compreso); «Attesa» = coda per l'encoder e per un posto nel gruppo.

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 | Insieme | Attesa [s] |
|---|---|---|---|---|---|---|---|---|---|
| chair_01 | meshpad | 219 | 30.6 | 0.54 | 0.56 | 0.51 | 0.00073 | 1 | 0.0 |
| box_01 | meshpad | 37 | 6.2 | 0.74 | 0.67 | 0.83 | 0.00017 | 1 | 0.0 |
| bench_01 | meshpad | 168 | 22.4 | 0.69 | 0.72 | 0.66 | 0.00202 | 1 | 0.0 |
| lamp_01 | meshpad | 38 | 7.1 | 0.61 | 0.89 | 0.46 | 0.00106 | 1 | 0.0 |
| bookcase_01 | meshpad | 188 | 32.9 | 0.65 | 0.62 | 0.68 | 0.00036 | 1 | 0.0 |
| table_01 | meshpad | 124 | 12.9 | 0.71 | 0.85 | 0.60 | 0.00436 | 1 | 0.0 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 72 (54-178) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): chair_01 31.0 s, box_01 6.3 s, bench_01 28.6 s, lamp_01 27.7 s, bookcase_01 39.4 s, table_01 16.2 s
- Dalla cache: mediana 15.8 (15.3-18.1) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 120 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 75; frame scartati 59
- fps a regime: mediana 72 (60-73); secondi sotto il 90% dell'obiettivo: 2 (2%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 66 (60-72); dopo le altre dall'Edge: mediana 72 (72-73); dopo quelle dalla cache: mediana 72 (72-72); lontano dalle mesh: mediana 72 (63-72)
- Frame scartati (Stale) a regime: 41
- Tempo dell'app per frame (App): mediana 5.5 (1.1-6.8) ms
- Uso CPU / GPU: mediana 0.18 (0.11-0.25) / mediana 0.49 (0.26-0.57)
- Temperatura massima: 27 °C
