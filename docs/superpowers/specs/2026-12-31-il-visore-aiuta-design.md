# Il visore aiuta quando l'Edge è pieno

31 dicembre 2026. È la terza delle idee per alzare il numero di visori che un Edge regge (dopo i turni e «una mesh per tutti»).

## Il problema

Quando gli oggetti chiesti sono più dei posti di un passaggio, l'Edge ne mette in pausa alcuni: dopo i primi pezzi restano fermi
finché non torna il loro turno. Intanto il visore ha già in memoria lo stesso modello (la riserva), ma lo usa solo se l'Edge sparisce.

## La regola

1. Un oggetto a cui l'Edge ha già dato dei pezzi e che da 1 s non ne riceve altri è **fermo in fila**.
2. Se il visore non sta generando nulla, prende tra i suoi oggetti fermi **l'ultimo che ha chiesto** (quello a cui l'Edge arriverebbe più
   tardi) e continua dai pezzi ricevuti. Uno alla volta.
3. Lo dice all'Edge, che da quel momento lo mette **dopo tutti gli altri**: ci lavora solo con i posti che avanzano. Non lo lascia:
   se la fila si svuota lo finisce lui.
4. Chi finisce prima vince. Se l'Edge supera il visore, il visore smette e può prenderne un altro; lo stesso oggetto non viene
   ripreso una seconda volta.
5. Una mesh chiesta da più visori (`edge/sharing.py`) va in fondo solo se **tutti** quelli che la aspettano la stanno facendo da soli.

I token sono gli stessi: il modello è greedy e i due hanno gli stessi pesi in fp32. Se una volta differissero, vale il seguito
dell'Edge e il visore smette.

## Strade confrontate col calcolo

Stesse visite, stanze da 120 s, 800 visite, passaggi del Quest 2 sulla CPU (111 ms, 1,65 s di partenza, 10,5 ms per token già
ricevuto). Mesh entro 10 s:

| Regola | RTX 3090, 78 | 92 | 100 | GT 1030, 6 (entro 30 s) |
|---|---|---|---|---|
| nessun aiuto | 97% | 80% | 11% | 64% |
| **l'ultimo chiesto, l'Edge lo mette in fondo** | 97% | 91% | 89% | 83% |
| il più breve (servirebbe conoscerne la lunghezza prima) | 96% | 86% | 73% | 83% |
| il primo chiesto | 96% | 88% | 79% | 83% |

Altre due, su 300-400 visite: se l'Edge non lo mette in fondo l'aiuto non cambia quasi nulla (con 100 visori 15%, come senza); se il
visore se lo prende e l'Edge lo abbandona, con pochi visori è peggio (94,5% contro 98,2% con 84).

Il costo: qualche mesh lunga fatta dal visore arriva dopo 30 s (con 92 visori 98% entro 30 s invece di 100%).

## Come è fatto

- **Server** (solo MeshInPainting con `--batch` e i turni; `/health` `help`): la richiesta può dire un nome, `client=<id>`;
  `POST /help?client=<id>&state=on|off|done`. `Turns` mette gli aiutati dopo tutti e li salta nel giro di chi è fermo da 3 s. Con
  `done` la riga del log ha stato `by headset`: non è un errore.
- **App**: `ondevice.json` `help`, con `reserve`. `SceneObject` tiene insieme le due fonti in `MeshSequence`, ognuna con la sua
  posizione. In `ondemand_events.csv` `source` = `help`; in `reserve_events.csv` la riga è come quelle della riserva.
- **Visori simulati** (`benchmarks/headsets.py --help-from-headset`): il visore finto non ha il modello. Sa quanti token ha ogni mesh e
  quanto ci mette il Quest 2 vero: aspetta quel tempo e dice `done`. Il carico sul server è quello vero.
- **Calcolo** (`benchmarks/edge_model.py`): la stessa regola, con le stesse durate.
- **Sessione** (`quest.py session --reserve --help-from-headset`): aiutano il visore vero e i simulati di `--simulated`. Il riassunto conta a parte le
  mesh «finite dal visore con l'Edge pieno».
- **EdgeControl**: «Se è pieno»: «Aiuta il visore» / «Si aspetta», sotto «Se cade l'Edge» e visibile con la riserva accesa.

## Cosa non fa

Non sceglie cosa fare in base a dove si guarda, non genera due oggetti insieme sul visore, non passa agli altri visori ciò che ha
generato lui. Non usa la GPU del visore (la riserva è sulla CPU).
