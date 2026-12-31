# Quanti visori regge l'Edge: MeshInPainting su NVIDIA GeForce RTX 3090

Server: `--backend model --model meshinpainting --time-budget-s 300 --batch 8 --no-turns --no-share --no-quality`, MeshInPainting su NVIDIA GeForce RTX 3090, fino a 8 oggetti insieme.

Ogni visore simulato manda al server vero le richieste dell'app, negli istanti in cui gli oggetti sono entrati nella vista di chi portava il Quest (7 giri registrati con il Quest e NVIDIA GeForce RTX 3090). Passa da una stanza all'altra: 120 s in media in ognuna, tra 60 e 180. Si misurano gli oggetti entrati nella vista in 300 s, dopo 30 s di avvio.

I tempi partono dall'ingresso dell'oggetto nella vista. L'Edge regge N visori quando almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo.

| | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|
| Visori che l'Edge regge | **5** | **10** | **almeno 20** | **almeno 20** |

«Almeno»: non si è provato un numero di visori di troppo.

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Mesh al minuto | Oggetti in corso | In coda | Mai arrivate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 5 | 139 | 0,07 | 0,81 | 2,0 | 3,5 | 0,02 | 99% | 100% | 100% | 100% | 27,8 | 0,9 | 0,0 | 0 |
| 7 | 187 | 0,07 | 3,0 | 2,8 | 5,4 | 0,02 | 83% | 100% | 100% | 100% | 37,4 | 1,2 | 0,3 | 0 |
| 10 | 283 | 0,07 | 4,9 | 3,0 | 6,7 | 0,02 | 78% | 100% | 100% | 100% | 56,6 | 1,9 | 0,7 | 0 |
| 20 | 571 | 0,82 | 13,6 | 3,5 | 16,2 | 0,02 | 52% | 79% | 98% | 100% | 114,2 | 4,0 | 6,0 | 0 |

Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo. Oggetti in corso (anche quelli in pausa mentre tocca ad altri) e in coda: media delle letture di `/health` durante la misura. Mai arrivate: chi guardava ha cambiato stanza prima, o il server ha rinunciato. Processore, al massimo, in parti di un core: il server 76%, i visori simulati tutti insieme 3%.
