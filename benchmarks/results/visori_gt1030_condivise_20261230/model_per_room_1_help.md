# Quanti visori regge l'Edge, calcolato: NVIDIA GeForce GT 1030, 8 posti

Un passaggio del decoder dura quanto misurato per il numero di oggetti che porta, e ogni oggetto richiede sempre gli stessi passaggi: la coda del server si può calcolare, con gli stessi visori simulati e le stesse regole.

Quando gli oggetti sono più dei posti fanno a turno (`mesh_wrappers/turns.py`): chi arriva ha subito il primo pezzo. Mettere in pausa un oggetto, come riprenderlo, richiede 3,8-18,5 ms, misurato.

Il server riceve 512 richieste alla volta: chi chiede oltre aspetta fuori, senza vedere niente.

Quando un oggetto resta fermo a metà per un secondo, il visore che non sta generando va avanti da solo con l'ultimo che ha chiesto, nei tempi di un Quest 2 (1,65 s per ripartire, più 10,5 ms per ogni token ricevuto e 111 ms per ogni passaggio); l'Edge lo lascia per ultimo, e chi finisce prima vince.

Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo.

## Contro il server vero

Gli stessi visori negli stessi istanti: misurati con il server vero (`summary.md`), poi calcolati con i passaggi lunghi quanto lo sono stati durante la misura (fra un passaggio e l'altro il server lavora, e altri programmi possono usare la stessa GPU).

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Scarto mediano per oggetto [s] | Stesso esito | Durata dei passaggi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2, server vero | 54 | 0,14 | 0,39 | 6,4 | 19,3 | 2,2 | 100% | 61% | 100% | 100% | | | |
| 2, calcolato | 54 | 0,12 | 0,24 | 6,4 | 18,3 | 1,9 | 100% | 63% | 100% | 100% | 0,15 | 54 su 54 | x1,06 |
| 4, server vero | 110 | 0,14 | 0,34 | 10,4 | 30,6 | 4,0 | 100% | 47% | 75% | 95% | | | |
| 4, calcolato | 110 | 0,12 | 0,28 | 10,6 | 29,7 | 3,8 | 100% | 48% | 75% | 95% | 0,19 | 110 su 110 | x1,06 |
| 6, server vero | 157 | 0,14 | 0,39 | 8,7 | 29,5 | 3,7 | 100% | 54% | 79% | 96% | | | |
| 6, calcolato | 157 | 0,12 | 0,27 | 8,9 | 29,5 | 3,7 | 100% | 53% | 81% | 96% | 0,17 | 157 su 157 | x1,07 |
| 8, server vero | 205 | 0,14 | 0,36 | 18,1 | 37,4 | 5,0 | 100% | 29% | 58% | 85% | | | |
| 8, calcolato | 205 | 0,13 | 0,29 | 15,9 | 37,3 | 5,0 | 100% | 32% | 61% | 86% | 0,38 | 205 su 205 | x1,09 |

## In 2000 visite

Con passaggi lunghi 1,06 volte quelli misurati a GPU libera, quanto lo sono stati con il server vero. A GPU libera: 30,1 ms con 1, 35,1 ms con 2, 44,5 ms con 4, 56,8 ms con 8 oggetti. Un passaggio copre la cache fino alla sequenza più lunga che porta, per tutti i suoi oggetti: questi tempi sono con 1024 posizioni; con 512 posizioni dura tra 0,79 e 0,91 volte tanto, con 1280 posizioni dura tra 1,05 e 1,11 volte tanto.

Quanti visori regge l'Edge: finché almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo. Il calcolo si ferma quando le mesh intere sono in ritardo per tutti i limiti; «almeno»: fin lì il primo pezzo era in tempo.

| Tempo in una stanza [s] | Oggetti | Oggetti al minuto per visore | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|
| 120 | a turno, con l'aiuto dei visori | 5,9 | **almeno 4** | **0** | **1** | **3** |
| 120 | a turno | 5,9 | **almeno 4** | **0** | **1** | **3** |
| 120 | in ordine | 5,9 | **1** | **0** | **1** | **3** |

Stanze da 120 s in media, oggetti a turno, con l'aiuto dei visori:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,14 | 0,23 | 10,4 | 18,7 | 0,07 | 100% | 49% | 100% | 100% |
| 2 | 23715 | 0,15 | 0,23 | 11,3 | 21,7 | 3,1 | 100% | 45% | 91% | 99% |
| 3 | 23584 | 0,16 | 0,25 | 13,1 | 26,4 | 3,7 | 100% | 40% | 82% | 97% |
| 4 | 23638 | 0,17 | 0,27 | 15,5 | 32,7 | 4,9 | 100% | 34% | 72% | 93% |

Stanze da 120 s in media, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,14 | 0,23 | 10,4 | 18,7 | 0,07 | 100% | 49% | 100% | 100% |
| 2 | 23715 | 0,15 | 0,23 | 11,8 | 22,4 | 3,1 | 100% | 44% | 91% | 99% |
| 3 | 23584 | 0,16 | 0,25 | 13,6 | 28,1 | 3,7 | 100% | 38% | 79% | 96% |
| 4 | 23638 | 0,17 | 0,27 | 16,5 | 36,2 | 4,8 | 100% | 31% | 66% | 89% |

Stanze da 120 s in media, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,14 | 0,23 | 10,3 | 18,6 | 0,07 | 99% | 49% | 100% | 100% |
| 2 | 23715 | 0,16 | 6,0 | 11,5 | 21,8 | 0,07 | 86% | 44% | 92% | 100% |
| 3 | 23584 | 0,18 | 11,4 | 13,5 | 27,0 | 0,08 | 71% | 38% | 83% | 97% |
| 4 | 23638 | 0,23 | 18,5 | 16,2 | 34,0 | 0,08 | 55% | 31% | 71% | 91% |
