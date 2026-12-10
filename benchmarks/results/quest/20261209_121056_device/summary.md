# Sessione Quest: 20261209_121056_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 5.4 min (dalle 12:10:58, orologio del PC)
- Orologio del visore - orologio del PC: +12.42 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 3; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshpad, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), speculatore sì, limite 4000 token, rinuncia dopo 300 s
- Caricamento: encoder 4.0 s (1210 MB); decoder e speculatore 4.6 s (1350 MB); codifica degli schizzi mediana 8.9 (8.8-9.1) s ciascuno (12); pronto 116.3 s dopo l'avvio

Un tentativo per riga (una sequenza che non si decodifica viene ricampionata con il seme successivo, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| lamp_01 | 1 | 241 | 92 | 6063 | 25.7 | 9.4 | 292 | 38 | mostrata | 0.61 | 31.8 |
| laptop_01 | 1 | 435 | 164 | 6048 | 46.4 | 9.4 | 292 | 77 | mostrata | 0.60 | 52.5 |
| monitor_01 | 1 | 542 | 201 | 6050 | 58.5 | 9.3 | 299 | 108 | mostrata | 0.38 | 64.5 |

- Velocità: mediana 9.4 (9.3-9.4) token/s; memoria dell'app (RSS) mediana 2293 (2171-2294) MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): lamp_01 147.5 s, laptop_01 200.0 s, monitor_01 264.7 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 310 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 74; frame scartati 61
- fps a regime: mediana 13 (5-72); secondi sotto il 90% dell'obiettivo: 306 (99%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 11 (11-11); dopo le altre sul visore: mediana 10 (10-10); dopo quelle dalla cache: –; lontano dalle mesh: mediana 13 (5-72)
- Frame scartati (Stale) a regime: 18254
- Tempo dell'app per frame (App): mediana 6.1 (0.0-91.2) ms
- Uso CPU / GPU: mediana 0.93 (0.14-0.98) / mediana 0.21 (0.09-0.50)
- Temperatura massima: 37 °C
- **Mentre il visore genera** (140 s): fps mediana 11 (5-15), tempo dell'app per frame mediana 6.3 (0.0-91.2) ms, uso CPU / GPU mediana 0.92 (0.33-0.96) / mediana 0.15 (0.09-0.17), memoria libera mediana 1315 (1182-1408) MB
- Quando non genera (166 s): fps mediana 28 (7-72), memoria libera mediana 1753 (1187-2781) MB
