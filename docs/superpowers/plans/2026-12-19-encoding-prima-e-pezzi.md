# Encoding prima della stanza e mesh che crescono, per tutti i modelli: piano

**Richiesta (19 dicembre):** con l'Edge, ogni modello (schizzi o nuvole di punti) deve codificare gli oggetti prima che si
apra la stanza, in modo visibile nel pannello, come fa già MeshInPainting con `--batch`. Inoltre anche con i modelli a
punti l'oggetto deve crescere pezzo per pezzo, come con MeshPad e MeshInPainting.

## Decisioni

- **L'encoder gira una volta per oggetto** e il risultato si tiene in RAM (circa 1-3 MB). Al via il server prepara gli
  oggetti di `scene.json`, in sottofondo (solo quelli di `--objects`, se dato); le richieste passano davanti. `/health`:
  `preparing`, `preparing_total`, `encode_mean_s`, e in più `preparing_text`, la riga del pannello (la scrive il server:
  cambia da modello a modello).
- **Nessuna copia del codice originale**: di ogni rete si avvolgono i metodi che dipendono solo dall'oggetto
  (`MeshModelWrapper.encoder_calls`); con l'oggetto già noto restituiscono il risultato tenuto (`mesh_wrappers/kept.py`).
- **`--encode-on-request`**: l'encoder gira a ogni richiesta, come prima. Serve a misurare la codifica: senza, nel log
  `encoder_ms` è 0 per gli oggetti della scena. Lo usano gli script di misura che leggono quel tempo.
- **Token mentre nascono** (`mesh_wrappers/pieces.py`): i quattro modelli che usano `transformers` si seguono dal criterio
  di arresto, che a ogni passo riceve la sequenza intera (lo `streamer` vede un token su tre quando c'è lo speculator).
  TreeMeshGPT ha un ciclo suo: si segue da `check_duplicate`, che riceve tutti i triangoli fatti finora, e i suoi
  triangoli viaggiano come strisce da tre vertici.
- **FastMesh** genera prima tutti i vertici e trova le facce in un passo solo alla fine: cresce vertice per vertice,
  come puntini, poi arriva la mesh intera. Le facce una alla volta sarebbero un'animazione finta.
- **Protocollo** (`stream=1`, ora anche con `format=xyz`): prima riga `{"start": {"pieces": "strips"|"vertices", "centre",
  "scale"}}`, cioè dove vanno i pezzi nel sistema dell'oggetto (FastMesh e TreeMeshGPT generano in un'altra scala); la riga
  finale ha `glb` (base64) quando la mesh finita non è fatta dei triangoli dei token (FastMesh). Le app di prima non
  chiedono lo streaming per i punti: restano compatibili.
- **Sul visore da solo** crescono anche MeshAnything V2, FastMesh e MeshPad: usano gli stessi decodificatori.

## Da controllare

- Stessa mesh con e senza codifica tenuta, con e senza streaming (pesi veri, GT 1030).
- La mesh finita nell'app è quella del `.glb` del server; i pezzi sono al loro posto già prima della fine.
- Chi guarda se ne va a metà: la generazione si ferma. Limite di tempo a metà: i pezzi restano, segnati incompleti.
- Un oggetto che non si riesce a codificare non blocca l'avvio.
- Server di prima con l'app nuova (PC remoto non aggiornato) e server nuovo con l'app di prima.
