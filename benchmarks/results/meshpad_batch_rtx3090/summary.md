# MeshPad, più oggetti insieme sull'Edge (NVIDIA GeForce RTX 3090, fp16)

I sei oggetti della scena (schizzi già codificati: si misura solo il decoder), seme 0 per tutti, a gruppi di 1, 12: ogni gruppo avanza in un solo passaggio del decoder per passo, i gruppi uno dopo l'altro. «Pronto» = secondi dall'inizio a quando l'oggetto ha l'ultimo token (quello che l'utente aspetta, con tutti gli oggetti in vista insieme).

| Per gruppo | Tempo totale [s] | Passaggi | Passaggio [ms] (mediana) | A gruppo pieno [ms] | Picco memoria [MB] | Token uguali al primo run |
|---|---|---|---|---|---|---|
| 1 | 12.9 | 2793 | 4 | 4 | 857 | 12/12 |
| 12 | 3.6 | 613 | 6 | 5 | 1395 | 9/12 |

| Oggetto | Token | Pronto, gruppi di 1 [s] | Pronto, gruppi di 12 [s] | F-score |
|---|---|---|---|---|
| bench_01 | 899 | 1.6 | 1.9 | 0.69 |
| bookcase_01 | 995 | 3.3 | 2.1 | 0.27 |
| box_01 | 202 | 3.6 | 0.4 | 0.74 |
| chair_01 | 1254 | 5.9 | 2.6 | 0.54 |
| cylinder_01 | 216 | 6.2 | 0.5 | 0.04 |
| lamp_01 | 241 | 6.6 | 0.5 | 0.61 |
| laptop_01 | 435 | 7.3 | 0.9 | 0.60 |
| microwave_01 | 229 | 7.7 | 0.5 | 0.39 |
| monitor_01 | 880 | 9.2 | 1.1 | 0.33 |
| roundtable_01 | 1335 | 11.7 | 3.6 | 0.06 |
| table_01 | 516 | 12.5 | 1.0 | 0.71 |
| trashcan_01 | 293 | 12.9 | 0.6 | 0.23 |
