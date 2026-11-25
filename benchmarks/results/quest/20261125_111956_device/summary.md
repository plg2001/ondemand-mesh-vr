# Sessione Quest: 20261125_111956_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 2.8 min (dalle 11:19:56, orologio del PC)
- Orologio del visore - orologio del PC: +13.29 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 1; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshpad, Sentis GPU, pesi del decoder in fp16, encoder sul visore, all'avvio (poi liberato), speculatore sì, limite 4000 token, rinuncia dopo 300 s, solo box_01
- Caricamento: encoder 4.7 s (1210 MB); decoder e speculatore 2.9 s (708 MB); codifica degli schizzi 14.5 s ciascuno (1); pronto 22.5 s dopo l'avvio

Un tentativo per riga (una sequenza che non si decodifica viene ricampionata con il seme successivo, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| box_01 | 1 | 202 | 75 | 3757 | 89.2 | 2.3 | 1281 | 39 | mostrata | 0.74 | 92.9 |

- Velocità: 2.3 token/s; memoria dell'app (RSS) 717 MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): box_01 111.1 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 143 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 74; frame scartati 149
- fps a regime: mediana 8 (2-72); secondi sotto il 90% dell'obiettivo: 106 (75%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 7 (7-7); dopo le altre sul visore: –; dopo quelle dalla cache: –; lontano dalle mesh: mediana 8 (2-72)
- Frame scartati (Stale) a regime: 6995
- Tempo dell'app per frame (App): mediana 5.8 (0.0-1112.5) ms
- Uso CPU / GPU: mediana 0.08 (0.01-0.38) / mediana 0.93 (0.26-0.98)
- Temperatura massima: 27 °C
- **Mentre il visore genera** (92 s): fps mediana 7 (2-20), tempo dell'app per frame mediana 4.0 (0.0-1112.5) ms, uso CPU / GPU mediana 0.06 (0.01-0.25) / mediana 0.94 (0.26-0.98), memoria libera mediana 1031 (992-1542) MB
- Quando non genera (47 s): fps mediana 72 (2-72), memoria libera mediana 982 (977-2532) MB
