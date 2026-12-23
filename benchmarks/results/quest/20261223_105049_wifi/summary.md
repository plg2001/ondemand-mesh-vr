# Sessione Quest: 20261223_105049_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.36:8000)
- Durata: 0.9 min (dalle 10:50:58, orologio del PC)
- Orologio del visore - orologio del PC: +21.48 s (misurato con adb)
- Server su un altro PC: MeshPad su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +21.41 s
- Visore: Quest 2
- Codifica sull'Edge, mesh generate dal visore: 0

## Codifica sull'Edge, decodifica sul visore

- Decoder sul visore: meshpad, Sentis CPU, fp32, al più 4 ms per fotogramma; l'encoder resta sull'Edge
- Caricato in 5,9 s (1350 MB) mentre l'app disegna; primo giro a vuoto 10,6 s
- Codifiche ricevute dall'Edge: 3 (0.4 MB l'una), mediana 0.26 (0.10-0.37) s ciascuna; l'Edge le aveva calcolate in mediana 0.0 (0.0-0.1) s
- Il visore non ha generato nessuna mesh.

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 43 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 43; frame scartati 29
- fps a regime: mediana 20 (1-72); secondi sotto il 90% dell'obiettivo: 35 (83%)
- fps nei 2 s dopo la prima mesh dall'Edge: –; dopo le altre dall'Edge: –; dopo quelle dalla cache: –; lontano dalle mesh: mediana 20 (1-72)
- Frame scartati (Stale) a regime: 1796
- Tempo dell'app per frame (App): mediana 6.2 (0.0-9.6) ms
- Uso CPU / GPU: mediana 0.43 (0.17-0.49) / mediana 0.21 (0.12-0.49)
- Temperatura massima: 26 °C
