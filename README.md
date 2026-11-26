# ondemand-mesh-vr

Ricostruzione **on-demand** di mesh 3D da point cloud sparse per visori VR standalone
(Meta Quest 2 / Quest 3S) tramite inferenza assistita da un nodo **Edge**.

**Fase 1, costo dei modelli** (sezioni 1-7):
- integrazione di tre modelli generativi point-cloud→mesh dello stato dell'arte:
  [MeshAnything V2](https://github.com/buaacyw/MeshAnythingV2), [FastMesh](https://github.com/jhkim0759/FastMesh)
  e [TreeMeshGPT](https://github.com/sail-sg/TreeMeshGPT);
- una suite di benchmark che misura latenza, memoria e dimensione della mesh prodotta;
- una stima della fattibilità sul SoC dei visori, che motiva l'offloading sull'Edge.

**Fase 2, prototipo on demand** (sezione 8): server Edge, app Unity per il Quest 2 che chiede la mesh di un oggetto
quando entra nel campo visivo, strumenti per misurare le sessioni sul visore.

**Fase 3, dagli schizzi 2D** (sezione 9, dal 18 novembre 2026): [MeshPad](https://derkleineli.github.io/meshpad/), un
modello autoregressivo che genera la mesh da uno schizzo (un'immagine dei bordi dell'oggetto), integrato come gli altri
modelli e nel server Edge. Il lavoro delle fasi 1 e 2 è archiviato sul disco esterno (`docs/stato_progetto.md`, sezione 0).
Dal 24 novembre MeshPad può girare anche **sul visore stesso**, senza server, per misurare quanto calano le prestazioni
(sezione 9.2).

Documentazione:
- [`docs/stato_progetto.md`](docs/stato_progetto.md): **da leggere per primo**. Dove siamo, cosa è stato misurato, cosa non è verificato, cosa resta da fare.
- [`docs/requisiti_calcolo.md`](docs/requisiti_calcolo.md): analisi di VRAM/RAM, banda, FLOPs ed energia, e incompatibilità con ARM64/Horizon OS.
- [`docs/metodologia_benchmark.md`](docs/metodologia_benchmark.md): come si misura, le formule di stima e i limiti.
- [`docs/risultati_benchmark.md`](docs/risultati_benchmark.md): tabelle generate dai report in `benchmarks/results/final_*`.

**In sintesi (Fase 1):**
- **Costo indipendente dalla densità.** Il costo è dominato dal decoding autoregressivo, che è
  memory-bound: ogni token rilegge ~0,6 GB di pesi.
  - Non dipende dalla densità della nuvola: con 100, 500 o 2048 punti la latenza per token cambia di ±4%.
  - Dipende dal numero di facce generate.
- **Misure su hardware di classe mobile** (GeForce GT 1030, banda simile all'Adreno 650 del Quest 2):
  - MeshAnything V2 genera ~23 token/s, cioè 74 s per un semplice box;
  - su una forma più complessa non termina in 25 minuti.
- **Misure su CPU desktop:**
  - FastMesh produce una mesh completa (1 112 vertici) in 225 s;
  - MeshAnything V2 e TreeMeshGPT richiederebbero circa 7–8 minuti per 800 facce.
- **Stime roofline sul visore**, validate entro il 20% sulla GPU locale a contesto breve (ottimistiche
  a contesto lungo):
  - per una mesh da 800 facce in fp16, da ~27 s (FastMesh) a ~3,6 min (MeshAnything V2) sul Quest 2;
  - fino a ~2,6% di batteria per mesh;
  - dal 35% al 57% del budget di memoria dell'app.
- **Offloading.** Su un nodo Edge con GPU moderna la stessa generazione richiede secondi, e la rete
  (pochi KB in upload, decine di KB in download) è trascurabile.

---

## Struttura

```
models/                     wrapper dei modelli (NON è un package Python: vedi nota sotto)
  setup_models.py           clona i repo ufficiali a commit fissati + scarica i pesi (lock: upstream.lock.json)
  test_inference.py         CLI di inferenza / profiling (modalità real | mock | auto)
  test_meshpad.py           MeshPad sugli schizzi: tempi, memoria, accuratezza (sezione 9)
  export_ondevice.py        pacchetto di MeshPad per il visore (Sentis), con verifica contro l'originale (sezione 9.2)
  specs/*.yaml              iperparametri architetturali (letti dai sorgenti ufficiali) per mock e stimatore
  mesh_wrappers/            wrapper per modello, shim FlashAttention-2→SDPA, I/O point cloud, export mesh
data/inputs/                generate_pointclouds.py → nuvole .ply/.xyz/.npy da 100 a 8192 punti + manifest.json
data/outputs/               mesh generate (.obj / .glb)
data/scenes/                build_scene.py + demo_room.yaml → scena di più oggetti salvati come nuvole sparse
benchmarks/                 profiler, modello FLOPs/memoria, stimatore visore, sweep, riepiloghi
  device_profiles.yaml      Quest 2, Quest 3S, GPU edge di riferimento, macchina locale (ogni valore con fonte)
  quest_report.py           riassunto di una sessione sul Quest (rete, caricamento, coda, fps)
  results/                  report JSON/CSV/Markdown: final_* = Fase 1, quest/ = sessioni sul visore
docs/                       stato del progetto, analisi dei requisiti, metodologia, risultati
edge/                       server Edge prototipo (FastAPI): nuvola di punti in ingresso, mesh .glb in uscita
EdgeControl.exe             pannello di controllo per Windows (doppio clic): server, visore, sessioni, risultati,
                            preparazione del PC, con una console (sezione 8.1); sorgenti in tools/control/
tools/quest/quest.py        strumenti per il Quest da riga di comando: verifica, installazione, sessioni di misura,
                            server via cavo o Wi-Fi, log (vedi sezione 8); EdgeControl li usa
unity/OnDemandMeshVR/       progetto Unity 6.3 (template VR): client che chiede le mesh al server e le mostra,
                            o le genera da solo sul visore (Assets/Scripts/OnDevice, sezione 9.2)
tests/                      test unitari (pytest)
third_party/, checkpoints/  codice e pesi upstream (scaricati, non versionati)
                            checkpoints/huggingface/  = pesi MeshAnything V2, FastMesh, OPT (cache HF spostata qui)
                            checkpoints/treemeshgpt/  = pesi TreeMeshGPT (Google Drive)
                            checkpoints/meshpad/      = pesi MeshPad (Google Drive degli autori)
                            checkpoints/torch/        = cache di torch.hub (RADIO v2.5-H, l'encoder di MeshPad)
                            checkpoints/ondevice/     = pacchetti per il visore (export_ondevice.py)
```

> `models/` non contiene `__init__.py` di proposito: FastMesh ha un package top-level chiamato `models`,
> che altrimenti verrebbe oscurato dalla nostra cartella. I nostri moduli stanno in `models/mesh_wrappers/`.

## 0. Su un PC nuovo (anche quello del laboratorio): un comando

```powershell
git clone https://github.com/plg2001/ondemand-mesh-vr.git; cd ondemand-mesh-vr
```

Poi doppio clic su **`EdgeControl.exe`**, pagina **Strumenti → Prepara / controlla il PC** (si apre anche senza
l'ambiente Python; «Pesi da» = `--checkpoints-from`, per i pesi da un disco esterno), oppure da terminale
`py tools\setup_pc.py`.

`tools/setup_pc.py` prepara tutto e si può rilanciare (salta quello che è già fatto; su questo PC controlla soltanto):
ambiente `.venv` con **Python 3.11** (con `uv`, se c'è, che scarica da solo il 3.11; altrimenti `py -3.11` /
`python3.11`); **PyTorch 2.7.1 per la scheda del PC** (CUDA 12.8 per le RTX 50, CUDA 11.8 per le altre NVIDIA dalla
GT 1030 alla RTX 40, CPU senza NVIDIA; `--cuda` la forza) e poi `requirements.txt`; codice dei modelli ai commit
fissati e **pesi alle revisioni di `models/upstream.lock.json`** (stessi file su ogni PC, controllati con sha256);
**adb**, se il PC non ne ha uno (Unity, Android SDK, Meta Quest Developer Hub): il pacchetto ufficiale platform-tools di
Google (circa 7 MB, licenza dell'Android SDK) scaricato in `tools/platform-tools`; nuvole di prova e scena con le nuvole
di riferimento per l'accuratezza; test. Opzioni: `--dry-run` (mostra soltanto), `--skip-weights`, `--no-tests` (in
EdgeControl sono le caselle della stessa pagina), `--no-adb`.

**Pesi su disco esterno** (11 GB, utile se la rete del laboratorio è lenta o Google Drive blocca TreeMeshGPT): su questo
PC `python tools/setup_pc.py --export-checkpoints E:/checkpoints` (in EdgeControl: «Esporta i pesi…») copia solo i 6 file dei pesi (10,6 GB, senza i
doppioni della cache di Hugging Face); sull'altro PC `--checkpoints-from <quella cartella>` li copia e li verifica senza
scaricare nulla. Senza Python 3.11 sul PC: installarlo da python.org, oppure installare
[uv](https://docs.astral.sh/uv/), che lo scarica da solo.

Niente dipende da questo PC: percorsi relativi alla cartella del progetto, pesi e cache dentro `checkpoints/`, orari
dei log in secondi dal 1970 (`t_epoch`) e fuso del visore registrato a ogni sessione, `adb` cercato nei posti usuali,
`EdgeControl.exe` che non va installato (usa il .NET Framework di Windows). Gli script Python funzionano anche su
Linux e macOS, ma i due PC del progetto sono Windows.

## 1. Ambiente (Windows 11, Python 3.11)

A mano, se non si usa `setup_pc` (su questo PC è già fatto):

```powershell
py -3.11 -m venv .venv                     # open3d 0.18 non ha wheel per Python >= 3.12
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install --no-cache-dir -r requirements.txt   # torch 2.7.1+cu118 (~2.8 GB), include i kernel Pascal sm_61
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_arch_list())"
```

- **flash-attn non serve e non va installato** su Windows o su GPU pre-Ampere.
  - MeshAnything V2 e FastMesh hanno `flash_attention_2` cablato nel codice.
  - `mesh_wrappers/flash_shim.py` lo sostituisce a runtime con `torch.nn.functional.scaled_dot_product_attention`.
  - Lo shim è numericamente equivalente: lo verifica `tests/test_flash_shim.py`.
- Spazio su disco necessario: circa 5 GB per l'ambiente e circa 11 GB per i pesi di default.

## 2. Codice e pesi dei modelli

```powershell
python models/setup_models.py                  # repo + pesi di default: MA V2, TreeMeshGPT 7bit, FastMesh V1K
python models/setup_models.py --skip-weights   # solo codice (basta per la modalità mock)
python models/setup_models.py --models fastmesh --fastmesh-variants V4K
python models/setup_models.py --models treemeshgpt --tmg-variants 9bit
python models/setup_models.py --models meshpad # MeshPad: 4 repo e 4,1 GB di pesi (sezione 9)
```

| Modello | Pesi | Dimensione | Licenza |
|---|---|---|---|
| MeshAnything V2 | HF `Yiwen-ntu/meshanythingv2` | 2.0 GB | S-Lab 1.0 (non commerciale) |
| FastMesh V1K / V4K | HF `WopperSet/FastMesh-V1K` / `-V4K` | 4.4 GB ciascuno | S-Lab 1.0 (non commerciale) |
| TreeMeshGPT 7bit / 9bit | Google Drive (gdown) | 5.0 GB (7bit) | MIT |
| MeshPad (aggiunta + speculatore) | Google Drive degli autori, più RADIO v2.5-H da HF `nvidia/RADIO` | 1,9 + 2,2 GB | Automotive Development Public Non-Commercial 1.0 (MeshPad) |

Se gdown fallisce per la quota di Google Drive, scarica a mano il file indicato nel messaggio di errore e
salvalo in `checkpoints/treemeshgpt/`.

## 3. Point cloud di test

```powershell
python data/inputs/generate_pointclouds.py                      # bunny, box, sphere, tmg_cat, mav2_wand, fastmesh_001
python data/inputs/generate_pointclouds.py --shapes bunny armadillo --counts 100 500 2048 8192
python data/inputs/generate_pointclouds.py --list
```

Per ogni forma e ogni N vengono scritti tre file:
- `.ply`: xyz + normali;
- `.xyz`: solo coordinate, la rappresentazione "sparsa" da tenere sul visore;
- `.npy`: formato `pc_normal` (N×6).

Si aggiunge una nuvola densa di riferimento (50k punti) per le metriche di qualità.
`test_inference.py` genera da sé gli input mancanti.

## 4. Inferenza e profiling di un singolo caso

```powershell
# auto: real se repo, pesi e memoria disponibile lo consentono, altrimenti mock
python models/test_inference.py --model meshanything --points 500
python models/test_inference.py --model treemeshgpt --points 2048
python models/test_inference.py --model fastmesh --points 100

# mock / profiling: senza pesi né GPU
python models/test_inference.py --model fastmesh --points 2048 --mode mock --surrogate-layers 2

# reale su CPU, troncato a 64 token: misura ms/token reali e stima la generazione completa
python models/test_inference.py --model meshanything --points 2048 --mode real --device cpu --max-new-tokens 64 --force

# reale su GPU, generazione completa, con export .obj/.glb e metriche di qualità
python models/test_inference.py --model meshanything --shape mav2_wand --points 2048 --mode real --device cuda --precision fp16-full --quality
```

Flag principali:

| Flag | Significato |
|---|---|
| `--model` | `meshanything`, `fastmesh` o `treemeshgpt` |
| `--variant` | FastMesh: `V1K` o `V4K`; TreeMeshGPT: `7bit` o `9bit` |
| `--points N` | dimensione della nuvola sparsa (100, 500, 2048…) |
| `--input` / `--shape` | file esplicito, oppure forma presa da `data/inputs/manifest.json` |
| `--mode` | `auto`, `real` o `mock` |
| `--device` | `auto`, `cpu` o `cuda` |
| `--precision` | `fp32`, `fp16`/`bf16` (autocast con pesi fp32, come upstream), `fp16-full`/`bf16-full` (anche i pesi in mezza precisione) |
| `--max-new-tokens N` | run troncato, con estrapolazione della generazione completa |
| `--time-budget-s S` | interrompe la generazione dopo S secondi, conservando i tempi per token (run troncato) |
| `--assume-faces F` | facce in uscita ipotizzate, per mock e stime (default 800) |
| `--surrogate-layers k` | mock: cronometra k layer del decoder sul device reale e scala alla profondità piena |
| `--upsample repeat\|jitter` | come portare la nuvola sparsa al numero di punti nativo del modello (8192/4096) |
| `--normals auto\|file\|estimate` | normali dal file, oppure stimate con Open3D (KNN) |
| `--repeats R --warmup W` | ripetizioni, con media ± deviazione standard |
| `--quality` | Chamfer-L2 / F-score rispetto alla nuvola densa di riferimento |
| `--force` | tenta comunque l'esecuzione reale anche se la memoria stimata non basta (dimostrazione OOM) |
| `--json-out` / `--csv-out` | percorsi dei report |

Lo script stampa una tabella `Metrica | Valore` con:
- tempo di inferenza, diviso in encoder, prefill, decoding ed eventuale FaceGen;
- ms/token, picco VRAM (`torch.cuda.max_memory_allocated` / `reserved`) e picco RAM host;
- energia GPU (NVML, se il device la espone), FLOPs, vertici e triangoli, file `.obj`/`.glb`;
- stima per Quest 2 e Quest 3S, e confronto con l'offload su edge.

Il report JSON completo viene salvato in `benchmarks/results/runs/`.

## 5. Sweep di benchmark

```powershell
python -m benchmarks.run_benchmarks --modes mock --points 100 500 2048            # tutti i modelli, senza pesi
python -m benchmarks.run_benchmarks --modes real --device cpu --points 500 2048 --max-new-tokens 64 --force
python -m benchmarks.run_benchmarks --modes real --device cuda --repeats 3 --warmup 1 --quality   # nodo edge
python -m benchmarks.summarize "benchmarks/results/runs/*.json" --out docs/risultati_benchmark.md
python -m benchmarks.requirements_tables --faces 400 800 1500   # tabelle memoria/latenza/energia del visore
```

- Ogni configurazione gira in un processo separato, così l'OOM di un run non interrompe lo sweep.
- L'output va in `benchmarks/results/<timestamp>/`: `results.csv`, `results.json`, `system.json` e `summary.md`. Un
  run che non finisce lascia il suo output in `runs/<configurazione>.log.txt` e il motivo compare a schermo.
- Prima di partire `test_inference.py` stima la memoria necessaria e rinuncia se non basta: sulla GT 1030
  MeshAnything V2 è appena sopra la stima (1,77 GB contro 1,60 liberi) ma in pratica ci sta, quindi qui serve
  `--force`; sulla GPU del laboratorio no.
- `--normals file|estimate` (anche tutti e due: una configurazione ciascuno): `file` dà ai modelli le normali vere
  della mesh originale, `estimate` le stima dai punti con Open3D, **come fa il server per il visore**, che manda solo
  i punti. Il default `auto` usa quelle del file (così sono stati misurati tutti i risultati della Fase 1). La tabella
  ha una colonna *Normali*; TreeMeshGPT 7 bit non le usa.

**La tabella della tesi** (sul PC del laboratorio, nessun visore): le sei forme della scena di prova (`box`, `bunny`,
`fastmesh_001` = pupazzo, `sphere`, `tmg_cat` = gatto, `mav2_wand` = bacchetta), i tre modelli, accuratezza, normali
vere e stimate. Circa un'ora sulla GPU:

```bash
.venv/bin/python -m benchmarks.run_benchmarks --modes real --device cuda --points 2048 --quality --time-budget-s 300 --repeats 3 --warmup 1 --shapes box bunny fastmesh_001 sphere tmg_cat mav2_wand --normals file estimate
```

**Metodi classici** (`models/mesh_wrappers/classical.py`, Open3D, CPU): involucro convesso, alpha shape, Ball
Pivoting, Poisson, sugli stessi ingressi, riferimento e misura dei generativi, per rispondere a "serve davvero un
modello generativo?". Normali vere e stimate, piena risoluzione e ridotta a 1000 triangoli, e nella stessa tabella le
mesh complete dei generativi già misurate (risultati e commento: `docs/stato_progetto.md`, sezione 4.6). Un paio di
minuti su questo PC:

```powershell
python -m benchmarks.classical_baselines                          # sei forme della scena, 2048 punti
python -m benchmarks.classical_baselines --shapes bunny --points 500 2048 --target-faces 500 1000
python -m edge.server --backend classical --method ball_pivoting  # gli stessi metodi dal server, anche per il visore
```

## 6. Test

```powershell
python -m pytest -q tests
```

## 7. Il PC del laboratorio (Windows, GPU NVIDIA)

Sul PC del laboratorio gira lo stesso codice: si prepara come ogni PC nuovo (sezione 0), con EdgeControl. Su Windows
non c'è il kernel FlashAttention: si usa lo shim SDPA (sezione 1), con gli stessi risultati. La tabella della tesi:

```powershell
.venv\Scripts\python.exe -m benchmarks.run_benchmarks --modes real --device cuda --precision fp16 --repeats 3 --warmup 1 --quality
```

Il profiler legge l'energia della GPU via NVML (se la scheda la fornisce); quella della CPU (RAPL) solo su Linux.

**Con il visore**, due modi:

1. **Visore collegato al PC del laboratorio** (più semplice, niente rete da configurare): lì si usa EdgeControl come
   qui (pagina Server, «Sessione di misura»). `adb` arriva con Unity (modulo Android Build Support) o con Meta Quest
   Developer Hub; Unity serve solo per ricostruire l'app: l'APK già installato sul visore basta.
2. **Visore collegato a questo portatile, server sul PC del laboratorio**: sul laboratorio, in EdgeControl, pagina
   Server: «Quest via Wi-Fi» (il server risponde alla rete), il modello e, nelle opzioni avanzate, «salva le mesh»,
   poi «Avvia server»; alla prima volta Windows chiede il permesso del firewall: va consentito sulle reti private.
   Sul portatile, in EdgeControl, pagina Server: «Quest via Wi-Fi», spunta
   «server su un altro PC» con `http://<indirizzo del laboratorio>:8000` e «Sessione di misura» (da terminale:
   `python tools\quest\quest.py session wifi --server http://<indirizzo del laboratorio>:8000`). La sessione non avvia nessun
   server, misura la differenza tra gli orologi di visore, portatile e server, e alla fine scarica dal server le righe
   del suo log e le mesh di questa sessione (`GET /requests`, `GET /meshes/...`). Le reti universitarie spesso
   isolano i dispositivi: se il visore non raggiunge il server, serve un router proprio (o il modo 1).

## 8. Prototipo on-demand: server Edge + client Unity

Il visore (il Quest 2, oppure Unity sul PC con l'XR Device Simulator) manda una nuvola di punti al server Edge, che
risponde con la mesh ricostruita in formato `.glb`; Unity la carica a runtime.

```
Unity (SceneObject)     ── punti float32, ~24 KB ──►  server Edge (python -m edge.server)
                                                       modello: mock (inviluppo convesso) o rete vera
Unity (RuntimeMeshLoader) ◄──── mesh .glb ───────────  + header con i tempi di ogni fase
```

**Server**: su Windows si avvia da **`EdgeControl.exe`**, pagina Server (sezione 8.1): chi lo usa (simulatore, Quest
via Wi-Fi o via cavo), come ricostruisce (finto con 2 s di attesa, modello generativo con il limite di tempo, metodo
classico) e quali oggetti, poi «Avvia server». Da terminale, dalla radice del repository:

```powershell
python -m edge.server                                       # backend mock: inviluppo convesso, niente pesi né GPU
python -m edge.server --mock-delay-s 3                      # mock con 3 s di inferenza simulata per richiesta
python -m edge.server --backend model --model meshanything  # modello vero (pesi in checkpoints/)
python -m edge.server --backend model --model fastmesh --time-budget-s 300   # risposta 504 dopo 5 minuti
python -m edge.server --backend model --model meshanything --objects box_01  # serve solo questi oggetti, gli altri 409
python -m edge.server --save-meshes out/meshes              # salva anche ogni mesh inviata (.glb)
python -m edge.server --no-quality                          # niente misura dell'accuratezza (latenza pura)
```

- Documentazione interattiva delle API, con la possibilità di provarle dal browser: http://127.0.0.1:8000/docs
- Il backend **mock** serve a sviluppare il protocollo sul PC: risponde in pochi ms con l'inviluppo convesso dei
  punti, nella stessa posizione e dimensione dell'oggetto. Il backend **model** carica la rete una sola volta
  all'avvio e la riusa per ogni richiesta.
- Le richieste vengono servite **una alla volta** (il modello occupa la GPU): quelle in attesa lo vedono in `X-Queue-Ms`.
- Con `--host 0.0.0.0` il server è raggiungibile dagli altri dispositivi della rete (per il Quest); serve anche
  aprire la porta nel firewall di Windows.

| Endpoint | Cosa fa |
|---|---|
| `GET /health` | stato del server, backend e modello caricati |
| `POST /reconstruct?format=xyz&object_id=...` | corpo = punti float32 little-endian (N×3, oppure N×6 con `format=xyzn`) → `.glb` |
| `GET /shapes` | nuvole salvate sul server (`data/inputs/manifest.json`) |
| `GET /shapes/{nome}/points?points=2048` | punti di una nuvola salvata sull'Edge (scenario "la scena sta sull'Edge") |
| `GET /shapes/{nome}/mesh?points=2048` | mesh ricostruita da una nuvola salvata sull'Edge |

Header della risposta, in millisecondi: `X-Queue-Ms`, `X-Preprocess-Ms`, `X-Inference-Ms`, `X-Postprocess-Ms`,
`X-Export-Ms`, `X-Server-Ms` (totale lato server). Il client calcola rete + overhead HTTP come
`round trip − X-Server-Ms`. Ogni richiesta è registrata anche in `benchmarks/results/tmp/edge_requests.csv`
(cartella non versionata), con l'indirizzo da cui è arrivata (`client`: `127.0.0.1` per l'editor e per il visore via
cavo, l'indirizzo del visore via Wi-Fi). Un log con le colonne di una versione precedente viene rinominato
(`edge_requests_old_<data>.csv`) invece di essere mescolato alle righe nuove.

**Accuratezza.** Se l'oggetto è uno della scena (`--scene`, default `demo_room`) il server confronta la mesh con
quella originale, cioè con la nuvola densa che `build_scene.py` ne ha campionato (`data/scenes/<scena>/<id>_ref.npy`,
stesso sistema di riferimento dei punti e della mesh): F-score all'1% della diagonale, precisione (la mesh non
inventa parti), richiamo (non ne dimentica), Chamfer-L2. Vanno negli header `X-FScore`, `X-Precision`, `X-Recall`,
`X-Chamfer-L2` e nel log; `X-Quality-Ms` è il tempo del calcolo (50-350 ms, cresce con i triangoli), **compreso** in `X-Server-Ms`: va tolto per
la latenza della sola ricostruzione. Le nuvole di riferimento non sono versionate: su un altro PC (laboratorio) vanno
generate con `python data/scenes/build_scene.py`, altrimenti il server lo dice e salta la misura. Con il mock
l'involucro convesso fa da riferimento minimo: F-score 1,00 sulla sfera e 0,98 sulla scatola (convesse), 0,39 sul
coniglio, 0,31 sulla bacchetta, 0,26 sul pupazzo, 0,16 sul gatto. `/health` dà anche `typical_s` (mediana del tempo del server sulle ultime mesh; col mock il suo ritardo) e
`budget_s` (limite di tempo, 0 = nessuno), che l'app usa per stimare quanto manca.

**Client Unity** (`unity/OnDemandMeshVR/Assets/Scripts/`): la scena con più oggetti descritta qui sotto. Per ogni mesh
ricevuta la Console di Unity riporta i KB inviati e ricevuti, il round trip diviso in tempo del server e tempo di rete,
e il tempo di caricamento del `.glb`; le stesse misure vanno in `edge_timings.csv`, in `Application.persistentDataPath`
(il percorso viene stampato nella Console alla prima richiesta). Gli endpoint `/shapes/...` (nuvole salvate sull'Edge)
non sono usati dall'app: restano per l'esperimento facoltativo "i punti stanno sull'Edge".

**Scena con più oggetti** (`data/scenes/`). Una scena nasce come mesh disposte in una stanza: un file YAML elenca
forma, posizione, rotazione e dimensione di ogni oggetto ([`data/scenes/demo_room.yaml`](data/scenes/demo_room.yaml):
6 oggetti). Lo script, lanciato una volta sola, campiona ogni oggetto in una nuvola sparsa e scrive la descrizione
della scena:

```powershell
python data/scenes/build_scene.py                           # demo_room: 6 oggetti x 2048 punti = 144 KB
python data/scenes/build_scene.py --points 500              # nuvole più sparse
```

- In `data/scenes/<nome>/` (non versionata): `scene.json`, una nuvola `<id>.xyz` per oggetto e una nuvola densa di
  riferimento `<id>_ref.npy` per le metriche di qualità.
- `scene.json` e le nuvole `.xyz` vengono copiate in `unity/OnDemandMeshVR/Assets/StreamingAssets/Scenes/<nome>/`.
- I punti di ogni oggetto stanno nel suo **sistema locale** (forma centrata, lato maggiore 1): sono quelli che il
  visore conserva e invia. Posizione, rotazione e scala, come in un nodo glTF, lo collocano nella stanza. Così la
  mesh che torna dall'Edge, anch'essa locale, si posiziona da sola.
- Riferimento: glTF (destrorso, +Y in alto, metri). Unity converte come glTFast fa per ogni `.glb`: posizione
  `(-x, y, z)`, rotazione `(x, -y, -z, w)`. Per questo un oggetto con x positivo nel YAML appare a sinistra in Unity.

In Unity: crea un GameObject vuoto in posizione `(0, 0, 0)`, aggiungi il componente **Point Cloud Scene**
(`PointCloudScene.cs`) e assegna `MeshGrey` a *Mesh Material*. Al Play crea un oggetto per ogni elemento della scena e
ne disegna la nuvola come **punti** (segnaposto): piccoli quadratini rivolti verso la camera, colore e diametro in
*Point Color* e *Point Size*. Con *Gizmos* attivo, il riquadro di ogni oggetto ne mostra lo stato: grigio = punti fuori
vista, azzurro = in vista e in attesa, giallo = richiesta in corso, verde = mesh mostrata, rosso = errore (verrà
richiesto di nuovo), magenta = errore, non più richiesto.

*Mode* sceglie il comportamento:

| Mode | Cosa fa |
|---|---|
| `OnDemand` (default) | ogni *Check Interval Seconds* (0,1 s) controlla quali oggetti sono nel campo visivo della camera; chiede all'Edge solo quelli senza mesh, uno alla volta, **prima quello più vicino al centro della vista** (*Queue Order* = `CenterOfView`; con `Nearest` prima il più vicino), e sostituisce i punti con la mesh. Un oggetto fallito viene richiesto di nuovo solo se può servire: server irraggiungibile (quando torna) o errore passeggero (pausa che raddoppia a ogni errore, al massimo 5 minuti). Quelli che il server ha abbandonato per il limite di tempo (504) o rifiutato (4xx, per esempio `--objects`) restano punti. Una mesh che resta fuori vista per *Release After Seconds* (3 s) viene eliminata e l'oggetto torna ai punti. Con *Cache Meshes* il `.glb` ricevuto resta in memoria: quando l'oggetto rientra in vista ricompare subito, senza nuova richiesta e senza attendere quelle in corso verso l'Edge. L'attesa misurata parte da quando l'oggetto entra in vista senza mesh e non si azzera se esce e rientra per poco, né finché la sua richiesta è in corso |
| `ReconstructAllOnStart` | chiede tutti gli oggetti all'avvio, dal più vicino, senza guardare il campo visivo |
| `Manual` | niente di automatico: si usa il menu del componente |

Altri parametri: *View Margin* (allarga il controllo del campo visivo, così la richiesta parte un po' prima),
*Max Distance* (oltre questa distanza gli oggetti restano punti), *Retry After Seconds* (prima pausa dopo un errore
passeggero), *Warm Up Mesh Loading* (all'avvio carica e disegna una volta, invisibile, una mesh minuscola fatta
dall'esportatore del server, `WarmUpMesh.cs`: così la prima mesh vera non paga l'avvio di glTFast e la preparazione
dello shader). Dal menu ⋮ del componente: *Reconstruct all objects*, *Remove all meshes*, *Retry failed objects*,
*Print memory report* (oggetti in vista, mesh mostrate e loro triangoli, memoria dei punti e della cache).

Nel visore il **pannello di stato** ha una riga per la richiesta in corso: oggetto, modello, secondi trascorsi e una
stima di quanto manca, per esempio `Reconstructing box_01 (MeshAnything V2): 23 s, about 43 s left (last time 66 s),
gives up at 120 s`. La stima è il tempo che lo stesso oggetto ha richiesto l'ultima volta con lo stesso modello
(ricordato dall'app tra un avvio e l'altro); se non è mai stato chiesto, il tempo tipico del server. Sopra ogni oggetto
con la mesh compare un'**etichetta** (*Show Object Labels*, `ObjectLabel.cs`) con modello, triangoli, tempo e
accuratezza misurata dal server (F-score, Chamfer, precisione, richiamo); è sempre rivolta verso chi guarda e ha la
stessa grandezza apparente da vicino e da lontano.

Ogni volta che una mesh compare, la Console stampa **quanto è passato da quando l'oggetto è entrato in vista**
(la latenza percepita), quanta parte di quel tempo l'oggetto ha atteso il proprio turno e se la mesh arriva dall'Edge o
dalla cache. Le stesse misure vanno in `ondemand_events.csv`, accanto a `edge_timings.csv` in
`Application.persistentDataPath`.

Per *Point Material* vuoto il componente crea a runtime un materiale `Universal Render Pipeline/Particles/Unlit`:
va bene nell'editor, ma per una build sul visore conviene assegnare un materiale, perché Unity può escludere dalla
build gli shader non usati.

**Sul Quest** (modalità sviluppatore attiva e debug USB autorizzato dentro il visore): la stessa app
gira sul visore. I file di `StreamingAssets` si leggono anche da dentro l'`.apk`, un pannello di stato sotto la linea
dello sguardo mostra server, oggetti e fps, e i materiali dei punti e del pannello stanno in `Assets/Resources` per
finire sempre nella build. In Unity, **Tools → Quest → Prepare and build APK** (`Assets/Editor/QuestBuild.cs`)
applica le impostazioni per il Quest (API minima 29, Internet, IL2CPP/ARM64, simulatore `EditorOnly`) e costruisce
`unity/OnDemandMeshVR/Builds/OnDemandMeshVR.apk`, senza bisogno del visore. Per il resto c'è `EdgeControl.exe`
(sezione 8.1) o, da terminale e su ogni sistema, `tools/quest/quest.py`, che usa `adb` di Unity:

| Comando (`python tools/quest/quest.py ...`) | Cosa fa | In EdgeControl |
|---|---|---|
| `check` | visore collegato e autorizzato? Android abbastanza recente? app installata? | Visore → Controllo completo |
| `install --run` | installa sul visore `Builds\OnDemandMeshVR.apk` (costruito da Unity) e lo avvia | Visore → Installa e avvia |
| `usb --serve` | il visore raggiunge il server **attraverso il cavo** (`adb reverse`), poi avvia il server | Server → Quest via cavo USB |
| `wifi --serve` | scrive sul visore l'indirizzo del PC in rete (`edge_server.txt` nei dati dell'app, letto all'avvio: non serve rifare la build) e avvia il server raggiungibile dal Wi-Fi | Server → Quest via Wi-Fi |
| `logs` | la Console dell'app sul visore, in diretta | Visore → Log Unity dal vivo |
| `pull` | copia i CSV dei tempi dal visore in `benchmarks/results/quest/<data_ora>/` | Visore o Risultati → Copia i CSV |
| `session usb` / `session wifi` | una sessione di misura completa: collegamento, server con un log suo, riavvio dell'app, fps registrati dal visore; con Invio copia tutto in `benchmarks/results/quest/<data_ora>_usb` (o `_wifi`) e scrive `summary.md` | Server → Sessione di misura, poi Termina e salva |

Le opzioni del server passano con `--server-args`, per esempio
`quest.py wifi --serve --server-args "--backend model --model meshanything --time-budget-s 300 --objects box_01"`.
Il riassunto si può rigenerare, anche per le cartelle vecchie, con
`python -m benchmarks.quest_report benchmarks/results/quest/<cartella>` (EdgeControl: Risultati → Rigenera il riassunto).

Note pratiche per le sessioni:
- il cavo resta collegato anche nella sessione Wi-Fi: porta solo il registro degli fps, le richieste passano dal Wi-Fi;
- per finire, **sempre «Termina e salva»** (da terminale: Invio), mai «Interrompi» o la X: i risultati si salvano
  solo così. Va bene anche togliere prima il visore: si perdono solo gli fps degli ultimi secondi (in standby non si
  disegna nulla);
- per un modello vero: Modello generativo, MeshAnything V2, rinuncia dopo 300 s, solo la scatola.
  Sulla GT 1030 MeshAnything V2 ricostruisce la scatola in circa 70 s e non finisce le altre forme in 5 minuti;
  `--objects` («Solo questi») rifiuta subito gli altri oggetti, invece di spendere 5 minuti per ognuno prima di arrendersi;
- Wi-Fi: la prima volta Windows Defender chiede l'accesso, va consentito sulle **reti private**, e la rete del PC deve
  essere *privata* (*Impostazioni → Rete e Internet → Wi-Fi*); prova da telefono: `http://<ip del PC>:8000/health`;
- l'orologio del PC può essere sbagliato di qualche secondo: la sessione misura la differenza col visore e il
  riassunto la corregge (avvisa se cambia durante la sessione);
- lo stick difettoso non serve: sul visore l'app spegne lo spostamento con gli stick (`sticks off` sul pannello), ci si
  muove camminando.

Limiti del prototipo:
- le misure lato Unity riguardano il dispositivo su cui gira: il PC nell'editor, il Quest nella build;
- il progetto Unity consente HTTP non cifrato (*Allow downloads over HTTP* = *Always allowed*): accettabile in
  una rete locale di laboratorio, non per un'app pubblicata.

### 8.1 EdgeControl: il pannello di controllo (Windows)

**`EdgeControl.exe`**, nella cartella del progetto, riunisce in una finestra quello che facevano i file `.bat`: doppio
clic e si sceglie cosa fare. Non va installato (usa il .NET Framework 4.8 che c'è in Windows 10/11) e non apre
terminali: esegue gli stessi script del progetto (`python -m edge.server`, `tools/quest/quest.py`, `tools/setup_pc.py`)
e ne mostra l'output nella console in basso.

- **A sinistra, sempre visibili**: le cinque pagine, ognuna con il suo stato e una spia (verde = acceso o collegato,
  ambra lampeggiante = in avvio, rossa = guasto, grigia = spento): il server (cosa ricostruisce, se è raggiungibile dalla
  rete, quante richieste), il modello sul visore (se l'app genera da sola e con quale modello), il visore (collegato
  via cavo, da autorizzare, batteria, app aperta; senza cavo, l'ultima
  richiesta arrivata via Wi-Fi), le sessioni salvate (quante, l'ultima) e, sotto Strumenti, questo PC (indirizzo in
  rete, memoria e uso della GPU). I pulsanti verdi avviano qualcosa, i rossi lo fermano.
- **Server**: (1) chi lo usa: *Simulatore Unity su questo PC* (`python -m edge.server`, risponde solo a questo PC),
  *Quest via Wi-Fi* (`quest.py wifi --serve`: scrive l'indirizzo sul visore se è collegato col cavo e avvia il server
  raggiungibile dalla rete; si può scegliere l'IP se il PC ne ha più d'uno), *Quest via cavo USB* (`quest.py usb
  --serve`); (2) come ricostruisce: *finto* (involucro convesso, con l'attesa in secondi), *modello generativo*
  (MeshPad, MeshAnything V2, FastMesh, TreeMeshGPT; «rinuncia dopo» = `--time-budget-s`, 300 s di default; per MeshPad
  «insieme, fino a N oggetti» = `--batch N`, sezione 9.3), *metodo classico*
  (Ball Pivoting, Poisson, alpha shape, involucro convesso; riduzione a N triangoli); (3) quali oggetti: tutti, oppure
  solo quelli spuntati (`--objects`: gli altri restano punti). «Opzioni avanzate»: porta, dispositivo, precisione,
  variante, token massimi, misura dell'accuratezza, salvataggio delle mesh, altre opzioni. La riga «Comando» mostra il
  comando esatto (si può copiare). Se c'è già un server acceso fuori dall'app, l'app lo dice e può fermarlo.
- **Sessione di misura** (stessa pagina, con le stesse scelte; Quest via Wi-Fi o via cavo): riavvia sempre l'app
  sul visore (la avvia se è chiusa, la chiude e la riapre se è aperta, così parte senza mesh in memoria); «server su un
  altro PC» (`--server`, solo Wi-Fi). Mostra da quanto è in corso, gli fps
  dell'app e le richieste; «Termina e salva» manda l'Invio, poi «Riassunto» apre il `summary.md` della sessione;
  «Termina senza salvare» (o «Interrompi» nella scheda Sessione), dopo una conferma, ferma sessione e server e cancella la
  cartella della sessione.
  Chiudere l'app durante una sessione chiede se terminarla e salvarla prima.
- **Sul visore**: MeshPad fatto girare dal visore stesso, senza server (sezione 9.2): come (GPU o CPU, pesi fp16 o
  fp32, dove si codificano gli schizzi, speculatore, lettura sincrona, limiti, quali oggetti), il pacchetto su questo PC e sul visore,
  «Prepara sul PC», «Copia e attiva», «Togli dal visore» e la «Sessione sul visore» (copia quello che manca e usa le
  impostazioni della pagina; stessi pulsanti di fine sessione della pagina Server). Dopo non c'è niente da rimettere a
  posto: la «Sessione di misura», il server avviato per il Quest e i collegamenti della pagina Visore riportano da soli
  l'app al server Edge.
- **Visore**: stato (modello, Android, batteria, app installata e quando, indirizzo del server usato dall'app, tunnel
  USB, indirizzo Wi-Fi del visore), «Controllo completo», «Installa e avvia» (avvisa quando l'APK sul PC è più recente di
  quella installata), Avvia / Riavvia / Chiudi l'app, dove l'app cerca il server (Wi-Fi di questo PC, cavo USB, un
  altro PC) senza avviarlo, log di Unity dal vivo, copia dei CSV.
- **Risultati**: le cartelle di `benchmarks/results/quest` con data, collegamento e cosa ricostruiva il server;
  anteprima di `summary.md`, apertura della cartella, «Rigenera il riassunto»; le caselle accanto alle sessioni scelgono
  quelle da cancellare con «Cancella» (dopo una conferma; le cartelle vanno nel Cestino di Windows).
- **Strumenti**: «Prepara / controlla il PC» (`tools/setup_pc.py`, con le sue opzioni e i pesi da un'altra cartella),
  «Esporta i pesi», altri comandi del progetto (test, scena di prova, nuvole, modelli, metodi classici, tabelle dei
  requisiti, stato della GPU) e scorciatoie (cartella, README, stato del progetto, API del server, log del server,
  progetto Unity).
- **Console**: una scheda per il server, una con le **richieste** ricevute dal server (ora, oggetto, esito, tempo,
  triangoli, F-score, da dove), una per la sessione, una per il log del visore e una per gli altri comandi; la spia
  verde indica cosa è in corso. «Interrompi» ferma il processo e tutto quello che ha avviato. Nella riga in basso si
  risponde al processo in corso o, se non ce n'è, si scrive un comando qualsiasi, eseguito nella cartella del progetto
  con la `.venv` attiva (frecce su/giù: comandi precedenti).
- Chiudendo l'app si fermano, dopo una conferma, anche i processi che ha avviato (anche se l'app si chiudesse per un
  errore: nessun server resta acceso di nascosto). Le scelte vengono ricordate
  (`%LOCALAPPDATA%\ondemand-mesh-vr\EdgeControl.ini`); un secondo doppio clic riporta in primo piano quella già aperta.

| Prima (file rimossi) | In EdgeControl |
|---|---|
| `tools\edge\start_edge_server.bat` | Server: Simulatore Unity, Finto, Avvia server |
| `tools\edge\start_model_server.bat` | Server: Simulatore Unity, Modello generativo, oggetti, Avvia server |
| `tools\quest\server_usb.bat`, `server_wifi.bat` | Server: Quest via cavo USB / via Wi-Fi, Avvia server |
| `tools\quest\server_wifi_model.bat` | Server: Quest via Wi-Fi, Modello generativo, Solo questi, Avvia server |
| `tools\quest\session_usb.bat`, `session_wifi.bat` | Server: Sessione di misura, poi Termina e salva |
| `tools\quest\check_headset.bat` | Visore: Controllo completo (lo stato essenziale è sempre a sinistra) |
| `tools\quest\install_app.bat` | Visore: Installa e avvia |
| `tools\quest\show_logs.bat` | Visore: Log Unity dal vivo |
| `tools\quest\pull_results.bat` | Visore o Risultati: Copia i CSV |
| `setup_pc.bat` (e `setup_pc.sh`, `tools/edge/*.sh`) | Strumenti: Prepara / controlla il PC (i server: pagina Server) |

Sorgenti in `tools/control/src/*.cs` (C# per il .NET Framework 4.8, Windows Forms). Dopo una modifica
`python tools/control/build.py` ricompila `EdgeControl.exe` in pochi secondi, con il compilatore C# del .NET SDK o con
quello dentro Unity; `tests/test_control_app.py` controlla che l'exe corrisponda ai sorgenti e che le opzioni che passa
esistano davvero negli script. `EdgeControl.exe --snapshot <cartella>` salva un'immagine di ogni pagina (più le opzioni
avanzate e l'elenco delle richieste) ed esce; `EdgeControl.exe --icon tools\control\EdgeControl.ico` ridisegna l'icona
dal disegno del marchio nei sorgenti.

## 9. MeshPad: dallo schizzo alla mesh

[MeshPad](https://derkleineli.github.io/meshpad/) (TU Monaco con AUDI, ICCV 2025) genera una mesh "da artista" da uno
schizzo: un'immagine 224×224 con i bordi dell'oggetto in nero su bianco. È fatto di un encoder d'immagine (RADIO v2.5-H
di NVIDIA, 652 milioni di parametri), dello stesso decoder autoregressivo di MeshAnything V2 (OPT-350M) e di uno
*speculatore* che, insieme alla prima coordinata di ogni vertice, indovina le altre due. Analisi in
`docs/stato_progetto.md`, sezione 0.1; risultati nella sezione 0.2.

```powershell
python models/setup_models.py --models meshpad      # codice (4 repo ai commit fissati) e pesi: 4,1 GB
python models/test_meshpad.py                       # i sei oggetti della scena, sulla GPU se c'è
python models/test_meshpad.py --shapes box tmg_cat --seeds 0 1 2 --time-budget-s 120
python models/test_meshpad.py --images schizzo.png  # un'immagine qualsiasi: tratti scuri su fondo chiaro
python -m edge.server --backend model --model meshpad --time-budget-s 120
```

- **Schizzi**: `models/mesh_wrappers/sketch.py` li disegna come gli autori (Canny sulle immagini di profondità e di
  normali della mesh; vista di default azimut 45°, elevazione 30°), con il ray casting di Open3D al posto di OpenGL.
  Un PNG in bianco e nero pesa 1-2 KB.
- **Su questo PC** (GT 1030 da 2 GB, di cui circa 0,8 occupati da Windows e dalle app): il decoder va sulla GPU in fp16
  (circa 0,7 GB); RADIO resta sulla CPU (`--encoder-device auto`: CPU se la GPU ha meno di 6 GB), salvato in fp16 e
  calcolato in fp32 un blocco alla volta. Il modello si costruisce "vuoto" e si riempie direttamente da
  `addition.pth`: il caricamento dura pochi secondi.
- **La generazione è campionata** come nella demo degli autori (top-k 10, top-p 0,8, temperatura 0,5): semi diversi
  danno mesh diverse (`--seeds`); `--greedy` per una decodifica deterministica.
- **Accuratezza**: rispetto alla nuvola densa della mesh originale, sia com'è uscita sia dopo la rotazione migliore
  attorno all'asse verticale (MeshPad decide da solo il "davanti" di un oggetto). Risultati in
  `benchmarks/results/meshpad_<data>/summary.md`, con gli schizzi e le mesh `.glb`.
- **Server**: `POST /reconstruct?format=sketch` con il PNG nel corpo; la mesh torna nel sistema locale dell'oggetto
  (riquadro centrato, lato più lungo 1, +Y in alto). Il backend mock risponde con un cubo unitario, per provare il
  protocollo senza modello. Se una sequenza campionata non si decodifica, il server riprova con il seme successivo
  (fino a 3 volte, entro `--time-budget-s`).
- **Ambiente**: MeshPad richiede transformers 4.47 (prima 4.43). È aggiornato in `requirements.txt` e verificato con i
  test e con la modalità mock degli altri tre modelli. flash-attn non serve (stesso shim SDPA).

### 9.1 MeshPad sul visore

La scena di prova (`data/scenes/demo_room.yaml`) dal 18 novembre ha sei oggetti adatti a MeshPad: la scatola davanti e
cinque mobili low-poly del Furniture Pack di Kenney (licenza CC0, in `data/models/kenney_furniture/`): sedia, tavolo,
libreria, lampada da terra, panca. `build_scene.py` scrive per ogni oggetto, oltre alla nuvola, lo **schizzo**
(`<id>_sketch.png`, 0,5-1,6 KB) e lo copia nell'app. Nell'app ogni oggetto senza mesh mostra il suo schizzo su un
cartoncino bianco grande quanto l'oggetto, girato verso chi guarda; quando entra in vista l'app manda il PNG al server
(`format=sketch`) e sostituisce il cartoncino con la mesh. Sceglie da sola cosa mandare: il server dice in `/health` se
prende schizzi (MeshPad), punti (gli altri modelli, i metodi classici) o tutti e due (il mock, che agli schizzi risponde
con un cubo). Il pannello nel visore mostra `input sketch` o `input points`; nell'Inspector, `PointCloudScene` →
**Input** (Auto, Points, Sketch) lo forza.

1. **Server**: EdgeControl, pagina Server, «Quest via Wi-Fi» (o via cavo), modello **MeshPad**, limite di tempo 120 s,
   poi Avvia (oppure «Sessione di misura» per registrare tutto). Da terminale:
   `python tools\quest\quest.py wifi --serve --server-args "--backend model --model meshpad --time-budget-s 120"`.
   Il server si avvia in circa 16 s.
2. **App**: va ricostruita una volta (nuova scena e nuovo codice): in Unity **Tools → Quest → Prepare and build APK**,
   oppure, con l'editor chiuso, da terminale:
   `& "C:\Program Files\Unity\Hub\Editor\6000.3.26f1\Editor\Unity.exe" -batchmode -quit -projectPath unity\OnDemandMeshVR -buildTarget Android -executeMethod QuestBuild.BuildFromCommandLine -logFile build.log`.
   Poi EdgeControl, pagina Visore, «Installa e avvia».
3. **Nel visore**: la scatola davanti arriva in circa 7 s; poi, girandosi, un oggetto alla volta (sulla GT 1030 circa
   10-30 s l'uno: lampada la più veloce, libreria la più lenta). Le mesh restano in memoria: tornando a guardare un
   oggetto, ricompare subito.

### 9.2 MeshPad *sul* visore, senza server

L'app può generare le mesh **da sola, sul Quest**, senza nessun server: fa girare MeshPad con **Sentis**, la libreria di
inferenza di Unity (`com.unity.ai.inference`, già nel progetto). Serve a misurare quanto calano le prestazioni rispetto
all'Edge. Per ora c'è solo MeshPad (gli altri modelli hanno architetture diverse e vanno portati uno per uno).

**Come funziona.**
1. Sul PC `models/export_ondevice.py` scrive un **pacchetto** in `checkpoints/ondevice/meshpad/` (1,84 GB): i pesi di
   MeshPad in file safetensors, senza cambiarne i valori (fp16 come nel checkpoint), con le matrici già trasposte e le
   parti fisse di RADIO calcolate una volta (posizioni per 224×224, token iniziali).
2. `quest.py ondevice push` lo copia sul visore (`<dati dell'app>/ondevice/meshpad/`, solo i file cambiati) e scrive
   `ondevice.json` con le impostazioni scelte; `quest.py session device` fa lo stesso con le sue opzioni prima di
   misurare. All'avvio l'app lo legge: se c'è, non cerca il server. Ogni comando che collega l'app a un server (`usb`,
   `wifi`, `session usb|wifi`) toglie `ondevice.json` (i file del modello restano) e, se l'app stava generando da sola,
   la riavvia: dopo una prova sul visore non c'è niente da rimettere a posto a mano.
3. L'app costruisce le reti in C# (`Assets/Scripts/OnDevice/`): encoder RADIO, decoder OPT-350M con la cache
   chiavi/valori scritta sul posto da un compute shader, speculatore, campionamento e decodifica dei token come
   MeshPad. I pesi vanno direttamente sulla GPU del visore, un tensore alla volta (mai due copie in memoria).
4. Il resto è come con l'Edge: un oggetto alla volta quando entra in vista, cache, etichette, pannello (riga
   `On the headset READY`, token e token/s durante la generazione). Ogni mesh è salvata in `ondevice_meshes/` (OBJ) e
   ogni tentativo in `ondevice_timings.csv`; il riassunto della sessione ne calcola l'accuratezza **sul PC**, con lo
   stesso codice del server.

**Verificato su questo PC** (24 novembre, GT 1030, Sentis GPU): l'implementazione di riferimento in Python del
pacchetto dà gli stessi token di MeshPad originale (`export_ondevice.py --check`), e il codice C# dà gli stessi token
del riferimento, sia in modo deterministico sia campionando con lo stesso seme (autotest, sotto). **Non ancora provato
sul visore.**

**Da EdgeControl**, pagina **Sul visore**: scegli come farlo girare, poi «Sessione sul visore» (copia quello che manca,
la prima volta un paio di minuti per 1,9 GB via cavo, e scrive le impostazioni della pagina), guarda gli oggetti,
«Termina e salva». «Copia e attiva» copia in anticipo e fa generare l'app da sola anche senza sessione. Per tornare
all'Edge non serve niente: la «Sessione di misura» o il server avviato per il Quest (pagina Server) riportano l'app al
server da soli (i file restano sul visore); «Togli dal visore» li cancella. Serve l'APK nuovo (sezione 9.1, punto 2).

| Opzione | Scelte | Cosa cambia |
|---|---|---|
| Calcolo | GPU, CPU | dove Sentis esegue le reti; la GPU è anche quella che disegna la scena |
| Pesi | fp16, fp32 | decoder in memoria: 0,7 GB convertiti a ogni uso, o 1,4 GB senza conversioni (più veloce) |
| Schizzi | sul visore all'avvio, sul visore a ogni richiesta, calcolati sul PC | all'avvio: l'encoder (1,2 GB) codifica tutti gli schizzi e poi viene liberato; a ogni richiesta: resta in memoria e il tempo per oggetto lo comprende; sul PC: niente encoder sul visore |
| Speculatore | sì, no | circa 2,7 token per passo invece di 1 |
| Lettura sincrona | sì, no | aspetta la GPU senza cedere il frame: più veloce, fps più bassi |
| Limiti | 300 s, 4000 token | di una mesh (MeshPad ne ammette fino a 10083 token; la cache cresce di 0,19 MB a token) |
| Quali oggetti | tutti, solo questi | come `--objects` del server: gli altri restano schizzi (e all'avvio non vengono codificati). Per la prima prova basta la scatola: sul visore ogni oggetto può richiedere minuti |

```powershell
python models\export_ondevice.py                    # pacchetto (una volta, circa 30 s); --scene demo_room per «calcolati sul PC»
python models\export_ondevice.py --check            # riferimento contro MeshPad originale (CPU, qualche minuto)
python tools\quest\quest.py ondevice push --backend gpu --precision fp16 --encoder start --objects box_01
python tools\quest\quest.py session device --backend cpu --precision fp32   # copia, imposta e misura, senza server
python tools\quest\quest.py ondevice off            # solo tornare all'Edge (usb, wifi e session usb|wifi lo fanno da sé)
```

**Autotest del codice C#** (con l'editor di Unity chiuso; codice di uscita 0 = superato), contro i dati scritti da
`export_ondevice.py --fixtures`:

```powershell
& "C:\Program Files\Unity\Hub\Editor\6000.3.26f1\Editor\Unity.exe" -batchmode -projectPath unity\OnDemandMeshVR -executeMethod OnDeviceSelfTest.RunFromCommandLine -logFile selftest.log
```

Opzioni: `-ondeviceBackend cpu`, `-ondevicePrecision fp32`, `-ondeviceParts decoder`. `OnDeviceSelfTest.ReconstructFromCommandLine`
fa invece tutto il percorso dell'app (caricamento, generazione, CSV e OBJ in `%USERPROFILE%\AppData\LocalLow\DefaultCompany\OnDemandMeshVR`).
Nell'editor, in Play: `PointCloudScene` → **On Device In Editor** genera le mesh sul PC con il pacchetto di `checkpoints`.

### 9.3 Più oggetti insieme sull'Edge

Un passaggio del decoder costa quasi lo stesso con uno o con sei oggetti (si leggono gli stessi 0,7 GB di pesi), quindi
generare insieme gli oggetti in vista li rende pronti molto prima. `models/mesh_wrappers/meshpad_batch.py` lo fa con lo
stesso algoritmo del visore: ogni oggetto ha il suo seme e il suo campionamento, e in fp32 riceve esattamente i token
che avrebbe da solo (test). Sulla GPU in fp16 le somme cambiano ordine con il numero di oggetti e ogni tanto una scelta
quasi in parità va dall'altra parte (la libreria al token 11): da lì è un altro campione dello stesso modello.

- **Misura del solo decoder**: `python models/test_meshpad_batch.py` (i sei oggetti della scena uno alla volta, a gruppi
  di 2, 3 e tutti insieme; `--groups`, `--device`, `--dtype`). Sulla GT 1030 la scena intera: 102 s uno alla volta, 44 s
  tutti insieme. Risultati in `benchmarks/results/meshpad_batch_<data>/`.
- **Server**: `python -m edge.server --backend model --model meshpad --batch 3` (EdgeControl: Server, Modello
  generativo MeshPad, «insieme, fino a 3 oggetti»). Una richiesta che arriva mentre altre sono in generazione si unisce
  a loro al passaggio successivo, fino a N; le altre aspettano un posto. Usa il pacchetto di `export_ondevice.py` (se
  manca lo scrive all'avvio), l'encoder sulla CPU uno schizzo alla volta (intanto la GPU va avanti con gli altri) e il
  decoder sulla GPU in fp16. `/health` dice `max_batch`; header `X-Batch-Mean` / `X-Batch-Max` e colonne `batch_mean` /
  `batch_max` del log dicono con quanti altri oggetti è stato generato ognuno. Senza `--batch` il server resta quello di
  prima (un oggetto alla volta). Con il mock, `--batch N` accetta N richieste insieme (per provare l'app senza modello).
- **App**: chiede sempre e solo gli oggetti in vista, ma ne tiene aperte fino a `max_batch` richieste insieme (una sola
  con un server senza `--batch` o con il modello sul visore). Pannello: «Reconstructing N together» con una riga per
  oggetto; etichetta sopra l'oggetto: «with K others». Nel riassunto della sessione le colonne «Insieme» e «Attesa».
- **Prova sul PC** (GT 1030, i sei schizzi mandati insieme al server, encoder compreso): tutti pronti dopo 104,7 s uno
  alla volta, 66,4 s con `--batch 3`, 59,6 s con `--batch 6`, con le stesse mesh. L'encoder sulla CPU (2,2 s a schizzo)
  fa entrare gli oggetti nel gruppo uno alla volta.

Per provarlo sul visore: Visore, «Installa e avvia» (APK nuovo); Server, MeshPad con «insieme, fino a 3 oggetti»,
«Tutti», poi «Sessione di misura» (se il visore generava da solo, la sessione lo riporta al server). Per il confronto la
stessa sessione con la casella **accesa e il numero a 1** (`--batch 1`), facendo lo stesso giro della stanza. Con la
casella spenta il server usa la generazione originale di MeshPad, che ha un altro campionamento: le mesh hanno un numero
di token diverso e i tempi per oggetto non si possono confrontare.

**Sul Quest 2** (26 novembre, Wi-Fi, server sulla GT 1030, tutti e sei gli oggetti):

| | `--batch 3` | `--batch 1` |
|---|---|---|
| Ultima mesh, dalla prima richiesta | 64,5 s | 113,7 s |
| Passaggi del decoder al secondo (somma sugli oggetti) | 23,5 | 14,6 |
| fps del visore (mediana) | 72 | 72 |

Quattro mesh su sei sono identiche; sedia (217 triangoli invece di 219, F 0,53 contro 0,54) e libreria (182 invece di
188, F **0,27 contro 0,65**) con `--batch 3` hanno preso un altro ramo (fp16, vedi sopra). I tempi dall'ingresso in
vista alla mesh dei due giri **non si confrontano**: con `--batch 3` tutti gli oggetti sono stati guardati entro 32 s,
con `--batch 1` l'ultimo dopo 98 s, quindi con meno coda. Stima rifacendo il primo giro uno alla volta (stessi istanti
di ingresso in vista, in ordine di arrivo, durate della sessione `--batch 1`): mediana circa 60 s invece di 28,5 s,
ultima mesh circa 113 s invece di 64,5 s.

## Note e limiti noti

- **Windows e VRAM**: con la "CUDA Sysmem Fallback Policy" del driver (attiva di default) le allocazioni
  oltre la VRAM finiscono nella RAM di sistema invece di dare OOM.
  - Il run "funziona", ma molto più lentamente.
  - Il report lo segnala con `vram_spilled_to_system_ram`.
  - Per ottenere l'OOM classico: Pannello di controllo NVIDIA → Gestisci impostazioni 3D → CUDA Sysmem Fallback Policy → *Prefer No Sysmem Fallback*.
- Con 8 GB di RAM chiudi le altre applicazioni prima dei run reali, in particolare per FastMesh (1.1 B parametri, 4.4 GB in fp32).
  - I pesi vengono caricati in streaming, così il picco non raddoppia.
  - TreeMeshGPT viene caricato in mmap.
  - Il working set può comunque andare in paging.
- I sorgenti upstream non vengono modificati: tutti gli adattamenti sono patch a runtime in `models/mesh_wrappers/`.
