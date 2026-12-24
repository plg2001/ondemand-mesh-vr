# Sessione Quest: 20261223_143203_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 2.0 min (dalle 14:32:06, orologio del PC)
- Orologio del visore - orologio del PC: +21.88 s (misurato con adb)
- Visore: Quest 2
- App: 2 thread di lavoro, core 4-6
- Mesh generate sul visore: 3; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshinpainting, kernel nostri GPU, pesi del decoder in fp16, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 300 s, solo box_01, chair_01, lamp_01
- Caricamento: encoder 7.7 s (1208 MB); decoder e speculatore 5.0 s (330 MB); codifica degli schizzi mediana 5.4 (5.4-7.8) s ciascuno (3); pronto 43.7 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| lamp_01 | 1 | 223 | 82 | 2672 | 7.0 | 31.7 | 84 | 44 | mostrata | 0.39 | 9.7 |
| chair_01 | 1 | 873 | 320 | 1529 | 25.9 | 33.6 | 83 | 186 | mostrata | 0.32 | 27.5 |
| box_01 | 1 | 43 | 14 | 2162 | 0.7 | 57.9 | 48 | 12 | mostrata | 0.35 | 2.9 |

- Velocità: mediana 33.6 (31.7-57.9) token/s; memoria dell'app (RSS) mediana 547 (546-547) MB

## Dall'ingresso in vista alla mesh

Tutti gli oggetti, anche senza guardarli: per ognuno il tempo parte dall'apertura della stanza e comprende l'attesa degli oggetti generati prima.

- Sul visore (in ordine): lamp_01 9.7 s, chair_01 37.2 s, box_01 40.2 s
- Primo pezzo (in ordine): lamp_01 2.98 s, chair_01 11.41 s, box_01 39.56 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 113 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 73; frame scartati 67
- fps a regime: mediana 72 (26-73); secondi sotto il 90% dell'obiettivo: 12 (11%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 70 (68-72); dopo le altre sul visore: mediana 69 (67-70); dopo quelle dalla cache: –; lontano dalle mesh: mediana 72 (26-73)
- Frame scartati (Stale) a regime: 531
- Tempo dell'app per frame (App): mediana 7.9 (0.0-257.9) ms
- Uso CPU / GPU: mediana 0.22 (0.03-0.46) / mediana 0.71 (0.23-0.99)
- Temperatura massima: 27 °C
- **Mentre il visore genera** (40 s): fps mediana 72 (57-72), tempo dell'app per frame mediana 11.4 (2.4-16.5) ms, uso CPU / GPU mediana 0.22 (0.18-0.28) / mediana 0.91 (0.32-0.99), memoria libera mediana 2565 (2544-2923) MB
- Quando non genera (69 s): fps mediana 72 (27-73), memoria libera mediana 2610 (1828-2970) MB
