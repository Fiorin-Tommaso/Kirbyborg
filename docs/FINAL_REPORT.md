# FINAL_REPORT — Kirbyborg (RoboCupJunior Rescue Maze 2027)

**Data:** 2026-12-11  
**Branch:** `audit/finalize`  
**Stato complessivo:** Software e test automatici Python completati e verificati in simulazione; **robot NON pronto per la gara** fino al completamento delle risposte hardware (Sezione 2), compilazione PlatformIO in ambiente con toolchain AVR e prove fisiche su banco/pista.

## Aggiornamento 2026-12-15 — branch `final`

Questo aggiornamento **sostituisce** le voci "Bloccato da dato hardware" della matrice sotto, che descrive lo stato di `audit/finalize`.

| Area | Stato su `final` |
|---|---|
| **Cablaggio** | Deciso per intero (`hardware/PINOUT.md`, `GUIDA_MONTAGGIO.md`). Pin assegnati: D2→D7, SF→D6, M1FB→A0, start D22, LED D24, servo D26, RST mux D28. Tutti i flag `HW_*_CONFIRMED` sono attivi, tranne gli encoder (assenti) |
| **Sensori** | CN1/CN2 ToF frontali (coppia sinistra/destra), CN3/CN4 ToF laterali, CN5/CN6 colore. Nessun ToF posteriore: la retromarcia dopo una nera è a tempo |
| **Compilazione** | Corretto l'errore di link di `audit/finalize` (`captureReset` e simboli heap dentro un namespace anonimo). Compilano il firmware `megaatmega2560` e tutti e 6 i firmware di banco |
| **Test** | Unity native 15/15 (compilati con zig c++), pytest completo, nuovi test su assi IMU, segni dei motori, allineamento frontale, rilevatore di stallo, fusione dei due sensori colore, soglie muro per lato e analizzatore I2C |
| **Correzioni di controllo** | Convenzione yaw allineata col Pi (orario positivo); assi IMU configurabili; rotazioni con deadband e aggancio alla griglia a 90°; allineamento e azzeramento yaw davanti ai muri; centratura nel corridoio; sensore colore cieco riconosciuto come `Unknown` (non più "nero"); D2 riabbassato su fault |
| **Integrazione del lavoro di Denis Gaspari** | Rilevatore di stallo software, recupero del bus I2C, probe dell'IMU, scansione I2C con analizzatore, `run_bringup.py --monitor/--send/--log-dir`, audit (`AUDIT_DENIS.md`), foto PCB |
| **Raspberry** | `status_flags` in telemetria: il Pi attende la calibrazione del Mega prima di muoversi. Soglie muro per lato dalla geometria. Inversioni a U spezzate in due rotazioni da 90°, così le camere laterali scansionano il muro frontale. Detector vittime creato una sola volta. Config compilata: mappa 26×26×3, dispenser bilaterale, 12 kit |

Restano soltanto le prove fisiche: le misure, la calibrazione al banco, la visione su stampe reali e la pista.

---

## 1. Matrice di prontezza

| Funzione / Sottosistema | Stato attuale | Evidenza | Rischio residuo |
|---|---|---|---|
| **Pinout motori `M1PWM=12`, `M1DIR=10`, `M2PWM=9`, `M2DIR=8`** | Verificato su schema | `Schematic_Kirby_2026-11-13.pdf` → `PINOUT.md` → `pins.h` | `U3` pin `VDD` (4, 9) non connessi sullo schema: verificare prima di alimentare |
| **Driver motori / `D2` / `M1FB` / `SF`** | Bloccato da dato hardware | `HW_MOTORS_CONFIRMED = false`, `D2` non assegnato | `D2` flottante disabilita uscite; `M1FB`/`SF` non cablati su PCB |
| **Stallo motore M2 (`M2FB` assente)** | Implementato (indiretto) | `M2FB` assente su carrier U3; rilevazione via deriva yaw >15° in `motion.h` | Da calibrare soglia e tempo su pista reale; `avr-gcc` non eseguito offline |
| **Mux TCA9548A (`U2`) + IMU (`U1`) su ch 6** | Verificato su schema (`TODO_IMU_BUS_CHANNEL=6`) | `Schematic_Kirby_2026-11-13.pdf`, `HW_IMU_CONFIRMED = true` | Indirizzi `0x70`/`0x68` dedotti (A0..A2/AD0 flottanti) e `RST` U2 non collegato: verificare con `i2c_scan` |
| **Mappa sensori CN1–CN6 (`TODO_SENSOR_CHANNEL_MAP`)** | Bloccato da dato hardware | `HW_MUX_SENSORS_CONFIRMED = false`, tutti slot `Disabled` | Ch mux ≠ indice connettore (`Ch1→CN3`, `Ch2→CN2`, `Ch3→CN5`, `Ch4→CN6`, `Ch5→CN4`); verificare pull-up 5 V |
| **Servo kit, LED, pulsante, `POWER_CUT_SENSE`** | Bloccato da dato hardware | Pin `UNASSIGNED_PIN = -1`, flag `false` | Assenti sullo schema PCB; dispenser solo lato 0 |
| **Encoder & Odometria** | Da misurare / non presenti su schema | `TODO_ENCODER_PRESENT = false`, `CalibratedTimedOdometry` + evento fine muro | Senza encoder, deriva lineare >10 cm possibile su rampe o batteria scarica |
| **Protocollo COBS/CRC16 v2 + Telemetria 32 B (RGBC)** | Verificato in sim & unit test Python | `test_protocol.py`, `test_f5_coverage.py` (fuzz 400 frame + `loop://`) | Build/test C++ AVR e Unity `native` non eseguiti per assenza offline di toolchain/librerie |
| **Timer di gara monotonic + ripristino post-reboot Pi** | Verificato in sim & unit test | `run_state.py` (`time.monotonic()` + re-ancoraggio su `load()`) | Perdita massima fino a `periodic_save_s = 2 s` solo se Pi crasha tra due salvataggi non-durable |
| **Riflesso nero e retromarcia** | Bloccato da calibrazione fisica | `validate_for_hardware()` blocca se `reverse_speed_mm_s <= 0`; formula parametrica in `CALIBRATION.md` | Non misurato: velocità, integrazione APDS9960 e frenata devono arrestarsi prima di >50% impronta |
| **Sosta blu ≥ 5 s + margine** | Verificato in logica/sim | `BlueGuard` (`BLUE_WAIT_MS = 5200`) | Verifica fisica su slittamento e wrap/jitter reale |
| **Identification Light (5 s + margine) & Exit Bonus** | Verificato in logica/sim | `LIGHT_DURATION_MS + LIGHT_MARGIN_MS = 5200` (`hardware`/`config.h`), `Mission.exit()` | Verifica visibilità arbitrale LED reale |
| **Soglia tempo missione & `misidentifications` & `SBV`** | Verificato in sim & unit test | `test_f2_correctness.py`, `test_f5_coverage.py` | Ambiguità regolamentare su `SBV` rivisitate da chiarire con l'arbitro (`OPEN_QUESTIONS.md`) |
| **Riallineamento yaw 90° con muri laterali** | Implementato in firmware (non compilato offline) | `motion.h::applyWallCorrection()` con guardie su corridoio, pitch e bump | Da compilare e testare fisicamente con drifting MPU-6050 reale |
| **Disambiguazione heading post-LoP (`_disambiguate`)** | Verificato in sim (4 rotazioni + button gate) | `test_f3_disambiguation.py` (9/9 passati) | Corridoi completamente simmetrici anche alla tile adiacente restano fermi (fallback sicuro) |
| **Pianificatore, priorità flottanti, rientro impossibile** | Verificato in sim & unit test | `exploration.py`, `test_f2_correctness.py`, `test_state_planner.py` | Stima lineare/flottante provvisoria su mappe incomplete da confrontare su campi gara reali |
| **Visione OpenCV (smiley & cognitive)** | Verificato su 53 PNG sintetiche + test aggiunti | `test_vision.py`, `test_f5_coverage.py`, `tools/validate_vision_prints.py` | **Nessun test su stampe reali, camera CSI/USB o luce/flash di gara** |
| **Compilazione AVR (`avr-size`) & Unity native** | Non eseguibile in questo ambiente | `pio` bloccato offline (`HTTPClientError` su librerie), nessun `g++`/`avr-gcc` locale | Eseguire `tools/check_all.ps1` / `.sh` su macchina con cache PlatformIO/rete |

---

## 2. Cosa sblocca le voci ancora bloccate

1. **Risposte Sezione 2 (punti 1–10) + `Schematic_Kirby_2026-11-13__1_.pdf`:** sbloccano `TODO_SENSOR_CHANNEL_MAP`, `pins.h` completo, `HW_*_CONFIRMED`, geometria di frenata sul nero, mapping camera ↔ dispenser e capacità/lati kit.
2. **Istruzione esplicita su `D2` e verifica `VDD` di `U3`:** sblocca `HW_MOTORS_CONFIRMED` (oggi `D2` resta volutamente assente dal firmware).
3. **Macchina con accesso rete / cache PlatformIO + GCC C++17 + Python ≥ 3.11 (Raspberry Pi):** sblocca `pio test -e native`, `pio run -e megaatmega2560`, `avr-size` con sensori abilitati e test `pty.openpty()`.

---

## 3. Lista ordinata delle prove fisiche obbligatorie sul robot

1. **Alimentazione e continuità:** verificare tensioni (`+5V`, `12V`, `12V-S`, `5V-S`), verifica fisica di `VDD` su `U3`, separazione dell'alimentazione Raspberry Pi dall'interruttore `SW1` (senza retroalimentazione USB), filo volante `D2` (previa istruzione esplicita) e pull-up `RST` su `U2`.
2. **Bring-up sensori con mux (`i2c_scan`, `sensor_test`):** abilitare `HW_IMU_CONFIRMED` / `HW_MUX_SENSORS_CONFIRMED` lasciando `HW_MOTORS_CONFIRMED = false`; verificare indirizzi `0x70` (mux), `0x68` (IMU ch 6), `0x29` (VL53L1X) e `0x39` (APDS9960) rispetto alla mappa reale CN1–CN6.
3. **Motori a ruote sollevate (`motor_test`):** verificare verso PWM/DIR (`M1PWM=12`, `M1DIR=10`, `M2PWM=9`, `M2DIR=8`), corrente `M1FB`, `SF`, frenata e taglio stallo indiretto.
4. **Misura WCET del loop 10 ms e `free_ram`:** misurare con oscilloscopio/analizzatore logico su un GPIO di debug il caso peggiore (incluso timeout I2C e restore) e verificare `free_ram` con `avr-size` + runtime.
5. **Calibrazioni su banco/pista:** misurare bias gyro, velocità lineare reale a `maxPwm`, tempo/spazio di percorrenza di 1 tile (`280 mm ±10%`), spazio di frenata, soglie RGBC nero/argento/blu/rosso, `reverse_speed_mm_s`.
6. **Una tile (28 cm):** avanzamento lineare e svolte ±90°/±180° su pavimento reale con verifica riallineamento yaw.
7. **Riflesso nero:** verificare che il sensore rilevi il nero e il robot si fermi **prima che più di metà robot sia nella tile nera** (§5.4.4, §5.5.1.b); verificare retromarcia sicura con ToF posteriore.
8. **Rampe / scale / dossi:** misurare pitch reale, soglia `levelTransitionHeightMm` e comportamento `SpeedBump`/`Stairs` a velocità prudente.
9. **LoP completo con power-cycle in 4 orientamenti:** spegnere Mega+motori via `SW1` con Pi acceso, ruotare nei 4 orientamenti su checkpoint noto, verificare `BOOT`, `RESTORE`, attesa `BUTTON_PRESSED`, e sblocco.
10. **Checkpoint simmetrico:** verificare disambiguazione automatica post-pulsante (`_disambiguate()`), ritorno al checkpoint e ripresa senza entrare in nero/blu.
11. **Visione con stampe reali (`tools/validate_vision_prints.py`):** acquisire immagini reali con flash/ombre, calibrare LAB, verificare recall e 0 falsi positivi a ≤ 15 cm, verificare caduta e visibilità kit.
12. **Almeno 3 run complete da 8 minuti:** confrontare lo score stimato (`Scoring.estimate()`) con lo score arbitrale ufficiale.

---

## 4. Le 5 cose che più mettono a rischio la gara

1. **Hardware e cablaggio non ancora chiusi (`D2`, `U3 VDD`, `CN1–CN6`, `RST` mux):** senza schemi completi e misure elettriche di continuità/alimentazione il robot non può muoversi né garantire che il taglio `SW1` lasci acceso il Pi.
2. **Riflesso nero non calibrato (`reverseSpeedMmPerSecond = 0`):** senza calibrazione reale di velocità, latenza APDS9960 e spazio di frenata il robot rischia di oltrepassare la metà impronta sulla tile nera causando LoP immediato.
3. **Assenza di encoder su rampe/scale e slittamenti:** la navigazione si basa su odometria temporale + ToF frontale + rilevazione fine muro; batteria scarica o pendenze possono accumulare errore di posizione.
4. **Visione non validata su stampe e luci reali:** i 53 test attuali usano immagini sintetiche; riflessi, prospettiva reale, ombre e flash in arena possono generare falsi positivi (−5 pt misidentificazione) o mancati rilevamenti.
5. **Mancata compilazione AVR / test nativi C++ nell'ambiente offline:** il codice C++ modificato (split `drivers/*`, telemetria v2 32 B, riallineamento yaw) va compilato e verificato con `pio run` e `pio test -e native` appena disponibile la toolchain AVR/GCC.
