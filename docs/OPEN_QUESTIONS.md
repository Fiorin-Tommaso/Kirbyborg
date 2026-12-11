# Domande aperte, assunzioni e placeholder

## Stato della consegna software

Firmware, applicazione Pi, disambiguazione post-LoP, simulatore e suite di test F0–F5 sono implementati.
La lettura di `docs/inputs/Schematic_Kirby_2026-11-13.pdf` ha già risolto e confermato:
- pin motore (`M1PWM=12`, `M1DIR=10`, `M2PWM=9`, `M2DIR=8`, I2C `SDA=20`/`SCL=21`);
- **assenza** di `M2FB` su U3 (stallo M2 rilevato indirettamente tramite deriva yaw in `MotionController`);
- posizione della IMU `U1` (`MOD-MPU-6050`) su **canale mux 6** (`TODO_IMU_BUS_CHANNEL = 6`);
- mappatura reale TCA9548A: Ch 0 → CN1, Ch 1 → CN3, Ch 2 → CN2, Ch 3 → CN5, Ch 4 → CN6, Ch 5 → CN4, Ch 6 → U1, Ch 7 → NC.

Restano aperti **esclusivamente** i punti seguenti (necessari prima di abilitare `HW_MUX_SENSORS_CONFIRMED`, `HW_MOTORS_CONFIRMED` e i test su pista).

---

## Blocco schemi e hardware PCB

- **Q0 — Seconda revisione schema (`Schematic_Kirby_2026-11-13__1_.pdf`):** il file non è presente in `docs/inputs/` (è presente solo il layout PCB `PCB_PCB_Kirby_2026-11-13_1.pdf`). Serve per confrontare le due revisioni schematiche.
- **Q1 — `U3` pin `VDD` (pin 4 e 9) e `RST` di `U2`:** su `Schematic_Kirby_2026-11-13.pdf` entrambi i `VDD` di U3 e `RST` del TCA9548A risultano non connessi. Verificare se i moduli breakout li gestiscono internamente prima di alimentare.
- **Q2 — Indirizzi reali I2C (`TODO_TCA9548A_ADDRESS`, `TODO_MPU6050_ADDRESS`):** `A0..A2` di U2 e `AD0` di U1 sono flottanti sullo schema; confermare `0x70` e `0x68` con `i2c_scan`.

## Risposte hardware mancanti (Sezione 2)

1. **Sensori su CN1–CN6 (`TODO_SENSOR_CHANNEL_MAP`):** quali CN1–CN6 ospitano VL53L1X (e con quale orientamento 0/1/2/3) e quali APDS9960 (pavimento)? Verificare compatibilità 5 V dei breakout rispetto ai pull-up `RN1`/`RN2` a `+5V`.
2. **Encoder (`TODO_ENCODER_PRESENT`, `TODO_PIN_ENCODER_*`):** non presenti sullo schema; confermare se assenti o montati esternamente e su quali pin interrupt.
3. **Attuatori e comandi esterni alla PCB:** pin reali di `TODO_PIN_SERVO`, `TODO_PIN_IDENTIFICATION_LIGHT`, `TODO_PIN_START_BUTTON`, eventuale `TODO_PIN_POWER_CUT_SENSE`, `TODO_PIN_M1_FB`, `TODO_PIN_MOTOR_SF`.
4. **Filo volante `D2`:** **nessuna assegnazione nel firmware** fino a istruzione esplicita (pin Mega oppure `+5V` fisso tramite pull-up).
5. **Camere (`TODO_CAMERA_CONFIG`, `TODO_CAMERA_DISPENSER_SIDE_MAPPING`):** modello, CSI/USB, numero, orientamento e corrispondenza lato ToF ↔ lato dispenser.
6. **Dispenser (`TODO_KIT_CAPACITY`, `TODO_DISPENSER_SIDES`, `TODO_SERVO_TIMING`):** un lato o entrambi, capacità reale, angoli `SERVO_HOME_DEG`/`SERVO_RELEASE_DEG` e tempi reali.
7. **Collegamento Pi ↔ Mega:** confermare USB (`/dev/ttyACM0`) vs UART su pin (con level shifter 5 V ↔ 3,3 V).
8. **Separazione alimentazione Pi (`TODO_PI_POWER_SEPARATE`):** verificare che `SW1` spenga Mega e motori lasciando acceso il Raspberry Pi, senza retroalimentazione USB.
9. **Dimensioni massime del campo (`TODO_MAX_W`, `TODO_MAX_H`, `TODO_MAX_LEVELS`):** confermare il massimo atteso in gara (default prudente per il simulatore: 16×16×3 = 768 celle ≤ limite 2.048 celle del `MapMirror`).
10. **Meccanica (`TODO_DRIVE_GEOMETRY`, `TODO_WHEEL_DIAMETER_MM`, `TODO_TRACK_WIDTH_MM`, `TODO_ROBOT_FOOTPRINT_MM`):** n. motori/ruote, diametro ruote, carreggiata, larghezza/lunghezza robot, rapporto di riduzione e distanza sensore pavimento → bordo anteriore (per formula riflesso nero).

## Chiarimento regolamentare da porre all'arbitro / comitato

- **Q-REG-SBV (`§5.6.6`, `§5.6.7`, `§5.6.12`, pp. 25–26):** il regolamento definisce il punteggio di visita blu (30 alla prima visita, −10 per rivisita, min 0) ma non definisce esplicitamente se una tile blu rivisitata continui a valere `SBV = 1` nel Reliability Bonus e nell'Exit Bonus. Il codice usa di default `sbv_counts_revisited_tiles = true` (`len(ledger["blue"])`) e supporta l'opzione `false` per verifica comparativa. Chiedere conferma scritta al comitato/arbitro prima della gara.
