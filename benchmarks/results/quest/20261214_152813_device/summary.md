# Sessione Quest: 20261214_152813_device

- Collegamento: **nessuno: il modello gira sul visore**
- Durata: 2.5 min (dalle 15:28:14, orologio del PC)
- Orologio del visore - orologio del PC: +12.73 s (misurato con adb)
- Visore: Quest 2
- Mesh generate sul visore: 0; mesh dalla cache: 0

## Generazione sul visore (nessun server)

- meshinpainting, Sentis CPU, pesi del decoder in fp32, encoder sul visore, all'avvio (poi liberato), decodifica greedy, speculatore sì, limite 4000 token, rinuncia dopo 300 s
- Caricamento: encoder 3.4 s (1209 MB); codifica degli schizzi mediana 16.7 (14.6-33.2) s ciascuno (7)

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 22 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 59
- fps a regime: mediana 1 (1-73); secondi sotto il 90% dell'obiettivo: 16 (76%)
- fps nei 2 s dopo la prima mesh sul visore: –; dopo le altre sul visore: –; dopo quelle dalla cache: –; lontano dalle mesh: mediana 1 (1-73)
- Frame scartati (Stale) a regime: 823
- Tempo dell'app per frame (App): mediana 113.1 (1.1-595.1) ms
- Uso CPU / GPU: mediana 0.37 (0.11-0.41) / mediana 0.08 (0.07-0.58)
- Temperatura massima: 26 °C
