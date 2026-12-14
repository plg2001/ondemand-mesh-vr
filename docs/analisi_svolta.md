# Dove si perde il tempo, e quale svolta dare alla tesi (11 dicembre 2026)

Analisi chiesta l'11 dicembre: trovare il collo di bottiglia della pipeline schizzo → mesh tra visore ed Edge,
valutare con i numeri l'idea del prof (**encoder sull'Edge, decoder sul visore**) e proporre una direzione che dia alla
tesi un risultato centrale. Si basa su tutte le misure fatte finora (`stato_progetto.md` §0.2-0.13, `tabella_tesi.md`,
`tabella_claudia.md`) più nove esperimenti nuovi fatti oggi su questo PC (GT 1030) con MeshInPainting `spec_long`, il
modello predefinito. Dati e script: `benchmarks/results/analisi_passaggi_20261211/` (sezione 10).

**Niente è cambiato nel progetto**: server, app, EdgeControl e APK sono quelli di prima. Gli esperimenti usano una
copia "usa e getta" del decoder (stessi pesi del pacchetto per il visore, stesso algoritmo) e danno **gli stessi token**
del riferimento Python e del visore.

## In breve

1. **Il tempo è tutto nel decoder.** Sull'Edge la decodifica è il 57-85% del tempo del server (la scatola a parte), la
   rete meno dell'1%. Sul visore in più c'è l'encoder all'avvio (pronto dopo 63 s) e gli fps scendono a 19 mentre genera.
2. **Il passaggio del decoder ha un costo quasi fisso**, che non dipende da quanto lavoro porta. Sulla GT 1030, 8
   oggetti nello stesso passaggio costano 1,9 volte uno solo (per oggetto 4,2 volte meno); sulla CPU del PC 1,4 volte
   (per oggetto 5,6 volte meno). Ogni piattaforma misurata lavora tra il 3% e il 50% di quanto le permetterebbe la sua
   memoria. Lo speculatore (2,7 token a passaggio) funziona per lo stesso motivo.
3. **La rete non conta.** Su vanno 0,5-1,6 KB di schizzo, giù 43-885 byte di token (1 byte a token). La domanda tipica
   dello *split computing* ("dove tagliare la rete per spedire meno byte") qui non si pone: conta **dove** si fanno i
   passaggi e **quanti oggetti** ci stanno dentro.
4. **Lo split del prof è giusto a metà.** L'encoder sull'Edge sì, sempre: sul visore costa 8,5-10 s a schizzo, 1,2 GB e
   i 63 s di avvio; da spedire ci sono 299 KB (fp16), o 150 KB in int8 con gli stessi token su 11 oggetti su 12. Il
   decoder sul visore invece è 3,7 volte più lento a passaggio dell'Edge con il CUDA graph (110 contro 30 ms), già su
   una GT 1030, e porta il visore a 19 fps: conviene solo quando l'Edge manca o è pieno. Ma lo stato del decoder è solo
   la lista dei token già generati (meno di 1 KB): **si può spostare a metà generazione**, ed è qui che lo split
   diventa interessante.
5. **La mesh si può mostrare mentre nasce.** I token escono in ordine spaziale: il primo triangolo è pronto 0,29-0,31 s
   dopo l'inizio, e a metà dei token sedia, tavolo, lampada e monitor sono già riconoscibili (figura in sezione 5).
6. **Insieme**: stessa GT 1030, stesso modello, stessi token. La scena da 12 oggetti è pronta in **25 s invece di 212 s**;
   girandosi, ogni oggetto **comincia a comparire 0,3 s dopo essere entrato in vista** (oggi 90 s di mediana) e finisce
   in 10 s di mediana, sempre a 72 fps. Sono simulazioni con i costi misurati (il modello riproduce la sessione del 3
   dicembre: 212 s simulati, 202 misurati), non ancora una misura col visore.

**Proposta** (sezione 6): fare del **passaggio del decoder l'unità di costo e di scheduling** della tesi. Riempirlo
(oggetti in gruppo e CUDA graph sull'Edge), mostrarne il risultato appena c'è (token in streaming, mesh che cresce nel
visore) e decidere passaggio per passaggio dove farlo (Edge di norma, visore come riserva): lo split del prof diventa il
meccanismo con cui il lavoro si sposta.

## 1. Da dove viene il tempo oggi

**Edge** (server su questo PC, GT 1030, MeshInPainting `spec_long`, una richiesta alla volta, 10 dicembre,
`edge_stadi_20261210`):

| Oggetto | Server | Encoder (CPU) | Prefill | Decodifica | Passaggi | ms a passaggio | Altro |
|---|---|---|---|---|---|---|---|
| scatola | 3,9 s | 2,4 s (62%) | 0,16 s | 1,0 s (27%) | 14 | 75 | 0,3 s |
| lampada | 9,9 s | 3,6 s (36%) | 0,15 s | 5,6 s (57%) | 82 | 69 | 0,5 s |
| tavolo | 12,2 s | 2,1 s (17%) | 0,15 s | 9,1 s (75%) | 129 | 70 | 0,9 s |
| panca | 21,4 s | 2,7 s (13%) | 0,31 s | 17,1 s (80%) | 220 | 78 | 1,3 s |
| sedia | 25,5 s | 2,2 s (9%) | 0,15 s | 21,4 s (84%) | 320 | 67 | 1,7 s |
| libreria | 37,6 s | 3,1 s (8%) | 0,22 s | 31,9 s (85%) | 393 | 81 | 2,4 s |

Rete (Wi-Fi, mediana delle sessioni) 51-109 ms; caricamento della mesh nel visore 28 ms. "Altro" = il ciclo di
generazione di Claudia fuori dagli stadi misurati, la pulizia della mesh, l'accuratezza (~0,1 s), l'esportazione.
MeshPad ha la stessa forma (decodifica 45-82%).

**Visore** (Quest 2, CPU, fp32, 4 dicembre, `quest/20261204_152416_device`): encoder all'avvio 8,5-10,3 s a schizzo,
quindi **pronto dopo 62,8 s**; prefill 1,8 s a oggetto; decodifica 107-111 ms a passaggio (25 token/s). Mentre genera
**19 fps**, con 11.778 frame scartati in 3,4 minuti, anche se l'app impiega solo 6 ms a frame: il calcolo occupa la CPU
e i frame non partono in tempo. Sulla GPU: 682-704 ms a passaggio, 14 fps.

## 2. La scoperta: un passaggio costa quasi uguale, qualunque cosa porti

Un passaggio del decoder legge **tutti** i pesi (MeshInPainting: 0,34 GB in fp16, 0,69 GB in fp32, speculatore
compreso) e lancia circa mille operazioni piccole (30 strati × norme, proiezioni, rotazioni, attenzione, MLP). Che il
costo stia lì e non nei calcoli si vedeva già:

- MeshInPainting (151 M parametri, 30 strati) e MeshPad (350 M, 24 strati) costano lo stesso a passaggio sul server:
  67-81 contro 58-70 ms (10 dicembre). Con meno della metà dei pesi MeshInPainting non è più veloce: non conta quanto si
  calcola, conta quante operazioni si lanciano.
- Il gruppo di MeshPad sull'Edge (25 novembre): 6 oggetti per passaggio 64 ms contro 61 con uno solo.

**Misure nuove** (`exp2`, GT 1030, decoder di MeshInPainting con i valori del pacchetto per il visore, cache delle
chiavi di dimensione fissa; un passaggio = 3 token nuovi per oggetto, cache piena per 600 posizioni):

| Passaggio | Tempo | Per oggetto |
|---|---|---|
| operazioni lanciate una per una (come il server oggi), fp32 | 56-59 ms | |
| registrato come **CUDA graph** (tutte le operazioni lanciate in un colpo) | 30-36 ms | |
| CUDA graph con i pesi in fp16 | 42 ms | più lento: la GT 1030 (Pascal) calcola male in fp16 |
| CUDA graph, 2 oggetti nello stesso passaggio | 34,9 ms | 17,4 ms |
| 4 oggetti | 44,1 ms | 11,0 ms |
| 6 oggetti | 47,6 ms | 7,9 ms |
| 8 oggetti | 56,6 ms | **7,1 ms** |

Con il CUDA graph la generazione completa dà **gli stessi token** del riferimento Python, e quindi del visore, su tutti
i 12 oggetti (`exp1b`, confronto token per token), e i 12 oggetti in fila richiedono 93 s di decodifica invece dei
circa 170 del server. **Anche in gruppo**: 6 righe nello stesso passaggio danno, ognuna, gli stessi token di una riga
sola sui 5 oggetti più lunghi (`exp8`, fp32): il gruppo non cambia le mesh.

La stessa prova sulla **CPU** di questo PC (i5-9400, PyTorch fp32, `exp5`): 1 oggetto 106 ms, 2 → 107, 4 → 141, 8 → 152
ms a passaggio (per oggetto 19 ms: 5,6 volte meno). Anche una CPU paga soprattutto la lettura dei pesi.

**Quanto si è lontani dal limite dell'hardware** (tempo minimo per leggere una volta i pesi del decoder e dello
speculatore alla banda massima della memoria):

| Dove | Passaggio misurato | Minimo per leggere i pesi | Uso del limite |
|---|---|---|---|
| Edge GT 1030, server di oggi (fp16) | 72 ms | 7 ms (0,34 GB a 48 GB/s) | ~10% |
| Edge GT 1030, CUDA graph (fp32) | 30 ms | 14-15 ms (0,69 GB + cache) | ~50% |
| Quest 2, CPU (Sentis, fp32) | 110 ms | 20 ms (0,69 GB a 34 GB/s) | ~18% |
| Quest 2, GPU (Sentis, fp32) | 684 ms | 20 ms | ~3% |

Il "paradosso" CPU/GPU del visore si spiega così: sulla GPU ognuna delle mille operazioni è mandata a parte e la lettura
del risultato aspetta i frame (lo speculatore da solo costa 130 ms a passaggio, in buona parte attesa secondo l'analisi
del 3 dicembre); sulla CPU no.

**Conclusione: il costo si paga a passaggio, non a token né a oggetto.** Le leve sono tre:

- **più token per passaggio**: lo speculatore (già usato: 2,7 token a passaggio per il 15% in più di costo);
- **più oggetti per passaggio**: il gruppo (fino a 4-5 volte meno per oggetto, su GPU e su CPU);
- **passaggi più economici**: il CUDA graph (-40% sulla GT 1030). Su una GPU moderna i calcoli durano molto meno e il
  lancio delle operazioni pesa di più, quindi il guadagno dovrebbe essere maggiore (da misurare sul PC del laboratorio).

## 3. La rete non è il collo di bottiglia

| Cosa viaggia | Dimensione | Tempo su Wi-Fi (indicativo) |
|---|---|---|
| schizzo PNG (dal visore) | 0,5-1,6 KB | < 1 ms |
| uscita dell'encoder, 199 × 768, fp16 | 299 KB | 25-50 ms |
| la stessa in int8 (per riga) | 150 KB | 12-25 ms |
| cache delle chiavi dopo il prefill (202 posizioni, fp16) | 4,6 MB | 0,4-0,8 s |
| token della mesh (vocabolario di 132: 1 byte a token) | 43-885 byte | < 1 ms |
| mesh `.glb` di oggi (normali piatte) | 1,9-16 KB | 1-2 ms |

Il viaggio di andata e ritorno su Wi-Fi (mediana 29-109 ms nelle sessioni) è niente rispetto ai secondi di
decodifica. Nello *split computing* classico (Neurosurgeon e seguiti) il punto di taglio bilancia i byte da spedire con
il calcolo; qui i byte sono trascurabili in ogni punto tranne la cache: **dove tagliare dipende solo da dove costa meno
fare i passaggi**.

**La condizione compressa** (`exp4`, uscita dell'encoder quantizzata per riga, 12 oggetti): int8 dà gli stessi token su
11 oggetti su 12 (il cestino cambia strada al token 64), int6 su 7, int4 su 4. La generazione greedy amplifica ogni
piccola differenza (lo stesso motivo per cui la libreria del server in fp16 differisce da quella del visore in fp32):
per lo split si spedisce fp16 (esatto) o int8 (metà, quasi sempre uguale).

## 4. Lo split del prof, con i numeri

Dove si può tagliare (MeshInPainting; visore = Quest 2 CPU; Edge = questo PC):

| Taglio | Il visore manda / riceve | Lavoro sul visore | Lavoro sull'Edge | fps mentre genera |
|---|---|---|---|---|
| tutto sul visore (oggi «Visore da solo») | niente | encoder 8,5-10 s a schizzo (pronto dopo 63 s, 1,2 GB), prefill 1,8 s, 110 ms a passaggio | niente | 19 |
| **dopo l'encoder (proposta del prof)** | schizzo / condizione 150-299 KB | prefill 1,8 s, 110 ms a passaggio; avvio ~4 s, 0,65 GB | encoder: 2-3,6 s su CPU, 0,8 s su GPU (Sentis sulla GT 1030), ~10 ms su una GPU moderna (stima: 265 GFLOP) | 19 |
| dopo il prefill | schizzo / cache 4,6 MB | 110 ms a passaggio | encoder + prefill (0,15-0,3 s) | 19 |
| tutto sull'Edge, token in streaming | schizzo / ~1 KB | disegnare la mesh che cresce | tutto: 30 ms a passaggio, 7 ms a oggetto in gruppo | 72 |
| tutto sull'Edge, come oggi | schizzo / 2-16 KB | caricare la mesh (28 ms) | tutto: 72 ms a passaggio | 72 |

**La scena intera, simulata** (`exp6`: 12 oggetti, i passaggi esatti di ogni oggetto da `exp3`, costi misurati; due
casi: tutti richiesti insieme, come «anche senza guardarli», oppure uno ogni 2 s girandosi; "primo pezzo" = quando si
comincia a vedere la geometria: la fine della generazione senza streaming, il primo triangolo con lo streaming):

| Come | Tutti insieme: scena pronta | mediana | primo pezzo (mediana) | Girandosi: mediana | massimo | primo pezzo | fps |
|---|---|---|---|---|---|---|---|
| Edge oggi | 212 s | 108 s | 108 s | 90 s | 190 s | 90 s | 72 |
| Edge, CUDA graph, uno alla volta, streaming | 77 s | 39 s | 33 s | 26 s | 55 s | 20 s | 72 |
| **Edge, CUDA graph, gruppo fino a 8, streaming** | **25 s** | **16 s** | **1,9 s** | **9,6 s** | **16 s** | **0,3 s** | **72** |
| visore da solo oggi (CPU) | 358 s | 213 s | 213 s | 190 s | 336 s | 190 s | 19 |
| split del prof (encoder Edge, decoder visore) | 300 s | 154 s | 154 s | 132 s | 278 s | 132 s | 19 |
| split + gruppo sul visore (stima prudente) | 161 s | 93 s | 93 s | 84 s | 142 s | 84 s | ≤ 19? |
| split + gruppo sul visore (stima dai rapporti del PC) | 94 s | 63 s | 63 s | 47 s | 75 s | 47 s | ≤ 19? |

**Giudizio**:

- **encoder sull'Edge: sì, sempre.** Toglie 63 s di avvio e 1,2 GB dal visore, costa 150-300 KB a oggetto (o niente
  durante la sessione: la scena è nota, le condizioni si preparano quando la si carica).
- **decoder sul visore: no come strada normale.** Lo split guadagna solo il 16% sul visore da solo (300 contro 358 s:
  toglie l'avvio, non i passaggi) ed è 12 volte più lento dell'Edge riempito, a 19 fps. È la strada giusta quando l'Edge **manca**
  (rete giù, fuori casa) o è **pieno** (troppi visori): come riserva.
- **cosa rende possibile**: lo stato del decoder è la lista dei token già generati. Un oggetto può cominciare sull'Edge e
  finire sul visore (prefill di condizione e token, ~2-6 s sul Quest, stima), o il contrario (sull'Edge il prefill costa
  0,15-0,3 s), con **la stessa mesh** se entrambi calcolano in fp32 (sulla GT 1030 l'fp32 è persino più veloce). La
  domanda non è più "dove tagliare la rete una volta per tutte" ma "dove fare il prossimo passaggio".

## 5. Mostrare la mesh mentre nasce

I token escono nell'ordine in cui il modello ordina le facce (lungo l'asse di profondità del suo sistema): la mesh
cresce da una parte all'altra, come sotto uno scanner. Sui 12 oggetti (`exp3`), con il decoder veloce sulla GT 1030:

- **il primo triangolo è pronto 0,29-0,31 s dopo l'inizio** (prefill 0,22-0,24 s + 2 passaggi), per tutti gli oggetti;
- a metà dei token sedia, tavolo, lampada e monitor sono già riconoscibili:

![Mesh parziali al 25, 50, 75 e 100% dei token](../benchmarks/results/analisi_passaggi_20261211/exp3/progressiva.png)

- l'F-score cresce più o meno in proporzione ai token (nessun plateau precoce): lo streaming anticipa il momento in cui
  si **vede** l'oggetto, non quello in cui è finito.

Oggi, girandosi, si guarda un cartoncino con lo schizzo per 90 s di mediana; con lo streaming l'oggetto comincia a
materializzarsi 0,3 s dopo essere entrato in vista. Nel visore è un effetto naturale, e chi guarda si orienta subito.

## 6. La svolta proposta

> Nella generazione autoregressiva di mesh **il costo si paga a passaggio del decoder**, non a token né a oggetto, e lo
> **stato tra un passaggio e l'altro sono pochi byte di token**. Un sistema visore–Edge va quindi progettato attorno al
> passaggio: **riempirlo** (più oggetti, più token), **mostrarne subito il risultato**, e **farlo dove costa meno**.

Titolo possibile (la tesi è in inglese): *Filling the pass: on-demand autoregressive mesh generation between a
standalone VR headset and an Edge node*.

Tre stratagemmi, ognuno con una misura già in mano:

1. **Riempire il passaggio sull'Edge**: gruppo continuo tra oggetti (e tra visori) e CUDA graph, in fp32 per avere gli
   stessi token. Scena intera 8,5 volte più veloce sulla stessa GT 1030 (simulazione con costi misurati).
2. **Token in streaming, mesh che cresce**: il primo pezzo a 0,3 s invece che alla fine della generazione.
3. **Lo split come riserva e come travaso**: encoder sempre sull'Edge; i passaggi del decoder sull'Edge di norma, sul
   visore quando l'Edge non risponde o è pieno, spostando la lista dei token; la mesh è la stessa.

**Contributi della tesi** (sostituirebbero la lista del capitolo 1):

- caratterizzazione per stadio e per piattaforma con il modello roofline: il costo per passaggio e le sue cause, la rete
  irrilevante, il "paradosso" CPU/GPU del visore spiegato;
- il motore dei passaggi sull'Edge (gruppo + CUDA graph) con risultati identici, e la **capacità**: quanti visori serve
  un Edge;
- lo streaming dei token e la mesh che cresce nel visore;
- lo split come meccanismo di riserva e di travaso dello stato;
- la valutazione sul Quest 2 (e sul Quest di Claudia).

**Capitoli**: 1-3 restano; 4-5 (i modelli) diventano lo sfondo, più corti; 6 (Sentis) resta, perché è ciò che rende
possibile la riserva sul visore; nuovo capitolo «Il passaggio del decoder» (la caratterizzazione); nuovo capitolo
«Riempire, mostrare, spostare» (i tre stratagemmi); la valutazione si riorganizza attorno a primo pezzo visibile, mesh
completa, fps e capacità dell'Edge.

**Per chi**: per il prof è un risultato di Edge computing (condividere i passaggi tra oggetti e visori è un'economia di
scala, e il suo split ha un ruolo preciso); per Claudia, sulla stessa GPU e con gli stessi token, un passaggio del suo
modello scende da 72 ms (server di oggi) a 30 ms con il CUDA graph e a 7,1 ms per oggetto in un gruppo da 8: utile anche
per le sue valutazioni.

## 7. Alternative considerate

| | A. Riempire, mostrare, spostare (consigliata) | B. Il visore da solo a 72 fps | C. Politica di offloading e capacità |
|---|---|---|---|
| Cosa | sezione 6 | gruppo in Sentis sulla CPU del Quest, calcolo distribuito tra i frame per non perdere fps, encoder sull'Edge come unico aiuto; forse un runtime nativo (llama.cpp / ExecuTorch, pesi int8) | modello e simulazione di N visori che condividono un Edge, con i costi misurati: dove fare ogni passaggio, chi entra nel gruppo, ordine per sguardo; poche verifiche reali |
| Pro | guadagni grandi già misurati su hardware che c'è; basso rischio; riusa codice esistente (gruppo di MeshPad, detokenizzatore C#, riferimenti Python); serve sia il prof sia Claudia | è la "sfida" di Claudia; nuovo (generazione 3D su un visore standalone senza perdere frame) | contributo classico di Edge computing, poco codice, il campo del prof |
| Contro | la parte "visore da solo" resta secondaria | ogni passo si misura solo sul Quest; lo scheduling di Sentis sulla CPU non è sotto il nostro controllo (i 19 fps vengono dal thread principale che aspetta); un runtime nativo è lavoro lungo e rischioso; guadagni incerti | meno tangibile (niente dimostrazione nel visore); i numeri dipendono dal modello |

**Consiglio**: A come spina dorsale, con la parte di capacità di C come capitolo di valutazione (visori simulati dal
PC) e il pezzo più economico di B (il gruppo sulla CPU del Quest) se resta tempo.

## 8. Piano per A

| Fase | Cosa | Misura | Durata indicativa |
|---|---|---|---|
| 1 | Motore dei passaggi sull'Edge per MeshInPainting (poi MeshPad): cache fissa, CUDA graph, gruppo continuo tra richieste, fp32; test: gli stessi token del riferimento, da solo e in gruppo; opzione del server, EdgeControl | scena sulla GT 1030 contro le sessioni di oggi | 3-4 giorni |
| 2 | Streaming: il server manda i token appena nascono; l'app costruisce la mesh a ogni pacchetto (il detokenizzatore C# c'è già, per il percorso sul visore); nuova APK | sul Quest: primo pezzo, 50%, fine, fps, rete | 3-4 giorni + una sessione |
| 3 | Split come riserva: l'Edge manda la condizione (fp16 / int8), il visore decodifica senza encoder (avvio ~4 s); se l'Edge non risponde o è pieno, il visore continua dai token ricevuti | avvio, memoria, tempo di subentro, stessa mesh | 4-5 giorni + una sessione |
| 4 | Capacità: N visori simulati dal PC contro l'Edge | latenza in funzione di N: oggi, motore nuovo, con riserva | 2 giorni |
| 5 | (se c'è tempo) gruppo sulla CPU del Quest in Sentis | per oggetto e fps sul Quest | 3-4 giorni + una sessione |
| 6 | Scrittura dei capitoli nuovi | | in parallelo |

**Da parte tua**: mostrare questo documento al prof (e a Claudia) e chiarire le domande della sezione 9; le sessioni sul
visore, come sempre; se possibile qualche ora sul PC del laboratorio (GPU moderna: lì il guadagno del CUDA graph
dovrebbe essere maggiore, e serve per la curva di capacità).

## 9. Cosa non è verificato, e domande per il prof

**Non verificato**

- Tutte le misure nuove sono sulla GT 1030 e sull'i5 di questo PC; il PC del laboratorio non è mai stato provato.
- I numeri della scena con il motore nuovo sono una **simulazione** con i costi misurati: il server con HTTP, gruppo
  continuo e streaming non esiste ancora (dal 12 dicembre esiste: la sezione 12 li confronta). La simulazione assume l'encoder già fatto quando si carica la scena (la scena
  è nota) e conta il prefill di chi entra nel gruppo (0,22 s, tutti aspettano).
- Il gruppo sul visore: c'è solo l'indicazione della CPU del PC (PyTorch); Sentis sul Quest non è misurato, e nemmeno gli
  fps con un gruppo. Le due righe "split + gruppo" sono stime.
- Il gruppo in fp32 è verificato con 6 righe che generano lo stesso oggetto (5 oggetti lunghi, stessi token); altri
  numeri di righe e oggetti diversi nella stessa passata non sono ancora provati. In fp16 un gruppo può cambiare token
  sui quasi-pareggi (come la libreria di MeshPad il 25 novembre): il motore deve restare in fp32 (sulla GT 1030 è anche
  più veloce).
- La condizione in int8: stessi token su 11 oggetti su 12; la generazione greedy è caotica.
- Le mesh parziali sono calcolate sul PC, non viste nel visore: come appaiono in VR è da vedere.
- L'accuratezza di MeshInPainting non cambia (stessi token): resta bassa sui mobili. La proposta riguarda i tempi, non la
  qualità.

**Domande per il prof**

1. Gli va bene che il cuore della tesi sia il passaggio del decoder (riempire, mostrare, spostare), con il suo split come
   meccanismo di riserva e di travaso?
2. **Lo scenario.** Con il motore nuovo una scena nota da 12 oggetti si genera tutta in 25 s: a quel punto sarebbe più
   semplice generare tutto al caricamento. La generazione *on demand* si giustifica con scene grandi visitate in parte,
   con più visori, o con contenuti creati durante la sessione (uno schizzo disegnato nel visore). Proposta per la
   valutazione: una scena con ~100 oggetti, di cui chi guarda ne vede una parte, e 2-4 visori (reali o simulati).
3. Accesso al PC del laboratorio, per le misure su una GPU moderna.

## 10. Dati e script

`benchmarks/results/analisi_passaggi_20261211/` (script "usa e getta", da lanciare dalla radice del progetto con
`PYTHONPATH="models;."` e la `.venv`; `exp7_sheet.py` con `py -3`, perché matplotlib non è nella `.venv`):

| Script | Cosa | Risultato |
|---|---|---|
| `fastdec.py` | decoder di MeshInPainting con cache fissa, eager o CUDA graph, gruppo, speculatore | (libreria) |
| `exp1_correct.py` | stessi token del riferimento (scatola, lampada) | a schermo |
| `exp1b_all.py` | i token di `exp3` contro il riferimento, tutti i 12 oggetti | a schermo (12 su 12 uguali) |
| `exp8_batch_same.py` | 6 righe nello stesso passaggio: stessi token di una? | a schermo (5 oggetti, 6 su 6 uguali) |
| `exp9_weightquant.py` | pesi del decoder compressi (int8, 4 bit): stessi token? F-score | `exp9.json` |
| `exp2_timing.py` | anatomia di un passaggio; `--fp32batch` il gruppo in fp32 | `exp2.json`, `exp2b.json` |
| `exp3_progressive.py` | i 12 oggetti con i tempi di ogni token; accuratezza delle mesh parziali | `exp3/generations.json`, `exp3/progressive.json` |
| `exp4_condquant.py` | condizione in int8 / int6 / int4: stessi token? | `exp3/condquant.json` |
| `exp5_cpubatch.py` | il gruppo sulla CPU del PC | `exp5.json` |
| `exp6_sim.py` | la scena simulata con i costi misurati | `exp6.json` |
| `exp7_sheet.py` | figura delle mesh parziali | `exp3/progressiva.png` |

## 11. E il visore da solo? (aggiunta dell'11 dicembre)

Anche sul visore il costo è il passaggio, e il passaggio è lontano dal limite: sulla CPU del Quest 2 110 ms contro i
~20 che servirebbero per leggere i pesi in fp32. I problemi del visore da solo e cosa si può fare senza Edge:

| Problema | Oggi | Cosa si può fare | Stato |
|---|---|---|---|
| avvio (encoder) | 63 s, 1,2 GB | scena nota: condizioni calcolate una volta sul PC e messe nell'app (avvio ~4 s); schizzi nuovi: l'encoder resta sul visore (8-10 s) | già possibile («calcolati sul PC») |
| velocità del passaggio | 110 ms (Sentis, pesi fp32) | gruppo di oggetti (scena più veloce, non il singolo); pesi compressi (4-8 volte meno da leggere); runtime nativo al posto di Sentis (il decoder di MeshInPainting è un Llama, l'architettura per cui llama.cpp è ottimizzato) | da provare: stima 15-30 ms a passaggio con llama.cpp, non misurata |
| fps | 19 mentre genera | calcolo tra un fotogramma e l'altro (`ScheduleIterable`: 72 fps, circa metà velocità, stima); con un runtime nativo, solo alcuni core | da provare |

**Pesi compressi, misura** (`exp9`, simulazione della memorizzazione sulla GT 1030; decoder e speculatore, embedding e
lm_head invariati; greedy, 12 oggetti):

| Pesi | Stessi token di fp32 | F medio | Note |
|---|---|---|---|
| fp32 (oggi) | – | 0,26 | |
| int8 per colonna | 6 su 12 | 0,28 | monitor 1800 token (limite: non si ferma), libreria e cestino più lunghi |
| 4 bit a blocchi di 32 (come Q4_0) | 2 su 12 | 0,28 | libreria 1802 token (limite); sedia e tavolo peggio, microonde e portatile meglio |

La qualità media non cala, ma **le mesh cambiano** e alcune sequenze non si fermano più: servono il limite di tempo, e,
se Edge e visore devono dare la stessa mesh (il subentro), gli stessi pesi compressi su entrambi. Un campione greedy per
oggetto: indicazioni, non una misura statistica.

**Stima** (da verificare): con runtime nativo, pesi compressi e calcolo tra i fotogrammi, una sedia sul Quest 2 da solo in
10-20 s a 72 fps (oggi 37 s a 19 fps). Il modo economico di verificarlo prima di costruirlo: llama.cpp compilato per il
Quest e un decoder con la stessa forma di MeshInPainting, misurato da riga di comando (senza Unity).

## 12. Previsto e misurato (aggiunta del 12 dicembre)

Costruiti il motore e lo streaming (fasi 1 e 2), la stessa scena è stata mandata al server come fa l'app
(`benchmarks/passes_scene.py`, 12 oggetti, GT 1030, senza la rete e il disegno del visore). Simulazione = `exp6`,
sezione 4; secondi, attese mediane sugli oggetti:

| Server | Caso | Cosa | Simulato | Misurato |
|---|---|---|---|---|
| di prima, uno alla volta | tutti insieme | scena pronta | 212 | 206 |
| | | attesa per oggetto | 108 | 104 |
| | uno ogni 2 s | attesa per oggetto | 90 | 110 |
| motore a passaggi, 8 insieme, streaming | tutti insieme | scena pronta | 25 | 23,6 |
| | | attesa per oggetto | 15,9 | 13,0 |
| | | primo pezzo | 1,9 | **0,15** |
| | uno ogni 2 s | scena pronta | 35 | 36,1 |
| | | attesa per oggetto | 9,6 | 10,1 |
| | | primo pezzo | 0,3 | **0,10** |

- **Il modello di costo regge**: sapendo solo quanto costa un passaggio e quanti ne servono a ogni oggetto, scena e
  attese si prevedono con un errore tra il 3 e il 22%.
- **Il primo pezzo è arrivato prima del previsto** per un'idea nata costruendo: prefill e primo passo dipendono solo
  dallo schizzo, quindi si calcolano prima che qualcuno guardi l'oggetto e si tengono (9,5 MB a schizzo). Entrare nel
  gruppo costa 5 ms invece di 250. È la regola della sezione 6 portata un passo indietro: il passaggio che non dipende da
  chi guarda si fa in anticipo.
- **Un posto nel passaggio costa memoria, non tempo**: 46 KB a posizione, 90 MB a oggetto tenendo il massimo del modello
  (2048 posizioni), mentre un oggetto tipico ne usa 250-1100. Con i programmi di tutti i giorni aperti sulla stessa GPU
  otto righe così non stavano nei 2 GB: 2 oggetti insieme invece di 8, o passaggi fino a due volte più lenti. Righe più
  corte (1280 posizioni, 56 MB), con chi le supera che prosegue in una lunga, tengono gli 8 posti con gli stessi token.
- **Il limite che resta** è il numero di posti: con 12 oggetti insieme gli ultimi 4 vedono il primo pezzo dopo 1-7 s.

Così appare nell'app, provata nell'editor di Unity con il server vero (otto oggetti insieme; i secondi sono dalla prima
richiesta):

![I disegni diventano mesh: 0, 1,5, 3, 6, 10 secondi e mesh finite](../benchmarks/results/passaggi_app_unity_20261212/crescita.png)

Dal primo triangolo pronto sul server alla sua comparsa nell'app passano 10 ms. Nella figura i primi pezzi arrivano dopo
1,3 s solo perché editor e server dividono lo stesso PC; senza l'editor gli stessi otto oggetti hanno il primo triangolo
dopo 0,15 s, o 0,2-0,3 s se il server era fermo da un minuto.

**Sul visore** (Quest 2, Wi-Fi, 13 dicembre, sessione `quest/20261213_153943_wifi`), contro la sessione del 3 dicembre con
gli stessi 12 oggetti uno alla volta (`quest/20261203_162048_wifi`). Si guarda la stanza girandosi, quindi i giri non sono
identici:

| | 3 dicembre | 13 dicembre |
|---|---|---|
| Dal primo oggetto in vista all'ultima mesh | 205,9 s | **41,1 s** |
| Attesa della mesh intera, mediana (massima) | 31,8 s (57,3) | **10,3 s** (19,1) |
| Attesa del primo pezzo, mediana (massima) | = mesh intera | **0,13 s** (0,22) |
| fps, mediana (minimo) | 72 (61) | 72 (52) |

Al più 6 oggetti insieme, perché non ce n'erano altri in vista: con sei mesh che crescono gli fps restano a 72. I due
cali (61 e 52, un secondo ciascuno) sono nei primi sei secondi. Con otto insieme, sul visore, non è ancora misurato.

## 13. «Spostare», costruito: il visore continua quando l'Edge sparisce (13 dicembre)

Lo stato di una generazione è la lista dei token fatti, meno di 1 KB: quindi si può spostare. Se l'Edge sparisce, il visore
riprende dai token ricevuti; l'encoder, la parte pesante, resta sull'Edge, che ne manda il risultato in anticipo (299 KB a
disegno). È lo split proposto dal relatore, usato come riserva: come regola fissa sarebbe più lento (sezione 4).

Provato in Unity su questo PC, con il server vero tolto di mezzo mentre genera
(`benchmarks/results/riserva_scena_20261213`): ucciso dopo 5 s, muto, riacceso, ucciso dopo 2 s mentre il visore carica
ancora il modello. **In tutti e quattro i casi 12 mesh su 12 sono uguali a quelle di un Edge mai sparito.**

| | Previsto | Misurato (CPU del PC, vicina a quella del Quest 2) |
|---|---|---|
| Accorgersi che l'Edge non c'è più | 0 s se la connessione cade, 2 s se tace | 0,1 s, 2,0 s |
| Dal turno dell'oggetto ai primi token nuovi | 1,7 s + 9 ms a token ricevuto | 1,9 s (mediana di 30 riprese; 0,8-4,1) |
| Un passaggio | 107-111 ms (Quest 2) | 97 ms (mediana; 83-149) |

**Perché il visore scendeva a 19 fps.** Non era il calcolo: dopo ogni passaggio il codice scriveva la cache aspettando, sul
thread che disegna, che il passaggio finisse (110 ms ogni volta). Ora aspetta senza fermarlo, e lancia il passaggio a fette
di 4 ms per fotogramma; anche la cache cresce e si riempie uno strato alla volta. Nell'editor l'app resta a 72 fotogrammi al
secondo mentre il modello genera, e il thread non è mai trattenuto per più di 15 ms (169 prima di spezzare la cache). Sul visore è da misurare (`docs/prova_fase3.md`): lì disegno e modello si dividono anche gli
stessi core, e nell'editor la scena non veniva disegnata.

**Due difetti trovati provando il ritorno dell'Edge**, entrambi corretti: un oggetto ricominciato dall'Edge e interrotto di
nuovo riprendeva dal punto sbagliato (mesh rovinata); un Edge appena riacceso, occupato a codificare i disegni, taceva più di
2 s e veniva dato per perso a ripetizione (ora si aspetta che abbia finito, e il silenzio si misura su tutte le richieste
insieme).

Il limite resta la velocità: il visore fa un oggetto alla volta, fino a 38 s ciascuno. È una riserva, non un sostituto.
