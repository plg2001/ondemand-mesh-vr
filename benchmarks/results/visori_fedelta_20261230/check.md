# Un visore simulato contro quello vero

Server: `--backend model --model meshinpainting --time-budget-s 300 --batch 8 --no-turns`, MeshInPainting su NVIDIA GeForce GT 1030, fino a 8 oggetti insieme.

Lo stesso giro, prima con il Quest indossato (la sessione registrata), poi ripetuto da un visore simulato da solo con il server. In ogni coppia: vero / simulato. I tempi partono dall'ingresso dell'oggetto nella vista.

| Sessione | Oggetti | Scarto massimo tra le richieste [s] | Stessi token | Primo pezzo, mediana [s] | Mesh intera, mediana [s] | Scarto mediano per oggetto [s] | Stanza completa [s] |
|---|---|---|---|---|---|---|---|
| 20261213_153943_wifi | 12 | 0,11 | 12 | 0,13 / 0,13 | 10,3 / 9,4 | 0,9 | 41,1 / 39,4 |
| 20261214_162646_wifi | 12 | 0,10 | 12 | 0,12 / 0,15 | 9,4 / 9,5 | 0,2 | 34,0 / 34,2 |
| 20261215_102607_wifi | 12 | 0,07 | 12 | 0,18 / 0,21 | 10,5 / 10,7 | 0,3 | 27,1 / 27,4 |
| 20261215_104311_wifi | 11 | 0,19 | 11 | 0,10 / 0,15 | 7,1 / 7,1 | 0,2 | 30,0 / 30,3 |
| 20261218_161031_wifi | 12 | 0,88 | 12 | 0,15 / 0,15 | 12,8 / 11,7 | 1,2 | 30,3 / 28,3 |

Tutti i 59 oggetti insieme: primo pezzo 0,14 / 0,15 s, mesh intera 10,7 / 10,2 s (mediane).
