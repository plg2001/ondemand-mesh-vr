# Sessione Quest: 20261223_143431_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 2.5 min (dalle 14:34:33, orologio del PC)
- Orologio del visore - orologio del PC: +21.88 s (misurato con adb)
- Visore: Quest 2
- App: 2 thread di lavoro, core 4-6
- Mesh generate sul visore: 3; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshpad, kernel nostri GPU, pesi del decoder in fp16, encoder sul visore, all'avvio (poi liberato), speculatore sì, limite 4000 token, rinuncia dopo 300 s, solo box_01, chair_01, lamp_01
- Caricamento: encoder 7.4 s (1209 MB); decoder e speculatore 6.0 s (665 MB); codifica degli schizzi mediana 6.9 (4.5-9.0) s ciascuno (3); pronto 47.2 s dopo l'avvio

Un tentativo per riga (una sequenza che non si decodifica viene ricampionata con il seme successivo, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| box_01 | 1 | 202 | 75 | 3310 | 11.3 | 17.9 | 181 | 39 | mostrata | 0.74 | 14.6 |
| lamp_01 | 1 | 241 | 92 | 4281 | 9.3 | 25.8 | 98 | 38 | mostrata | 0.61 | 13.6 |
| chair_01 | 1 | 1218 | 451 | 3235 | 60.4 | 20.2 | 108 | 247 | mostrata | 0.53 | 63.6 |

- Velocità: mediana 20.2 (17.9-25.8) token/s; memoria dell'app (RSS) mediana 683 (681-717) MB

## Dall'ingresso in vista alla mesh

Tutti gli oggetti, anche senza guardarli: per ognuno il tempo parte dall'apertura della stanza e comprende l'attesa degli oggetti generati prima.

- Sul visore (in ordine): box_01 14.6 s, lamp_01 28.2 s, chair_01 91.9 s
- Primo pezzo (in ordine): box_01 3.91 s, lamp_01 19.43 s, chair_01 31.93 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 138 s, di cui 6 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 50, 60, 63, 71, 71, 70; frame scartati 40
- fps a regime: mediana 72 (30-73); secondi sotto il 90% dell'obiettivo: 10 (8%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 70 (69-71); dopo le altre sul visore: mediana 72 (70-72); dopo quelle dalla cache: –; lontano dalle mesh: mediana 72 (30-73)
- Frame scartati (Stale) a regime: 460
- Tempo dell'app per frame (App): mediana 9.3 (1.4-675.8) ms
- Uso CPU / GPU: mediana 0.22 (0.08-0.50) / mediana 0.76 (0.25-1.00)
- Temperatura massima: 27 °C
- **Mentre il visore genera** (92 s): fps mediana 72 (60-73), tempo dell'app per frame mediana 9.7 (1.4-15.5) ms, uso CPU / GPU mediana 0.22 (0.08-0.30) / mediana 0.79 (0.43-1.00), memoria libera mediana 2026 (1890-2612) MB
- Quando non genera (38 s): fps mediana 72 (30-73), memoria libera mediana 1496 (1442-2813) MB
