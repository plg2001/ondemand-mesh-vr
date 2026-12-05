# Tabella per la tesi: Edge contro visore

Generata da `python -m benchmarks.thesis_table` dalle sessioni in `benchmarks/results/quest/` (non modificarla a mano). Visore: Quest 2. Edge: il server su questo PC (GeForce GT 1030, PyTorch), raggiunto via Wi-Fi. Sul visore: Unity Sentis, senza server. Oggetti: i sei della scena `demo_room`.

- **Tempo** = dall'invio della richiesta alla mesh, visto dall'app: per l'Edge comprende rete e codifica dello schizzo, sul visore solo la generazione (gli schizzi sono codificati all'avvio, vedi «pronto»).
- **F** = F-score all'1% della diagonale contro la mesh originale (calcolato dal server o, per il visore, su questo PC dalla mesh che il visore ha salvato).
- MeshPad campiona (un seme: mesh diverse tra Edge e visore), MeshInPainting e MeshAnything V2 sono greedy (stesse mesh, tranne la libreria di MeshInPainting: il server in fp16 gira un quasi-pareggio).

## Riassunto

| Modello | Dove | Oggetti | Tempo per oggetto [s] | Passo [ms] | Token/s | F medio | fps mentre genera | Pronto dopo [s] | Memoria app [MB] | Sessione |
|---|---|---|---|---|---|---|---|---|---|---|
| MeshPad | Edge | 6 | 5,2-29,0 | – | – | 0,56 | 72 | – | – | `20261126_111010_wifi` |
| MeshPad | Quest CPU fp32 | 6 | 20,6-106,0 | 222-228 | 12,1 | 0,59 | 13 | 65,6 | 2378 | `20261204_165340_device` |
| MeshPad | Quest GPU fp32 | 6 | 79,9-505,7 | 1129-1203 | 2,5 | 0,59 | 7 | 58,7 | 798 | `20261204_173014_device` |
| MeshPad | Quest GPU fp16 | 1 | 92,9 | 1281 | 2,3 | 0,74 | 7 | 22,5 | 717 | `20261125_111956_device` |
| MeshInPainting | Edge | 6 | 3,2-29,3 | – | – | 0,27 | 72 | – | – | `20261203_162048_wifi` |
| MeshInPainting | Quest CPU fp32 | 6 | 3,3-36,7 | 107-111 | 25,2 | 0,27 | 19 | 62,8 | 1422 | `20261204_152416_device` |
| MeshInPainting | Quest GPU fp32 | 6 | 11,6-206,2 | 682-704 | 4,4 | 0,27 | 14 | 61,7 | 722 | `20261204_170827_device` |
| MeshAnything V2 | Edge | 1 | 66,4 | – | – | – | 72 | – | – | `20261111_160430_wifi` |
| MeshAnything V2 | Quest CPU fp32 | 1 | 261,6 | 180 | 5,6 | 0,70 | 6 | 14,4 | 2360 | `20261130_113012_device` |
| FastMesh | Quest CPU fp32 | 6 | 96,8-342,4 | 180-194 | 5,4 | 0,61 | 6 | 75,6 | 3262 | `20261204_161423_device` |

Passo: la mediana di ogni oggetto sul visore, min-max tra gli oggetti. Il log del server non ha il passo da solo; misurato sulla stessa GT 1030 fuori sessione: MeshPad 62 ms e 36-38 token/s, MeshInPainting 65-73 ms e 28-42 token/s (`stato_progetto.md` §0.4 e §0.8). fps: l'obiettivo è 72; per l'Edge sono gli fps a regime (il visore non calcola nulla).

## Per oggetto: tempo [s] e F-score

| Oggetto | MeshPad, Edge | MeshPad, Quest CPU fp32 | MeshPad, Quest GPU fp32 | MeshPad, Quest GPU fp16 | MeshInPainting, Edge | MeshInPainting, Quest CPU fp32 | MeshInPainting, Quest GPU fp32 | MeshAnything V2, Edge | MeshAnything V2, Quest CPU fp32 | FastMesh, Quest CPU fp32 |
|---|---|---|---|---|---|---|---|---|---|---|
| scatola | 5,2 s, F 0,66 | 20,6 s, F 0,74 | 79,9 s, F 0,74 | 92,9 s, F 0,74 | 3,2 s, F 0,35 | 3,3 s, F 0,35 | 11,6 s, F 0,35 | 66,4 s | 261,6 s, F 0,70 | 96,8 s, F 0,52 |
| lampada | 8,5 s, F 0,46 | 24,0 s, F 0,61 | 94,8 s, F 0,61 | – | 7,7 s, F 0,39 | 10,4 s, F 0,39 | 52,2 s, F 0,39 | – | – | 271,1 s, F 0,65 |
| tavolo | 18,8 s, F 0,49 | 45,3 s, F 0,71 | 204,1 s, F 0,71 | – | 10,8 s, F 0,39 | 15,5 s, F 0,39 | 81,5 s, F 0,39 | – | – | 342,4 s, F 0,58 |
| panca | 18,8 s, F 0,64 | 79,8 s, F 0,69 | 367,4 s, F 0,69 | – | 17,0 s, F 0,12 | 25,4 s, F 0,12 | 138,9 s, F 0,12 | – | – | 243,8 s, F 0,59 |
| libreria | 29,0 s, F 0,41 | 88,4 s, F 0,27 | 411,7 s, F 0,27 | – | 29,3 s, F 0,07 | 36,5 s, F 0,06 | 201,5 s, F 0,06 | – | – | 107,5 s, F 0,66 |
| sedia | 25,2 s, F 0,67 | 106,0 s, F 0,53 | 505,7 s, F 0,53 | – | 25,6 s, F 0,32 | 36,7 s, F 0,32 | 206,2 s, F 0,32 | – | – | 228,8 s, F 0,68 |

Celle vuote: oggetto non chiesto in quella sessione (MeshAnything V2 e la prova GPU fp16 di MeshPad solo sulla scatola). FastMesh: solo sulla CPU del visore (per l'Edge vedi sotto).

## FastMesh sull'Edge di questo PC: non rappresentativo

Prova singola del 5 dicembre, fuori sessione (server sulla GT 1030, PyTorch fp16, scatola): **331 s**, 972 passi, **0,34 s a passo**, 3588 triangoli. Sul visore, CPU fp32, la scatola richiede 97 s, **0,18 s a passo**: per passo il visore è quasi due volte più veloce di questo Edge. Il motivo probabile (non misurato) è la memoria: FastMesh in fp16 supera i 2 GB della GT 1030 e Windows sposta il resto nella RAM del PC; la stessa GT 1030 con Sentis, i pesi organizzati diversamente, fa 0,16 s a passo. Per FastMesh (e MeshAnything V2, stesso decoder) questo PC non è un Edge rappresentativo: il confronto va fatto su una GPU con più memoria (il PC del laboratorio). La sessione con il visore non è stata fatta, per scelta.

## MeshAnything V2: solo la scatola

Sulla GT 1030 le forme diverse dalla scatola non finivano in tempi utili: a novembre (fase delle nuvole di punti) la sfera e la bacchetta superavano i 5 minuti (il server rinunciava dopo 300 s, 2971 token per la bacchetta) e anche la scatola della Fase 1, con le normali stimate, superava i 240 s. Dal 18 novembre la scena è passata ai mobili di Kenney e agli schizzi, e MeshAnything V2 non è stato provato su questi oggetti. Sul visore la sola scatola richiede 262 s (CPU fp32). Risultato: con questo hardware MeshAnything V2 non è adatto all'on-demand, né sull'Edge debole né sul visore; serve una GPU più grande (il PC del laboratorio).
