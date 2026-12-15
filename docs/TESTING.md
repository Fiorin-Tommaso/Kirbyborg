# Test, risultati, copertura e limiti

## Stato sul branch `final` (2026-12-15)

Ambiente: Windows x64, Python 3.13.1, PlatformIO con toolchain AVR scaricata, zig 0.x (`pip install ziglang`) come compilatore C++17 per i test nativi.

| Verifica | Comando | Risultato |
|---|---|---|
| Firmware di gara | `pio run -d firmware -e megaatmega2560` | **SUCCESS**: RAM 4549/8192 B (55%), Flash 45298 B |
| 6 firmware di banco | `pio run -d firmware -e i2c_scan -e motor_test -e sensor_test -e servo_test -e led_test -e calibration` | **SUCCESS** tutti |
| Test Unity native | vedi sotto | **15/15** |
| Test Python | `cd raspberry && python -m pytest -o addopts="" -q` | **139 passati**, 1 saltato (pty solo POSIX) |
| Generatori | `python shared/generate_protocol.py`, `python shared/generate_pins.py` | Output identico ai file committati |

Test nativi senza gcc (su Windows `pio test -e native` non trova il compilatore). Unity viene scaricato da `pio pkg install -e native`:

```sh
cd firmware
U=.pio/libdeps/native/Unity/src
python -m ziglang cc -c $U/unity.c -I $U -o unity.o
python -m ziglang c++ -std=c++17 -I include -I $U test/test_native/test_protocol.cpp unity.o -o t.exe
./t.exe
```

Su Linux/Raspberry `pio test -d firmware -e native` funziona direttamente con gcc.

Nuovi test su `final`:
- **C++:** assi IMU (`imu_frame.h`), segni dei cingoli e deadband (`drive_mix.h`), allineamento al muro frontale, rilevatore di stallo, fusione dei due sensori colore, calibrazione nero/argento, coerenza geometria e mappa sensori.
- **Python:** `test_final_hardware.py` (soglie muro per lato, nessun ToF posteriore, `status_flags`, validazione config, mappa entro il limite del Mega) e `test_bringup_tools.py` (analizzatore I2C).

Le sezioni seguenti descrivono la Fase B (`audit/finalize`) e restano come storico.

## Ambiente verificato (Fase B — 2026-12-11)

- **Sistema:** Windows x64 (`win32`), Python **3.9.6** (`py -3.9`), `pytest 8.4.2`, `anyio 4.12.1`, `PyYAML`, `pyserial`, `numpy`, `opencv-python-headless`, `pypdf`.
- **Nota Python ≥ 3.11:** il pacchetto `raspberry/pyproject.toml` richiede Python ≥ 3.11 sul Raspberry Pi target; l'esecuzione locale su Python 3.9.6 non certifica il runtime 3.11+ sul Pi.
- **Limitazione toolchain C++/PlatformIO in questo ambiente:** `pio` 6.2.0 è presente, ma l'ambiente è **offline / privo di rete** e privo di compilatore `g++`/`gcc`/`avr-gcc` nel `PATH`. Pertanto:
  - `pio test -d firmware -e native` è **fallito** al download di `throwtheswitch/Unity @ ^2.6.1` (`HTTPClientError`).
  - `pio run -d firmware -e megaatmega2560` (e i 6 ambienti di bring-up) sono **falliti** al download di `arduino-libraries/Servo @ 1.3.0` (`HTTPClientError`).
  - `avr-size` sui binari modificati in F1/F2/F4 **non è stato eseguito** in questo ambiente: i valori `4.178 B` SRAM / `32.288 B` flash della versione precedente restano storici e vanno ricalcolati su una macchina con cache PlatformIO completa.
- **Nessuna prova hardware-in-the-loop né `--upload` è stata eseguita.**

## Confronto `TESTING.md` dichiarato (Fase A) vs eseguito (Fase B)

| Verifica | Dichiarato Fase A (2026-11-13) | Eseguito Fase B (2026-12-11) | Note |
|---|---|---|---|
| `shared/generate_protocol.py` | Passato | **Passato** (`protocol_gen.h`, `protocol_gen.py` v2) | Rigenerato con telemetria 32 B |
| `shared/generate_pins.py` | Passato | **Passato** (`M1PWM=12, M1DIR=10, M2PWM=9, M2DIR=8`) | Da `Schematic_Kirby_2026-11-13.pdf` |
| Suite Python originale | 80 passati | **80 passati** (più 40 nuovi test F2/F3/F5) | Richiesto `pythonpath = ["src"]` in `pyproject.toml` |
| Suite Python completa finale | — | **120 passati, 1 skippato** in `95,18 s` | 1 skippato su Win32: `test_serial_link_over_posix_pty_against_virtual_mega` (`pty.openpty()` solo POSIX; coperto su Win32 tramite `loop://`) |
| `pio test -d firmware -e native` | 8 passati | **Non eseguibile** (`HTTPClientError` offline su Unity) | Da rieseguire su host con cache/rete |
| `pio run -d firmware -e megaatmega2560` (+ 6 bring-up) | Riuscito (`4.178 B` SRAM) | **Non eseguibile** (`HTTPClientError` offline su Servo) | Da rieseguire su host con cache/rete + `avr-size` |

## Comandi eseguiti e copertura Python (Fase B)

```powershell
py -3.9 shared/generate_protocol.py
py -3.9 shared/generate_pins.py
cd raspberry; py -3.9 -m pytest tests -v --tb=short
# Risultato: 120 passed, 1 skipped in 95.18s
```

`pytest-cov` non è installato nell'ambiente offline; è stata misurata la copertura di istruzioni tramite modulo standard `trace.Trace` sul sottoinsieme `test_protocol`, `test_state_planner`, `test_f2_correctness`, `test_f3_disambiguation`, `test_f5_coverage`:

- **Totale sottoinsieme misurato:** **1.356 / 1.635 istruzioni (82,9%)**.
- Moduli ad alta copertura: `world_map.py` (95,4%), `exploration.py` (94,4%), `localization.py` (93,3%), `scoring.py` (92,5%), `codec.py` (92,0%), `run_state.py` (90,0%), `serial_link.py` (89,8%), `detector.py` (89,4%), `mission.py` (87,3%), `persistence.py` (83,9%), `application.py` (81,9%).
- **Righe non coperte rilevanti:**
  - `vision/camera.py` (0% nel sottoinsieme senza `test_vision.py`; `Picamera2` / `cv2.VideoCapture` hardware reali non presenti);
  - `cli.py` (40,5%: rami `run_hardware()`, `calibrate()` e CLI arg parsing su seriale fisica);
  - `config.py` (43,5%: `validate_for_hardware()` con config reale completa senza `TODO_*`);
  - `application.py` (rami camera reale vs `self.simulator`).

## Audit critico dei test esistenti (Sezione 3)

| File di test | Cosa asserisce davvero | Limiti / test tautologici o ciechi |
|---|---|---|
| `firmware/test/test_native/test_protocol.cpp` (8 test) | Verifica reale di CRC16, COBS, parser corrotto/overflow, `MapMirror`, `classifyFloor`, `FloorHysteresis`, `BlueGuard`, `Pid`. | **Non copre** `MotorDriver`, `SensorArray`, `MotionController`, `IdentificationLight`, `KitDispenser`, `main.cpp`. Quando i flag `HW_*_CONFIRMED` sono `false`, il codice di attuazione/I2C ritorna `false` in `begin()` senza esercitare i driver reali. |
| `raspberry/tests/test_protocol.py` (10 test) | Verifica reale di CRC16, COBS, framing, coerenza `protocol.yaml ↔ protocol_gen.*`, regole `generate_pins.py`. | Il test pin usa una riga sintetica (`pin 44`) per non dipendere dal pinout fisico. |
| `raspberry/tests/test_state_planner.py` (10 test) | Verifica reale di serializzazione 3D, SHA-256, LoP state/ledger, scoring, `heading_candidates`, `return_reserve`, `classification()`. | `test_wall_followers_classify_outer_ring_and_floating_center` usava una mappa completa, nascondendo `A4-1` (priorità 3 morta sulle frontiere incomplete). |
| `raspberry/tests/test_simulation.py` (9 test) | Verifica `FrameParser`, ACK/retry, reboot a chunk 2, esplorazione random 4×4 (`VirtualMega` su `QueueTransport`). | Non testa `PySerialTransport` né UART fisica (coperto in `test_f5_coverage.py`). |
| `raspberry/tests/test_recovery_mission.py` (11 test) | Verifica LoP su 4 orientamenti (checkpoint **non** simmetrico), multilivello, `Mission.rescue` con `RecordingLink`, deadline. | Non testava checkpoint simmetrici (nascondeva `A5-1`), né dipendenza della soglia tempo da `victim.health` (`A2-7`). |
| `raspberry/tests/test_vision.py` (40 test) | Verifica `VictimDetector`, `ColorClassifier`, 3-frame `Camera.detections()` mockato e 53 PNG sintetiche. | Immagini sintetiche OpenCV; non verifica luci reali, prospettiva estrema o stampe cartacee. |
| `test_f2_correctness.py`, `test_f3_disambiguation.py`, `test_f5_coverage.py` (41 test aggiunti) | Coprono timer monotonic + reboot Pi, `SBV` (entrambi i flag), `LIGHT_MARGIN_MS`, soglia `Mission` per salute, priorità flottanti, cache `classification()`, rientro impossibile, `resetCause`, `confidence` variabile, disambiguazione simmetrica in 4 rotazioni dopo `BUTTON_PRESSED`, `PySerialTransport` (`loop://` + `pty` POSIX), fuzz COBS/CRC 400 mutazioni, anelli adiacenti identici. | L'esecuzione fisica di motori, sensori I2C, riflesso nero e stampe reali resta esclusa fino a F1 completata e prove in pista. |

## Refactoring leggibilità (F4): metriche prima / dopo

| Metrica | Prima di F4 | Dopo F4 |
|---|---|---|
| Righe > 120 caratteri (C++ `firmware/`) | **85** | **0** |
| Righe > 120 caratteri (Python `raspberry/src/`) | **59** | **0** |
| Funzioni > 60 righe (C++ `main.cpp::command()`, `MotionController::tick()`) | **2** | **0** (spezzate in `handleRestore`, `handleCalibration`, `handleAction`, `tickTurning`, `tickRetreating`, `tickMoving`) |
| Funzioni > 60 righe (Python `raspberry/src/`) | **3** (`_disambiguate` 77, `_step` 64, `_handle` 84) | `0` in `_disambiguate`/`_step`/`_handle` (rimangono `run_loop` 63, `cli.main` 71, `generate_maze` 64, `_handle_restore` 65 per sola formattazione multi-riga) |
