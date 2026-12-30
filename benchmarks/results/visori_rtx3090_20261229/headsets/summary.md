# Quanti visori regge l'Edge: MeshInPainting su NVIDIA GeForce RTX 3090

Server: `--backend model --model meshinpainting --time-budget-s 300 --batch 32 --no-quality`, MeshInPainting su NVIDIA GeForce RTX 3090, fino a 32 oggetti insieme, a turno quando sono di più.

Ogni visore simulato manda al server vero le richieste dell'app, negli istanti in cui gli oggetti sono entrati nella vista di chi portava il Quest (7 giri registrati con il Quest e NVIDIA GeForce RTX 3090). Passa da una stanza all'altra: 120 s in media in ognuna, tra 60 e 180. Si misurano gli oggetti entrati nella vista in 300 s, dopo 30 s di avvio.

I tempi partono dall'ingresso dell'oggetto nella vista. L'Edge regge N visori quando almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo.

| | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|
| Visori che l'Edge regge | **almeno 100** | **60** | **90** | **almeno 100** |

«Almeno»: non si è provato un numero di visori di troppo.

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Mesh al minuto | Oggetti in corso | In coda | Mai arrivate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 40 | 1114 | 0,07 | 0,10 | 2,6 | 5,2 | 1,1 | 100% | 100% | 100% | 100% | 222,8 | 10,0 | 0,0 | 0 |
| 60 | 1706 | 0,07 | 0,11 | 3,4 | 6,8 | 2,2 | 100% | 100% | 100% | 100% | 341,2 | 18,4 | 0,0 | 0 |
| 70 | 2005 | 0,07 | 0,11 | 3,9 | 10,5 | 4,1 | 100% | 94% | 100% | 100% | 401,0 | 28,0 | 0,1 | 0 |
| 80 | 2313 | 0,08 | 0,11 | 4,7 | 13,5 | 5,6 | 100% | 87% | 100% | 100% | 462,6 | 39,5 | 0,0 | 0 |
| 90 | 2601 | 0,08 | 0,11 | 5,9 | 15,6 | 6,6 | 100% | 76% | 100% | 100% | 520,2 | 58,8 | 0,1 | 0 |
| 100 | 2889 | 0,08 | 0,12 | 14,4 | 24,7 | 10,8 | 100% | 29% | 77% | 100% | 577,8 | 130,6 | 0,1 | 0 |

Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo. Oggetti in corso (anche quelli in pausa mentre tocca ad altri) e in coda: media delle letture di `/health` durante la misura. Mai arrivate: chi guardava ha cambiato stanza prima, o il server ha rinunciato. Processore, al massimo, in parti di un core: il server 111%, i visori simulati tutti insieme 15%.
