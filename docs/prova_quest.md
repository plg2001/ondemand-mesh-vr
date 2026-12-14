# Prova sul Quest 3 di Claudia (mercoledì 16 dicembre)

## Prima di mercoledì: da chiedere a Claudia

- **Modalità sviluppatore sul suo visore**: senza, non si installa niente. App Meta Horizon sul telefono di chi ha
  l'account principale del visore: impostazioni del visore, «Modalità sviluppatore». Può chiedere di registrarsi come
  sviluppatore Meta (gratis, ma va fatto prima).
- **Circa 8 GB liberi** sul visore, e il visore carico.
- Un **cavo USB per dati** (non solo di ricarica): serve in ogni caso, anche con il Wi-Fi.

## Cosa preparare

Servono due cose, una per il PC e una per il visore. «Prepara il visore» da solo non prepara il PC.

1. **PC** (una volta sola): copiare `src` dal disco esterno, aprire `EdgeControl.exe`, pagina **Strumenti**,
   **Prepara / controlla il PC**. Se il PC è già stato preparato, controlla soltanto. Meglio con internet.
   Se si usa il portatile di Pierluca questo passo non serve.
2. **Visore** (una volta sola): collegarlo col cavo, accettare nel visore «Consenti debug USB» («Consenti sempre»), pagina
   **Visore**, **Prepara il visore**. Installa l'app e copia i quattro modelli: circa 6 GB, qualche minuto.

Da lì in poi si fa tutto dalla pagina **Sessione**, come sul Quest 2.

## Le prove, dalla più sicura

Scrivere sempre l'**Etichetta**, per esempio `Claudia, Quest 3`. Modello: MeshInPainting.

| Prova | Dove gira il modello | Opzioni | Sul Quest 2 |
|---|---|---|---|
| 1. Tutto sull'Edge | Server Edge | Wi-Fi, Insieme fino a 8 | 12 mesh in 34 s, 72 fps |
| 2. Encoding sull'Edge, decoding sul visore | Visore da solo | Encoding **Edge**, CPU, fp32 | 11 mesh in 304 s, 72 fps |
| 3. Tutto sul visore | Visore da solo | Encoding **Visore**, CPU, fp32 | attesa di 130 s a scatti, poi 12 mesh in 336 s |

Nelle prove 1 e 2 gli oggetti vanno guardati; nella 3 no («anche senza guardarli»). I tempi dell'Edge sono quelli della
GT 1030: con un'altra scheda cambiano. Sul Quest 3 nessuna prova è ancora stata fatta: i tempi del visore sono da misurare.

Alla fine: **Termina e salva**, poi **Risultati**, **Esporta misure** (`benchmarks/results/misure.csv`, per Excel).

## Durante la sessione

- Appena parte, **indossare il visore** e confermare il confine se lo chiede.
- **Non premere il tasto Meta** né aprire menu: «Esci» chiude l'app.
- Se compare **«Consentire l'accesso ai dati»**, il cavo si riavvia per un momento e la sessione riprende da sola.
- Se la console scrive «no fps from the app for … s», il visore è in standby o sta chiedendo qualcosa: guardarci.

## Se qualcosa non va

- **Il visore non compare**: cavo solo di ricarica, o modalità sviluppatore spenta.
- **Il visore non raggiunge l'Edge**: PC e visore devono essere sulla stessa rete, e la rete del PC deve essere «privata».
  Le reti dell'università spesso isolano i dispositivi. Scegliere **Cavo USB**: non usa nessuna rete.
- **Windows chiede del firewall** per Python: consentire sulle reti private.
- **Installazione rifiutata per la firma**: sul visore c'è una copia dell'app compilata altrove; disinstallarla dalla
  libreria e ripetere.
- **L'app nuova dà problemi**: in `unity/OnDemandMeshVR/Builds/` c'è quella del 14 dicembre mattina,
  `OnDemandMeshVR_14dic_mattina.apk` (senza encoding sull'Edge): rinominarla `OnDemandMeshVR.apk` e installarla.

`git pull` non porta l'APK né i modelli per il visore (sono file ignorati): stanno nella copia sul disco esterno.
