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
7. Pi confronta le quattro rotazioni dei muri del checkpoint usando la **mediana** di campioni ToF freschi (`restore_wait_samples`, soglia `wall_threshold_mm` configurabile) e preferendo i match senza lati `UNKNOWN`. Heading univoco: aggiorna il mirror da fermo (`CONFIG_SET`).
8. **Heading ambiguo dopo LoP (`unknown_heading_policy: auto`):**
   - Il Pi imposta `_restored = True` e attende il solo pulsante fisico (`BUTTON_PRESSED`): **nessuna azione motoria viene eseguita prima del pulsante** (il flag `_button_pending` viene preservato).
   - Dopo `BUTTON_PRESSED`, `Controller._disambiguate()` chiama `safe_disambiguation()` per scegliere una direzione relativa aperta in **tutte** le ipotesi verso una tile già visitata, verificata, allo stesso livello `z`, non nera, non blu, senza ostacoli/rampe/scale.
   - Esegue passo corto in quella direzione, confronta le letture ToF mediane sulla tile adiacente nota, torna al checkpoint (rotazione 180° + passo indietro) e, se l'ipotesi sopravvissuta è univoca, aggiorna `CONFIG_SET` e riprende la run (`RUNNING`).
   - Se nessuna direzione sicura esiste o l'ambiguità permane (es. corridoio simmetrico esteso su entrambi i lati), logga `heading_disambiguation_unsafe` / `heading_disambiguation_ambiguous` e resta fermo in sicurezza (fallback prudente senza indovinare).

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
