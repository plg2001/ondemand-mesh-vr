# Prova sul Quest di Claudia (mercoledì 16 dicembre)

## Prima di mercoledì

- **Modalità sviluppatore sul suo visore.** Senza, non si può installare l'app. Si attiva dall'app Meta Horizon sul
  telefono collegato al visore (impostazioni del visore, «Modalità sviluppatore») e richiede un account sviluppatore
  Meta. È la cosa da chiederle subito.
- **Quale Quest ha** (2, 3 o 3S). L'app li prevede tutti, ma è stata provata solo su Quest 2.
- Portare un **cavo USB per dati**.

## Mercoledì, su questo PC

1. Aprire `EdgeControl.exe`, collegare il visore col cavo, nel visore accettare «Consenti debug USB».
2. Pagina **Visore** → **Prepara il visore**: installa l'app e copia i quattro modelli (circa 6 GB, qualche minuto).
3. Pagina **Sessione**: scrivere l'**Etichetta** (per esempio «Claudia, Quest 3»), scegliere dove gira il modello e
   quale, **Avvia sessione**, guardare gli oggetti, **Termina e salva**.
4. Pagina **Risultati** → **Esporta misure**: apre `benchmarks/results/misure.csv` in Excel, una riga per oggetto con
   etichetta, visore, modello, CPU/GPU, secondi, token, triangoli, F-score e fps.

L'etichetta resta scritta finché non la si cambia: cambiarla quando cambia la prova. Se è sbagliata, in Risultati
si seleziona la sessione e si preme **Etichetta…**.

## Durante la sessione (visto il 11 dicembre sul Quest 2)

- Appena parte, **indossare il visore** e confermare il confine (Guardian) se lo chiede, poi appoggiarlo rivolto
  verso la stanza e **non spostarlo più**: se lo si sposta il confine torna a chiedere conferma e l'app si ferma.
- **Non premere il tasto Meta** né aprire menu: «Esci» chiude l'app.
- Se compare **«Consentire l'accesso ai dati»** (trasferimento file USB), il cavo si riavvia per un momento: la
  sessione scrive «the cable link dropped» e riprende da sola.
- Se la console scrive «no fps from the app for … s», il visore è in standby o sta chiedendo qualcosa: guardarci.

## Cosa aspettarsi (misurato sul Quest 2, da rimisurare sul suo)

| Prova | Tempo per oggetto |
|---|---|
| MeshInPainting sul visore, CPU | lampada 10 s, sedia 37 s |
| MeshInPainting sul visore, GPU | lampada 52 s, panca 139 s |
| FastMesh sul visore, CPU | 97-342 s (memoria del visore al limite) |
| MeshAnything V2 sul visore | solo la scatola, circa 4 minuti |
| MeshInPainting da punti, sull'Edge | 4-36 s, mesh spesso sbagliate |

Per una prova breve: MeshInPainting o MeshPad, CPU, su scatola, lampada e portatile (oggetti scelti sulla pianta).

## Se qualcosa non va

- **«No headset found»**: cavo solo di ricarica, o modalità sviluppatore spenta.
- **Installazione rifiutata per la firma**: sul visore c'è una copia dell'app compilata altrove; disinstallarla
  dalla libreria e ripetere.
- **Wi-Fi**: le reti dell'università possono isolare i dispositivi. In Sessione scegliere «Cavo USB».

## Se si usa un altro PC

`git pull` non porta l'APK né i modelli per il visore (sono file ignorati). Stanno nella copia su D:
(`unity/OnDemandMeshVR/Builds/OnDemandMeshVR.apk` e `checkpoints/ondevice/`).
