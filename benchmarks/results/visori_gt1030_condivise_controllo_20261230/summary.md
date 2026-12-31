# Quanti visori regge l'Edge: MeshInPainting su NVIDIA GeForce GT 1030

Server: `--backend model --model meshinpainting --time-budget-s 300 --batch 8 --no-quality --no-share`, MeshInPainting su NVIDIA GeForce GT 1030, fino a 8 oggetti insieme, a turno quando sono di più.

Ogni visore simulato manda al server vero le richieste dell'app, negli istanti in cui gli oggetti sono entrati nella vista di chi portava il Quest (7 giri registrati con il Quest e NVIDIA GeForce GT 1030). Passa da una stanza all'altra: 120 s in media in ognuna, tra 60 e 180. Si misurano gli oggetti entrati nella vista in 300 s, dopo 30 s di avvio.

In ogni stanza ci sono **2 persone**: entrano ed escono insieme e ognuna si guarda intorno come in un altro giro. Il server genera una mesh a testa (`--no-share`).

I tempi partono dall'ingresso dell'oggetto nella vista. L'Edge regge N visori quando almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo.

| | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|
| Visori che l'Edge regge | **almeno 6** | **0** | **0** | **0** |

«Almeno»: non si è provato un numero di visori di troppo.

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Mesh al minuto | Oggetti in corso | In coda | Mai arrivate | Già chieste da un altro |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4 | 110 | 0,20 | 0,43 | 25,6 | 60,0 | 8,4 | 100% | 22% | 44% | 56% | 22,0 | 10,2 | 0,0 | 0 | 0% |
| 6 | 157 | 0,19 | 0,37 | 35,4 | 61,5 | 8,3 | 100% | 13% | 27% | 39% | 31,4 | 18,2 | 0,0 | 0 | 0% |

Ferma: il tempo più lungo in cui una mesh resta senza pezzi nuovi, dopo il primo. Oggetti in corso (anche quelli in pausa mentre tocca ad altri) e in coda: media delle letture di `/health` durante la misura. Mai arrivate: chi guardava ha cambiato stanza prima, o il server ha rinunciato. Processore, al massimo, in parti di un core: il server 93%, i visori simulati tutti insieme 3%.
