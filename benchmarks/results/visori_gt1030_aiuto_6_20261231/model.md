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
| 6, server vero | 158 | 0,18 | 0,38 | 26,0 | 47,2 | 5,9 | 100% | 18% | 39% | 58% | | | |
| 6, calcolato | 158 | 0,17 | 0,26 | 23,0 | 44,9 | 5,1 | 100% | 19% | 39% | 67% | 1,65 | 158 su 158 | x1,09 |

## In 2000 visite

Con passaggi lunghi 1,09 volte quelli misurati a GPU libera, quanto lo sono stati con il server vero. A GPU libera: 30,1 ms con 1, 35,1 ms con 2, 44,5 ms con 4, 56,8 ms con 8 oggetti. Un passaggio copre la cache fino alla sequenza più lunga che porta, per tutti i suoi oggetti: questi tempi sono con 1024 posizioni; con 512 posizioni dura tra 0,79 e 0,91 volte tanto, con 1280 posizioni dura tra 1,05 e 1,11 volte tanto.

Quanti visori regge l'Edge: finché almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo. Il calcolo si ferma quando le mesh intere sono in ritardo per tutti i limiti; «almeno»: fin lì il primo pezzo era in tempo.

| Tempo in una stanza [s] | Oggetti | Oggetti al minuto per visore | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|
| 120 | a turno, con l'aiuto dei visori | 5,9 | **almeno 4** | **0** | **1** | **3** |
| 120 | a turno | 5,9 | **almeno 4** | **0** | **1** | **3** |
| 120 | in ordine | 5,9 | **1** | **0** | **1** | **3** |

Stanze da 120 s in media, oggetti a turno, con l'aiuto dei visori:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,15 | 0,23 | 10,6 | 19,1 | 0,07 | 100% | 49% | 99% | 100% |
| 2 | 23715 | 0,15 | 0,23 | 11,6 | 22,3 | 3,2 | 100% | 45% | 89% | 99% |
| 3 | 23584 | 0,16 | 0,25 | 13,5 | 27,1 | 3,8 | 100% | 39% | 78% | 97% |
| 4 | 23638 | 0,17 | 0,27 | 16,0 | 34,0 | 5,1 | 100% | 33% | 68% | 92% |

Stanze da 120 s in media, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,15 | 0,23 | 10,6 | 19,1 | 0,07 | 100% | 49% | 99% | 100% |
| 2 | 23715 | 0,15 | 0,23 | 12,2 | 23,1 | 3,2 | 100% | 44% | 88% | 99% |
| 3 | 23584 | 0,16 | 0,25 | 14,0 | 29,1 | 3,7 | 100% | 37% | 76% | 96% |
| 4 | 23638 | 0,17 | 0,27 | 17,2 | 37,6 | 4,9 | 100% | 30% | 62% | 87% |

Stanze da 120 s in media, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,15 | 0,23 | 10,6 | 19,1 | 0,07 | 99% | 49% | 99% | 100% |
| 2 | 23715 | 0,16 | 6,3 | 12,0 | 22,6 | 0,07 | 85% | 44% | 89% | 99% |
| 3 | 23584 | 0,19 | 12,0 | 13,8 | 27,9 | 0,08 | 70% | 37% | 78% | 97% |
| 4 | 23638 | 0,25 | 19,5 | 16,8 | 35,2 | 0,08 | 53% | 30% | 66% | 90% |
