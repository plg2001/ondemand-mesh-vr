# Sessione Quest: 20261204_161423_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 23.1 min (dalle 16:14:23, orologio del PC)
- Orologio del visore - orologio del PC: +3.52 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 6; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- fastmesh, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), ingresso: le nuvole degli oggetti (normali e 8192 punti come il server), vertici campionati (temperatura 1,2, top-k 100, top-p 0,9), poi rifinitura e facce, limite 4000 token, rinuncia dopo 2000 s, solo box_01, chair_01, table_01, bookcase_01, lamp_01, bench_01
- Caricamento: due encoder 7.4 s (690 MB); decoder, rifinitura e rete delle facce 10.2 s (2137 MB); normali, punti e codifica delle nuvole mediana 9.5 (8.6-10.6) s ciascuno (6); di cui normali mediana 74 (70-91) ms; pronto 75.6 s dopo l'avvio

Un tentativo per oggetto, come sul server. F-score calcolato su questo PC dalla mesh scaricata dal visore, come fa il server.

| Oggetto | Tentativo | Token | Passi | Prefill [ms] | Decodifica [s] | Token/s | Passo [ms] (mediana) | Triangoli | Esito | F-score | Totale [s] |
|---|---|---|---|---|---|---|---|---|---|---|---|
| box_01 | 1 | 421 | 420 | 5600 | 76.3 | 5.5 | 181 | 1623 | mostrata | 0.52 | 96.8 |
| bench_01 | 1 | 1154 | 1153 | 5457 | 211.9 | 5.5 | 182 | 6661 | mostrata | 0.59 | 243.8 |
| lamp_01 | 1 | 1257 | 1256 | 5526 | 232.2 | 5.4 | 182 | 22247 | mostrata | 0.65 | 271.1 |
| bookcase_01 | 1 | 473 | 472 | 6243 | 84.9 | 5.6 | 180 | 5335 | mostrata | 0.66 | 107.5 |
| chair_01 | 1 | 1042 | 1041 | 5405 | 193.0 | 5.4 | 182 | 5570 | mostrata | 0.68 | 228.8 |
| table_01 | 1 | 1514 | 1513 | 5935 | 291.4 | 5.2 | 194 | 11061 | mostrata | 0.58 | 342.4 |

- Velocità: mediana 5.4 (5.2-5.6) token/s; memoria dell'app (RSS) mediana 3262 (2438-3588) MB
- FastMesh dopo il decoder: mediana 980 (349-1420) vertici generati, rifinitura mediana 9219 (4720-13298) ms, rete delle facce e triangoli mediana 18985 (10111-31416) ms

## Dall'ingresso in vista alla mesh

- Sul visore (in ordine): box_01 171.8 s, bench_01 415.7 s, lamp_01 686.9 s, bookcase_01 794.4 s, chair_01 1023.3 s, table_01 1365.8 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 1357 s, di cui 15 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 8, 31, 19, 19, 16, 15, 16, 16, 13, 17, 31, 30, 17, 17, 12; frame scartati 859
- fps a regime: mediana 6 (1-72); secondi sotto il 90% dell'obiettivo: 1334 (99%)
- fps nei 2 s dopo la prima mesh sul visore: mediana 54 (54-54); dopo le altre sul visore: mediana 8 (5-71); dopo quelle dalla cache: –; lontano dalle mesh: mediana 6 (1-72)
- Frame scartati (Stale) a regime: 93286
- Tempo dell'app per frame (App): mediana 8.5 (0.0-18446744027136.0) ms
- Uso CPU / GPU: mediana 0.92 (0.15-1.00) / mediana 0.14 (0.10-0.56)
- Temperatura massima: 22 °C
- **Mentre il visore genera** (1273 s): fps mediana 6 (1-57), tempo dell'app per frame mediana 8.5 (0.0-18446744027136.0) ms, uso CPU / GPU mediana 0.92 (0.29-1.00) / mediana 0.14 (0.10-0.48), memoria libera mediana 184 (0-782) MB
- Quando non genera (67 s): fps mediana 22 (5-72), memoria libera mediana 782 (0-2619) MB
