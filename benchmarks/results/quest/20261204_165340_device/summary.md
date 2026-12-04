# Sessione Quest: 20261204_165340_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 10.4 min (dalle 16:53:40, orologio del PC)
- Orologio del visore - orologio del PC: +3.57 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 6; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshpad, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), speculatore sì, limite 4000 token, rinuncia dopo 2000 s, solo box_01, chair_01, table_01, bookcase_01, lamp_01, bench_01
- Caricamento: encoder 3.9 s (1210 MB); decoder e speculatore 5.1 s (1350 MB); codifica degli schizzi mediana 8.8 (8.7-10.5) s ciascuno (6); pronto 65.6 s dopo l'avvio

Un tentativo per riga (una sequenza che non si decodifica viene ricampionata con il seme successivo, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| table_01 | 1 | 516 | 185 | 4288 | 41.0 | 12.6 | 224 | 125 | mostrata | 0.71 | 45.3 |
| chair_01 | 1 | 1218 | 451 | 4411 | 101.6 | 12.0 | 228 | 247 | mostrata | 0.53 | 106.0 |
| bookcase_01 | 1 | 995 | 374 | 4392 | 84.0 | 11.8 | 227 | 182 | mostrata | 0.27 | 88.4 |
| lamp_01 | 1 | 241 | 92 | 4394 | 19.7 | 12.3 | 222 | 38 | mostrata | 0.61 | 24.0 |
| bench_01 | 1 | 899 | 336 | 4478 | 75.3 | 11.9 | 227 | 171 | mostrata | 0.69 | 79.8 |
| box_01 | 1 | 202 | 75 | 4478 | 16.1 | 12.5 | 222 | 39 | mostrata | 0.74 | 20.6 |

- Velocità: mediana 12.1 (11.8-12.6) token/s; memoria dell'app (RSS) mediana 2378 (2188-2410) MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): table_01 110.3 s, chair_01 216.4 s, bookcase_01 304.9 s, lamp_01 329.1 s, bench_01 409.0 s, box_01 429.7 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 610 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 73; frame scartati 62
- fps a regime: mediana 15 (5-73); secondi sotto il 90% dell'obiettivo: 421 (69%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 11 (11-11); dopo le altre sul visore: mediana 12 (11-55); dopo quelle dalla cache: –; lontano dalle mesh: mediana 15 (5-73)
- Frame scartati (Stale) a regime: 26841
- Tempo dell'app per frame (App): mediana 6.2 (0.0-67.8) ms
- Uso CPU / GPU: mediana 0.87 (0.17-0.94) / mediana 0.18 (0.09-0.55)
- Temperatura massima: 38 °C
- **Mentre il visore genera** (352 s): fps mediana 13 (5-17), tempo dell'app per frame mediana 6.3 (0.0-67.8) ms, uso CPU / GPU mediana 0.89 (0.27-0.94) / mediana 0.17 (0.09-0.19), memoria libera mediana 1197 (983-1810) MB
- Quando non genera (252 s): fps mediana 72 (13-73), memoria libera mediana 1347 (1270-2936) MB
