# Sessione Quest: 20261214_124446_device

- Etichetta: **visore da solo dopo fase 3**
- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 20.7 min (dalle 12:44:46, orologio del PC)
- Orologio del visore - orologio del PC: +12.70 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 12; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshinpainting, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 300 s
- Caricamento: encoder 3.7 s (1209 MB); decoder e speculatore 3.0 s (654 MB); codifica degli schizzi mediana 10.2 (10.1-10.5) s ciascuno (12); pronto 130.1 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| trashcan_01 | 1 | 842 | 315 | 1963 | 38.5 | 21.9 | 125 | 157 | mostrata | 0.18 | 40.5 |
| table_01 | 1 | 350 | 129 | 1930 | 16.0 | 21.9 | 125 | 70 | mostrata | 0.39 | 17.9 |
| bookcase_01 | 1 | 856 | 321 | 1916 | 39.8 | 21.5 | 125 | 157 | mostrata | 0.06 | 41.7 |
| monitor_01 | 1 | 863 | 328 | 1932 | 41.0 | 21.1 | 125 | 143 | mostrata | 0.31 | 42.9 |
| lamp_01 | 1 | 223 | 82 | 1962 | 10.4 | 21.5 | 125 | 44 | mostrata | 0.39 | 12.3 |
| microwave_01 | 1 | 480 | 173 | 1960 | 21.5 | 22.3 | 125 | 111 | mostrata | 0.24 | 23.5 |
| laptop_01 | 1 | 885 | 342 | 1971 | 42.4 | 20.9 | 125 | 127 | mostrata | 0.03 | 44.4 |
| bench_01 | 1 | 591 | 220 | 1925 | 27.3 | 21.7 | 125 | 113 | mostrata | 0.12 | 29.2 |
| chair_01 | 1 | 873 | 320 | 1929 | 40.8 | 21.4 | 125 | 186 | mostrata | 0.32 | 42.7 |
| roundtable_01 | 1 | 333 | 120 | 1911 | 15.6 | 21.3 | 126 | 76 | mostrata | 0.01 | 17.5 |
| box_01 | 1 | 43 | 14 | 2095 | 1.9 | 23.2 | 126 | 12 | mostrata | 0.35 | 4.0 |
| cylinder_01 | 1 | 360 | 127 | 2083 | 16.9 | 21.3 | 138 | 92 | mostrata | 0.04 | 19.0 |

- Velocità: mediana 21.5 (20.9-23.2) token/s; memoria dell'app (RSS) mediana 1306 (1283-1352) MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): trashcan_01 169.8 s, table_01 187.8 s, bookcase_01 229.5 s, monitor_01 272.5 s, lamp_01 285.0 s, microwave_01 308.5 s, laptop_01 352.9 s, bench_01 382.1 s, chair_01 424.9 s, roundtable_01 442.5 s, box_01 446.6 s, cylinder_01 465.6 s
- Primo pezzo (in ordine): trashcan_01 131.71 s, table_01 172.18 s, bookcase_01 190.13 s, monitor_01 231.92 s, lamp_01 274.96 s, microwave_01 287.38 s, laptop_01 310.91 s, bench_01 355.26 s, chair_01 384.53 s, roundtable_01 427.29 s, box_01 445.12 s, cylinder_01 449.17 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 535 s, di cui 3 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 26, 64; frame scartati 111
- fps a regime: mediana 72 (18-73); secondi sotto il 90% dell'obiettivo: 137 (26%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 68 (63-72); dopo le altre sul visore: mediana 72 (56-73); dopo quelle dalla cache: –; lontano dalle mesh: mediana 72 (18-73)
- Frame scartati (Stale) a regime: 7302
- Tempo dell'app per frame (App): mediana 6.8 (1.8-13.4) ms
- Uso CPU / GPU: mediana 0.73 (0.15-0.87) / mediana 0.58 (0.15-0.70)
- Temperatura massima: 35 °C
- **Mentre il visore genera** (336 s): fps mediana 72 (55-73), tempo dell'app per frame mediana 7.0 (5.0-7.6) ms, uso CPU / GPU mediana 0.75 (0.63-0.87) / mediana 0.60 (0.41-0.61), memoria libera mediana 2222 (1848-2277) MB
- Quando non genera (194 s): fps mediana 26 (18-72), memoria libera mediana 1837 (1722-2270) MB
