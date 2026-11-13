# Domande aperte, assunzioni e placeholder

## Stato della consegna software

Firmware, applicazione Pi, simulatore e test sono implementati. Le risposte seguenti restano necessarie per trasformare i placeholder in configurazione reale: non sono stati abilitati movimenti sul robot basati su pin ipotetici. Consultare `TESTING.md` e `hardware/CALIBRATION.md` per prove disponibili e limiti fisici.

## Blocco documentale immediato

**Q0 — Puoi fornire `Schematic_Kirby_2026-11-13.pdf` e `Schematic_Kirby_2026-11-13__1_.pdf`?**  
Sono gli unici allegati richiesti non disponibili. Servono per confrontare le revisioni, ricostruire la netlist, confermare indirizzo/reset del mux, posizione della MPU e tutti i pin del Mega.

## Domande hardware richieste

1. **Sensori I2C:** quanti VL53L1X e APDS9960 sono montati, dove sono orientati e a quali connettori/canali CN1–CN6 sono collegati? La MPU-6050 è sul bus principale o dietro il mux? Quali sono i livelli di `AD0` e i collegamenti di `RST`, `A0`–`A2` del mux?
   - Placeholder: `TODO_SENSOR_CHANNEL_MAP`, `TODO_IMU_BUS_CHANNEL`, `TODO_TCA9548A_ADDRESS`, `TODO_MPU6050_ADDRESS`.
   - Vincolo: un solo VL53L1X o APDS9960 per canale, salvo una diversa strategia hardware di cambio indirizzo verificata.

2. **Encoder:** ci sono encoder? Se sì, quanti canali per motore e su quali pin/interrupt del Mega?
   - Placeholder: `TODO_ENCODER_PRESENT`, `TODO_PIN_ENCODER_LEFT_A/B`, `TODO_PIN_ENCODER_RIGHT_A/B`.
   - Se assenti: stima della tile tramite ToF, eventi dei muri laterali e velocità calibrata; interfaccia di odometria predisposta per encoder futuri.

3. **Attuatori e comandi:** quali pin usano servo, Identification Light e pulsante di start? Come è cablato l'interruttore di taglio? A quale pin verrà collegato il filo volante `D2`?
   - Placeholder: `TODO_PIN_SERVO`, `TODO_PIN_IDENTIFICATION_LIGHT`, `TODO_PIN_START_BUTTON`, `TODO_PIN_POWER_CUT_SENSE` se si vuole telemetria.
   - `D2`: **nessun placeholder numerico e nessuna assegnazione firmware** fino a istruzione esplicita. Il datasheet MC33926 lo definisce attivo basso.
   - Verificare inoltre se il driver espone `M2FB` e un secondo `SF`: `TODO_M2FB_PRESENT`, `TODO_MOTOR_SF_COUNT`.

4. **Visione e dispenser:** quali camere sono installate (modello, CSI/USB), dove e con quale orientamento? Il dispenser serve uno o entrambi i lati? Quanti kit contiene e con quale cinematica?
   - Placeholder: `TODO_CAMERA_CONFIG`, `TODO_DISPENSER_SIDES`, `TODO_CAMERA_DISPENSER_SIDE_MAPPING`, `TODO_KIT_CAPACITY`, `TODO_SERVO_TIMING`.
   - Il backend attuale del servo eroga soltanto sul lato 0; per entrambi i lati servono cinematica e cablaggio verificati.
   - Assunzione di progetto, non dato hardware: una o due camere basse laterali collegate al Pi.

5. **Collegamento Pi ↔ Mega:** è USB oppure UART sui pin? Se UART, è già presente un level shifter bidirezionale/adatto ai segnali usati?
   - Placeholder: `TODO_SERIAL_TRANSPORT`.
   - Default di sviluppo: USB, Mega `Serial`, Pi `/dev/ttyACM0`.
   - Vincolo: il Mega è a 5 V e il Pi a 3,3 V; nessun collegamento UART diretto non verificato.

6. **Alimentazione:** il Pi è su una linea separata da quella interrotta dall'interruttore post-LoP? Quali sono tensioni, regolatori, capacità e masse comuni?
   - Placeholder: `TODO_PI_POWER_SEPARATE`, `TODO_POWER_ARCHITECTURE`.
   - Requisito del progetto: il taglio deve spegnere Mega e motori lasciando il Pi attivo. Se oggi non è così, serve una modifica elettrica prima di validare la procedura.

7. **Dimensioni massime del campo:** quali valori massimi di tile in larghezza/altezza e livelli devono essere supportati?
   - Placeholder: `TODO_MAX_W`, `TODO_MAX_H`, `TODO_MAX_LEVELS`.
   - Non viene scelta una dimensione arbitraria: determina SRAM del mirror, dimensione frame/chunk e limiti del simulatore.

8. **Meccanica:** due motori con trazione differenziale? Quattro ruote accoppiate, cingoli o altra configurazione? Diametro ruote, rapporto di riduzione, larghezza e lunghezza del robot, posizione del centro di rotazione?
   - Placeholder: `TODO_DRIVE_GEOMETRY`, `TODO_WHEEL_DIAMETER_MM`, `TODO_TRACK_WIDTH_MM`, `TODO_ROBOT_FOOTPRINT_MM`.
   - Verificare anche verso di rotazione dei motori, massa, altezza complessiva ≤25 cm e posizione dei sensori pavimento rispetto al bordo del robot.

## Assunzioni operative che non modificano il regolamento

- Il timer degli 8 minuti parte con il gioco/calibrazione e non viene azzerato dal primo movimento o da un LoP. La CLI `new_run` prepara la sessione; `arm` registra l'effettivo istante di inizio gioco, anche tramite `--game-start-utc`.
- Dopo un `BOOT` inatteso del Mega durante `RUNNING`, il Pi tratta l'evento come LoP/reboot, mantiene i motori fermi e avvia il ripristino; non crea una nuova run.
- Il Pi resta autorevole per mappa e punteggio. Il Mega riceve una copia per i soli riflessi di sicurezza e non prende decisioni strategiche.
- Le celle esplorate dopo l'ultimo snapshot affidabile diventano `unverified`; muri e premi già confermati non vengono duplicati.
- In caso di orientamento ambiguo dopo LoP il controller resta fermo. La ricerca di una direzione sicura in tutte le ipotesi è disponibile come logica di localizzazione, ma non è autorizzata come manovra automatica reale.
- Il restore trasferisce il JSON completo; il mirror Mega mantiene una bitmap di sicurezza da 512 byte (2.048 celle), con staging atomico e CRC32. Il budget e i limiti sono in `ARCHITECTURE.md` e `TESTING.md`.
- PID, velocità, soglie principali e geometria sono in `config.h`/EEPROM e `config.yaml`. Restano euristiche di filtro/assestamento da validare sul banco: non sono dati hardware certificati.

## Informazioni da misurare prima dell'integrazione reale

- Pin e valori dei pull-up I2C, indirizzi rilevati su ogni canale e comportamento del bus a 400 kHz.
- Polarità e fault del driver motore, lettura `M1FB`/eventuale `M2FB`, verso PWM/DIR e corrente di stallo.
- Sensibilità del riflesso nero rispetto alla posizione del sensore e alla massima velocità.
- Tempo di frenata, deriva del giroscopio, accuratezza della svolta e distanza percorsa senza encoder.
- Velocità reale di retreat (`reverseSpeedMmPerSecond`): zero disabilita la retromarcia automatica sul nero.
- Dislivello che identifica una transizione di piano (`levelTransitionHeightMm`) e soglie pitch/accelerazione; `TODO_RAMP_CALIBRATED` resta falso finché non misurati.
- Classificazione RGB/Clear sotto luce variabile e con flash.
- Sequenza del servo, numero effettivo di kit, punto di caduta e visibilità all'arbitro.
- Consumo e autonomia del Pi durante LoP e ripristino, incluso il tempo di avvio dei servizi.
