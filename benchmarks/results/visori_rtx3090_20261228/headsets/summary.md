# Quanti visori regge l'Edge: MeshInPainting su NVIDIA GeForce RTX 3090

Server: `--backend model --model meshinpainting --time-budget-s 300 --batch 64 --no-quality`, MeshInPainting su NVIDIA GeForce RTX 3090, fino a 64 oggetti insieme, a turno quando sono di più.

Ogni visore simulato manda al server vero le richieste dell'app, negli istanti in cui gli oggetti sono entrati nella vista di chi portava il Quest (7 giri registrati con il Quest e NVIDIA GeForce RTX 3090). Passa da una stanza all'altra: 120 s in media in ognuna, tra 60 e 180. Si misurano gli oggetti entrati nella vista in 300 s, dopo 30 s di avvio.

I tempi partono dall'ingresso dell'oggetto nella vista. L'Edge regge N visori quando almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo.

| | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|
| Visori che l'Edge regge | **80** | **40** | **60** | **80** |

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Mesh al minuto | Oggetti in corso | In coda | Mai arrivate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 24 | 0,08 | 0,11 | 1,9 | 3,4 | 0,02 | 100% | 100% | 100% | 100% | 4,8 | 0,2 | 0,0 | 0 |
| 10 | 283 | 0,07 | 0,10 | 2,0 | 4,7 | 0,02 | 100% | 100% | 100% | 100% | 56,6 | 2,1 | 0,0 | 0 |
| 20 | 571 | 0,07 | 0,12 | 3,0 | 8,4 | 0,17 | 100% | 98% | 100% | 100% | 114,2 | 5,9 | 0,0 | 0 |
| 40 | 1114 | 0,07 | 0,11 | 3,3 | 9,1 | 0,14 | 100% | 96% | 100% | 100% | 222,8 | 13,0 | 0,0 | 0 |
| 60 | 1706 | 0,09 | 0,14 | 4,7 | 12,7 | 2,3 | 100% | 78% | 100% | 100% | 341,2 | 32,8 | 0,1 | 0 |
| 80 | 2313 | 0,10 | 0,15 | 11,9 | 23,9 | 13,9 | 100% | 35% | 85% | 100% | 462,6 | 96,9 | 0,1 | 0 |
| 100 | 2889 | 0,13 | 10,9 | 41,7 | 76,2 | 55,1 | 75% | 5% | 13% | 23% | 567,2 | 345,2 | 0,2 | 53 |
| 120 | 3455 | 19,6 | 55,2 | 80,4 | mai | 55,0 | 34% | 1% | 6% | 10% | 585,6 | 455,4 | 0,3 | 527 |

Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo. Oggetti in corso (anche quelli in pausa mentre tocca ad altri) e in coda: media delle letture di `/health` durante la misura. Mai arrivate: chi guardava ha cambiato stanza prima, o il server ha rinunciato. Processore, al massimo, in parti di un core: il server 113%, i visori simulati tutti insieme 20%.
