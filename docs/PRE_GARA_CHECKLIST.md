# Checklist pre-gara

**Stato della consegna:** software compilato e testato in simulazione; nessuna prova fisica certificata. Le caselle seguenti non sono già approvate. Non avviare sul robot con TODO irrisolti.

## Documenti e conformità

- [ ] Regolamento PDF e chiarimenti validi per la gara confrontati con la bozza del 2026-09-08.
- [ ] Entrambe le revisioni degli schemi Kirby disponibili e confrontate; pinout verificato.
- [ ] D2 lasciato invariato oppure modifica eseguita soltanto su istruzioni esplicite, con verifica elettrica.
- [ ] Robot ≤25 cm, maniglia, nessuna visione sopra i muri, laser classe ammessa.
- [ ] Un solo pulsante binario visibile e al massimo un interruttore aggiuntivo di taglio.
- [ ] Una sola Identification Light dedicata, visibile e non confondibile con LED di servizio.
- [ ] Kit ≥1,5 cm per dimensione e ≥3,375 cm³, stabili dopo la caduta e visibili all'arbitro.
- [ ] Sorgenti, Credits, licenze, BOM/TDP/poster/video preparati secondo i requisiti della gara; nessuna dichiarazione di lavoro esterno omessa.

## Alimentazione e sicurezza

- [ ] Taglio fisico spegne Mega e motori ma lascia alimentato il Pi; assenza di retroalimentazione USB verificata.
- [ ] Tensioni, masse, fusibili, corrente e autonomia misurati; UART eventualmente adattata 5 V/3,3 V.
- [ ] Servo e motori non destabilizzano il Pi durante carico/stallo.
- [ ] PWM/DIR, SF e feedback corrente corretti; stop da fault e watchdog provati.
- [ ] Bus I2C bloccato/timeout non consente continuazione dei motori; recupero fisico verificato.
- [ ] `free_ram` e latenza massima controllati con tutti i sensori reali e durante restore.

## Calibrazione e software

- [ ] Configurazioni reali senza TODO irrisolti; `reverse_speed_mm_s > 0` calibrato (check pre-run blocca la partenza se `0`); nessuna dimensione/camera/mappa simulata usata come dato hardware.
- [ ] Configurazione EEPROM effettiva registrata e coerente con build e geometria.
- [ ] Python ≥3.11 sul Pi, USB/CSI, seriale e permessi del servizio provati sul sistema target.
- [ ] Tutti i test Python/native e build firmware rieseguiti; report conservato.
- [ ] Svolte, centraggio e odometria su 280 mm misurati con margini sul caso peggiore.
- [ ] Nero evitato prima di oltre metà footprint; retreat sicuro soltanto con velocità e spazio posteriore verificati.
- [ ] Blu: almeno 5 s consecutivi fermi, anche dopo stop/reboot sulla stessa tile.
- [ ] Rampe, scale, dossi e ostacoli verificati; livello aggiornato solo per transizioni realmente completate.
- [ ] Rientro su cammino attraversato e luce fissa ≥5 s esclusivamente sulla start.

## Vittime

- [ ] Smiley nei tre stati, rotazioni, scale e angoli reali riconosciuti su stampe regolamentari.
- [ ] Cinque zone cognitive contate separatamente anche con colori adiacenti identici.
- [ ] Somme diverse da 0/1/2, falsi simboli, occlusioni, ombre e flash non attivano la luce.
- [ ] Tre frame coerenti acquisiti da robot fermo; colore USB/CSI verificato.
- [ ] Distanza robot/vittima e caduta kit realmente ≤15 cm; mapping camera/dispenser corretto.
- [ ] Blink 500/500 per 5 s completato prima dei kit: harmed 2, stable 1, unharmed 0.
- [ ] Kit incerto non ripetuto automaticamente; inventario conservativo verificato.

## LoP e persistenza

- [ ] Procedura fisica comunicata all'arbitro prima della run; nessun SSH o comando remoto previsto durante la run.
- [ ] Ricollocazione sull'ultimo checkpoint/start, nei quattro orientamenti, provata.
- [ ] Checkpoint simmetrico: testato passo sicuro di disambiguazione post-pulsante (`_disambiguate`) e fallback conservativo su casi irrisolvibili; dichiarare all'arbitro la procedura fisica (solo pulsante + interruttore).
- [ ] Restore completo, CRC/sessione/chunk e nuovo BOOT durante restore provati.
- [ ] Nessuna azione prima di READY, orientamento valido e pulsante fisico.
- [ ] Mappa completa, nere, premi e kit conservati; post-checkpoint riconfermato senza duplicazioni.
- [ ] Riavvio Pi, perdita seriale e salvataggio corrotto provati; nessuna creazione silenziosa di una nuova run.
- [ ] Istante UTC affidabile e timer mai azzerato da pulsante/LoP; scadenza ferma il robot.

## Prima di ogni run

- [ ] Campo non inserito nel codice o in configurazione; nessun pre-mapping.
- [ ] Stato nuovo preparato nella directory concordata; vecchie run archiviate senza sovrascrittura.
- [ ] Magazzino reale contato, batteria controllata e procedure di recupero confermate.
- [ ] Timer armato all'inizio ufficiale del gioco/calibrazione, non al primo movimento.
- [ ] Dopo inizio scoring: nessun cambio codice, programma, parametri o calibrazione.

Accettazione fisica e firma responsabile: da compilare dalla squadra dopo le prove. Questa checklist non costituisce omologazione o garanzia di conformità.
