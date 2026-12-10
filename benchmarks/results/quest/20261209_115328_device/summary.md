# Sessione Quest: 20261209_115328_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 5.2 min (dalle 11:53:30, orologio del PC)
- Orologio del visore - orologio del PC: +12.38 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 6; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshinpainting, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 300 s
- Caricamento: encoder 3.1 s (1209 MB); decoder e speculatore 3.1 s (654 MB); codifica degli schizzi mediana 10.3 (8.6-10.5) s ciascuno (12); pronto 124.5 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| trashcan_01 | 1 | 842 | 315 | 1764 | 33.9 | 24.8 | 110 | 157 | mostrata | 0.18 | 35.7 |
| table_01 | 1 | 350 | 129 | 1740 | 13.4 | 26.2 | 106 | 70 | mostrata | 0.39 | 15.1 |
| lamp_01 | 1 | 223 | 82 | 1745 | 8.5 | 26.2 | 106 | 44 | mostrata | 0.39 | 10.3 |
| monitor_01 | 1 | 863 | 328 | 1788 | 36.0 | 24.0 | 110 | 143 | mostrata | 0.31 | 37.8 |
| bookcase_01 | 1 | 856 | 321 | 1771 | 34.7 | 24.7 | 110 | 157 | mostrata | 0.06 | 36.5 |
| laptop_01 | 1 | 885 | 342 | 1775 | 36.4 | 24.3 | 109 | 127 | mostrata | 0.03 | 38.2 |

- Velocità: mediana 24.7 (24.0-26.2) token/s; memoria dell'app (RSS) mediana 1364 (1360-1369) MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): trashcan_01 159.6 s, table_01 174.8 s, lamp_01 185.2 s, monitor_01 223.1 s, bookcase_01 259.6 s, laptop_01 297.9 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 306 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 74; frame scartati 62
- fps a regime: mediana 20 (1-72); secondi sotto il 90% dell'obiettivo: 302 (99%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 18 (18-18); dopo le altre sul visore: mediana 17 (17-18); dopo quelle dalla cache: –; lontano dalle mesh: mediana 20 (1-72)
- Frame scartati (Stale) a regime: 18271
- Tempo dell'app per frame (App): mediana 5.6 (0.0-137.2) ms
- Uso CPU / GPU: mediana 0.77 (0.15-0.84) / mediana 0.20 (0.10-0.59)
- Temperatura massima: 34 °C
- **Mentre il visore genera** (174 s): fps mediana 19 (7-22), tempo dell'app per frame mediana 5.8 (0.0-137.2) ms, uso CPU / GPU mediana 0.79 (0.24-0.84) / mediana 0.19 (0.11-0.23), memoria libera mediana 2095 (1766-2138) MB
- Quando non genera (128 s): fps mediana 24 (1-72), memoria libera mediana 1751 (1738-2755) MB
