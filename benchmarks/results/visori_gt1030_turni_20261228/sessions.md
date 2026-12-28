# Il visore vero tra quelli simulati, misurato e calcolato: NVIDIA GeForce GT 1030

Sessioni con il Quest indossato e altri visori simulati sullo stesso Edge (`quest.py session --simulated N`): quanto ha aspettato il visore vero, poi lo stesso calcolato con le stesse richieste negli stessi istanti, anche con l'altra regola. Sono le attese viste dal server: senza la rete, e senza il tempo per misurare l'accuratezza.

| Visore vero | Oggetti | Primo pezzo, mediana [s] | 95% [s] | Mesh intera, mediana [s] | 95% [s] | Ferma, 95% [s] | Primo pezzo entro 1 s | Mesh intera entro 10 s | Mesh intera entro 20 s | Mesh intera entro 30 s | Scarto mediano per oggetto [s] | Scarto massimo [s] | Durata dei passaggi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261228_172249_wifi, a turno: server vero | 12 | 0,09 | 0,11 | 14,3 | 30,6 | – | 100% | 33% | 67% | 83% | | | |
| calcolato | 12 | 0,08 | 0,13 | 14,3 | 30,1 | 3,6 | 100% | 25% | 67% | 92% | 0,54 | 1,05 | 1,04x |
| calcolato, in ordine | 12 | 0,12 | 13,7 | 13,4 | 30,1 | 0,06 | 50% | 33% | 67% | 92% | | | |
| 20261228_172525_wifi, in ordine: server vero | 12 | 0,09 | 12,8 | 14,4 | 27,4 | – | 50% | 42% | 58% | 100% | | | |
| calcolato | 12 | 0,12 | 13,2 | 15,7 | 28,0 | 0,07 | 50% | 33% | 58% | 100% | 0,77 | 1,46 | 1,04x |
| calcolato, a turno | 12 | 0,09 | 0,13 | 15,4 | 27,9 | 3,3 | 100% | 33% | 58% | 100% | | | |
