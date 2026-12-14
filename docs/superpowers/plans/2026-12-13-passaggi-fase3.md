# Fase 3: la riserva sul visore. Piano

Progetto: `docs/superpowers/specs/2026-12-11-passaggi-design.md` (fase 3). Via dell'utente: 13 dicembre («Vai con la fase 3»).

**Obiettivo**: se l'Edge sparisce mentre genera, il visore finisce la mesh dai token già ricevuti; se è già sparito, genera
da solo gli oggetti che entrano in vista. Quando l'Edge torna, gli oggetti successivi li fa di nuovo lui.

## Vincoli

- Ramo `worktree-riserva`; niente commit, push o installazioni senza richiesta; mai la riga `Co-Authored-By`.
- `main` resta com'è fino a che la prova sul visore non è fatta (il 16 dicembre c'è la prova con Claudia).
- Sessioni e installazioni sul visore le fa solo l'utente.
- Test prima del codice; `pytest -q tests` senza pesi né GPU.

## Misure di partenza (Quest 2, CPU fp32, sessioni del 4 e 11 dicembre)

- prefill di 202 posizioni 1,5-1,9 s (circa 8,7 ms a posizione); un passaggio da 3 token 107-126 ms;
- decoder e speculatore 654 MB, caricati in 3,4 s; fps mediana 19-23 durante la generazione;
- `KvCache.Append` sul backend CPU chiama `CompleteAllPendingOperations`: il thread principale aspetta ogni passaggio.

Subentro atteso: rilevamento (0 s se la connessione cade, 2 s se tace) + prefill 1,7 s + 9 ms per token ricevuto.

## Scelte che precisano il progetto

- **Condizioni**: `POST /condition` con il PNG (non `GET` con l'id): vale per qualunque schizzo, anche non di scena. L'Edge
  le ha già, per costruzione. fp16, 299 KB. L'app le chiede quando l'Edge risponde e le tiene anche su disco, così la
  riserva funziona pure se all'avvio successivo l'Edge è spento.
- **Impostazioni**: `ondevice.json` con `reserve: true`: l'app usa l'Edge e carica il decoder come riserva.
- **Oggetti interrotti**: i pezzi già arrivati restano visibili in attesa del turno; il visore ne fa uno alla volta, dal
  più centrale. Se l'Edge torna prima del turno, l'oggetto riparte sull'Edge.
- **Prova ripetibile**: `quest.py session wifi --edge-off-after S` uccide davvero il server S secondi dopo la prima
  richiesta; `--edge-back-after S` lo riaccende. Chi ha il visore in testa non deve toccare il PC.

## Compiti

1. **Riprendere una generazione** — Python (`DecoderReference.sample_tokens(resume=)`, riferimento) e C#
   (`GenerateOptions.Resume`): prefill, bos ripetuto e token a blocchi, poi la generazione normale. Verifica: da qualunque
   punto, gli stessi token della generazione intera (modello piccolo nei test; pesi veri con `--check`; autotest Unity).
2. **Non fermare il disegno** — si aspettano i logit senza bloccare e solo dopo si scrive la cache; il passaggio si lancia a
   fette (`Worker.ScheduleIterable`) con un tempo massimo per fotogramma. Misura nell'editor: tempo bloccato prima e dopo.
3. **Server** — `POST /condition`; `/health` `condition`.
4. **App** — silenzio di 2 s = Edge perso; passaggio di mano in `SceneObject`; turni in `PointCloudScene`; righe e
   colonne nuove nei CSV; pannello.
5. **`quest.py`, riassunti, EdgeControl** — riserva nella sessione, spegnimento programmato, chi ha finito cosa.
6. **Prove** — scena in Unity con il server ucciso a metà, confronto con le mesh intere; tutta la suite.
7. **APK e scheda** per la prova sul visore; appunti.

## A che punto è (13 dicembre)

**Provata sul Quest 2 e unita a `main` il 14 dicembre** (72 fps mentre genera il visore, `quest/20261214_110459_wifi`). Sotto, lo stato
prima della prova.

- Compiti 1-5 scritti e provati sul PC: ripresa (Python e C#, pesi veri), attesa che non blocca, passaggi a fette, cache che
  cresce uno strato alla volta, `POST /condition`, app, `quest.py session --reserve --edge-off-after`, riassunti, EdgeControl
  («Riserva» nella pagina Sessione).
- Scena in Unity con il server ucciso dopo 5 s, versione finale: 12 mesh su 12 uguali a quelle dell'Edge intero (8 finite, 2
  fatte dal codice del visore), ripresa in 0,9-2,2 s, 83-97 ms a passaggio, 72 fotogrammi al secondo (PC, senza il disegno della
  scena), thread principale mai trattenuto più di 15 ms.
- Provati anche l'Edge muto, riacceso e ucciso dopo 2 s, mentre il modello si carica: 12 su 12 ogni volta
  (`benchmarks/results/riserva_scena_20261213`). Difetti trovati e corretti: posizione sbagliata dopo due interruzioni; Edge
  appena riacceso dato per perso a ripetizione; condizioni chieste troppo tardi.
- Autotest di tutti e quattro i modelli sul visore dopo le modifiche al codice comune: passati.
- APK costruita il 13 dicembre alle 17:39 (`unity/OnDemandMeshVR/Builds/OnDemandMeshVR.apk` di questa copia, stessa firma di quella di
  `main`), **non installata**: la mette la prima sessione. Suite: 284 test passati.
- **Prima prova sul Quest 2 (14 dicembre, `quest/20261214_095345_wifi`, chiusa senza salvare il riassunto): la riserva non è partita.** L'Edge
  si è spento dopo 10 s come previsto e i pezzi sono rimasti, ma la riserva si era già spenta all'avvio: sul visore la scena si
  carica in decimi di secondo, `/health` risponde nel mezzo e `FetchConditionsAsync` prendeva la prima condizione prima che il
  pacchetto fosse aperto, scambiandola per quella di un altro modello («no reserve»). Nell'editor i file si leggono subito e non
  si vedeva. Corretto (`OnDeviceReconstructor.KnowsPackage`); la prova in Unity ora rallenta la lettura
  (`PointCloudIO.SecondsPerFile`): senza correzione stesso messaggio del visore, con la correzione 12 mesh su 12. APK nuova del 14 dicembre, 10:17 (accanto quella di prima,
  `OnDemandMeshVR_13dic_riserva.apk`), non installata; 284 test passati.
- Resta la prova sul visore (`docs/prova_fase3.md`), poi l'unione a `main`. Se il disegno va ancora a scatti: provare
  `--frame-ms` più piccolo, poi meno thread per Sentis (`JobsUtility.JobWorkerCount`).
