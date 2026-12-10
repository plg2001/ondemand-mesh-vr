# EdgeControl rinnovata: progetto

7 dicembre 2026. Bozzetto approvato: `.superpowers/brainstorm/1029-1796641123/content/sessione-dal-vivo.html`
(pagina «Sessione» durante una prova, dati veri del 4 dicembre).

## Intento

EdgeControl oggi è spoglia: tante maschere di opzioni, testi tecnici (la riga del comando), una console sempre aperta,
due pagine che si confondevano («Server» e «Modello sul visore»), i risultati come testo markdown. L'utente la usa per
quattro cose: **lanciare sessioni misurate** (sul visore o con il server Edge), **seguirle senza tenere il visore in
testa**, **leggere i risultati** e **mostrare il progetto** a Claudia e al relatore. La nuova EdgeControl deve fare queste
quattro cose in modo evidente e far vedere, mentre succede, quello che succede tra PC e visore.

## Obiettivi

1. Una sola pagina **Sessione** per le due modalità (server Edge, visore da solo): impostazioni in una riga di tasti,
   un solo «Avvia sessione», un solo «Termina e salva».
2. **La stanza vista dall'alto** è il cuore: i 12 oggetti disegnati con i loro punti veri, si scelgono cliccandoli e
   durante la prova mostrano lo stato (in coda, in generazione, pronto con la sua mesh, non riuscito).
3. **L'oggetto in lavorazione** con numeri grandi dal vivo: secondi, token, velocità, tempo per passo, confronto con
   l'ultima volta.
4. **Il visore dal vivo**: fps rispetto a 72, CPU e GPU come tracce degli ultimi minuti; temperatura, memoria libera,
   batteria, memoria dell'app.
5. **Le mesh pronte** con anteprima 3D vera, tempo, token, F-score.
6. **Risultati disegnati**: per sessione tabella con barre, galleria delle mesh, grafico degli fps; confronto tra due
   sessioni (per esempio CPU contro GPU).
7. **Il log in un cassetto** chiuso in una riga, aperto quando serve.
8. **Visore** e **Strumenti** rifatti nello stesso linguaggio.

## Non-obiettivi

- Cambiare tecnologia: resta WinForms su .NET Framework 4.8, un solo `EdgeControl.exe`, niente da installare.
- Cambiare cosa fanno `quest.py`, `edge.server` e l'app, se non per **esporre i dati** che la vista dal vivo usa.
- Un visualizzatore 3D completo: anteprime ombreggiate, al più girate trascinando col mouse.

## Anti-obiettivi (sarebbe un fallimento anche se funziona)

- Il look "fatto da un'AI" già rifiutato il 17 novembre: riquadri arrotondati con ombra, sfumature, icone su ogni
  pulsante, etichette maiuscole, testi uniti da « · », monospace per le etichette, frecce sui pulsanti, nero con verde
  acido.
- Testi di spiegazione visibili (16 novembre): solo etichette, valori, pulsanti, errori utili; spiegazioni al più nei
  tooltip.
- Perdere una funzione che c'è oggi: ogni opzione attuale resta raggiungibile.
- Un'app che sul PC di Claudia non parte o lascia processi orfani.

## Vincoli

- Schermo 1366×768 al 100% (tutto deve stare senza scorrere), scala con i DPI (`Theme.S`).
- `tools/control/build.py` (Roslyn, deterministico, `build.stamp`) e `tests/test_control_app.py`: ogni opzione
  `--xxx` scritta nel C# deve esistere negli argparse degli script.
- I processi restano nei job object (niente orfani); adb fuori dai job come oggi.
- La vista dal vivo legge solo: lo stdout di `quest.py session`, i file della cartella della sessione, `/health` e
  `/requests` del server, adb (monitor esistente), `nvidia-smi` (monitor esistente).

## Approcci considerati

1. **Stesse pagine, rifinite**: poco costo, ma resta un insieme di maschere. Scartato.
2. **Ripensata attorno alla sessione** (scelto dall'utente il 7 dicembre): pagina Sessione unica con stanza, strumenti
   dal vivo, anteprime 3D, risultati disegnati, log a cassetto; stessa tecnologia.
3. **Interfaccia web con vero 3D**: più libertà grafica, ma due linguaggi, un componente in più da installare e più
   fragile su un PC nuovo. Scartato.

## Linguaggio visivo

Resta il quadro da laboratorio (barra grigia con spie, verde avvia, rosso ferma, caratteri DIN), arricchito con due
vocabolari del progetto: la **planimetria** (la stanza) e il **registratore a carta** (le tracce del visore).

| Ruolo | Valore |
|---|---|
| Armadio (barra, strisce) | `#DCDED9`, chiaro `#E6E8E3`, filetti `#B2B6B0` / `#CED2CC` |
| Foglio (pagina) | `#FFFFFF`; griglia di carta `#EEF1ED`, linee forti `#DFE3DE` |
| Inchiostro | `#272C2E`, secondario `#5A6160`, spento `#969C96` |
| Avvia / ferma / attesa | verde `#1E7A46` (spia `#2EB55D`), rosso `#B42318` (spia `#E0352B`), ambra `#8A5A00` (spia `#F0A818`) |
| Penne delle tracce | fps verde `#1E7A46`, CPU inchiostro, GPU `#C4870C` |
| Mesh pronta nella stanza | `#3B4447` |
| Log | fondo `#2A2E30`, barra `#1F2325` (come la console di oggi) |

- **Caratteri**: Bahnschrift per nomi, titoli e numeri grandi (numeri tabulari); Segoe UI per didascalie e moduli;
  monospace solo dentro il log.
- **Controlli**: tasti a segmenti (il scelto pieno in inchiostro con testo bianco) al posto dei pallini; pulsanti
  verde/rosso/bianchi con angoli di 3 px, senza ombre; spie IEC; numeri grandi con l'unità piccola accanto; barre sottili.
- **Movimento**: solo la spia ambra che lampeggia sull'oggetto in generazione e l'anello di avanzamento nella stanza.

## Struttura

Barra a sinistra con quattro voci, ciascuna con spia e due righe di stato dal vivo:
**Sessione**, **Visore**, **Risultati**, **Strumenti**. «Server» e «Modello sul visore» confluiscono in Sessione.
In fondo a ogni pagina il **cassetto del log**.

### Sessione

Tre momenti, stessa pagina.

**Prima di avviare**
- Riga in alto: *Dove gira il modello* `[Server Edge | Visore da solo]`; *Modello* `[MeshPad | MeshInPainting |
  FastMesh | MeshAnything V2 | Altro…]` (Altro: TreeMeshGPT, metodo classico con la sua scelta, finto per le prove);
  per il visore *Calcolo* `[CPU | GPU]` `[fp32 | fp16]`; per l'Edge *Collegamento* `[Wi-Fi | Cavo USB | Simulatore]`.
  A destra il verde **Avvia sessione**; per l'Edge anche **Avvia solo il server** (uso libero e simulatore, come oggi).
- Stanza: clic su un oggetto lo sceglie o lo toglie; «tutti», «nessuno»; gli oggetti scelti in inchiostro, gli altri grigi.
- Colonna destra: **Opzioni** della modalità scelta, divise in poche righe (limiti in secondi e token; schizzi
  all'avvio, a richiesta, sul PC; lettura sincrona; anche senza guardarli. Per l'Edge: insieme fino a N, porta,
  dispositivo, precisione, variante, accuratezza, salva mesh, altre opzioni del server), e sotto la **previsione**: per
  ogni oggetto scelto il tempo dell'ultima sessione con lo stesso modello e lo stesso posto, se c'è.
- Il visore collegato allinea la modalità «Visore da solo» alle sue impostazioni (come oggi la pagina Modello sul visore).

**Durante** (il bozzetto approvato)
- Riga in alto bloccata; a destra «Annulla» (= termina senza salvare, con conferma) e il rosso **Termina e salva**.
- Stanza con gli stati dal vivo; colonna destra: oggetto in lavorazione, tracce del visore (ultimi 3 minuti), pronte.
- Con l'Edge l'oggetto in lavorazione mostra i passi del server e, tra le tracce, la GPU del PC accanto agli fps del
  visore; per gli oggetti pronti anche la rete.

**Dopo** (sessione salvata)
- La colonna destra mostra il riepilogo: pronte su scelte, tempo totale, mediana per oggetto, fps mediani mentre
  genera; **Apri in Risultati** e **Nuova sessione**. La stanza resta con le mesh.

### Visore

Strumenti a sinistra: batteria, temperatura, memoria e spazio liberi, fps dell'app se gira; collegamento (cavo, Wi-Fi,
tunnel); app installata e data, con avviso se l'APK sul PC è più nuova; **Modelli sul visore**: i pacchetti con le
dimensioni, quello attivo con la spia verde. A destra le azioni di oggi (Installa e avvia, Avvia, Riavvia, Chiudi;
dove l'app cerca il server; log Unity dal vivo; copia dei CSV; togli i modelli dal visore).

### Risultati

A sinistra l'elenco delle sessioni con i filtri di oggi. A destra la sessione disegnata: intestazione (modello, dove,
calcolo, data, durata), tabella per oggetto con barre dei tempi, token, F-score e anteprima della mesh, grafico degli
fps con i tratti di generazione ombreggiati, caricamento. Spuntando due sessioni, il **confronto**: per ogni oggetto
i due tempi, il rapporto, i due F-score. Azioni di oggi: apri cartella, apri summary.md, rigenera il riassunto, cancella.

### Strumenti

**Prepara il PC** come elenco di passi con la loro spia (ambiente Python, PyTorch, dipendenze, modelli e pesi, adb,
scena, test) ricavati dall'output di `setup_pc.py`; opzioni di oggi. **Altri comandi** e **Scorciatoie** come oggi.

### Cassetto del log

Chiuso: una riga scura in fondo con l'ultimo evento («15:26:13 scatola pronta in 3,3 s, 12 triangoli») e il numero di
righe; rosso se l'ultimo evento è un errore. Aperto: la console di oggi con le sue schede (Server, Richieste, Sessione,
Log visore, Comandi) e la riga di comando.

## Dati nuovi da esporre (fuori da EdgeControl)

- **App** (nuova APK): durante la generazione, circa una volta al secondo, una riga
  `[Progress] <id>: generating <token> tokens <passi> steps <secondi> s`; la riga `done` con token, passi, triangoli,
  secondi.
- **`quest.py session`**: scrive `events.jsonl` nella cartella della sessione (requested, progress, done, failed con i
  numeri). Sul visore, a ogni `done` copia l'OBJ con adb in `meshes/` e ne calcola l'F-score come il riassunto
  (`quest_report.ondevice_quality`); con l'Edge prende le righe del server (`/requests`).
- **`edge.server`**: `/health` aggiunge `current` (oggetto, secondi, passi) mentre genera.
- **`quest_report`**: scrive anche `summary.json` (gli stessi numeri di summary.md, strutturati) che Risultati disegna.
- Con l'APK vecchia la pagina funziona lo stesso: senza le righe di avanzamento l'oggetto in lavorazione mostra solo i
  secondi.

## Componenti C# nuovi

`KeySwitch` (tasti a segmenti), `Readout` (numero grande con unità e didascalia), `RoomPlan` (stanza: scene.json e
.xyz di Unity StreamingAssets, mesh dall'alto, stati, clic, etichette che non si sovrappongono), `StripChart` (tracce a
più penne con soglia, valori in coda, asse dei tempi), `MeshThumb` (OBJ e GLB disegnati in software con z-buffer,
luce come nel bozzetto, cache), `MeterBar`, `LogDrawer`, `SessionLive` (legge events.jsonl, fps.csv, /health; un solo
modello dati per la pagina Sessione).

## Testi

Italiano, frasi brevi, verbi sui pulsanti («Avvia sessione», «Termina e salva», «Annulla»), virgola decimale, unità
con lo spazio («3,3 s»), nessuna nota di spiegazione visibile.

## Scelte fatte rileggendo il progetto da costruttore

- **Previsione**: per ogni oggetto il tempo della sessione salvata più recente con lo stesso modello e lo stesso posto
  (visore CPU/GPU, Edge), letto dai CSV della sessione; nessuna previsione se non c'è.
- **Simulatore**: con il collegamento «Simulatore» è attivo solo «Avvia solo il server» (una sessione misurata
  richiede il visore), come oggi.
- **Confronto**: si usano le spunte che l'elenco ha già; con esattamente due sessioni spuntate il dettaglio diventa il
  confronto.
- **«Insieme fino a N»** compare solo con MeshPad sull'Edge, come oggi.
- **Sessioni vecchie** senza `summary.json`: Risultati lo crea con «Rigenera il riassunto», oppure ripiega sui CSV.

## Scelte lasciate al costruttore

Misure precise entro 1366×768; posizione delle etichette nella stanza; colore dello stato «non riuscito» (rosso del
quadro); ordine delle opzioni avanzate; quante righe di «Pronte» prima di scorrere.

## Rischi

- Cambia tutto insieme: si lavora a fasi, ogni fase verificata con `EdgeControl.exe --snapshot` e una sessione vera.
- Disegnare migliaia di punti: la stanza si disegna in una bitmap che si rifà solo quando cambia uno stato.
- La vista dal vivo completa richiede la nuova APK (vedi sopra).
