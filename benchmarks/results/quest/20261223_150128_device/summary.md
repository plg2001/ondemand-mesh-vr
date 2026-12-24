# Sessione Quest: 20261223_150128_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 2.4 min (dalle 15:01:30, orologio del PC)
- Orologio del visore - orologio del PC: +21.93 s (misurato con adb)
- Visore: Quest 2
- App: 2 thread di lavoro, core 4-6
- Mesh generate sul visore: 3; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshpad, kernel nostri GPU, pesi del decoder in fp16, encoder sul visore, all'avvio (poi liberato), speculatore sì, limite 4000 token, rinuncia dopo 300 s, solo box_01, chair_01, lamp_01
- Caricamento: decoder e speculatore 6.0 s (665 MB); schizzi già codificati in un avvio precedente: 3 su 3; pronto 6.8 s dopo l'avvio

Un tentativo per riga (una sequenza che non si decodifica viene ricampionata con il seme successivo, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| lamp_01 | 1 | 241 | 92 | 3355 | 13.5 | 17.9 | 180 | 38 | mostrata | 0.61 | 16.8 |
| box_01 | 1 | 202 | 75 | 3234 | 10.7 | 18.9 | 126 | 39 | mostrata | 0.74 | 14.0 |
| chair_01 | 1 | 1218 | 451 | 3203 | 76.7 | 15.9 | 126 | 247 | mostrata | 0.53 | 79.9 |

- Velocità: mediana 17.9 (15.9-18.9) token/s; memoria dell'app (RSS) mediana 632 (544-651) MB

## Dall'ingresso in vista alla mesh

Tutti gli oggetti, anche senza guardarli: per ognuno il tempo parte dall'apertura della stanza e comprende l'attesa degli oggetti generati prima.

- Sul visore (in ordine): lamp_01 16.8 s, box_01 30.9 s, chair_01 110.9 s
- Primo pezzo (in ordine): lamp_01 3.93 s, box_01 20.71 s, chair_01 35.09 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 123 s, di cui 3 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 48, 33, 72; frame scartati 107
- fps a regime: mediana 72 (62-73); secondi sotto il 90% dell'obiettivo: 2 (2%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 72 (72-72); dopo le altre sul visore: mediana 72 (71-73); dopo quelle dalla cache: –; lontano dalle mesh: mediana 72 (62-73)
- Frame scartati (Stale) a regime: 224
- Tempo dell'app per frame (App): mediana 9.2 (1.9-12.9) ms
- Uso CPU / GPU: mediana 0.22 (0.14-0.32) / mediana 0.81 (0.26-0.96)
- Temperatura massima: 28 °C
- **Mentre il visore genera** (111 s): fps mediana 72 (62-73), tempo dell'app per frame mediana 9.3 (2.9-12.9) ms, uso CPU / GPU mediana 0.22 (0.14-0.31) / mediana 0.83 (0.26-0.96), memoria libera mediana 1730 (1331-2644) MB
- Quando non genera (7 s): fps mediana 72 (71-73), memoria libera mediana 2644 (1650-2644) MB
