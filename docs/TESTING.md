# Test, risultati e limiti

## Ambiente verificato

Data: 2026-11-13. Windows x64, Python locale 3.9 tramite `py -3`, OpenCV headless/NumPy, pytest e PlatformIO. Il pacchetto distribuito richiede Python ≥3.11 sul Pi: l'esecuzione locale non certifica quella piattaforma. I test C++ native sono stati eseguiti con wrapper GCC/G++ per Zig; su Linux usare GCC/Clang C++17.

Nessun collegamento al robot, nessun upload firmware, installazione di servizio o prova hardware-in-the-loop è stato eseguito.

## Risultati registrati

| Verifica | Esito |
|---|---|
| Suite Python finale | 80 test superati in 55,72 s, inclusi pin verificati, deadline e tutte le 53 PNG del manifest |
| Logica mappa/scoring e visione | 50 test mirati superati |
| Unity native aggiornato | 8 test superati |
| Firmware operativo Mega | Build riuscita: SRAM statica 4.178/8.192 byte, flash 32.288/253.952 byte |
| Sei firmware di banco | Tutte le build riuscite: 1.142 byte SRAM e 14.252 byte flash ciascuna |
| Dataset | 53 immagini sintetiche deterministiche, manifest e rigetto delle due combinazioni false |
| Run CLI 6×6×2, seed 8 | ENDED; 71 celle visitate, 1 nera evitata, nessun ingresso nero, exit completata; score stimato 325, classificazione non provvisoria |

I valori AVR appartengono alla configurazione hardware disabilitata consegnata. Restano 4.014 byte nominali fra stack/heap/buffer dinamici, non 4.014 byte aggiuntivi disponibili per la mappa. Abilitare i sensori cambia il caso peggiore e può aggiungere allocazioni dinamiche. Le ultime build non segnalano warning applicativi sui confronti signed/unsigned corretti.

## Riproduzione

Dalla radice del progetto, con dipendenze installate:

```sh
python shared/generate_protocol.py
python shared/generate_pins.py
PYTHONPATH=raspberry/src python -m pytest raspberry/tests --tb=short
python -m platformio test -d firmware -e native
python -m platformio run -d firmware -e megaatmega2560 -e i2c_scan -e motor_test -e sensor_test -e servo_test -e led_test -e calibration
PYTHONPATH=raspberry/src python -m rescue.cli simulate --seed 8 --width 6 --height 6 --levels 2
```

Su Windows usare `py -3` al posto di `python`. La configurazione native richiede un compilatore C++17 disponibile nel PATH; i wrapper della macchina di sviluppo non fanno parte dell'archivio del progetto. Non usare gli ambienti di banco durante una run operativa. Nessuno dei comandi di build sopra carica firmware.

## Copertura automatica

### Protocollo e mirror

CRC16 `123456789=0x29B1`; COBS con zeri, frammentazione, concatenazione, corruzione, blocchi tronchi e overflow scartato fino al delimitatore. Dimensione massima e generazione C++/Python confrontata direttamente con `protocol.yaml`. Generazione pin soltanto da righe verificate, numeri sintetici di test separati dalla configurazione reale e nessuna assegnazione D2. Restore con CRC32, offset/sessione, staging atomico e nere nel mirror. Perdita di ACK e completion; nessuna seconda esecuzione del LED per recuperare una completion persa. Reboot al secondo chunk: READY non viene anticipato e il restore successivo riparte in una nuova sessione.

### Stato, mappa, esplorazione e missioni

JSON/SHA256 e replace atomico, corruzione rilevata, intenti incerti non ripetuti, mappa multilivello serializzata, checkpoint e ledger conservati. Run casuali 4×4 con seed 1/3/8: visita delle 15 celle non nere, nero evitato e ritorno sulla start. Run 4×4×2 con seed 3: 31 celle non nere e rampa premiata una sola volta. Quattro riavvii indipendenti con heading N/E/S/W e timer conservato. Queste sono prove accelerate del modello discreto, non run fisiche da 480 secondi. La deadline interrompe anche uno step in attesa di completion e invia STOP: non aspetta la fine di una primitiva oltre il tempo di gioco.

Il planner non considera sicura per il rientro un'apertura non ancora attraversata. Le aperture fra celle già visitate sono ancora frontiere: possono nascondere un passaggio fra livelli. Test di stanza con anello esterno e centro flottante; classificazione provvisoria finché il grafo non è confermato. Il ledger aggiorna i punti di classificazione senza ripetere l'identificazione. Non sono prove delle singole figure grafiche ufficiali del PDF: il classificatore resta un'approssimazione sul grafo discreto da confrontare sul campo.

Scoring cognitive, blu con minimo zero, kit e premi unici; harmed/stable/unharmed con LED completato prima dei kit. Esito kit incerto riserva l'inventario e non ripete il rilascio. Bassa confidenza, distanza oltre 150 mm e tile speciale non inviano LED/kit. La consegna del servo non certifica posizione finale del kit: il totale è una stima, non lo score arbitrale.

### Visione

Smiley ruotate nei tre stati, luminosità ridotta e rumore; cinque zone cognitive con colori adiacenti uguali e somme false. Scala 96/160/320 pixel, ellisse moderata, occlusione e immagine bianca rifiutate. Calibrazione LAB obbligatoriamente con tutti e cinque i colori. Percorso camera provato con tre frame coerenti e flash intermedio che annulla la candidatura. Tutte le 53 PNG distribuite vengono confrontate con il manifest.

Sono immagini sintetiche e test con acquisizione simulata: non misurano recall, precisione, tasso di falsi positivi o latenza di USB/CSI reali. La rettifica affine di un'ellisse non è una ricostruzione prospettica completa di ogni stampa inclinata.

### Logica firmware nativa

Otto test per CRC, COBS, parser corrotto/overflow, commit mirror e guardia nere, classi/isteresi pavimento, sosta blu continuativa anche al wrap di millis, PID e angoli. Le build AVR verificano compilazione/link delle classi Arduino, non esecuzione fisica del MotionController, Wire, Servo o watchdog.

## Prove fisiche ancora obbligatorie

- Schemi e continuità, D2 invariato, alimentazioni separate e assenza di retroalimentazione USB.
- WCET del loop 10 ms, bus I2C bloccato, latenza ToF e invalidazione dati; i timeout delle librerie non dimostrano un loop hard real-time.
- SF/corrente/stallo, watchdog e arresto su heartbeat; PWM/DIR e reset con attuatori collegati.
- Frenata nero prima di oltre metà footprint; retreat con spazio posteriore e velocità misurata.
- Blu per ≥5 s reali; turn, tile, rampe/scale/dossi e cambio piano realmente completato.
- LoP con Pi acceso, quattro orientamenti, checkpoint simmetrici e seriale riaperta senza nuovo BOOT. In quest'ultimo caso il recupero fisico/power-cycle rimane necessario.
- Python ≥3.11, systemd, camere USB/CSI, orologio/RTC e servizio persistente sul Pi reale.
- Stampa vittime, luce variabile/flash, raggio reale di 15 cm e kit visibili/stabili.
- Run ripetute reali da otto minuti e confronto score con arbitro.

Usare `hardware/CALIBRATION.md` e `PRE_GARA_CHECKLIST.md` per registrare le misure. Nessuna casella fisica è implicitamente superata dai test software.
