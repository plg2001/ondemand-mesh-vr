# Prova della fase 3: il visore continua da solo

Cosa cambia: se l'Edge sparisce mentre genera, la mesh non si perde. Il visore la finisce da solo, dai pezzi già ricevuti.

**Provata il 14 dicembre** (`quest/20261214_110459_wifi`): funziona, 72 fps mentre genera il visore. Dallo stesso giorno è in `main`:
si usa l'`EdgeControl.exe` della cartella principale. Mancano una stanza intera e la prova senza Wi-Fi.

## Al PC

1. Aprire `EdgeControl.exe` della cartella del progetto.
2. Chiudere lo sfondo animato (Lively), Unity e i giochi. Quest 2 collegato col cavo.
3. Pagina **Sessione**: **Server Edge**, **MeshInPainting**, **Wi-Fi**; premere **tutti** sopra la stanza; Etichetta `fase 3`.
4. Riga **Riserva**: «sul visore» acceso; accendere **«spegni l'Edge dopo»** e lasciare **10** s.
5. **Avvia sessione**, poi mettere subito il visore. L'app nuova la installa la sessione. La prima volta può volerci un minuto
   in più. **Non aprire l'app a mano**: si apre da sola.

Dieci secondi dopo la prima richiesta il PC chiude davvero il server. Non serve toccare niente.

## Col visore in testa (2-3 minuti)

Gli oggetti sono in cerchio, come le ore di un orologio con la scatola a ore 12 (vedi `prova_fase2.md`).

1. **Appena si apre, girarsi piano verso destra**, due secondi per oggetto: così l'Edge ne ha diversi in corso quando si
   spegne.
2. Quando nel pannello compare **«Edge NOT REACHABLE»** (rosso) e **«The headset goes on by itself»** (giallo), **fermarsi su
   un oggetto a metà**. I pezzi già arrivati devono restare, e dopo qualche secondo ricominciare a crescere.
3. Guardare gli **fps** in alto nel pannello mentre cresce. Prima della fase 3, col modello sul visore, erano circa 19.
4. Girarsi verso un oggetto ancora disegno: quando arriva il suo turno il visore lo fa da zero.
5. Togliere il visore e premere **Termina e salva**. Non serve aspettare che finiscano tutti: uno alla volta ci vogliono
   alcuni minuti. Poi **aspettare il riepilogo** prima di chiudere EdgeControl, altrimenti la sessione non viene salvata.

## Cosa annotare

- Quando l'Edge sparisce: i pezzi restano? Si nota la pausa prima che ricomincino a crescere?
- Fps mentre il visore genera, e se l'immagine va a scatti.
- Se qualcosa resta bloccato, o torna disegno.

I tempi li registra l'app. In **Risultati** gli oggetti fatti dal visore hanno scritto «dal visore».

Come dovrebbe andare (misurato sul PC, il cui processore va quasi come quello del Quest): ripresa in circa 2 secondi dopo il
turno, poi circa 100 ms a passaggio, cioè 5-30 s a oggetto; stessa mesh che avrebbe fatto l'Edge. Gli fps sul visore sono
l'incognita: è la cosa più importante da vedere.

## Facoltativa: senza Wi-Fi davvero

Stessa sessione senza «spegni l'Edge dopo», etichetta `fase 3 wifi`: a metà stanza spegnere il Wi-Fi dal menu del Quest, e dopo
un po' riaccenderlo. Il visore deve accorgersene in due secondi; quando il Wi-Fi torna, gli oggetti successivi li fa l'Edge.

## Tornare all'app di prima

L'APK del 12 dicembre (fasi 1 e 2) è accanto a quella nuova, `OnDemandMeshVR_12dic.apk`: pagina Visore, «Altro APK…».
