# SECURITALY Manual Builder 0.4

L’editor locale genera manuali SecurSCAN A5. Per l’installazione su Windows x64 apri **Guida_Manual_Builder.pdf** nella cartella principale. Usa **Securitaly Manual Builder.exe** per configurare il programma e per riaprirlo. L’eseguibile è un avviatore per Python 3.13 o 3.12 a 64 bit, con Tcl/Tk, pip e venv. Non contiene l’interprete Python e non ha una firma digitale.

## Cartelle e aggiornamenti

- Nella cartella principale lascia insieme il programma, la guida, `app` e `data`. Crea un collegamento per l’avvio dal desktop.
- `data/projects` contiene un progetto per cartella. Ogni manuale comprende `manual.json` per i dati del prodotto, `content.md` per i blocchi e `images` per le immagini. Salva periodicamente una copia dell’intera cartella dei progetti in un’altra posizione.
- `data/output` contiene i PDF dimostrativi ed è la cartella proposta per le nuove esportazioni. Il progetto Cell Gate 5 contiene estratti dimostrativi. Prima di distribuire un manuale, verifica contenuti tecnici e pagine iniziali.
- `app` contiene il programma, le risorse e i test. Alla prima configurazione il programma crea `app/.venv` e scarica le dipendenze di `pyproject.toml`. Il registro di installazione è `app/installazione.log`.
- Per aggiornare, estrai lo ZIP in una cartella nuova. Copia i singoli progetti completi e rinomina le copie in caso di omonimia. Conserva la versione precedente finché avrai verificato i manuali. Ogni versione gestisce il proprio ambiente Python.
- Per usare una cartella dati diversa, imposta la variabile d’ambiente `SECURITALY_MANUAL_BUILDER_DATA` sul percorso assoluto che contiene `projects` e `output`.

## Editor a blocchi

Usa **Nuovo** o **Apri** e seleziona la cartella del manuale. Compila i dati di copertina, poi seleziona **Componi il manuale**. Seleziona un elemento nella struttura e scegli il tipo di blocco da aggiungere. L’anteprima PDF si aggiorna dopo una breve pausa nella digitazione.

| Blocco | Uso |
| --- | --- |
| Sezione, sottosezione, terzo livello | Digita il titolo senza numeri. Rispetta l’ordine dei livelli. |
| Testo e avvertenza | Usa Ctrl+B per il grassetto e Ctrl+I per il corsivo. |
| Immagini | Scegli fino a tre immagini affiancate e aggiungi le didascalie. |
| Tabella | Aggiungi righe o colonne. La prima riga è l’intestazione. |
| Elenco | Scrivi una voce per riga e scegli i punti o i numeri. |
| Separatore | Inserisce una linea orizzontale. |

Spostare, duplicare o eliminare un titolo agisce sull’intera sezione. **Annulla ultima operazione** ripristina lo stato precedente all’operazione sulla struttura, comprese le modifiche successive. Il comando **Salva** (Ctrl+S) registra il progetto e conserva in `.bak` la precedente versione dei due file modificabili. Esportare un progetto già salvato conserva queste copie.

L’editor accetta Markdown anche nella modalità avanzata. I titoli usano da uno a tre caratteri `#`. Le immagini PNG, JPG, BMP, TIFF o WebP devono essere locali al progetto. Il formato non supporta celle unite, immagini dentro tabelle, SVG o HTML libero. Mantieni le immagini su un paragrafo separato.

## PDF e modello

Il modello è in `src/securitaly_manual_builder/resources/templates/default`. Il file `fixed_pages.pdf` contiene le pagine aziendali e i due modelli azzurri per gli appunti. Il sommario deriva dai titoli. Prima del retro, il programma aggiunge da zero a tre pagine per ottenere un totale divisibile per quattro, copertine comprese. Per stampare il PDF in ordine di lettura come opuscolo, seleziona la modalità libretto del programma di stampa.

## Manutenzione tecnica

L’avviatore cerca un interprete compatibile e apre `app/avvio.pyw`. La configurazione è completata solo dopo la verifica delle dipendenze. Ai successivi avvii, se ambiente, interprete e configurazione sono invariati, l’editor funziona offline. In caso di installazione interrotta, premi **Riprova**. Se il problema persiste, chiedi all’assistenza IT di verificare il registro.

Per eseguire i test da PowerShell, apri la cartella `app` dopo la configurazione.

```powershell
$env:PYTHONPATH = (Resolve-Path .\src).Path
.\.venv\Scripts\python.exe -m unittest discover -s tests\unit -v
.\.venv\Scripts\python.exe .\tests\integration\gui_smoke.py
.\.venv\Scripts\python.exe -m securitaly_manual_builder.cli ..\data\projects\esempio -o ..\data\output\prova.pdf
```

Il test di integrazione apre una finestra e opera su una copia temporanea del progetto dimostrativo. Per un ambiente di sviluppo separato puoi installare il pacchetto da `app` con `python -m pip install -r requirements.txt`.

Per ricompilare l’avviatore con MinGW-w64 a 64 bit, esegui questi comandi dalla cartella `app/windows` in un ambiente dotato di GCC e windres.

```powershell
windres launcher.rc -O coff -o launcher.o
gcc -O2 -mwindows launcher.c launcher.o -ladvapi32 -lshell32 -luser32 -o "..\..\Securitaly Manual Builder.exe"
```
