# Tabelle: NVIDIA GeForce RTX 3090 (rtx3090_paper_20261218_104917)

## Oggetto: scatola

| Modello | Ingresso | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshAnything V2 | punti | ok | 0.06 | 0.04 | 6.7 | 1440 | 4.6 | 216.5 | 8.1 | 340 | 0.70 | 0.60 | 0.85 |
| FastMesh | punti | ok | 0.06 | 0.04 | 2.1 | 476 | 4.5 | 221.8 | 3.4 | 1812 | 0.62 | 0.61 | 0.62 |
| MeshInPainting (punti) | punti | ok | 0.08 | 0.04 | 0.6 | 151 | 10.2 | 259.3 | 1.6 | 17 | 0.44 | 0.38 | 0.51 |
| MeshPad | schizzo | ok | 0.01 | 0.01 | 0.3 | 132 | 7.2 | 377.3 | 0.6 | 28 | 0.72 | 0.68 | 0.72 |
| MeshInPainting (schizzo) | schizzo | ok | 0.04 | 0.04 | 0.1 | 42 | 10.3 | 286.5 | 0.3 | 12 | 0.36 | 0.35 | 0.37 |

- Totale = tempo del server (modelli a punti) o della generazione (schizzi). Token/s = token / decoding. Limite token = sequenza fermata a 10083 token, mesh incompleta. F-score all'1% della diagonale.

## Oggetto: sedia

| Modello | Ingresso | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshAnything V2 | punti | ok (limite token) | 0.00 | 0.01 | 55.8 | 10082 | 5.5 | 180.8 | 59.3 | 2072 | 0.49 | 0.51 | 0.47 |
| FastMesh | punti | ok | 0.00 | 0.01 | 3.6 | 807 | 4.5 | 223.8 | 4.3 | 4121 | 0.67 | 0.71 | 0.64 |
| MeshInPainting (punti) | punti | ok | 0.01 | 0.01 | 4.6 | 1172 | 10.1 | 254.7 | 5.2 | 50 | 0.14 | 0.20 | 0.11 |
| MeshPad | schizzo | ok | 0.01 | 0.01 | 2.5 | 1027 | 7.1 | 408.1 | 3.0 | 213 | 0.66 | 0.67 | 0.64 |
| MeshInPainting (schizzo) | schizzo | ok | 0.01 | 0.01 | 3.2 | 872 | 10.3 | 270.2 | 3.6 | 184 | 0.32 | 0.33 | 0.32 |

- Totale = tempo del server (modelli a punti) o della generazione (schizzi). Token/s = token / decoding. Limite token = sequenza fermata a 10083 token, mesh incompleta. F-score all'1% della diagonale.

## Oggetto: tavolo

| Modello | Ingresso | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshAnything V2 | punti | ok (limite token) | 0.00 | 0.01 | 55.4 | 10082 | 5.5 | 181.9 | 59.0 | 1814 | 0.35 | 0.43 | 0.29 |
| FastMesh | punti | ok | 0.00 | 0.01 | 6.9 | 1513 | 4.6 | 219.0 | 8.0 | 13189 | 0.60 | 0.63 | 0.59 |
| MeshInPainting (punti) | punti | ok | 0.01 | 0.01 | 2.5 | 631 | 10.1 | 254.4 | 2.9 | 39 | 0.32 | 0.50 | 0.23 |
| MeshPad | schizzo | ok | 0.01 | 0.01 | 1.6 | 655 | 7.1 | 400.1 | 1.9 | 110 | 0.51 | 0.69 | 0.42 |
| MeshInPainting (schizzo) | schizzo | ok | 0.01 | 0.01 | 1.3 | 349 | 10.3 | 268.8 | 1.5 | 70 | 0.40 | 0.42 | 0.37 |

- Totale = tempo del server (modelli a punti) o della generazione (schizzi). Token/s = token / decoding. Limite token = sequenza fermata a 10083 token, mesh incompleta. F-score all'1% della diagonale.

## Oggetto: libreria

| Modello | Ingresso | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshAnything V2 | punti | ok | 0.00 | 0.01 | 36.8 | 7305 | 5.0 | 198.3 | 39.6 | 1094 | 0.23 | 0.48 | 0.15 |
| FastMesh | punti | ok | 0.00 | 0.01 | 3.3 | 733 | 4.5 | 220.4 | 3.9 | 10681 | 0.65 | 0.65 | 0.65 |
| MeshInPainting (punti) | punti | ok | 0.01 | 0.01 | 4.9 | 1217 | 10.1 | 249.6 | 5.6 | 13 | 0.02 | 0.10 | 0.01 |
| MeshPad | schizzo | ok | 0.01 | 0.01 | 2.8 | 1111 | 7.1 | 402.5 | 3.2 | 193 | 0.41 | 0.53 | 0.34 |
| MeshInPainting (schizzo) | schizzo | ok | 0.01 | 0.01 | 3.2 | 855 | 10.2 | 265.2 | 3.6 | 38 | 0.13 | 0.23 | 0.09 |

- Totale = tempo del server (modelli a punti) o della generazione (schizzi). Token/s = token / decoding. Limite token = sequenza fermata a 10083 token, mesh incompleta. F-score all'1% della diagonale.

## Oggetto: lampada

| Modello | Ingresso | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshAnything V2 | punti | ok | 0.00 | 0.01 | 38.7 | 7607 | 5.1 | 196.5 | 41.5 | 1306 | 0.71 | 0.65 | 0.79 |
| FastMesh | punti | ok | 0.00 | 0.01 | 5.8 | 1274 | 4.6 | 219.3 | 6.8 | 20865 | 0.69 | 0.67 | 0.71 |
| MeshInPainting (punti) | punti | ok | 0.01 | 0.01 | 0.9 | 221 | 10.1 | 256.7 | 1.1 | 20 | 0.43 | 0.66 | 0.31 |
| MeshPad | schizzo | ok | 0.01 | 0.01 | 0.6 | 222 | 7.1 | 391.2 | 0.7 | 34 | 0.63 | 0.97 | 0.47 |
| MeshInPainting (schizzo) | schizzo | ok | 0.01 | 0.01 | 0.8 | 222 | 10.1 | 271.5 | 0.9 | 44 | 0.50 | 0.70 | 0.39 |

- Totale = tempo del server (modelli a punti) o della generazione (schizzi). Token/s = token / decoding. Limite token = sequenza fermata a 10083 token, mesh incompleta. F-score all'1% della diagonale.

## Oggetto: panca

| Modello | Ingresso | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshAnything V2 | punti | ok | 0.00 | 0.01 | 55.1 | 9995 | 5.5 | 181.4 | 58.7 | 2126 | 0.38 | 0.48 | 0.32 |
| FastMesh | punti | ok | 0.00 | 0.01 | 6.1 | 1329 | 4.6 | 219.3 | 7.0 | 8028 | 0.62 | 0.66 | 0.59 |
| MeshInPainting (punti) | punti | ok (limite token) | 0.01 | 0.01 | 63.8 | 10081 | 15.8 | 158.1 | 70.5 | 97 | 0.08 | 0.10 | 0.06 |
| MeshPad | schizzo | ok | 0.01 | 0.01 | 2.5 | 1009 | 7.1 | 402.8 | 3.0 | 205 | 0.67 | 0.66 | 0.70 |
| MeshInPainting (schizzo) | schizzo | ok | 0.01 | 0.01 | 2.2 | 590 | 10.2 | 269.4 | 2.4 | 113 | 0.10 | 0.11 | 0.10 |

- Totale = tempo del server (modelli a punti) o della generazione (schizzi). Token/s = token / decoding. Limite token = sequenza fermata a 10083 token, mesh incompleta. F-score all'1% della diagonale.

## Oggetto: cilindro

| Modello | Ingresso | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshAnything V2 | punti | ok (limite token) | 0.00 | 0.01 | 55.3 | 10082 | 5.5 | 182.2 | 59.0 | 2214 | 0.63 | 0.75 | 0.54 |
| FastMesh | punti | ok | 0.00 | 0.01 | 2.7 | 583 | 4.6 | 218.8 | 3.2 | 1929 | 0.41 | 0.42 | 0.40 |
| MeshInPainting (punti) | punti | ok | 0.01 | 0.01 | 1.1 | 302 | 10.1 | 262.8 | 1.5 | 15 | 0.08 | 0.09 | 0.07 |
| MeshPad | schizzo | ok | 0.01 | 0.01 | 0.6 | 229 | 7.1 | 399.3 | 0.7 | 46 | 0.31 | 0.35 | 0.28 |
| MeshInPainting (schizzo) | schizzo | ok | 0.01 | 0.01 | 1.3 | 359 | 10.2 | 281.1 | 1.4 | 92 | 0.23 | 0.25 | 0.21 |

- Totale = tempo del server (modelli a punti) o della generazione (schizzi). Token/s = token / decoding. Limite token = sequenza fermata a 10083 token, mesh incompleta. F-score all'1% della diagonale.

## Oggetto: microonde

| Modello | Ingresso | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshAnything V2 | punti | ok (limite token) | 0.00 | 0.01 | 55.7 | 10082 | 5.5 | 181.0 | 59.3 | 1474 | 0.28 | 0.25 | 0.31 |
| FastMesh | punti | ok | 0.00 | 0.01 | 6.9 | 1513 | 4.5 | 220.2 | 8.1 | 6344 | 0.25 | 0.26 | 0.24 |
| MeshInPainting (punti) | punti | ok | 0.01 | 0.01 | 0.9 | 227 | 10.3 | 259.3 | 1.1 | 18 | 0.01 | 0.06 | 0.00 |
| MeshPad | schizzo | 2/3 ok | 0.01 | 0.01 | 1.7 | 679 | 7.1 | 402.2 | 2.0 | 117 | 0.18 | 0.35 | 0.13 |
| MeshInPainting (schizzo) | schizzo | ok | 0.01 | 0.01 | 1.7 | 479 | 10.2 | 275.8 | 1.9 | 110 | 0.24 | 0.32 | 0.19 |

- Totale = tempo del server (modelli a punti) o della generazione (schizzi). Token/s = token / decoding. Limite token = sequenza fermata a 10083 token, mesh incompleta. F-score all'1% della diagonale.

## Oggetto: cestino

| Modello | Ingresso | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshAnything V2 | punti | ok (limite token) | 0.00 | 0.01 | 54.5 | 10082 | 5.4 | 185.1 | 58.0 | 1798 | 0.69 | 0.77 | 0.63 |
| FastMesh | punti | ok | 0.00 | 0.01 | 3.3 | 736 | 4.6 | 219.7 | 4.0 | 2684 | 0.58 | 0.60 | 0.56 |
| MeshInPainting (punti) | punti | ok (limite token) | 0.01 | 0.01 | 63.6 | 10081 | 15.8 | 158.6 | 70.3 | 55 | 0.05 | 0.05 | 0.05 |
| MeshPad | schizzo | ok | 0.01 | 0.01 | 1.5 | 590 | 7.1 | 397.7 | 1.8 | 81 | 0.35 | 0.43 | 0.30 |
| MeshInPainting (schizzo) | schizzo | ok | 0.01 | 0.01 | 46.8 | 8348 | 12.3 | 178.3 | 51.3 | 76 | 0.02 | 0.04 | 0.02 |

- Totale = tempo del server (modelli a punti) o della generazione (schizzi). Token/s = token / decoding. Limite token = sequenza fermata a 10083 token, mesh incompleta. F-score all'1% della diagonale.

## Oggetto: monitor

| Modello | Ingresso | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshAnything V2 | punti | ok | 0.00 | 0.01 | 15.7 | 3372 | 4.7 | 214.6 | 17.0 | 689 | 0.49 | 0.64 | 0.39 |
| FastMesh | punti | ok | 0.00 | 0.01 | 6.7 | 1457 | 4.6 | 219.0 | 7.7 | 8062 | 0.73 | 0.79 | 0.68 |
| MeshInPainting (punti) | punti | ok (limite token) | 0.01 | 0.01 | 64.0 | 10081 | 15.8 | 157.6 | 70.2 | 50 | 0.01 | 0.04 | 0.01 |
| MeshPad | schizzo | ok | 0.01 | 0.01 | 1.0 | 412 | 7.1 | 401.5 | 1.2 | 34 | 0.44 | 0.52 | 0.38 |
| MeshInPainting (schizzo) | schizzo | ok | 0.01 | 0.01 | 3.3 | 862 | 10.2 | 263.2 | 3.8 | 78 | 0.31 | 0.34 | 0.29 |

- Totale = tempo del server (modelli a punti) o della generazione (schizzi). Token/s = token / decoding. Limite token = sequenza fermata a 10083 token, mesh incompleta. F-score all'1% della diagonale.

## Oggetto: portatile

| Modello | Ingresso | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshAnything V2 | punti | ok | 0.00 | 0.01 | 33.3 | 6874 | 4.8 | 206.7 | 36.5 | 1089 | 0.03 | 0.05 | 0.02 |
| FastMesh | punti | ok | 0.00 | 0.01 | 6.8 | 1513 | 4.5 | 221.0 | 8.0 | 7623 | 0.46 | 0.54 | 0.40 |
| MeshInPainting (punti) | punti | ok | 0.01 | 0.01 | 0.5 | 139 | 10.1 | 271.1 | 0.7 | 26 | 0.09 | 0.14 | 0.07 |
| MeshPad | schizzo | ok | 0.01 | 0.01 | 0.9 | 373 | 7.1 | 399.5 | 1.1 | 68 | 0.28 | 0.34 | 0.24 |
| MeshInPainting (schizzo) | schizzo | ok | 0.01 | 0.01 | 2.8 | 740 | 10.2 | 262.0 | 3.1 | 57 | 0.30 | 0.37 | 0.25 |

- Totale = tempo del server (modelli a punti) o della generazione (schizzi). Token/s = token / decoding. Limite token = sequenza fermata a 10083 token, mesh incompleta. F-score all'1% della diagonale.

## Oggetto: tavolo tondo

| Modello | Ingresso | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshAnything V2 | punti | ok (limite token) | 0.00 | 0.01 | 55.8 | 10082 | 5.5 | 180.7 | 59.4 | 1668 | 0.53 | 0.81 | 0.39 |
| FastMesh | punti | ok | 0.00 | 0.01 | 5.8 | 1270 | 4.6 | 219.7 | 6.8 | 8471 | 0.72 | 0.67 | 0.77 |
| MeshInPainting (punti) | punti | ok | 0.01 | 0.01 | 1.3 | 326 | 10.0 | 258.3 | 1.7 | 22 | 0.01 | 0.04 | 0.00 |
| MeshPad | schizzo | ok | 0.01 | 0.01 | 3.5 | 1378 | 7.1 | 398.9 | 4.1 | 235 | 0.61 | 0.59 | 0.72 |
| MeshInPainting (schizzo) | schizzo | ok | 0.01 | 0.01 | 1.2 | 332 | 10.2 | 275.6 | 1.4 | 76 | 0.26 | 0.27 | 0.25 |

- Totale = tempo del server (modelli a punti) o della generazione (schizzi). Token/s = token / decoding. Limite token = sequenza fermata a 10083 token, mesh incompleta. F-score all'1% della diagonale.

## Riassunto per modello

| Modello | Ingresso | Oggetti ok | Totale mediana [s] | Totale min [s] | Totale max [s] | Token mediana | Token/s mediana | Passo mediana [ms] | Triangoli mediana | F-score medio | Al limite di token | VRAM picco [GB] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshAnything V2 | punti | 12/12 | 58.3 | 8.1 | 59.4 | 10038 | 183.6 | 5 | 1571 | 0.46 | 6 | – |
| FastMesh | punti | 12/12 | 6.8 | 3.2 | 8.1 | 1272 | 219.7 | 5 | 7826 | 0.58 | 0 | – |
| MeshInPainting (punti) | punti | 12/12 | 2.3 | 0.7 | 70.5 | 478 | 255.7 | 10 | 24 | 0.14 | 3 | – |
| MeshPad | schizzo | 12/12 | 1.8 | 0.6 | 4.1 | 622 | 399.8 | 7 | 96 | 0.48 | 0 | 2.18 |
| MeshInPainting (schizzo) | schizzo | 12/12 | 2.2 | 0.3 | 51.3 | 534 | 269.8 | 10 | 76 | 0.26 | 0 | 2.11 |

- Oggetti ok = oggetti con una mesh sul totale di quelli provati; le altre colonne sono calcolate solo su quelli. Tutti i modelli sono provati sugli stessi dodici oggetti: per il confronto tra punti e schizzi vedi 'Punti contro schizzi' e le tabelle per oggetto.

## Punti contro schizzi (stessi dodici oggetti)

| Ingresso | Modelli | Totale mediana [s] | Token/s mediana | Triangoli mediana | F-score medio |
|---|---|---|---|---|---|
| punti | MeshAnything V2, FastMesh, MeshInPainting (punti) | 7.9 | 219.2 | 1571 | 0.39 |
| schizzo | MeshPad, MeshInPainting (schizzo) | 1.9 | 331.9 | 77 | 0.37 |

- Statistiche su tutte le coppie modello-oggetto: i dodici oggetti della scena sono gli stessi per tutti i modelli.

## Tempo totale per oggetto [s]

| Oggetto | MeshAnything V2 (punti) | FastMesh (punti) | MeshInPainting (punti) | MeshPad (schizzo) | MeshInPainting (schizzo) |
|---|---|---|---|---|---|
| scatola | 8.1 | 3.4 | 1.6 | 0.6 | 0.3 |
| sedia | 59.3 | 4.3 | 5.2 | 3.0 | 3.6 |
| tavolo | 59.0 | 8.0 | 2.9 | 1.9 | 1.5 |
| libreria | 39.6 | 3.9 | 5.6 | 3.2 | 3.6 |
| lampada | 41.5 | 6.8 | 1.1 | 0.7 | 0.9 |
| panca | 58.7 | 7.0 | 70.5 | 3.0 | 2.4 |
| cilindro | 59.0 | 3.2 | 1.5 | 0.7 | 1.4 |
| microonde | 59.3 | 8.1 | 1.1 | 2.0 | 1.9 |
| cestino | 58.0 | 4.0 | 70.3 | 1.8 | 51.3 |
| monitor | 17.0 | 7.7 | 70.2 | 1.2 | 3.8 |
| portatile | 36.5 | 8.0 | 0.7 | 1.1 | 3.1 |
| tavolo tondo | 59.4 | 6.8 | 1.7 | 4.1 | 1.4 |
| mediana | 58.3 | 6.8 | 2.3 | 1.8 | 2.2 |

- Modelli a punti: tempo del server; schizzi: tempo della generazione. Righe vuote = oggetto non provato da quel modello.

## F-score per oggetto

| Oggetto | MeshAnything V2 (punti) | FastMesh (punti) | MeshInPainting (punti) | MeshPad (schizzo) | MeshInPainting (schizzo) |
|---|---|---|---|---|---|
| scatola | 0.70 | 0.62 | 0.44 | 0.72 | 0.36 |
| sedia | 0.49 | 0.67 | 0.14 | 0.66 | 0.32 |
| tavolo | 0.35 | 0.60 | 0.32 | 0.51 | 0.40 |
| libreria | 0.23 | 0.65 | 0.02 | 0.41 | 0.13 |
| lampada | 0.71 | 0.69 | 0.43 | 0.63 | 0.50 |
| panca | 0.38 | 0.62 | 0.08 | 0.67 | 0.10 |
| cilindro | 0.63 | 0.41 | 0.08 | 0.31 | 0.23 |
| microonde | 0.28 | 0.25 | 0.01 | 0.18 | 0.24 |
| cestino | 0.69 | 0.58 | 0.05 | 0.35 | 0.02 |
| monitor | 0.49 | 0.73 | 0.01 | 0.44 | 0.31 |
| portatile | 0.03 | 0.46 | 0.09 | 0.28 | 0.30 |
| tavolo tondo | 0.53 | 0.72 | 0.01 | 0.61 | 0.26 |
| mediana | 0.49 | 0.62 | 0.08 | 0.48 | 0.28 |

- F-score all'1% della diagonale contro la mesh originale.

## Token al secondo per oggetto

| Oggetto | MeshAnything V2 (punti) | FastMesh (punti) | MeshInPainting (punti) | MeshPad (schizzo) | MeshInPainting (schizzo) |
|---|---|---|---|---|---|
| scatola | 216.5 | 221.8 | 259.3 | 377.3 | 286.5 |
| sedia | 180.8 | 223.8 | 254.7 | 408.1 | 270.2 |
| tavolo | 181.9 | 219.0 | 254.4 | 400.1 | 268.8 |
| libreria | 198.3 | 220.4 | 249.6 | 402.5 | 265.2 |
| lampada | 196.5 | 219.3 | 256.7 | 391.2 | 271.5 |
| panca | 181.4 | 219.3 | 158.1 | 402.8 | 269.4 |
| cilindro | 182.2 | 218.8 | 262.8 | 399.3 | 281.1 |
| microonde | 181.0 | 220.2 | 259.3 | 402.2 | 275.8 |
| cestino | 185.1 | 219.7 | 158.6 | 397.7 | 178.3 |
| monitor | 214.6 | 219.0 | 157.6 | 401.5 | 263.2 |
| portatile | 206.7 | 221.0 | 271.1 | 399.5 | 262.0 |
| tavolo tondo | 180.7 | 219.7 | 258.3 | 398.9 | 275.6 |
| mediana | 183.6 | 219.7 | 255.7 | 399.8 | 269.8 |

- Passi del decoder al secondo durante il decoding.

## Triangoli per oggetto

| Oggetto | MeshAnything V2 (punti) | FastMesh (punti) | MeshInPainting (punti) | MeshPad (schizzo) | MeshInPainting (schizzo) |
|---|---|---|---|---|---|
| scatola | 340 | 1812 | 17 | 28 | 12 |
| sedia | 2072 | 4121 | 50 | 213 | 184 |
| tavolo | 1814 | 13189 | 39 | 110 | 70 |
| libreria | 1094 | 10681 | 13 | 193 | 38 |
| lampada | 1306 | 20865 | 20 | 34 | 44 |
| panca | 2126 | 8028 | 97 | 205 | 113 |
| cilindro | 2214 | 1929 | 15 | 46 | 92 |
| microonde | 1474 | 6344 | 18 | 117 | 110 |
| cestino | 1798 | 2684 | 55 | 81 | 76 |
| monitor | 689 | 8062 | 50 | 34 | 78 |
| portatile | 1089 | 7623 | 26 | 68 | 57 |
| tavolo tondo | 1668 | 8471 | 22 | 235 | 76 |
| mediana | 1571 | 7826 | 24 | 96 | 76 |

- Triangoli della mesh finale.

## MeshInPainting da schizzo: GPU di prima contro questa

| Oggetto | Encoding NVIDIA GeForce GT 1030 [s] | Encoding NVIDIA GeForce RTX 3090 [s] | Decoding NVIDIA GeForce GT 1030 [s] | Decoding NVIDIA GeForce RTX 3090 [s] | Totale NVIDIA GeForce GT 1030 [s] | Totale NVIDIA GeForce RTX 3090 [s] | Accelerazione | F-score prima | F-score ora |
|---|---|---|---|---|---|---|---|---|---|
| scatola | 2.32 | 0.04 | 1.0 | 0.1 | 5.2 | 0.3 | 15.2 | 0.36 | 0.36 |
| sedia | 1.81 | 0.01 | 24.1 | 3.2 | 28.0 | 3.6 | 7.8 | 0.32 | 0.32 |
| tavolo | 1.81 | 0.01 | 8.5 | 1.3 | 11.1 | 1.5 | 7.7 | 0.40 | 0.40 |
| libreria | 1.75 | 0.01 | 29.2 | 3.2 | 33.2 | 3.6 | 9.3 | 0.13 | 0.13 |
| lampada | 1.77 | 0.01 | 5.4 | 0.8 | 8.0 | 0.9 | 8.7 | 0.50 | 0.50 |
| panca | 1.85 | 0.01 | 15.0 | 2.2 | 18.2 | 2.4 | 7.4 | 0.10 | 0.10 |

- Accelerazione = totale di prima / totale di ora. Stessi oggetti, stesse impostazioni (greedy con speculatore); sulla GT 1030 l'encoder RADIO girava in CPU.

## MeshAnything V2: oggetti sulle righe

| Oggetto | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passi | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo | Chamfer-L2 | VRAM picco [GB] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| scatola | ok | 0.06 | 0.04 | 6.7 | 1440 | 1440 | 4.6 | 216.5 | 8.1 | 340 | 0.70 | 0.60 | 0.85 | 0.00101 | – |
| sedia | ok (limite token) | 0.00 | 0.01 | 55.8 | 10082 | 10082 | 5.5 | 180.8 | 59.3 | 2072 | 0.49 | 0.51 | 0.47 | 0.00112 | – |
| tavolo | ok (limite token) | 0.00 | 0.01 | 55.4 | 10082 | 10082 | 5.5 | 181.9 | 59.0 | 1814 | 0.35 | 0.43 | 0.29 | 0.00402 | – |
| libreria | ok | 0.00 | 0.01 | 36.8 | 7305 | 7305 | 5.0 | 198.3 | 39.6 | 1094 | 0.23 | 0.48 | 0.15 | 0.02227 | – |
| lampada | ok | 0.00 | 0.01 | 38.7 | 7607 | 7607 | 5.1 | 196.5 | 41.5 | 1306 | 0.71 | 0.65 | 0.79 | 0.00019 | – |
| panca | ok | 0.00 | 0.01 | 55.1 | 9995 | 9995 | 5.5 | 181.4 | 58.7 | 2126 | 0.38 | 0.48 | 0.32 | 0.00540 | – |
| cilindro | ok (limite token) | 0.00 | 0.01 | 55.3 | 10082 | 10082 | 5.5 | 182.2 | 59.0 | 2214 | 0.63 | 0.75 | 0.54 | 0.00557 | – |
| microonde | ok (limite token) | 0.00 | 0.01 | 55.7 | 10082 | 10082 | 5.5 | 181.0 | 59.3 | 1474 | 0.28 | 0.25 | 0.31 | 0.00378 | – |
| cestino | ok (limite token) | 0.00 | 0.01 | 54.5 | 10082 | 10082 | 5.4 | 185.1 | 58.0 | 1798 | 0.69 | 0.77 | 0.63 | 0.00130 | – |
| monitor | ok | 0.00 | 0.01 | 15.7 | 3372 | 3372 | 4.7 | 214.6 | 17.0 | 689 | 0.49 | 0.64 | 0.39 | 0.00069 | – |
| portatile | ok | 0.00 | 0.01 | 33.3 | 6874 | 6874 | 4.8 | 206.7 | 36.5 | 1089 | 0.03 | 0.05 | 0.02 | 0.07412 | – |
| tavolo tondo | ok (limite token) | 0.00 | 0.01 | 55.8 | 10082 | 10082 | 5.5 | 180.7 | 59.4 | 1668 | 0.53 | 0.81 | 0.39 | 0.00150 | – |
| mediana |  | 0.00 | 0.01 | 54.8 | 10038 | 10038 | 5.4 | 183.6 | 58.3 | 1571 | 0.49 | 0.55 | 0.39 | 0.00264 | – |

- Ingresso: nuvola rada della scena come la manda il visore, normali stimate dal server. GPU NVIDIA GeForce RTX 3090, precisione fp16-full.
- Totale = tempo del server (encoder + prefill + decoding + controllo di qualità).
- Passi = passaggi del decoder; Passo = decoding / passi; Token/s = token / decoding (con lo speculatore un passo produce più token, quindi i token sono più dei passi). Limite token = sequenza fermata a 10083 token: mesh incompleta. F-score all'1% della diagonale.

## FastMesh: oggetti sulle righe

| Oggetto | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passi | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo | Chamfer-L2 | VRAM picco [GB] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| scatola | ok | 0.06 | 0.04 | 2.1 | 476 | 476 | 4.5 | 221.8 | 3.4 | 1812 | 0.62 | 0.61 | 0.62 | 0.00025 | – |
| sedia | ok | 0.00 | 0.01 | 3.6 | 807 | 807 | 4.5 | 223.8 | 4.3 | 4121 | 0.67 | 0.71 | 0.64 | 0.00029 | – |
| tavolo | ok | 0.00 | 0.01 | 6.9 | 1513 | 1513 | 4.6 | 219.0 | 8.0 | 13189 | 0.60 | 0.63 | 0.59 | 0.00067 | – |
| libreria | ok | 0.00 | 0.01 | 3.3 | 733 | 733 | 4.5 | 220.4 | 3.9 | 10681 | 0.65 | 0.65 | 0.65 | 0.00020 | – |
| lampada | ok | 0.00 | 0.01 | 5.8 | 1274 | 1274 | 4.6 | 219.3 | 6.8 | 20865 | 0.69 | 0.67 | 0.71 | 0.00019 | – |
| panca | ok | 0.00 | 0.01 | 6.1 | 1329 | 1329 | 4.6 | 219.3 | 7.0 | 8028 | 0.62 | 0.66 | 0.59 | 0.00026 | – |
| cilindro | ok | 0.00 | 0.01 | 2.7 | 583 | 583 | 4.6 | 218.8 | 3.2 | 1929 | 0.41 | 0.42 | 0.40 | 0.00031 | – |
| microonde | ok | 0.00 | 0.01 | 6.9 | 1513 | 1513 | 4.5 | 220.2 | 8.1 | 6344 | 0.25 | 0.26 | 0.24 | 0.00107 | – |
| cestino | ok | 0.00 | 0.01 | 3.3 | 736 | 736 | 4.6 | 219.7 | 4.0 | 2684 | 0.58 | 0.60 | 0.56 | 0.00024 | – |
| monitor | ok | 0.00 | 0.01 | 6.7 | 1457 | 1457 | 4.6 | 219.0 | 7.7 | 8062 | 0.73 | 0.79 | 0.68 | 0.00020 | – |
| portatile | ok | 0.00 | 0.01 | 6.8 | 1513 | 1513 | 4.5 | 221.0 | 8.0 | 7623 | 0.46 | 0.54 | 0.40 | 0.00041 | – |
| tavolo tondo | ok | 0.00 | 0.01 | 5.8 | 1270 | 1270 | 4.6 | 219.7 | 6.8 | 8471 | 0.72 | 0.67 | 0.77 | 0.00019 | – |
| mediana |  | 0.00 | 0.01 | 5.8 | 1272 | 1272 | 4.6 | 219.7 | 6.8 | 7826 | 0.62 | 0.64 | 0.60 | 0.00025 | – |

- Ingresso: nuvola rada della scena come la manda il visore, normali stimate dal server. GPU NVIDIA GeForce RTX 3090, precisione fp16-full.
- Totale = tempo del server (encoder + prefill + decoding + controllo di qualità).
- Passi = passaggi del decoder; Passo = decoding / passi; Token/s = token / decoding (con lo speculatore un passo produce più token, quindi i token sono più dei passi). Limite token = sequenza fermata a 10083 token: mesh incompleta. F-score all'1% della diagonale.

## MeshInPainting (punti): oggetti sulle righe

| Oggetto | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passi | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo | Chamfer-L2 | VRAM picco [GB] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| scatola | ok | 0.08 | 0.04 | 0.6 | 151 | 57 | 10.2 | 259.3 | 1.6 | 17 | 0.44 | 0.38 | 0.51 | 0.01179 | – |
| sedia | ok | 0.01 | 0.01 | 4.6 | 1172 | 454 | 10.1 | 254.7 | 5.2 | 50 | 0.14 | 0.20 | 0.11 | 0.01025 | – |
| tavolo | ok | 0.01 | 0.01 | 2.5 | 631 | 245 | 10.1 | 254.4 | 2.9 | 39 | 0.32 | 0.50 | 0.23 | 0.01210 | – |
| libreria | ok | 0.01 | 0.01 | 4.9 | 1217 | 483 | 10.1 | 249.6 | 5.6 | 13 | 0.02 | 0.10 | 0.01 | 0.28366 | – |
| lampada | ok | 0.01 | 0.01 | 0.9 | 221 | 85 | 10.1 | 256.7 | 1.1 | 20 | 0.43 | 0.66 | 0.31 | 0.00078 | – |
| panca | ok (limite token) | 0.01 | 0.01 | 63.8 | 10081 | 4042 | 15.8 | 158.1 | 70.5 | 97 | 0.08 | 0.10 | 0.06 | 0.01316 | – |
| cilindro | ok | 0.01 | 0.01 | 1.1 | 302 | 114 | 10.1 | 262.8 | 1.5 | 15 | 0.08 | 0.09 | 0.07 | 0.03037 | – |
| microonde | ok | 0.01 | 0.01 | 0.9 | 227 | 85 | 10.3 | 259.3 | 1.1 | 18 | 0.01 | 0.06 | 0.00 | 0.05118 | – |
| cestino | ok (limite token) | 0.01 | 0.01 | 63.6 | 10081 | 4020 | 15.8 | 158.6 | 70.3 | 55 | 0.05 | 0.05 | 0.05 | 0.01948 | – |
| monitor | ok (limite token) | 0.01 | 0.01 | 64.0 | 10081 | 4059 | 15.8 | 157.6 | 70.2 | 50 | 0.01 | 0.04 | 0.01 | 0.06972 | – |
| portatile | ok | 0.01 | 0.01 | 0.5 | 139 | 51 | 10.1 | 271.1 | 0.7 | 26 | 0.09 | 0.14 | 0.07 | 0.00263 | – |
| tavolo tondo | ok | 0.01 | 0.01 | 1.3 | 326 | 126 | 10.0 | 258.3 | 1.7 | 22 | 0.01 | 0.04 | 0.00 | 0.03152 | – |
| mediana |  | 0.01 | 0.01 | 1.9 | 478 | 186 | 10.1 | 255.7 | 2.3 | 24 | 0.08 | 0.10 | 0.07 | 0.01632 | – |

- Ingresso: nuvola rada della scena come la manda il visore, normali stimate dal server. GPU NVIDIA GeForce RTX 3090, precisione fp16-full.
- Totale = tempo del server (encoder + prefill + decoding + controllo di qualità).
- Passi = passaggi del decoder; Passo = decoding / passi; Token/s = token / decoding (con lo speculatore un passo produce più token, quindi i token sono più dei passi). Limite token = sequenza fermata a 10083 token: mesh incompleta. F-score all'1% della diagonale.

## MeshPad: oggetti sulle righe

| Oggetto | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passi | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo | Chamfer-L2 | VRAM picco [GB] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| scatola | ok | 0.01 | 0.01 | 0.3 | 132 | 49 | 7.2 | 377.3 | 0.6 | 28 | 0.72 | 0.68 | 0.72 | 0.00023 | 1.97 |
| sedia | ok | 0.01 | 0.01 | 2.5 | 1027 | 374 | 7.1 | 408.1 | 3.0 | 213 | 0.66 | 0.67 | 0.64 | 0.00076 | 2.12 |
| tavolo | ok | 0.01 | 0.01 | 1.6 | 655 | 248 | 7.1 | 400.1 | 1.9 | 110 | 0.51 | 0.69 | 0.42 | 0.00534 | 2.05 |
| libreria | ok | 0.01 | 0.01 | 2.8 | 1111 | 418 | 7.1 | 402.5 | 3.2 | 193 | 0.41 | 0.53 | 0.34 | 0.00206 | 2.13 |
| lampada | ok | 0.01 | 0.01 | 0.6 | 222 | 87 | 7.1 | 391.2 | 0.7 | 34 | 0.63 | 0.97 | 0.47 | 0.00099 | 1.97 |
| panca | ok | 0.01 | 0.01 | 2.5 | 1009 | 374 | 7.1 | 402.8 | 3.0 | 205 | 0.67 | 0.66 | 0.70 | 0.00090 | 2.11 |
| cilindro | ok | 0.01 | 0.01 | 0.6 | 229 | 86 | 7.1 | 399.3 | 0.7 | 46 | 0.31 | 0.35 | 0.28 | 0.00987 | 1.97 |
| microonde | 2/3 ok | 0.01 | 0.01 | 1.7 | 679 | 253 | 7.1 | 402.2 | 2.0 | 117 | 0.18 | 0.35 | 0.13 | 0.01976 | 2.07 |
| cestino | ok | 0.01 | 0.01 | 1.5 | 590 | 225 | 7.1 | 397.7 | 1.8 | 81 | 0.35 | 0.43 | 0.30 | 0.00533 | 2.04 |
| monitor | ok | 0.01 | 0.01 | 1.0 | 412 | 153 | 7.1 | 401.5 | 1.2 | 34 | 0.44 | 0.52 | 0.38 | 0.00075 | 2.03 |
| portatile | ok | 0.01 | 0.01 | 0.9 | 373 | 140 | 7.1 | 399.5 | 1.1 | 68 | 0.28 | 0.34 | 0.24 | 0.00054 | 2.02 |
| tavolo tondo | ok | 0.01 | 0.01 | 3.5 | 1378 | 521 | 7.1 | 398.9 | 4.1 | 235 | 0.61 | 0.59 | 0.72 | 0.00150 | 2.18 |
| mediana |  | 0.01 | 0.01 | 1.6 | 622 | 236 | 7.1 | 399.8 | 1.8 | 96 | 0.48 | 0.56 | 0.40 | 0.00125 | 2.04 |

- Ingresso: schizzo (vista a 45° / 30°). GPU NVIDIA GeForce RTX 3090, precisione fp16-full.
- Totale = tempo dell'intera generazione (mediana sui semi che hanno finito).
- Passi = passaggi del decoder; Passo = decoding / passi; Token/s = token / decoding (con lo speculatore un passo produce più token, quindi i token sono più dei passi). Limite token = sequenza fermata a 10083 token: mesh incompleta. F-score all'1% della diagonale, con la rotazione migliore attorno all'asse verticale (il modello sceglie da solo il davanti).

## MeshInPainting (schizzo): oggetti sulle righe

| Oggetto | Esito | Encoding [s] | Prefill [s] | Decoding [s] | Token | Passi | Passo [ms] | Token/s | Totale [s] | Triangoli | F-score | Precisione | Richiamo | Chamfer-L2 | VRAM picco [GB] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| scatola | ok | 0.04 | 0.04 | 0.1 | 42 | 14 | 10.3 | 286.5 | 0.3 | 12 | 0.36 | 0.35 | 0.37 | 0.00048 | 1.68 |
| sedia | ok | 0.01 | 0.01 | 3.2 | 872 | 320 | 10.3 | 270.2 | 3.6 | 184 | 0.32 | 0.33 | 0.32 | 0.00277 | 1.70 |
| tavolo | ok | 0.01 | 0.01 | 1.3 | 349 | 129 | 10.3 | 268.8 | 1.5 | 70 | 0.40 | 0.42 | 0.37 | 0.00843 | 1.70 |
| libreria | ok | 0.01 | 0.01 | 3.2 | 855 | 321 | 10.2 | 265.2 | 3.6 | 38 | 0.13 | 0.23 | 0.09 | 0.00610 | 1.70 |
| lampada | ok | 0.01 | 0.01 | 0.8 | 222 | 82 | 10.1 | 271.5 | 0.9 | 44 | 0.50 | 0.70 | 0.39 | 0.00071 | 1.70 |
| panca | ok | 0.01 | 0.01 | 2.2 | 590 | 220 | 10.2 | 269.4 | 2.4 | 113 | 0.10 | 0.11 | 0.10 | 0.00649 | 1.69 |
| cilindro | ok | 0.01 | 0.01 | 1.3 | 359 | 127 | 10.2 | 281.1 | 1.4 | 92 | 0.23 | 0.25 | 0.21 | 0.00598 | 1.69 |
| microonde | ok | 0.01 | 0.01 | 1.7 | 479 | 173 | 10.2 | 275.8 | 1.9 | 110 | 0.24 | 0.32 | 0.19 | 0.00599 | 1.69 |
| cestino | ok | 0.01 | 0.01 | 46.8 | 8348 | 3288 | 12.3 | 178.3 | 51.3 | 76 | 0.02 | 0.04 | 0.02 | 0.04215 | 2.11 |
| monitor | ok | 0.01 | 0.01 | 3.3 | 862 | 328 | 10.2 | 263.2 | 3.8 | 78 | 0.31 | 0.34 | 0.29 | 0.00192 | 1.78 |
| portatile | ok | 0.01 | 0.01 | 2.8 | 740 | 284 | 10.2 | 262.0 | 3.1 | 57 | 0.30 | 0.37 | 0.25 | 0.00430 | 1.70 |
| tavolo tondo | ok | 0.01 | 0.01 | 1.2 | 332 | 120 | 10.2 | 275.6 | 1.4 | 76 | 0.26 | 0.27 | 0.25 | 0.00649 | 1.69 |
| mediana |  | 0.01 | 0.01 | 2.0 | 534 | 196 | 10.2 | 269.8 | 2.2 | 76 | 0.28 | 0.32 | 0.25 | 0.00598 | 1.70 |

- Ingresso: schizzo (vista a 45° / 30°). GPU NVIDIA GeForce RTX 3090, precisione fp16-full.
- Totale = tempo dell'intera generazione (mediana sui semi che hanno finito).
- Passi = passaggi del decoder; Passo = decoding / passi; Token/s = token / decoding (con lo speculatore un passo produce più token, quindi i token sono più dei passi). Limite token = sequenza fermata a 10083 token: mesh incompleta. F-score all'1% della diagonale, con la rotazione migliore attorno all'asse verticale (il modello sceglie da solo il davanti).
