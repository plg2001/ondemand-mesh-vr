# Sessione Quest: 20261130_113012_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 6.1 min (dalle 11:30:12, orologio del PC)
- Orologio del visore - orologio del PC: +19.17 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 1; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshanything, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), ingresso: le nuvole degli oggetti (normali e 8192 punti come il server), decodifica greedy, limite 4000 token, rinuncia dopo 2000 s, solo box_01
- Caricamento: encoder 4.9 s (343 MB); decoder 4.7 s (1195 MB); normali, punti e codifica delle nuvole 4.0 s ciascuno (1); di cui normali 125 ms; pronto 14.4 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| box_01 | 1 | 1441 | 1440 | 5370 | 256.2 | 5.6 | 180 | 340 | mostrata | 0.70 | 261.6 |

- Velocità: 5.6 token/s; memoria dell'app (RSS) 2360 MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): box_01 261.6 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 344 s, di cui 0 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- fps a regime: mediana 6 (5-73); secondi sotto il 90% dell'obiettivo: 272 (79%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 56 (41-72); dopo le altre sul visore: –; dopo quelle dalla cache: –; lontano dalle mesh: mediana 6 (5-73)
- Frame scartati (Stale) a regime: 19326
- Tempo dell'app per frame (App): mediana 7.2 (0.0-31.2) ms
- Uso CPU / GPU: mediana 0.93 (0.10-0.96) / mediana 0.14 (0.09-0.60)
- Temperatura massima: 28 °C
- **Mentre il visore genera** (260 s): fps mediana 6 (5-71), tempo dell'app per frame mediana 7.4 (3.4-31.2) ms, uso CPU / GPU mediana 0.93 (0.23-0.96) / mediana 0.14 (0.09-0.54), memoria libera mediana 1127 (1089-1795) MB
- Quando non genera (82 s): fps mediana 72 (6-73), memoria libera mediana 1133 (1129-3034) MB
