# Tabelle per Claudia (21 dicembre 2026)

Generato da `python -m benchmarks.claudia_tabelle` (non modificare a mano). In `docs/incontro/`: lo stesso come PDF ed Excel. Tabelle 1-4: tempi di chiamata con la RTX 3090. Tabelle 5-11: le tabelle del paper.

## 1. Tempo di chiamata al server con la RTX 3090 (mediane sugli oggetti)

| Modello | Ingresso | Server | Oggetti | Chiamata [s] | Chiamata min–max [s] | Primo pezzo [s] | Rete [s] | Attesa [s] | Encoding [s] | Prefill [s] | Decoding [s] | Altro server [s] | F-score [s] | Risposta [KB] | F medio |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MeshPad | schizzo | a gruppi (--batch 12), fp16 | 12 | 1,31 | 0,7–3,9 | 0,23 | 0,08 | 0,04 | 0,03 | – | 1,02 | – | 0,06 | 4 | 0,43 |
| MeshInPainting | schizzo | motore a passaggi (--batch 8), fp32 | 12 | 1,80 | 0,2–3,6 | 0,09 | 0,08 | 0,01 | 0,00 | 0,00 | 1,66 | 0,01 | 0,07 | 4 | 0,20 |
| MeshAnything V2 | nuvola | uno alla volta, ingresso corretto, 8 campioni | 12 | 5,74 | 1,4–24,5 | 0,17 | 0,26 | 0,00 | 0,00 | 0,03 | 4,76 | 0,66 | 0,03 | 27 | 0,69 |
| FastMesh V1K | nuvola | uno alla volta | 12 | 10,62 | 4,0–15,1 | 1,66 | 3,61 | 0,00 | 0,00 | 0,01 | 5,66 | 1,03 | 0,05 | 877 | 0,58 |
| TreeMeshGPT | nuvola | uno alla volta | 12 | 1,85 | 0,6–4,7 | 0,43 | 0,39 | 0,00 | 0,00 | 0,04 | 1,23 | 0,21 | 0,03 | 5 | 0,97 |
| MeshInPainting punti | nuvola | uno alla volta | 11 | 2,55 | 0,4–7,8 | 0,10 | 0,07 | 0,00 | 0,00 | 0,01 | 2,16 | 0,27 | 0,06 | 5 | 0,25 |

- Edge = il PC Ubuntu del laboratorio con la RTX 3090 (24 GB), server in Docker; visore = Quest 2. Sessioni del 18-21 dicembre, la stanza demo_room con 12 oggetti, la persona libera di guardarsi intorno.
- Tempo di chiamata = dall'inizio dell'invio della richiesta (schizzo PNG o punti già pronti) all'ultimo byte della risposta (il .glb o l'ultima riga dello streaming), misurato dall'app sul visore. Fuori: preparazione dell'ingresso, caricamento della mesh nell'app, attesa prima dell'invio.
- Rete = chiamata − tempo del server. Il visore era a casa: Wi-Fi fino al PC di casa, poi VPN e tunnel SSH fino al laboratorio. Non è una rete locale: in laboratorio la rete sarebbe più corta.
- Attesa = coda sul server. Encoding: dal 19 dicembre il server codifica gli oggetti della scena all'avvio, prima che il visore entri nella stanza, quindi nella chiamata vale quasi zero; il motore a passaggi di MeshInPainting lo faceva già. MeshPad (server a gruppi) codifica lo schizzo alla richiesta, sulla GPU. Altro server = preparazione dell'ingresso (per MeshAnything V2 e MeshInPainting punti: le facce trovate nella nuvola), detokenizzazione, export del .glb; per FastMesh anche le facce, che fa in un solo passaggio a fine generazione. F-score = il calcolo dell'accuratezza che il server fa per le nostre misure: è dentro il tempo del server, ma non è servizio.
- Primo pezzo = quando l'app mostra il primo pezzo della mesh che cresce (streaming). MeshPad e MeshInPainting da schizzo generano più oggetti insieme (fino a 8-12 per passaggio); i modelli da nuvola uno alla volta (l'app manda la richiesta successiva quando arriva la mesh, quindi la loro attesa è fuori dalla chiamata).
- MeshPad: il server a gruppi non separa prefill e decoding, sono insieme nella colonna Decoding. FastMesh: la rete è grande perché la mesh lo è (206–2301 KB, fino a decine di migliaia di triangoli) e passa per la VPN. Risposta = byte ricevuti dall'app. F = F-score all'1% della diagonale contro la mesh originale.
- MeshAnything V2 e MeshInPainting punti con l'ingresso corretto del 20-21 dicembre (facce trovate nella nuvola, punti presi su di esse; MeshAnything V2 con 8 campioni insieme, vince il primo che finisce).

## 2. Tempo di chiamata per oggetto [s]

| Oggetto | MeshPad | MeshInPainting | MeshAnything V2 | FastMesh V1K | TreeMeshGPT | MeshInPainting punti |
|---|---|---|---|---|---|---|
| scatola | 0,7 | 0,2 | 1,7 | 6,0 | 0,6 | 0,4 |
| sedia | 2,7 | 3,0 | 24,5 | 8,0 | 3,9 | 4,4 |
| tavolo | 1,4 | 1,2 | 3,6 | 13,6 | 2,7 | 1,2 |
| libreria | 2,6 | 3,2 | 7,5 | 10,2 | 2,0 | 1,9 |
| lampada | 0,8 | 0,8 | 2,1 | 13,9 | 1,7 | 1,1 |
| panca | 2,3 | 2,1 | 13,2 | 8,4 | 2,5 | 4,3 |
| cilindro | 0,8 | 1,1 | 14,0 | 4,0 | 4,7 | 5,5 |
| microonde | 0,8 | 1,5 | 12,6 | 11,5 | 2,0 | – |
| bidone | 1,1 | 3,2 | 7,1 | 7,5 | 1,7 | 7,8 |
| monitor | 2,2 | 3,2 | 2,6 | 11,1 | 1,4 | 2,5 |
| portatile | 1,2 | 3,6 | 1,4 | 15,1 | 1,1 | 0,7 |
| tavolo tondo | 3,9 | 1,1 | 4,4 | 12,0 | 1,6 | 2,9 |

- Secondi, una richiesta per oggetto (la prima della sessione). –: oggetto non chiesto nella sessione (MeshInPainting punti: il microonde).

## 3. Primo pezzo per oggetto [s]

| Oggetto | MeshPad | MeshInPainting | MeshAnything V2 | FastMesh V1K | TreeMeshGPT | MeshInPainting punti |
|---|---|---|---|---|---|---|
| scatola | 0,14 | 0,08 | 0,17 | 2,90 | 0,43 | 0,08 |
| sedia | 0,14 | 0,05 | 0,17 | 2,68 | 0,47 | 0,08 |
| tavolo | 0,32 | 0,10 | 0,29 | 0,79 | 0,59 | 0,08 |
| libreria | 0,32 | 0,10 | 0,15 | 1,81 | 0,43 | 0,17 |
| lampada | 0,28 | 0,09 | 0,24 | 0,21 | 0,75 | 0,21 |
| panca | 0,32 | 0,10 | 0,15 | 0,16 | 0,40 | 0,10 |
| cilindro | 0,11 | 0,04 | 0,29 | 0,11 | 0,58 | 0,21 |
| microonde | 0,18 | 0,04 | 0,17 | 1,35 | 0,42 | – |
| bidone | 0,14 | 0,10 | 0,17 | 2,56 | 0,39 | 1,10 |
| monitor | 0,31 | 0,10 | 0,48 | 1,50 | 0,26 | 0,08 |
| portatile | 0,38 | 0,10 | 0,15 | 5,66 | 0,41 | 0,10 |
| tavolo tondo | 0,14 | 0,06 | 0,15 | 1,97 | 0,61 | 0,10 |

- Secondi dall'invio al primo pezzo mostrato. –: la mesh è arrivata intera.

## 4. Rete per oggetto [s] (chiamata − tempo del server)

| Oggetto | MeshPad | MeshInPainting | MeshAnything V2 | FastMesh V1K | TreeMeshGPT | MeshInPainting punti |
|---|---|---|---|---|---|---|
| scatola | 0,06 | 0,06 | 0,12 | 3,47 | 0,39 | 0,05 |
| sedia | 0,06 | 0,06 | 0,28 | 3,70 | 0,15 | 0,09 |
| tavolo | 0,09 | 0,08 | 0,10 | 5,60 | 0,62 | 0,07 |
| libreria | 0,09 | 0,09 | 0,37 | 6,37 | 0,37 | 0,07 |
| lampada | 0,09 | 0,09 | 0,24 | 6,94 | 0,63 | 0,08 |
| panca | 0,09 | 0,09 | 0,47 | 1,39 | 0,26 | 0,07 |
| cilindro | 0,05 | 0,05 | 0,36 | 0,85 | 0,41 | 0,15 |
| microonde | 0,06 | 0,04 | 0,16 | 3,46 | 0,47 | – |
| bidone | 0,04 | 0,07 | 0,36 | 3,53 | 0,22 | 0,06 |
| monitor | 0,09 | 0,09 | 0,45 | 3,33 | 0,36 | 0,07 |
| portatile | 0,08 | 0,08 | 0,13 | 7,03 | 0,40 | 0,08 |
| tavolo tondo | 0,09 | 0,06 | 0,13 | 5,28 | 0,61 | 0,08 |

- Secondi: Wi-Fi + VPN + tunnel SSH, andata e ritorno, compreso il trasferimento della risposta.

## 5. Modelli da schizzo e da nuvola sulla stessa GPU (RTX 3090)

| Modello | Ingresso | Secondi per oggetto | Passo [ms] | F-score | Fermati al limite |
|---|---|---|---|---|---|
| MeshInPainting (a) | schizzo | 2,2 | 10,0 | 0,27 | 0 |
| MeshPad (b) | schizzo | 1,5 | 6,7 | 0,46 | 0 |
| MeshAnything V2 | nuvola | 58 | 5,4 | 0,49 | 6 |
| FastMesh (c) | nuvola | 6,8 | 4,6 | 0,62 | 0 |
| MeshInPainting punti | nuvola | 2,3 | 10,1 | 0,08 | 3 |

- I 12 oggetti della stanza, uno alla volta, pesi e calcoli a 16 bit. I modelli da nuvola partono dalla nuvola rada di ogni oggetto, 2048 punti con le normali stimate dal server. Mediane sugli oggetti: secondi per oggetto, passaggio del decoder, F-score. Fermati al limite = oggetti fermati al limite di token, con la mesh incompleta. Per i modelli da nuvola i secondi sono quelli del server, normali e F-score compresi.
- (a) Il bidone va fuori controllo fino a 8348 token e non si decodifica. (b) Tre semi: 35 mesh e una vuota. (c) Passaggi del suo decoder dei vertici; le facce arrivano in un solo passo.
- Misure del 17-18 dicembre, con l'ingresso di allora per i modelli da nuvola. Dopo (20-21 dicembre) l'ingresso è stato corretto sul server: facce trovate nella nuvola e punti presi su di esse, più campioni insieme per MeshAnything V2. F medio sulla stanza, misurato sulla GT 1030: MeshAnything V2 0,46 → 0,66, MeshInPainting punti 0,14 → 0,24. I tempi con l'ingresso corretto sono nelle tabelle 1-4.

## 6. La stanza di 12 oggetti sull'Edge, GT 1030 e RTX 3090

| Server | Tutti insieme: primo pezzo [s] | Tutti insieme: attesa [s] | Tutti insieme: stanza [s] | Uno ogni 2 s: primo pezzo [s] | Uno ogni 2 s: attesa [s] | Uno ogni 2 s: stanza [s] | Giro registrato: primo pezzo [s] | Giro registrato: attesa [s] | Giro registrato: stanza [s] |
|---|---|---|---|---|---|---|---|---|---|
| GT 1030 (2 GB, 48 GB/s) |  |  |  |  |  |  |  |  |  |
| Server di partenza, uno alla volta | come la mesh | 105,9 (213) | 212,8 | come la mesh | 96,6 (202) | 223,8 | come la mesh | 73,0 (199) | 222,5 |
| Motore a passaggi, 1 posto | 29 (64) | 34,4 (75) | 74,6 | 18 (42) | 24,2 (53) | 74,7 | 11 (42) | 15,5 (51) | 74,7 |
|    2 posti | 16 (35) | 21,9 (47) | 46,9 | 6,4 (15) | 12,3 (26) | 48,4 | 0,64 (19) | 9,6 (29) | 52,3 |
|    4 posti | 5,4 (20) | 15,8 (33) | 33,2 | 0,09 (2,1) | 9,6 (15) | 36,1 | 0,07 (6,0) | 8,2 (18) | 41,8 |
|    8 posti | 0,14 (7,3) | 13,9 (25) | 25,5 | 0,09 (0,12) | 11,1 (17) | 37,4 | 0,07 (0,13) | 9,4 (17) | 39,4 |
| RTX 3090 (24 GB, 936 GB/s) |  |  |  |  |  |  |  |  |  |
| Server di partenza, uno alla volta (a) | come la mesh | 12,9 (75) | 74,7 | come la mesh | 3,5 (54) | 75,8 | come la mesh | 4,2 (62) | 85,0 |
| Motore a passaggi, 1 posto | 8,4 (19) | 9,7 (22) | 22,1 | 0,01 (0,96) | 2,1 (4) | 26,2 | 1,2 (8,5) | 3,2 (11) | 34,9 |
|    2 posti | 4,4 (9,4) | 5,6 (13) | 13,0 | 0,01 (0,02) | 1,8 (4) | 25,5 | 0,01 (3,1) | 1,9 (6) | 29,8 |
|    4 posti | 1,2 (4,1) | 3,4 (8) | 7,8 | 0,01 (0,02) | 1,8 (4) | 25,5 | 0,01 (0,45) | 1,7 (4) | 27,0 |
|    8 posti | 0,04 (1,2) | 2,3 (5) | 5,0 | 0,01 (0,02) | 1,8 (4) | 25,6 | 0,01 (0,02) | 1,7 (4) | 26,9 |
|    12 posti | 0,04 (0,04) | 1,9 (4) | 3,7 | 0,01 (0,02) | 1,8 (4) | 25,6 | 0,01 (0,02) | 1,7 (4) | 26,9 |

- Secondi: mediana (più lungo) del primo pezzo e dell'attesa della mesh completa, poi il tempo finché tutta la stanza è pronta, per tre modi di arrivo degli oggetti. Medie di cinque prove con 8 e 12 posti, di due nelle altre. Server di partenza = quello senza motore a passaggi, un oggetto alla volta, decoder a 16 bit.
- (a) 51 s sono del bidone, che questo server a 16 bit scrive con 8348 token su questa GPU.

## 7. Tre sessioni sul Quest 2 in Wi-Fi (Edge GT 1030)

|  | Uno alla volta | Motore a passaggi | Sistema completo |
|---|---|---|---|
| Primo pezzo | come la mesh | 0,13 (0,22) | 0,12 (0,26) |
| Mesh completa | 31,8 (57,3) | 10,3 (19,1) | 9,4 (16,3) |
| Stanza intera | 205,9 | 41,1 | 34,0 |
| Oggetti insieme, al più | 1 | 6 | 7 |
| Display [fps] | 72 (61) | 72 (52) | 72 (34) |

- 12 oggetti, la persona libera di guardarsi intorno. Secondi: mediana (più lungo); display: mediana (minimo) dei frame al secondo.

## 8. Dove girano encoder e decoder

|  | Encoder | Decoder | Primo pezzo | Stanza pronta | Guadagno | Display [fps] | Se si perde l'Edge |
|---|---|---|---|---|---|---|---|
| Visore da solo | CPU del visore | CPU del visore | 299 s | 466 s | 1 | 24–72 | nessun cambiamento |
| Divisione fissa (a) | CPU dell'Edge | CPU del visore | ∼175 s | ∼335 s | 1,4 | 72 | nessuno schizzo nuovo |
| Edge, uno alla volta (b) | CPU dell'Edge | GPU dell'Edge | 106 s | 213 s | 2,2 | 72 | si ferma tutto |
| Il nostro sistema (b) | CPU dell'Edge | GPU dell'Edge, poi CPU del visore | 0,14 s | 25,5 s | 18 | 72 | il visore continua |

- La stessa stanza con lo stesso modello (MeshInPainting), i 12 oggetti chiesti insieme. Guadagno = quante volte prima la stanza è pronta rispetto al visore da solo.
- (a) Composto dal tempo di ogni oggetto nella sessione con la divisione fissa, dove la persona si guardava intorno; la panca, mai in vista, ha il tempo del visore da solo. (b) Tempi misurati sul PC (tabella 6, GT 1030); il display è quello delle sessioni della tabella 7. Primo pezzo: mediana sugli oggetti.

## 9. L'Edge che sparisce mentre genera 12 oggetti

| L'Edge è | Finite dal visore | Fatte dal visore | Ripresa | Mesh identiche |
|---|---|---|---|---|
| spento dopo 5 s | 8 | 2 | 1,9 s | 12 su 12 |
| spento dopo 2 s | 8 | 4 | 0,9 s | 12 su 12 |
| muto dopo 5 s | 8 | 3 | 1,8 s | 12 su 12 |
| spento, torna dopo 5 s | 7 | 0 | 2,3 s | 12 su 12 |

- Editor di Unity con il server vero. Finite = mesh completate dal visore partendo dai token dell'Edge; fatte = generate dal visore da zero; ripresa = tempo mediano dal turno di un oggetto interrotto al suo token nuovo successivo.

## 10. Cosa può viaggiare fra Edge e visore, per oggetto

| Dato | Dimensione |
|---|---|
| Schizzo (PNG) | 0,5–1,6 KB |
| Uscita dell'encoder, 16 bit per valore | 306 KB |
| Cache del decoder dopo il prompt, 16 bit | 4,7 MB |
|    e per ogni token in più | 23 KB |
| Token della mesh intera | 43–885 byte |
| Mesh finita (glTF) | 1,9–16,4 KB |

- Per i 12 oggetti della stanza, MeshInPainting.

## 11. Oggetti su 12 che tengono esattamente gli stessi token con meno bit

| Cambiamento | Stessi token |
|---|---|
| Nessuno: Edge da solo, Edge in gruppo, visore | 12 |
| Decoder calcolato a 16 bit (Edge) | 11 |
| Uscita dell'encoder inviata a 8 bit | 11 |
| Pesi del decoder salvati a 8 bit | 6 |
| Pesi del decoder salvati a 4 bit | 2 |

- MeshInPainting, i 12 oggetti della stanza: quanti hanno gli stessi token del riferimento quando qualcosa è calcolato o salvato con meno bit.
