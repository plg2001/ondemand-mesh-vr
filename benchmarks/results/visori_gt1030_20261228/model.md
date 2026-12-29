# Quanti visori regge l'Edge, calcolato: NVIDIA GeForce GT 1030, 8 posti

Un passaggio del decoder dura quanto misurato per il numero di oggetti che porta, e ogni oggetto richiede sempre gli stessi passaggi: la coda del server si può calcolare, con gli stessi visori simulati e le stesse regole.

Chi ha un posto lo tiene finché la sua mesh è finita, gli altri aspettano in coda.

Il server riceve 512 richieste alla volta: chi chiede oltre aspetta fuori, senza vedere niente.

Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo.

## Contro il server vero

Gli stessi visori negli stessi istanti: misurati con il server vero (`summary.md`), poi calcolati con i passaggi lenti quanto lo sono stati durante la misura (altri programmi usano la stessa GPU).

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Scarto mediano per oggetto [s] | Stesso esito | Durata dei passaggi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1, server vero | 30 | 0,15 | 0,36 | 11,9 | 18,1 | – | 97% | 43% | 100% | 100% | | | |
| 1, calcolato | 30 | 0,13 | 0,18 | 11,4 | 18,3 | 0,06 | 97% | 43% | 100% | 100% | 0,11 | 30 su 30 | x1,03 |
| 2, server vero | 59 | 0,20 | 22,2 | 16,6 | 41,5 | – | 66% | 36% | 59% | 85% | | | |
| 2, calcolato | 59 | 0,17 | 18,9 | 15,6 | 37,4 | 0,08 | 63% | 36% | 66% | 93% | 1,12 | 58 su 59 | x1,17 |
| 3, server vero | 83 | 0,25 | 12,2 | 14,6 | 31,8 | – | 65% | 36% | 69% | 94% | | | |
| 3, calcolato | 83 | 0,16 | 13,0 | 14,1 | 28,5 | 0,08 | 75% | 39% | 72% | 95% | 1,09 | 82 su 83 | x1,13 |
| 4, server vero | 107 | 5,0 | 18,2 | 18,0 | 36,4 | – | 34% | 21% | 57% | 87% | | | |
| 4, calcolato | 107 | 4,8 | 17,0 | 17,5 | 36,1 | 0,07 | 36% | 22% | 56% | 88% | 0,44 | 107 su 107 | x1,08 |
| 5, server vero | 135 | 11,5 | 28,0 | 24,9 | 46,0 | – | 24% | 16% | 36% | 64% | | | |
| 5, calcolato | 135 | 10,7 | 25,6 | 24,4 | 46,0 | 0,08 | 24% | 15% | 38% | 67% | 0,85 | 135 su 135 | x1,21 |
| 6, server vero | 158 | 15,3 | 38,1 | 27,9 | 55,1 | – | 23% | 16% | 35% | 58% | | | |
| 6, calcolato | 158 | 14,3 | 39,2 | 26,3 | 52,7 | 0,08 | 22% | 15% | 37% | 60% | 1,38 | 158 su 158 | x1,06 |

## In 2000 visite

Con la durata dei passaggi misurata a GPU libera: 30,1 ms con 1, 35,1 ms con 2, 44,5 ms con 4, 56,8 ms con 8 oggetti. Un passaggio copre la cache fino alla sequenza più lunga che porta, per tutti i suoi oggetti: questi tempi sono con 1024 posizioni; con 512 posizioni dura tra 0,79 e 0,91 volte tanto, con 1280 posizioni dura tra 1,05 e 1,11 volte tanto (misurato).

Quanti visori regge l'Edge: finché almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo. Il calcolo si ferma quando le mesh intere sono in ritardo per tutti i limiti; «almeno»: fin lì il primo pezzo era in tempo.

| Tempo in una stanza [s] | Oggetti | Oggetti al minuto per visore | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|
| 60 | in ordine | 11,9 | **1** | **0** | **1** | **2** |
| 120 | in ordine | 5,9 | **1** | **0** | **2** | **3** |
| 240 | in ordine | 3,0 | **1** | **0** | **2** | **6** |

Stanze da 60 s in media, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23566 | 0,14 | 0,22 | 9,6 | 17,6 | 0,07 | 99% | 51% | 99% | 99% |
| 2 | 23725 | 0,17 | 7,5 | 12,1 | 23,9 | 0,07 | 74% | 42% | 89% | 98% |
| 3 | 23586 | 3,8 | 17,8 | 17,5 | 46,4 | 0,07 | 37% | 25% | 65% | 88% |

Stanze da 120 s in media, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,14 | 0,22 | 9,6 | 17,5 | 0,07 | 99% | 51% | 100% | 100% |
| 2 | 23715 | 0,15 | 5,0 | 10,6 | 20,0 | 0,07 | 87% | 47% | 95% | 100% |
| 3 | 23584 | 0,17 | 10,0 | 12,3 | 24,5 | 0,07 | 73% | 42% | 88% | 99% |
| 4 | 23638 | 0,21 | 16,0 | 14,4 | 30,6 | 0,07 | 59% | 35% | 78% | 94% |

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
