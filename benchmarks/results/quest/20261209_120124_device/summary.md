# Sessione Quest: 20261209_120124_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 6.3 min (dalle 12:01:25, orologio del PC)
- Orologio del visore - orologio del PC: +12.40 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 2; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshinpainting, Sentis GPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 300 s
- Caricamento: encoder 4.4 s (1209 MB); decoder e speculatore 3.7 s (654 MB); codifica degli schizzi mediana 7.5 (7.4-8.1) s ciascuno (12); pronto 100.5 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| lamp_01 | 1 | 223 | 82 | 2000 | 49.6 | 4.5 | 668 | 44 | mostrata | 0.39 | 51.6 |
| monitor_01 | 1 | 863 | 328 | 1886 | 198.0 | 4.4 | 683 | 143 | mostrata | 0.31 | 199.9 |

- Velocità: mediana 4.4 (4.4-4.5) token/s; memoria dell'app (RSS) mediana 642 (638-645) MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): lamp_01 151.5 s, monitor_01 351.5 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 283 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 33
- fps a regime: mediana 14 (4-72); secondi sotto il 90% dell'obiettivo: 279 (99%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 15 (15-15); dopo le altre sul visore: mediana 12 (12-12); dopo quelle dalla cache: –; lontano dalle mesh: mediana 14 (4-72)
- Frame scartati (Stale) a regime: 18325
- Tempo dell'app per frame (App): mediana 5.6 (0.0-482.3) ms
- Uso CPU / GPU: mediana 0.09 (0.04-0.53) / mediana 0.81 (0.24-0.95)
- Temperatura massima: 34 °C
- **Mentre il visore genera** (251 s): fps mediana 14 (6-23), tempo dell'app per frame mediana 5.6 (0.0-482.3) ms, uso CPU / GPU mediana 0.09 (0.04-0.28) / mediana 0.81 (0.25-0.95), memoria libera mediana 1846 (1443-1883) MB
- Quando non genera (29 s): fps mediana 14 (4-72), memoria libera mediana 1870 (1443-2883) MB
