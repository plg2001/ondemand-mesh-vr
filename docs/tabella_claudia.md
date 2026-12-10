# Tabelle per Claudia: prestazioni sull'Edge e sul visore

Generate da `python -m benchmarks.claudia_tables` (non modificarle a mano). Oggetti: i sei della scena `demo_room` (scatola, lampada, tavolo, panca, libreria, sedia).

## 1. Edge (server su questo PC)

| Modello | Encoding [s] | Prefill [s] | Decoding [s] | Passo [ms] | Token/s | Server [s] | Rete [ms] | Carica mesh [ms] | Totale [s] | F medio |
|---|---|---|---|---|---|---|---|---|---|---|
| MeshPad | 2,2–3,1 | 0,22–0,40 | 2,8–25,3 | 62 | 42,5 | 6,3–31,3 | 48 | 28 | 6,4–31,4 | 0,56 |
| MeshInPainting | 2,1–3,6 | 0,15–0,31 | 1,0–31,9 | 72 | 38,9 | 3,9–37,6 | 109 | 28 | 4,0–37,7 | 0,27 |

- Edge = il server su questo PC (GeForce GT 1030, 2 GB, PyTorch), i sei schizzi mandati uno alla volta il 10 dicembre; MeshPad con il seme 0 (le stesse mesh della sessione del 26 novembre), MeshInPainting greedy.
- Encoding = l'encoder RADIO su uno schizzo. Su questo PC gira sulla CPU (la GT 1030 ha meno dei 6 GB che servono): su una GPU vera sarebbe molto più veloce.
- Prefill = il primo passaggio del decoder sullo schizzo codificato; decoding = tutti gli altri (per MeshInPainting comprende lo speculatore). Passo = decoding / passi; token/s = token / decoding.
- Rete e carica mesh = misurati dall'app nelle sessioni Wi-Fi con il visore (MeshPad 26 novembre, MeshInPainting 3 dicembre), mediana sui sei oggetti. Totale = server + quello che l'app aggiunge (rete, caricamento, attese), mediana.
- FastMesh e MeshAnything V2 non sono in tabella: sulla GT 1030 non sono rappresentativi (FastMesh non sta nei 2 GB; MeshAnything V2 supera i 5 minuti quasi su ogni forma). Vanno misurati su una GPU più grande.

## 2. Visore (Quest 2, senza server)

| Modello | Calcolo | Encoding [s] | Prefill [s] | Decoding [s] | Specul. | Passo [ms] | Token/s | Totale [s] | fps gen. / riposo | CPU / GPU | Temp. [°C] | App [GB] | Libera [MB] | F medio |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshPad | CPU fp32 | 8,8 | 4,3–4,5 | 16,1–101,6 | 13 % | 225 | 12,1 | 20,6–106,0 | 13 / 72 | 89 / 17 % | 38 → 38 | 2,4 | 983 | 0,59 |
| MeshPad | GPU fp32 | 7,5 | 3,5–3,6 | 76,3–502,1 | 12 % | 1170 | 2,5 | 79,9–505,7 | 7 / 72 | 7 / 92 % | 33 → 34 | 0,8 | 468 | 0,59 |
| MeshInPainting | CPU fp32 | 8,7 | 1,8 | 1,5–34,9 | 13 % | 110 | 25,2 | 3,3–36,7 | 19 / 72 | 79 / 21 % | 18 → 23 | 1,4 | 1604 | 0,27 |
| MeshInPainting | GPU fp32 | 7,5 | 1,9 | 9,6–204,3 | 21 % | 684 | 4,4 | 11,6–206,2 | 14 / 72 | 9 / 81 % | 33 → 33 | 0,7 | 1303 | 0,27 |
| FastMesh | CPU fp32 | 9,5 | 5,4–6,2 | 76,3–291,4 | – | 182 | 5,4 | 96,8–342,4 | 6 / 72 | 92 / 14 % | 22 → 22 | 3,5 | 44 | 0,61 |
| MeshAnything V2 | CPU fp32 | 4,0 | 5,4 | 256,2 | – | 180 | 5,6 | 261,6 | 6 / 72 | 93 / 14 % | 22 → 28 | 2,3 | 1089 | 0,70 |

- Visore = Quest 2, l'app genera da sola con Unity Sentis (fp32), sessioni del 4 dicembre (MeshAnything V2: 30 novembre, solo la scatola). Sei oggetti per sessione.
- Encoding = all'avvio, per ogni schizzo (MeshPad, MeshInPainting) o nuvola (FastMesh, MeshAnything V2: stima delle normali compresa), mediana; poi l'encoder viene liberato.
- Specul. = la parte del decoding spesa nello speculatore (MeshPad, MeshInPainting); App = memoria massima dell'app (RSS); Libera = memoria libera del visore più bassa mentre genera.
- fps = mediana mentre genera e a riposo, cioè dopo l'ultima mesh (obiettivo 72); CPU / GPU = uso mediano mentre genera; temperatura = all'inizio della sessione e massima (VrApi); memoria app = la massima (RSS); libera min = la memoria libera del visore più bassa mentre genera.
- F = F-score all'1% della diagonale contro la mesh originale, calcolato dalle mesh salvate dal visore.

## 3. Riassunto: tempo per oggetto

| Modello | Edge [s] | Visore CPU [s] | Visore GPU [s] | fps visore CPU / GPU | F medio |
|---|---|---|---|---|---|
| MeshPad | 6,4–31,4 | 20,6–106,0 | 79,9–505,7 | 13 / 7 | 0,58 |
| MeshInPainting | 4,0–37,7 | 3,3–36,7 | 11,6–206,2 | 19 / 14 | 0,27 |
| FastMesh | – | 96,8–342,4 | – | 6 / – | 0,61 |
| MeshAnything V2 | – | 261,6 | – | 6 / – | 0,70 |

- Tempo per oggetto, min–max sui sei oggetti: Edge = server + rete e app (tabella 1), visore = generazione (tabella 2; gli schizzi sono codificati all'avvio).
- F medio sui posti in cui il modello è stato misurato: le mesh sono le stesse (MeshInPainting greedy, MeshPad con lo stesso seme cambia solo dove fp16 e fp32 campionano in modo diverso).

## Per oggetto: MeshPad e MeshInPainting

| Oggetto | MeshPad Edge | MeshPad CPU | MeshPad GPU | MeshInPainting Edge | MeshInPainting CPU | MeshInPainting GPU |
|---|---|---|---|---|---|---|
| scatola | 2,7 + 2,8 | 8,7 + 16,1 | 7,6 + 76,3 | 2,4 + 1,0 | 8,8 + 1,5 | 8,2 + 9,6 |
| lampada | 3,0 + 5,9 | 10,5 + 19,7 | 7,6 + 91,2 | 3,6 + 5,6 | 10,2 + 8,6 | 7,5 + 50,2 |
| tavolo | 2,2 + 15,4 | 8,7 + 41,0 | 7,5 + 200,5 | 2,1 + 9,1 | 8,6 + 13,8 | 7,5 + 79,6 |
| panca | 2,7 + 15,5 | 10,5 + 75,3 | 7,5 + 363,9 | 2,7 + 17,1 | 10,3 + 23,7 | 7,5 + 137,0 |
| libreria | 3,1 + 25,3 | 8,8 + 84,0 | 7,5 + 408,2 | 3,1 + 31,9 | 8,5 + 34,7 | 7,5 + 199,6 |
| sedia | 2,6 + 22,7 | 8,7 + 101,6 | 7,5 + 502,1 | 2,2 + 21,4 | 8,5 + 34,9 | 7,9 + 204,3 |

- Secondi, encoding + decoding. Edge = sulla GT 1030, a ogni richiesta; visore CPU / GPU = Quest 2: l'encoding dello schizzo si fa all'avvio dell'app per tutti gli oggetti, il decoding quando l'oggetto è chiesto.
