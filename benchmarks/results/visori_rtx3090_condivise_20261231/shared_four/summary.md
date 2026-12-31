# Quanti visori regge l'Edge: MeshInPainting su NVIDIA GeForce RTX 3090

Server: `--backend model --model meshinpainting --time-budget-s 300 --batch 32 --no-quality`, MeshInPainting su NVIDIA GeForce RTX 3090, fino a 32 oggetti insieme, a turno quando sono di più.

Ogni visore simulato manda al server vero le richieste dell'app, negli istanti in cui gli oggetti sono entrati nella vista di chi portava il Quest (7 giri registrati con il Quest e NVIDIA GeForce RTX 3090). Passa da una stanza all'altra: 120 s in media in ognuna, tra 60 e 180. Si misurano gli oggetti entrati nella vista in 300 s, dopo 30 s di avvio.

In ogni stanza ci sono **4 persone**: entrano ed escono insieme e ognuna si guarda intorno come in un altro giro. La mesh di un oggetto si genera una volta per tutte; stanze diverse non hanno oggetti in comune.

I tempi partono dall'ingresso dell'oggetto nella vista. L'Edge regge N visori quando almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo.

| | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|
| Visori che l'Edge regge | **almeno 240** | **almeno 240** | **almeno 240** | **almeno 240** |

«Almeno»: non si è provato un numero di visori di troppo.

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Mesh al minuto | Oggetti in corso | In coda | Mai arrivate | Già chieste da un altro |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240 | 6807 | 0,05 | 0,10 | 1,5 | 6,3 | 1,9 | 100% | 100% | 100% | 100% | 1361,4 | 19,1 | 0,0 | 0 | 75% |

Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo. Oggetti in corso (anche quelli in pausa mentre tocca ad altri) e in coda: media delle letture di `/health` durante la misura. Mai arrivate: chi guardava ha cambiato stanza prima, o il server ha rinunciato. Processore, al massimo, in parti di un core: il server 104%, i visori simulati tutti insieme 21%.
