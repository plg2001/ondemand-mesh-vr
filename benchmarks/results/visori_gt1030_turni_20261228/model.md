# Quanti visori regge l'Edge, calcolato: NVIDIA GeForce GT 1030, 8 posti

Un passaggio del decoder dura quanto misurato per il numero di oggetti che porta, e ogni oggetto richiede sempre gli stessi passaggi: la coda del server si può calcolare, con gli stessi visori simulati e le stesse regole.

Quando gli oggetti sono più dei posti fanno a turno (`mesh_wrappers/turns.py`): chi arriva ha subito il primo pezzo. Mettere in pausa un oggetto, come riprenderlo, richiede 3,8-18,5 ms, misurato.

Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo.

## Contro il server vero

Gli stessi visori negli stessi istanti: misurati con il server vero (`summary.md`), poi calcolati con i passaggi lenti quanto lo sono stati durante la misura (altri programmi usano la stessa GPU).

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Scarto mediano per oggetto [s] | Stesso esito | Durata dei passaggi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1, server vero | 30 | 0,14 | 0,36 | 12,0 | 18,9 | 0,38 | 100% | 40% | 100% | 100% | | | |
| 1, calcolato | 30 | 0,14 | 0,18 | 12,4 | 18,7 | 0,45 | 100% | 40% | 100% | 100% | 0,24 | 30 su 30 | x1,06 |
| 2, server vero | 59 | 0,17 | 0,35 | 15,2 | 33,6 | 3,7 | 100% | 39% | 71% | 93% | | | |
| 2, calcolato | 59 | 0,15 | 0,19 | 15,0 | 33,4 | 3,7 | 100% | 39% | 71% | 93% | 0,26 | 59 su 59 | x1,08 |
| 3, server vero | 83 | 0,17 | 0,34 | 13,3 | 29,6 | 3,7 | 100% | 42% | 78% | 95% | | | |
| 3, calcolato | 83 | 0,15 | 0,20 | 13,4 | 28,9 | 3,7 | 100% | 41% | 78% | 95% | 0,45 | 83 su 83 | x1,07 |
| 4, server vero | 107 | 0,18 | 0,43 | 20,0 | 37,3 | 4,1 | 100% | 21% | 50% | 82% | | | |
| 4, calcolato | 107 | 0,17 | 0,31 | 20,3 | 37,7 | 4,3 | 100% | 20% | 48% | 79% | 0,53 | 106 su 107 | x1,11 |
| 5, server vero | 135 | 0,18 | 0,35 | 21,3 | 37,4 | 4,2 | 100% | 21% | 47% | 75% | | | |
| 5, calcolato | 135 | 0,17 | 0,28 | 20,8 | 37,8 | 4,2 | 100% | 20% | 44% | 73% | 0,54 | 134 su 135 | x1,11 |
| 6, server vero | 158 | 0,18 | 0,31 | 33,1 | 57,0 | 7,4 | 100% | 15% | 33% | 44% | | | |
| 6, calcolato | 158 | 0,17 | 0,30 | 33,9 | 57,2 | 7,3 | 100% | 14% | 33% | 43% | 0,43 | 158 su 158 | x1,12 |

## In 2000 visite

Con la durata dei passaggi misurata a GPU libera: 29,9 ms con 1, 34,9 ms con 2, 44,1 ms con 4, 56,6 ms con 8 oggetti.

Quanti visori regge l'Edge: finché almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo. Il calcolo si ferma quando le mesh intere sono in ritardo per tutti i limiti; «almeno»: fin lì il primo pezzo era in tempo.

| Tempo in una stanza [s] | Oggetti | Oggetti al minuto per visore | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|
| 60 | a turno | 11,9 | **almeno 3** | **0** | **1** | **2** |
| 60 | in ordine | 11,9 | **1** | **0** | **1** | **2** |
| 120 | a turno | 5,9 | **almeno 4** | **0** | **1** | **3** |
| 120 | in ordine | 5,9 | **1** | **0** | **2** | **4** |
| 240 | a turno | 3,0 | **almeno 6** | **0** | **2** | **5** |
| 240 | in ordine | 3,0 | **1** | **0** | **2** | **6** |

Stanze da 60 s in media, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23566 | 0,15 | 0,24 | 9,7 | 18,0 | 0,07 | 100% | 51% | 99% | 99% |
| 2 | 23725 | 0,16 | 0,24 | 12,5 | 24,3 | 3,4 | 100% | 42% | 88% | 98% |
| 3 | 23586 | 0,17 | 0,27 | 18,2 | mai | 4,4 | 100% | 26% | 61% | 86% |

Stanze da 60 s in media, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23566 | 0,15 | 0,24 | 9,7 | 18,2 | 0,07 | 99% | 51% | 99% | 99% |
| 2 | 23725 | 0,17 | 8,0 | 12,4 | 23,7 | 0,07 | 73% | 43% | 89% | 98% |
| 3 | 23586 | 3,6 | 17,2 | 17,4 | 38,6 | 0,07 | 38% | 27% | 67% | 90% |

Stanze da 120 s in media, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,15 | 0,24 | 9,7 | 17,9 | 0,07 | 100% | 51% | 100% | 100% |
| 2 | 23715 | 0,15 | 0,24 | 11,4 | 20,2 | 3,1 | 100% | 47% | 95% | 100% |
| 3 | 23584 | 0,15 | 0,24 | 12,6 | 25,3 | 3,5 | 100% | 41% | 86% | 98% |
| 4 | 23638 | 0,16 | 0,26 | 14,9 | 32,0 | 4,3 | 100% | 35% | 76% | 93% |

Stanze da 120 s in media, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,15 | 0,24 | 9,7 | 17,9 | 0,07 | 99% | 51% | 100% | 100% |
| 2 | 23715 | 0,15 | 5,3 | 11,4 | 19,6 | 0,07 | 87% | 47% | 95% | 100% |
| 3 | 23584 | 0,17 | 10,0 | 12,5 | 24,2 | 0,07 | 73% | 42% | 88% | 99% |
| 4 | 23638 | 0,22 | 15,9 | 14,4 | 30,0 | 0,07 | 58% | 36% | 79% | 95% |
| 5 | 23662 | 3,5 | 23,0 | 17,4 | 36,7 | 0,07 | 41% | 27% | 66% | 88% |

Stanze da 240 s in media, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,15 | 0,24 | 9,7 | 17,9 | 0,07 | 100% | 51% | 100% | 100% |
| 2 | 23715 | 0,15 | 0,24 | 10,7 | 18,9 | 2,8 | 100% | 49% | 97% | 100% |
| 3 | 23583 | 0,15 | 0,24 | 11,4 | 21,0 | 3,1 | 100% | 46% | 94% | 100% |
| 4 | 23625 | 0,15 | 0,24 | 12,0 | 24,1 | 3,4 | 100% | 44% | 90% | 98% |
| 5 | 23667 | 0,15 | 0,24 | 12,9 | 28,1 | 3,8 | 100% | 40% | 84% | 96% |
| 6 | 23696 | 0,16 | 0,25 | 13,9 | 31,3 | 4,2 | 100% | 37% | 79% | 94% |

Stanze da 240 s in media, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,15 | 0,24 | 9,7 | 17,9 | 0,07 | 99% | 51% | 100% | 100% |
| 2 | 23715 | 0,15 | 3,3 | 10,4 | 18,7 | 0,07 | 93% | 49% | 98% | 100% |
| 3 | 23583 | 0,15 | 6,0 | 11,4 | 20,2 | 0,07 | 86% | 47% | 95% | 100% |
| 4 | 23625 | 0,16 | 9,2 | 12,0 | 23,2 | 0,07 | 80% | 44% | 91% | 99% |
| 5 | 23667 | 0,18 | 12,6 | 12,6 | 26,6 | 0,07 | 71% | 41% | 86% | 97% |
| 6 | 23696 | 0,21 | 15,0 | 13,6 | 29,2 | 0,07 | 64% | 38% | 82% | 96% |
| 7 | 23731 | 0,23 | 18,7 | 15,1 | 32,5 | 0,07 | 57% | 35% | 77% | 93% |
