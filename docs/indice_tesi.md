# Indice della tesi (30 dicembre 2026)

I capitoli sono in [`thesis/`](../thesis/README.md), con gli appunti sezione per sezione: che cosa va scritto, da dove si prende e, in rosso, che
cosa manca. Il testo non è ancora scritto.

**Titolo**: *One Edge, Many Headsets: On-Demand Autoregressive Mesh Generation for Standalone Virtual Reality* (da concordare con il
professore)

**Domanda**: quanti visori può servire un solo Edge che genera mesh, e come si può aumentare questo numero?

**Risposta**: con una RTX 3090, **60 visori misurati** (78 calcolati su migliaia di visite), se il primo pezzo di ogni oggetto deve
arrivare entro 1 s e la mesh intera entro 10 s. Il server di partenza, sulla stessa scheda e con le stesse mesh, ne reggerebbe 7
(calcolati).

## Il filo

1. Una stanza può conservare schizzi da circa 1 KB e farsi generare le mesh quando qualcuno le guarda (capitolo 3).
2. Un visore da solo ci mette minuti: serve un Edge, e il visore resta la riserva (capitolo 4).
3. Un passaggio del modello costa quasi lo stesso con un oggetto o con molti: l'Edge può farne tanti insieme (capitolo 5).
4. Se può fare tanti oggetti, può servire tanti visori. Per contarli ne servono di simulati, fedeli a uno vero (capitolo 6).
5. Quanti sono, che cosa cede per primo e come servirne di più (capitolo 7).

I capitoli 3, 4 e 5 riguardano un visore solo e partono dall'articolo già scritto. **I capitoli 6 e 7 sono la parte nuova.**

## I capitoli (circa 90 pagine, più le appendici)

### 1. Introduction (6 pagine)

- 1.1 A Room That Stores Sketches, Not Meshes
- 1.2 One Edge, Many Headsets: the Question
- 1.3 Contributions
- 1.4 Structure of the Thesis

I contributi sono quattro: un sistema che genera le mesh di una stanza mentre la si guarda e le mostra mentre crescono; dove conviene
generare (visore, Edge o tutti e due) a parità di mesh; un modo per misurare quanti visori regge un Edge, controllato contro un visore
vero; il numero, e come alzarlo senza toccare né il modello né le mesh.

*Da dove*: introduzione dell'articolo, con la domanda nuova.

### 2. Background and Related Work (14 pagine)

- 2.1 Meshes Written as Text: token, strisce di triangoli, cache, speculatore
- 2.2 From a Sketch to a Mesh: MeshPad e MeshInPainting
- 2.3 Light Headsets and Edge Computing: Edge, reti divise tra due dispositivi, modelli sul visore
- 2.4 Many Users, One Server: VR multiutente, server per modelli di testo, servizi 3D
- 2.5 What Is Missing: nessuno trovato che misuri quanti visori regge un Edge che genera mesh con un modello autoregressivo

*Da dove*: articolo; [stato_arte_molti_visori.md](stato_arte_molti_visori.md).
*Manca*: leggere per intero i lavori più vicini (WISP, SplatServe, MuV2, FastServe, Andes, TokenFlow) e la ricerca su Scopus e Google
Scholar, che chiede l'accesso della Sapienza.

### 3. A Room Generated on Demand (12 pagine)

- 3.1 Objects Stored as Sketches
- 3.2 What the Headset Asks for, and When
- 3.3 The Edge Server
- 3.4 Meshes That Grow While They Are Written: primo pezzo dopo circa 0,13 s
- 3.5 Quality of the Meshes: F-score, i modelli a confronto, perché gli schizzi e non le nuvole di punti
- 3.6 How Every Time Is Measured: sessioni con il Quest, orologi, log

*Da dove*: articolo (The System, Fidelity); README, sezione 8.
*Manca*: rimisurare MeshAnything V2 per il confronto tra i modelli. La sua riga nell'articolo è di prima del 20 dicembre, quando il suo
ingresso è stato corretto.

### 4. Where to Generate: Headset, Edge, or Both (14 pagine)

- 4.1 The Same Model on the Headset: processore e GPU del Quest 2, stesse mesh
- 4.2 72 Frames per Second While Generating
- 4.3 The Headset Alone
- 4.4 Encoder on the Edge, Decoder on the Headset
- 4.5 When the Edge Disappears: il visore continua dai token ricevuti
- 4.6 The Edge Generates, the Headset Is the Reserve

*Da dove*: articolo; README, sezioni 9.2, 9.3c, 9.3d, 9.7 e 9.9.
*Manca*: aggiornare il visore da solo. Con la sua GPU la stanza è pronta in 305 s (23 dicembre, con 3 schizzi su 12 già codificati), non
più nei 466 s dell'articolo.

### 5. Filling the Passes of the Decoder (12 pagine)

- 5.1 A Pass Costs Almost the Same Whatever It Carries
- 5.2 Objects That Join and Leave Between Two Passes
- 5.3 The Same Tokens, Alone or Together
- 5.4 One Headset, Twelve Objects: la stanza passa da 213 a 25,5 s sulla GT 1030, da 75 a 3,7 s sulla RTX 3090 (51 dei 75 s
  sono un oggetto solo, il cestino: sul server di prima la sua sequenza non finiva)
- 5.5 Other Models in the Same Passes: MeshPad e MeshAnything V2

*Da dove*: articolo (Where the Time Goes, Filling and showing); README, sezioni 9.3, 9.3b e 9.3e.

### 6. Simulating the Other Headsets (12 pagine), nuovo

- 6.1 What an Edge Sees of a Headset: solo richieste
- 6.2 Visits Recorded with a Real Headset
- 6.3 When an Edge Holds N Headsets: primo pezzo entro 1 s, mesh intera entro 10, per il 95% degli oggetti
- 6.4 Simulated and Real, Side by Side: stessi token per 59 oggetti su 59; mesh dopo 10,3 s contro 10,7 (mediane, GT 1030)
- 6.5 From Minutes to Thousands of Visits: la coda del server calcolata un passaggio alla volta, e controllata contro quella vera
- 6.6 What Is Assumed

*Da dove*: README, sezione 9.3f; [il progetto della simulazione](superpowers/specs/2026-12-28-visori-simulati-design.md).

### 7. How Many Headsets, and How to Serve More (16 pagine), nuovo

- 7.1 What Gives Way First: sull'Edge piccolo non la mesh, ma il primo pezzo
- 7.2 First Step: Objects Take Turns
- 7.3 Second Step: Passes That Fit Their Objects
- 7.4 Third Step: One Mesh for Everyone Who Looks at It: conta quante stanze ci sono, non quante persone
- 7.5 How Many Headsets on Two GPUs
- 7.6 A Real Headset Among Fifty-Nine Simulated Ones: il Quest 2 ha aspettato quanto i simulati, 72 fps

La tabella centrale della tesi, sulla RTX 3090 (primo pezzo entro 1 s, mesh intera entro 10 s, 2 minuti in media in ogni stanza):

| Server | Visori calcolati | Visori misurati |
|---|---|---|
| 8 posti in un passaggio, in ordine di arrivo (la partenza) | 7 | manca |
| 8 posti, a turno | 22 | – |
| 64 posti, a turno | 46 | 40 |
| 32 posti, a turno, passaggi su misura | 78 | **60** |
| lo stesso, con due persone per stanza e una mesh per tutte e due | 156 | manca |

*Da dove*: README, sezioni 9.3f, 9.3g, 9.3h e 9.3i; i progetti [dei turni](superpowers/specs/2026-12-28-turni-design.md) e
[della mesh per tutti](superpowers/specs/2026-12-30-una-mesh-per-tutti-design.md).
*Manca*: la prima e l'ultima riga misurate, con una prova sola sul PC del laboratorio.

### 8. Discussion and Conclusions (7 pagine)

- 8.1 What Limits the Number: la scheda grafica, non la rete né il processore del server
- 8.2 When These Numbers Hold: una stanza da 12 oggetti, visite registrate quasi tutte da una persona, un modello
- 8.3 Conclusions
- 8.4 Future Work: precedenza a ciò che si guarda, il visore che aiuta quando l'Edge è pieno, più Edge

### Appendici

- A. The First Phase: from Point Clouds to Meshes: tre modelli, metodi classici, stima per il visore, MeshAnything V2 e FastMesh sul Quest
- B. Running the Models on the Headset: pacchetto, codice C#, calcolo sulla GPU, controlli
- C. Reproducibility

## Che fine hanno fatto i capitoli di prima

| Prima | Adesso |
|---|---|
| 3 System architecture | 3 |
| 4 Phase 1: point-cloud models | appendice A, con il perché del cambio in 3.5 |
| 5 Sketch-conditioned generation | 2.2, 3.1 e 3.5 |
| 6 Generation on the headset | 4 e appendice B |
| 7 Evaluation: Edge versus headset | 4 |
| non c'erano | 5, 6 e 7 |

## Che cosa manca, in ordine di importanza

1. **La partenza misurata (7.5)**: 8 posti in ordine di arrivo sulla RTX 3090 sono solo calcolati. Con una misura sul PC del
   laboratorio, la frase centrale della tesi confronterebbe due numeri misurati.
2. **Il terzo passo misurato sulla RTX 3090 (7.4)**: è fatto dal 30 dicembre e provato sulla GT 1030; sulla RTX 3090 è solo calcolato. È la
   stessa prova del punto 1 (`bash docker/run.sh --only shared`, circa un'ora). Delle altre due idee della proposta approvata, la
   precedenza a ciò che si guarda ha il suo primo passo in 7.2 (chi non ha ancora niente passa avanti); il visore che aiuta ha il
   meccanismo in 4.5, ma non è mai stato usato con l'Edge pieno.
3. **Le letture del capitolo 2.**
4. **Il visore da solo con la GPU (4.3)**: i dati ci sono, vanno rifatti la tabella e il confronto. Vale anche per l'articolo, che dice
   ancora che la GPU del visore non sarebbe meglio del processore.
5. **MeshAnything V2 rimisurato (3.5)**, con l'ingresso corretto.
6. **70-78 visori** sono calcolati: per misurarli servono prove più lunghe di cinque minuti. Facoltativo.

## In che ordine scriverla

6 e 7 per primi: sono nuovi e i dati sono freschi. Poi 5, 4 e 3, che partono dall'articolo; poi 2; per ultimi 8, 1 e il riassunto.
