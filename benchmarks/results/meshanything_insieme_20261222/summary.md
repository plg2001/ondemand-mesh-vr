# MeshAnything V2, i 12 oggetti di demo_room chiesti insieme

GT 1030, fp16, 4 campioni per oggetto, richieste mandate come l'app (al più 8 aperte), `python -m benchmarks.passes_scene --stream`. «Uno alla volta»: `meshanything_corretto_20261220` (stesso ingresso, stessi campioni); l'attesa è la somma dei tempi degli oggetti prima, nello stesso ordine.

| | Uno alla volta | Insieme, limite 300 s | Insieme, limite 120 s |
|---|---|---|---|
| Stanza pronta | 1067 s | 352 s | 168 s |
| Attesa della mesh (mediana) | 502 s | 225 s | 119 s |
| Primo pezzo (mediana; il più lento) | – | 3,4 s; 86 s | 3,4 s; 76 s |
| F-score medio | 0,66 | 0,69 | 0,66 |
| Oggetti arrivati al limite (la mesh è quella che copriva di più) | 6 (a 120 s) | 4 | 7 |

| Oggetto | Uno alla volta: solo per lui | F | Insieme 300 s: pronto a | F | Insieme 120 s: pronto a | F |
|---|---|---|---|---|---|---|
| box_01 | 24,9 s | 0,59 | 44,2 s | 0,59 | 41,1 s | 0,59 |
| lamp_01 | 28,0 s | 0,90 | 52,5 s | 0,90 | 48,0 s | 0,90 |
| monitor_01 | 32,1 s | 0,92 | 53,7 s | 0,92 | 49,0 s | 0,92 |
| table_01 | 62,9 s | 0,67 | 84,3 s | 0,67 | 75,2 s | 0,67 |
| laptop_01 | 20,4 s | 0,58 | 118,8 s | 0,53 | 107,4 s | 0,53 |
| bookcase_01 | 172,5 s | 0,74 | 222,9 s | 0,74 | 119,0 s (limite) | 0,73 |
| roundtable_01 | 120,8 s (limite) | 0,53 | 227,6 s | 0,55 | 120,0 s (limite) | 0,53 |
| microwave_01 | 120,6 s (limite) | 0,38 | 282,4 s | 0,43 | 122,0 s (limite) | 0,47 |
| chair_01 | 121,8 s (limite) | 0,60 | 299,6 s (limite) | 0,70 | 122,1 s (limite) | 0,52 |
| cylinder_01 | 120,8 s (limite) | 0,74 | 341,6 s (limite) | 0,89 | 160,3 s (limite) | 0,82 |
| bench_01 | 121,8 s (limite) | 0,59 | 350,4 s (limite) | 0,61 | 167,6 s (limite) | 0,59 |
| trashcan_01 | 120,6 s (limite) | 0,67 | 351,8 s (limite) | 0,76 | 168,1 s (limite) | 0,59 |
