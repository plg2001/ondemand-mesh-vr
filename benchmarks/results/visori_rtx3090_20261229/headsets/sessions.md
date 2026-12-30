# Il visore vero tra quelli simulati, misurato e calcolato: NVIDIA GeForce RTX 3090

Sessioni con il Quest indossato e altri visori simulati sullo stesso Edge (`quest.py session --simulated N`): quanto ha aspettato il visore vero, poi lo stesso calcolato con le stesse richieste negli stessi istanti, anche con l'altra regola. Sono le attese viste dal server: senza la rete, e senza il tempo per misurare l'accuratezza.

| Visore vero | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Scarto mediano per oggetto [s] | Scarto massimo [s] | Durata dei passaggi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261230_114850_wifi, a turno: server vero | 12 | 0,02 | 0,03 | 2,3 | 4,3 | – | 100% | 100% | 100% | 100% | | | |
| calcolato | 12 | 0,02 | 0,03 | 2,3 | 4,3 | 0,04 | 100% | 100% | 100% | 100% | 0,02 | 0,06 | 1,02x |
| calcolato, in ordine | 12 | 0,02 | 0,03 | 2,3 | 4,3 | 0,04 | 100% | 100% | 100% | 100% | | | |
| calcolato, in altri 100 momenti della sessione | 1200 | 0,02 | 0,04 | 3,1 | 6,7 | 2,9 | 100% | 100% | 100% | 100% | | | |
