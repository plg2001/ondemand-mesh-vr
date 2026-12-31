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
| 4, server vero | 107 | 0,21 | 0,50 | 24,1 | 43,7 | 4,5 | 100% | 19% | 40% | 64% | | | |
| 4, calcolato | 107 | 0,18 | 0,31 | 23,2 | 45,0 | 4,7 | 100% | 17% | 40% | 64% | 1,39 | 107 su 107 | x1,38 |
| 6, server vero | 158 | 0,23 | 0,42 | 35,2 | 63,1 | 8,2 | 99% | 10% | 27% | 41% | | | |
| 6, calcolato | 158 | 0,19 | 0,30 | 36,9 | 62,2 | 8,1 | 100% | 8% | 28% | 42% | 1,52 | 158 su 158 | x1,37 |

Una misura di 300 s contiene poche ondate di visori che entrano in una stanza insieme: quante, è un caso. La stessa misura in altri momenti, calcolata: in quante l'Edge regge tanti visori.

| Visori | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|
| 4 | 100 su 100 | 0 su 100 | 0 su 100 | 1 su 100 |
| 6 | 100 su 100 | 0 su 100 | 0 su 100 | 0 su 100 |

## In 2000 visite

Con passaggi lunghi 1,38 volte quelli misurati a GPU libera, quanto lo sono stati con il server vero. A GPU libera: 30,1 ms con 1, 35,1 ms con 2, 44,5 ms con 4, 56,8 ms con 8 oggetti. Un passaggio copre la cache fino alla sequenza più lunga che porta, per tutti i suoi oggetti: questi tempi sono con 1024 posizioni; con 512 posizioni dura tra 0,79 e 0,91 volte tanto, con 1280 posizioni dura tra 1,05 e 1,11 volte tanto.

Quanti visori regge l'Edge: finché almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo. Il calcolo si ferma quando le mesh intere sono in ritardo per tutti i limiti; «almeno»: fin lì il primo pezzo era in tempo.

| Tempo in una stanza [s] | Oggetti | Oggetti al minuto per visore | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|
| 120 | a turno, con l'aiuto dei visori | 5,9 | **almeno 2** | **0** | **0** | **1** |
| 120 | a turno | 5,9 | **almeno 2** | **0** | **0** | **1** |
| 120 | in ordine | 5,9 | **1** | **0** | **0** | **1** |

Stanze da 120 s in media, oggetti a turno, con l'aiuto dei visori:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,17 | 0,25 | 13,3 | 24,4 | 0,18 | 100% | 43% | 64% | 100% |
| 2 | 23715 | 0,18 | 0,26 | 16,0 | 30,3 | 3,7 | 100% | 34% | 59% | 95% |

Stanze da 120 s in media, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,17 | 0,25 | 13,3 | 24,5 | 0,18 | 100% | 45% | 64% | 100% |
| 2 | 23715 | 0,18 | 0,26 | 16,9 | 32,3 | 3,6 | 100% | 35% | 57% | 93% |

Stanze da 120 s in media, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,17 | 0,26 | 13,3 | 24,2 | 0,09 | 98% | 45% | 64% | 100% |
| 2 | 23715 | 0,20 | 11,3 | 16,9 | 31,6 | 0,09 | 78% | 35% | 58% | 94% |
