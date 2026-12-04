# Sessione Quest: 20261204_170827_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 13.7 min (dalle 17:08:28, orologio del PC)
- Orologio del visore - orologio del PC: +3.60 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 6; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshinpainting, Sentis GPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 2000 s, solo box_01, chair_01, table_01, bookcase_01, lamp_01, bench_01
- Caricamento: encoder 10.8 s (1209 MB); decoder e speculatore 3.9 s (654 MB); codifica degli schizzi mediana 7.5 (7.5-8.2) s ciascuno (6); pronto 61.7 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| box_01 | 1 | 43 | 14 | 1993 | 9.6 | 4.5 | 682 | 12 | mostrata | 0.35 | 11.6 |
| bench_01 | 1 | 591 | 220 | 1898 | 137.0 | 4.3 | 686 | 113 | mostrata | 0.12 | 138.9 |
| lamp_01 | 1 | 223 | 82 | 1928 | 50.2 | 4.4 | 682 | 44 | mostrata | 0.39 | 52.2 |
| chair_01 | 1 | 873 | 320 | 1896 | 204.3 | 4.3 | 704 | 186 | mostrata | 0.32 | 206.2 |
| bookcase_01 | 1 | 856 | 321 | 1910 | 199.6 | 4.3 | 704 | 157 | mostrata | 0.06 | 201.5 |
| table_01 | 1 | 350 | 129 | 1913 | 79.6 | 4.4 | 682 | 70 | mostrata | 0.39 | 81.5 |

- Velocità: mediana 4.4 (4.3-4.5) token/s; memoria dell'app (RSS) mediana 722 (710-736) MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): box_01 72.6 s, bench_01 211.6 s, lamp_01 263.9 s, chair_01 470.2 s, bookcase_01 671.9 s, table_01 753.6 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 760 s, di cui 15 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 30, 19, 21, 21, 22, 22, 22, 4, 4, 4, 4, 4, 8, 20, 20; frame scartati 920
- fps a regime: mediana 14 (6-73); secondi sotto il 90% dell'obiettivo: 694 (93%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 14 (14-14); dopo le altre sul visore: mediana 13 (12-20); dopo quelle dalla cache: –; lontano dalle mesh: mediana 14 (6-73)
- Frame scartati (Stale) a regime: 45887
- Tempo dell'app per frame (App): mediana 36.4 (0.0-253.2) ms
- Uso CPU / GPU: mediana 0.09 (0.02-0.29) / mediana 0.81 (0.22-0.95)
- Temperatura massima: 33 °C
- **Mentre il visore genera** (690 s): fps mediana 14 (6-21), tempo dell'app per frame mediana 78.7 (0.0-253.2) ms, uso CPU / GPU mediana 0.09 (0.02-0.29) / mediana 0.81 (0.22-0.95), memoria libera mediana 1621 (1303-1668) MB
- Quando non genera (52 s): fps mediana 72 (20-73), memoria libera mediana 1451 (1446-1459) MB
