# Molti visori, pochi Edge: chi l'ha già fatto? (27 dicembre 2026)

Domanda di tesi: **quanti visori può servire un Edge che genera mesh, e come farlo rendere di più?**
Questo documento dice quali lavori ci si avvicinano, quanto, e cosa resta libero.

## Verdetto

**Non è stato trovato nessun lavoro che studi quanti visori può servire un Edge che genera mesh con un modello
autoregressivo.** Le singole idee invece esistono quasi tutte, in campi vicini: il contributo può essere la combinazione
applicata alle mesh in VR, con le misure, non le singole tecniche.

Frase difendibile: *"To the best of our knowledge, no published work measures how many standalone headsets an Edge can serve
while it generates meshes with an autoregressive model."* Da non scrivere: "nessuno serve la generazione 3D a più utenti"
(lo fa Roblox) e "nessuno misura quanti utenti regge una GPU che produce scene 3D" (lo fa SplatServe).

## I lavori più vicini

| Lavoro | Cosa ha in comune | Cosa manca | Rischio |
|---|---|---|---|
| [SplatServe](https://github.com/kylevirtuous1211/SplatServe) (codice su GitHub, nov-dic 2026; nessun articolo trovato) | utenti per GPU con un limite di attesa (95% entro 1 s), CUDA graph, migrazione, subentro se il server cade | ricostruisce Gaussiane dal video di ognuno: niente mesh, niente modello autoregressivo di mesh, niente visori, niente contenuti condivisi; il client disegna soltanto | **alto** |
| [WISP](https://arxiv.org/abs/2601.11652) (POMACS 2026) | dispositivi per server come misura; i dispositivi calcolano una parte | solo testo | **alto** come metodo |
| Roblox Cube 3D ([articolo](https://arxiv.org/abs/2503.15475), [velocità](https://about.roblox.com/newsroom/2025/06/accelerating-ai-inference-roblox-3d-creation), [uso nei giochi](https://devforum.roblox.com/t/early-access-introducing-in-experience-4d-functional-objects-and-enhanced-3d-generation/4050893)) | modello autoregressivo, CUDA graph e cache KV (31 -> 4 s su H100), oggetti generati visibili a tutti i giocatori | i token sono una forma latente: la mesh esce solo alla fine; nessun numero di utenti per GPU, niente visori né Edge nelle pagine lette | **medio** |
| [Privatar](https://arxiv.org/abs/2604.17476) (MLSys 2026) | VR multiutente, visore e PC si dividono una rete neurale | decodifica volti di avatar; gli utenti contati sono gli avatar in scena, da ricontrollare nel testo | medio |
| [BALANCE](https://arxiv.org/abs/2608.05926) (preprint 2026) | un Edge, massimo numero di utenti serviti | solo testo, i dispositivi non calcolano | medio |
| [Say It, See It](https://arxiv.org/abs/2508.12498) (workshop ISMAR 2025) | Quest 3 + Edge che genera oggetti 3D (tre RTX 3090) | un utente alla volta, 18-74 s a oggetto | basso |
| [Social Conjuring](https://arxiv.org/abs/2410.00274) (2024) | più persone creano insieme un mondo 3D | coppie di utenti, nessuna misura di carico | basso |
| [Mesh RAG](https://arxiv.org/abs/2511.16807) (2025) | più sequenze di mesh nello stesso gruppo | parti di un solo oggetto, nessuno entra o esce a metà | basso |
| [Reflex](https://arxiv.org/abs/2612.05223), [WorldCast](https://arxiv.org/abs/2610.12412) (2026) | molte sessioni o giocatori con modelli generativi | generano video, non geometria | basso |

## Il problema è riconosciuto

- **VR multiutente**: [MUVR](https://cse.buffalo.edu/faculty/tkosar/cse710_spring20/li-sec18.pdf) (SEC 2018, 4 utenti),
  [Firefly](https://www.usenix.org/conference/atc20/presentation/liu-xing) (USENIX ATC 2020, 15 utenti),
  [MuV2](https://par.nsf.gov/servlets/purl/10633047) (MobiCom 2024, oltre 30 utenti; senza condivisione la GPU è al 95% con 8).
  Contenuti già pronti, disegnati o trasmessi.
- **Edge e XR**: la tesi di dottorato di Jin Heo,
  [Adaptively Serving XR Workloads from Resource-constrained Edge](https://repository.gatech.edu/entities/publication/a5a27555-9432-43a2-9584-b14e2ad9a4fc)
  (Georgia Tech): risorse limitate dell'Edge come ostacolo all'XR multiutente. Percezione e disegno, non generazione (dai
  riassunti: il testo completo non era accessibile).
- **Generazione 3D e XR**: la rassegna [When Generative AI Meets Extended Reality](https://arxiv.org/abs/2601.15308) (IEEE Internet
  Computing) mette tra i problemi aperti la latenza e le risorse contese, anche sull'Edge.
- **Mesh autoregressive**: [FlashMesh](https://arxiv.org/abs/2511.15618) (CVPR 2026) dice che la decodifica lenta ne limita l'uso
  interattivo.
- **Più nodi**: [Beraldi e Proietti Mattia](https://iris.uniroma1.it/handle/11573/1363463) (IEEE TCC 2022), carico passato al nodo
  meno occupato. Riguarda lavori appena arrivati, non quelli già iniziati.

## Cosa resta libero

| Idea | Già fatta da | Libero per noi |
|---|---|---|
| Contare gli utenti per server | WISP, BALANCE, MuV2, SplatServe | farlo per la generazione di mesh verso visori |
| Più richieste nello stesso passaggio | modelli di testo (Orca) | con mesh di utenti diversi: nessuno trovato |
| I dispositivi aiutano il server | WISP (testo), Privatar (avatar) | il visore che genera o finisce mesh a 72 fps |
| Una generazione per tutti | Roblox; video e immagini: Patching, MUVR | misurare quanta capacità fa guadagnare |
| Spostare una generazione iniziata | DiSCo (testo), SplatServe (sessioni) | mesh identica continuata altrove, con meno di 1 KB |
| Mostrare la mesh mentre nasce | ARMesh e VertexRegen, su una macchina sola | inviarla a pezzi a molti visori |
| Precedenza a ciò che si guarda | Instant Reality (oggetti già esistenti) | decidere quale mesh far avanzare |

Un contrasto utile: SplatServe scrive che riunire le richieste **non** fa entrare più utenti, perché la GPU è già piena. Da noi
sì: 12 oggetti sulla RTX 3090 richiedono 22,1 s uno alla volta e 3,7 s con 12 posti. È un risultato specifico di questi modelli.

## Mettere in pausa una generazione per farne cominciare un'altra (28 dicembre)

Il primo passo per alzare il numero di visori (README 9.3g): quando gli oggetti sono più dei posti di un passaggio, chi arriva
prende il posto di un altro, che riprende dopo. **Con il testo si fa già**, con il nome di *preemption* a ogni passaggio
(*iteration-level*):

| Lavoro | Che cosa fa | Che cosa cambia da noi |
|---|---|---|
| [FastServe](https://www.usenix.org/conference/nsdi26/presentation/wu-bingyang) (NSDI 2026, [arXiv 2305.05920](https://arxiv.org/abs/2305.05920)) | interrompe una richiesta tra un passaggio e l'altro, sposta la sua cache KV nella memoria del PC, promuove chi aspetta da troppo; fino a 6,1 volte le richieste di vLLM | punta a finire presto tutte le richieste; nessuno guarda il risultato mentre nasce |
| [Andes](https://arxiv.org/abs/2404.16283) (preprint 2024) | misura la qualità percepita: attesa del primo token e velocità di lettura; interrompe chi è già avanti sulla lettura | il testo già scritto si legge durante la pausa: una mesh a metà no, si vede tutta subito |
| [TokenFlow](https://arxiv.org/abs/2510.02758) (EuroSys 2026) | tante richieste insieme: il primo token arriva l'80% prima (99° percentile), spostando le cache in anticipo | non dichiara quanto a lungo un utente può restare fermo |

**Che cosa resta nostro**: nessuno dei tre parla di mesh, di 3D o di visori, e una ricerca apposita non ha trovato nessuno che metta in
pausa o ordini la generazione di mesh per più visori. La differenza non è la tecnica ma lo scopo: il testo ha una velocità di lettura che
copre le pause, un pezzo di mesh si vede tutto in un colpo. Contano quindi tre cose insieme: il primo pezzo subito, una mesh mai
ferma a lungo, e intera in tempo. Nella tesi la pausa va presentata come tecnica nota, citando almeno FastServe, applicata a un
problema diverso e misurata. Delle tre pubblicazioni sono state lette le pagine web, troncate: **prima di citarle vanno lette per intero**.

## Una mesh sola per chi guarda lo stesso oggetto (30 dicembre)

La seconda cosa che alza il numero di visori (README 9.3i): quando due persone guardano la stessa sedia l'Edge la genera una volta. Chi la
chiede a metà riceve subito i pezzi già fatti, poi segue. **La regola si conosce da tempo**, fuori dalla generazione 3D:

| Lavoro | Che cosa fa | Che cosa cambia da noi |
|---|---|---|
| [Patching](https://doi.org/10.1145/290747.290771) (Hua, Cai, Sheu, ACM Multimedia 1998) | video a richiesta: chi arriva dopo si unisce alla trasmissione già in corso e riceve a parte l'inizio che si è perso, senza aspettare | il video esiste già e scorre a velocità fissa, quindi recuperare l'inizio costa banda; i pezzi di una mesh sono pochi KB e arrivano in un colpo |
| [MUVR](https://cse.buffalo.edu/faculty/tkosar/cse710_spring19/li-sec18.pdf) (Li e Gao, SEC 2018) | VR con più persone: l'Edge tiene le immagini disegnate per una e le riusa per le altre; dichiara oltre il 90% di calcolo in meno | un'immagine va adattata al punto di vista di ognuno, una mesh è la stessa da ogni lato |
| richieste uguali unite in una (*request coalescing*, *single-flight*) nelle reti di distribuzione e nei server di modelli | la prima fa il lavoro, le altre ne aspettano il risultato | chi segue di solito aspetta la fine, da noi vede nascere la mesh. Trovati solo codice e blog, nessuna pubblicazione |

**Che cosa resta nostro**: quanti visori in più porta con la generazione di mesh, misurato. Roblox mostra a tutti l'oggetto generato da uno, ma
non dice quanta capacità ne guadagna. Nella tesi va presentata come tecnica nota, citando Patching e MUVR. Di Patching è stato letto il riassunto, di
MUVR il riassunto e l'introduzione: **prima di citarli vanno letti per intero**.

## Quanto è grande il problema con i nostri numeri

Ipotesi: ogni visore scopre un oggetto nuovo ogni 10 s, stanze diverse, GPU sempre piena, nessun margine.

| Edge | Misurato (12 oggetti insieme) | Visori al massimo |
|---|---|---|
| GT 1030 | 25,5 s | circa 5 |
| RTX 3090 | 3,7 s | circa 30 |

**Misurato il 28 dicembre** (README 9.3f, `stato_progetto.md` §0.34), con visori simulati che ripetono le sessioni vere: la GT 1030 ne
regge **1** con il primo pezzo entro 1 s, 2 con la mesh intera entro 20 s, 3 o 4 entro 30 s. Meno dei 5 stimati, perché gli oggetti
non arrivano uno ogni 10 s ma a ondate: 12 nei primi 9-27 s di una stanza, poi niente. **La RTX 3090**, con 64 posti e gli oggetti a turno, ne regge **40**
con il primo pezzo entro 1 s e la mesh intera entro 10 s, 60 entro 20 s, 80 entro 30 s (README 9.3h, §0.36). Più dei 30 stimati, che erano con 12 posti.
Con i passaggi su misura e 32 posti sono **60 misurati** negli stessi istanti, 78 calcolati su 2000 visite (§0.38). Il Quest vero in mezzo a 59 simulati ha
aspettato come loro, la mesh più lenta dopo 4,3 s (§0.39).

Per 100 visori, con ogni mesh entro 10 s, servono quindi 2 RTX 3090. **Attenzione**: se i visori sono nella stessa stanza e ogni mesh si genera una
volta sola, il limite può sparire. Il problema va posto con stanze o contenuti diversi per ciascuno, Edge piccoli, o modelli più
grandi. Il paper pone già la domanda nelle conclusioni ("one Edge could serve
several headsets at once, and the question is how many").

## Cosa cambia per il paper

Il paper non cita nessuno di questi: da valutare almeno **Roblox Cube 3D** (CUDA graph su un modello 3D autoregressivo, prima di
noi) e **DiSCo** ([arXiv 2502.11417](https://arxiv.org/abs/2502.11417), ACL 2025: generazione spostata tra dispositivo e server mandando i token).

## Come è stata fatta la ricerca

55 ricerche web il 27 dicembre 2026, una in cinese, poi lettura delle fonti più vicine. Temi: l'idea esatta; servire modelli 3D a
molte richieste; mesh autoregressive in gruppo, in streaming, su dispositivo; divisione tra dispositivo ed Edge; VR multiutente;
modelli di testo sull'Edge; mondi generati come video; cache di contenuti generati; priorità per sguardo; subentro dopo un guasto;
visori che si aiutano; tesi; brevetti; prodotti (Roblox, Meta, Qualcomm); lavori che citano MeshAnything V2 e MeshPad; Beraldi.

**Limiti**

- Non è una rassegna sistematica formale: mancano Google Scholar ("citato da"), Scopus, IEEE Xplore e ACM Digital Library.
- Diversi lavori lunghi sono stati letti solo in parte, il resto da riassunti automatici: **prima di citarli vanno letti**.
- Non letti: il poster di Heo su IEEE Xplore, il capitolo Springer
  [Speech-to-3D in Real Time](https://link.springer.com/chapter/10.1007/978-3-032-31421-5_6) (Quest 2; un riassunto dice che il multiutente è lavoro futuro).
- Qualcomm annuncia la generazione di oggetti 3D direttamente sul visore con Snapdragon Reality Elite: nessuna misura trovata.

**Per chiudere la verifica**: con l'accesso della Sapienza, su Scopus e Google Scholar, "citato da" per WISP, MuV2, Say It See It,
MeshAnything V2 e Cube, più la ricerca `("mesh generation" OR "3D generation") AND (edge OR offloading) AND ("multi-user" OR
"concurrent users") AND (VR OR XR OR headset)`.
