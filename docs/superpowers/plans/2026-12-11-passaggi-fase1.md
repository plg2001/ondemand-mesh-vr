# Fase 1, il motore dei passaggi sull'Edge: piano di implementazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** il server Edge genera MeshInPainting (`spec_long`) a passaggi riempiti: più oggetti nello stesso passaggio del
decoder, passaggio registrato come CUDA graph, con **gli stessi token** del riferimento fp32 e del visore.

**Architecture:** un modulo nuovo `models/mesh_wrappers/passes.py` (motore + thread) sul pacchetto per il visore,
sul modello di `meshpad_batch.py` ma con cache di posizioni assolute (RoPE) di dimensione fissa e graph per numero di
righe e capacità; un backend del server `PassesBackend` scelto da `--batch N` con `--model meshinpainting` (come già
per MeshPad); un controllo sui pesi veri, una misura della scena, la riga «Insieme» di EdgeControl anche per
MeshInPainting.

**Tech Stack:** Python 3.11, torch 2.7.1 (CUDA graph), FastAPI; C# / WinForms per EdgeControl.

**Spec:** `docs/superpowers/specs/2026-12-11-passaggi-design.md` (fase 1). Prototipo da cui partire:
`benchmarks/results/analisi_passaggi_20261211/fastdec.py` (cartella non versionata del checkout principale).

**Scelta rispetto allo spec:** al posto di `--engine passes` si usa l'opzione che esiste già, `--batch N`: con
`--model meshinpainting` sceglie il motore nuovo (con `--batch 1` un oggetto alla volta, ma col graph). Nessuna opzione
nuova da ricordare; in EdgeControl la riga «Insieme» compare anche per MeshInPainting.

## Global Constraints

- **Stesse mesh**: i token devono essere identici a `MeshInPaintingReference.sample_tokens(cond, seed=None)` (fp32),
  da soli, in gruppo, entrando a passaggi diversi.
- Pesi e cache **fp32** (valori del pacchetto, che sono fp16 esatti); niente fp16 nei calcoli.
- Il server senza `--batch` e MeshPad con `--batch` restano come oggi.
- Codice originale (Claudia, MeshPad, MAv2) intoccato; `models/` non è un pacchetto (`mesh_wrappers.*`).
- Nessuna dipendenza nuova. La suite `pytest -q tests` gira senza pesi e senza GPU (test CUDA saltati senza CUDA).
- Ramo `passaggi` in un worktree: il checkout principale (`main`, `EdgeControl.exe`, APK) non cambia fino al 16 dicembre.
- Niente commit né push senza richiesta; mai la riga `Co-Authored-By`.
- Documenti in italiano, codice e commenti in inglese; EdgeControl senza testi di spiegazione, 1366×768.

## Review Focus

- **Memoria della GT 1030**: righe × 2048 posizioni × 46 KB possono non starci; il motore deve ridurre le righe
  all'avvio (e dirlo nel log), non lasciare che Windows sposti la memoria nella RAM in silenzio (10 volte più lento).
  Test: `fit_rows` in Task 1.
- **Sequenza che arriva al limite della cache**: deve finire troncata, senza scrivere oltre la capacità né sopra chiavi
  valide (le posizioni di riempimento). Test: `test_capacity_truncates_cleanly` in Task 1.
- **Più richieste delle righe**: le altre aspettano in ordine di arrivo e `/health` dice quante. Test in Task 2.
- **Stesso schizzo chiesto due volte insieme** (pre-codifica della scena e richiesta): codificato una volta sola. Test in
  Task 3.
- **Server che si ferma con generazioni in corso**: ogni richiesta riceve un errore, il thread finisce. Test in Task 2.

---

### Task 1: il motore (eager, CPU) con gli stessi token del riferimento

**Files:**
- Create: `models/mesh_wrappers/passes.py`
- Create: `tests/test_passes.py`

**Interfaces:**
- Consumes: `ondevice.SafetensorsFile`, `read_manifest`, `BOS/EOS/PAD/SEP/SPECIAL/COND_IDS`, `mesh_tokens`,
  `detokenize`; `ondevice_meshinpainting.FaceIds16`, `MeshInPaintingReference` (solo nei test).
- Produces:
  - `CAPACITY = 2048`, `BATCH_BUCKETS = (1, 2, 4, 8)`, `CAPACITY_BUCKETS = (512, 1024, 1536, 2048)`
  - `fit_rows(free_bytes: int, rows: int, capacity: int, bytes_per_position: int, margin: int = 160 * 2**20) -> int`
  - `@dataclass PassResult: tokens: list[int]; steps: int; truncated: bool; prefill_s: float; decode_s: float;
    rows_sum: int; rows_max: int` (+ property `rows_mean`)
  - `class PassEngine(folder: Path, device: str = "cpu", rows: int = 8, capacity: int = CAPACITY, graphs: bool = True)`
    con `rows` (dopo `fit_rows` su CUDA), `max_new_tokens` (limite di capacità), `__len__`,
    `join(key, cond: Tensor, max_new_tokens: Optional[int] = None) -> Optional[PassResult]`,
    `step() -> list[tuple[object, PassResult]]`, `drop(key) -> PassResult`,
    `generate(conds: Sequence[Tensor], max_new_tokens=None) -> list[PassResult]` (tutti insieme, per i test)
  - `complete(result: PassResult) -> tuple[np.ndarray, bool]` (triangoli e marca d'errore, come il riferimento:
    `mesh_tokens([BOS] + tokens)` poi `detokenize`)

- [ ] **Step 1: Write the failing tests** in `tests/test_passes.py`, con un pacchetto minuscolo scritto senza il codice
  di Claudia (`_tiny_package(tmp_path, layers=3, hidden=64, heads=4, kv_heads=2, ffn=96, cond_len=5, seed=0,
  limit=120)`: tensori casuali N(0, 0.2) arrotondati a fp16 con i nomi di `llama_decoder_parts` / `speculator_parts`,
  `inv_freq = 1 / 10000 ** (arange(0, hd, 2) / hd)`, speculatore con `emb_dim = inner = 3 * hidden`, `spec_hidden`
  `(n-2, n-1, n)`, manifest `ondevice_meshinpainting.manifest(..., speculator_required=True)`):

```python
def test_single_sequence_matches_reference(tmp_path):        # 3 condizioni casuali, una per volta
    assert engine.generate([c])[0].tokens == ref.sample_tokens(c, seed=None, max_new_tokens=120).tokens
    assert result.steps == ref_out.steps

def test_rows_joining_and_leaving_match_reference(tmp_path):  # rows=2, 3 sequenze che entrano ai passaggi 0, 3, 7,
    ...                                                       # limiti 40/120/70: ognuna = riferimento; rows_max == 2

def test_capacity_truncates_cleanly(tmp_path):               # capacity = prefisso + 30: troncata, i token sono
    ...                                                       # un prefisso di quelli del riferimento, nessun errore

def test_fit_rows():
    assert fit_rows(free_bytes=10 * 2**30, rows=8, capacity=2048, bytes_per_position=46 * 2**10) == 8
    assert fit_rows(free_bytes=600 * 2**20, rows=8, capacity=2048, bytes_per_position=46 * 2**10) == 4
    assert fit_rows(free_bytes=100 * 2**20, rows=8, capacity=2048, bytes_per_position=46 * 2**10) == 1
```

- [ ] **Step 2: Run** `python -m pytest -q tests/test_passes.py` — Expected: FAIL (`mesh_wrappers.passes` missing).

- [ ] **Step 3: Implement `passes.py`** (eager; `graphs=True` qui non fa ancora nulla). Regole che i test fissano:
  - cache `K, V`: `(layers, rows, kv_heads, capacity, head_dim)` fp32, indicizzata per **posizione assoluta** della
    sequenza; ogni passaggio scrive le sue chiavi (dopo la rotazione) alle sue posizioni con `scatter_`, poi
    l'attenzione vede le colonne `<= posizione` (maschera per riga e per token);
  - `join`: prefill da solo della riga (condizione + `[bos, eos]` + `bos`, posizioni 0..201), scelta (argmax e
    speculatore se `x` non è speciale), primo passo da solo `[bos] + nuovi` dalla fine del prefisso (`refeed_bos`),
    scelta successiva = i token "in attesa" della riga; restituisce il risultato se la sequenza è già finita;
  - `step`: un passaggio per tutte le righe attive, 3 posti per riga (dopo un token speciale 1 vero + 2 di riempimento
    alle posizioni seguenti, scartati), logit e stato dello speculatore presi all'ultimo posto vero di ogni riga,
    scelta (argmax, speculatore con la seconda testa che legge `PAD`) dentro il passaggio, una sola lettura per
    passaggio dei `(righe, 3)` token; poi aggiunta dei token, fine su `EOS`, sul limite o sulla capacità (posizioni
    usate + 3 > capacità → troncata); una riga finita è sostituita dall'ultima (copia della sua cache);
  - limite di default = `capacity - prefisso - 4 - 3`, mai oltre `max_new_tokens` chiesto.
  - Ripartire da `fastdec.py` (stessi calcoli, già verificati sui pesi veri) e da `meshpad_batch.Batch` (righe che
    entrano ed escono).

- [ ] **Step 4: Run** `python -m pytest -q tests/test_passes.py` — Expected: 4 passed.

- [ ] **Step 5: Checkpoint** `python -m pytest -q tests` — Expected: tutti passano (nessun commit: vedi Global Constraints).

### Task 2: CUDA graph e thread del server

**Files:**
- Modify: `models/mesh_wrappers/passes.py`
- Modify: `tests/test_passes.py`

**Interfaces:**
- Consumes: `PassEngine` (Task 1).
- Produces:
  - su CUDA con `graphs=True`: un graph per coppia (righe del bucket, capacità del bucket), catturati all'avvio,
    scelto per ogni passaggio il più piccolo che contiene le righe attive e la posizione più alta; righe in più del
    bucket = `PAD` alle posizioni 0..2, ignorate. `engine.describe() -> dict` con `rows`, `capacity`, `graphs`
    (numero), `device`, `precision: "fp32"`.
  - `class PassWorker(engine: PassEngine)`: `submit(cond, budget_s: Optional[float] = None, max_new_tokens=None) ->
    Future[Finished]`, `running: int`, `waiting() -> int`, `close()`; `@dataclass Finished: key; result: PassResult;
    t_submit: float; t_join: float`; `class BudgetExceeded(RuntimeError)` con `.finished`. Stesso comportamento di
    `meshpad_batch.BatchWorker` (ordine di arrivo, al più `engine.rows` in corsa, un errore fa fallire le righe del
    gruppo e il gruppo riparte, `close()` dà un errore a chi aspetta).

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA")
def test_graphs_give_the_eager_tokens(tmp_path):             # stesso pacchetto minuscolo su CUDA:
    assert [r.tokens for r in graph_engine.generate(conds)] == [r.tokens for r in eager_engine.generate(conds)]

def test_worker_serves_threads_in_order(tmp_path):            # rows=2, 3 richieste: la terza entra dopo la prima
    ...                                                       # uscita; token = riferimento; waiting() visto > 0

def test_worker_budget_and_close(tmp_path):                   # budget 1e-6 -> BudgetExceeded con finished troncato;
    ...                                                       # close() con una richiesta in coda -> RuntimeError
```

- [ ] **Step 2: Run** `python -m pytest -q tests/test_passes.py` — Expected: i 3 nuovi FAIL.
- [ ] **Step 3: Implement** graph per bucket (cattura con warm-up su uno stream a parte, come `Graphed` del
  prototipo; buffer di ingresso statici per bucket: token, facce, posizioni, ultimo posto) e `PassWorker` (thread
  daemon, `threading.Condition`, futures).
- [ ] **Step 4: Run** `python -m pytest -q tests/test_passes.py` — Expected: tutti passano (quello CUDA su questo PC).
- [ ] **Step 5: Checkpoint** `python -m pytest -q tests`.

### Task 3: il backend del server

**Files:**
- Modify: `edge/reconstruction.py` (classe `PassesBackend` accanto a `BatchedSketchBackend`)
- Modify: `edge/server.py` (`main`: `--batch N` accettato anche per `--model meshinpainting`; testo di `--batch`;
  pre-codifica in un thread degli schizzi di `data/scenes/<--scene>/*_sketch.png`)
- Modify: `tests/test_passes.py`

**Interfaces:**
- Consumes: `PassEngine`, `PassWorker`, `Finished`, `BudgetExceeded`, `complete` (Task 1-2); `MeshPadReference.encode`
  del pacchetto e `sketch.sketch_tensor(strokes, red=True)` per la condizione; `ondevice_meshinpainting.export_meshinpainting`
  se il pacchetto manca; `mesh_io.canonical`, `triangles_to_mesh`.
- Produces: `PassesBackend(max_batch: int, device: str = "auto", time_budget_s=None, max_new_tokens=None, folder=None,
  encode=None, warm_up: bool = True, log=print)` con `input_kind = "sketch"`, `batching = True`, `flat_shading = True`,
  `describe()` (come `BatchedSketchBackend` più `engine: "passes"`, `model: "meshinpainting"`, `variant` del
  pacchetto, `max_batch` = righe reali), `state()`, `close()`, `prefetch(pngs: list[bytes]) -> None`,
  `reconstruct_sketch(strokes, seed=0) -> Reconstruction` (un tentativo; info: `tokens`, `decode_steps`,
  `encoder_s`, `prefill_s`, `decode_s`, `queue_ms`, `batch_mean`, `batch_max`, `truncated`; 504 oltre il budget),
  `reconstruct(...)` → 400. Condizioni in memoria per `sha1(strokes.tobytes())`, una sola codifica per schizzo
  (lock).

- [ ] **Step 1: Write the failing tests** (pacchetto minuscolo, encoder finto come `test_server_generates_sketch_requests_together`):

```python
def test_server_generates_meshinpainting_requests_together(tmp_path, monkeypatch):
    # 3 richieste in parallelo: 200, X-Batch-Max >= 2; /health engine == "passes", max_batch == 3, input "sketch"

def test_same_sketch_is_encoded_once(tmp_path):
    # prefetch([png]) e una richiesta con lo stesso png: l'encoder finto chiamato una volta

def test_meshinpainting_without_batch_keeps_the_old_backend():
    # parse_args(["--backend","model","--model","meshinpainting"]): nessun --batch -> ModelBackend (come oggi)
```

- [ ] **Step 2: Run** — Expected: FAIL. **Step 3: Implement.** **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Checkpoint** `python -m pytest -q tests`.

### Task 4: pesi veri, stessi token

**Files:**
- Create: `models/check_passes.py`

**Interfaces:**
- Consumes: `PassEngine` (Task 1-2), `MeshInPaintingReference`, `cond_demo_room.safetensors` del pacchetto.
- Produces: `python models/check_passes.py [--objects ...] [--rows N]`: per ogni oggetto i token del motore (da solo
  e in un gruppo di oggetti diversi che entrano a passaggi diversi) contro il riferimento sulla CPU; stampa
  `<oggetto>: alone same|DIFFERENT, together same|DIFFERENT`, esce con 1 se uno differisce.

- [ ] **Step 1: Implement** lo script (riferimento con `sample_tokens(cond, seed=None)`, gruppo con `PassWorker`).
- [ ] **Step 2: Run** `python models/check_passes.py` (12 oggetti, GT 1030) — Expected: 12 su 12 `alone same,
  together same`, codice 0. Se uno differisce: fermarsi e capire (non è accettabile).

### Task 5: misura della scena

**Files:**
- Create: `benchmarks/passes_scene.py`
- Create (output): `benchmarks/results/passaggi_scena_<timestamp>/` (`results.json`, `summary.md`, `server.csv`,
  `server.log`)

**Interfaces:**
- Consumes: il server (`python -m edge.server`), gli schizzi di `unity/OnDemandMeshVR/Assets/StreamingAssets/Scenes/<scene>/`
  (gli stessi byte che manda l'app).
- Produces: `python -m benchmarks.passes_scene --server-args "<argomenti>" --schedule together|every2 [--label L]`:
  avvia il server, manda gli schizzi come l'app (tutti insieme, o uno ogni 2 s), aspetta tutte le risposte,
  scrive per oggetto tempo dalla richiesta alla mesh, token, triangoli, F-score; scena pronta; ferma il server.
  `--compare DIR1 DIR2` scrive il confronto (tempi, stessi triangoli).

- [ ] **Step 1: Implement** (modello `benchmarks/points_scene.py`: avvio, attesa di `/health`, log del server).
- [ ] **Step 2: Run** quattro misure sulla GT 1030: oggi (`--backend model --model meshinpainting`) e motore nuovo
  (`... --batch 8`), ciascuno `together` e `every2`. Expected: motore nuovo con gli stessi triangoli del riferimento
  (la libreria di oggi è diversa: fp16), scena molto più veloce (simulazione: 25-35 s contro 212); riportare i numeri
  veri, qualunque siano.
- [ ] **Step 3: Write** `--compare` nelle cartelle, e il riassunto in `stato_progetto.md` §0.14 (checkout principale).

### Task 6: EdgeControl e documenti

**Files:**
- Modify: `tools/control/src/SessionSettings.cs` (`Batching` anche con `EdgeModel == "meshinpainting"`)
- Modify: `tools/control/src/SessionPage.cs` (riga «Insieme» visibile anche per MeshInPainting; tooltip senza «MeshPad»)
- Rebuild: `EdgeControl.exe`, `tools/control/build.stamp` (`python tools/control/build.py`)
- Modify: `README.md` (nuova sezione 9.9), `docs/superpowers/specs/2026-12-11-passaggi-design.md` (`--batch` al posto
  di `--engine`); fuori da git: `CLAUDE.md` e `docs/stato_progetto.md` del checkout principale

- [ ] **Step 1: Implement** le due condizioni C# e il tooltip.
- [ ] **Step 2: Run** `python tools/control/build.py`, `EdgeControl.exe --selftest`, `python -m pytest -q
  tests/test_control_app.py tests/test_control_selftest.py` — Expected: pass; `--snapshot` della pagina Sessione con
  MeshInPainting sull'Edge: la riga «Insieme» c'è e tutto sta in 1366×768.
- [ ] **Step 3: Write** README 9.9 (uso: EdgeControl, Sessione, Edge, MeshInPainting, «Insieme fino a N»; o
  `python -m edge.server --backend model --model meshinpainting --batch 8`), paragrafo in `CLAUDE.md` (architettura del
  motore), `stato_progetto.md` §0.14.
- [ ] **Step 4: Checkpoint** `python -m pytest -q tests` — Expected: tutti passano.
