# Analisi dei passaggi del decoder (11 dicembre 2026)

Esperimenti dietro a `docs/analisi_svolta.md` (cosa dimostra ogni file: sezione 10 di quel documento). Script "usa e
getta", fuori dal codice del progetto: un decoder di MeshInPainting `spec_long` con cache delle chiavi fissa, eager o
CUDA graph, anche a gruppi (`fastdec.py`), che dà gli stessi token di `MeshInPaintingReference` (e quindi del visore).
Usano il pacchetto `checkpoints/ondevice/meshinpainting/` con le condizioni della scena (`cond_demo_room.safetensors`).

Dalla radice del progetto, con la `.venv`:

```powershell
$env:PYTHONPATH = "models;."
.venv\Scripts\python.exe benchmarks\results\analisi_passaggi_20261211\exp2_timing.py      # GPU: un passaggio
.venv\Scripts\python.exe benchmarks\results\analisi_passaggi_20261211\exp3_progressive.py # 12 oggetti + mesh parziali
.venv\Scripts\python.exe benchmarks\results\analisi_passaggi_20261211\exp6_sim.py         # scena simulata
py -3 benchmarks\results\analisi_passaggi_20261211\exp7_sheet.py                         # figura (matplotlib)
```

Misurato su questo PC: GeForce GT 1030 (2 GB) e i5-9400; niente sul visore.
