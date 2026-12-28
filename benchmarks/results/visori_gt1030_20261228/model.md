# Quanti visori regge l'Edge, calcolato: NVIDIA GeForce GT 1030, 8 posti

Un passaggio del decoder dura quanto misurato per il numero di oggetti che porta, e ogni oggetto richiede sempre gli stessi passaggi: la coda del server si può calcolare, con gli stessi visori simulati e le stesse regole.

## Contro il server vero

Gli stessi visori negli stessi istanti: misurati con il server vero (`summary.md`), poi calcolati con i passaggi lenti quanto lo sono stati durante la misura (altri programmi usano la stessa GPU).

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Scarto mediano per oggetto [s] | Stesso esito | Durata dei passaggi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1, server vero | 30 | 0,15 | 0,36 | 11,9 | 18,1 | 97% | 43% | 100% | 100% | | | |
| 1, calcolato | 30 | 0,14 | 0,39 | 11,8 | 17,9 | 97% | 43% | 100% | 100% | 0,31 | 30 su 30 | x1,02 |
| 2, server vero | 59 | 0,20 | 22,2 | 16,6 | 41,5 | 66% | 36% | 59% | 85% | | | |
| 2, calcolato | 59 | 0,18 | 18,9 | 15,6 | 36,1 | 63% | 36% | 66% | 93% | 0,54 | 58 su 59 | x1,15 |
| 3, server vero | 83 | 0,25 | 12,2 | 14,6 | 31,8 | 65% | 36% | 69% | 94% | | | |
| 3, calcolato | 83 | 0,17 | 12,6 | 13,6 | 26,9 | 76% | 40% | 80% | 95% | 0,56 | 82 su 83 | x1,09 |
| 4, server vero | 107 | 5,0 | 18,2 | 18,0 | 36,4 | 34% | 21% | 57% | 87% | | | |
| 4, calcolato | 107 | 5,2 | 17,8 | 18,2 | 36,7 | 32% | 22% | 57% | 87% | 0,38 | 107 su 107 | x1,10 |
| 5, server vero | 135 | 11,5 | 28,0 | 24,9 | 46,0 | 24% | 16% | 36% | 64% | | | |
| 5, calcolato | 135 | 11,3 | 25,7 | 24,5 | 44,8 | 23% | 15% | 36% | 68% | 1,19 | 135 su 135 | x1,23 |
| 6, server vero | 158 | 15,3 | 38,1 | 27,9 | 55,1 | 23% | 16% | 35% | 58% | | | |
| 6, calcolato | 158 | 14,4 | 39,2 | 26,7 | 52,9 | 21% | 15% | 35% | 58% | 1,74 | 158 su 158 | x1,09 |

## In 2000 visite

Con la durata dei passaggi misurata a GPU libera: 29,9 ms con 1, 34,9 ms con 2, 44,1 ms con 4, 56,6 ms con 8 oggetti.

Quanti visori regge l'Edge: finché almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo.

| Tempo in una stanza [s] | Oggetti al minuto per visore | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|
| 60 | 11,9 | **1** | **0** | **1** | **2** |
| 120 | 5,9 | **1** | **0** | **2** | **4** |
| 240 | 3,0 | **1** | **0** | **2** | **6** |

Stanze da 60 s in media:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 23566 | 0,15 | 0,24 | 9,7 | 18,2 | 99% | 51% | 99% | 99% |
| 2 | 23725 | 0,17 | 8,0 | 12,4 | 23,7 | 73% | 43% | 89% | 98% |
| 3 | 23586 | 3,6 | 17,2 | 17,4 | 38,6 | 38% | 27% | 67% | 90% |

Stanze da 120 s in media:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,15 | 0,24 | 9,7 | 17,9 | 99% | 51% | 100% | 100% |
| 2 | 23715 | 0,15 | 5,3 | 11,4 | 19,6 | 87% | 47% | 95% | 100% |
| 3 | 23584 | 0,17 | 10,0 | 12,5 | 24,2 | 73% | 42% | 88% | 99% |
| 4 | 23638 | 0,22 | 15,9 | 14,4 | 30,0 | 58% | 36% | 79% | 95% |
| 5 | 23662 | 3,5 | 23,0 | 17,4 | 36,7 | 41% | 27% | 66% | 88% |

Stanze da 240 s in media:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,15 | 0,24 | 9,7 | 17,9 | 99% | 51% | 100% | 100% |
| 2 | 23715 | 0,15 | 3,3 | 10,4 | 18,7 | 93% | 49% | 98% | 100% |
| 3 | 23583 | 0,15 | 6,0 | 11,4 | 20,2 | 86% | 47% | 95% | 100% |
| 4 | 23625 | 0,16 | 9,2 | 12,0 | 23,2 | 80% | 44% | 91% | 99% |
| 5 | 23667 | 0,18 | 12,6 | 12,6 | 26,6 | 71% | 41% | 86% | 97% |
| 6 | 23696 | 0,21 | 15,0 | 13,6 | 29,2 | 64% | 38% | 82% | 96% |
| 7 | 23731 | 0,23 | 18,7 | 15,1 | 32,5 | 57% | 35% | 77% | 93% |
