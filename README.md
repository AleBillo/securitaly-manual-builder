# SECURITALY Manual Builder 0.5.1

Editor locale per creare manuali tecnici SecurSCAN in PDF A5. Compila la copertina, aggiungi i contenuti a blocchi e controlla il risultato nell’anteprima. Il programma gestisce intestazioni, piè di pagina, sommario, numerazione e pagine per gli appunti.

**Novità rispetto alla 0.4** — Un solo file installa l’applicazione, Python 3.13.17 a 64 bit, Tcl/Tk e tutte le librerie necessarie. L’installazione e l’uso quotidiano funzionano offline. Il programma usa la propria copia di Python e lascia invariate le altre installazioni sul PC.

## Installazione su Windows x64

1. Copia sul PC di destinazione **`Installa_Manual_Builder_0.5.1.exe`**. Se hai ricevuto uno ZIP, scegli **Estrai tutto** prima di procedere.
2. Chiudi le versioni precedenti di Manual Builder. Se hai già creato manuali, conserva una copia della loro cartella.
3. Fai doppio clic sul file di installazione e premi **Installa**. Il programma viene installato per l’utente Windows corrente.
4. Attendi la verifica dell’editor e dell’anteprima PDF. Lascia selezionato **Avvia Manual Builder** e premi **Fine**.

L’installer è privo di firma digitale. Se Windows o le regole aziendali ne bloccano l’esecuzione, chiedi all’assistenza IT di verificare il file.

## Avvio quotidiano

Apri **Securitaly Manual Builder** dal desktop o dal menu **Start**. Se la versione 0.5.1 è già installata e i file principali sono presenti, anche un doppio clic sullo stesso installer apre direttamente l’editor.

Usa **Guida** nella barra superiore per consultare `Guida_Manual_Builder_v0.5.1.pdf`. La guida è disponibile anche nel menu **Start → Securitaly**.

> **Per installare il programma su un altro PC** porta con te `Installa_Manual_Builder_0.5.1.exe`. Il collegamento sul desktop e il file interno `Securitaly Manual Builder.exe` funzionano solo con i componenti installati. Per trasferire anche i manuali aggiornati, copia i progetti come descritto sotto.

## Progetti, esportazioni e backup

Apri **Documenti → Securitaly → Manual Builder** in Esplora file.

| Cartella | Contenuto |
| --- | --- |
| `projects` | Una cartella per ogni manuale modificabile. |
| `output` | Destinazione proposta per i PDF. Puoi cambiarla durante l’esportazione. |

Ogni progetto contiene `manual.json` per i dati del prodotto, `content.md` per i blocchi e `images` per le immagini. Per riaprire un manuale, premi **Apri** e seleziona la cartella che contiene questi elementi.

**Salva** (Ctrl+S) registra le modifiche. Quando aggiorni il progetto, i file `manual.json.bak` e `content.md.bak` conservano la versione precedente. Un’esportazione senza modifiche mantiene queste copie. Per proteggere anche le immagini, esegui periodicamente un backup dell’intera cartella `projects`.

### Passaggio dalla 0.4 o trasferimento su un altro PC

1. Sul vecchio PC individua la cartella di origine. Nella 0.4 è `data\projects` dentro la cartella del programma. Dalla 0.5 è `Documenti\Securitaly\Manual Builder\projects`, salvo percorsi personalizzati.
2. Copia l’intera cartella di ciascun prodotto, comprese le immagini. Il solo PDF non contiene il progetto modificabile.
3. Installa la 0.5.1 e incolla le cartelle nella nuova cartella `projects`. Se un nome è già presente, rinomina la copia prima di incollarla.
4. Premi **Apri**, seleziona la cartella copiata e verifica testi, immagini e anteprima prima di archiviare la vecchia versione.

Il Setup include cinque progetti dimostrativi e aggiunge solo le cartelle di esempio mancanti. Le modifiche fatte dopo la distribuzione vanno trasferite separatamente. Se aggiorni dalla 0.5 sullo stesso PC con lo stesso utente e lo stesso percorso dati, i progetti restano disponibili nella loro posizione.

Per personalizzare la posizione dei dati, imposta la variabile d’ambiente utente `SECURITALY_MANUAL_BUILDER_DATA` sul percorso assoluto della cartella che contiene `projects` e `output`, quindi riapri l’applicazione. La modifica del percorso non sposta automaticamente i file esistenti.

## Creare un manuale

1. **Dati del manuale** — Premi **Nuovo**, inserisci il nome del prodotto e compila titolo, modello e revisione. Usa **Scegli immagine** per la copertina e verifica se includere le pagine iniziali standard.
2. **Componi il manuale** — Seleziona un elemento nella struttura a sinistra e usa i pulsanti **+** per aggiungere i blocchi. L’anteprima PDF si aggiorna dopo una breve pausa nella digitazione. Premi **Salva** per conservare le modifiche.
3. **Verifica ed esporta** — Controlla l’impaginazione, premi **Esporta PDF** e scegli la destinazione.

| Blocco | Uso |
| --- | --- |
| Sezione, sottosezione, terzo livello | Digita il titolo senza numeri. Rispetta l’ordine dei livelli. |
| Testo e avvertenza | Seleziona le parole e usa Ctrl+B per il grassetto o Ctrl+I per il corsivo. |
| Immagini | Affianca fino a tre immagini e aggiungi le didascalie. |
| Tabella | Aggiungi righe o colonne. La prima riga è l’intestazione. |
| Elenco | Scrivi una voce per riga e scegli l’elenco puntato o numerato. |
| Separatore | Inserisce una linea orizzontale. |

Spostare, duplicare o eliminare un titolo agisce sull’intera sezione. **Annulla ultima operazione** ripristina lo stato precedente all’operazione sulla struttura. Può annullare anche le modifiche apportate successivamente.

In modalità Markdown avanzata i titoli usano da uno a tre caratteri `#`. Mantieni le immagini in paragrafi separati e usa file locali al progetto in formato PNG, JPG, BMP, TIFF o WebP. L’editor non supporta celle unite, immagini dentro tabelle, SVG o HTML libero.

## Modello PDF e stampa

Il sommario deriva dai titoli. Prima del retro di copertina, il programma aggiunge da zero a tre pagine **NOTE** con fascia e righe azzurre per ottenere un totale divisibile per quattro, copertine comprese. Il PDF è in ordine di lettura. Per stamparlo come opuscolo, seleziona la modalità **Libretto** nel programma di stampa.

Il progetto Cell Gate 5 contiene estratti dimostrativi. Prima di distribuire un manuale, verifica dati tecnici, avvertenze e pagine introduttive.

## Assistenza e manutenzione

| Problema | Cosa fare |
| --- | --- |
| Compare la richiesta di scaricare Python | Controlla il nome del file. Il vecchio avviatore 0.4 cerca Python sul PC. Usa `Installa_Manual_Builder_0.5.1.exe` e poi il nuovo collegamento del menu Start. |
| Il Setup ricomincia a ogni apertura | Verifica che il primo avvio sia arrivato a **Fine** e che l’utente Windows sia lo stesso. Prova il collegamento nel menu Start. Se il problema continua, controlla il registro indicato sotto. |
| Manca un componente o l’editor non parte | Chiudi l’applicazione e scegli **Start → Securitaly → Ripara Manual Builder**. Se il collegamento manca, contatta l’assistenza IT. |
| La verifica di installazione fallisce | Verifica di poter scrivere nella cartella Documenti. Se disponibile, invia all’assistenza IT il file `diagnostica.log`. |

Per trovare il registro, premi **Windows + R** e incolla `%LOCALAPPDATA%\Securitaly\ManualBuilder`. Il file viene scritto quando l’applicazione riesce a registrare un errore.

Per disinstallare, chiudi l’editor e usa **Impostazioni → App → App installate → Securitaly Manual Builder → Disinstalla**. I progetti e i PDF nella cartella Documenti rimangono disponibili.

## Codice sorgente e cartelle tecniche

Premi **Windows + R**, incolla il percorso seguente e premi **Invio**.

```text
%LOCALAPPDATA%\Programs\Securitaly\Manual Builder
```

| Percorso relativo | Funzione |
| --- | --- |
| `Securitaly Manual Builder.exe` | Avviatore dell’editor installato. |
| `app\avvio.pyw` | Avvio dell’editor e verifica dei componenti durante il Setup. |
| `app\src\securitaly_manual_builder\presentation` | Interfaccia grafica e anteprima PDF. |
| `app\src\securitaly_manual_builder\core` | Gestione dei blocchi, impaginazione e generazione PDF. |
| `app\src\securitaly_manual_builder\resources\templates\default` | Modello SecurSCAN, tema, testi iniziali e `fixed_pages.pdf` con le pagine fisse e i modelli per gli appunti. |
| `app\windows` | Sorgenti dell’avviatore e script di creazione del Setup. |
| `app\tests` | Test unitari e di integrazione. |
| `runtime` | Python privato, Tcl/Tk, librerie e licenze. |
| `examples\projects` | Copie originali degli esempi usate dal Setup e dai test. |

Lavora su una copia dei sorgenti. Gli aggiornamenti e le riparazioni possono sostituire i file della cartella del programma.

### Test e generazione da PowerShell

Apri una nuova finestra PowerShell. I comandi seguenti usano il Python incluso e gli esempi originali. Il PDF di prova viene scritto nella cartella temporanea dell’utente. Le variabili impostate valgono solo per la sessione corrente.

```powershell
$base = Join-Path $env:LOCALAPPDATA 'Programs\Securitaly\Manual Builder'
Set-Location (Join-Path $base 'app')
$python = Join-Path $base 'runtime\python.exe'
$env:PYTHONPATH = (Resolve-Path .\src).Path
$env:SECURITALY_MANUAL_BUILDER_DATA = Join-Path $base 'examples'
$env:TCL_LIBRARY = Join-Path $base 'runtime\tcl\tcl8.6'
$env:TK_LIBRARY = Join-Path $base 'runtime\tcl\tk8.6'

& $python -B -m unittest discover -s tests\unit -v
& $python -B .\tests\integration\gui_smoke.py
& $python -B -m securitaly_manual_builder.cli ..\examples\projects\esempio -o "$env:TEMP\ManualBuilder-prova.pdf"
```

Il test di integrazione richiede una sessione grafica e lavora su una copia temporanea del progetto dimostrativo.

### Ricompilare l’avviatore e il Setup

Questa sezione riguarda solo lo sviluppo. Per creare una distribuzione, prepara una cartella di lavoro separata con una sottocartella `payload` contenente `app`, `runtime`, `examples`, la guida PDF e l’avviatore. Usa una copia pulita, senza progetti personali, registri, file di disinstallazione, indicatori di installazione o `Ripristino.exe`.

Per ricompilare l’avviatore servono GCC e windres di MinGW-w64 a 64 bit. Per creare il Setup serve NSIS 3.11 con supporto `amd64-unicode`. Esegui i comandi dalla cartella che contiene `payload`.

```powershell
Push-Location .\payload\app\windows
windres launcher.rc -O coff -o launcher.o
gcc -O2 -mwindows launcher.c launcher.o -luser32 -o "..\..\Securitaly Manual Builder.exe"
Remove-Item .\launcher.o
Pop-Location

Copy-Item .\payload\app\windows\setup.nsi, .\payload\app\windows\prep.py -Destination .
New-Item -ItemType Directory -Force .\out | Out-Null
& .\payload\runtime\python.exe -I -B .\prep.py
makensis .\setup.nsi
```

Lo script `prep.py` genera `setup.ico` e `remove.nsh`. NSIS produce `out\Installa_Manual_Builder_0.5.1.exe`. Se cambi versione, aggiorna anche i riferimenti alla versione e alla guida nel codice, nelle risorse e nello script NSIS.
