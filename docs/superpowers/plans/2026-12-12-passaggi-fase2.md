# Fase 2, la mesh che cresce nel visore: piano di implementazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** mentre il motore a passaggi genera, i token arrivano al visore e la mesh cresce sotto gli occhi: primo pezzo
visibile entro 1 s dalla richiesta, mesh finale identica a quella di oggi.

**Architecture:** il thread del motore (`PassWorker`) consegna i token nuovi dopo ogni passaggio; il server li manda a
righe JSON in una risposta HTTP a pezzi (`stream=1`), con una riga finale che contiene tempi, accuratezza e la
trasformazione esatta della mesh finita; l'app li trasforma in triangoli uno a uno (decodificatore a strisce
incrementale), aggiorna una mesh viva e alla fine la sostituisce con quella definitiva. `/health` dice `stream`: l'app
decide da sola, le app e i server di oggi continuano a capirsi.

**Tech Stack:** Python 3.11, FastAPI / Starlette (`StreamingResponse`); Unity 6.3, C# (`UnityWebRequest` +
`DownloadHandlerScript`); EdgeControl (C# / WinForms).

**Spec:** `docs/superpowers/specs/2026-12-11-passaggi-design.md` (fase 2).

## Global Constraints

- La mesh finale è quella di oggi: stessi triangoli del `.glb` del server per lo stesso oggetto, entro 1e-4 nel sistema
  dell'oggetto.
- Server e app di oggi restano compatibili: senza `stream=1` la risposta è il solito `.glb`; l'app usa lo streaming solo
  se `/health` dice `stream: true`.
- La mesh viva si aggiorna al più ogni 100 ms; nessuna allocazione grande a ogni aggiornamento (il visore non deve
  scattare per la raccolta della memoria).
- Codice originale intoccato; nessun pacchetto nuovo; `pytest -q tests` senza pesi e senza GPU.
- Ramo `worktree-passaggi`; niente commit né push senza richiesta; mai la riga `Co-Authored-By`.
- `main` e l'APK di `main` fermi fino al 16 dicembre: la nuova APK si costruisce solo nel worktree e non si installa.
- EdgeControl: solo etichette e stato, 1366×768; testi italiani, codice e commenti in inglese.

## Review Focus

- **Chi guarda se ne va a metà** (app chiusa, visore in standby): il server deve togliere l'oggetto dal gruppo, non
  finirlo per nessuno. Test in Task 1 (`on_tokens` che risponde `False`).
- **Server che rinuncia a metà** (limite di tempo, 504): la mesh parziale resta visibile, segnata incompleta, e
  l'oggetto non viene richiesto di nuovo. Controllo in Task 3.
- **Striscia interrotta** (token speciale dopo meno di 3 vertici): il decodificatore incrementale deve fermarsi
  esattamente dove si ferma quello di oggi. Test in Task 2 (confronto con `Detokenize` su sequenze vere e casuali).
- **CSV scritti da un'app precedente sul visore**: colonne nuove sotto un'intestazione vecchia falserebbero i
  riassunti: il file vecchio va messo da parte, come fa già il percorso sul visore. Test in Task 2.
- **Server senza streaming con un'app nuova** (mock, altri modelli, server vecchio): l'app deve comportarsi come oggi.
  Controllo in Task 3.

---

### Task 1: il server manda i token mentre nascono

**Files:**
- Modify: `models/mesh_wrappers/passes.py` (`PassWorker.submit(..., on_tokens=None)`)
- Modify: `edge/reconstruction.py` (`PassesBackend.streams = True`, `reconstruct_sketch(strokes, seed=0,
  on_tokens=None)`; `info["centre"]`, `info["scale"]` = la trasformazione di `canonical`)
- Modify: `edge/server.py` (`stream` in `/health`; `POST /reconstruct?format=sketch&stream=1`; colonna
  `first_triangle_ms` nel log)
- Modify: `tests/test_passes.py`

**Interfaces:**
- Produces:
  - `on_tokens(ids: list[int]) -> Optional[bool]`, chiamata dal thread del motore con i token nuovi di quella
    sequenza (dopo l'ingresso e dopo ogni passaggio, tutti e in ordine, l'EOS compreso); `False` = chi ascoltava se ne
    è andato: la sequenza esce dal gruppo e il suo future riceve `passes.Cancelled`.
  - `/health`: `"stream": true` se `backend.streams`.
  - Risposta `application/x-ndjson`, una riga JSON per riga: `{"wait": n}` ogni secondo finché non arrivano token (n =
    richieste in coda), `{"t": [id, …]}` (id grezzi 0..131), poi una riga finale `{"done": {…}}` oppure
    `{"error": "…", "status": 504}`. `done`: `server_ms`, `queue_ms`, `inference_ms`, `tokens`, `steps`, `triangles`,
    `vertices`, `truncated`, `batch_max`, `label`, `centre` (3), `scale`, e se misurata `fscore`, `precision`,
    `recall`, `chamfer_l2`. Errori prima di cominciare (409, 400, immagine illeggibile) restano risposte HTTP normali;
    backend senza streaming → 400.
  - Stesso log e stessa mesh salvata (`--save-meshes`) della richiesta senza streaming.

- [ ] **Step 1: Write the failing tests** in `tests/test_passes.py` (pacchetto minuscolo, CPU):

```python
def test_worker_hands_out_tokens_as_they_come(tmp_path):
    # rows=2, 3 richieste con on_tokens = una lista per richiesta: la concatenazione == result.tokens del future,
    # almeno 2 consegne per sequenza, e la prima arriva prima che il future sia pronto

def test_listener_gone_frees_the_row(tmp_path):
    # on_tokens restituisce False alla seconda consegna: future -> Cancelled, il motore resta vuoto, la richiesta
    # successiva funziona

def test_server_streams_tokens_then_the_same_mesh(tmp_path, monkeypatch):
    # stream=1: righe "t" concatenate -> detokenize -> (p - centre) * scale == triangoli del .glb della stessa richiesta
    # senza stream (entro 1e-4); ultima riga "done" con triangles == X-Triangles; /health stream true

def test_server_stream_reports_a_failure(tmp_path):
    # time budget 1e-6: una riga finale {"error", "status": 504}; mock: stream=1 -> HTTP 400 e /health stream false
```

- [ ] **Step 2: Run** — Expected: FAIL. **Step 3: Implement** (coda `asyncio.Queue` riempita dal thread con
  `call_soon_threadsafe`; attesa con scadenza di 1 s per le righe `wait`; generazione in `asyncio.to_thread`).
- [ ] **Step 4: Run** `python -m pytest -q tests/test_passes.py` — Expected: PASS. **Step 5: Checkpoint** suite completa.
- [ ] **Step 6: Prova vera** con `curl -N` sul server vero (`--model meshinpainting --batch 8`, GT 1030): le righe
  arrivano man mano; annotare il tempo della prima riga `t` e del primo triangolo.

### Task 2: l'app riceve e fa crescere la mesh

**Files:**
- Create: `unity/OnDemandMeshVR/Assets/Scripts/StripDecoder.cs`, `GrowingMesh.cs`, `CsvLog.cs`, `TokenStream.cs`
- Modify: `EdgeClient.cs`, `SceneObject.cs`, `RuntimeMeshLoader.cs`, `PointCloudScene.cs`, `EdgeTimingLog.cs`,
  `OnDevice/OnDeviceReconstructor.cs` (usa `CsvLog`)
- Create: `unity/OnDemandMeshVR/Assets/Editor/StreamingSelfTest.cs` (prove senza server, poi il Task 3)
- Modify: `models/mesh_wrappers/ondevice.py` (gemello Python del decodificatore incrementale) e
  `tests/test_ondevice.py`

**Interfaces:**
- Produces:
  - `StripDecoder` (C#, e `ondevice.StripDecoder` in Python): `bool Add(int rawToken)` con gli id grezzi nell'ordine in
    cui arrivano (dopo il bos implicito), restituisce true quando completa un triangolo; `Triangles` = lista di float (9
    a triangolo) nel sistema del modello; si ferma per sempre alla prima interruzione che fermerebbe
    `loop_detokenize`.
  - `TokenStream` (parte pura: `Feed(byte[] data, int length)` → eventi `Tokens(int[])`, `Wait(int)`, `Done(...)`,
    `Error(string, int)`) e `DownloadHandlerScript` che la usa.
  - `EdgeClient.Health.stream`; `EdgeClient.ReconstructSketchStreamAsync(byte[] png, string objectId, Action<int[]>
    onTokens)` → `Response` con `Tokens`, `Centre`, `Scale`, `Triangles`, `FirstMs` (dall'invio al primo triangolo
    mostrato) e gli stessi campi di oggi.
  - `GrowingMesh`: `Add(int[] ids)`, `bool Update(double now)` (al più ogni 100 ms, aggiorna la mesh viva e dice se ha
    un triangolo); la mesh è una sola, riusata.
  - `RuntimeMeshLoader.ShowGrowing(Mesh)`, sostituita da `ShowMesh(finale)`.
  - CSV: `edge_timings.csv` + `first_ms`; `ondemand_events.csv` + `visible_to_first_ms` (senza streaming = la mesh).
    `CsvLog.Append(file, header, row)` mette da parte un file con un'altra intestazione.
  - Righe `[Progress] <id>: first piece after X.X s`.

- [ ] **Step 1: Failing tests**: in `tests/test_ondevice.py` il gemello Python `StripDecoder` contro `detokenize` su
  tutti i prefissi di sequenze vere (token di `exp3/generations.json` se presente, altrimenti casuali) e su sequenze
  casuali con strisce interrotte; in `StreamingSelfTest.cs` (batch, senza server) lo stesso in C# contro
  `MeshPadSampling.Detokenize`, `TokenStream` su byte spezzati a caso, `CsvLog` con un'intestazione vecchia.
- [ ] **Step 2: Run** pytest e l'autotest C# (`Unity.exe -batchmode -projectPath unity\OnDemandMeshVR -executeMethod
  StreamingSelfTest.RunFromCommandLine`) — Expected: FAIL. **Step 3: Implement.** **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: App**: `PointCloudScene` usa lo streaming quando `/health` `stream` e si mandano gli schizzi;
  `SceneObject` mostra la mesh viva dal primo triangolo (lo schizzo sparisce solo allora), alla riga `done` la mesh
  finale nel sistema dell'oggetto con `centre` / `scale` del server, in memoria per la cache come oggi; errore a metà:
  mesh parziale visibile, etichetta «incomplete», `TooSlow` non richiesto di nuovo; il pannello mostra anche i token.
- [ ] **Step 6: Compile** tutti gli script con il Roslyn di Unity (come `CLAUDE.md`) — Expected: nessun errore.

### Task 3: prova completa nell'editor con il server vero

**Files:**
- Modify: `unity/OnDemandMeshVR/Assets/Editor/StreamingSelfTest.cs` (`RunSceneFromCommandLine`)

- [ ] **Step 1: Implement**: in batch, entra in Play con `SampleScene`, tutti gli oggetti come in vista, server
  `http://127.0.0.1:8013` (`--model meshinpainting --batch 8`); per ogni oggetto: primo pezzo prima della fine, numero di
  triangoli che non diminuisce, mesh finale = `.glb` dello stesso oggetto (richiesto a parte) entro 1e-4; CSV con le
  colonne nuove; poi la stessa scena con il mock (niente streaming): tutto come oggi. Istantanee della mesh viva da una
  camera, se il rendering in batch lo permette.
- [ ] **Step 2: Run** con il server sulla GT 1030 — Expected: codice 0; annotare primo pezzo e fine per oggetto.

### Task 4: riassunti ed EdgeControl

**Files:**
- Modify: `benchmarks/quest_report.py` (primo pezzo in `summary.md` e `summary.json`: `first_s` per oggetto,
  mediana), `tools/quest/quest.py` (riga `first`), `benchmarks/thesis_table.py` (colonna «primo pezzo» dove misurato),
  i test del riassunto
- Modify: `tools/control/src/SessionReport.cs`, `ReportView.cs`, `SelfTest.cs`; rebuild `EdgeControl.exe`

- [ ] **Step 1: Failing tests**: CSV con le colonne nuove → `first_s`, mediana in `summary.json` e la riga «primo
  pezzo» in `summary.md`; CSV vecchi → nessun primo pezzo, nessun errore; selftest C# di `SessionReport` con `first_s`.
- [ ] **Step 2: Implement**: nei Risultati una tacca sulla barra del tempo di ogni oggetto al momento del primo pezzo e
  il numero «primo pezzo» tra quelli in alto, solo se misurato.
- [ ] **Step 3: Run** test, build, `--selftest`, `--snapshot` — Expected: pass, tutto in 1366×768.

### Task 5: nuova APK (solo nel worktree)

- [ ] **Step 1**: copiare `Library/` del progetto di `main` nel worktree (solo lettura per `main`), così Unity non
  reimporta tutto.
- [ ] **Step 2: Run** `Unity.exe -batchmode -quit -projectPath unity\OnDemandMeshVR -buildTarget Android -executeMethod
  QuestBuild.BuildFromCommandLine -logFile build.log` (in sottofondo, 15-35 min) — Expected: codice 0,
  `Builds/OnDemandMeshVR.apk` nel worktree; scartare i tre file che Unity modifica da solo.

### Task 6: documenti e scheda per il visore

- [ ] README (sezione 9.3b: streaming), copie di `CLAUDE.md` e `docs/stato_progetto.md` nel worktree, `docs/prova_fase2.md`
  (una pagina: installare la nuova APK, la sessione, cosa guardare, come tornare all'APK di `main`).
- [ ] **Checkpoint** `python -m pytest -q tests` — Expected: tutti passano.
