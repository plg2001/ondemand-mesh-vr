# Sessione Quest: 20261125_113256_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 1.3 min (dalle 11:32:56, orologio del PC)
- Orologio del visore - orologio del PC: +13.31 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 1; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshpad, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), speculatore sì, limite 4000 token, rinuncia dopo 900 s, solo box_01
- Caricamento: encoder 4.3 s (1210 MB); decoder e speculatore 4.8 s (1350 MB); codifica degli schizzi 27.4 s ciascuno (1); pronto 37.2 s dopo l'avvio

Un tentativo per riga (una sequenza che non si decodifica viene ricampionata con il seme successivo, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| box_01 | 1 | 202 | 75 | 6444 | 17.2 | 11.8 | 234 | 39 | mostrata | 0.74 | 23.6 |

- Velocità: 11.8 token/s; memoria dell'app (RSS) 2248 MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): box_01 60.4 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 41 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 74; frame scartati 66
- fps a regime: mediana 15 (1-72); secondi sotto il 90% dell'obiettivo: 33 (85%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 25 (11-39); dopo le altre sul visore: –; dopo quelle dalla cache: –; lontano dalle mesh: mediana 15 (1-72)
- Frame scartati (Stale) a regime: 2106
- Tempo dell'app per frame (App): mediana 6.2 (0.0-21.0) ms
- Uso CPU / GPU: mediana 0.38 (0.11-0.71) / mediana 0.16 (0.10-0.54)
- Temperatura massima: 29 °C
- **Mentre il visore genera** (21 s): fps mediana 11 (5-20), tempo dell'app per frame mediana 6.2 (0.0-21.0) ms, uso CPU / GPU mediana 0.64 (0.33-0.71) / mediana 0.15 (0.11-0.18), memoria libera mediana 1619 (1122-1619) MB
- Quando non genera (16 s): fps mediana 30 (1-72), memoria libera mediana 2739 (1122-2739) MB
