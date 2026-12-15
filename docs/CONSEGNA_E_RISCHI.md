# Consegna Fase B, stato reale, cosa manca e i 5 rischi gara

> **Nota 2026-12-15:** questo documento descrive lo stato di `audit/finalize`. Sul branch `final` cablaggio, D2 e sensori sono decisi: vedi [`GUIDA_MONTAGGIO.md`](GUIDA_MONTAGGIO.md) e l'aggiornamento in testa a [`FINAL_REPORT.md`](FINAL_REPORT.md).

**Data:** 2026-12-11  
**Branch:** `audit/finalize`  
**Documenti collegati:** [`FINAL_REPORT.md`](FINAL_REPORT.md) · [`AUDIT_REPORT.md`](AUDIT_REPORT.md) · [`TESTING.md`](TESTING.md) · [`RULES_CHECK.md`](RULES_CHECK.md) · [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md)

---

## 1. Tutto quello che è stato fatto (F0–F6)

### F0 — Ambiente, baseline e normalizzazione (`6c5b904` + commit normalizzazione LF)
- Aggiunti [`.gitattributes`](../.gitattributes) (`* text=auto eol=lf`), [`.editorconfig`](../.editorconfig), [`tools/check_all.ps1`](../tools/check_all.ps1) e [`tools/check_all.sh`](../tools/check_all.sh) (eseguono generatori, test Python, test native e build PlatformIO fermandosi al primo errore).
- Configurato `pythonpath = ["src"]` in [`raspberry/pyproject.toml`](../raspberry/pyproject.toml) per rendere eseguibile `pytest` senza installazione editable.
- Normalizzati i terminatori CRLF → LF in un commit dedicato.

### F1 — Verità hardware da schema (`d277583`)
- Analizzato visivamente [`docs/inputs/Schematic_Kirby_2026-11-13.pdf`](inputs/Schematic_Kirby_2026-11-13.pdf) e registrato il layout [`docs/inputs/PCB_PCB_Kirby_2026-11-13_1.pdf`](inputs/PCB_PCB_Kirby_2026-11-13_1.pdf) in [`docs/hardware/PINOUT.md`](hardware/PINOUT.md).
- Confermati e generati in [`firmware/include/pins.h`](../firmware/include/pins.h) tramite `shared/generate_pins.py`:
  - `TODO_PIN_M1_PWM = 12`, `TODO_PIN_M1_DIR = 10`, `TODO_PIN_M2_PWM = 9`, `TODO_PIN_M2_DIR = 8`, `I2C_SDA_PIN = 20`, `I2C_SCL_PIN = 21`.
  - Tutti i pin esterni alla PCB restano `UNASSIGNED_PIN = -1`; **`D2` non è stato toccato né assegnato**.
- Conferme elettriche emerse dallo schema:
  - **`M2FB` non esiste** sul carrier `U3` (esposto solo `M1FB`, peraltro non collegato al Mega sullo schema).
  - **`U1` (`MOD-MPU-6050`) è dietro il mux TCA9548A sul canale 6** (`TODO_IMU_BUS_CHANNEL = 6`, prima era `-1`).
  - Mappatura mux non 1:1 con i connettori: `Ch0→CN1`, `Ch1→CN3`, `Ch2→CN2`, `Ch3→CN5`, `Ch4→CN6`, `Ch5→CN4`, `Ch6→U1`, `Ch7→NC`.
  - `U3` pin `VDD` (4 e 9) e `U2` pin `RST` (5) risultano non connessi sullo schema.
- Sostituito il flag monolitico `HARDWARE_CONFIRMED` con flag granulari per sottosistema in [`firmware/include/config.h`](../firmware/include/config.h) e [`firmware/src/bringup.cpp`](../firmware/src/bringup.cpp) (`HW_MUX_SENSORS_CONFIRMED`, `HW_IMU_CONFIRMED`, `HW_MOTORS_CONFIRMED`, `HW_SERVO_CONFIRMED`, `HW_LED_CONFIRMED`, `HW_BUTTON_CONFIRMED`, `HW_ENCODER_CONFIRMED`), così da poter testare sensori/IMU senza abilitare i motori.

### F2 — Correzioni di correttezza con approccio test-prima-del-fix (`d588d06`)
Verificate con i 18 nuovi test in [`raspberry/tests/test_f2_correctness.py`](../raspberry/tests/test_f2_correctness.py):
1. **Timer di gara monotonic + riavvio Pi ([`run_state.py`](../raspberry/src/rescue/run_state.py)):** sostituito `time.time()` con `time.monotonic()` in `arm()` e `elapsed`; in `RunState.load()` il riferimento monotonic viene re-ancorato tramite `elapsed_saved`.
2. **Semantica `SBV` ([`scoring.py`](../raspberry/src/rescue/scoring.py)):** implementato `sbv = len(ledger["blue"])` con parametro `sbv_counts_revisited_tiles=True` (supporta anche la variante `False`).
3. **Prevenzione e contabilità misidentificazioni ([`scoring.py`](../raspberry/src/rescue/scoring.py), [`mission.py`](../raspberry/src/rescue/mission.py)):** aggiunto `Scoring.misidentify()` e mantenute le guardie su distanza `≤ 150 mm`, robot fermo ed exit solo su start tile.
4. **Margine Identification Light ([`config.h`](../firmware/include/config.h), [`actuators.h`](../firmware/include/drivers/actuators.h), [`config.yaml`](../raspberry/config.yaml)):** aggiunto `LIGHT_MARGIN_MS = 200` (5.200 ms totali) per garantire 5 s pieni anche con jitter del loop.
5. **Soglia dinamica di missione ([`mission.py`](../raspberry/src/rescue/mission.py)):** `_rescue_threshold_s()` calcola il tempo minimo residuo in base a `victim.health` (`5,2 + 0,2 + kits * 0,9 + 0,3 s`), sostituendo il vecchio `< 7` fisso.
6. **Priorità tile flottanti e cache `classification()` ([`exploration.py`](../raspberry/src/rescue/exploration.py)):** `classification()` viene calcolata una sola volta per iterazione (non O(N²)) e applicata in modo provvisorio alle frontiere.
7. **Rientro impossibile ([`application.py`](../raspberry/src/rescue/application.py)):** fallback automatico su `visited_only=False`, log durevole `return_impossible` e terminazione esplicita (`return_aborted`, `run.end()`) dopo 5 tentativi consecutivi falliti.
8. **`resetCause` letto dal Pi ([`application.py`](../raspberry/src/rescue/application.py)):** lettura di `MCUSR` dal payload `BOOT` con log distinti per watchdog (`wdrf_lop`/`wdrf_boot`) e brown-out (`borf_lop`/`borf_boot`).
9. **Check pre-run riflesso nero ([`config.py`](../raspberry/src/rescue/config.py)):** `validate_for_hardware()` blocca la partenza se `reverse_speed_mm_s <= 0`.
10. **Riallineamento yaw, fine muro e stallo indiretto M2 ([`motion.h`](../firmware/include/control/motion.h)):** correzione yaw verso multipli di 90° con guardie su corridoio (`tof[1]+tof[3]`), pitch ≈ 0 e assenza di dossi; rilevazione fine muro laterale per odometria ausiliaria; rilevazione stallo M2 via deriva yaw > 15° (per assenza di `M2FB`).
11. **Protocollo v2 + telemetria 32 byte RGBC ([`shared/protocol.yaml`](../shared/protocol.yaml), [`main.cpp`](../firmware/src/main.cpp), [`simulator.py`](../raspberry/src/rescue/simulator.py)):** aggiunti `floor_r`, `floor_g`, `floor_b`, `floor_clear` grezzi dell'APDS9960 e rigenerati `protocol_gen.h`/`protocol_gen.py`.
12. **Visione ([`detector.py`](../raspberry/src/rescue/vision/detector.py), [`application.py`](../raspberry/src/rescue/application.py)):** `confidence` dello smiley calcolata da copertura bin della bocca e margine di curvatura (non più fissa a `0.9`); blocco del blink se il ToF lato camera è invalido (`<= 0`) o stantio.

### F3 — Disambiguazione heading post-LoP (`ce4ee7d`)
- Risolte le due debolezze in [`localization.py`](../raspberry/src/rescue/localization.py) (match stretti senza `UNKNOWN` preferiti ai match permissivi; aggiunta `median_tof()` su campioni multipli; `wall_threshold_mm` e attesa campioni configurabili in `config.yaml`).
- Collegato `Controller._disambiguate()` in [`application.py`](../raspberry/src/rescue/application.py): **nessun movimento prima di `BUTTON_PRESSED`**, `_button_pending` preservato, passo corto verso tile sicura visitata aperta in tutte le ipotesi, riconfronto muri e ritorno al checkpoint; fallback fermo in sicurezza se l'ambiguità permane.
- Verificati 9/9 test in [`test_f3_disambiguation.py`](../raspberry/tests/test_f3_disambiguation.py) (4 rotazioni su checkpoint simmetrico, attesa pulsante senza azioni premature, reboot in mid-chunk/mid-deploy, reboot Pi con riancoraggio timer) e aggiornato [`docs/LOP_RESTORE.md`](LOP_RESTORE.md).

### F4 — Leggibilità e struttura (`e55e52c`, `65d9a2a`)
- Spezzato `hardware.h` in moduli singoli sotto [`firmware/include/drivers/`](../firmware/include/drivers/) (`i2c_mux.h`, `calibration_store.h`, `measurements.h`, `motor_driver.h`/`.cpp`, `actuators.h`, `sensor_array.h`/`.cpp`) e spezzati `main.cpp::command()` e `MotionController::tick()`.
- Aggiunti header/docstring di modulo in inglese, spezzati `_disambiguate()`, `_step()` e `_handle()`.
- Righe > 120 caratteri portate da **85 → 0** in C++ e da **59 → 0** in Python `src/`.

### F5 — Test mancanti (`b616d80`)
- Aggiunti 14 test in [`test_f5_coverage.py`](../raspberry/tests/test_f5_coverage.py): `PySerialTransport` (`loop://` contro `VirtualMega` + `pty.openpty()` POSIX), fuzz 400 mutazioni COBS/CRC, proprietà su campi casuali, nere come muri virtuali + multilivello, cognitive target (incluso `[blue, blue, yellow, yellow, yellow]` = 4 → `None`) e edge case di scoring.
- Suite Python completa eseguita: **120 passati, 1 skippato (solo POSIX `pty.openpty()` su Win32) in 95,18 s**. Copertura istruzioni misurata con `trace.Trace` sul sottoinsieme unit/F2/F3/F5: **82,9% (1.356/1.635)**.

### F6 — Documentazione e consegna (`c227cf0`)
- Creati [`docs/RULES_CHECK.md`](RULES_CHECK.md) (confronto riga per riga `RULES_SUMMARY.md` ↔ PDF 2027), [`docs/FINAL_REPORT.md`](FINAL_REPORT.md) (matrice di prontezza + lista prove fisiche) e [`tools/validate_vision_prints.py`](../tools/validate_vision_prints.py) (validazione e calibrazione LAB su stampe reali).
- Aggiornati [`docs/AUDIT_REPORT.md`](AUDIT_REPORT.md) (con `## Errata` sulle 9 rettifiche), [`docs/TESTING.md`](TESTING.md), [`docs/OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md), [`docs/hardware/CALIBRATION.md`](hardware/CALIBRATION.md) (formula parametrica riflesso nero + tabelle vuote da compilare in pista), [`docs/PRE_GARA_CHECKLIST.md`](PRE_GARA_CHECKLIST.md), [`Credits.md`](../Credits.md) e [`README.md`](../README.md).

---

## 2. Tutto quello che NON è stato fatto (e perché)

1. **Compilazione AVR (`pio run -e megaatmega2560` e i 6 ambienti di bring-up) e calcolo `avr-size`:** `pio` è installato ma l'ambiente è privo di rete (`HTTPClientError` nel download di `Servo @ 1.3.0`) e privo di toolchain `avr-gcc` in cache/PATH. Le modifiche C++ di F1/F2/F4 vanno quindi compilate su una macchina con rete o cache PlatformIO.
2. **Test C++ nativi (`pio test -d firmware -e native`):** bloccati dallo stesso errore offline nel download di `throwtheswitch/Unity @ ^2.6.1` e dall'assenza di `g++`/`gcc` nel `PATH`.
3. **Verifica su Python ≥ 3.11 e `pty.openpty()` POSIX:** l'ambiente locale ha Python 3.9.6 su Windows; il test su `pty` reale va rieseguito direttamente su Raspberry Pi / Linux con Python ≥ 3.11.
4. **Copertura con `pytest --cov`:** `pytest-cov` non è installato offline; è stata usata la misura alternativa tramite `trace.Trace` della libreria standard.
5. **Confronto delle due revisioni schematiche:** il file `Schematic_Kirby_2026-11-13__1_.pdf` non è stato caricato in `docs/inputs/` (è presente solo il layout PCB `PCB_PCB_Kirby_2026-11-13_1.pdf`).
6. **Qualsiasi prova fisica sul robot o `--upload` firmware:** nessun hardware è stato collegato o programmato.

---

## 3. Tutto quello che manca (dati e risposte da fornire prima della pista)

1. **Risposte hardware Sezione 2:**
   - Mappa reale sensori su `CN1–CN6` (`TODO_SENSOR_CHANNEL_MAP`: quanti VL53L1X, orientamento 0/1/2/3, quanti APDS9960 e su quali connettori).
   - Presenza ed eventuali pin degli **encoder**.
   - Pin fisici esterni alla PCB: `TODO_PIN_SERVO`, `TODO_PIN_IDENTIFICATION_LIGHT`, `TODO_PIN_START_BUTTON`, `TODO_PIN_POWER_CUT_SENSE`, eventuali `TODO_PIN_M1_FB` e `TODO_PIN_MOTOR_SF`.
   - Istruzione esplicita su **`D2`** (pin Mega oppure `+5V` fisso).
   - Camere (modello, CSI/USB, numero, lato montaggio) e dispenser (lati, numero kit, angoli/tempi servo).
   - Collegamento Pi ↔ Mega (USB `/dev/ttyACM0` o UART con level shifter) e **separazione elettrica del Pi da `SW1`**.
   - Dimensioni massime del campo (`max_w × max_h × max_levels`, default prudente attuale `16×16×3 = 768` celle).
   - Geometria meccanica reale (`TODO_ROBOT_FOOTPRINT_MM`, diametro ruote, carreggiata, distanza sensore pavimento → bordo anteriore).
2. **Verifiche elettriche su PCB reale:** presenza/assenza di connessione su `U3` pin `VDD` (4 e 9), presenza di pull-up su `RST` del TCA9548A (`U2`), indirizzi reali `0x70`/`0x68` via `i2c_scan`, compatibilità 5 V dei moduli su `CN1–CN6` con i pull-up `RN1`/`RN2`.
3. **Seconda revisione schema:** copia di `Schematic_Kirby_2026-11-13__1_.pdf` se diversa da `Schematic_Kirby_2026-11-13.pdf`.
4. **Chiarimento arbitrale su `SBV` (`§5.6.6–7, 12`, pp. 25–26):** confermare con il comitato/arbitro se una tile blu rivisitata continua a valere `SBV = 1` nei bonus.

---

## 4. Le 5 cose che più mettono a rischio la gara

1. **Hardware e cablaggio non ancora chiusi (`D2`, `U3 VDD`, `CN1–CN6`, `RST` mux, `SW1`):**
   - *Rischio:* se `D2` resta flottante o `U3 VDD` non è alimentato i motori restano in alta impedenza; se `SW1` taglia anche il Pi (o avviene retroalimentazione USB dal Mega) il ripristino post-LoP si azzera completamente.
   - *Azione richiesta:* chiudere la netlist reale, misurare continuità/tensioni e verificare fisicamente che `SW1` spenga Mega+motori mantenendo acceso il Pi.

2. **Riflesso nero non calibrato (`reverseSpeedMmPerSecond = 0`):**
   - *Rischio:* se il robot non frena o non arretra in tempo, supera il limite regolamentare ("più di metà robot nella tile nera", §5.4.4 / §5.5.1.b), subendo un **LoP immediato (−15 punti Reliability + perdita tempo)**. Oggi `validate_for_hardware()` blocca volutamente la partenza finché `reverse_speed_mm_s == 0`.
   - *Azione richiesta:* misurare $v$, $t_{\text{integrazione}}$, $d_{\text{frenata}}$ e $d_{\text{bordo}\to\text{sensore}}$ applicando la formula parametrica in [`CALIBRATION.md`](hardware/CALIBRATION.md).

3. **Assenza di encoder su rampe, scale e batteria in calo:**
   - *Rischio:* l'odometria attuale usa tempo × velocità calibrata + fusione ToF frontale + evento fine muro laterale. Su rampe (`!ramp` disabilita la fusione ToF frontale), su corridoi privi di muro frontale o con batteria scarica l'errore lineare può accumularsi fino a sfalsare la griglia delle tile.
   - *Azione richiesta:* calibrare `speedMmPerSecond` e `rampPwm` a tensione nominale di gara, valutare l'aggiunta di encoder oppure ripetere prove reali su rampe/scale.

4. **Visione non ancora validata su stampe e luci reali:**
   - *Rischio:* tutti i 53 test attuali usano immagini sintetiche OpenCV. Riflessi lucidi, ombre, variazioni di bilanciamento del bianco o flash del pubblico possono causare **falsi positivi (−5 punti misidentificazione)** o mancati rilevamenti, oltre a errori sulla distanza reale entro i **15 cm**.
   - *Azione richiesta:* stampare smiley e cognitive target in scala reale (4 cm / 5 cm) e tarare LAB e `confidence_threshold` con [`tools/validate_vision_prints.py`](../tools/validate_vision_prints.py).

5. **Compilazione AVR / test nativi C++ non eseguiti offline dopo F1/F2/F4:**
   - *Rischio:* il firmware modificato (`drivers/*` spezzato, telemetria v2 a 32 byte, riallineamento yaw, stallo indiretto M2, `LIGHT_MARGIN_MS`) non è ancora stato compilato con `avr-gcc` né testato con `pio test -e native` in questo ambiente offline. Potrebbero emergere errori di link, warning o sforamenti di SRAM (`avr-size` con sensori abilitati).
   - *Azione richiesta:* eseguire [`tools/check_all.ps1`](../tools/check_all.ps1) (o `check_all.sh`) su macchina con rete/PlatformIO prima di collegare il robot, verificando `avr-size`, `free_ram` e il WCET del loop a 10 ms con oscilloscopio.
