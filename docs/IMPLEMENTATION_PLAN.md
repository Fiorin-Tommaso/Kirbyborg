# Implementation Plan — RoboCupJunior Rescue Maze 2027

## 1. Scopo e criterio di avanzamento

Il progetto realizzerà firmware Arduino Mega 2560, software Raspberry Pi, protocollo seriale, simulatore e documentazione per un robot autonomo Rescue Maze 2027.

L'avanzamento avviene per milestone **M0–M7**. Ogni milestone si chiude soltanto con:

1. deliverable completi o limiti esplicitamente documentati;
2. test automatici eseguiti e risultati registrati;
3. elenco delle prove da fare sul robot reale;
4. nessuna trasformazione di un `TODO_...` in un presunto dato hardware.

Su richiesta dell'utente lo sviluppo prosegue attraverso tutte le milestone, senza arresti per approvazione fra M1 e M7. Codice e identificatori sono in inglese; la documentazione è in italiano.

## 2. Baseline e vincoli

- Regolamento disponibile: bozza 2027 aggiornata al 2026-09-08; il PDF prevale su ogni sintesi.
- Schemi PCB non disponibili in M0: il pinout è preliminare e non autorizza prove di movimento.
- Mega: tempo reale, riflessi di sicurezza e primitive non bloccanti; 8 KB SRAM, watchdog e controllo almeno 100 Hz.
- Raspberry Pi: stato autorevole, mappa multilivello, esplorazione, visione, persistenza e timer.
- Python target **≥3.11** sul Pi; PlatformIO target `megaatmega2560` e ambiente `native` per la logica pura.
- USB come ipotesi seriale; UART soltanto con level shifting verificato.
- Nessun pin per `D2` fino a indicazione esplicita; il suo livello elettrico è attivo basso secondo NXP.
- Nessun layout o dato del campo incorporato nel software.
- Tutte le calibrazioni in configurazione/EEPROM, nessuna modifica durante la scoring run.

## 3. Architettura prevista

### 3.1 Firmware Mega

Moduli driver separati per `MotorDriver`, `I2CMux`, `ToFArray`, `FloorColor`, `Imu`, `KitDispenser`, `IdentificationLight`, `Button` e power switch. Sopra di essi: heading PID, centraggio, macchine a stati per tile/rotazioni, comportamenti per rampe/scale/dossi, riflesso nero e attesa blu.

Il loop cooperativo non userà `delay()` bloccanti. Le operazioni I2C e ToF avranno budget temporali, timeout e recupero; il mancato heartbeat dal Pi fermerà i motori. La stessa porta seriale sarà riservata al protocollo, inclusi i messaggi `LOG`.

### 3.2 Raspberry Pi

Pacchetto `rescue` con collegamento asincrono, macchina a stati della run, mappa, localizzazione, esplorazione, missioni vittima, scoring, persistenza, logging JSONL e CLI. OpenCV gestirà acquisizione e classificazione con esito esplicito di rigetto.

Il tempo di gioco includerà la calibrazione e sarà persistito; il primo `BUTTON_PRESSED` avvia il movimento, non azzera il tempo.

### 3.3 Protocollo

Unica sorgente `shared/protocol.yaml`, da cui generare C++ e Python. Framing COBS, CRC16, sequenza, ACK/retry, handshake di versione, heartbeat e parser incrementale non bloccante. La dimensione massima sarà fissata dopo il budget SRAM e applicata in entrambe le implementazioni.

`RESTORE_BEGIN/CHUNK/END` avrà identificativo di sessione, ordine/controlli sui chunk e commit atomico del mirror. Un trasferimento interrotto o corrotto non potrà abilitare il movimento.

### 3.4 Mappa e ripristino

Il Pi conserverà celle `(x,y,z)`, muri, pavimento, features, vittime, contatori e confidenza. Snapshot atomici tramite file temporaneo, flush/fsync e replace; eventi nero/blu e checkpoint saranno persistiti immediatamente.

Dopo LoP:

1. `BOOT` inatteso porta la run a `LOP_WAIT` e il Mega resta fermo;
2. il Pi seleziona l'ultimo checkpoint e marca `unverified` le conoscenze successive non affidabili;
3. invia restore completo e attende `READY`;
4. stima l'orientamento confrontando i lati ToF disponibili con le quattro rotazioni;
5. attende il solo pulsante previsto;
6. riprende senza duplicare premi.

Se più orientamenti sono compatibili, sarà scelta solo una disambiguazione sicura in tutte le ipotesi. Il mirror Mega potrà essere completo, locale o limitato alle bitmap di sicurezza a seconda del budget SRAM; il restore completo del protocollo resterà comunque implementato e testato.

## 4. Milestone

### M0 — Analisi e baseline

**Deliverable**

- Inventario degli allegati e analisi del regolamento.
- `docs/hardware/PINOUT.md` con certezza e placeholder.
- `docs/RULES_SUMMARY.md`.
- `docs/IMPLEMENTATION_PLAN.md` e `docs/OPEN_QUESTIONS.md`.

**Test/verifiche**

- Controllo dei riferimenti alle sezioni del PDF e dei valori di scoring.
- Verifica `D2` sul datasheet NXP.
- Controllo che nessun pin ignoto sia assegnato.

**Criterio di uscita**

Documenti presenti e incertezze esplicite. Il confronto degli schemi resta bloccato fino alla consegna dei PDF; non blocca lo sviluppo `native`.

### M1 — Scheletro e protocollo

**Deliverable**

- Struttura completa delle directory, README, PlatformIO e `pyproject.toml`.
- `protocol.yaml`, generatore C++/Python e `docs/PROTOCOL.md`.
- COBS, CRC16, codec, parser incrementale, sequenze, ACK/retry e handshake.
- Configurazione iniziale con tutti i `TODO_...` noti; `pins.h` generato solo dalla tabella disponibile.
- `docs/ARCHITECTURE.md` e baseline del budget SRAM.

**Test**

- Vettori CRC/COBS condivisi C++ e Python.
- Frame frammentati, concatenati, tronchi, corrotti, duplicati e fuori sequenza.
- Generazione riproducibile: nessuna modifica manuale ai file generati.
- Build `native` e build Mega senza abilitare hardware ignoto.

**Prove sul robot**

Nessun movimento. Solo handshake e heartbeat dopo verifica del collegamento seriale.

### M2 — Driver e bring-up

**Deliverable**

- Driver richiesti e wrapper `I2CMux` con backend libreria/manuale intercambiabile.
- Cache del canale mux, un oggetto per sensore e tabella canali centralizzata.
- Sketch `tools/` per scan I2C, singoli sensori, motori, servo e LED.
- Timeout/recupero I2C, watchdog, free RAM e report `avr-size`.

**Test**

- Unit test della logica pura: classificatore colore, debounce, macchine a stati e conversioni.
- Fault injection su timeout e letture non valide.
- Verifica che nessun percorso usi `delay()` bloccante nel loop operativo.

**Prove sul robot**

- Continuità e pinout con alimentazione motori disinserita.
- Scan di ogni canale e confronto indirizzi con la configurazione.
- Test motori a ruote sollevate, poi a bassa velocità; fault e stop.
- Test servo/LED/pulsante separatamente, senza usare `D2` non configurato.

### M3 — Movimento e sicurezza locale

**Deliverable**

- `move_one_tile`, `turn_90`, heading PID e centraggio come state machine.
- Riconoscimento/gestione rampe, scale, dossi, stallo, nero e blu.
- Interfaccia odometrica con implementazione senza encoder e possibile estensione encoder.
- Configurazione calibrabile in EEPROM e documentazione di calibrazione.

**Test**

- Simulazione delle transizioni e dei timeout.
- Test di isteresi colore, sosta blu ≥5 secondi e riflesso nero prima della soglia di visita.
- Verifica fail-safe su perdita heartbeat e fault motore.

**Prove sul robot**

- Campo noto di prova usato solo per validazione, mai come dato della run.
- Misure di frenata, deriva, svolta, distanza tile e corrente di stallo.
- Rampe/scale/dossi a velocità prudente; nero/blu con arresto supervisionato.

### M4 — Mappa, persistenza, LoP e simulatore

**Deliverable**

- Mappa multilivello e pose a tile.
- Persistenza atomica, run state `IDLE → ARMED → RUNNING → (LOP_WAIT → RESTORING → RUNNING)* → ENDED`.
- Restore completo, mirror compatto e ri-orientamento.
- `docs/LOP_RESTORE.md`, systemd con ripresa da disco e log JSONL.
- Campo simulato e Mega virtuale sullo stesso protocollo, con rumore, LoP e reboot anche durante i chunk.

**Test**

- LoP in ogni fase del movimento e del restore; chunk persi/corrotti e reboot ripetuti.
- Checkpoint assente/presente, heading univoco/ambiguo e nessuna partenza prima di `READY` + pulsante.
- Conservazione di mappa e premi, `unverified` post-checkpoint, timer non azzerato.
- Riavvio del Pi e ripresa best effort da `state/`.

**Prove sul robot**

- Procedura dichiarabile all'arbitro usando solo pulsante e interruttore.
- Quattro orientamenti sullo stesso checkpoint e casi simmetrici.
- Taglio di Mega+motori con Pi attivo; nessun comando SSH durante la run.

### M5 — Esplorazione, strategia e scoring

**Deliverable**

- Frontier exploration su grafo multilivello con A*/Dijkstra, costi, rischio e divieto nere.
- Classificazione lineare/flottante con wall-follower sinistro/destro e nere virtuali.
- Gestione blu, Dangerous Zone opzionale, missioni vittima/kit e magazzino.
- Return-home con deadline dinamica, exit bonus e scoring completo.

**Test**

- Figure/casi del regolamento per lineare/flottante e cambio dovuto alle nere.
- Esempio cognitive `0+2−1−2+1=0`, punteggi, non duplicazione, penalità e minimo zero.
- Campi casuali: esplorazione completa raggiungibile senza entrare in nere.
- Deadline con ritardi, LoP, percorsi multilivello e impossibilità di rientro.
- Sequenza harmed/stable/unharmed e kit corretti senza premi duplicati.

**Prove sul robot**

- Confronto fra score stimato e foglio arbitro su scenari di prova.
- Rientro con margini misurati e Identification Light fissa almeno 5 secondi solo sulla start.

### M6 — Visione

**Deliverable**

- Acquisizione CSI/USB configurabile e calibrazione pre-run.
- Smiley ruotabili con classificazione della bocca e stato di salute.
- Cognitive target con campionamento radiale delle cinque zone e somma separata.
- Rigetto di colori/simboli/somme non validi, confidenza e stima distanza con ToF.
- Generatore di immagini sintetiche e dataset di test documentato.

**Test**

- Rotazioni, scala, prospettiva, occlusioni parziali, luce variabile e flash.
- Anelli adiacenti uguali, tutti i totali validi e falsi con somma diversa da 0/1/2.
- Misura di falsi positivi: nessuna Identification Light per candidati `unknown/rejected`.
- Test end-to-end fermo entro 15 cm, blink 500/500 per 5 secondi e kit.

**Prove sul robot**

- Campioni stampati secondo il regolamento sui muri reali, diverse luci e angoli.
- Verifica che camere e supporti non vedano oltre i muri e restino entro 25 cm di altezza.

### M7 — Integrazione e preparazione gara

**Deliverable**

- Integrazione completa e test hardware-in-the-loop.
- `docs/TESTING.md`, `docs/PRE_GARA_CHECKLIST.md`, README e Credits finali.
- Pulizia dei TODO risolti, report SRAM, riproducibilità build e archivio sorgenti consegnabile.

**Test**

- Run simulate e reali ripetute da 8 minuti, con LoP, rientro e restart servizi.
- Regressioni complete `native`, Python, protocollo, simulatore e visione.
- Ispezione: altezza, maniglia, un pulsante, un taglio, luce dedicata, laser e assenza pre-mapping.
- Verifica BOM/TDP/poster/video e licenze secondo la documentazione di gara.

**Prove sul robot**

- Checklist pre-gara completa e procedura LoP comunicata all'arbitro.
- Test su campo con muri modificati e tile colorate randomizzate, senza fornire dati al robot.

## 5. Strategia di verifica trasversale

- **Una sola sorgente di verità** per protocollo, mapping sensori e scoring.
- **Test deterministici** con seed registrati per simulazione e immagini sintetiche.
- **Safety first**: nero, stallo, heartbeat e watchdog non dipendono dal Pi.
- **Persistenza immediata** per eventi che influenzano LoP o punteggio.
- **Nessun hardware implicito**: una configurazione non verificata disabilita il relativo percorso reale, non i test simulati.
- **Log riproducibili**: versione firmware/protocollo, boot counter, run ID, eventi e timestamp.

## 6. Limiti attuali

La consegna comprende gli artefatti software M0–M7: firmware operativo e sei firmware di banco, applicazione Pi, protocollo generato, mappa multilivello, esplorazione, ledger, restore, visione, dataset, servizio, test e documentazione. I risultati effettivamente eseguiti sono in `TESTING.md`; le sezioni sopra indicano anche i criteri di accettazione fisica, non prove già superate.

La netlist e il confronto degli schemi restano bloccati dai due PDF mancanti. Non sono stati eseguiti caricamenti sul robot, HIL, prove fisiche da otto minuti, validazione systemd/Python ≥3.11 sul Pi o misure su camere reali. D2 e tutti i pin ignoti restano non assegnati. Rampa/scale/dosso e odometria richiedono calibrazione; il dispenser ha solo backend lato 0 e gli encoder solo interfaccia. In checkpoint simmetrici si resta fermi anziché indovinare l'heading. La chiusura software non costituisce idoneità alla gara.
