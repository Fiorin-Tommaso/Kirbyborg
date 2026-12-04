# Audit Tecnico — Kirbyborg (RoboCupJunior Rescue Maze 2027)

Questo documento raccoglie i problemi, i rischi e le incongruenze rilevati nel repository prima e durante l'integrazione dello schema elettrico `Schematic_kirby_2026-11-13.pdf` e della vista PCB (`116.586 mm × 130.302 mm`).

---

## 1. Riepilogo Baseline (Ambiente Locale)

- **Python**: `3.9.6` locale (nota: `raspberry/pyproject.toml` richiede `>=3.11` per la Raspberry Pi reale; i test su Windows locale usano `--ignore-requires-python` nella `.venv`).
- **Generatori (`shared/generate_pins.py`, `shared/generate_protocol.py`)**: eseguiti con successo prima delle modifiche.
- **Compilazione AVR (`platformio run`)**: tutti i 7 ambienti (`megaatmega2560`, `i2c_scan`, `motor_test`, `sensor_test`, `servo_test`, `led_test`, `calibration`) compilati con successo.
  - `megaatmega2560`: RAM statica `4178 / 8192` byte (`51.0%`), Flash `32288 / 253952` byte (`12.7%`).
  - Ambienti bring-up: RAM statica `1142 / 8192` byte (`13.9%`), Flash `14252 / 253952` byte (`5.6%`).
- **Test unitari Python (`pytest`)**: `80 passed` (con `BypassSandbox: true`, poiché in sandbox Windows `asyncio` blocca su `socket.socketpair()`).
- **Test nativi firmware (`pio test -d firmware -e native`)**: `8 succeeded` tramite wrapper `ziglang`.

---

## 2. Anomalie e Rischi nel Codice (per Priorità)

### Priorità ALTA / CRITICA

1. **[CRITICO] Soglia `floorMinimumClear` irraggiungibile (`dead code`) in `firmware/include/drivers/floor_classifier.h`**
   - Linee 10–11: viene verificato prima `sample.clear < c.floorBlackClear` (`50`) e solo dopo `sample.clear < c.floorMinimumClear` (`20`).
   - Effetto reale: qualsiasi lettura `0..19` (sensore guasto, scollegato, I2C corrotto o coperto) viene classificata come `Floor::Black` invece di `Floor::Unknown`, provocando falsi allarmi buca e blocco/arretramento continuo.
   - Azione (Fase 3): invertire l'ordine controllando prima `sample.clear < c.floorMinimumClear` -> `Floor::Unknown`.

2. **[ALTO] Polling sensori I2C troppo lento (`120 ms` per sensore) in `firmware/include/drivers/hardware.h`**
   - In `SensorArray::tick` (linee 201–213), `break;` viene eseguito anche quando `tof_[i].dataReady()` o `floor_[i].colorDataReady()` restituisce `false`.
   - Con `SENSOR_PERIOD_MS = 20 ms` e `MAX_SENSOR_COUNT = 6`, ogni slot viene interrogato solo ogni `120 ms`. Con isteresi a 3 campioni sul colore, servono fino a `360 ms` oltre `SENSOR_STALE_MS` (`300 ms`), causando falsi `SensorLost` o mancata rilevazione tempestiva di nero/blu/argento.
   - Inoltre `m.imuValid` e `m.floorValid` non vengono mai invalidati in caso di timeout I2C o dati stantii (`now - m.floorAt > SENSOR_STALE_MS`), e non esiste un recupero hardware del bus I2C (9 impulsi su SCL con SDA bloccato basso) né re-init selettivo.
   - Azione (Fase 3): continuare il ciclo finché non si legge un sensore pronto (oppure eseguire un polling veloce multi-slot per tick con limite temporale per rispettare il ciclo da `10 ms`), aggiungere invalidazione su timeout (`SENSOR_STALE_MS`) e recupero bus I2C + stop motori su perdita di sensori critici.

3. **[ALTO] Deadlock di bring-up in `firmware/src/bringup.cpp`**
   - Linea 20: `if (!config::HARDWARE_CONFIRMED) { ... return; }` blocca **anche** `i2c_scan` e `sensor_test`.
   - Effetto: non è possibile usare `i2c_scan` sul banco per identificare la mappatura dei connettori `CN1..CN6` prima di aver impostato `HARDWARE_CONFIRMED = true`.
   - Azione (Fase 2): sbloccare gli ambienti di sola lettura (`i2c_scan` e `sensor_test`) anche con `HARDWARE_CONFIRMED = false`, mantenendo il blocco esplicito sugli attuatori (`motor_test`, `servo_test`, `led_test`) e introducendo timeout di sicurezza.

4. **[ALTO] Assenza di rilevazione stallo motori sul PCB attuale (`M1FB` e `SF` non collegati)**
   - Lo schema `Schematic_kirby_2026-11-13.pdf` non collega i pin `M1FB` (`pin 3` di `U3`), `M2FB` né `SF` (`pin 6` di `U3`) ad Arduino Mega (`U11`).
   - Effetto: `measurements.fault` resta sempre `false` e `measurements.current` resta `0.0`, annullando la protezione anti-stallo/sovracorrente in `main.cpp` e `motion.h`.
   - Azione (Fase 1/3): documentare le due opzioni elettriche (A = sola rilevazione software tramite stallo ToF/IMU/timeout, B = modifica hardware per cablare `M1FB`/`M2FB`/`SF` verso Mega) e implementare il candidato software configurabile senza simulare letture analogiche inesistenti.

5. **[ALTO] Convenzione segno rotazione in `firmware/include/control/motion.h`**
   - Il sistema di coordinate adotta `Heading`: `N=0, E=1, S=2, W=3` (`+90°` = rotazione oraria, CW).
   - `MotionController::turn()` calcola `error = heading_ - m.yaw` e comanda `motor_.target(-output, output)`. Se `M1` è il motore sinistro e `M2` il destro e `yaw` cresce in senso antiorario (convenzione standard IMU z-up), il comando spinge il robot nella direzione opposta (o genera instabilità in anello chiuso).
   - Azione (Fase 1/2/3): esplicitare chiaramente il sistema di riferimento, aggiungere parametri/test espliciti di polarità motore e asse Z IMU nella procedura di bring-up prima della prima corsa.

6. **[ALTO] Rischi elettrici sullo schema `Schematic_kirby_2026-11-13.pdf`**
   - **`+5V` su pin `5V` di Arduino Mega (`U11`)**: rischio di backfeed verso la porta USB quando l'alimentazione esterna o la Raspberry Pi sono collegate simultaneamente.
   - **`5V` sui canali I2C (`U2` TCA9548A + `CN1..CN6` + `U1` MPU-6050) e valori `RN1`/`RN2` mancanti**: rischio per sensori `3.3V`-only privi di regolatore/level-shifter e pull-up di valore ignoto.
   - **`U3` MC33926**: `VDD` (`pin 4, 9`), `D2` (`pin 5`), `SF` (`pin 6`), `VOUT` (`pin 7`), `M1FB` (`pin 3`) non collegati su schema (ambiguo rispetto alla Shield vs Carrier board Pololu); inoltre `U3` pinout e `12V-S` isolato dalla rete `12V` richiedono verifica fisica.
   - **`U2` TCA9548A (`RST`, `A0`, `A1`, `A2` flottanti)** e **pin mancanti su schema** (servo dispenser, LED identificazione, pulsante Start/LoP, eventuale sense `SW1`, Raspberry Pi UART/alimentazione).
   - Azione (Fase 1/6): creare `docs/RISCHI_ELETTRICI.md` e aggiornare `docs/OPEN_QUESTIONS.md`.

### Priorità MEDIA

7. **Discrepanza `TODO_SECONDS_PER_TILE` / timeout `HEARTBEAT` / riconnessione USB-Mega (`application.py`)**
   - Un'interruzione seriale >= `1.0 s` (`reconnect_delay_s`) genera `LinkLostError` -> `self.run.interrupt()` (`lop_count += 1`) e chiusura porta seriale. Alla riapertura su Arduino Mega, il segnale DTR resetta la MCU producendo un nuovo `BOOT`. Va gestito in modo esplicito nei test e nei log di stato.
   - Inoltre in `Application._scan_victims()`, `VictimDetector(...)` viene istanziato a ogni step invece che una volta sola in `__init__`.

8. **Complessità quadratica in `Planner.next_frontier()` (`raspberry/src/rescue/exploration.py`)**
   - Linea 80: `self.classification(start)` viene ricalcolata ad ogni iterazione del ciclo sulle candidate frontier (`O(N^2)` attraversamenti BFS per singolo step). Va memorizzata per singolo passo.

9. **Validazione schema `WorldMap.from_dict()` (`raspberry/src/rescue/world_map.py`) e gestione errori su stato corrotto**
   - `WorldMap.from_dict()` accede alle chiavi delle celle senza validazione difensiva completa; in `persistence.py` il parsing corrotto di `live.json` alza eccezione esplicita (corretto per `LOP_RESTORE.md`), ma conviene fornire diagnostica chiara e recupero esplicito nei test.

10. **Consumo RAM statica AVR e compatibilità Timer PWM**
    - `megaatmega2560` è già al `51.0%` di RAM statica (`4178 / 8192 B`); eventuali nuovi buffer o librerie I2C/debug devono mantenere ampio margine di stack senza allocazioni dinamiche nel loop di controllo.
    - I pin motori verificati sullo schema usano **Timer1** (`D12 = OC1B` per `M1PWM`) e **Timer2** (`D9 = OC2B` per `M2PWM`), mentre `Servo` su ATmega2560 usa **Timer5** (`D44..46`) e `millis()` usa **Timer0**: non ci sono conflitti diretti di timer con i servo, ma `Timer1` e `Timer2` hanno prescaler indipendenti che vanno allineati se si modifica la frequenza PWM.

11. **Margine timer luce di uscita (`LIGHT_DURATION_MS = 5000`) vs Regolamento Draft 2027**
    - Il regolamento (`RCJRescueMaze2027-draft.pdf`, p. 26) richiede *"at least 5 seconds"* di luce fissa sul tile di partenza per l'exit bonus (`LIGHT_DURATION_MS = 5000` ha margine `0 ms` rispetto a tolleranze di clock).
    - Conviene prevedere un piccolo margine (es. `5200 ms`, come già fatto per `BLUE_WAIT_MS = 5200`) e verificarlo rispetto al regolamento.
    - Inoltre `scoring.py` conta `SBV` solo sulle visite `== 1` alle blue tile (scelta conservativa rispetto alla regola 5.6.6/5.6.7).

### Priorità BASSA / DOCUMENTAZIONE

12. **Incongruenze Documentazione vs Schema e Codice**
    - `README.md`, `docs/ARCHITECTURE.md`, `docs/OPEN_QUESTIONS.md`, `docs/hardware/PINOUT.md`, `docs/hardware/CALIBRATION.md` e `docs/PRE_GARA_CHECKLIST.md` dichiarano ancora che gli schemi elettrici non sono disponibili e che tutti i pin motori sono `TODO`.
    - `Credits.md` cita solo Qoder AI e `prompt_antigravity_robot_maze_v2.md` non è presente nel repo (il file fornito dall'utente è `prompt_antigravity_kirbyborg.md`).
    - `docs/TESTING.md` contiene risultati datati `2026-11-13` con versioni ambiente non ancora aggiornate all'ambiente corrente.
    - Manca `.gitignore` (necessario per escludere `.venv/`, `firmware/.pio/`, `state/run-*`) e manca una pipeline CI (`.github/workflows/ci.yml`).

---

## 3. Tabella di Stato Attuale vs Da Fare (Sintesi Iniziale — aggiornata in Fase 6)

| Voce | Fatto e Verificato | Fatto ma NON verificato su HW reale | Da decidere / misurare dalla squadra |
| :--- | :--- | :--- | :--- |
| Compilazione AVR (7 env) + `native` + `pytest` | Sì (baseline locale) | — | — |
| Integrazione pinout motori & I2C da schema | Fase 1 | Verifica fisica su PCB | Scelta Shield/Carrier `U3`, `RN1/RN2`, backfeed `5V` |
| Mappatura `CN1..CN6` e sensori I2C | — | Tool `i2c_scan` pronto in Fase 2 | Quale sensore è su `CN1..CN6` e versi orientamento |
| Attuatori mancanti su schema | Prop. pin `TODO` | — | Pin fisici Servo, LED ID, Pulsante Start, `SW1`, Encoder |
| Stallo motori, calibrazioni e soglie visione | — | Logica software Fase 3–4 | `M1FB`/`SF`, geometria ruote/telaio, capture reali Pi |
