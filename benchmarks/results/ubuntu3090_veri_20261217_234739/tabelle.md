# Tabelle: NVIDIA GeForce RTX 3090 (ubuntu3090_veri_20261217_234739)

## Riassunto per modello

| Modello | Ingresso | Oggetti ok | Totale mediana [s] | Totale min [s] | Totale max [s] | Token mediana | Token/s mediana | Passo mediana [ms] | Triangoli mediana | F-score medio | Al limite di token | VRAM picco [GB] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshAnything V2 | punti | 12/12 | 4.9 | 1.4 | 57.8 | 1036 | 227.9 | 4 | 203 | 0.66 | 1 | – |
| MeshInPainting (punti) | punti | 12/12 | 2.1 | 0.5 | 69.6 | 502 | 273.7 | 10 | 26 | 0.20 | 3 | – |

- Oggetti ok = oggetti con una mesh sul totale di quelli provati; le altre colonne sono calcolate solo su quelli. Tutti i modelli sono provati sugli stessi dodici oggetti: per il confronto tra punti e schizzi vedi 'Punti contro schizzi' e le tabelle per oggetto.

## Punti contro schizzi (stessi dodici oggetti)

| Ingresso | Modelli | Totale mediana [s] | Token/s mediana | Triangoli mediana | F-score medio |
|---|---|---|---|---|---|
| punti | MeshAnything V2, MeshInPainting (punti) | 2.7 | 228.6 | 66 | 0.43 |

- Statistiche su tutte le coppie modello-oggetto: i dodici oggetti della scena sono gli stessi per tutti i modelli.

## Tempo totale per oggetto [s]

| Oggetto | MeshAnything V2 (punti) | MeshInPainting (punti) |
|---|---|---|
| scatola | 1.6 | 1.2 |
| sedia | 28.4 | 4.1 |
| tavolo | 2.7 | 1.7 |
| libreria | 5.7 | 2.0 |
| lampada | 1.4 | 2.4 |
| panca | 5.8 | 69.6 |
| cilindro | 57.8 | 69.1 |
| microonde | 5.5 | 1.9 |
| cestino | 6.8 | 2.3 |
| monitor | 2.7 | 0.9 |
| portatile | 1.6 | 0.5 |
| tavolo tondo | 4.4 | 68.7 |
| mediana | 4.9 | 2.1 |

- Modelli a punti: tempo del server; schizzi: tempo della generazione. Righe vuote = oggetto non provato da quel modello.

## F-score per oggetto

| Oggetto | MeshAnything V2 (punti) | MeshInPainting (punti) |
|---|---|---|
| scatola | 0.82 | 0.11 |
| sedia | 0.67 | 0.18 |
| tavolo | 0.70 | 0.16 |
| libreria | 0.79 | 0.20 |
| lampada | 0.90 | 0.25 |
| panca | 0.60 | 0.06 |
| cilindro | 0.18 | 0.15 |
| microonde | 0.56 | 0.29 |
| cestino | 0.80 | 0.20 |
| monitor | 0.74 | 0.27 |
| portatile | 0.74 | 0.50 |
| tavolo tondo | 0.43 | 0.07 |
| mediana | 0.72 | 0.19 |

- F-score all'1% della diagonale contro la mesh originale.

## Token al secondo per oggetto

| Oggetto | MeshAnything V2 (punti) | MeshInPainting (punti) |
|---|---|---|
| scatola | 224.4 | 273.3 |
| sedia | 216.6 | 279.7 |
| tavolo | 228.7 | 277.7 |
| libreria | 229.4 | 274.1 |
| lampada | 227.5 | 268.2 |
| panca | 228.3 | 160.6 |
| cilindro | 185.3 | 159.3 |
| microonde | 228.3 | 284.8 |
| cestino | 233.8 | 266.3 |
| monitor | 226.2 | 284.5 |
| portatile | 225.3 | 286.7 |
| tavolo tondo | 228.6 | 160.6 |
| mediana | 227.9 | 273.7 |

- Passi del decoder al secondo durante il decoding.

## Triangoli per oggetto

| Oggetto | MeshAnything V2 (punti) | MeshInPainting (punti) |
|---|---|---|
| scatola | 52 | 9 |
| sedia | 1311 | 68 |
| tavolo | 140 | 46 |
| libreria | 312 | 11 |
| lampada | 64 | 15 |
| panca | 330 | 15 |
| cilindro | 1654 | 9 |
| microonde | 222 | 111 |
| cestino | 302 | 30 |
| monitor | 101 | 48 |
| portatile | 58 | 22 |
| tavolo tondo | 184 | 101 |
| mediana | 203 | 26 |

- Triangoli della mesh finale.

## MeshAnything V2: oggetti sulle righe

| Oggetto | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passi | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo | Chamfer-L2 | VRAM picco [GB] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| scatola | ok | 0.06 | 0.04 | 1.3 | 288 | 288 | 4.5 | 224.4 | 1.6 | 52 | 0.82 | 0.80 | 0.84 | 0.00012 | – |
| sedia | ok | 0.00 | 0.01 | 26.4 | 5713 | 5713 | 4.6 | 216.6 | 28.4 | 1311 | 0.67 | 0.59 | 0.78 | 0.00048 | – |
| tavolo | ok | 0.00 | 0.01 | 2.4 | 560 | 560 | 4.4 | 228.7 | 2.7 | 140 | 0.70 | 0.60 | 0.83 | 0.00022 | – |
| libreria | ok | 0.00 | 0.01 | 5.3 | 1205 | 1205 | 4.4 | 229.4 | 5.7 | 312 | 0.79 | 0.77 | 0.81 | 0.00014 | – |
| lampada | ok | 0.00 | 0.01 | 1.2 | 276 | 276 | 4.4 | 227.5 | 1.4 | 64 | 0.90 | 0.93 | 0.87 | 0.00011 | – |
| panca | ok | 0.00 | 0.01 | 5.4 | 1226 | 1226 | 4.4 | 228.3 | 5.8 | 330 | 0.60 | 0.52 | 0.71 | 0.00036 | – |
| cilindro | ok (limite token) | 0.00 | 0.01 | 54.4 | 10082 | 10082 | 5.4 | 185.3 | 57.8 | 1654 | 0.18 | 0.13 | 0.27 | 0.00243 | – |
| microonde | ok | 0.01 | 0.01 | 5.0 | 1149 | 1149 | 4.4 | 228.3 | 5.5 | 222 | 0.56 | 0.60 | 0.52 | 0.00066 | – |
| cestino | ok | 0.00 | 0.01 | 6.2 | 1461 | 1461 | 4.3 | 233.8 | 6.8 | 302 | 0.80 | 0.75 | 0.86 | 0.00035 | – |
| monitor | ok | 0.00 | 0.01 | 2.5 | 555 | 555 | 4.4 | 226.2 | 2.7 | 101 | 0.74 | 0.81 | 0.69 | 0.00013 | – |
| portatile | ok | 0.00 | 0.01 | 1.5 | 327 | 327 | 4.4 | 225.3 | 1.6 | 58 | 0.74 | 0.73 | 0.75 | 0.00014 | – |
| tavolo tondo | ok | 0.00 | 0.01 | 4.0 | 922 | 922 | 4.4 | 228.6 | 4.4 | 184 | 0.43 | 0.31 | 0.68 | 0.00023 | – |
| mediana |  | 0.00 | 0.01 | 4.5 | 1036 | 1036 | 4.4 | 227.9 | 4.9 | 203 | 0.72 | 0.67 | 0.76 | 0.00022 | – |

- Ingresso: nuvola di 8192 punti sulla superficie con le normali vere. GPU NVIDIA GeForce RTX 3090, precisione fp16-full.
- Totale = tempo del server (encoder + prefill + decoding + controllo di qualità).
- Passi = passaggi del decoder; Passo = decoding / passi; Token/s = token / decoding (con lo speculatore un passo produce più token, quindi i token sono più dei passi). Limite token = sequenza fermata a 10083 token: mesh incompleta. F-score all'1% della diagonale.

## MeshInPainting (punti): oggetti sulle righe

| Oggetto | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passi | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo | Chamfer-L2 | VRAM picco [GB] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| scatola | ok | 0.08 | 0.04 | 0.8 | 221 | 85 | 9.5 | 273.3 | 1.2 | 9 | 0.11 | 0.17 | 0.08 | 0.02698 | – |
| sedia | ok | 0.01 | 0.01 | 3.6 | 1017 | 385 | 9.4 | 279.7 | 4.1 | 68 | 0.18 | 0.23 | 0.15 | 0.00476 | – |
| tavolo | ok | 0.01 | 0.01 | 1.4 | 382 | 142 | 9.7 | 277.7 | 1.7 | 46 | 0.16 | 0.18 | 0.14 | 0.01729 | – |
| libreria | ok | 0.01 | 0.01 | 1.7 | 466 | 174 | 9.8 | 274.1 | 2.0 | 11 | 0.20 | 0.47 | 0.13 | 0.00985 | – |
| lampada | ok | 0.01 | 0.01 | 2.2 | 578 | 224 | 9.6 | 268.2 | 2.4 | 15 | 0.25 | 0.62 | 0.16 | 0.00210 | – |
| panca | ok (limite token) | 0.01 | 0.01 | 62.8 | 10081 | 4022 | 15.6 | 160.6 | 69.6 | 15 | 0.06 | 0.45 | 0.03 | 0.06482 | – |
| cilindro | ok (limite token) | 0.01 | 0.01 | 63.3 | 10081 | 4049 | 15.6 | 159.3 | 69.1 | 9 | 0.15 | 0.15 | 0.14 | 0.02377 | – |
| microonde | ok | 0.01 | 0.01 | 1.7 | 479 | 173 | 9.7 | 284.8 | 1.9 | 111 | 0.29 | 0.32 | 0.27 | 0.00186 | – |
| cestino | ok | 0.01 | 0.01 | 2.0 | 524 | 204 | 9.6 | 266.3 | 2.3 | 30 | 0.20 | 0.23 | 0.17 | 0.00820 | – |
| monitor | ok | 0.01 | 0.01 | 0.7 | 206 | 74 | 9.8 | 284.5 | 0.9 | 48 | 0.27 | 0.27 | 0.28 | 0.00175 | – |
| portatile | ok | 0.01 | 0.01 | 0.4 | 119 | 43 | 9.7 | 286.7 | 0.5 | 22 | 0.50 | 0.52 | 0.47 | 0.00049 | – |
| tavolo tondo | ok (limite token) | 0.01 | 0.01 | 62.8 | 10081 | 3957 | 15.9 | 160.6 | 68.7 | 101 | 0.07 | 0.08 | 0.07 | 0.03613 | – |
| mediana |  | 0.01 | 0.01 | 1.8 | 502 | 189 | 9.7 | 273.7 | 2.1 | 26 | 0.19 | 0.25 | 0.14 | 0.00903 | – |

- Ingresso: nuvola di 8192 punti sulla superficie con le normali vere. GPU NVIDIA GeForce RTX 3090, precisione fp16-full.
- Totale = tempo del server (encoder + prefill + decoding + controllo di qualità).
- Passi = passaggi del decoder; Passo = decoding / passi; Token/s = token / decoding (con lo speculatore un passo produce più token, quindi i token sono più dei passi). Limite token = sequenza fermata a 10083 token: mesh incompleta. F-score all'1% della diagonale.
