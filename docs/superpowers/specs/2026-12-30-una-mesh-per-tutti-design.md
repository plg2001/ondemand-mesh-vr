# Una mesh per tutti: progetto

30 dicembre 2026. È la prima delle tre idee per aumentare il numero di visori che un Edge può servire. Oggi, se due visori guardano la
stessa sedia, l'Edge la genera due volte, anche se viene identica: lo stesso schizzo dà sempre gli stessi token.

## Intento

Servire più visori con lo stesso computer quando più persone guardano gli stessi oggetti: il lavoro della scheda deve dipendere da
quanti **oggetti** ci sono, non da quanti visori li guardano.

- Chi chiede un oggetto che un altro sta già aspettando riceve subito i pezzi già fatti, poi segue gli altri.
- Chi lo chiede quando è finito lo riceve subito intero.
- Se chi l'ha chiesto per primo se ne va, la mesh continua per gli altri. Se se ne vanno tutti si ferma, come oggi.

Che cosa sarebbe un fallimento anche se funzionasse: un guadagno finto, misurato con visori che stanno tutti nella stessa stanza.
Per questo nella simulazione si dice quante persone ci sono in ogni stanza, e le stanze contano come diverse tra loro.

## Come si costruisce

Tre posti possibili:

| Dove | Pro | Contro |
|---|---|---|
| nel motore dei passaggi | vicino alla generazione | solo per MeshInPainting; chi segue occupa uno dei 512 posti per le richieste |
| nell'app | il server non cambia | i visori non si parlano: non sanno che cosa ha chiesto un altro |
| **nel server, sopra i modelli** (scelto) | vale per ogni modello; chi segue non occupa niente | le attese di chi segue vanno contate a parte |

`edge/sharing.py`: una mesh in corso o finita (`Making`) e chi la vuole; `Shared` le tiene per chiave. La chiave è **quello che il
modello riceve** (lo schizzo o i punti, e il seme), non il nome dell'oggetto: la stessa sedia in due stanze si genera una volta sola.
Restano in memoria le ultime 1000 mesh finite, finché il server è acceso: con quelle di MeshInPainting un centinaio di MB in tutto
(misurato).

Il protocollo non cambia: chi arriva a metà trova nella prima riga tutti i token fatti finora. L'app li sa già leggere, perché li riceve
così anche quando richiede un oggetto dopo aver perso l'Edge. Non serve una nuova APK, da verificare in Unity.

- `--no-share`: una mesh per ogni richiesta, com'era, per misurare che cosa cambia. Vale anche con `--encode-on-request`.
- `room=<nome>` in `POST /reconstruct`: la mesh si divide solo con chi dice la stessa stanza. Serve alle misure: `demo_room` ha 12
  schizzi e la simulazione ha bisogno di molte stanze diverse, e chi misura due volte la stessa scena la vuole rifatta.
- Nel registro delle richieste, colonna `made_for`: vuota per chi ha fatto generare la mesh, il numero di quella richiesta per chi l'ha
  avuta da lei. Le durate dei suoi passaggi restano vuote: la scheda non ha fatto niente per lui.

## La simulazione

`benchmarks/headsets.py --per-room K`: K persone girano insieme da una stanza all'altra e ognuna guarda gli oggetti con i tempi di un'altra
visita registrata. Con K = 1 i giri sono quelli di prima, uguali al millesimo: le misure già fatte restano confrontabili.
`benchmarks/edge_model.py` fa lo stesso conto con la coda calcolata.

**Ipotesi, da dichiarare**: entrano insieme. È il caso peggiore per chi divide: chi entrasse più tardi troverebbe le mesh già pronte.

## Che cosa si verifica

1. Token uguali per tutti, da chi arriva prima, a metà e dopo; con chi se ne va; con gli errori.
2. Con K = 1 il calcolo ridà i numeri di prima, tutti.
3. Il server vero con la GT 1030: 2 persone per stanza contro 1.
4. L'app in Unity: la mesh che arriva tutta insieme e quella presa a metà.
5. La RTX 3090: calcolata qui, da misurare in laboratorio (`bash docker/run.sh --only shared`: 120-180 visori a due a due, 240 a quattro a
   quattro in 60 stanze).

## Com'è andata

Lo stesso giorno, sulla GT 1030 (numeri e limiti nel README, 9.3i):

- due persone per stanza aspettano quanto una sola: mesh entro 30 s per il 96% degli oggetti con tre stanze e sei visori (95% con tre visori da soli); con
  `--no-share` il 39%;
- il calcolo ritrova la misura, 526 oggetti su 526. Per la RTX 3090 dà 78 stanze: 78, 156 o 312 visori con una, due o quattro persone in ognuna;
- l'app in Unity prende le mesh finite e quelle a metà senza modifiche;
- **il simulatore non bastava**: con centinaia di visori era lui in ritardo, perché usavano tutti lo stesso gruppo di connessioni. Ora ognuno ha le sue, e ogni misura
  scrive il ritardo del simulatore (`late_s`).

Il 31 dicembre, sulla RTX 3090 (`visori_rtx3090_condivise_20261231`): 120 visori a due a due e 240 a quattro a quattro, sempre 60 stanze, con il primo pezzo entro 1 s e
la mesh entro 10 s. Il calcolo ritrova tutti i 24.032 oggetti.
