# Quanti visori regge l'Edge: MeshInPainting su NVIDIA GeForce GT 1030

Server: `--backend model --model meshinpainting --time-budget-s 300 --batch 8 --no-quality`, MeshInPainting su NVIDIA GeForce GT 1030, fino a 8 oggetti insieme, a turno quando sono di più.

Ogni visore simulato manda al server vero le richieste dell'app, negli istanti in cui gli oggetti sono entrati nella vista di chi portava il Quest (7 giri registrati con il Quest e NVIDIA GeForce GT 1030). Passa da una stanza all'altra: 120 s in media in ognuna, tra 60 e 180. Si misurano gli oggetti entrati nella vista in 300 s, dopo 30 s di avvio.

I tempi partono dall'ingresso dell'oggetto nella vista. L'Edge regge N visori quando almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo.

| | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|
| Visori che l'Edge regge | **almeno 6** | **0** | **1** | **1** |

«Almeno»: non si è provato un numero di visori di troppo.

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Mesh al minuto | Oggetti in corso | In coda | Mai arrivate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 30 | 0,14 | 0,36 | 12,0 | 18,9 | 0,38 | 100% | 40% | 100% | 100% | 6,0 | 1,2 | 0,0 | 0 |
| 2 | 59 | 0,17 | 0,35 | 15,2 | 33,6 | 3,7 | 100% | 39% | 71% | 93% | 11,8 | 2,8 | 0,0 | 0 |
| 3 | 83 | 0,17 | 0,34 | 13,3 | 29,6 | 3,7 | 100% | 42% | 78% | 95% | 16,6 | 3,7 | 0,0 | 0 |
| 4 | 107 | 0,18 | 0,43 | 20,0 | 37,3 | 4,1 | 100% | 21% | 50% | 82% | 21,2 | 7,1 | 0,0 | 1 |
| 5 | 135 | 0,18 | 0,35 | 21,3 | 37,4 | 4,2 | 100% | 21% | 47% | 75% | 26,8 | 9,6 | 0,0 | 1 |
| 6 | 158 | 0,18 | 0,31 | 33,1 | 57,0 | 7,4 | 100% | 15% | 33% | 44% | 31,6 | 16,7 | 0,0 | 0 |

Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo. Oggetti in corso (anche quelli in pausa mentre tocca ad altri) e in coda: media delle letture di `/health` durante la misura. Mai arrivate: chi guardava ha cambiato stanza prima, o il server ha rinunciato. Processore, al massimo, in parti di un core: il server 96%, i visori simulati tutti insieme 4%.
