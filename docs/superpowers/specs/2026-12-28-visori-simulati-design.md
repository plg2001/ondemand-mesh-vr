# Visori simulati: progetto

28 dicembre 2026. La domanda della tesi è: quanti visori può servire un solo Edge che genera mesh, e come si può
aumentare questo numero? Gli altri visori vanno simulati fedelmente: uno resta reale, gli altri n-1 sono simulati e
generano il carico, con i tempi di un visore reale.

Questo progetto riguarda solo lo strumento e la prima misura del limite. Le tre idee per alzarlo (una mesh fatta una
volta per tutti, precedenza a ciò che si guarda, il visore che aiuta quando l'Edge è pieno) vengono dopo.

## Intento

L'Edge vede soltanto richieste HTTP. Un visore simulato è quindi un programma che manda al server vero le stesse
richieste che manderebbe un Quest, negli stessi istanti, con le stesse regole, e legge la mesh che arriva a pezzi. Non
disegna niente: per l'Edge non fa differenza.

## Che cosa fa un visore simulato

Le regole sono quelle dell'app (`PointCloudScene.cs`, `EdgeClient.cs`):

1. chiede un oggetto quando entra nella vista, una volta sola per stanza (la mesh resta in memoria);
2. tiene aperte al massimo le richieste che `/health` dichiara (`max_batch`), le altre aspettano in ordine;
3. chiede la mesh a pezzi (`stream=1`) e la legge mentre nasce;
4. se una richiesta fallisce riprova dopo 10 s, poi 20, 40, fino a 300; non riprova dopo un 504 o un rifiuto (4xx);
5. chiede `/health` ogni 5 s quando non ha richieste aperte;
6. aggiunge a ogni richiesta il ritardo di rete misurato in quella sessione (circa 60 ms tra andata e ritorno).

L'attesa si conta come nell'app: **da quando l'oggetto entra nella vista**, non da quando parte la richiesta. Così un Edge
in affanno non nasconde le attese di chi non è ancora riuscito a chiedere.

## Da dove vengono gli istanti

Dalle sessioni registrate con il Quest vero (`benchmarks/results/quest/`): `ondemand_events.csv` dice quando ogni oggetto
è entrato nella vista. Un **giro** è la sequenza di una sessione, con i suoi oggetti e i suoi secondi. Si usano solo le
sessioni in cui l'app ha chiesto subito quello che si guardava: almeno 10 oggetti, nessuno rimasto più di 5 s senza essere
chiesto. Le altre (server da un oggetto alla volta) hanno istanti falsati dalla coda.

Chi porta il visore si guarda intorno più in fretta quando le mesh arrivano prima: 9-27 s per vedere i 12 oggetti con
la GT 1030, 5-8 s quasi sempre con la RTX 3090. Per questo, se ci sono almeno 3 giri registrati con la stessa GPU
dell'Edge, si usano solo quelli.

Ogni visore simulato passa di stanza in stanza. In ogni stanza ripete un giro, scelto a rotazione, poi ne comincia
un'altra con le mesh dimenticate. All'inizio della misura ognuno è a un punto diverso della sua visita.

## Che cosa resta un'ipotesi

Va detto apertamente, perché non è misurato:

- **quanto si resta in una stanza**: in media 120 s, tra metà e una volta e mezza, cioè un oggetto nuovo ogni 10 s. È un
  ritmo più esigente di quello di un museo: davanti a un quadro ci si ferma in genere 25 s (mediana; Carbon 2017, 225
  visitatori, DOI 10.1177/2041669517694184, che riporta anche i 17 s di Smith e Smith 2001). Si può cambiare, e si calcola
  anche il doppio e la metà;
- **ogni stanza ha i 12 oggetti di `demo_room`**: ogni richiesta viene generata davvero, perché il server non tiene le
  mesh già fatte; gli schizzi però sono già codificati, come oggi all'avvio. È come avere stanze diverse con oggetti di
  pari difficoltà, preparate in anticipo;
- **chi cambia stanza lascia perdere le mesh che non sono ancora arrivate**: la richiesta si chiude e l'Edge la toglie;
- **chi aspetta non rallenta**: gli istanti restano quelli registrati anche quando l'Edge è pieno. Una persona vera forse
  si fermerebbe davanti a un oggetto che non arriva e guarderebbe gli altri più tardi: il carico simulato è, semmai, più
  severo di quello vero;
- **chi è in coda parte nell'ordine di arrivo**: se un visore ha già aperte tutte le richieste permesse, l'app manda per
  prima quella dell'oggetto più vicino al centro della vista. La direzione della testa non è registrata, quindi il
  simulato manda la più vecchia. Conta solo quando un visore solo ha più di `max_batch` oggetti in attesa;
- **il Wi-Fi in comune non è simulato**: ogni visore ha il ritardo di rete registrato, come se fosse solo sul canale. Un
  oggetto sposta circa 1 KB di schizzo in salita e pochi KB di token in discesa: cento visori non arrivano a 1 Mbit/s;
- i giri sono, per quanto si sa, quasi tutti della stessa persona.

## Misure

Per ogni numero di visori: attesa del primo pezzo e della mesh intera (mediana e 95° percentile), oggetti al minuto,
quanti oggetti insieme in un passaggio, attesa in coda. Si contano gli oggetti entrati nella vista durante la finestra di
misura; gli altri visori continuano finché l'ultimo di questi non ha la sua mesh.

All'Edge si chiedono quattro cose, **contate ognuna da sola**: il primo pezzo entro 1 s e la mesh intera entro 10 s (i
limiti di Nielsen già usati nel paper), poi entro 20 e 30 s, perché sulla GT 1030 una mesh impiega circa 10 s già con un
visore solo. **L'Edge regge N visori** per un limite se almeno il 95% degli oggetti ci sta dentro. Contate da sole, dicono
quale cede per prima, cioè dove conviene intervenire.

### Dai minuti alle ore: il calcolo

Una misura dura 5 minuti e con pochi visori contiene poche visite: con due visori sono cinque, e se due cominciano insieme
arrivano 24 oggetti in 11 s e il risultato cambia del tutto. Per una percentuale affidabile servirebbero ore di misura.

Il server però è regolare: un passaggio del decoder dura un tempo che dipende da quanti oggetti porta (misurato a parte l'11
dicembre) e un oggetto richiede sempre gli stessi passaggi. `benchmarks/edge_model.py` calcola la sua coda un passaggio alla
volta, con gli stessi visori simulati e le stesse regole. Vale quanto ritrova: **prima ripete la misura fatta con il server
vero**, stessi visori e stessi istanti, oggetto per oggetto; solo dopo calcola 10 ore di visite, anche con stanze da 60 e da
240 s. Durante le misure altri programmi usano la stessa GPU: il confronto stima di quanto hanno rallentato i passaggi, le
ore si calcolano con i tempi a GPU libera.

## Prova di fedeltà

Prima di aumentare i visori: uno solo, simulato, ripete ciascuna sessione vera registrata su questo PC, sullo stesso
server con le stesse opzioni. Si confrontano, oggetto per oggetto, l'istante in cui la richiesta arriva al server, i token,
il primo pezzo e la mesh intera. Se non coincidono, il simulatore è sbagliato e i numeri con più visori non valgono.

## Visore vero e simulati insieme

`quest.py session wifi|usb --simulated N` (in EdgeControl: Sessione, «Altri visori»): il server parte, i visori simulati
cominciano, e solo dopo si apre l'app sul Quest, che così entra in un Edge già al lavoro. Alla fine le righe dei simulati si
separano da quelle del Quest in un file loro (`simulated_requests.csv`): resoconto, previsioni e tabelle continuano a
leggere solo il visore vero. I simulati si riconoscono dallo `User-Agent` (`sim-headset/03`); il server non li tratta in
modo diverso. Il riepilogo mette vicine le attese del Quest e quelle dei simulati nella stessa sessione, contando solo i
secondi in cui il Quest aspetta, e dice quanti simulati intanto chiedevano oggetti: chi ha già tutta la sua stanza tace, come
farebbe una persona. I simulati non finiscono mai: la sessione finisce quando il Quest ha le sue mesh, e il pannello lo dice.
In queste sessioni il server non misura l'accuratezza (`--no-quality`, lo aggiunge `quest.py`), come nelle misure: 0,1 s di
processore per mesh, con decine di visori, toglierebbe tempo ai passaggi.

Nell'app non cambia niente: nessuna nuova APK.

## Approcci considerati

- **Scelto: richieste vere al server vero, con gli istanti registrati.** Fedele per costruzione dove conta (quello che
  l'Edge riceve), si controlla contro sessioni vere, non chiede altre persone né altri visori.
- **Movimenti della testa di altre persone** (raccolte pubbliche come EyeNavGS): registrati in altre scene, davanti alla
  nostra stanza le persone guarderebbero nel punto sbagliato. Serviranno forse per l'idea della precedenza a ciò che si
  guarda, che ha bisogno di sapere quanto un oggetto è al centro della vista.
- **Solo un modello al computer dell'Edge** (tempi per passaggio misurati, nessuna richiesta vera): in secondi invece che in
  ore, ma da solo va creduto sulla parola. Usato in aggiunta, dopo il confronto con il server vero (sopra); più avanti può
  servire per provare molte politiche prima di scriverle.
- **N copie dell'app Unity**: fedelissime e pesantissime, su questo PC non ne gira più di una.

## Che cosa servirà per le tre idee

- **Una mesh per tutti**: oggi ogni stanza simulata è `demo_room`, contata come una stanza diversa. Per provare questa idea
  servono stanze con schizzi davvero diversi, e un'ipotesi su quanti visori stanno nella stessa: con stanze tutte uguali il
  guadagno sarebbe finto.
- **Precedenza a ciò che si guarda**: serve sapere quanto un oggetto è vicino al centro della vista, istante per istante. Le
  sessioni non lo registrano: va aggiunto all'app (una colonna in più) prima di registrare i prossimi giri.
- **Il visore che aiuta**: servono i tempi della generazione sul visore, già misurati sul Quest 2 (README 9.3c e 9.9).

## Passi

1. `benchmarks/headsets.py`: giri, visore simulato, misura, resoconto; test senza pesi né GPU.
2. Prova di fedeltà sulla GT 1030.
3. Quanti visori regge questo PC (1, 2, 3, 4, …), con il server vero e poi con il calcolo.
4. `quest.py session --simulated N`, resoconto, EdgeControl.
5. Documenti.

La sessione con il Quest indossato è stata fatta lo stesso giorno (README 9.3g); la stessa misura sulla RTX 3090 l'ha
fatta l'utente (README 9.3h): 40 visori con ogni mesh entro 10 s, e 60 il giorno dopo, con 32 posti e i passaggi su
misura. Il 30 dicembre il Quest indossato in mezzo a 59 simulati su quel PC: la mesh più lenta dopo 4,3 s, le stesse
attese dei simulati negli stessi secondi. Per quel PC il motore registra anche passaggi da 16, 32 e 64 righe, altrimenti
con `--batch 32` un gruppo di 9 oggetti costerebbe come uno di 32.
