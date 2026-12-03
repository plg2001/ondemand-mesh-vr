# Sessione Quest: 20261202_112536_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.11:8000)
- Durata: 2.7 min (dalle 11:26:03, orologio del PC)
- Orologio del visore - orologio del PC: +1.75 s (misurato con adb)
- Visore: Quest 2
- Richieste all'Edge: 6; mesh dalla cache: 10

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 106 | mediana 58 (22-79) |
| Caricamento del .glb, ms | 28 | mediana 28 (28-29) |
| Server, ms | 42150 | mediana 15337 (4536-35818) |
| Totale, ms | 42285 | mediana 15388 (4624-35926) |

Provenienza delle richieste secondo il server: 6 da 192.168.1.8 (Wi-Fi).

## Mesh generate e accuratezza (dal server)

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |
|---|---|---|---|---|---|---|---|
| chair_01 | meshinpainting | 127 | 42.2 | 0.27 | 0.31 | 0.24 | 0.00172 |
| table_01 | meshinpainting | 20 | 10.1 | 0.20 | 0.25 | 0.17 | 0.04088 |
| box_01 | meshinpainting | 12 | 4.5 | 0.60 | 0.59 | 0.61 | 0.00025 |
| bench_01 | meshinpainting | 36 | 35.8 | 0.08 | 0.12 | 0.06 | 0.01840 |
| lamp_01 | meshinpainting | 44 | 15.3 | 0.44 | 0.65 | 0.34 | 0.00051 |
| bookcase_01 | meshinpainting | 28 | 20.6 | 0.08 | 0.10 | 0.07 | 0.00915 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 156 (53-498) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): chair_01 60.7 s, table_01 55.9 s, box_01 13.5 s, bench_01 49.0 s, lamp_01 33.1 s, bookcase_01 32.8 s
- Dalla cache: mediana 15.9 (15.2-16.3) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 159 s, di cui 1 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 1; frame scartati 28
- fps a regime: mediana 72 (36-73); secondi sotto il 90% dell'obiettivo: 2 (1%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 54 (36-72); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-73); lontano dalle mesh: mediana 72 (60-72)
- Frame scartati (Stale) a regime: 63
- Tempo dell'app per frame (App): mediana 5.8 (1.1-7.2) ms
- Uso CPU / GPU: mediana 0.20 (0.10-0.29) / mediana 0.52 (0.24-0.64)
- Temperatura massima: 35 °C
