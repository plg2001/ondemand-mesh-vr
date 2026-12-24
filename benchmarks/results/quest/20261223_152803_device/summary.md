# Sessione Quest: 20261223_152803_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 5.5 min (dalle 15:28:09, orologio del PC)
- Orologio del visore - orologio del PC: +21.98 s (misurato con adb)
- Visore: Quest 2
- App: 2 thread di lavoro, core 4-6
- Mesh generate sul visore: 12; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshinpainting, kernel nostri GPU, pesi del decoder in fp16, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 300 s
- Caricamento: encoder 9.0 s (1208 MB); decoder e speculatore 4.9 s (330 MB); codifica degli schizzi mediana 4.2 (3.9-7.5) s ciascuno (9); schizzi già codificati in un avvio precedente: 3 su 12; pronto 56.2 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| chair_01 | 1 | 873 | 320 | 2802 | 29.9 | 29.2 | 98 | 186 | mostrata | 0.32 | 32.8 |
| cylinder_01 | 1 | 360 | 127 | 2760 | 10.1 | 35.8 | 71 | 92 | mostrata | 0.04 | 12.8 |
| microwave_01 | 1 | 480 | 173 | 1510 | 13.8 | 34.8 | 83 | 111 | mostrata | 0.24 | 15.3 |
| table_01 | 1 | 350 | 129 | 1757 | 10.9 | 32.2 | 84 | 70 | mostrata | 0.39 | 12.6 |
| box_01 | 1 | 43 | 14 | 1595 | 1.1 | 39.4 | 70 | 12 | mostrata | 0.35 | 2.7 |
| roundtable_01 | 1 | 333 | 120 | 1578 | 8.8 | 38.0 | 70 | 76 | mostrata | 0.01 | 10.3 |
| trashcan_01 | 1 | 842 | 315 | 1460 | 27.6 | 30.5 | 84 | 157 | mostrata | 0.18 | 29.1 |
| bench_01 | 1 | 591 | 220 | 1786 | 20.1 | 29.3 | 96 | 113 | mostrata | 0.12 | 21.9 |
| bookcase_01 | 1 | 856 | 321 | 1713 | 32.6 | 26.3 | 101 | 157 | mostrata | 0.06 | 34.3 |
| laptop_01 | 1 | 885 | 342 | 2739 | 32.9 | 26.9 | 97 | 127 | mostrata | 0.03 | 35.7 |
| monitor_01 | 1 | 863 | 328 | 2739 | 30.3 | 28.5 | 97 | 143 | mostrata | 0.31 | 33.0 |
| lamp_01 | 1 | 223 | 82 | 1682 | 6.1 | 36.3 | 70 | 44 | mostrata | 0.39 | 7.8 |

- Velocità: mediana 31.4 (26.3-39.4) token/s; memoria dell'app (RSS) mediana 390 (372-407) MB

## Dall'ingresso in vista alla mesh

Tutti gli oggetti, anche senza guardarli: per ognuno il tempo parte dall'apertura della stanza e comprende l'attesa degli oggetti generati prima.

- Sul visore (in ordine): chair_01 32.8 s, cylinder_01 45.6 s, microwave_01 61.0 s, table_01 73.7 s, box_01 76.4 s, roundtable_01 86.8 s, trashcan_01 116.0 s, bench_01 138.0 s, bookcase_01 172.3 s, laptop_01 208.0 s, monitor_01 241.1 s, lamp_01 248.9 s
- Primo pezzo (in ordine): chair_01 3.06 s, cylinder_01 35.82 s, microwave_01 47.35 s, table_01 63.00 s, box_01 75.48 s, roundtable_01 78.17 s, trashcan_01 88.51 s, bench_01 117.98 s, bookcase_01 139.87 s, laptop_01 175.26 s, monitor_01 211.00 s, lamp_01 242.93 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 324 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 73; frame scartati 55
- fps a regime: mediana 72 (34-74); secondi sotto il 90% dell'obiettivo: 6 (2%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 70 (68-72); dopo le altre sul visore: mediana 72 (70-73); dopo quelle dalla cache: –; lontano dalle mesh: mediana 72 (34-74)
- Frame scartati (Stale) a regime: 563
- Tempo dell'app per frame (App): mediana 10.9 (0.9-14.0) ms
- Uso CPU / GPU: mediana 0.18 (0.13-0.46) / mediana 0.88 (0.15-0.98)
- Temperatura massima: 29 °C
- **Mentre il visore genera** (249 s): fps mediana 72 (63-73), tempo dell'app per frame mediana 11.3 (2.7-13.9) ms, uso CPU / GPU mediana 0.18 (0.15-0.27) / mediana 0.90 (0.23-0.98), memoria libera mediana 2494 (2417-2530) MB
- Quando non genera (71 s): fps mediana 72 (34-74), memoria libera mediana 1825 (1740-2866) MB
