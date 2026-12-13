# Prova della fase 2: la mesh cresce nel visore

Cosa cambia: guardando un oggetto, la sua mesh compare quasi subito e si completa pezzo per pezzo mentre l'Edge la
genera, e l'Edge ne genera fino a otto insieme. La mesh finita è quella di prima.

Provata il 13 dicembre sul Quest 2 (`benchmarks/results/quest/20261213_153943_wifi`): primo pezzo dopo 0,13 s, tutta la
stanza in 41 s, 72 fps. La scheda resta per rifarla.

Basta una sessione di due minuti. Il confronto con «prima» c'è già: è la sessione del 3 dicembre alle 16:20 (stessi 12
oggetti, stesso visore, Wi-Fi, un oggetto alla volta).

## Al PC

1. Aprire `EdgeControl.exe`.
2. Chiudere lo sfondo animato (Lively), Unity e i giochi: occupano la scheda video e rallentano l'Edge.
3. Quest 2 collegato col cavo. L'app non va installata a mano: se sul visore c'è ancora quella di prima, la sessione la
   aggiorna da sola (la prima volta ci mette un po' di più). I modelli copiati sul visore restano dove sono.
4. Pagina **Sessione**: **Server Edge**, **MeshInPainting**, **Wi-Fi**; sopra la stanza premere **tutti** (l'ultima volta
   era scelta solo la scatola); «Insieme» acceso, fino a 8 oggetti; Etichetta: `fase 2`.
5. **Avvia sessione**, poi **mettere subito il visore**, in piedi al centro della stanza, col cavo attaccato. L'app si
   chiude e dopo circa un minuto si riapre da sola: quello è il via. Nel frattempo si vede la schermata normale del Quest:
   **non aprire l'app a mano**, o comincerebbe prima che l'Edge sia pronto.

Il visore va messo subito perché durante la sessione l'app lavora anche se è appoggiato sul tavolo: gli oggetti che ha
davanti verrebbero generati prima di poterli vedere nascere.

## Col visore in testa

Gli oggetti stanno in cerchio, come le ore di un orologio con la scatola a ore 12:

| Ore | Oggetto | Ore | Oggetto |
|---|---|---|---|
| 12 | scatola | 6 | libreria |
| 1 | tavolo rotondo | 7 | cestino |
| 2 | panchina | 8 | tavolo |
| 3 | portatile | 9 | microonde |
| 4 | lampada | 10 | sedia |
| 5 | monitor | 11 | cilindro |

1. **Fermo sulla sedia (ore 10), finché non è finita: 10-20 secondi.** Il primo pezzo compare subito? Si capisce che cosa
   sta nascendo? Alla fine, quando la mesh finita prende il posto di quella in costruzione, si nota uno scatto?
2. **Un giro lento verso destra, 30-40 secondi,** due o tre secondi per oggetto. In alto nel pannello ci sono gli fps:
   guardare il numero più basso mentre c'è scritto «Reconstructing … together».
3. **Aspettare che spariscano tutti i disegni,** girandosi dove ne è rimasto qualcuno.
4. **Un secondo giro, veloce.** Le mesh già fatte devono essere lì subito, senza ricominciare da capo.
5. Togliere il visore e premere **Termina e salva**.

I tempi li registra l'app: non serve cronometrare.

## Cosa annotare

- Primo pezzo: subito, oppure si aspetta.
- Crescita: si capisce, oppure è confusa.
- Scatto finale: non si nota, oppure si nota (su quale oggetto). Il portatile è l'unico che di sicuro si sposta: il
  modello lo disegna più in basso.
- Fps più basso visto, e se l'immagine andava a scatti.

Come dovrebbe andare: primo pezzo entro mezzo secondo (di più se l'Edge ne sta già facendo otto); fps a 72, con qualche
calo breve; tutta la stanza in circa un minuto, contro i quasi quattro del 3 dicembre. Se gli fps restano sotto 60 c'è
qualcosa da sistemare.

## Facoltativa: senza Wi-Fi

In una seconda sessione (etichetta `fase 2 senza wifi`), così i numeri della prima restano puliti.

1. Aspettare che gli oggetti davanti siano finiti, poi spegnere il Wi-Fi del visore dal suo menu.
2. Girarsi: gli altri oggetti devono restare disegni, e il pannello dire «Edge NOT REACHABLE».
3. Riaccendere il Wi-Fi: entro una decina di secondi devono ripartire da soli.

## Nei risultati

In **Risultati** la sessione mostra in alto il tempo del **primo pezzo**, e su ogni barra una tacca nel momento in cui è
comparso; spuntandola insieme a quella del 3 dicembre si vede il confronto.
