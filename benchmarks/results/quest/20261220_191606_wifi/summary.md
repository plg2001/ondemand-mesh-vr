# Sessione Quest: 20261220_191606_wifi

- Collegamento: **Wi-Fi** (server http://192.168.1.34:8000)
- Durata: 2.2 min (dalle 19:16:21, orologio del PC)
- Orologio del visore - orologio del PC: +19.63 s (misurato con adb)
- Server su un altro PC: FastMesh su NVIDIA GeForce RTX 3090; orologio del server - orologio del PC: +18.40 s
- Visore: Quest 2
- Richieste all'Edge: 12; mesh dalla cache: 19

## Tempi per richiesta (misurati dall'app)

Prima richiesta di ogni avvio dell'app (pausa > 60 s) separata dalle altre.

| Misura | Prima richiesta | Richieste successive |
|---|---|---|
| Rete (andata e ritorno - server), ms | 6938 | mediana 3527 (849-7031) |
| Caricamento del .glb, ms | 36 | mediana 25 (21-27) |
| Server, ms | 6947 | mediana 6683 (2551-8037) |
| Totale, ms | 13935 | mediana 10220 (3983-15097) |
| Primo pezzo della mesh, ms | 212 | mediana 1812 (113-5656) |

Provenienza delle richieste secondo il server: 5 senza riga del server; 7 da 127.0.0.1 (tunnel SSH da questo PC).

## Mesh generate e accuratezza (dal server)

Accuratezza rispetto alla mesh originale (nuvola densa di `build_scene.py`): F-score all'1% della diagonale, precisione (la mesh non inventa), richiamo (non dimentica), Chamfer-L2.

| Oggetto | Modello | Triangoli | Server [s] | F-score | Precisione | Richiamo | Chamfer-L2 |
|---|---|---|---|---|---|---|---|
| lamp_01 | fastmesh | 20865 | 6.9 | 0.69 | 0.67 | 0.71 | 0.00019 |
| laptop_01 | fastmesh | 7623 | 8.0 | 0.46 | 0.54 | 0.40 | 0.00041 |
| monitor_01 | fastmesh | 8062 | 7.7 | 0.73 | 0.79 | 0.68 | 0.00020 |
| bookcase_01 | fastmesh | 10681 | 3.8 | 0.65 | 0.65 | 0.65 | 0.00020 |
| trashcan_01 | fastmesh | 2684 | 4.0 | 0.58 | 0.60 | 0.56 | 0.00024 |
| table_01 | fastmesh | 13189 | 8.0 | 0.60 | 0.63 | 0.59 | 0.00067 |
| chair_01 | fastmesh | 4121 | 4.3 | 0.67 | 0.71 | 0.64 | 0.00029 |
| microwave_01 | fastmesh | 6344 | 8.0 | 0.25 | 0.26 | 0.24 | 0.00107 |
| bench_01 | fastmesh | 8028 | 7.0 | 0.62 | 0.66 | 0.59 | 0.00026 |
| roundtable_01 | fastmesh | 8471 | 6.7 | 0.72 | 0.67 | 0.77 | 0.00019 |
| box_01 | fastmesh | 1812 | 2.6 | 0.62 | 0.61 | 0.62 | 0.00025 |
| cylinder_01 | fastmesh | 1929 | 3.1 | 0.41 | 0.42 | 0.40 | 0.00031 |

Il calcolo dell'accuratezza è compreso nel tempo del server: mediana 45 (40-53) ms per mesh (da togliere per la latenza della sola ricostruzione).

## Dall'ingresso in vista alla mesh

- Dall'Edge (in ordine): lamp_01 14.4 s, laptop_01 29.5 s, monitor_01 40.6 s, bookcase_01 50.9 s, trashcan_01 19.4 s, table_01 41.9 s, chair_01 8.0 s, microwave_01 19.4 s, bench_01 8.4 s, roundtable_01 20.3 s, box_01 26.4 s, cylinder_01 4.0 s
- Primo pezzo (in ordine): lamp_01 0.21 s, laptop_01 20.08 s, monitor_01 31.04 s, bookcase_01 42.47 s, trashcan_01 14.37 s, table_01 29.07 s, chair_01 2.68 s, microwave_01 9.26 s, bench_01 0.16 s, roundtable_01 10.32 s, box_01 23.28 s, cylinder_01 0.11 s
- Dalla cache: mediana 16.1 (13.4-30.8) ms

## Frame rate (VrApi, un campione al secondo)

- Obiettivo 72 fps; campioni: 133 s, di cui 2 di avvio dell'app (fino al primo secondo a regime), riportati a parte ed esclusi dal resto
- Avvio: fps 72, 72; frame scartati 5
- fps a regime: mediana 72 (58-73); secondi sotto il 90% dell'obiettivo: 1 (1%)
- fps nei 2 s dopo la prima mesh dall'Edge: mediana 64 (58-71); dopo le altre dall'Edge: mediana 72 (70-72); dopo quelle dalla cache: mediana 72 (69-73); lontano dalle mesh: mediana 72 (68-72)
- Frame scartati (Stale) a regime: 76
- Tempo dell'app per frame (App): mediana 8.6 (6.8-14.4) ms
- Uso CPU / GPU: mediana 0.21 (0.15-0.32) / mediana 0.70 (0.42-0.84)
- Temperatura massima: 29 °C
