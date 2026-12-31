# Quanti visori regge l'Edge, calcolato: NVIDIA GeForce GT 1030, 8 posti

Un passaggio del decoder dura quanto misurato per il numero di oggetti che porta, e ogni oggetto richiede sempre gli stessi passaggi: la coda del server si può calcolare, con gli stessi visori simulati e le stesse regole.

Quando gli oggetti sono più dei posti fanno a turno (`mesh_wrappers/turns.py`): chi arriva ha subito il primo pezzo. Mettere in pausa un oggetto, come riprenderlo, richiede 3,8-18,5 ms, misurato.

Il server riceve 512 richieste alla volta: chi chiede oltre aspetta fuori, senza vedere niente.

Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo.

## Contro il server vero

Gli stessi visori negli stessi istanti: misurati con il server vero (`summary.md`), poi calcolati con i passaggi lunghi quanto lo sono stati durante la misura (fra un passaggio e l'altro il server lavora, e altri programmi possono usare la stessa GPU).

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Scarto mediano per oggetto [s] | Stesso esito | Durata dei passaggi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4, server vero | 107 | 0,18 | 0,41 | 19,5 | 37,0 | 4,1 | 100% | 21% | 53% | 82% | | | |
| 4, calcolato | 107 | 0,16 | 0,32 | 19,5 | 36,9 | 4,1 | 100% | 21% | 55% | 84% | 0,27 | 107 su 107 | x1,08 |

## In 2000 visite

Con passaggi lunghi 1,08 volte quelli misurati a GPU libera, quanto lo sono stati con il server vero. A GPU libera: 30,1 ms con 1, 35,1 ms con 2, 44,5 ms con 4, 56,8 ms con 8 oggetti. Un passaggio copre la cache fino alla sequenza più lunga che porta, per tutti i suoi oggetti: questi tempi sono con 1024 posizioni; con 512 posizioni dura tra 0,79 e 0,91 volte tanto, con 1280 posizioni dura tra 1,05 e 1,11 volte tanto.

Quanti visori regge l'Edge: finché almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo. Il calcolo si ferma quando le mesh intere sono in ritardo per tutti i limiti; «almeno»: fin lì il primo pezzo era in tempo.

| Tempo in una stanza [s] | Oggetti | Oggetti al minuto per visore | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|
| 120 | a turno | 5,9 | **almeno 4** | **0** | **1** | **3** |
| 120 | in ordine | 5,9 | **1** | **0** | **1** | **3** |

Stanze da 120 s in media, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,15 | 0,23 | 10,5 | 18,9 | 0,07 | 100% | 49% | 100% | 100% |
| 2 | 23715 | 0,15 | 0,24 | 12,1 | 22,8 | 3,1 | 100% | 44% | 89% | 99% |
| 3 | 23584 | 0,16 | 0,25 | 13,9 | 28,7 | 3,7 | 100% | 38% | 77% | 96% |
| 4 | 23638 | 0,17 | 0,27 | 17,0 | 37,0 | 4,8 | 100% | 31% | 64% | 88% |

Stanze da 120 s in media, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 23572 | 0,15 | 0,23 | 10,5 | 18,9 | 0,07 | 99% | 49% | 99% | 100% |
| 2 | 23715 | 0,16 | 6,1 | 11,8 | 22,2 | 0,07 | 85% | 44% | 90% | 99% |
| 3 | 23584 | 0,19 | 11,8 | 13,7 | 27,5 | 0,08 | 70% | 37% | 80% | 97% |
| 4 | 23638 | 0,24 | 19,1 | 16,5 | 34,7 | 0,08 | 54% | 30% | 68% | 91% |
