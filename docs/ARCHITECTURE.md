# Architettura

## Responsabilità

Il Mega controlla PWM/DIR, sensori, PID, luce, dispenser e arresti locali. Il Pi mantiene lo stato autorevole, decide una sola primitiva fisica alla volta e persiste l'intento prima di inviarla. Un guasto del collegamento non autorizza continuazione autonoma dei motori.

### Firmware

`src/main.cpp` orchestra task cooperativi: sensori ogni 20 ms, controllo ogni 10 ms, telemetria ogni 100 ms, watchdog 1 s. Lettura seriale limitata a 64 byte per giro; scrittura a tranche secondo `availableForWrite()`. Non esistono `delay()` o stampe di debug nella porta operativa: i log sono frame `LOG`.

`drivers/hardware.h` raccoglie classi indipendenti per motori, mux manuale/libreria, sensori, EEPROM, pulsante, interruttore, LED e servo. Selezione mux memorizzata; un oggetto per slot. Un ToF/APDS alla volta per canale; non attivare contemporaneamente indirizzi uguali. Wire usa timeout e re-inizializzazione su timeout. Non è provata la liberazione elettrica di un bus mantenuto basso da un dispositivo: il comportamento sicuro è invalidare/arrestare e richiedere recupero fisico.

`control/motion.h` implementa tile, svolta, retreat, attesa blu, timeout, PID e centraggio. L'odometria temporale deve essere calibrata; non sostituisce encoder. Pitch e accelerazione generano candidati rampa/scale/dosso, non misure assolute della geometria. `behaviors/blue_guard.h` preserva l'obbligo di sosta anche se una primitiva viene fermata; dopo boot su blu la sosta riparte da letture valide. La mancata lettura fresca arresta il movimento.

SF e corrente sono controllati localmente. Il verso DIR e la polarità elettrica devono essere verificati sul carrier. D2 (abilitazione driver, Mega D7) è tenuto basso all'avvio e alzato solo a driver configurato; il Mega lo riabbassa su fault o perdita del collegamento. Servo e LED sono macchine a stati non bloccanti. La calibrazione EEPROM ha magic e CRC16; il contatore boot occupa una regione separata.

### Raspberry Pi

- `codec.py`, `serial_link.py`: parsing incrementale, ACK/ripetizione comandi, completion future creata prima della trasmissione, deduplica frame affidabili, heartbeat.
- `world_map.py`: celle `(x,y,z)`, muri reciproci, pavimenti, features, transizioni, vittime, contatori e confidenza.
- `run_state.py`, `persistence.py`: timer, stato run, intenti, checkpoint, integrità SHA256 e replace atomico con fsync.
- `localization.py`: confronto delle quattro rotazioni e ricerca di una direzione sicura per tutte le ipotesi. Il controller conserva la policy `stop` nei casi ambigui.
- `exploration.py`: Dijkstra nello stato posizione/heading; penalità blu, DZ e conoscenze da riconfermare; riserva per rientro su archi realmente attraversati e luce finale. Anche aperture fra celle già visitate restano frontiere finché attraversate; il ledger aggiorna la classificazione lineare/flottante quando il grafo diventa completo.
- `mission.py`, `scoring.py`: identificazione e kit ordinati, inventario conservativo, ledger senza duplicazioni, stima dei punti.
- `vision/`: acquisizione USB/CSI, classificazione colori, bocca smiley in coordinate delle due pupille, cinque bande cognitive campionate separatamente e rigetto. Rettifica affine di ellissi moderate; il percorso camera richiede tre frame coerenti prima di restituire una vittima.
- `application.py`: event worker separato dal lettore seriale per evitare deadlock; osservazioni solo dopo telemetria fresca e due campioni post-azione. Nessun accesso alla topologia del campo nel percorso reale.
- `simulator.py`: sensori e Mega virtuali, campo casuale, frammentazione e fault injection. Le proprietà del campo sono accessibili solo al simulatore/sensore virtuale.

## SRAM e limiti

Mega ha 8.192 byte SRAM. Mirror attivo 512 byte, staging 512 byte, header 20 byte. Coda TX: sei frame con payload massimo 180 byte, circa 1,1 KB; parser e buffer TX circa 0,6 KB. Il JSON autorevole non viene trattenuto: viene verificato in streaming con CRC32.

La build aggiornata con hardware disabilitato usa 4.178 byte di SRAM statica e 32.288 byte flash; il report e i comandi sono in `TESTING.md`. La memoria residua serve a stack, allocazioni delle librerie, Wire, Servo e temporanei: **non** è tutta disponibile alla mappa. I sensori abilitati possono introdurre allocazioni heap assenti nella build disabilitata. Verificare `free_ram` durante il caso peggiore, non solo `avr-size`.

Limite bitmap: 2.048 celle su tutti i livelli; limite stream: 60.000 byte, inclusi header, bitmap e JSON. Per campi/stati più grandi serve una diversa rappresentazione approvata e testata; il codice attuale rifiuta il restore. Non è presente una finestra locale automatica che nasconda celle nere fuori finestra.

## Garanzie e prove non sostituibili

CRC verifica corruzione accidentale, non autentica il mittente. La seriale è un collegamento locale fidato. Session ID, offset e CRC impediscono commit di chunk obsoleti/incompleti. Coda piena o retry critico esaurito attivano fault e arresto, invece di perdere silenziosamente un evento.

Budget I2C/WCET, protezione motore, frenata prima di metà footprint su nero, correttezza dell'odometria su rampe, caduta dei kit e precisione delle camere richiedono misure sul robot. I test discreti non dimostrano tali proprietà fisiche. Il criterio finale resta la checklist hardware-in-the-loop.
