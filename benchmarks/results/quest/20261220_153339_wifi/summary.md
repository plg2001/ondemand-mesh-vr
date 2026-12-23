# Sessione Quest: 20261220_153339_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.34:8000)
- Durata: 3.9 min (dalle 15:33:52, orologio del PC)
- Orologio del visore - orologio del PC: +19.22 s (misurato con adb)
- Server su un altro PC: MeshAnything V2 su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +18.32 s
- Visore: Quest 2
- Richieste all'Edge: 6; mesh dalla cache: 10

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | mediana 195 (117-208) | mediana 149 (74-349) |
| Caricamento del .glb, ms | mediana 0 (0-0) | mediana 0 (0-0) |
| Server, ms | mediana 59908 (41582-60004) | mediana 16837 (7154-39837) |
| Totale, ms | mediana 60118 (41741-60201) | mediana 17191 (7229-39988) |
| Primo pezzo della mesh, ms | mediana 152 (139-222) | mediana 196 (126-306) |

Provenienza delle richieste secondo il server: 6 da 127.0.0.1 (tunnel SSH da questo PC).

## Mesh generate e accuratezza (dal server)

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |
|---|---|---|---|---|---|---|---|
| lamp_01 | meshanything | 1306 | 41.6 | 0.71 | 0.65 | 0.79 | 0.00019 |
| monitor_01 | meshanything | 689 | 16.8 | 0.49 | 0.64 | 0.39 | 0.00069 |
| bookcase_01 | meshanything | 1094 | 39.8 | 0.23 | 0.48 | 0.15 | 0.02227 |
| trashcan_01 | meshanything | 1798 | 59.9 | 0.69 | 0.77 | 0.63 | 0.00130 |
| roundtable_01 | meshanything | 1668 | 60.0 | 0.53 | 0.81 | 0.39 | 0.00150 |
| box_01 | meshanything | 340 | 7.2 | 0.70 | 0.60 | 0.85 | 0.00101 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 52 (37-151) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): lamp_01 42.3 s, monitor_01 59.5 s, bookcase_01 99.6 s, trashcan_01 116.6 s, roundtable_01 100.0 s, box_01 107.2 s
- Primo pezzo (in ordine): lamp_01 0.22 s, monitor_01 42.64 s, bookcase_01 59.78 s, trashcan_01 56.60 s, roundtable_01 39.90 s, box_01 100.13 s
- Dalla cache: mediana 1.1 (1.1-2.9) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 232 s, di cui 4 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 69, 71, 72, 65; frame scartati 16
- fps a regime: mediana 72 (47-73); secondi sotto il 90% dell'obiettivo: 1 (0%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 60 (47-72); dopo le altre dall'Edge: mediana 72 (72-72); dopo quelle dalla cache: mediana 72 (72-73); lontano dalle mesh: mediana 72 (69-72)
- Frame scartati (Stale) a regime: 26
- Tempo dell'app per frame (App): mediana 7.5 (6.7-8.5) ms
- Uso CPU / GPU: mediana 0.23 (0.18-0.51) / mediana 0.64 (0.38-0.69)
- Temperatura massima: 27 °C
