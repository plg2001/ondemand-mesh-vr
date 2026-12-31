# Quanti visori regge l'Edge: MeshInPainting su NVIDIA GeForce RTX 3090

Server: `--backend model --model meshinpainting --time-budget-s 300 --batch 32 --no-quality`, MeshInPainting su NVIDIA GeForce RTX 3090, fino a 32 oggetti insieme, a turno quando sono di più.

Ogni visore simulato manda al server vero le richieste dell'app, negli istanti in cui gli oggetti sono entrati nella vista di chi portava il Quest (7 giri registrati con il Quest e NVIDIA GeForce RTX 3090). Passa da una stanza all'altra: 120 s in media in ognuna, tra 60 e 180. Si misurano gli oggetti entrati nella vista in 300 s, dopo 30 s di avvio.

In ogni stanza ci sono **2 persone**: entrano ed escono insieme e ognuna si guarda intorno come in un altro giro. La mesh di un oggetto si genera una volta per tutte; stanze diverse non hanno oggetti in comune.

I tempi partono dall'ingresso dell'oggetto nella vista. L'Edge regge N visori quando almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo.

| | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|
| Visori che l'Edge regge | **almeno 180** | **120** | **almeno 180** | **almeno 180** |

«Almeno»: non si è provato un numero di visori di troppo.

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Mesh al minuto | Oggetti in corso | In coda | Mai arrivate | Già chieste da un altro |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 120 | 3411 | 0,06 | 0,10 | 2,1 | 6,3 | 2,1 | 100% | 100% | 100% | 100% | 682,2 | 18,6 | 0,0 | 0 | 50% |
| 140 | 4008 | 0,06 | 0,10 | 2,8 | 10,0 | 3,8 | 100% | 95% | 100% | 100% | 801,6 | 28,5 | 0,0 | 0 | 50% |
| 160 | 4615 | 0,06 | 0,11 | 3,8 | 12,5 | 5,3 | 100% | 89% | 100% | 100% | 923,0 | 41,8 | 0,1 | 0 | 50% |
| 180 | 5191 | 0,06 | 0,11 | 5,4 | 15,7 | 6,6 | 100% | 75% | 99% | 100% | 1038,2 | 64,7 | 0,1 | 0 | 50% |

Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo. Oggetti in corso (anche quelli in pausa mentre tocca ad altri) e in coda: media delle letture di `/health` durante la misura. Mai arrivate: chi guardava ha cambiato stanza prima, o il server ha rinunciato. Processore, al massimo, in parti di un core: il server 112%, i visori simulati tutti insieme 20%.
