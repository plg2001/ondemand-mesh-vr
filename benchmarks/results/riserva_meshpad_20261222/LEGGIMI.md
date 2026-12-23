# Riserva ed encoding sull'Edge con MeshPad, provati in Unity su questo PC (22 dicembre)

La scena dell'app nell'editor di Unity (solo alcuni oggetti: scatola, sedia, lampada, panca, tavolo) contro il server vero di MeshPad
(`--batch 3`, GT 1030, fp16); il decoder del visore gira in fp32 sulla CPU dello stesso PC. Il visore non c'era. Il disegno della scena non è
compreso nei fotogrammi.

| Cartella | Che cosa succede all'Edge | Mesh finite dal visore | Fatte dal visore | Uguali a quelle del server |
|---|---|---|---|---|
| `encoding_sull_edge` | codifica i disegni e basta | – | 3 | 2 su 3 (non la sedia) |
| `edge_spento_dopo_3s` | processo ucciso 3 s dopo la prima richiesta | 3 | 0 | 2 su 3 (non la sedia) |
| `edge_riacceso_dopo_un_minuto` | ucciso dopo 3 s e riacceso subito: torna pronto tardi, il visore ha già fatto tutto | 3 | 2 | 4 su 5 (non la sedia) |
| `edge_muto_per_8s` | processo sospeso per 8 s, poi riprende | 1 | 0 (le altre 2 le finisce l'Edge) | 3 su 3 |

«Uguale» = gli stessi triangoli del `.glb` che lo stesso server manda quando nessuno lo disturba.

**La sedia**: 217 triangoli sul visore, 219 dal server, 208 in comune. Il calcolo del visore è giusto: in fp32 Python dà la stessa identica
sedia. I due si separano al token 931, dove lo speculatore ha due scelte quasi pari (95: 8,178; 83: 8,164) e il server, in fp16,
prende l'altra. Da lì in poi è un altro campione dello stesso modello.

| | Encoding sull'Edge | Riserva |
|---|---|---|
| Un passaggio (mediana) | 166-167 ms | 153-181 ms |
| Dal turno dell'oggetto ai primi token nuovi | 1,8-2,1 s | 2,4-3,1 s dopo 93-101 token dell'Edge |
| Fotogrammi al secondo | 71 | 71 |
| Thread principale occupato, tratto più lungo | 30 ms | 64 ms (22-33 nelle altre due prove) |
| Pesi in memoria | 1350 MB | 1350 MB |

`reserve_events.csv`: token fatti dall'Edge e dal visore, da quanto l'Edge taceva (`silent_ms`), attesa del turno
(`turn_ms`), dal turno ai primi token nuovi (`restart_ms`), da lì alla mesh (`rest_ms`), un passaggio (`step_ms_p50`), tempo
del thread principale in tutto e nel tratto più lungo senza lasciarlo (`held_ms`, `longest_hold_ms`).

**Attraverso il ponte del «PC remoto»** (23 dicembre, `ponte_*`; scatola, lampada, tavolo): `edge.remote` vero, un finto `ssh` e all'altro
capo lo stesso server di MeshPad. Le codifiche arrivano identiche, byte per byte, a quelle chieste direttamente. Con l'encoding
sull'Edge (telecamera voltata dall'altra parte, «anche senza guardarli») e con il ponte ucciso 3 s dopo la prima richiesta (38-43
token già ricevuti) le tre mesh sono quelle del server, triangolo per triangolo; il server all'altro capo si è fermato da solo.
I tempi per passaggio e i fotogrammi di queste due prove non valgono come misure: sul PC girava anche altro.

Rifarla: `StreamingSelfTest.RunSceneFromCommandLine -streamModel meshpad` (README 9.3c, 9.3d).
