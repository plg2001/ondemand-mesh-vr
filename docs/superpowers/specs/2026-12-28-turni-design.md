# Gli oggetti a turno: progetto

28 dicembre 2026. La misura dei visori simulati (stato_progetto §0.34) dice che cosa cede per primo quando l'Edge serve più
visori: **il primo pezzo, non la mesh**. Un passaggio del decoder porta 8 oggetti; due persone che si guardano intorno nello stesso
momento ne chiedono di più, e di chi arriva dopo non si vede niente finché la mesh di un altro non è finita. Eppure per
mostrare qualcosa basta un passaggio, 50 ms. L'utente ha scelto di cominciare da qui («Server»).

## Intento

Alzare il numero di visori a parità di computer, senza toccare il modello né l'app: chi arriva vede subito il primo pezzo, e le mesh
arrivano intere quasi negli stessi tempi di prima.

Che cosa sarebbe un fallimento anche se funzionasse: mesh cominciate che restano ferme a lungo sotto gli occhi di chi le guarda.
Per questo «ferma» si misura, accanto al primo pezzo e alla mesh intera.

## La regola

A ogni passaggio, quando gli oggetti sono più dei posti (`models/mesh_wrappers/turns.py`):

1. **chi è appena arrivato** passa davanti, per un turno: 5 passaggi, circa 0,3 s sulla GT 1030, che bastano per 5 triangoli. Una
   scheda più veloce ne fa di più nello stesso tempo: un turno dura un quarto di secondo, circa 25 passaggi sulla RTX 3090;
2. **un posto gira** tra gli oggetti fermi da 3 s, prima chi è fermo da più tempo, 5 passaggi a testa su qualunque scheda;
3. **tutti gli altri posti** vanno in ordine di arrivo.

Chi lascia il posto conserva quello che ha fatto finora (la cache KV, da 10 a 55 MB) e riprende da lì: la mesh è identica. Una scheda
da almeno 4 GB lo tiene nella sua memoria, in un quarto di quella rimasta libera; sulle altre, e quando quel quarto è pieno, passa
nella memoria del PC. Sulla GT 1030 costa 4-21 ms, meno di un passaggio. Un visore può quindi tenere aperte il doppio delle
richieste, 16: tutta la stanza.

## Le alternative, calcolate

GT 1030, stanze da 120 s, da 350 a 1000 visite per caso, prima di scrivere il codice. Quota degli oggetti in tempo con 3 visori:

| Regola | Primo pezzo entro 1 s | Mesh entro 20 s | Mesh entro 30 s | Ferma, 95% |
|---|---|---|---|---|
| in ordine di arrivo (com'era) | 74% | 90% | 99% | mai |
| il primo pezzo subito, poi in ordine | 100% | 89% | 99% | 9,4 s |
| turni uguali per tutti, 20 passaggi (8 richieste per visore) | 96% | 79% | 89% | 7,4 s |
| **scelta**: il primo pezzo subito, un posto che gira, il resto in ordine | 100% | 88% | 99% | 3,4 s |

- **Turni uguali per tutti**: finiscono tutti tardi, perché nessuno finisce presto.
- **Prima chi finisce prima**: il 49% entro 10 s invece del 42, ma quanto è lungo un oggetto non si sa in anticipo.
- **Nessuno fermo più di 3 s, senza limite ai posti che girano**: con 7 visori si passa il tempo a spostare oggetti (31 spostamenti
  a testa) e solo il 9% delle mesh arriva entro 30 s. Da qui il limite di un posto solo.
- **8 richieste per visore invece di 16**: con 4 visori il primo pezzo entro 1 s scende dal 100 al 94%, perché le attese si spostano
  nel visore, dove il server non le vede.

## Su una scheda veloce la prima versione non andava bene

La prima versione passava sempre dalla memoria del PC e dava a chi gira un turno lungo come il primo. Sulla GT 1030 va bene; il calcolo
per la RTX 3090, fatto dopo la misura, ha mostrato di no: là un passaggio dura 10 ms, spostare un oggetto altrettanto (con i tempi della
GT 1030), e intanto aspettano tutti i posti. Previsione con 8 posti e 30 visori, stanze da 120 s, 400-600 visite per caso:

| Dove resta chi è in pausa | Passaggi di chi arriva / di chi gira | Mesh entro 10 s | Ferma, 95% |
|---|---|---|---|
| nessuna pausa: in ordine di arrivo | – | 90% | mai |
| memoria del PC (prima versione) | 25 / 25 | 57% | 16,4 s |
| memoria del PC | 5 / 5 | 14% | – |
| memoria della scheda | 25 / 25 | 84% | 8,4 s |
| **memoria della scheda (scelta)** | **25 / 5** | 85% | 3,3 s |
| memoria della scheda | 5 / 5 | 87% | 3,3 s |

**Ricalcolato il 29 dicembre**, dopo la misura sulla RTX 3090, con il calcolo che conta anche la sequenza più lunga di ogni passaggio (README 9.3h; 2000
visite): mesh entro 10 s 75% in ordine, 26% con la prima versione, 67% con quella scelta, 71% con 5 / 5 nella memoria della scheda; con 20 visori 98%, 93%, 97% e
98%. I numeri scendono tutti, la scelta resta la stessa.

Tra le ultime due la differenza è piccola: 25 passaggi al primo turno lasciano in vista 12-25 triangoli invece di 5. Quanto costa una
copia dentro la RTX 3090 è stimato, 0,5 ms (sulla GT 1030, che ha una memoria venti volte più lenta, 1 ms misurato).

## Che cosa resta fuori

- **La precedenza a ciò che si guarda**: serve sapere dove guarda la testa, che l'app oggi non registra né manda.
- **Un oggetto più lungo della riga corta** (circa 1070 token) sulle GPU piccole: finché aspetta una riga lunga non entra nessuno, come
  prima. Con gli oggetti di `demo_room` (al massimo 885 token) non succede.
- **L'app**: al primo pezzo toglie lo schizzo, quindi durante una pausa si vedono pochi triangoli e nient'altro. Lasciare lo schizzo
  finché la mesh è intera sarebbe una modifica piccola, ma visiva: prima il disegno all'utente, poi l'APK.

## Come si verifica

1. **Stessa mesh**: ogni oggetto messo in pausa e ripreso ha gli stessi token di quando gira da solo (`tests/test_passes_turns.py`, e con i
   pesi veri `models/check_passes.py`, che `docker/run.sh --only headsets` rifà sul PC del laboratorio).
2. **La regola da sola**: `tests/test_turns.py`, senza modello.
3. **Prima e dopo**: gli stessi visori simulati, negli stessi istanti, con il server vero; la regola vecchia resta con `--no-turns` (EdgeControl:
   Sessione, «Insieme», «a turno»). Controprova: lo stesso server con `--no-turns`, 3 visori.
4. **Il calcolo** (`benchmarks/edge_model.py`) usa lo stesso file della regola: prima ritrova la misura, poi conta su 2000 visite.
