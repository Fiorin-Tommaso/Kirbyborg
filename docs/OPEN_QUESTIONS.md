# Domande aperte, assunzioni e placeholder

## Decisioni prese (2026-12-15)

La squadra ha delegato tutte le scelte elettroniche e di cablaggio. Sono documentate in [`GUIDA_MONTAGGIO.md`](GUIDA_MONTAGGIO.md) e [`hardware/PINOUT.md`](hardware/PINOUT.md):

- **Sensori:**
  - CN1 ToF avanti-sinistra, CN2 ToF avanti-destra, CN3 ToF lato destro, CN4 ToF lato sinistro;
  - CN5 e CN6 colore sotto davanti, sinistro e destro;
  - IMU U1 sul canale 6;
  - **nessun ToF posteriore**.
- **Pin:**
  - D2 → D7, SF → D6, M1FB → A0;
  - start D22, LED D24, servo D26, RST mux D28;
  - A0–A2 del mux e AD0 dell'IMU a GND, VDD di U3 a +5V.
- **Motori:** M1 = cingolo sinistro, M2 = cingolo destro; versi verificati al banco (`motor_test`).
- **Alimentazione:**
  - due batterie 12 V;
  - regolatore 12→5 V ≥ 3 A tra i pad `12V-S` e `5V-S` della PCB;
  - Pi con batteria e regolatore propri;
  - USB Pi↔Mega solo dati.
- **IMU:** orientamento libero, assi trovati al banco (`sensor_test` `a`/`n`) e scritti in `IMU_UP_AXIS` / `IMU_FORWARD_AXIS`.
- **Dispenser:** un servo bilaterale, 12 kit.
- **Telecamere:** 2 USB laterali (lato 3 sinistra, lato 1 destra).
- **Encoder:** assenti. Lo stallo è rilevato via software (ToF/IMU, rilevatore di Denis Gaspari).
- **Campo:** mappa interna 26×26×3 (entro il limite di 2048 celle dello specchio del Mega).

## Valori da misurare sul robot finito

Stime attualmente nel codice, da sostituire con misure reali (guida, sezione 9):

| Valore | Stima |
|---|---|
| `FRONT_TOF_OFFSET_MM` | 85 |
| `SIDE_TOF_SPAN_MM` | 150 |
| `SIDE_TOF_FORWARD_OFFSET_MM` | 0 |
| `seconds_per_tile` / `seconds_per_turn` | 3,0 / 2,0 |
| Angoli del servo | 90 / 30 / 150 |
| Percorsi `/dev/v4l/by-path` delle due telecamere | `TODO_`: bloccano la partenza in gara finché non sono compilati |

Le velocità, il PWM minimo di rotazione, il gyro bias e le soglie nero/argento sono misurati dal firmware `calibration` e salvati in EEPROM.

## Da confermare quando arriva l'hardware

1. **Moduli sensore compatibili 5 V:** la PCB porta 5 V e pull-up a 5 V sui connettori. La guida (sezione 1) elenca i moduli adatti.
2. **Modulo MC33926:** se ha un pin `EN`, va a +5V. Se `VDD` è già collegato sul modulo, il filo a mano è innocuo.
3. **Tensione nominale dei motori:** con motori da 6 V non superare `maxPwm` 130.

## Chiarimento regolamentare da porre all'arbitro / comitato

- **Q-REG-SBV (`§5.6.6`, `§5.6.7`, `§5.6.12`, pp. 25–26):**
  - Il regolamento definisce il punteggio di visita blu: 30 alla prima visita, −10 per rivisita, minimo 0.
  - Non dice però se una tile blu rivisitata continui a valere `SBV = 1` nel Reliability Bonus e nell'Exit Bonus.
  - Il codice usa di default `sbv_counts_revisited_tiles = true` (`len(ledger["blue"])`) e supporta l'opzione `false` per confronto.
  - Chiedere conferma scritta al comitato/arbitro prima della gara.
