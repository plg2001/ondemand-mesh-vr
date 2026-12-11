# Sessione Quest: 20261211_113737_device

- Etichetta: **prova Quest 2, log riavviato**
- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 1.7 min (dalle 11:37:38, orologio del PC)
- Orologio del visore - orologio del PC: +8.98 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 2; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshinpainting, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 300 s, solo box_01, lamp_01
- Caricamento: encoder 3.5 s (1209 MB); decoder e speculatore 3.1 s (654 MB); codifica degli schizzi mediana 8.3 (8.3-8.3) s ciascuno (2); pronto 23.9 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| box_01 | 1 | 43 | 14 | 1492 | 1.5 | 29.1 | 106 | 12 | mostrata | 0.35 | 3.0 |
| lamp_01 | 1 | 223 | 82 | 1475 | 8.1 | 27.4 | 98 | 44 | mostrata | 0.39 | 9.6 |

- Velocità: mediana 28.3 (27.4-29.1) token/s; memoria dell'app (RSS) mediana 1300 (1299-1300) MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): box_01 26.4 s, lamp_01 36.0 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 93 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 74; frame scartati 61
- fps a regime: mediana 72 (7-72); secondi sotto il 90% dell'obiettivo: 36 (40%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 14 (7-20); dopo le altre sul visore: mediana 23 (20-26); dopo quelle dalla cache: –; lontano dalle mesh: mediana 72 (7-72)
- Frame scartati (Stale) a regime: 2023
- Tempo dell'app per frame (App): mediana 4.0 (0.0-12.4) ms
- Uso CPU / GPU: mediana 0.20 (0.10-0.80) / mediana 0.38 (0.10-0.40)
- Temperatura massima: 29 °C
- **Mentre il visore genera** (12 s): fps mediana 20 (7-23), tempo dell'app per frame mediana 3.6 (0.0-6.4) ms, uso CPU / GPU mediana 0.77 (0.25-0.80) / mediana 0.17 (0.10-0.17), memoria libera mediana 1747 (1747-1747) MB
- Quando non genera (77 s): fps mediana 72 (16-72), memoria libera mediana 2140 (1747-2531) MB
