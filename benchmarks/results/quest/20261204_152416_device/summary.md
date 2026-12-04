# Sessione Quest: 20261204_152416_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 3.6 min (dalle 15:24:16, orologio del PC)
- Orologio del visore - orologio del PC: +3.41 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 6; mesh dalla cache: 15

## Generazione sul visore (nessun server)

- meshinpainting, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 2000 s, solo box_01, chair_01, table_01, bookcase_01, lamp_01, bench_01
- Caricamento: encoder 3.7 s (1209 MB); decoder e speculatore 3.5 s (654 MB); codifica degli schizzi mediana 8.7 (8.5-10.3) s ciascuno (6); pronto 62.8 s dopo l'avvio

Un tentativo per riga (greedy: uno per oggetto, come sul server). F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| lamp_01 | 1 | 223 | 82 | 1773 | 8.6 | 25.8 | 110 | 44 | mostrata | 0.39 | 10.4 |
| bench_01 | 1 | 591 | 220 | 1762 | 23.7 | 25.0 | 110 | 113 | mostrata | 0.12 | 25.4 |
| box_01 | 1 | 43 | 14 | 1759 | 1.5 | 28.5 | 107 | 12 | mostrata | 0.35 | 3.3 |
| bookcase_01 | 1 | 856 | 321 | 1817 | 34.7 | 24.6 | 110 | 157 | mostrata | 0.06 | 36.5 |
| table_01 | 1 | 350 | 129 | 1769 | 13.8 | 25.4 | 110 | 70 | mostrata | 0.39 | 15.5 |
| chair_01 | 1 | 873 | 320 | 1776 | 34.9 | 25.0 | 111 | 186 | mostrata | 0.32 | 36.7 |

- Velocità: mediana 25.2 (24.6-28.5) token/s; memoria dell'app (RSS) mediana 1422 (1376-1445) MB

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): lamp_01 72.7 s, bench_01 98.2 s, box_01 22.3 s, bookcase_01 36.6 s, table_01 50.4 s, chair_01 44.5 s
- Dalla cache: mediana 0.7 (0.7-1.2) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 206 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 65
- fps a regime: mediana 19 (6-74); secondi sotto il 90% dell'obiettivo: 194 (95%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 18 (18-18); dopo le altre sul visore: mediana 19 (17-56); dopo quelle dalla cache: mediana 19 (16-73); lontano dalle mesh: mediana 19 (6-74)
- Frame scartati (Stale) a regime: 11778
- Tempo dell'app per frame (App): mediana 6.1 (0.0-17.3) ms
- Uso CPU / GPU: mediana 0.77 (0.17-0.84) / mediana 0.21 (0.11-0.66)
- Temperatura massima: 23 °C
- **Mentre il visore genera** (129 s): fps mediana 19 (6-41), tempo dell'app per frame mediana 6.2 (0.0-9.6) ms, uso CPU / GPU mediana 0.79 (0.23-0.84) / mediana 0.21 (0.11-0.35), memoria libera mediana 1986 (1604-2006) MB
- Quando non genera (73 s): fps mediana 25 (13-74), memoria libera mediana 1612 (1604-2620) MB
