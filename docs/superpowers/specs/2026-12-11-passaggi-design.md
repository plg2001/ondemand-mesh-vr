# Riempire, mostrare, spostare: progetto

11 dicembre 2026. Direzione scelta dall'utente («Sì, vai avanti») dopo l'analisi in `docs/analisi_svolta.md`
(misure e simulazione in `benchmarks/results/analisi_passaggi_20261211/`). Il prototipo usa e getta di quell'analisi
(`fastdec.py`: decoder di MeshInPainting con cache fissa, CUDA graph e gruppo, stessi token del riferimento) è il punto
di partenza tecnico.

## Intento

Nella generazione autoregressiva il costo si paga **a passaggio del decoder**, quasi fisso, e lo stato tra un passaggio e
l'altro sono i token già generati (meno di 1 KB). La tesi diventa: un sistema visore–Edge progettato attorno al
passaggio. Il prototipo va portato a quel punto e misurato col visore:

1. **riempire** il passaggio sull'Edge: più oggetti per passaggio, passaggio registrato come CUDA graph;
2. **mostrare** la mesh mentre nasce: i token arrivano al visore e la mesh cresce sotto gli occhi;
3. **spostare** il lavoro: encoder sempre sull'Edge; decoder sul visore solo come riserva, che riprende dai token già
   arrivati se l'Edge sparisce, cedendo il passo al disegno per non far crollare gli fps.

## Obiettivi (misurabili)

1. **Stesse mesh di oggi**: token identici a `MeshInPaintingReference` (fp32), da solo e in gruppo.
2. **Scena di `demo_room` (12 oggetti) almeno 5 volte più veloce** sulla stessa GT 1030 (oggi 202 s; simulazione 25 s).
3. **Primo pezzo visibile entro 1 s** dalla richiesta, con il server Edge (simulazione: 0,3 s più la rete).
4. **72 fps** nel visore quando genera l'Edge (come oggi).
5. **Riserva**: con l'Edge spento a metà generazione l'oggetto si completa sul visore, con la stessa mesh; mentre il
   visore genera, fps più alti dei 19 di oggi (misura del compromesso fps / velocità).
6. Tutto avviabile e misurabile da **EdgeControl** e dalle sessioni di `quest.py`, come oggi.

## Non-obiettivi

- la qualità delle mesh (stessi token: resta quella di MeshInPainting);
- FastMesh, MeshAnything V2, TreeMeshGPT sul motore nuovo; più Edge; addestramento;
- il gruppo sulla CPU del Quest (fase facoltativa in fondo, solo se resta tempo).

## Anti-obiettivi (fallimento anche se "funziona")

- mesh diverse da quelle di oggi;
- rompere ciò che c'è: l'APK installato, il server di oggi, la prova sul Quest di Claudia del 16 dicembre;
- passaggi da ricordare a mano (la modalità segue ciò che si avvia, come per il visore da solo);
- testo esplicativo in più in EdgeControl (solo etichette e stato);
- modifiche al codice di Claudia o degli altri repository originali.

## Vincoli

- GT 1030, 2 GB: decoder e speculatore in fp32 0,69 GB + cache (46 KB a posizione a riga in fp32; 8 righe × 1536
  posizioni = 0,57 GB): ci sta, misurato con 6 righe. Encoder RADIO sulla CPU su questo PC (2-3,6 s a schizzo).
- fp32, non fp16: sulla GT 1030 è anche più veloce (Pascal) e dà token identici; in fp16 i gruppi cambiano i
  quasi-pareggi.
- Windows, torch 2.7.1+cu118: CUDA graph verificati su questo PC.
- Fasi 2-3 richiedono una nuova APK; le sessioni sul visore le fa l'utente.
- Il server deve restare compatibile con l'APK di oggi: senza le opzioni nuove si comporta come adesso.

## Approcci considerati

| | Scelto: A. Riempire, mostrare, spostare | B. Il visore da solo a 72 fps | C. Studio di politica di offloading |
|---|---|---|---|
| In breve | motore a passaggi sull'Edge, streaming dei token, split del prof come riserva | gruppo e calcolo distribuito tra i fotogrammi in Sentis, forse un runtime nativo | modello e simulazione di N visori su un Edge |
| Perché sì / no | guadagni già misurati, basso rischio, riusa codice esistente | ogni passo misurabile solo sul Quest, scheduling di Sentis poco controllabile, guadagni incerti | poco tangibile, nessuna dimostrazione nel visore |

Di B entra la parte più economica (cedere il passo al disegno nella riserva, fase 3); di C la misura di capacità
(fase 4).

## Come è fatto

### Fase 1: il motore dei passaggi (Edge, solo Python)

- **Modulo nuovo** `models/mesh_wrappers/passes.py`: il decoder di MeshInPainting dal pacchetto per il visore
  (`checkpoints/ondevice/meshinpainting/`, esportato al primo avvio se manca, come fa `--batch` di MeshPad), in fp32,
  con **cache delle chiavi di dimensione fissa** per righe e posizioni, e il passaggio registrato come **CUDA graph**:
  un graph per numero di righe (1, 2, 4, 8, righe vuote mascherate) e per capacità della cache (512, 1024, 1536, 2048
  posizioni), scelto il più piccolo che basta.
- **Gruppo continuo** come `meshpad_batch.py` (riusato il modello: `Batch` + `BatchWorker`, futures): un oggetto entra tra
  due passaggi; il suo prefill e il suo **primo passo** (quello con il bos ripetuto, 4 token) li fa da solo, fuori dal
  graph; poi nel gruppo ogni riga porta al più 3 token. Esce quando finisce; l'ultima riga prende il suo posto.
- **Encoder**: come oggi (CPU su questo PC, GPU dove ci sta). Le condizioni si tengono in memoria per schizzo (hash dei
  byte del PNG): la seconda richiesta dello stesso oggetto non ricodifica. Con `--scene` il server codifica tutti gli
  schizzi della scena all'avvio.
- **Server**: `--batch N` con `--model meshinpainting` (l'opzione che MeshPad ha già; N righe, ridotte se la memoria
  della GPU ne tiene meno). Senza `--batch` il server è quello di oggi. `/health` dice `engine` e `max_batch` (l'app già apre fino a `max_batch` richieste). Anche
  l'APK di oggi ne approfitta: le sue richieste ricevono il solito `.glb`, solo prima. Verificata la fase 1, il motore
  nuovo diventa quello predefinito di MeshInPainting sull'Edge; quello di oggi resta un'opzione per i confronti.
- **Verifiche**: test con un ShapeLlama minuscolo a pesi casuali (CPU, senza graph): stessi token di
  `MeshInPaintingReference`, da solo, in gruppo, con oggetti che entrano a passaggi diversi; sui pesi veri (se presenti)
  scatola e lampada uguali al riferimento, e un gruppo di oggetti diversi uguale ai singoli.
- **Misura**: la scena da 12 oggetti mandata al server come farebbe il visore (tutti insieme e uno ogni 2 s), oggi contro
  motore nuovo, stesse mesh (confronto dei triangoli), tempi per oggetto e totale.

### Fase 2: la mesh che cresce (server + app, nuova APK)

- **Protocollo**: `POST /reconstruct?format=sketch&object_id=…&stream=1` risponde a pezzi (HTTP chunked), una riga JSON
  per passaggio con i token nuovi, `{"t":[…]}`, e una riga finale `{"done":{…}}` con quello che oggi va nelle
  intestazioni `X-*` (tempi, token, triangoli, F-score). Finché la richiesta aspetta un posto nel gruppo il server manda
  una riga `{"wait":n}` al secondo (così il visore distingue "in coda" da "Edge sparito"). Un errore a metà è una riga
  `{"error":…,"status":…}`: un 504 (tempo scaduto) lascia la mesh parziale, segnata incompleta. Senza `stream=1` la
  risposta è il solito `.glb`. `/health` dice `stream: true`.
- **App**: `EdgeClient` legge la risposta mentre arriva (`DownloadHandlerScript`); `SceneObject` tiene i token, li
  trasforma in triangoli con `MeshPadSampling.Detokenize` (lo stesso del percorso sul visore) e aggiorna una mesh a
  facce piatte al più ogni 100 ms, con `RuntimeMeshLoader.ShowMesh` come le mesh fatte sul visore. La mesh si mostra nel
  sistema del modello (le mesh finite lo riempiono già: centro entro 0,4%, lato lungo 0,992 su 10 oggetti su 12) e alla
  fine prende la trasformazione esatta del server (`canonical`), quindi la mesh finale è quella di oggi. Lo schizzo
  resta visibile finché non c'è il primo triangolo. Lo streaming si usa da solo quando `/health` lo offre.
- **Misure nuove** nell'app e nei CSV: dalla richiesta e **dall'ingresso in vista** al primo triangolo e alla mesh
  completa (`ondemand_events.csv`, `edge_timings.csv`); `quest_report`, il riepilogo di EdgeControl e
  `benchmarks.thesis_table` le mostrano.
- **Scelte fatte costruendola** (12 dicembre): i triangoli si ricavano con un decodificatore che va avanti un token alla
  volta (`StripDecoder`, verificato uguale a `Detokenize`, che a ogni chiamata occupa 0,6 MB: troppo per farlo dieci volte
  al secondo su otto oggetti); la mesh che cresce scarta i triangoli vuoti o doppi come fa il server; **l'inizio di ogni
  generazione** (prefill e primo passo), che dipende solo dallo schizzo, si calcola prima e si tiene: un oggetto entra nel
  gruppo in 5 ms invece di 250, e con otto oggetti chiesti insieme il primo pezzo di tutti arriva entro 0,2 s invece di
  2-3 s; la sessione aspetta che l'Edge abbia preparato gli schizzi prima di far partire l'app; su una GPU sotto i 4 GB
  le **righe della cache sono corte** (1280 posizioni invece di 2048), così ne entrano 8 anche con gli altri programmi
  aperti, e una sequenza che riempie la sua riga prosegue, con gli stessi token, in una riga lunga quando le altre hanno
  finito.

### Fase 3: la riserva sul visore (app, nuova APK)

- **Condizioni sul visore senza encoder**: per la scena nota ci sono già (`cond_<scena>.safetensors` del pacchetto);
  per uno schizzo nuovo l'Edge le manda con `GET /condition?object_id=…` (fp16, 299 KB). Il visore carica solo decoder e
  speculatore (3,5 s, 0,65 GB) all'avvio, quando la riserva è attiva.
- **Subentro**: se durante uno streaming non arriva nessuna riga per 2 s (token o `wait`) o la connessione cade, il
  visore riprende **dai token ricevuti**: prefill di prefisso e token a blocchi con il passo che il runtime ha già
  (accetta qualunque numero di token), poi continua da solo. Se l'Edge è già giù quando un oggetto entra in vista, il
  visore lo genera da capo. Gli oggetti successivi tornano all'Edge appena `/health` risponde. Il decoder sul visore usa
  la CPU (la più veloce misurata: 110 ms a passaggio contro 684 della GPU).
- **Cedere il passo al disegno**: il passo sul visore eseguito qualche strato per fotogramma (`Worker.ScheduleIterable`
  di Sentis, presente nella versione installata), con un tempo massimo per fotogramma; misura del compromesso fps /
  token al secondo (oggi 19 fps e 25 token/s).
- **Verifiche**: autotest nell'editor (stessa mesh con subentro a metà, contro il riferimento Python che riprende dallo
  stesso punto); sul visore la prova "si spegne il server a metà".

### Fase 4: capacità

- `benchmarks/edge_load.py`: N visori simulati dal PC che chiedono la scena (sguardi registrati o a intervalli) al
  server, in streaming; latenza al primo pezzo e alla fine in funzione di N, per server di oggi, motore senza gruppo,
  motore con gruppo. Su questo PC e, se possibile, sul PC del laboratorio.

### Fase 5 (facoltativa)

MeshPad sullo stesso motore; gruppo sulla CPU del Quest.

### EdgeControl

Pagina Sessione, posto Edge, modello MeshInPainting: un tasto «Motore» (oggi / passaggi) e il numero di oggetti insieme;
lo streaming non ha un tasto (lo decide `/health`). Riserva sul visore: una casella tra le opzioni del posto Edge. I
Risultati mostrano primo pezzo e mesh completa. `tests/test_control_app.py` controlla le opzioni nuove come le altre.

### Lavoro e consegne

- Ramo `passaggi`, da `main`. **`main`, l'APK installato e il disco D: restano come sono fino alla prova del 16
  dicembre**; dopo, unione su richiesta. Niente commit né push senza richiesta. Se la fase 1 è pronta e verificata
  prima del 16, la si può mostrare a Claudia con l'APK di oggi (nessuna nuova APK): decide l'utente.
- Ordine: fase 1 (solo PC, nessun visore), poi 2, 3, 4. Alla fine di ogni fase: test, misure in
  `benchmarks/results/`, `stato_progetto.md` aggiornato, `CLAUDE.md` e README per le parti nuove.
- Le sessioni sul visore (fasi 2 e 3) le lancia l'utente; per ciascuna una scheda breve come `docs/prova_quest.md`.

## Lasciato a chi costruisce

Dimensioni esatte dei bucket del graph, frequenza di aggiornamento della mesh, dimensione dei blocchi del subentro,
nomi dei campi JSON, tempo massimo per fotogramma della riserva: si scelgono misurando.
