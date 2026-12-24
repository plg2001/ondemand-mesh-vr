# Sessione Quest: 20261223_153717_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 9.1 min (dalle 15:37:19, orologio del PC)
- Orologio del visore - orologio del PC: +22.00 s (misurato con adb)
- Visore: Quest 2
- App: 2 thread di lavoro, core 4-6
- Mesh generate sul visore: 12; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshpad, kernel nostri GPU, pesi del decoder in fp16, encoder sul visore, all'avvio (poi liberato), speculatore sì, limite 4000 token, rinuncia dopo 300 s
- Caricamento: encoder 7.5 s (1209 MB); decoder e speculatore 6.1 s (665 MB); codifica degli schizzi mediana 4.2 (3.6-5.5) s ciascuno (9); schizzi già codificati in un avvio precedente: 3 su 12; pronto 53.2 s dopo l'avvio

Un tentativo per riga (una sequenza che non si decodifica viene ricampionata con il seme successivo, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| lamp_01 | 1 | 241 | 92 | 4146 | 9.2 | 26.1 | 83 | 38 | mostrata | 0.61 | 13.4 |
| laptop_01 | 1 | 435 | 164 | 2275 | 18.4 | 23.7 | 111 | 77 | mostrata | 0.60 | 20.7 |
| monitor_01 | 1 | 542 | 201 | 2356 | 23.8 | 22.7 | 111 | 108 | mostrata | 0.38 | 26.2 |
| bookcase_01 | 1 | 995 | 374 | 2407 | 51.1 | 19.5 | 125 | 182 | mostrata | 0.27 | 53.5 |
| bench_01 | 1 | 899 | 336 | 2485 | 45.1 | 19.9 | 125 | 171 | mostrata | 0.69 | 47.6 |
| trashcan_01 | 1 | 293 | 108 | 3229 | 13.0 | 22.6 | 98 | 60 | mostrata | 0.23 | 16.2 |
| roundtable_01 | 1 | 1610 | 613 | 2730 | 86.4 | 18.6 | 126 | 268 | mostrata | 0.07 | 89.2 |
| box_01 | 1 | 202 | 75 | 3254 | 9.7 | 20.8 | 98 | 39 | mostrata | 0.74 | 13.0 |
| table_01 | 1 | 516 | 185 | 2712 | 21.9 | 23.6 | 112 | 125 | mostrata | 0.71 | 24.6 |
| microwave_01 | 1 | 229 | 86 | 2690 | 12.4 | 18.5 | 180 | 41 | mostrata | 0.39 | 15.1 |
| cylinder_01 | 1 | 216 | 79 | 2711 | 10.9 | 19.7 | 126 | 46 | mostrata | 0.04 | 13.7 |
| chair_01 | 1 | 1218 | 451 | 2684 | 60.7 | 20.1 | 125 | 247 | mostrata | 0.53 | 63.4 |

- Velocità: mediana 20.4 (18.5-26.1) token/s; memoria dell'app (RSS) mediana 554 (551-615) MB

## Dall'ingresso in vista alla mesh

Tutti gli oggetti, anche senza guardarli: per ognuno il tempo parte dall'apertura della stanza e comprende l'attesa degli oggetti generati prima.

- Sul visore (in ordine): lamp_01 13.4 s, laptop_01 34.1 s, monitor_01 60.4 s, bookcase_01 113.9 s, bench_01 161.6 s, trashcan_01 177.8 s, roundtable_01 267.0 s, box_01 280.1 s, table_01 304.7 s, microwave_01 319.8 s, cylinder_01 333.5 s, chair_01 397.0 s
- Primo pezzo (in ordine): lamp_01 4.71 s, laptop_01 18.63 s, monitor_01 37.07 s, bookcase_01 63.33 s, bench_01 117.02 s, trashcan_01 165.37 s, roundtable_01 181.15 s, box_01 270.78 s, table_01 283.34 s, microwave_01 309.40 s, cylinder_01 323.15 s, chair_01 336.85 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 524 s, di cui 7 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 2, 25, 66, 67, 72, 69, 70; frame scartati 168
- fps a regime: mediana 72 (59-73); secondi sotto il 90% dell'obiettivo: 6 (1%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 71 (70-72); dopo le altre sul visore: mediana 72 (62-73); dopo quelle dalla cache: –; lontano dalle mesh: mediana 72 (59-73)
- Frame scartati (Stale) a regime: 770
- Tempo dell'app per frame (App): mediana 10.0 (1.6-14.6) ms
- Uso CPU / GPU: mediana 0.20 (0.14-0.42) / mediana 0.81 (0.22-0.98)
- Temperatura massima: 32 °C
- **Mentre il visore genera** (396 s): fps mediana 72 (59-73), tempo dell'app per frame mediana 10.3 (1.6-14.6) ms, uso CPU / GPU mediana 0.20 (0.15-0.29) / mediana 0.83 (0.22-0.98), memoria libera mediana 1883 (1361-2055) MB
- Quando non genera (118 s): fps mediana 72 (64-73), memoria libera mediana 1762 (1756-2218) MB
