# Sessione Quest: 20261216_102209_wifi

- Etichetta: **quest 3**
- Collegamento: **Wi-Fi** (server http://192.168.1.74:8000)
- Durata: 7.0 min (dalle 10:23:35, orologio del PC)
- Orologio del visore - orologio del PC: -2.00 s (misurato con adb)
- **Attenzione**: la differenza tra gli orologi è cambiata durante la sessione (-1.70 s all'inizio, -2.31 s alla fine: un orologio è stato risincronizzato?). Gli abbinamenti tra righe del visore e del PC possono essere sbagliati: meglio ripetere la sessione.
- Visore: Quest 3S
- Codifica sull'Edge, mesh generate dal visore: 12

## Codifica sull'Edge, decodifica sul visore

- Decoder sul visore: meshinpainting, Sentis CPU, fp32, al più 4 ms per fotogramma; l'encoder resta sull'Edge
- Caricato in 2,6 s (654 MB) mentre l'app disegna; primo giro a vuoto 1,8 s
- Codifiche ricevute dall'Edge: 12 (0.3 MB l'una), mediana 0.07 (0.04-0.19) s ciascuna; l'Edge le aveva calcolate in mediana 5.7 (5.4-6.0) s
- fps mentre il visore genera: mediana 72

«Silenzio» = da quanto l'Edge non mandava più niente quando è stato dato per perso; «Turno» = attesa degli altri oggetti (il visore ne fa uno alla volta); «Ripresa» = prefill e token ricevuti, fino ai primi token nuovi.

| Oggetto | Token dall'Edge | Token del visore | Silenzio [s] | Turno [s] | Ripresa [s] | Resto [s] | Passaggio [ms] | Blocco massimo [ms] |
|---|---|---|---|---|---|---|---|---|
| bench_01 | 0 | 591 | 0,0 | 0,0 | 1,6 | 22,8 | 110 | 12,6 |
| laptop_01 | 0 | 885 | 0,0 | 0,0 | 1,6 | 37,0 | 111 | 11,3 |
| roundtable_01 | 0 | 333 | 0,0 | 0,0 | 1,6 | 11,9 | 98 | 12,6 |
| box_01 | 0 | 43 | 0,0 | 0,0 | 1,9 | 1,4 | 111 | 15,4 |
| cylinder_01 | 0 | 360 | 0,0 | 0,0 | 1,9 | 13,8 | 111 | 15,5 |
| chair_01 | 0 | 873 | 0,0 | 0,0 | 2,0 | 143,1 | 111 | 14,9 |
| lamp_01 | 0 | 223 | 0,0 | 0,0 | 1,7 | 9,3 | 112 | 12,0 |
| monitor_01 | 0 | 863 | 0,0 | 0,0 | 1,7 | 37,1 | 112 | 12,2 |
| bookcase_01 | 0 | 856 | 0,0 | 0,0 | 2,0 | 35,6 | 111 | 15,8 |
| trashcan_01 | 0 | 842 | 0,0 | 0,0 | 1,9 | 34,2 | 111 | 15,6 |
| table_01 | 0 | 350 | 0,0 | 0,0 | 1,9 | 13,9 | 111 | 15,4 |
| microwave_01 | 0 | 480 | 0,0 | 0,0 | 1,9 | 18,8 | 111 | 15,5 |

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): bench_01 26.4 s (visore), laptop_01 65.1 s (visore), roundtable_01 33.9 s (visore), box_01 84.0 s (visore), cylinder_01 15.8 s (visore), chair_01 147.1 s (visore), lamp_01 151.0 s (visore), monitor_01 62.7 s (visore), bookcase_01 226.8 s (visore), trashcan_01 108.7 s (visore), table_01 124.7 s (visore), microwave_01 35.4 s (visore)
- Primo pezzo (in ordine): bench_01 3.83 s, laptop_01 28.30 s, roundtable_01 22.28 s, box_01 82.81 s, cylinder_01 2.17 s, chair_01 4.30 s, lamp_01 141.94 s, monitor_01 25.84 s, bookcase_01 191.40 s, trashcan_01 74.79 s, table_01 111.01 s, microwave_01 16.79 s
- Dalla cache: mediana 0.7 (0.6-1.9) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 305 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 67; frame scartati 48
- fps a regime: mediana 72 (12-73); secondi sotto il 90% dell'obiettivo: 10 (3%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 69 (66-72); dopo le altre dall'Edge: mediana 72 (60-73); dopo quelle dalla cache: mediana 73 (12-73); lontano dalle mesh: mediana 72 (34-73)
- Frame scartati (Stale) a regime: 462
- Tempo dell'app per frame (App): mediana 3.2 (1.1-1418980360192.0) ms
- Uso CPU / GPU: mediana 0.74 (0.10-0.85) / mediana 0.36 (0.26-0.48)
- Temperatura massima: 31 °C
- **Mentre il visore genera** (291 s): fps mediana 72 (12-73), tempo dell'app per frame mediana 3.2 (2.4-1418980360192.0) ms, uso CPU / GPU mediana 0.74 (0.37-0.85) / mediana 0.36 (0.26-0.48), memoria libera mediana 3007 (2879-3382) MB
- Quando non genera (9 s): fps mediana 72 (34-73), memoria libera mediana 3382 (2983-3382) MB
