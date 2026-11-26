# MeshPad, più oggetti insieme sull'Edge (NVIDIA GeForce GT 1030, fp16)

I sei oggetti della scena (schizzi già codificati: si misura solo il decoder), seme 0 per tutti, a gruppi di 1, 6: ogni gruppo avanza in un solo passaggio del decoder per passo, i gruppi uno dopo l'altro. «Pronto» = secondi dall'inizio a quando l'oggetto ha l'ultimo token (quello che l'utente aspetta, con tutti gli oggetti in vista insieme).

| Per gruppo | Tempo totale [s] | Passaggi | Passaggio [ms] (mediana) | A gruppo pieno [ms] | Picco memoria [MB] | Token uguali al primo run |
|---|---|---|---|---|---|---|
| 1 | 102.0 | 1628 | 61 | 61 | 857 | 6/6 |
| 6 | 39.8 | 454 | 89 | 63 | 1081 | 5/6 |

| Oggetto | Token | Pronto, gruppi di 1 [s] | Pronto, gruppi di 6 [s] | F-score |
|---|---|---|---|---|
| box_01 | 202 | 4.3 | 6.0 | 0.74 |
| lamp_01 | 241 | 9.7 | 7.5 | 0.61 |
| table_01 | 516 | 20.8 | 16.1 | 0.71 |
| bench_01 | 899 | 41.5 | 30.6 | 0.69 |
| chair_01 | 1223 | 70.7 | 39.8 | 0.54 |
| bookcase_01 | 1295 | 102.0 | 34.1 | 0.65 |
