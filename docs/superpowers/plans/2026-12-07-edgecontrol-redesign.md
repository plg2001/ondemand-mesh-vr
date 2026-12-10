# EdgeControl rinnovata: piano di implementazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** EdgeControl diventa il cruscotto delle prove: una pagina Sessione unica con la stanza vista dall'alto, il
visore dal vivo, le mesh in 3D, più Visore, Risultati e Strumenti nello stesso linguaggio e il log in un cassetto.

**Architecture:** Prima si espongono i dati che oggi mancano (righe di avanzamento dell'app, `events.jsonl` di
`quest.py`, `current` in `/health`, `summary.json` di `quest_report`); poi si aggiungono a EdgeControl componenti
disegnati a mano (tasti a segmenti, numeri grandi, tracce, stanza, anteprime 3D) con una modalità `--selftest` che li
prova da pytest; poi la pagina Sessione assorbe Server e Modello sul visore (impostazioni e ciclo di vita estratti in
classi senza interfaccia); infine le altre pagine, la documentazione e la nuova APK.

**Tech Stack:** C# 12 / WinForms / .NET Framework 4.8 (Roslyn via `tools/control/build.py`), GDI+; Python 3.11
(`tools/quest/quest.py`, `benchmarks/quest_report.py`, `edge/server.py`, pytest); Unity 6.3 (C#, APK).

**Spec:** `docs/superpowers/specs/2026-12-07-edgecontrol-redesign-design.md` (bozzetto approvato:
`.superpowers/brainstorm/1029-1796641123/content/sessione-dal-vivo.html`).

## Global Constraints

- Un solo `EdgeControl.exe`, .NET Framework 4.8, nessuna dipendenza nuova; si compila con `python tools/control/build.py`.
- Tutto entra in **1366×768 al 100%** senza scorrere; misure con `Theme.S(px)`.
- Colori (dal progetto): armadio `#DCDED9` / `#E6E8E3`, filetti `#B2B6B0` / `#CED2CC`, foglio `#FFFFFF`, griglia
  `#EEF1ED` / `#DFE3DE`, inchiostro `#272C2E` / `#5A6160` / `#969C96`, verde `#1E7A46` (spia `#2EB55D`), rosso
  `#B42318` (spia `#E0352B`), ambra `#8A5A00` (spia `#F0A818`), GPU `#C4870C`, mesh nella stanza `#3B4447`, log
  `#2A2E30` / `#1F2325`.
- Bahnschrift per nomi, titoli e numeri grandi; Segoe UI per didascalie e moduli; monospace solo nel log.
- Vietati: riquadri con ombra, sfumature, icone sui pulsanti, etichette maiuscole, « · », frecce sui pulsanti; angoli
  al più 3 px; nessuna nota di spiegazione visibile (al più tooltip).
- Testi in italiano, virgola decimale, unità con lo spazio («3,3 s»); codice e commenti in inglese.
- Ogni stringa `"--opzione"` nel C# deve esistere negli argparse degli script (`tests/test_control_app.py`).
- Processi figli sempre nei job object; adb fuori dai job come oggi.
- Nessun commit o push senza richiesta dell'utente; mai la riga `Co-Authored-By`. Si lavora sul ramo
  `edgecontrol-redesign`.

## Review Focus

- **Visore che si addormenta o si scollega a metà prova**: la pagina deve dire che il visore non risponde, non
  restare ferma sugli ultimi numeri (test in Task 10: `SessionLive.HeadsetStale`).
- **APK vecchia, senza righe `generating`**: l'oggetto in lavorazione mostra i secondi dal suo `requested`, token e
  passi vuoti (test in Task 10).
- **Riga a metà in `events.jsonl` o `fps.csv`** (file letto mentre `quest.py` scrive): la riga incompleta resta per il
  giro dopo, nessuna eccezione (test in Task 10).
- **Oggetto pronto senza file della mesh** (server su un altro PC, pull non riuscito): la stanza lo disegna pieno con i
  suoi punti, senza eccezioni (test in Task 9).
- **Scena assente** (StreamingAssets senza `scene.json`): niente stanza, la pagina mostra l'elenco degli oggetti come
  oggi (test in Task 9: `RoomScene.Load` restituisce `null`).

---

## File structure

Python
- `benchmarks/quest_report.py`: + `object_quality(path, scene)`, `session_data(folder)`; `write_report` scrive anche
  `summary.json`.
- `tools/quest/quest.py`: `ProgressPrinter` scrive `events.jsonl` (+ `ProgressPrinter.event(line)`), `pull_object_mesh`.
- `edge/server.py`, `edge/reconstruction.py`: `/health` → `current`.

Unity
- `Assets/Scripts/OnDevice/OnDeviceReconstructor.cs`: righe `[Progress] <id>: generating …` ogni secondo.
- `Assets/Scripts/PointCloudScene.cs`: riga `done` con token e passi quando li conosce.

EdgeControl (`tools/control/src/`)
- `SelfTest.cs` (nuovo): registro dei controlli, `--selftest`.
- `Widgets.cs` (nuovo): `KeySwitch`, `Readout`, `MeterBar`, `Theme` esteso con `Display`, `Big`.
- `StripChart.cs` (nuovo): tracce.
- `MeshData.cs` (nuovo): `MeshData`, `MeshRender`, `MeshThumbs`.
- `RoomScene.cs`, `RoomPlan.cs` (nuovi): dati della stanza e controllo.
- `SessionLive.cs` (nuovo): eventi, fps, replay di una sessione salvata.
- `LogDrawer.cs` (nuovo) + `MainForm.cs`: console nel cassetto.
- `SessionSettings.cs` (nuovo, da `ServerPage.cs` + `DevicePage.cs`): scelte e comandi.
- `SessionRunner.cs` (nuovo, da `ServerPage.cs`): server, sessione, fine, scarto.
- `Forecast.cs` (nuovo): previsione per oggetto.
- `SessionPage.cs` (nuovo) sostituisce `ServerPage.cs` e `DevicePage.cs` (cancellati alla fine del Task 16).
- `HeadsetPage.cs`, `ResultsPage.cs`, `ToolsPage.cs`, `Adb.cs`, `Monitors.cs`: rifatti nel nuovo linguaggio.

Test
- `tests/test_quest_report.py`, `tests/test_quest_tools.py`, `tests/test_edge_server.py` (Python).
- `tests/test_control_selftest.py` (nuovo): lancia `EdgeControl.exe --selftest` su Windows.
- `tests/test_control_app.py`: opzioni proprie `--selftest`, `--replay`.

---

### Task 0: Ramo di lavoro e partenza verde

- [ ] **Step 1:** `git switch -c edgecontrol-redesign` dal `main` attuale.
- [ ] **Step 2:** `python -m pytest -q tests` → tutti passano (204 a oggi).

---

## Fase A: i dati dal vivo

### Task 1: `session_data` e `summary.json`

**Files:**
- Modify: `benchmarks/quest_report.py` (`ondevice_quality` usa la nuova `object_quality`; `write_report`)
- Test: `tests/test_quest_report.py`

**Interfaces:**
- Produces: `object_quality(path: Path, scene: str) -> Optional[dict]` (le metriche di `quality_metrics` per un OBJ
  del visore, `None` senza riferimento); `session_data(folder: Path) -> dict` con chiavi esatte:
  `session` (nome cartella), `link` (`"device"|"wifi"|"usb"`), `where` (`"headset"|"edge"`), `model`, `backend`
  (`"cpu"|"gpu"|None`), `precision`, `started` (ISO locale), `duration_s`, `ready_s` (o `None`), `app_rss_mb`
  (mediana o `None`), `fps` = `{"generating_median", "idle_median"}`, `objects` = lista ordinata per fine di
  `{"id", "seconds", "tokens", "steps", "step_ms", "triangles", "fscore", "mesh"}` (`mesh` relativo alla cartella,
  valori assenti `None`). `write_report(folder)` scrive `summary.md` e `summary.json` (UTF-8, indentato).

- [ ] **Step 1: test**
  - `test_session_data_reads_the_real_cpu_session`: copia `benchmarks/results/quest/20261204_152416_device` in
    `tmp_path`; `d = session_data(copia)`; `d["where"] == "headset"`, `d["model"] == "meshinpainting"`,
    `d["backend"] == "cpu"`, `[o["id"] for o in d["objects"]] == ["lamp_01", "bench_01", "box_01", "bookcase_01",
    "table_01", "chair_01"]`, scatola `round(seconds, 1) == 3.3` e `tokens == 43`, `d["fps"]["generating_median"] == 19`.
  - `test_session_data_of_an_edge_session`: con le righe sintetiche di `test_summarize_session_folder` gli oggetti
    hanno `fscore` e `triangles` presi dalle righe del server.
  - `test_write_report_writes_summary_json`: dopo `write_report` esistono entrambi e `json.loads` del secondo è
    uguale a `session_data`.
- [ ] **Step 2:** `pytest tests/test_quest_report.py -q` → falliscono (`session_data` non esiste).
- [ ] **Step 3:** implementa riusando i filtri di finestra, `clocks_of`, `match_server_rows` e il calcolo fps di
  `summarize` (non ricalcolarli diversamente: gli stessi numeri del markdown).
- [ ] **Step 4:** i test passano; anche quelli esistenti del file.

### Task 2: l'app scrive l'avanzamento

**Files:**
- Modify: `unity/OnDemandMeshVR/Assets/Scripts/OnDevice/OnDeviceReconstructor.cs` (callback di `GenerateAsync`)
- Modify: `unity/OnDemandMeshVR/Assets/Scripts/PointCloudScene.cs` (`ServeOnDevice`: riga `done`)

**Interfaces:**
- Produces (righe di log Unity, parsate nel Task 3):
  `[Progress] <id>: generating <tokens> tokens <steps> steps <seconds:F1> s` al più una volta al secondo per oggetto
  (cultura invariante: punto decimale); sul visore la riga done diventa
  `[Progress] <id>: done in <s:F1> s, <triangles> triangles, <tokens> tokens, <steps> steps (in view -> mesh <v:F1> s)`;
  con l'Edge resta `done in <s> s, <triangles> triangles (in view -> mesh <v> s)`.

- [ ] **Step 1:** nella callback di `_rt.GenerateAsync` registra la riga quando sono passati ≥ 1 s dall'ultima per
  quell'oggetto (uno `Stopwatch` per chiamata di `ReconstructAsync`).
- [ ] **Step 2:** verifica in batch: `Unity.exe -batchmode -projectPath unity\OnDemandMeshVR -executeMethod
  OnDeviceSelfTest.ReconstructFromCommandLine -ondeviceModel meshinpainting -ondeviceObjects box_01,lamp_01 -logFile
  <log>` → codice 0, il log contiene `[Progress] lamp_01: generating` e `RECONSTRUCT PASSED`.

### Task 3: `events.jsonl` dalla sessione

**Files:**
- Modify: `tools/quest/quest.py` (`ProgressPrinter`, `cmd_session`, nuova `pull_object_mesh`)
- Test: `tests/test_quest_tools.py`

**Interfaces:**
- Consumes: righe del Task 2; `object_quality` (Task 1).
- Produces: `ProgressPrinter(adb, events: Optional[Path] = None, on_done: Optional[Callable[[dict], dict]] = None)`;
  `ProgressPrinter.event(line: str) -> Optional[dict]` (classmethod) con chiavi `t` (epoch dal tempo del log, anno
  corrente, zona locale), `object`, `event` (`requested|generating|done|failed`), più quelle presenti tra `where`
  (`headset|edge`), `tokens`, `steps`, `seconds`, `triangles`, `view_s`, `error`; ogni evento è una riga JSON in
  `<cartella sessione>/events.jsonl` (flush a ogni riga). `pull_object_mesh(adb, package, object_id, dest) ->
  Optional[Path]`: l'OBJ più recente di quell'oggetto in `dest`. Nelle sessioni `device`, `on_done` copia l'OBJ in
  `meshes/` e aggiunge `mesh` (relativo) e `fscore`.

- [ ] **Step 1: test**
  - `test_event_of_each_progress_line`: `requested on the headset` → `{"event": "requested", "where": "headset"}`;
    `generating 513 tokens 190 steps 21.9 s` → tokens 513, steps 190, seconds 21.9; la nuova `done` → seconds 3.3,
    triangles 12, tokens 43, steps 14, view_s 22.3; la `done` dell'Edge senza token → niente chiave `tokens`; la riga
    `done` dell'APK vecchia (`in view -> mesh shown in 22300 ms … | generated on the headset`) → `done` con `view_s`
    22.3; `failed after 12.0 s, timeout (TooSlow, not retried)` → `error == "timeout (TooSlow, not retried)"`;
    una riga qualsiasi → `None`. Ogni evento ha `object`.
  - `test_events_go_to_a_json_lines_file(tmp_path)`: `ProgressPrinter(None, events=tmp_path/"events.jsonl")` e
    `handle(line)` su tre righe → tre righe JSON nel file; `on_done` riceve l'evento `done` e il suo valore di ritorno è
    quello scritto.
- [ ] **Step 2:** `pytest tests/test_quest_tools.py -q` → falliscono.
- [ ] **Step 3:** implementa; `_run` chiama `handle`, che stampa come oggi (`[session] … [k done]`) e scrive l'evento.
- [ ] **Step 4:** i test passano.

### Task 4: `/health` dice cosa sta generando

**Files:**
- Modify: `edge/server.py` (stato `current` attorno alla ricostruzione), `edge/reconstruction.py`
  (`ModelBackend.progress()`)
- Test: `tests/test_edge_server.py`

**Interfaces:**
- Produces: `/health` → `"current": {"object": str, "elapsed_s": float, "steps": int|None}` mentre una ricostruzione è
  in corso, `null` altrimenti; `ModelBackend.progress() -> dict` = `{"steps": max(0, len(timer.calls["decoder_step"]) - 1)}`.

- [ ] **Step 1: test** `test_health_tells_the_object_being_reconstructed`: `MockBackend(delay_s=1.0)`; una
  `/reconstruct?object_id=box_01` in un thread; durante, `/health["current"]["object"] == "box_01"` e `elapsed_s > 0`;
  dopo, `current is None`.
- [ ] **Step 2:** fallisce; **Step 3:** implementa; **Step 4:** passa con gli altri di `tests/test_edge_server.py`.

---

## Fase B: le fondamenta di EdgeControl

### Task 5: `--selftest`

**Files:**
- Create: `tools/control/src/SelfTest.cs`; Modify: `tools/control/src/Program.cs`
- Create: `tests/test_control_selftest.py`; Modify: `tests/test_control_app.py` (`own` += `--selftest`, `--replay`)

**Interfaces:**
- Produces: `EdgeControl.exe --selftest <report.txt> [nome]` → esegue i controlli (tutti o uno) senza aprire finestre,
  scrive una riga `ok <nome>` o `FAIL <nome>: <motivo>` per controllo, esce con 0 solo se tutti ok.
  `static class SelfTest { public static int Run(Repo repo, string reportPath, string only);
  static void Add(string name, Action<Repo> check); public static void Expect(bool ok, string why); }` (un controllo
  fallisce alla prima `Expect` falsa, via eccezione).
- [ ] **Step 1:** test Python: salta se non Windows o se `EdgeControl.exe` non è aggiornato rispetto ai sorgenti;
  esegue `--selftest <tmp>/r.txt`, `returncode == 0`, nessuna riga `FAIL`, almeno una `ok`.
- [ ] **Step 2:** primo controllo `selftest` (sempre vero); build; il test passa.

### Task 6: tasti a segmenti, numeri grandi, misuratore

**Files:** Create `tools/control/src/Widgets.cs` (ci si sposta anche `Choice`, oggi in `ServerPage.cs`, che il Task 16
cancella); Modify `tools/control/src/Ui.cs` (`Theme.Display`: Bahnschrift SemiBold 20 pt, `Theme.Big`: Bahnschrift
SemiBold 15 pt; fallback Segoe UI come gli altri).

**Interfaces:**
- Produces: `sealed class KeySwitch : Control { KeySwitch(params Choice[] keys); string Value {get; set;};
  event Action<string> Changed; void SetKeyVisible(string value, bool visible); bool Locked {get; set;} }`
  (scelto = fondo `#272C2E`, testo bianco; bloccato = 78% di opacità visiva, niente clic; `Changed` solo da clic o da
  `Value` con valore diverso); `sealed class Readout : Control { Readout(string caption, Font font = null);
  void Set(string value, string unit = null); }`; `sealed class MeterBar : Control { double Value {get; set;} /*0..1*/
  string Label {get; set;} }`.
- [ ] **Step 1:** controlli `keyswitch_value_and_event` (Value su chiave esistente cambia e alza `Changed` una volta;
  su chiave inesistente non cambia), `keyswitch_locked_ignores_clicks` (clic simulato con `OnMouseUp` non cambia).
- [ ] **Step 2:** build + `test_control_selftest.py` → falliscono; **Step 3:** implementa; **Step 4:** passano.

### Task 7: tracce dal vivo

**Files:** Create `tools/control/src/StripChart.cs`

**Interfaces:**
- Produces: `sealed class StripChart : Control { StripChart(double windowSeconds, int lanes);
  int AddPen(string name, Color color, int lane, double min, double max, string unit);
  void Threshold(int lane, double value, string label); void Add(int pen, double epoch, double value);
  IReadOnlyList<(double t, double v)> PointsOf(int pen); void Clear(); }`; asse dei tempi relativo all'ultimo campione
  («3 min fa», «2 min», «1 min», «ora»); valore corrente di ogni penna in coda, nel suo colore.
- [ ] **Step 1:** controllo `stripchart_keeps_the_window`: finestra 180 s, 300 campioni a 1 s → `PointsOf(0).Count`
  ≤ 181 e il primo `t ≥ ultimo − 180`.
- [ ] **Step 2–4:** fallisce, implementa (penne a 1,8 px, griglia `#EEF1ED` / `#DFE3DE` come il bozzetto), passa.

### Task 8: mesh, anteprime

**Files:** Create `tools/control/src/MeshData.cs`

**Interfaces:**
- Produces: `sealed class MeshData { float[] Positions /*x,y,z*/; int[] Indices; int Triangles;
  static MeshData LoadObj(string path); static MeshData LoadGlb(string path) /*POSITION + indici, o triangoli sciolti*/;
  MeshData Canonical() /*bbox centrato, lato più lungo 1*/ }`; `static class MeshRender { static Bitmap Shade(MeshData m,
  int size, double azimuthDeg = 45, double elevationDeg = 30); }` (z-buffer in software, luce
  `normalize(0.3, 0.5, 0.8)`, grigio `92 + 150·luce`, fondo bianco, come il bozzetto); `static class MeshThumbs {
  static Bitmap Get(string path, int size); }` (cache per percorso + data del file).
- [ ] **Step 1:** controlli `mesh_obj_box` (OBJ `benchmarks/results/quest/20261204_152416_device/meshes/
  20261204_152613_box_01_a1.obj` → 12 triangoli; `Canonical` ha lato più lungo 1 ± 1e-4), `mesh_glb_box`
  (`benchmarks/results/quest/20261203_162048_wifi/meshes/858f830f_box_01.glb` → 12 triangoli), `mesh_render_box`
  (`Shade(box, 64)` ha più di 300 pixel non bianchi).
- [ ] **Step 2–4:** fallisce, implementa, passa.

### Task 9: la stanza

**Files:** Create `tools/control/src/RoomScene.cs`, `tools/control/src/RoomPlan.cs`

**Interfaces:**
- Consumes: `MeshData` (Task 8), `Repo.SceneObjects` (etichette italiane).
- Produces: `sealed class RoomObject { string Id, Name; PointF Center /*x,z mondo*/; PointF[] Points /*x,z*/; }`;
  `sealed class RoomScene { List<RoomObject> Objects; static RoomScene Load(Repo repo, string scene = "demo_room")
  /*null senza scene.json*/; static PointF[] PlanOf(MeshData canonical, RoomObject o) /*triangoli dall'alto nella posa
  dell'oggetto, 3 punti per triangolo*/; }` (posa: rotazione quaternione xyzw, `scale`, `position` di scene.json);
  `enum PlanState { Off, Chosen, Queued, Generating, Done, Failed }`; `sealed class RoomPlan : Control {
  RoomScene Scene {get; set;}; bool Selecting {get; set;}; event Action<string> Toggled;
  void SetState(string id, PlanState s, string line = null, double progress = -1); void SetMesh(string id, MeshData m);
  string HitTest(Point p); }` (disegno in una bitmap rifatta solo quando cambia qualcosa; etichetta fuori dall'ingombro
  dell'oggetto, sotto nella metà lontana e sopra in quella vicina; anello ambra con l'avanzamento; punti spenti
  `#C3C8C1`; mesh `#3B4447`; marcatore «visore» all'origine; scala «1 m»).
- [ ] **Step 1:** controlli `room_loads_demo_room` (12 oggetti; `box_01` centro (0; 1,8); il primo punto di `chair_01`
  in mondo è (2,0433; 1,2474) ± 1e-3), `room_missing_scene_is_null`, `room_hit_test` (al centro di `box_01` →
  `"box_01"`; nell'angolo vuoto → `null`), `room_done_without_mesh_draws` (`SetState("box_01", Done)` senza `SetMesh`,
  disegno su una bitmap 600×560 senza eccezioni).
- [ ] **Step 2–4:** fallisce, implementa, passa.

### Task 10: la sessione dal vivo come dati

**Files:** Create `tools/control/src/SessionLive.cs`

**Interfaces:**
- Consumes: `events.jsonl` (Task 3), `fps.csv` (formato di `FpsRecorder`), `ondevice_timings.csv`.
- Produces: `sealed class LiveObject { string Id; string State /*queued|generating|done|failed*/; double? Requested,
  Done /*epoch*/; double? Seconds; int? Tokens, Steps, Triangles; double? FScore; string Mesh, Error; }`;
  `sealed class FpsSample { double Epoch; int Fps; double Cpu, Gpu, TempC; int FreeMb; }`;
  `sealed class SessionLive { SessionLive(string dir, string package, IEnumerable<string> chosen);
  void Poll() /*legge solo le righe nuove e complete*/; IReadOnlyDictionary<string, LiveObject> Objects;
  LiveObject Current; double Now; IReadOnlyList<FpsSample> Fps; bool HeadsetStale /*nessun campione dell'app da > 10 s*/;
  static SessionLive Replay(string savedDir, double fraction) /*eventi ricostruiti da ondevice_timings.csv e fps.csv,
  tempo fermato a quella frazione tra il primo inizio e l'ultima fine*/; }`.
- [ ] **Step 1:** controlli `live_parses_events` (tre righe → stati e numeri), `live_partial_line_waits` (riga senza a
  capo non letta; letta dopo il resto), `live_old_apk_has_no_tokens` (solo `requested` → `Current.Tokens == null`,
  secondi dall'orologio), `live_headset_stale` (ultimo campione dell'app 11 s fa → `true`), `live_replay_real_session`
  (`Replay(…20261204_152416_device, 1.0)` → 6 `done`, scatola 3,3 s; a 0,5 un oggetto `generating`; `Fps.Count > 0`).
- [ ] **Step 2–4:** fallisce, implementa, passa.

### Task 11: il log in un cassetto

**Files:** Create `tools/control/src/LogDrawer.cs`; Modify `tools/control/src/MainForm.cs`

**Interfaces:**
- Produces: `sealed class LogDrawer : Panel { bool Open {get; set;}; void Show(string time, string text, bool error); }`
  chiuso = riga di 32 px (`#2A2E30`, scheda «Log» `#1F2325`, ultimo evento, numero di righe, «▲»); aperto = la console
  di oggi; altezza aperta salvata in `EdgeControl.ini` come oggi; un errore apre la riga in rosso senza aprire il
  cassetto.
- [ ] **Step 1:** `MainForm` sostituisce lo splitter con il cassetto; ogni `ConsoleTab.Write` aggiorna la riga.
- [ ] **Step 2:** verifica: `EdgeControl.exe --snapshot <dir>` → nelle immagini la riga scura in fondo (32 px), nessuna
  console aperta; aprendo e chiudendo a mano l'altezza resta.

---

## Fase C: la pagina Sessione

### Task 12: le scelte e i comandi senza interfaccia

**Files:** Create `tools/control/src/SessionSettings.cs` (da `ServerPage.ServerArgs/ServerCommand/SessionCommand` e
`DevicePage.SettingsArgs/AlignToHeadset/LoadSettings/SaveSettings`)

**Interfaces:**
- Produces: `sealed class SessionSettings { string Where /*"edge"|"headset"*/; string Model; string Link
  /*"wifi"|"usb"|"sim"*/; string Backend, Precision, Encoder; bool Speculator, SyncReadback, AllObjects;
  decimal Budget, Tokens; List<string> Objects /*vuota = tutti*/; /* Edge: */ string EdgeBackend /*"model"|"classical"|
  "mock"*/, Method, Device, EdgePrecision, Variant, Extra; decimal Port, Batch, Faces, MockDelay; bool BatchOn, FacesOn,
  Quality, SaveMeshes;
  void Load(Settings s); void Save(Settings s); /* stesse chiavi di oggi: server_*, od_* */
  List<string> ServerArgs(bool forSession); (List<string> Args, string Title) ServerCommand();
  List<string> EdgeSessionCommand(); List<string> DeviceCommand(params string[] command);
  bool AlignTo(string ondeviceJson) /*true se è cambiato qualcosa*/; }`.
- [ ] **Step 1:** controlli `settings_device_command` (headset, meshinpainting, cpu, fp32, start, 900 s, 4000 token, i
  sei oggetti, all_objects → `tools\quest\quest.py session device --model meshinpainting --backend cpu --precision
  fp32 --encoder start --max-new-tokens 4000 --time-budget-s 900 --export --all-objects --objects
  box_01,chair_01,table_01,bookcase_01,lamp_01,bench_01`), `settings_edge_session_command` (MeshPad, Wi-Fi, 300 s,
  tutti → uguale a quello che costruisce oggi `ServerPage.SessionCommand` con le stesse scelte),
  `settings_align_to_headset` (il JSON letto dal visore il 7 dicembre → Model meshinpainting, Backend cpu,
  AllObjects false, sei oggetti).
- [ ] **Step 2–4:** fallisce, implementa (spostando il codice, non riscrivendolo), passa; `test_control_app` passa.

### Task 13: il ciclo di vita senza interfaccia

**Files:** Create `tools/control/src/SessionRunner.cs` (da `ServerPage`: `StartServer`, `StopServer`, `StartSession`,
`StartDeviceSession`, `EndSession`, `DiscardSession`, `DeleteSessionDir`, `OnSessionLine`, `SessionFinished`)

**Interfaces:**
- Consumes: `SessionSettings` (Task 12).
- Produces: `sealed class SessionRunner { SessionRunner(MainForm app); enum Phase { Idle, ServerOnly, Running, Ending };
  Phase State; string SessionDir, LastSessionDir; bool DeviceSession; DateTime Started;
  Task StartServer(SessionSettings s); Task StopServer(); Task StartSession(SessionSettings s); void End(); void Discard();
  event Action Changed; }`; `MainForm` usa `App.Runner` dove oggi usa `App.ServerPage` (rail, chiusura, monitor).
- [ ] **Step 1:** sposta il codice; i messaggi di conferma restano gli stessi.
- [ ] **Step 2:** verifica a mano su questo PC: «Avvia solo il server» con Finto e Simulatore → `/health` risponde;
  «Ferma» → porta libera, nessun processo `python` rimasto (Gestione attività).

### Task 14: Sessione, prima di avviare

**Files:** Create `tools/control/src/SessionPage.cs`, `tools/control/src/Forecast.cs`

**Interfaces:**
- Consumes: `KeySwitch`, `Readout` (6), `RoomPlan` (9), `SessionSettings` (12), `SessionRunner` (13).
- Produces: `Forecast.For(Repo repo, string model, string where, string backend) -> Dictionary<string, double>` (secondi
  per oggetto dalla sessione salvata più recente con lo stesso modello e posto: `ondevice_timings.csv` sul visore,
  `edge_requests.csv` sull'Edge); `SessionPage : Page` con `NavText => "Sessione"`.
- Layout (dal bozzetto): riga in alto 74 px con «Dove gira il modello», «Modello» (+ «Altro…» = TreeMeshGPT, metodo
  classico, finto), «Calcolo» (visore) o «Collegamento» (Edge), pulsanti a destra; stanza 612 px a sinistra con
  «tutti» / «nessuno»; colonna destra con le opzioni della modalità e la previsione.
- [ ] **Step 1:** controllo `forecast_meshinpainting_cpu` (meshinpainting, headset, cpu → scatola 3,3 ± 0,1, sedia
  36,7 ± 0,1).
- [ ] **Step 2–4:** fallisce, implementa, passa.
- [ ] **Step 5:** verifica: `--snapshot <dir>` → `1_Sessione.png` mostra la riga dei tasti, la stanza con i sei oggetti
  scelti in inchiostro, le opzioni e la previsione; tutto entro 1366×768.

### Task 15: Sessione, durante e dopo

**Files:** Modify `tools/control/src/SessionPage.cs`, `tools/control/src/Program.cs` (`--replay <cartella>` per
`--snapshot`), `tools/control/src/Monitors.cs` (`RequestRow.MeshFile` dalla colonna `mesh_file` di `/requests`)

**Interfaces:**
- Consumes: `SessionLive` (10), `StripChart` (7), `MeshThumbs` (8), `ServerStatus.Health["current"]` (4),
  `RequestRow` (con il nuovo campo `MeshFile` dalla colonna `mesh_file`).
- Produces: durante = riga bloccata, «Annulla» e il rosso «Termina e salva»; stanza con gli stati; a destra oggetto in
  lavorazione (spia ambra lampeggiante, nome, secondi, token, token/s, ms per passo, barra contro la previsione), tracce
  «Visore» (fps con la soglia 72; CPU e GPU; con l'Edge anche la GPU del PC), temperatura, memoria libera, batteria,
  memoria dell'app, «Pronte» con anteprima, tempo, token, F-score; «il visore non risponde» se `HeadsetStale`. Dopo =
  riepilogo (pronte su scelte, tempo totale, mediana, fps mediani) con «Apri in Risultati» e «Nuova sessione».
- [ ] **Step 1:** verifica: `EdgeControl.exe --snapshot <dir> --replay benchmarks\results\quest\20261204_152416_device`
  → `1_Sessione.png` corrisponde al bozzetto (libreria in generazione, tre pronte con anteprima, tracce, numeri).
- [ ] **Step 2:** verifica dal vivo con il visore: una sessione MeshInPainting CPU su due oggetti → la stanza e i
  numeri seguono la prova; alla fine il riepilogo; la cartella contiene `events.jsonl` e `summary.json`.

### Task 16: barra con quattro voci, via le pagine vecchie

**Files:** Modify `tools/control/src/MainForm.cs`; Delete `tools/control/src/ServerPage.cs`,
`tools/control/src/DevicePage.cs`

**Interfaces:**
- Produces: voci Sessione, Visore, Risultati, Strumenti; righe di stato di Sessione: «<modello> sul visore» o
  «<modello> sull'Edge» e «k di n pronte, mm:ss» durante, «pronta» / «server acceso» altrimenti.
- [ ] **Step 1:** rimuovi le pagine; nessun riferimento rimasto (`grep -n "ServerPage\|DevicePage" tools/control/src`
  vuoto).
- [ ] **Step 2:** build, `pytest -q tests/test_control_app.py tests/test_control_selftest.py` passano; snapshot con
  quattro voci.

---

## Fase D: le altre pagine

### Task 17: Visore

**Files:** Modify `tools/control/src/HeadsetPage.cs`, `tools/control/src/Adb.cs`, `tools/control/src/Monitors.cs`

**Interfaces:**
- Produces: `HeadsetStatus` += `double? TempC, StorageFreeGb`; `Adb.ParseBatteryTemp(string dumpsys) -> double?`,
  `Adb.ParseStorageFree(string df) -> double?`; pagina: a sinistra i numeri grandi (batteria, temperatura, memoria e
  spazio liberi, fps se l'app gira), collegamento, app installata contro APK sul PC, «Modelli sul visore» con dimensioni
  e spia verde sull'attivo; a destra le azioni di oggi.
- [ ] **Step 1:** controlli `adb_parse_battery_temp` (`temperature: 331` → 33,1), `adb_parse_storage_free` (la riga
  `/dev/fuse 53G 42G 11G 80% /storage/emulated` → 11).
- [ ] **Step 2–4:** fallisce, implementa, passa; snapshot `2_Visore.png`.

### Task 18: Risultati

**Files:** Modify `tools/control/src/ResultsPage.cs`

**Interfaces:**
- Consumes: `summary.json` (Task 1), `MeshThumbs` (8), `StripChart` (7).
- Produces: dettaglio disegnato (intestazione; tabella con barre dei tempi, token, `MeterBar` F-score, anteprima;
  fps nel tempo con i tratti di generazione ombreggiati); con due sessioni spuntate il confronto (per oggetto: due tempi,
  rapporto «×4,8», due F-score); senza `summary.json` il pulsante «Rigenera il riassunto» lo crea
  (`benchmarks/quest_report.py <cartella>`).
- [ ] **Step 1:** controllo `results_reads_summary_json` (un JSON di prova con due oggetti → righe, massimo dei tempi,
  F-score).
- [ ] **Step 2–4:** fallisce, implementa, passa; snapshot `3_Risultati.png` (sessione del 4 dicembre con anteprime) e
  confronto CPU/GPU di MeshInPainting.

### Task 19: Strumenti

**Files:** Modify `tools/control/src/ToolsPage.cs`

**Interfaces:**
- Produces: `SetupSteps.Parse(IEnumerable<string> lines) -> List<(string Step, string State)>` con i passi ambiente
  Python, PyTorch, dipendenze, modelli e pesi, adb, scena, test, ciascuno `todo|running|ok|failed` dalle righe
  `[setup] …` di `tools/setup_pc.py`; pagina: elenco con spia per passo accanto alle opzioni di oggi.
- [ ] **Step 1:** controllo `setup_steps_parse` (righe d'esempio prese dall'output reale di `setup_pc.py --dry-run` →
  stati attesi).
- [ ] **Step 2–4:** fallisce, implementa, passa; snapshot `4_Strumenti.png`.

---

## Fase E: chiusura

### Task 20: documenti, APK, verifica finale

- [ ] **Step 1:** README 8.1 (EdgeControl) riscritto per le quattro pagine; CLAUDE.md (paragrafo EdgeControl: pagine,
  componenti, `--selftest`, `--replay`, `events.jsonl`, `summary.json`, `/health current`); `docs/stato_progetto.md`
  (nuova sezione); memoria (aspetto approvato il 7 dicembre).
- [ ] **Step 2:** nuova APK (`QuestBuild.BuildFromCommandLine`), poi `git checkout --` dei quattro file di impostazioni
  che Unity cambia da sé.
- [ ] **Step 3:** `python -m pytest -q tests` tutto verde; `python tools/control/build.py --check` aggiornato.
- [ ] **Step 4:** snapshot delle quattro pagine controllate a occhio contro il bozzetto; una sessione vera sul visore e
  una con l'Edge seguite dalla pagina Sessione.
- [ ] **Step 5:** chiedi all'utente se committare (niente `Co-Authored-By`).
