# Crediti, licenze e dichiarazione di assistenza esterna

## Dichiarazione regolamentare

In conformità al regolamento RoboCupJunior Rescue Maze 2027 (**§1.4.3 "Sharing Team Resources" e §1.4.4 "Plagiarism Guidelines", p. 10; §4.4.7, p. 22**):
- tutto il codice sorgente viene consegnato prima della gara;
- ogni codice di terze parti e ogni assistenza esterna ricevuta vengono dichiarati esplicitamente di seguito;
- la squadra rimane responsabile della comprensione, modifica, verifica fisica e difesa tecnica in sede di intervista di tutto il software e dell'hardware.

## Materiali di riferimento

- **Regolamento:** `docs/inputs/RCJRescueMaze2027-draft.pdf` (32 pagine, aggiornato al 2026-09-08, SHA-256 `064cdfb33c52b6dbae14b4855583cc3dcb25d0a502b3d9fd6bcc02beaf7a6972`).
- **Schemi PCB:** `docs/inputs/Schematic_Kirby_2026-11-13.pdf` e `docs/inputs/PCB_PCB_Kirby_2026-11-13_1.pdf`.
- **Datasheet MC33926 (NXP):** definizione elettrica del pin `D2` attivo basso (`https://www.nxp.com/docs/en/data-sheet/MC33926.pdf`).

## Librerie di terze parti e licenze

Versioni fissate in `firmware/platformio.ini` e `raspberry/pyproject.toml` (le licenze vanno verificate nei rispettivi pacchetti prima della distribuzione binaria):

| Componente | Versione fissata | Licenza dichiarata dal progetto upstream |
|---|---|---|
| Arduino AVR Core / `arduino-libraries/Servo` | `atmelavr@5.3.0` / `Servo@1.3.0` | LGPL-2.1 |
| `adafruit/Adafruit MPU6050` | `2.2.9` | BSD-3-Clause |
| `adafruit/Adafruit APDS9960 Library` | `1.3.1` | BSD-3-Clause |
| `adafruit/Adafruit VL53L1X` | `3.1.2` | BSD-3-Clause |
| `adafruit/Adafruit BusIO` | `1.17.4` | MIT |
| `adafruit/Adafruit Unified Sensor` | `1.1.15` | Apache-2.0 |
| `robtillaart/TCA9548` | `0.3.2` | MIT |
| `throwtheswitch/Unity` (solo test nativi) | `^2.6.1` | MIT |
| `PyYAML` | `>=6.0` | MIT |
| `pyserial` | `>=3.5` | BSD-3-Clause |
| `numpy` | `>=1.26` | BSD-3-Clause |
| `opencv-python-headless` | `>=4.9` | Apache-2.0 |
| `pytest` (solo dev/test) | `>=8.0` | MIT |
| `picamera2` (opzionale per CSI su Pi) | `>=0.3` | BSD-2-Clause |

## Assistenza AI dichiarata

- **Fase di sviluppo iniziale (2026-11-13):** implementazione iniziale del firmware, dell'applicazione Pi, del simulatore e della documentazione realizzata su richiesta della squadra con assistenza AI **Qoder** (come riportato nella consegna originale).
- **Fase A–B di revisione, audit e finalizzazione (2026-11-27 / 2026-12-11):** audit su codice/regolamento/schemi, correzioni F0–F6 (timer monotonic, SBV, soglie missione, classificazione flottante, disambiguazione post-LoP, telemetria v2 RGBC, refactoring C++/Python, suite test e documentazione finale) eseguiti su richiesta dell'utente con assistenza AI **Antigravity** (Google DeepMind, modello Claude Sonnet / Gemini 4 Hydrogen).

## Dati della squadra (da compilare prima dell'iscrizione)

- **Nome squadra / Paese / Membri / Ruoli tecnici:** `[DA COMPILARE A CURA DELLA SQUADRA]`
- **BOM, TDP, Poster, Video:** `[DA ALLEGARE ALLA CONSEGNA UFFICIALE]`
