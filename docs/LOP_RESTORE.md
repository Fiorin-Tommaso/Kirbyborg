# LoP, persistenza e ripartenza

## Stato autorevole

Il Pi salva `live.json` e `checkpoint.json` con schema, SHA256 del JSON canonico e stato completo: run ID, mappa, pose, checkpoint, ledger, inventario, timer, boot counter e intento fisico. Scrittura: file temporaneo nella stessa directory, flush, fsync, replace atomico; su POSIX anche fsync della directory. Un checksum non valido non viene ignorato né trasformato in una run nuova.

Il checkpoint non elimina le osservazioni successive. Un LoP mantiene la mappa completa e marca `unverified` le celle con revisione successiva al checkpoint. Nero, contatori e premi già confermati restano nel ledger; il percorso va riconfermato. Il tempo usa l'istante UTC dell'inizio gioco e il massimo elapsed salvato: non riparte da zero. Correzioni dell'orologio/NTP o assenza di RTC sul Pi devono essere gestite prima della gara.

## Procedura fisica

1. L'arbitro/squadra segue la procedura LoP del regolamento.
2. Il robot viene ricollocato all'ultimo checkpoint o alla start se non ne esiste uno.
3. L'unico interruttore spegne Mega e motori, **non il Pi**. D2 non viene manipolato dal firmware.
4. Riaccensione: Mega invia BOOT affidabile ed è fermo.
5. Pi rileva il nuovo counter, conserva timer/premi/kit e passa a LOP_WAIT.
6. Pi invia lo stato completo con session/offset/CRC; Mega verifica, committa e invia READY.
7. Pi confronta le quattro rotazioni dei muri del checkpoint con letture ToF fresche. Heading univoco: aggiorna il mirror da fermo; heading ambiguo: policy conservativa STOP.
8. Il solo pulsante fisico riprende la run quando heading e restore sono validi. Una pressione ricevuta durante il ri-orientamento viene memorizzata; non servono SSH o altre azioni remote.

In un checkpoint perfettamente simmetrico le letture locali non contengono abbastanza informazione per scegliere un heading. `safe_disambiguation` individua eventuali direzioni sicure in tutte le ipotesi, ma il controller attuale non esegue automaticamente tale manovra: resta fermo. Questo limite va provato e dichiarato prima della gara; non va nascosto con una direzione inventata.

## Interruzioni

- **Reboot durante CHUNK:** nessun READY/movimento; la completion in volo fallisce e il nuovo BOOT avvia un'altra sessione.
- **Frame perso/corrotto:** CRC/COBS lo scartano; ACK/retry ripetono il medesimo comando/evento.
- **Pi interrotto durante un'azione:** l'intento persistito rende la pose incerta; al caricamento si passa a LOP_WAIT e non si ri-esegue automaticamente.
- **Kit dall'esito incerto:** l'inventario viene riservato prima dell'invio e la vittima resta `deployment_uncertain`; non si eroga un secondo kit per sostituire un esito non osservato. Un evento servo non certifica posizione a terra/distanza reale del kit.
- **Link perso senza reboot confermato:** motori fermi; una prosecuzione dalla pose presunta non è sicura. Occorre il normale recupero fisico. La riapertura seriale può resettare il Mega a seconda dell'hardware USB.
- **Mappa troppo grande o salvataggio corrotto:** arresto esplicito; non c'è un fallback che perda ledger/inventario e permetta premi duplicati.

## Servizio e tracciabilità

`raspberry/systemd/rescue.service` usa stato persistente fuori dall'installazione ed esegue restart su errore. Preparazione/calibrazione/arm avvengono prima della run; `new_run` su stato esistente viene rifiutato. La fase ENDED non riparte automaticamente.

`events.jsonl` registra BOOT, LoP, snapshot, restore, pulsante, osservazioni, tile, nero, attesa blu e guasti. `rescue replay LOG` legge gli eventi, non controlla il robot. Log e snapshot non sono un campo pre-mappato: devono provenire dalla stessa run e dal suo run ID.

Convalidare sul banco: taglio Mega+motori con Pi acceso, quattro orientamenti, reboot in ogni chunk, calibrazione bloccata, tempo ancora corretto, nessuna azione prima di READY+pulsante e nessun premio duplicato.
