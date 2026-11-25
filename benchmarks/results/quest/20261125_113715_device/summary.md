# Sessione Quest: 20261125_113715_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 6.3 min (dalle 11:37:16, orologio del PC)
- Orologio del visore - orologio del PC: +13.32 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 5; mesh dalla cache: 8

## Generazione sul visore (nessun server)

- meshpad, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), speculatore sì, limite 4000 token, rinuncia dopo 900 s
- Caricamento: encoder 3.3 s (1210 MB); decoder e speculatore 4.7 s (1350 MB); codifica degli schizzi mediana 6.9 (6.8-8.0) s ciascuno (6); pronto 50.9 s dopo l'avvio

Un tentativo per riga (una sequenza che non si decodifica viene ricampionata con il seme successivo, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| table_01 | 1 | 516 | 185 | 4595 | 40.4 | 12.8 | 222 | 125 | mostrata | 0.71 | 45.0 |
| box_01 | 1 | 202 | 75 | 4410 | 15.6 | 12.9 | 212 | 39 | mostrata | 0.74 | 20.0 |
| bench_01 | 1 | 899 | 336 | 4387 | 74.8 | 12.0 | 222 | 171 | mostrata | 0.69 | 79.2 |
| lamp_01 | 1 | 241 | 92 | 6167 | 25.3 | 9.5 | 285 | 38 | mostrata | 0.61 | 31.4 |
| bookcase_01 | 1 | 995 | 374 | 6417 | 111.4 | 8.9 | 306 | 182 | mostrata | 0.27 | 117.8 |

- Velocità: mediana 12.0 (8.9-12.9) token/s; memoria dell'app (RSS) mediana 2275 (2161-2385) MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): table_01 58.9 s, box_01 21.2 s, bench_01 90.4 s, lamp_01 31.4 s, bookcase_01 143.4 s
- Dalla cache: mediana 0.8 (0.6-3.0) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 363 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 73; frame scartati 64
- fps a regime: mediana 13 (7-73); secondi sotto il 90% dell'obiettivo: 332 (92%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 11 (11-11); dopo le altre sul visore: mediana 13 (10-69); dopo quelle dalla cache: mediana 14 (11-73); lontano dalle mesh: mediana 13 (7-72)
- Frame scartati (Stale) a regime: 20422
- Tempo dell'app per frame (App): mediana 6.0 (0.0-118.4) ms
- Uso CPU / GPU: mediana 0.92 (0.10-0.97) / mediana 0.16 (0.06-0.55)
- Temperatura massima: 34 °C
- **Mentre il visore genera** (282 s): fps mediana 13 (7-72), tempo dell'app per frame mediana 6.2 (0.0-118.4) ms, uso CPU / GPU mediana 0.92 (0.20-0.96) / mediana 0.16 (0.06-0.53), memoria libera mediana 1124 (999-1664) MB
- Quando non genera (75 s): fps mediana 47 (11-73), memoria libera mediana 1648 (999-2597) MB
