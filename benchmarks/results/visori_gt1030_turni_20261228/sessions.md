# Il visore vero tra quelli simulati, misurato e calcolato: NVIDIA GeForce GT 1030

Sessioni con il Quest indossato e altri visori simulati sullo stesso Edge (`quest.py session --simulated N`): quanto ha aspettato il visore vero, poi lo stesso calcolato con le stesse richieste negli stessi istanti, anche con l'altra regola. Sono le attese viste dal server: senza la rete, e senza il tempo per misurare l'accuratezza.

| Visore vero | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Scarto mediano per oggetto [s] | Scarto massimo [s] | Durata dei passaggi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261228_172249_wifi, a turno: server vero | 12 | 0,09 | 0,11 | 14,3 | 30,6 | – | 100% | 33% | 67% | 83% | | | |
| calcolato | 12 | 0,07 | 0,13 | 14,3 | 30,9 | 3,6 | 100% | 33% | 67% | 75% | 0,09 | 0,29 | 1,06x |
| calcolato, in ordine | 12 | 0,10 | 13,0 | 12,5 | 30,6 | 0,07 | 50% | 33% | 67% | 83% | | | |
| 20261228_172525_wifi, in ordine: server vero | 12 | 0,09 | 12,8 | 14,4 | 27,4 | – | 50% | 42% | 58% | 100% | | | |
| calcolato | 12 | 0,08 | 12,7 | 14,4 | 27,5 | 0,07 | 50% | 42% | 58% | 100% | 0,02 | 0,16 | 1,04x |
| calcolato, a turno | 12 | 0,08 | 0,12 | 14,7 | 27,5 | 3,2 | 100% | 42% | 58% | 100% | | | |
