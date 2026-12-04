# Domande aperte, assunzioni e placeholder

## Stato della consegna software

Firmware, applicazione Pi, simulatore e test sono integrati con i collegamenti verificati in `docs/hardware/inputs/Schematic_kirby_2026-11-13.pdf` (`PIN_M1_PWM=12`, `PIN_M1_DIR=10`, `PIN_M2_PWM=9`, `PIN_M2_DIR=8`, I2C su `D20/D21`, `U2` TCA9548A canali `0..6` verso `CN1, CN3, CN2, CN5, CN6, CN4, U1 MPU-6050`).  
`HARDWARE_CONFIRMED`, `TODO_SENSOR_MAP_CONFIRMED`, `TODO_GEOMETRY_CALIBRATED` e `TODO_RAMP_CALIBRATED` restano **`false`** finché la squadra non risponde alle domande hardware residue ed esegue i test su banco.

## Stato documentale (Q0)

**Q0 — Stato di `Schematic_kirby_2026-11-13.pdf` e `Schematic_Kirby_2026-11-13__1_.pdf`:**  
- **Parzialmente risolta:** `Schematic_kirby_2026-11-13.pdf` e la vista PCB top (`116.586 mm × 130.302 mm`) sono stati forniti e archiviati in `docs/hardware/inputs/`.  
- **Ancora mancante:** la seconda revisione `Schematic_Kirby_2026-11-13__1_.pdf` non è stata fornita; resta da chiarire se esiste una revisione successiva con eventuali modifiche rispetto a `Schematic_kirby_2026-11-13.pdf`.

---

## Domande hardware richieste alla squadra

### A. Bus I2C, sensori e moduli montati

1. **Sensori sui connettori `CN1..CN6`:** sullo schema il mux `U2` (`TCA9548A`) collega:
   - `ch0 -> CN1`, `ch1 -> CN3`, `ch2 -> CN2`, `ch3 -> CN5`, `ch4 -> CN6`, `ch5 -> CN4`, `ch6 -> U1 (MOD-MPU-6050)`, `ch7 -> libero`.
   - **Da confermare:** quali moduli fisici (`VL53L1X` ToF, `APDS9960` pavimento, altro) sono collegati su ciascuno dei connettori `CN1..CN6` e verso quale lato del robot (`front`, `right`, `back`, `left`, `floor`) sono orientati? (`TODO_SENSOR_CHANNEL_MAP`, `TODO_SENSOR_MAP_CONFIRMED`).
   - **Indirizzi dedotti:** con `A0..A2` di `U2` e `AD0` di `U1` non connessi su schema ci si attende `0x70` e `0x68`; confermare tramite `pio run -e i2c_scan`.
2. **Pull-up `RN1`, `RN2` e tensione I2C `5V`:** sullo schema non è indicato il valore in Ohm di `RN1`/`RN2` e tutti i connettori `CN1..CN6` portano `+5V` sul pin 2. Tutti i breakout usati hanno regolatore 3.3 V e level-shifter integrati? Qual è il valore reale di `RN1`/`RN2`?

### B. Driver motori `U3` (MC33926), polarità e rilevazione stallo

3. **Tipo di scheda `U3` (Shield vs Carrier Pololu) e pin non connessi:** sullo schema il blocco si chiama `Dual MC33926 Motor Driver Shield`, ma il simbolo mostra solo `VIN`, `GND`, `M1PWM`, `M1DIR`, `M2PWM`, `M2DIR` (con `VDD`, `VOUT`, `D2`, `SF`, `M1FB` non connessi).
   - Che scheda è montata fisicamente sulla PCB? `D2` e `VDD` sono ponticellati sulla scheda driver stessa?
   - Quale canale (`M1 = D12/D10` vs `M2 = D9/D8`) pilota il motore sinistro e quale il destro, e con quale verso `LOW`/`HIGH` avanzano in avanti?
4. **Rilevazione stallo / sovracorrente:** poiché `M1FB` e `SF` non sono cablati verso Arduino Mega:
   - **Opzione A (software):** usare la stima di stallo software basata su sensori (ToF invariante + IMU + timeout)?
   - **Opzione B (hardware):** aggiungere fili verso Mega per `M1FB`, eventuale `M2FB` e `SF`?
   - Nota su **`D2`**: per vincolo di sicurezza `D2` non è assegnato né pilotato dal firmware senza istruzione esplicita della squadra.

### C. Dispositivi assenti sullo schema e alimentazione

5. **Pin mancanti sullo schema:** a quali pin del Mega sono (o saranno) collegati:
   - Servo dispenser (`TODO_PIN_SERVO` — consigliato `D44..D46` su Timer5, libero);
   - Identification Light (`TODO_PIN_IDENTIFICATION_LIGHT`);
   - Pulsante Start / LoP (`TODO_PIN_START_BUTTON`);
   - Encoder motori (`TODO_ENCODER_PRESENT`, `TODO_PIN_ENCODER_*`) se presenti (ricordare il divieto assoluto su **`D2`**);
   - Eventuale senso dell'interruttore di taglio (`TODO_PIN_POWER_CUT_SENSE`).
6. **Alimentazione, backfeed USB e collegamento Pi ↔ Mega:**
   - L'uscita `5V-S` (`+5V`) alimenta direttamente il pin `5V` di Arduino Mega (`U11`) ed è presente una piazzola `12V-S` scollegata dalla rete `12V`. Come è alimentato il Raspberry Pi rispetto a `U12` + `SW1` (il taglio `SW1` lascia il Pi acceso mentre spegne Mega e motori)? È prevista protezione contro backfeed `+5V ↔ USB`?
   - Il collegamento Pi ↔ Mega è via USB (`/dev/ttyACM0`) o UART su pin (`3.3V ↔ 5V` level shifter)?
7. **Dispenser, camere e visione:**
   - Modello camere (`CSI`/`USB`), numero (1 o 2 lati) e posizione (`config.yaml`: `TODO_CAMERA_*`, `TODO_DISPENSER_SIDES`, `TODO_KIT_CAPACITY`, `TODO_SERVO_TIMING`).
8. **Dimensioni campo e meccanica:**
   - Larghezza/altezza/livelli massimi del campo (`TODO_MAX_W`, `TODO_MAX_H`, `TODO_MAX_LEVELS`);
   - Configurazione ruote/cingoli, diametro ruote, carreggiata (`TODO_TRACK_WIDTH_MM`), ingombro (`TODO_ROBOT_FOOTPRINT_MM`, altezza ≤ 25 cm), posizione sensore pavimento rispetto al bordo frontale.

---

## Assunzioni operative invarianti

- Il timer di 480 s (8 minuti) parte con gioco/calibrazione e non viene resettato dai LoP (`arm` registra l'istante di inizio).
- Un `BOOT` inatteso del Mega durante `RUNNING` viene trattato dal Pi come LoP/ripristino, mantenendo i motori fermi.
- Il Pi è autorevole su mappa e punteggio; il Mega riceve solo il mirror compatto (512 byte, 2048 celle, CRC32) per i riflessi di sicurezza.
- PID, velocità e soglie in `config.h`/`config.yaml` sono parametri iniziali da validare fisicamente su banco (`docs/hardware/MEASUREMENTS_TEMPLATE.md` e `docs/hardware/CALIBRATION.md`).
