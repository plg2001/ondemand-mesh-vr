# Sessione Quest: 20261223_132028_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 2.2 min (dalle 13:20:31, orologio del PC)
- Orologio del visore - orologio del PC: +21.75 s (misurato con adb)
- Visore: Quest 2
- App: 2 thread di lavoro, core 4-6
- Mesh generate sul visore: 1; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshinpainting, Sentis GPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 300 s, solo lamp_01
- Caricamento: encoder 3.6 s (1209 MB); decoder e speculatore 3.6 s (654 MB); codifica degli schizzi 7.6 s ciascuno (1); pronto 58.0 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| lamp_01 | 1 | 223 | 82 | 2057 | 58.3 | 3.8 | 776 | 44 | mostrata | 0.39 | 60.4 |

- Velocità: 3.8 token/s; memoria dell'app (RSS) 722 MB

## Dall'ingresso in vista alla mesh

Tutti gli oggetti, anche senza guardarli: per ognuno il tempo parte dall'apertura della stanza e comprende l'attesa degli oggetti generati prima.

- Sul visore (in ordine): lamp_01 60.4 s
- Primo pezzo (in ordine): lamp_01 4.50 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 127 s, di cui 3 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 74, 72; frame scartati 69
- fps a regime: mediana 34 (2-72); secondi sotto il 90% dell'obiettivo: 103 (83%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 32 (32-32); dopo le altre sul visore: –; dopo quelle dalla cache: –; lontano dalle mesh: mediana 34 (2-72)
- Frame scartati (Stale) a regime: 5321
- Tempo dell'app per frame (App): mediana 25.4 (0.0-491.1) ms
- Uso CPU / GPU: mediana 0.16 (0.04-0.53) / mediana 0.81 (0.23-1.00)
- Temperatura massima: 26 °C
- **Mentre il visore genera** (60 s): fps mediana 34 (8-69), tempo dell'app per frame mediana 26.1 (2.8-153.2) ms, uso CPU / GPU mediana 0.17 (0.07-0.26) / mediana 0.82 (0.28-0.88), memoria libera mediana 1559 (1553-1962) MB
- Quando non genera (62 s): fps mediana 29 (2-72), memoria libera mediana 2673 (1553-2817) MB
