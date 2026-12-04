# Sessione Quest: 20261203_174056_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 6.6 min (dalle 17:40:56, orologio del PC)
- Orologio del visore - orologio del PC: +2.07 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 2; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshinpainting, Sentis GPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 2000 s, solo box_01, chair_01, table_01, bookcase_01, lamp_01, bench_01
- Caricamento: encoder 7.7 s (1209 MB); decoder e speculatore 3.2 s (654 MB); codifica degli schizzi mediana 7.5 (7.3-7.7) s ciascuno (6); pronto 56.7 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| lamp_01 | 1 | 223 | 82 | 1977 | 49.8 | 4.5 | 670 | 44 | mostrata | 0.39 | 51.8 |
| bench_01 | 1 | 591 | 220 | 1881 | 137.1 | 4.3 | 684 | 113 | mostrata | 0.12 | 139.0 |

- Velocità: mediana 4.4 (4.3-4.5) token/s; memoria dell'app (RSS) mediana 729 (728-730) MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): lamp_01 85.1 s, bench_01 224.2 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 352 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 73; frame scartati 67
- fps a regime: mediana 14 (4-72); secondi sotto il 90% dell'obiettivo: 348 (99%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 11 (11-11); dopo le altre sul visore: mediana 12 (12-12); dopo quelle dalla cache: –; lontano dalle mesh: mediana 14 (4-72)
- Frame scartati (Stale) a regime: 22956
- Tempo dell'app per frame (App): mediana 6.8 (0.0-578.3) ms
- Uso CPU / GPU: mediana 0.08 (0.02-0.40) / mediana 0.81 (0.16-0.95)
- Temperatura massima: 33 °C
- **Mentre il visore genera** (191 s): fps mediana 14 (6-20), tempo dell'app per frame mediana 6.4 (0.0-578.3) ms, uso CPU / GPU mediana 0.09 (0.02-0.34) / mediana 0.81 (0.23-0.95), memoria libera mediana 1362 (1297-1389) MB
- Quando non genera (157 s): fps mediana 13 (4-72), memoria libera mediana 1295 (1083-2419) MB
