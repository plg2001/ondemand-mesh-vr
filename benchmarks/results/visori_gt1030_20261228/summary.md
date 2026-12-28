# Quanti visori regge l'Edge: MeshInPainting su NVIDIA GeForce GT 1030

Server: `--backend model --model meshinpainting --time-budget-s 300 --batch 8 --no-quality`, MeshInPainting su NVIDIA GeForce GT 1030, fino a 8 oggetti insieme.

Ogni visore simulato manda al server vero le richieste dell'app, negli istanti in cui gli oggetti sono entrati nella vista di chi portava il Quest (7 giri registrati con il Quest e NVIDIA GeForce GT 1030). Passa da una stanza all'altra: 120 s in media in ognuna, tra 60 e 180. Si misurano gli oggetti entrati nella vista in 300 s, dopo 30 s di avvio.

I tempi partono dall'ingresso dell'oggetto nella vista. L'Edge regge N visori quando almeno il 95% degli oggetti arriva entro il limite, contato per ogni limite da solo.

| | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s |
|---|---|---|---|---|
| Visori che l'Edge regge | **1** | **0** | **1** | **1** |

| Visori | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Mesh al minuto | Posti occupati | In coda | Mai arrivate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 30 | 0,15 | 0,36 | 11,9 | 18,1 | 97% | 43% | 100% | 100% | 6,0 | 1,1 | 0,0 | 0 |
| 2 | 59 | 0,20 | 22,2 | 16,6 | 41,5 | 66% | 36% | 59% | 85% | 11,6 | 2,6 | 0,6 | 1 |
| 3 | 83 | 0,25 | 12,2 | 14,6 | 31,8 | 65% | 36% | 69% | 94% | 16,4 | 3,5 | 0,6 | 1 |
| 4 | 107 | 5,0 | 18,2 | 18,0 | 36,4 | 34% | 21% | 57% | 87% | 21,4 | 4,4 | 1,8 | 0 |
| 5 | 135 | 11,5 | 28,0 | 24,9 | 46,0 | 24% | 16% | 36% | 64% | 27,0 | 6,6 | 4,3 | 0 |
| 6 | 158 | 15,3 | 38,1 | 27,9 | 55,1 | 23% | 16% | 35% | 58% | 31,6 | 6,8 | 6,8 | 0 |

Posti occupati e in coda: media delle letture di `/health` durante la misura. Mai arrivate: chi guardava ha cambiato stanza prima, o il server ha rinunciato. Processore, al massimo, in parti di un core: il server –, i visori simulati tutti insieme –.
