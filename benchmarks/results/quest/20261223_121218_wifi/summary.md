# Sessione Quest: 20261223_121218_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.36:8000)
- Durata: 2.5 min (dalle 12:12:29, orologio del PC)
- Orologio del visore - orologio del PC: +21.63 s (misurato con adb)
- Server su un altro PC: MeshPad su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +21.43 s
- Visore: Quest 2
- App: 2 thread di lavoro, core 4-6
- Codifica sull'Edge, mesh generate dal visore: 3

## Codifica sull'Edge, decodifica sul visore

- Decoder sul visore: meshpad, Sentis CPU, fp32, al più 4 ms per fotogramma; l'encoder resta sull'Edge
- Caricato in 5,5 s (1350 MB) mentre l'app disegna; primo giro a vuoto 6,2 s
- Codifiche ricevute dall'Edge: 3 (0.4 MB l'una), mediana 0.20 (0.16-0.42) s ciascuna; l'Edge le aveva calcolate in mediana 0.0 (0.0-0.1) s
- fps mentre il visore genera: mediana 71

«Silenzio» = da quanto l'Edge non mandava più niente quando è stato dato per perso; «Turno» = attesa degli altri oggetti (il visore ne fa uno alla volta); «Ripresa» = prefill e token ricevuti, fino ai primi token nuovi.

| Oggetto | Token dall'Edge | Token del visore | Silenzio [s] | Turno [s] | Ripresa [s] | Resto [s] | Passaggio [ms] | Blocco massimo [ms] |
|---|---|---|---|---|---|---|---|---|
| cylinder_01 | 0 | 216 | 0,0 | 0,0 | 5,6 | 17,7 | 236 | 14,5 |
| box_01 | 0 | 202 | 0,0 | 0,0 | 6,0 | 17,3 | 238 | 8,5 |
| bench_01 | 0 | 899 | 0,0 | 0,0 | 6,2 | 85,4 | 264 | 11,7 |

## Dall'ingresso in vista alla mesh

Tutti gli oggetti, anche senza guardarli: per ognuno il tempo parte dall'apertura della stanza e comprende l'attesa degli oggetti generati prima.

- Dall'Edge (in ordine): cylinder_01 23.4 s (visore), box_01 46.7 s (visore), bench_01 138.4 s (visore)
- Primo pezzo (in ordine): cylinder_01 6.14 s, box_01 29.92 s, bench_01 53.45 s
- Dalla cache: – ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 150 s, di cui 0 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- fps a regime: mediana 71 (37-73); secondi sotto il 90% dell'obiettivo: 25 (17%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 67 (63-71); dopo le altre dall'Edge: mediana 73 (69-73); dopo quelle dalla cache: –; lontano dalle mesh: mediana 71 (37-73)
- Frame scartati (Stale) a regime: 962
- Tempo dell'app per frame (App): mediana 5.6 (1.0-6.8) ms
- Uso CPU / GPU: mediana 0.82 (0.21-0.88) / mediana 0.50 (0.17-0.55)
- Temperatura massima: 30 °C
- **Mentre il visore genera** (138 s): fps mediana 71 (37-73), tempo dell'app per frame mediana 5.6 (4.6-6.8) ms, uso CPU / GPU mediana 0.82 (0.21-0.88) / mediana 0.50 (0.25-0.55), memoria libera mediana 1213 (859-2794) MB
- Quando non genera (10 s): fps mediana 48 (38-72), memoria libera mediana 2794 (2794-2794) MB
