# Sessione Quest: 20261125_112803_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 2.6 min (dalle 11:28:04, orologio del PC)
- Orologio del visore - orologio del PC: +13.30 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 1; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshpad, Sentis GPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), speculatore sì, limite 4000 token, rinuncia dopo 300 s, solo box_01
- Caricamento: encoder 6.1 s (1210 MB); decoder e speculatore 5.7 s (1350 MB); codifica degli schizzi 7.7 s ciascuno (1); pronto 20.0 s dopo l'avvio

Un tentativo per riga (una sequenza che non si decodifica viene ricampionata con il seme successivo, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| box_01 | 1 | 202 | 75 | 3593 | 75.7 | 2.7 | 1128 | 39 | mostrata | 0.74 | 79.3 |

- Velocità: 2.7 token/s; memoria dell'app (RSS) 718 MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): box_01 95.6 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 147 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 43
- fps a regime: mediana 11 (3-74); secondi sotto il 90% dell'obiettivo: 94 (64%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 7 (7-7); dopo le altre sul visore: –; dopo quelle dalla cache: –; lontano dalle mesh: mediana 11 (3-74)
- Frame scartati (Stale) a regime: 6290
- Tempo dell'app per frame (App): mediana 5.6 (0.0-900.6) ms
- Uso CPU / GPU: mediana 0.10 (0.01-0.52) / mediana 0.88 (0.17-0.93)
- Temperatura massima: 28 °C
- **Mentre il visore genera** (78 s): fps mediana 7 (7-15), tempo dell'app per frame mediana 0.7 (0.0-900.6) ms, uso CPU / GPU mediana 0.06 (0.01-0.33) / mediana 0.91 (0.17-0.93), memoria libera mediana 920 (914-2166) MB
- Quando non genera (66 s): fps mediana 72 (3-74), memoria libera mediana 934 (932-2622) MB
