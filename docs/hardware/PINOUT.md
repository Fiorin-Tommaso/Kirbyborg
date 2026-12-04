# Pinout e ricostruzione della PCB

## Stato dell'analisi

**Fase 1 — Schema elettrico principale integrato (`Schematic_kirby_2026-11-13.pdf`) + vista PCB (`116.586 mm × 130.302 mm`).**  
Lo schema principale fornito è stato verificato visivamente e via OCR ed è archiviato in `docs/hardware/inputs/Schematic_kirby_2026-11-13.pdf` insieme alla vista PCB top `docs/hardware/inputs/pcb_kirby_top_2026-11-13.jpg`. La seconda revisione `Schematic_Kirby_2026-11-13__1_.pdf` non è invece presente: il confronto tra revisioni rimane aperto.

Di conseguenza:

- i collegamenti leggibili su `Schematic_kirby_2026-11-13.pdf` (pin PWM/DIR motori, bus I2C principale `D20/D21`, mappatura dei canali 0–6 del TCA9548A verso `CN1..CN6` e `U1`, collegamenti `U12`/`SW1`) sono classificati come **certo** lato netlist schema (da confermare elettricamente su banco prima di abilitare `HARDWARE_CONFIRMED`);
- gli indirizzi I2C con pin di selezione non collegati sullo schema (`A0..A2` di `U2`, `AD0` di `U1`) sono classificati **dedotto** fino a scansione `i2c_scan`;
- l'associazione fisica dei connettori `CN1..CN6` ai singoli sensori (ToF VL53L1X / pavimento APDS9960 e loro orientamento sul telaio), il verso dei motori sinistra/destra e tutti i dispositivi assenti dallo schema restano **TODO**;
- **`D2` non viene assegnato, letto o scritto dal firmware** (pin 5 di `U3` non connesso sullo schema).

### Fonti

| Fonte | Stato | Uso |
|---|---|---|
| `docs/inputs/RCJRescueMaze2027-draft.pdf` | Disponibile, 32 pagine, aggiornato al 2026-09-08 | Regolamento |
| `docs/hardware/inputs/Schematic_kirby_2026-11-13.pdf` | **Disponibile e verificato** (1 pagina) | Netlist pinout Mega ↔ U3 / U2 / U1 / SW1 / CN1..CN6 |
| `docs/hardware/inputs/pcb_kirby_top_2026-11-13.jpg` | **Disponibile** (`116.586 mm × 130.302 mm`) | Controllo layout meccanico e serigrafie/fori |
| `Schematic_Kirby_2026-11-13__1_.pdf` | **Mancante** | Confronto revisioni non ancora eseguibile |
| [NXP MC33926 datasheet](https://www.nxp.com/docs/en/data-sheet/MC33926.pdf) | Verificato | Polarità elettrica di `D1`/`D2` e limiti PWM (≤ 20 kHz) |

Impronta SHA-256 del regolamento analizzato: `064cdfb33c52b6dbae14b4855583cc3dcb25d0a502b3d9fd6bcc02beaf7a6972`.

---

## Criterio di certezza

- **certo**: collegamento verificato direttamente su `Schematic_kirby_2026-11-13.pdf` o su datasheet ufficiale (richiede comunque verifica fisica al multimetro / `i2c_scan` sul banco prima della messa in moto).
- **dedotto**: conseguenza del circuito o default del chip (es. indirizzi I2C con pin di selezione non collegati), ancora da confermare sul banco.
- **TODO**: dato assente dallo schema o dipendente dal cablaggio esterno/meccanica; richiede misura o scelta della squadra.

---

## Tabella segnale → pin (`firmware/include/pins.h`)

`firmware/include/pins.h` è generato automaticamente da `shared/generate_pins.py` a partire da questa tabella.

- I simboli verificati sullo schema (`certo`) usano la forma `PIN_<nome> = numero`.
- I simboli non verificati mantengono il prefisso `TODO_PIN_...` e restano `UNASSIGNED_PIN = -1`.
- Qualsiasi riferimento a `D2` in un simbolo causa il fallimento immediato del generatore e dei test.

| Segnale | Componente / Net sullo schema | Simbolo / Pin Mega | Note | Certezza |
|---|---|---|---|---|
| `M1PWM` | `U11` pin 80 (`(PWM)12`) → `U3` pin 1 (`M1PWM`) | `PIN_M1_PWM = 12` | Timer1 `OC1B`; associare a motore sinistro/destro su banco | certo |
| `M1DIR` | `U11` pin 78 (`(PWM)10`) → `U3` pin 2 (`M1DIR`) | `PIN_M1_DIR = 10` | Verso logico (`LOW`/`HIGH`) da verificare con ruote sollevate | certo |
| `M2PWM` | `U11` pin 77 (`(PWM)9`) → `U3` pin 11 (`M2PWM`) | `PIN_M2_PWM = 9` | Timer2 `OC2B`; associare a motore sinistro/destro su banco | certo |
| `M2DIR` | `U11` pin 76 (`(PWM)8`) → `U3` pin 10 (`M2DIR`) | `PIN_M2_DIR = 8` | Verso logico (`LOW`/`HIGH`) da verificare con ruote sollevate | certo |
| `M1FB` | `U3` pin 3 (`M1FB`), `U3` senza `M2FB` su simbolo | `TODO_PIN_M1_FB` | Non connesso su `Schematic_kirby_2026-11-13.pdf` (`UNASSIGNED_PIN`) | TODO |
| `SF` | `U3` pin 6 (`SF`) | `TODO_PIN_MOTOR_SF` | Non connesso su `Schematic_kirby_2026-11-13.pdf` (`UNASSIGNED_PIN`) | TODO |
| `D2` | `U3` pin 5 (`D2`), `VDD` (pin 4, 9), `VOUT` (pin 7) | **Nessuna assegnazione** | Non connesso su schema; nessuna assegnazione né pilotaggio firmware | TODO |
| `SDA` | `U11` pin 62 (`(SDA)20`) → `SDA-A` → `U2` pin 3 (`SDA`) | 20 | Costante fissa `I2C_SDA_PIN = 20` | certo |
| `SCL` | `U11` pin 61 (`(SCL)21`) → `SCL-A` → `U2` pin 4 (`SCL`) | 21 | Costante fissa `I2C_SCL_PIN = 21` | certo |
| `RST` (`U2`) | `U2` pin 5 (`RST`) | `TODO_PIN_TCA9548A_RST` | Non connesso su schema (`UNASSIGNED_PIN`); verificare pull-up hardware interno/modulo | TODO |
| `INT` (`U1`) | `U1` pin 8 (`INT`) | `TODO_PIN_IMU_INT` | Non connesso su schema (`UNASSIGNED_PIN`); IMU letta in polling I2C | TODO |
| Servo dispenser | Non presente su schema | `TODO_PIN_SERVO` | Candidato consigliato: pin Timer5 (es. `D44`/`D45`/`D46`), nessun conflitto con PWM motori | TODO |
| Identification Light | Non presente su schema | `TODO_PIN_IDENTIFICATION_LIGHT` | Un solo dispositivo dedicato (es. GPIO digitale libero `D22..D29`), visibile all'arbitro | TODO |
| Pulsante start / LoP | Non presente su schema | `TODO_PIN_START_BUTTON` | Un solo pulsante binario visibile (con `INPUT_PULLUP` verso `GND`) | TODO |
| Interruttore taglio | `U12` + `SW1` tagliano `12V`, nessun segnale al Mega su schema | `TODO_PIN_POWER_CUT_SENSE` | Se il Pi sopravvive e Mega si spegne al taglio, non serve necessariamente GPIO; se serve telemetria, definire partitore | TODO |
| Encoder sinistro | Non presente su schema | `TODO_PIN_ENCODER_LEFT_A` | Solo se presenti encoder fisici; **vietato usare `D2`** (usare `D3`/`D18`/`D19`) | TODO |
| Encoder sinistro B | Non presente su schema | `TODO_PIN_ENCODER_LEFT_B` | Solo se presenti encoder fisici | TODO |
| Encoder destro A | Non presente su schema | `TODO_PIN_ENCODER_RIGHT_A` | Solo se presenti encoder fisici; **vietato usare `D2`** | TODO |
| Encoder destro B | Non presente su schema | `TODO_PIN_ENCODER_RIGHT_B` | Solo se presenti encoder fisici | TODO |

---

## Mappatura verificata del multiplexer I2C `U2` (`TCA9548A`)

Su `Schematic_kirby_2026-11-13.pdf`:
- `U2` è alimentato a `+5V` / `GND`; `A0` (pin 6), `A1` (pin 7), `A2` (pin 8) e `RST` (pin 5) risultano **non connessi**. Indirizzo I2C atteso `0x70` (**dedotto**, da confermare con `i2c_scan`).
- **Attenzione**: l'ordine tra i canali del multiplexer e la numerazione dei connettori `CN1..CN6` **non è lineare** (`ch1 -> CN3`, `ch2 -> CN2`, `ch5 -> CN4`).

| Canale `U2` | Pin `U2` | Net sullo schema | Destinazione PCB | Pinout connettore | Indirizzo / Stato | Certezza |
|---:|---|---|---|---|---|---|
| `0` | 9, 10 (`SD0`/`SC0`) | `SDA` / `SCL` | `CN1` | `1:GND, 2:+5V, 3:SDA, 4:SCL, 5:GND, 6:GND` | Sensore esterno `TODO` (`0x29`/`0x39`) | certo (cablaggio) / TODO (sensore) |
| `1` | 11, 12 (`SD1`/`SC1`) | `SDA1` / `SCL1` | `CN3` | `1:GND, 2:+5V, 3:SDA1, 4:SCL1, 5:GND, 6:GND` | Sensore esterno `TODO` (`0x29`/`0x39`) | certo (cablaggio) / TODO (sensore) |
| `2` | 24, 23 (`SD2`/`SC2`) | `SDA2` / `SCL2` | `CN2` | `1:GND, 2:+5V, 3:SDA2, 4:SCL2, 5:GND, 6:GND` | Sensore esterno `TODO` (`0x29`/`0x39`) | certo (cablaggio) / TODO (sensore) |
| `3` | 22, 21 (`SD3`/`SC3`) | `SDA3` / `SCL3` | `CN5` | `1:GND, 2:+5V, 3:SDA3, 4:SCL3, 5:GND, 6:GND` | Sensore esterno `TODO` (`0x29`/`0x39`) | certo (cablaggio) / TODO (sensore) |
| `4` | 20, 19 (`SD4`/`SC4`) | `SDA4` / `SCL4` | `CN6` | `1:GND, 2:+5V, 3:SDA4, 4:SCL4, 5:GND, 6:GND` | Sensore esterno `TODO` (`0x29`/`0x39`) | certo (cablaggio) / TODO (sensore) |
| `5` | 18, 17 (`SD5`/`SC5`) | `SDA5` / `SCL5` | `CN4` | `1:GND, 2:+5V, 3:SDA5, 4:SCL5, 5:GND, 6:GND` | Sensore esterno `TODO` (`0x29`/`0x39`) | certo (cablaggio) / TODO (sensore) |
| `6` | 16, 15 (`SD6`/`SC6`) | `SDA6` / `SCL6` | `U1` (`MOD-MPU-6050`) | `1:VCC(+5V), 2:GND, 3:SCL6, 4:SDA6` (`XDA/XCL/ADO/INT` nc) | MPU-6050 `0x68` (dedotto) | certo (canale `6`) / dedotto (addr) |
| `7` | 14, 13 (`SD7`/`SC7`) | — | Non connesso | — | Libero | certo |

---

## Alimentazione, Pull-up e Anomalie di Schema

| Elemento | Collegamento osservato sullo schema | Stato / Anomalia |
|---|---|---|
| `U12` + `SW1` | `U12` pin 2 → `GND`; `U12` pin 1 → `SW1` pin 2 (SPDT); `SW1` pin 1 → `12V` (`SW1` pin 3 nc) | È l'ingresso batteria + interruttore generale `12V` (non è "TCA9548A INTERNAL") |
| `12V-S` / `GND-S1` | Piazzole isolate sul foglio schema | Net `12V-S` non risulta collegata a `12V` sullo schema: verificare se intenzionale o errore di net |
| `5V-S` / `GND-S2` | `5V-S` su `+5V`, `GND-S2` su `GND` | Probabile ingresso/uscita regolatore `5V`; il `+5V` entra sul pin `5V` di `U11` (rischio backfeed USB) |
| `RN1`, `RN2` | Due banchi resistivi 8 pin connessi a `+5V` e alle linee I2C | **Valori ohmici non indicati sullo schema**: verificare col multimetro |
| `U3` (`MC33926`) | Nome blocco `Dual MC33926 Motor Driver Shield`, simbolo carrier; `VIN`=`12V`, `GND`, `M1PWM`, `M1DIR`, `M2PWM`, `M2DIR` | `VDD`, `VOUT`, `D2`, `SF`, `M1FB` non connessi: verificare se sulla PCB fisica è montata la Shield completa o una Carrier Pololu |

---

## Analisi Timer PWM e Compatibilità ATmega2560

| Risorsa ATmega2560 | Pin associati | Uso nel firmware Kirbyborg | Note di compatibilità |
|---|---|---|---|
| **Timer0** (8 bit) | `D4`, `D13` | Sistema Arduino (`millis()`, `micros()`, `delay()`) | Non modificare i prescaler di Timer0 |
| **Timer1** (16 bit) | `D11`, **`D12` (`OC1B`)** | **`PIN_M1_PWM = 12`** (`analogWrite` ~490 Hz default) | Nessun conflitto con `Servo` |
| **Timer2** (8 bit) | **`D9` (`OC2B`)**, `D10` (`OC2A`, usata come GPIO `M1DIR`) | **`PIN_M2_PWM = 9`** (`analogWrite` ~490 Hz default) | Se si modifica la frequenza PWM oltre il default ~490 Hz, allineare entrambi i prescaler Timer1 e Timer2 entro il limite MC33926 (20 kHz) |
| **Timer3 / Timer4** (16 bit) | `D2,D3,D5` / `D6,D7,D8` (`D8` usato come GPIO `M2DIR`) | Liberi (`D2` vietato, `D8` digitale) | Disponibili per eventuali estensioni |
| **Timer5** (16 bit) | `D44`, `D45`, `D46` | Libreria standard `Servo` (primo timer allocato su Mega) | `TODO_PIN_SERVO` può usare `D44..D46` senza interferire con `D9` e `D12` |

---

## Verifica specifica di `D2`

Il datasheet NXP MC33926 (tabella pin, pag. 5) definisce `D2` come **Disable input 2 (active-low)**:
- `D2 = LOW`: `OUT1` e `OUT2` in alta impedenza (motori disabilitati);
- `D2 = HIGH`: uscite abilitate;
- su `Schematic_kirby_2026-11-13.pdf` il pin 5 (`D2`) di `U3` è **non connesso**.

Poiché il comportamento reale dipende dal fatto che la squadra monti una Shield Pololu (che può avere pull-up/jumper propri) oppure un Carrier singolo con ponte su `VDD`/`D2` o filo volante, **`D2` resta completamente escluso dal firmware**.

---

## Confronto delle due revisioni dello schema

La seconda revisione `Schematic_Kirby_2026-11-13__1_.pdf` non è disponibile. Non appena fornita, andranno confrontati:
1. hash e metadati;
2. componenti, net e valori di `RN1`/`RN2`, `U3`, `12V-S`, alimentazione `+5V` e connettori aggiunti;
3. aggiornamento di questa tabella senza sovrascrivere dati non verificati.
