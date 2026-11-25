# MeshPad, più oggetti insieme sull'Edge (NVIDIA GeForce GT 1030, fp16)

I sei oggetti della scena (schizzi già codificati: si misura solo il decoder), seme 0 per tutti, a gruppi di 1, 2, 3, 6: ogni gruppo avanza in un solo passaggio del decoder per passo, i gruppi uno dopo l'altro. «Pronto» = secondi dall'inizio a quando l'oggetto ha l'ultimo token (quello che l'utente aspetta, con tutti gli oggetti in vista insieme).

| Per gruppo | Tempo totale [s] | Passaggi | Passaggio [ms] (mediana) | A gruppo pieno [ms] | Picco memoria [MB] | Token uguali al primo run |
|---|---|---|---|---|---|---|
| 1 | 101.9 | 1628 | 61 | 61 | 978 | 6/6 |
| 2 | 67.6 | 914 | 69 | 71 | 1268 | 6/6 |
| 3 | 55.3 | 671 | 80 | 81 | 1342 | 6/6 |
| 6 | 44.2 | 486 | 92 | 64 | 1342 | 6/6 |

| Oggetto | Token | Pronto, gruppi di 1 [s] | Pronto, gruppi di 2 [s] | Pronto, gruppi di 3 [s] | Pronto, gruppi di 6 [s] | F-score |
|---|---|---|---|---|---|---|
| box_01 | 202 | 4.3 | 5.1 | 5.7 | 5.8 | 0.74 |
| lamp_01 | 241 | 9.6 | 6.1 | 6.9 | 7.3 | 0.61 |
| table_01 | 516 | 20.6 | 19.0 | 12.6 | 15.9 | 0.71 |
| bench_01 | 899 | 41.2 | 28.8 | 41.9 | 30.7 | 0.69 |
| chair_01 | 1223 | 70.2 | 65.2 | 52.9 | 41.8 | 0.54 |
| bookcase_01 | 1295 | 101.9 | 67.6 | 55.3 | 44.2 | 0.65 |
