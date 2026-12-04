# Sessione Quest: 20261204_173014_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 29.0 min (dalle 17:30:14, orologio del PC)
- Orologio del visore - orologio del PC: +3.65 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 6; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshpad, Sentis GPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), speculatore sì, limite 4000 token, rinuncia dopo 2000 s, solo box_01, chair_01, table_01, bookcase_01, lamp_01, bench_01
- Caricamento: encoder 4.8 s (1210 MB); decoder e speculatore 8.2 s (1350 MB); codifica degli schizzi mediana 7.5 (7.5-7.6) s ciascuno (6); pronto 58.7 s dopo l'avvio

Un tentativo per riga (una sequenza che non si decodifica viene ricampionata con il seme successivo, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| table_01 | 1 | 516 | 185 | 3619 | 200.5 | 2.6 | 1129 | 125 | mostrata | 0.71 | 204.1 |
| chair_01 | 1 | 1218 | 451 | 3526 | 502.1 | 2.4 | 1199 | 247 | mostrata | 0.53 | 505.7 |
| bookcase_01 | 1 | 995 | 374 | 3543 | 408.2 | 2.4 | 1203 | 182 | mostrata | 0.27 | 411.7 |
| lamp_01 | 1 | 241 | 92 | 3558 | 91.2 | 2.6 | 1141 | 38 | mostrata | 0.61 | 94.8 |
| bench_01 | 1 | 899 | 336 | 3487 | 363.9 | 2.5 | 1198 | 171 | mostrata | 0.69 | 367.4 |
| box_01 | 1 | 202 | 75 | 3547 | 76.3 | 2.6 | 1141 | 39 | mostrata | 0.74 | 79.9 |

- Velocità: mediana 2.5 (2.4-2.6) token/s; memoria dell'app (RSS) mediana 798 (733-810) MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): table_01 262.3 s, chair_01 768.1 s, bookcase_01 1180.0 s, lamp_01 1274.9 s, bench_01 1642.5 s, box_01 1722.5 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 1688 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 74; frame scartati 70
- fps a regime: mediana 7 (4-72); secondi sotto il 90% dell'obiettivo: 1676 (99%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 7 (7-7); dopo le altre sul visore: mediana 7 (7-63); dopo quelle dalla cache: –; lontano dalle mesh: mediana 7 (4-72)
- Frame scartati (Stale) a regime: 115137
- Tempo dell'app per frame (App): mediana 1.6 (0.0-1042.3) ms
- Uso CPU / GPU: mediana 0.07 (0.02-0.55) / mediana 0.92 (0.14-0.99)
- Temperatura massima: 34 °C
- **Mentre il visore genera** (1657 s): fps mediana 7 (4-13), tempo dell'app per frame mediana 1.4 (0.0-1042.3) ms, uso CPU / GPU mediana 0.07 (0.02-0.34) / mediana 0.92 (0.14-0.99), memoria libera mediana 574 (468-1417) MB
- Quando non genera (26 s): fps mediana 24 (8-72), memoria libera mediana 1365 (731-2598) MB
