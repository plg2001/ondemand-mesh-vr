# Sessione Quest: 20261214_152034_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 6.1 min (dalle 15:20:35, orologio del PC)
- Orologio del visore - orologio del PC: +12.72 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 7; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshinpainting, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 300 s
- Caricamento: encoder 3.6 s (1209 MB); decoder e speculatore 3.5 s (654 MB); codifica degli schizzi mediana 10.2 (8.4-10.4) s ciascuno (12); pronto 124.3 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| trashcan_01 | 1 | 842 | 315 | 1948 | 36.9 | 22.8 | 112 | 157 | mostrata | 0.18 | 38.9 |
| table_01 | 1 | 350 | 129 | 1929 | 15.9 | 21.9 | 125 | 70 | mostrata | 0.39 | 17.9 |
| bookcase_01 | 1 | 856 | 321 | 1903 | 39.9 | 21.4 | 125 | 157 | mostrata | 0.06 | 41.8 |
| monitor_01 | 1 | 863 | 328 | 2014 | 41.8 | 20.7 | 125 | 143 | mostrata | 0.31 | 43.8 |
| lamp_01 | 1 | 223 | 82 | 2068 | 10.4 | 21.5 | 125 | 44 | mostrata | 0.39 | 12.4 |
| microwave_01 | 1 | 480 | 173 | 2042 | 22.3 | 21.5 | 125 | 111 | mostrata | 0.24 | 24.4 |
| laptop_01 | 1 | 885 | 342 | 2068 | 42.7 | 20.7 | 125 | 127 | mostrata | 0.03 | 44.7 |

- Velocità: mediana 21.5 (20.7-22.8) token/s; memoria dell'app (RSS) mediana 1388 (1382-1391) MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): trashcan_01 162.6 s, table_01 180.5 s, bookcase_01 222.4 s, monitor_01 266.2 s, lamp_01 278.8 s, microwave_01 303.2 s, laptop_01 348.0 s
- Primo pezzo (in ordine): trashcan_01 126.13 s, table_01 164.98 s, bookcase_01 182.89 s, monitor_01 224.86 s, lamp_01 268.83 s, microwave_01 281.24 s, laptop_01 305.72 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 356 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 74; frame scartati 59
- fps a regime: mediana 72 (17-73); secondi sotto il 90% dell'obiettivo: 130 (37%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 72 (72-72); dopo le altre sul visore: mediana 72 (56-73); dopo quelle dalla cache: –; lontano dalle mesh: mediana 72 (17-73)
- Frame scartati (Stale) a regime: 6738
- Tempo dell'app per frame (App): mediana 6.8 (1.4-10.5) ms
- Uso CPU / GPU: mediana 0.74 (0.11-0.85) / mediana 0.55 (0.19-0.61)
- Temperatura massima: 25 °C
- **Mentre il visore genera** (225 s): fps mediana 72 (53-73), tempo dell'app per frame mediana 6.9 (4.9-7.4) ms, uso CPU / GPU mediana 0.77 (0.38-0.85) / mediana 0.59 (0.42-0.61), memoria libera mediana 1940 (1581-2004) MB
- Quando non genera (127 s): fps mediana 26 (17-72), memoria libera mediana 1568 (1556-2839) MB
