# Sessione Quest: 20261211_111820_device

- Etichetta: **prova Quest 2**
- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 11.3 min (dalle 11:18:21, orologio del PC)
- Orologio del visore - orologio del PC: +8.95 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 3; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshinpainting, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 300 s, solo box_01, lamp_01, laptop_01
- Caricamento: encoder 4.0 s (1209 MB); encoder 3.6 s (1209 MB); decoder e speculatore 3.4 s (654 MB); codifica degli schizzi mediana 9.2 (9.1-10.4) s ciascuno (5); pronto 35.0 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| box_01 | 1 | 43 | 14 | 1662 | 1.7 | 25.2 | 120 | 12 | mostrata | 0.35 | 3.4 |
| lamp_01 | 1 | 223 | 82 | 1907 | 10.0 | 22.4 | 125 | 44 | mostrata | 0.39 | 11.9 |
| laptop_01 | 1 | 885 | 342 | 1903 | 42.7 | 20.7 | 126 | 127 | mostrata | 0.03 | 44.6 |

- Velocità: mediana 22.4 (20.7-25.2) token/s; memoria dell'app (RSS) mediana 1323 (1322-1376) MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): box_01 37.9 s, lamp_01 49.8 s, laptop_01 94.5 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 25 s, di cui 15 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 32, 24, 25, 22, 11, 21, 21, 19, 23, 21, 24, 22, 23, 25; frame scartati 820
- fps a regime: mediana 23 (18-31); secondi sotto il 90% dell'obiettivo: 10 (100%)
- fps nei 2 s dopo la prima mesh sul visore: –; dopo le altre sul visore: –; dopo quelle dalla cache: –; lontano dalle mesh: mediana 23 (18-31)
- Frame scartati (Stale) a regime: 575
- Tempo dell'app per frame (App): mediana 6.5 (5.3-9.4) ms
- Uso CPU / GPU: mediana 0.70 (0.69-0.84) / mediana 0.24 (0.19-0.38)
- Temperatura massima: 24 °C
- **Mentre il visore genera** (0 s): fps –, tempo dell'app per frame – ms, uso CPU / GPU – / –, memoria libera – MB
- Quando non genera (10 s): fps mediana 23 (18-31), memoria libera mediana 2102 (1761-2442) MB
