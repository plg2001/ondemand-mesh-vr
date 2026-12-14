# Sessione Quest: 20261214_115623_device

- Etichetta: **visore da solo dopo fase 3**
- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 9.3 min (dalle 11:56:24, orologio del PC)
- Orologio del visore - orologio del PC: +12.61 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 12; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshinpainting, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 300 s
- Caricamento: encoder 3.6 s (1209 MB); decoder e speculatore 3.5 s (654 MB); codifica degli schizzi mediana 10.2 (8.7-10.2) s ciascuno (12); pronto 128.4 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| microwave_01 | 1 | 480 | 173 | 2116 | 23.0 | 20.9 | 138 | 111 | mostrata | 0.24 | 25.1 |
| table_01 | 1 | 350 | 129 | 1950 | 15.8 | 22.1 | 124 | 70 | mostrata | 0.39 | 17.8 |
| chair_01 | 1 | 873 | 320 | 1906 | 42.0 | 20.8 | 126 | 186 | mostrata | 0.32 | 43.9 |
| trashcan_01 | 1 | 842 | 315 | 1930 | 42.3 | 19.9 | 138 | 157 | mostrata | 0.18 | 44.2 |
| cylinder_01 | 1 | 360 | 127 | 1933 | 19.3 | 18.6 | 154 | 92 | mostrata | 0.04 | 21.3 |
| bookcase_01 | 1 | 856 | 321 | 2171 | 45.8 | 18.7 | 139 | 157 | mostrata | 0.06 | 48.0 |
| monitor_01 | 1 | 863 | 328 | 1907 | 45.5 | 18.9 | 139 | 143 | mostrata | 0.31 | 47.4 |
| lamp_01 | 1 | 223 | 82 | 1946 | 11.2 | 19.9 | 139 | 44 | mostrata | 0.39 | 13.1 |
| box_01 | 1 | 43 | 14 | 2082 | 1.8 | 23.5 | 125 | 12 | mostrata | 0.35 | 3.9 |
| roundtable_01 | 1 | 333 | 120 | 1959 | 18.5 | 18.0 | 153 | 76 | mostrata | 0.01 | 20.5 |
| laptop_01 | 1 | 885 | 342 | 2056 | 54.5 | 16.2 | 166 | 127 | mostrata | 0.03 | 56.5 |
| bench_01 | 1 | 591 | 220 | 1920 | 33.8 | 17.5 | 153 | 113 | mostrata | 0.12 | 35.7 |

- Velocità: mediana 19.4 (16.2-23.5) token/s; memoria dell'app (RSS) mediana 1365 (1343-1375) MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): microwave_01 152.8 s, table_01 170.6 s, chair_01 214.5 s, trashcan_01 258.7 s, cylinder_01 280.1 s, bookcase_01 328.2 s, monitor_01 375.7 s, lamp_01 388.9 s, box_01 392.9 s, roundtable_01 413.5 s, laptop_01 470.0 s, bench_01 505.8 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 515 s, di cui 3 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 44, 53, 72; frame scartati 34
- fps a regime: mediana 72 (18-74); secondi sotto il 90% dell'obiettivo: 135 (26%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 64 (55-72); dopo le altre sul visore: mediana 72 (41-73); dopo quelle dalla cache: –; lontano dalle mesh: mediana 72 (18-74)
- Frame scartati (Stale) a regime: 7265
- Tempo dell'app per frame (App): mediana 6.1 (2.3-9.7) ms
- Uso CPU / GPU: mediana 0.72 (0.17-0.86) / mediana 0.53 (0.17-0.74)
- Temperatura massima: 26 °C
- **Mentre il visore genera** (378 s): fps mediana 72 (41-74), tempo dell'app per frame mediana 6.1 (4.4-6.7) ms, uso CPU / GPU mediana 0.74 (0.50-0.86) / mediana 0.54 (0.38-0.55), memoria libera mediana 2094 (1736-2140) MB
- Quando non genera (132 s): fps mediana 24 (18-72), memoria libera mediana 1729 (1708-2707) MB
