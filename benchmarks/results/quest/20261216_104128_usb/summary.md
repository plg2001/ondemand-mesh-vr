# Sessione Quest: 20261216_104128_usb

- Etichetta: **quest 3**
- Collegamento: **cavo USB** (server http://127.0.0.1:8000)
- Durata: 5.8 min (dalle 10:42:53, orologio del PC)
- Orologio del visore - orologio del PC: +1.66 s (misurato con adb)
- Visore: Quest 2
- Codifica sull'Edge, mesh generate dal visore: 12

## Codifica sull'Edge, decodifica sul visore

- Decoder sul visore: meshinpainting, Sentis CPU, fp32, al più 4 ms per fotogramma; l'encoder resta sull'Edge
- Caricato in 2,1 s (654 MB) mentre l'app disegna; primo giro a vuoto 2,0 s
- Codifiche ricevute dall'Edge: 12 (0.3 MB l'una), mediana 0.04 (0.02-3.85) s ciascuna; l'Edge le aveva calcolate in mediana 5.6 (5.4-5.8) s
- fps mentre il visore genera: mediana 72

«Silenzio» = da quanto l'Edge non mandava più niente quando è stato dato per perso; «Turno» = attesa degli altri oggetti (il visore ne fa uno alla volta); «Ripresa» = prefill e token ricevuti, fino ai primi token nuovi.

| Oggetto | Token dall'Edge | Token del visore | Silenzio [s] | Turno [s] | Ripresa [s] | Resto [s] | Passaggio [ms] | Blocco massimo [ms] |
|---|---|---|---|---|---|---|---|---|
| box_01 | 0 | 43 | 0,0 | 0,0 | 4,7 | 1,5 | 111 | 10,3 |
| cylinder_01 | 0 | 360 | 0,0 | 0,0 | 1,7 | 13,7 | 111 | 12,9 |
| roundtable_01 | 0 | 333 | 0,0 | 0,0 | 1,7 | 13,5 | 112 | 13,3 |
| bench_01 | 0 | 591 | 0,0 | 0,0 | 2,1 | 27,4 | 125 | 16,0 |
| laptop_01 | 0 | 885 | 0,0 | 0,0 | 2,1 | 42,0 | 125 | 14,8 |
| lamp_01 | 0 | 223 | 0,0 | 0,0 | 2,1 | 10,1 | 125 | 15,7 |
| monitor_01 | 0 | 863 | 0,0 | 0,0 | 2,1 | 40,3 | 125 | 15,8 |
| bookcase_01 | 0 | 856 | 0,0 | 0,0 | 2,1 | 39,6 | 125 | 15,1 |
| trashcan_01 | 0 | 842 | 0,0 | 0,0 | 2,0 | 38,4 | 125 | 14,7 |
| table_01 | 0 | 350 | 0,0 | 0,0 | 2,1 | 16,0 | 125 | 15,1 |
| microwave_01 | 0 | 480 | 0,0 | 0,0 | 2,0 | 21,3 | 125 | 13,6 |
| chair_01 | 0 | 873 | 0,0 | 0,0 | 2,1 | 40,2 | 125 | 15,0 |

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): box_01 10.7 s (visore), cylinder_01 16.8 s (visore), roundtable_01 32.9 s (visore), bench_01 71.2 s (visore), laptop_01 86.3 s (visore), lamp_01 86.6 s (visore), monitor_01 95.8 s (visore), bookcase_01 137.1 s (visore), trashcan_01 88.6 s (visore), table_01 179.5 s (visore), microwave_01 26.4 s (visore), chair_01 65.2 s (visore)
- Primo pezzo (in ordine): box_01 9.45 s, cylinder_01 3.33 s, roundtable_01 19.59 s, bench_01 43.99 s, laptop_01 44.56 s, lamp_01 76.73 s, monitor_01 55.77 s, bookcase_01 97.75 s, trashcan_01 50.41 s, table_01 163.78 s, microwave_01 5.28 s, chair_01 25.29 s
- Dalla cache: mediana 0.7 (0.6-2.0) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 339 s, di cui 10 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 73, 65, 73, 64, 40, 72, 48, 70, 2; frame scartati 168
- fps a regime: mediana 72 (54-73); secondi sotto il 90% dell'obiettivo: 10 (3%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 70 (68-73); dopo le altre dall'Edge: mediana 72 (54-73); dopo quelle dalla cache: mediana 72 (67-73); lontano dalle mesh: mediana 72 (55-73)
- Frame scartati (Stale) a regime: 236
- Tempo dell'app per frame (App): mediana 5.9 (4.2-7.9) ms
- Uso CPU / GPU: mediana 0.77 (0.18-0.90) / mediana 0.53 (0.40-0.67)
- Temperatura massima: 25 °C
- **Mentre il visore genera** (325 s): fps mediana 72 (54-73), tempo dell'app per frame mediana 5.9 (4.2-7.9) ms, uso CPU / GPU mediana 0.77 (0.71-0.90) / mediana 0.52 (0.40-0.67), memoria libera mediana 2066 (1783-2090) MB
- Quando non genera (3 s): fps mediana 72 (72-72), memoria libera mediana 2060 (2060-2060) MB
