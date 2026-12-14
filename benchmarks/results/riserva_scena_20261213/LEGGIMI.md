# La riserva sul visore, provata in Unity su questo PC (13 dicembre)

La scena dell'app con i 12 oggetti tutti in vista, nell'editor di Unity contro il server vero (`--batch 8`, GT 1030), che viene
tolto di mezzo mentre genera; il decoder del visore gira sulla CPU del PC, che va quasi come quella del Quest 2 (97 ms a
passaggio contro 107-111). Editor e server dividono lo stesso PC. Il disegno della scena non è compreso.

| Cartella | Che cosa succede all'Edge | Mesh finite dal visore | Fatte dal visore | Mesh giuste |
|---|---|---|---|---|
| `edge_ucciso_dopo_5s` (versione finale) | processo ucciso 5 s dopo la prima richiesta | 8 | 2 | 12 su 12 |
| `edge_muto_dopo_5s` | processo sospeso: la connessione resta aperta e tace | 8 | 3 | 12 su 12 |
| `edge_riacceso` | ucciso dopo 5 s, riacceso 5 s più tardi | 7 | 0 (le ultime le rifà l'Edge) | 12 su 12 |
| `edge_ucciso_dopo_2s` | ucciso mentre il visore sta ancora caricando il modello | 8 | 4 | 12 su 12 |

«Giusta» = gli stessi triangoli del `.glb` che l'Edge aveva mandato nella sessione `quest/20261213_153943_wifi`.

`reserve_events.csv`: token fatti dall'Edge e dal visore, da quanto l'Edge taceva (`silent_ms`), attesa del turno
(`turn_ms`), dal turno ai primi token nuovi (`restart_ms`), da lì alla mesh (`rest_ms`), un passaggio (`step_ms_p50`), tempo
del thread principale in tutto e nel tratto più lungo senza lasciarlo (`held_ms`, `longest_hold_ms`).

Le altre tre sono state misurate prima di spezzare anche la scrittura della cache: tratti fino a 24-98 ms, nella versione finale
al più 15. Prima di spezzarne la crescita erano 169.
Rifarla: `StreamingSelfTest.RunSceneFromCommandLine` (README 9.3b, 9.3c).
