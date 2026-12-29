# Quanti visori regge l'Edge, calcolato: NVIDIA GeForce GT 1030, 8 posti

Un passaggio del decoder dura quanto misurato per il numero di oggetti che porta, e ogni oggetto richiede sempre gli stessi passaggi: la coda del server si può calcolare, con gli stessi visori simulati e le stesse regole.

Quando gli oggetti sono più dei posti fanno a turno (`mesh_wrappers/turns.py`): chi arriva ha subito il primo pezzo. Mettere in pausa un oggetto, come riprenderlo, richiede 3,8-18,5 ms, misurato.

Il server riceve 512 richieste alla volta: chi chiede oltre aspetta fuori, senza vedere niente.

Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo.

## Contro il server vero

Gli stessi visori negli stessi istanti: misurati con il server vero (`summary.md`), poi calcolati con i passaggi lenti quanto lo sono stati durante la misura (altri programmi usano la stessa GPU).

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Scarto mediano per oggetto [s] | Stesso esito | Durata dei passaggi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1, server vero | 30 | 0,14 | 0,36 | 12,0 | 18,9 | 0,38 | 100% | 40% | 100% | 100% | | | |
| 1, calcolato | 30 | 0,14 | 0,18 | 11,9 | 19,0 | 0,38 | 100% | 40% | 100% | 100% | 0,06 | 30 su 30 | x1,06 |
| 2, server vero | 59 | 0,17 | 0,35 | 15,2 | 33,6 | 3,7 | 100% | 39% | 71% | 93% | | | |
| 2, calcolato | 59 | 0,14 | 0,21 | 15,4 | 33,5 | 3,6 | 100% | 39% | 69% | 93% | 0,07 | 59 su 59 | x1,07 |
| 3, server vero | 83 | 0,17 | 0,34 | 13,3 | 29,6 | 3,7 | 100% | 42% | 78% | 95% | | | |
| 3, calcolato | 83 | 0,15 | 0,22 | 13,4 | 29,1 | 3,6 | 100% | 42% | 80% | 95% | 0,11 | 83 su 83 | x1,07 |
| 4, server vero | 107 | 0,18 | 0,43 | 20,0 | 37,3 | 4,1 | 100% | 21% | 50% | 82% | | | |
| 4, calcolato | 107 | 0,17 | 0,33 | 19,6 | 37,0 | 4,1 | 100% | 21% | 52% | 82% | 0,18 | 106 su 107 | x1,08 |
| 5, server vero | 135 | 0,18 | 0,35 | 21,3 | 37,4 | 4,2 | 100% | 21% | 47% | 75% | | | |
| 5, calcolato | 135 | 0,16 | 0,31 | 20,4 | 37,0 | 4,1 | 100% | 21% | 47% | 78% | 0,24 | 134 su 135 | x1,08 |
| 6, server vero | 158 | 0,18 | 0,31 | 33,1 | 57,0 | 7,4 | 100% | 15% | 33% | 44% | | | |
| 6, calcolato | 158 | 0,17 | 0,26 | 33,3 | 57,0 | 7,1 | 100% | 15% | 33% | 44% | 0,27 | 158 su 158 | x1,09 |

## In 2000 visite

Con la durata dei passaggi misurata a GPU libera: 30,1 ms con 1, 35,1 ms con 2, 44,5 ms con 4, 56,8 ms con 8 oggetti. Un passaggio copre la cache fino alla sequenza più lunga che porta, per tutti i suoi oggetti: questi tempi sono con 1024 posizioni; con 512 posizioni dura tra 0,79 e 0,91 volte tanto, con 1280 posizioni dura tra 1,05 e 1,11 volte tanto (misurato).

Quanti visori regge l'Edge: finché almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo. Il calcolo si ferma quando le mesh intere sono in ritardo per tutti i limiti; «almeno»: fin lì il primo pezzo era in tempo.

| Tempo in una stanza [s] | Oggetti | Oggetti al minuto per visore | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|
| 60 | a turno | 11,9 | **almeno 3** | **0** | **1** | **2** |
| 60 | in ordine | 11,9 | **1** | **0** | **1** | **2** |
| 120 | a turno | 5,9 | **almeno 4** | **0** | **1** | **3** |
| 120 | in ordine | 5,9 | **1** | **0** | **2** | **3** |
| 240 | a turno | 3,0 | **almeno 6** | **0** | **2** | **5** |
| 240 | in ordine | 3,0 | **1** | **0** | **2** | **6** |

Stanze da 60 s in media, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23566 | 0,14 | 0,22 | 9,6 | 17,6 | 0,07 | 100% | 51% | 99% | 99% |
| 2 | 23725 | 0,15 | 0,24 | 12,2 | 24,5 | 3,3 | 100% | 42% | 87% | 98% |
| 3 | 23586 | 0,17 | 0,28 | 18,4 | mai | 4,5 | 100% | 25% | 59% | 84% |

Stanze da 60 s in media, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23566 | 0,14 | 0,22 | 9,6 | 17,6 | 0,07 | 99% | 51% | 99% | 99% |
| 2 | 23725 | 0,17 | 7,5 | 12,1 | 23,9 | 0,07 | 74% | 42% | 89% | 98% |
| 3 | 23586 | 3,8 | 17,8 | 17,5 | 46,4 | 0,07 | 37% | 25% | 65% | 88% |

Stanze da 120 s in media, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,14 | 0,22 | 9,6 | 17,5 | 0,07 | 100% | 51% | 100% | 100% |
| 2 | 23715 | 0,14 | 0,23 | 10,6 | 20,4 | 3,1 | 100% | 47% | 94% | 100% |
| 3 | 23584 | 0,15 | 0,24 | 12,5 | 25,6 | 3,5 | 100% | 41% | 86% | 98% |
| 4 | 23638 | 0,16 | 0,26 | 14,9 | 32,7 | 4,3 | 100% | 35% | 75% | 93% |

Stanze da 120 s in media, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,14 | 0,22 | 9,6 | 17,5 | 0,07 | 99% | 51% | 100% | 100% |
| 2 | 23715 | 0,15 | 5,0 | 10,6 | 20,0 | 0,07 | 87% | 47% | 95% | 100% |
| 3 | 23584 | 0,17 | 10,0 | 12,3 | 24,5 | 0,07 | 73% | 42% | 88% | 99% |
| 4 | 23638 | 0,21 | 16,0 | 14,4 | 30,6 | 0,07 | 59% | 35% | 78% | 94% |

Stanze da 240 s in media, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,14 | 0,22 | 9,6 | 17,5 | 0,07 | 100% | 51% | 100% | 100% |
| 2 | 23715 | 0,14 | 0,23 | 10,2 | 18,4 | 2,7 | 100% | 49% | 97% | 100% |
| 3 | 23583 | 0,14 | 0,23 | 10,9 | 21,1 | 3,1 | 100% | 46% | 94% | 99% |
| 4 | 23625 | 0,15 | 0,23 | 11,5 | 24,4 | 3,4 | 100% | 44% | 89% | 98% |
| 5 | 23667 | 0,15 | 0,24 | 12,7 | 28,6 | 3,8 | 100% | 40% | 84% | 96% |
| 6 | 23696 | 0,16 | 0,25 | 14,0 | 32,1 | 4,2 | 100% | 37% | 79% | 93% |

Stanze da 240 s in media, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,14 | 0,22 | 9,6 | 17,5 | 0,07 | 99% | 51% | 100% | 100% |
| 2 | 23715 | 0,14 | 3,2 | 10,2 | 18,5 | 0,07 | 93% | 49% | 98% | 100% |
| 3 | 23583 | 0,15 | 5,7 | 10,7 | 20,5 | 0,07 | 87% | 47% | 95% | 100% |
| 4 | 23625 | 0,16 | 9,0 | 11,5 | 23,5 | 0,07 | 80% | 44% | 91% | 99% |
| 5 | 23667 | 0,17 | 12,7 | 12,7 | 27,1 | 0,07 | 72% | 40% | 85% | 97% |
| 6 | 23696 | 0,19 | 15,3 | 13,7 | 30,0 | 0,07 | 65% | 37% | 81% | 95% |
| 7 | 23731 | 0,22 | 19,4 | 15,0 | 33,5 | 0,07 | 57% | 34% | 76% | 92% |
