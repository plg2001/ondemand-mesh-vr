# Quanti visori regge l'Edge: MeshInPainting su NVIDIA GeForce GT 1030

Server: `--backend model --model meshinpainting --time-budget-s 300 --batch 8 --no-quality`, MeshInPainting su NVIDIA GeForce GT 1030, fino a 8 oggetti insieme, a turno quando sono di più.

Ogni visore simulato manda al server vero le richieste dell'app, negli istanti in cui gli oggetti sono entrati nella vista di chi portava il Quest (7 giri registrati con il Quest e NVIDIA GeForce GT 1030). Passa da una stanza all'altra: 120 s in media in ognuna, tra 60 e 180. Si misurano gli oggetti entrati nella vista in 300 s, dopo 30 s di avvio.

In ogni stanza ci sono **2 persone**: entrano ed escono insieme e ognuna si guarda intorno come in un altro giro. La mesh di un oggetto si genera una volta per tutte; stanze diverse non hanno oggetti in comune.

I tempi partono dall'ingresso dell'oggetto nella vista. L'Edge regge N visori quando almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo.

| | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|
| Visori che l'Edge regge | **almeno 8** | **0** | **2** | **2** |

«Almeno»: non si è provato un numero di visori di troppo.

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Mesh al minuto | Oggetti in corso | In coda | Mai arrivate | Già chieste da un altro |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 54 | 0,14 | 0,39 | 6,4 | 19,3 | 2,2 | 100% | 61% | 100% | 100% | 10,8 | 1,0 | 0,0 | 0 | 56% |
| 4 | 110 | 0,14 | 0,34 | 10,4 | 30,6 | 4,0 | 100% | 47% | 75% | 95% | 22,0 | 2,9 | 0,0 | 0 | 52% |
| 6 | 157 | 0,14 | 0,39 | 8,7 | 29,5 | 3,7 | 100% | 54% | 79% | 96% | 31,4 | 4,1 | 0,0 | 0 | 51% |
| 8 | 205 | 0,14 | 0,36 | 18,1 | 37,4 | 5,0 | 100% | 29% | 58% | 85% | 41,0 | 7,7 | 0,0 | 0 | 51% |

I 4 visori sono stati misurati due volte. Nella prima prova (`requests_4_prima_prova.csv`) per circa due minuti i passaggi sono durati fino a tre volte tanto, anche con un oggetto solo, e la causa
non è stata trovata: 70% delle mesh entro 30 s. Qui c'è la seconda; `server.csv` ha le richieste di tutte e due.

Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo. Oggetti in corso (anche quelli in pausa mentre tocca ad altri) e in coda: media delle letture di `/health` durante la misura. Mai arrivate: chi guardava ha cambiato stanza prima, o il server ha rinunciato. Processore, al massimo, in parti di un core: il server 65%, i visori simulati tutti insieme 3%.
