# Sessione Quest: 20261214_161942_wifi

- Etichetta: **test endoding sull edge e decoding sul visore**
- Collegamento: **Wi-Fi** (server http://192.168.1.16:8000)
- Durata: 5.6 min (dalle 16:20:24, orologio del PC)
- Orologio del visore - orologio del PC: +12.83 s (misurato con adb)
- Visore: Quest 2
- Codifica sull'Edge, mesh generate dal visore: 11

## Codifica sull'Edge, decodifica sul visore

- Decoder sul visore: meshinpainting, Sentis CPU, fp32, al più 4 ms per fotogramma; l'encoder resta sull'Edge
- Caricato in 3,4 s (654 MB) mentre l'app disegna; primo giro a vuoto 1,8 s
- Codifiche ricevute dall'Edge: 12 (0.3 MB l'una), mediana 0.04 (0.03-0.07) s ciascuna; l'Edge le aveva calcolate in mediana 1.8 (1.8-2.1) s
- fps mentre il visore genera: mediana 72

«Silenzio» = da quanto l'Edge non mandava più niente quando è stato dato per perso; «Turno» = attesa degli altri oggetti (il visore ne fa uno alla volta); «Ripresa» = prefill e token ricevuti, fino ai primi token nuovi.

| Oggetto | Token dall'Edge | Token del visore | Silenzio [s] | Turno [s] | Ripresa [s] | Resto [s] | Passaggio [ms] | Blocco massimo [ms] |
|---|---|---|---|---|---|---|---|---|
| chair_01 | 0 | 873 | 0,0 | 0,0 | 1,6 | 35,5 | 111 | 13,5 |
| cylinder_01 | 0 | 360 | 0,0 | 0,0 | 2,1 | 16,0 | 125 | 16,1 |
| microwave_01 | 0 | 480 | 0,0 | 0,0 | 2,0 | 21,5 | 125 | 15,8 |
| table_01 | 0 | 350 | 0,0 | 0,0 | 2,0 | 16,2 | 125 | 15,3 |
| trashcan_01 | 0 | 842 | 0,0 | 0,0 | 2,1 | 38,9 | 125 | 13,9 |
| box_01 | 0 | 43 | 0,0 | 0,0 | 2,0 | 1,7 | 126 | 15,6 |
| roundtable_01 | 0 | 333 | 0,0 | 0,0 | 2,0 | 15,1 | 125 | 16,2 |
| bookcase_01 | 0 | 856 | 0,0 | 0,0 | 2,1 | 39,7 | 125 | 15,7 |
| monitor_01 | 0 | 863 | 0,0 | 0,0 | 2,1 | 41,5 | 125 | 15,4 |
| lamp_01 | 0 | 223 | 0,0 | 0,0 | 2,0 | 10,2 | 125 | 15,6 |
| laptop_01 | 0 | 885 | 0,0 | 0,0 | 2,0 | 42,3 | 125 | 15,9 |

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): chair_01 41.9 s (visore), cylinder_01 60.1 s (visore), microwave_01 23.5 s (visore), table_01 41.7 s (visore), trashcan_01 58.4 s (visore), box_01 3.7 s (visore), roundtable_01 20.8 s (visore), bookcase_01 51.3 s (visore), monitor_01 86.8 s (visore), lamp_01 20.2 s (visore), laptop_01 64.3 s (visore)
- Primo pezzo (in ordine): chair_01 6.72 s, cylinder_01 44.38 s, microwave_01 2.30 s, table_01 25.82 s, trashcan_01 19.73 s, box_01 2.32 s, roundtable_01 6.06 s, bookcase_01 11.83 s, monitor_01 45.52 s, lamp_01 10.26 s, laptop_01 22.27 s
- Dalla cache: mediana 0.8 (0.7-2.1) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 333 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1, 73; frame scartati 60
- fps a regime: mediana 72 (27-73); secondi sotto il 90% dell'obiettivo: 13 (4%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 66 (60-72); dopo le altre dall'Edge: mediana 72 (57-73); dopo quelle dalla cache: mediana 72 (71-73); lontano dalle mesh: mediana 72 (27-73)
- Frame scartati (Stale) a regime: 347
- Tempo dell'app per frame (App): mediana 6.1 (1.1-7.6) ms
- Uso CPU / GPU: mediana 0.76 (0.09-0.86) / mediana 0.53 (0.25-0.63)
- Temperatura massima: 32 °C
- **Mentre il visore genera** (300 s): fps mediana 72 (52-73), tempo dell'app per frame mediana 6.1 (4.9-7.6) ms, uso CPU / GPU mediana 0.76 (0.16-0.86) / mediana 0.54 (0.44-0.63), memoria libera mediana 2067 (2053-2555) MB
- Quando non genera (25 s): fps mediana 72 (27-72), memoria libera mediana 2077 (2066-2555) MB
