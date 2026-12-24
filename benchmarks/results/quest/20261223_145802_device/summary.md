# Sessione Quest: 20261223_145802_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 3.1 min (dalle 14:58:05, orologio del PC)
- Orologio del visore - orologio del PC: +21.92 s (misurato con adb)
- Visore: Quest 2
- App: 2 thread di lavoro, core 4-6
- Mesh generate sul visore: 3; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshinpainting, kernel nostri GPU, pesi del decoder in fp16, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 300 s, solo box_01, chair_01, lamp_01
- Caricamento: decoder e speculatore 5.1 s (330 MB); schizzi già codificati in un avvio precedente: 3 su 3; pronto 5.8 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| lamp_01 | 1 | 223 | 82 | 4188 | 7.4 | 30.0 | 70 | 44 | mostrata | 0.39 | 11.7 |
| box_01 | 1 | 43 | 14 | 4198 | 2.0 | 21.3 | 153 | 12 | mostrata | 0.35 | 6.2 |
| chair_01 | 1 | 873 | 320 | 1956 | 29.9 | 29.2 | 97 | 186 | mostrata | 0.32 | 31.9 |

- Velocità: mediana 29.2 (21.3-30.0) token/s; memoria dell'app (RSS) mediana 458 (450-489) MB

## Dall'ingresso in vista alla mesh

Tutti gli oggetti, anche senza guardarli: per ognuno il tempo parte dall'apertura della stanza e comprende l'attesa degli oggetti generati prima.

- Sul visore (in ordine): lamp_01 11.7 s, box_01 18.0 s, chair_01 49.9 s
- Primo pezzo (in ordine): lamp_01 4.51 s, box_01 16.25 s, chair_01 20.15 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 183 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 50
- fps a regime: mediana 72 (35-73); secondi sotto il 90% dell'obiettivo: 4 (2%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 70 (67-72); dopo le altre sul visore: mediana 72 (71-72); dopo quelle dalla cache: –; lontano dalle mesh: mediana 72 (35-73)
- Frame scartati (Stale) a regime: 108
- Tempo dell'app per frame (App): mediana 5.8 (0.8-13.2) ms
- Uso CPU / GPU: mediana 0.20 (0.15-0.42) / mediana 0.51 (0.21-0.98)
- Temperatura massima: 28 °C
- **Mentre il visore genera** (49 s): fps mediana 72 (63-73), tempo dell'app per frame mediana 11.4 (7.3-13.2) ms, uso CPU / GPU mediana 0.21 (0.17-0.29) / mediana 0.90 (0.26-0.97), memoria libera mediana 2554 (2548-2830) MB
- Quando non genera (130 s): fps mediana 72 (35-72), memoria libera mediana 2570 (2513-2830) MB
