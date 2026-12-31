# Quanti visori regge l'Edge: MeshInPainting su NVIDIA GeForce GT 1030

Server: `--backend model --model meshinpainting --time-budget-s 300 --batch 8 --no-quality`, MeshInPainting su NVIDIA GeForce GT 1030, fino a 8 oggetti insieme, a turno quando sono di più.

Ogni visore simulato manda al server vero le richieste dell'app, negli istanti in cui gli oggetti sono entrati nella vista di chi portava il Quest (7 giri registrati con il Quest e NVIDIA GeForce GT 1030). Passa da una stanza all'altra: 120 s in media in ognuna, tra 60 e 180. Si misurano gli oggetti entrati nella vista in 300 s, dopo 30 s di avvio.

I visori **aiutano l'Edge pieno**: quando un loro oggetto resta fermo a metà per un secondo, il visore va avanti da solo con l'ultimo che ha chiesto, uno alla volta, e chi finisce prima vince. Quello simulato aspetta quanto ci mette un Quest 2: 1,65 s per ripartire, più 10,5 ms per ogni token ricevuto e 111 ms per ogni passaggio.

I tempi partono dall'ingresso dell'oggetto nella vista. L'Edge regge N visori quando almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo.

| | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|
| Visori che l'Edge regge | **almeno 6** | **0** | **0** | **0** |

«Almeno»: non si è provato un numero di visori di troppo.

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Mesh al minuto | Oggetti in corso | In coda | Mai arrivate | Finite dal visore |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | 107 | 0,21 | 0,50 | 24,1 | 43,7 | 4,5 | 100% | 19% | 40% | 64% | 21,4 | 8,4 | 0,0 | 0 | 10% |
| 6 | 158 | 0,23 | 0,42 | 35,2 | 63,1 | 8,2 | 99% | 10% | 27% | 41% | 31,6 | 18,6 | 0,0 | 0 | 16% |

Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo. Oggetti in corso (anche quelli in pausa mentre tocca ad altri) e in coda: media delle letture di `/health` durante la misura. Mai arrivate: chi guardava ha cambiato stanza prima, o il server ha rinunciato. Processore, al massimo, in parti di un core: il server 82%, i visori simulati tutti insieme 2%.
