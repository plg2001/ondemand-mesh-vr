# Quanti visori regge l'Edge, calcolato: NVIDIA GeForce GT 1030, 8 posti

Un passaggio del decoder dura quanto misurato per il numero di oggetti che porta, e ogni oggetto richiede sempre gli stessi passaggi: la coda del server si può calcolare, con gli stessi visori simulati e le stesse regole.

Quando gli oggetti sono più dei posti fanno a turno (`mesh_wrappers/turns.py`): chi arriva ha subito il primo pezzo. Mettere in pausa un oggetto, come riprenderlo, richiede 3,8-18,5 ms, misurato.

Il server riceve 512 richieste alla volta: chi chiede oltre aspetta fuori, senza vedere niente.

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

Una misura di 300 s contiene poche ondate di visori che entrano in una stanza insieme: quante, è un caso. La stessa misura in altri momenti, calcolata: in quante l'Edge regge tanti visori.

| Visori | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|
| 2 | 100 su 100 | 0 su 100 | 93 su 100 | 100 su 100 |
| 4 | 100 su 100 | 0 su 100 | 44 su 100 | 96 su 100 |
| 6 | 100 su 100 | 0 su 100 | 10 su 100 | 72 su 100 |
| 8 | 100 su 100 | 0 su 100 | 1 su 100 | 38 su 100 |

## In 2000 visite

Con la durata dei passaggi misurata a GPU libera: 30,1 ms con 1, 35,1 ms con 2, 44,5 ms con 4, 56,8 ms con 8 oggetti. Un passaggio copre la cache fino alla sequenza più lunga che porta, per tutti i suoi oggetti: questi tempi sono con 1024 posizioni; con 512 posizioni dura tra 0,79 e 0,91 volte tanto, con 1280 posizioni dura tra 1,05 e 1,11 volte tanto.

Quanti visori regge l'Edge: finché almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo. Il calcolo si ferma quando le mesh intere sono in ritardo per tutti i limiti; «almeno»: fin lì il primo pezzo era in tempo.

Chi è nella stessa stanza entra ed esce insieme agli altri e guarda gli stessi oggetti, ognuno con i tempi di un altro giro registrato. Mesh una per tutti: ognuna si genera una volta sola (`edge/sharing.py`); una a testa: il server la rifà per ognuno (`--no-share`). Stanze diverse non hanno oggetti in comune. Le visite sono contate per stanza, i visori per persona.

| Tempo in una stanza [s] | Persone per stanza | Mesh | Oggetti | Oggetti al minuto per visore | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|
| 60 | 2 | una per tutti | a turno | 11,9 | **almeno 6** | **0** | **2** | **4** |
| 60 | 2 | una per tutti | in ordine | 11,9 | **0** | **0** | **2** | **4** |
| 60 | 2 | una a testa | a turno | 11,9 | **almeno 4** | **0** | **0** | **2** |
| 120 | 2 | una per tutti | a turno | 5,9 | **almeno 8** | **0** | **2** | **6** |
| 120 | 2 | una per tutti | in ordine | 5,9 | **0** | **0** | **2** | **6** |
| 120 | 2 | una a testa | a turno | 5,9 | **almeno 4** | **0** | **0** | **2** |
| 240 | 2 | una per tutti | a turno | 3,0 | **almeno 12** | **0** | **4** | **10** |
| 240 | 2 | una per tutti | in ordine | 3,0 | **0** | **0** | **4** | **10** |
| 240 | 2 | una a testa | a turno | 3,0 | **almeno 4** | **0** | **0** | **2** |

Stanze da 60 s in media con 2 persone, una mesh per tutti, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 47102 | 0,12 | 0,23 | 6,2 | 18,1 | 1,6 | 100% | 65% | 98% | 100% |
| 4 | 47443 | 0,12 | 0,27 | 9,4 | 25,6 | 3,6 | 100% | 52% | 87% | 98% |
| 6 | 47144 | 0,14 | 0,30 | 17,8 | mai | 5,6 | 100% | 30% | 58% | 81% |

Stanze da 60 s in media con 2 persone, una mesh per tutti, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 47102 | 0,12 | 1,8 | 6,1 | 17,9 | 0,07 | 94% | 65% | 99% | 100% |
| 4 | 47443 | 0,15 | 10,9 | 9,4 | 24,6 | 0,07 | 71% | 52% | 88% | 98% |
| 6 | 47144 | 4,4 | 22,2 | 16,7 | 42,0 | 0,07 | 38% | 31% | 64% | 86% |

Stanze da 60 s in media con 2 persone, una mesh a testa, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 47102 | 0,16 | 0,24 | 14,4 | 27,8 | 3,5 | 100% | 36% | 78% | 97% |
| 4 | 47443 | 0,18 | 0,32 | 35,3 | mai | 8,5 | 100% | 7% | 21% | 39% |

Stanze da 120 s in media con 2 persone, una mesh per tutti, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 47112 | 0,12 | 0,23 | 6,2 | 18,1 | 1,6 | 100% | 65% | 98% | 100% |
| 4 | 47420 | 0,12 | 0,24 | 7,5 | 21,4 | 3,3 | 100% | 59% | 93% | 99% |
| 6 | 47142 | 0,12 | 0,27 | 9,4 | 27,4 | 3,8 | 100% | 52% | 85% | 97% |
| 8 | 47261 | 0,13 | 0,29 | 12,0 | 33,9 | 5,1 | 100% | 44% | 76% | 92% |

Stanze da 120 s in media con 2 persone, una mesh per tutti, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 47112 | 0,12 | 1,8 | 6,1 | 17,9 | 0,07 | 94% | 65% | 99% | 100% |
| 4 | 47420 | 0,13 | 7,5 | 7,5 | 20,9 | 0,07 | 83% | 59% | 94% | 99% |
| 6 | 47142 | 0,14 | 12,6 | 9,5 | 26,1 | 0,07 | 71% | 52% | 87% | 98% |
| 8 | 47261 | 0,19 | 18,4 | 11,8 | 31,8 | 0,07 | 59% | 44% | 79% | 94% |

Stanze da 120 s in media con 2 persone, una mesh a testa, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 47112 | 0,16 | 0,24 | 14,3 | 25,7 | 3,5 | 100% | 36% | 79% | 100% |
| 4 | 47420 | 0,17 | 0,30 | 18,7 | 44,9 | 6,6 | 100% | 25% | 56% | 80% |

Stanze da 240 s in media con 2 persone, una mesh per tutti, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 47112 | 0,12 | 0,23 | 6,2 | 18,1 | 1,6 | 100% | 65% | 98% | 100% |
| 4 | 47420 | 0,12 | 0,24 | 6,8 | 19,5 | 3,1 | 100% | 62% | 96% | 100% |
| 6 | 47139 | 0,12 | 0,24 | 7,5 | 21,7 | 3,3 | 100% | 59% | 93% | 99% |
| 8 | 47241 | 0,12 | 0,26 | 8,3 | 25,3 | 3,7 | 100% | 55% | 89% | 98% |
| 10 | 47329 | 0,12 | 0,28 | 9,9 | 30,0 | 4,4 | 100% | 50% | 83% | 95% |
| 12 | 47379 | 0,13 | 0,29 | 11,0 | 33,3 | 5,1 | 100% | 47% | 79% | 93% |

Stanze da 240 s in media con 2 persone, una mesh per tutti, oggetti in ordine:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 47112 | 0,12 | 1,8 | 6,1 | 17,9 | 0,07 | 94% | 65% | 99% | 100% |
| 4 | 47420 | 0,12 | 4,2 | 6,8 | 19,0 | 0,07 | 88% | 62% | 96% | 100% |
| 6 | 47139 | 0,13 | 7,8 | 7,5 | 21,5 | 0,07 | 83% | 59% | 93% | 99% |
| 8 | 47241 | 0,14 | 11,0 | 8,5 | 24,2 | 0,07 | 77% | 55% | 90% | 98% |
| 10 | 47329 | 0,15 | 15,0 | 9,9 | 28,1 | 0,07 | 69% | 50% | 85% | 96% |
| 12 | 47379 | 0,17 | 17,7 | 11,0 | 31,0 | 0,07 | 63% | 47% | 81% | 94% |

Stanze da 240 s in media con 2 persone, una mesh a testa, oggetti a turno:

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 47112 | 0,16 | 0,24 | 14,3 | 25,7 | 3,5 | 100% | 36% | 79% | 100% |
| 4 | 47420 | 0,17 | 0,28 | 17,3 | 38,2 | 5,9 | 100% | 31% | 68% | 90% |
