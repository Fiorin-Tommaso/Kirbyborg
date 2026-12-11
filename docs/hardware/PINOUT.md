# Pinout e ricostruzione della PCB

## Stato dell'analisi

**Analisi parziale su `Schematic_Kirby_2026-11-13.pdf` (1 pagina, vettoriale EasyEDA).**
Il secondo file `Schematic_Kirby_2026-11-13__1_.pdf` **non è presente** in `docs/inputs/`: non è quindi possibile confrontare le due revisioni.

Tutte le connessioni marcate `certo` sono state verificate visivamente sul rendering di `Schematic_Kirby_2026-11-13.pdf`. Tutto ciò che non compare sullo schema resta `TODO` e non viene assegnato nel firmware. `D2` non viene assegnato ad alcun pin del Mega.

### Fonti

| Fonte | Stato | Uso |
|---|---|---|
| `docs/inputs/RCJRescueMaze2027-draft.pdf` | Disponibile, 32 pagine, agg. 2026-09-08 | Regolamento |
| `docs/inputs/Schematic_Kirby_2026-11-13.pdf` | **Disponibile, 1 pagina** (90.529 B) | Netlist verificata visivamente |
| `docs/inputs/PCB_PCB_Kirby_2026-11-13_1.pdf` | **Disponibile, 1 pagina** | Layout PCB (ingombro 130,302 × 116,586 mm) |
| `docs/inputs/Schematic_Kirby_2026-11-13__1_.pdf` | **Mancante** | Confronto revisioni schematiche non eseguibile |
| [NXP MC33926 datasheet](https://www.nxp.com/docs/en/data-sheet/MC33926.pdf) | Verificato | Polarità `D1`/`D2` (attivo basso) e assenza `M2FB` su carrier a 17 pin |

Impronta SHA-256 del regolamento analizzato: `064cdfb33c52b6dbae14b4855583cc3dcb25d0a502b3d9fd6bcc02beaf7a6972`.

## Criterio di certezza

- **certo**: verificato direttamente sullo schema `Schematic_Kirby_2026-11-13.pdf` o sul datasheet.
- **dedotto**: conseguenza elettrica o assunzione di lavoro da verificare con misura / `i2c_scan`.
- **TODO**: dato assente sullo schema o non determinabile senza risposta hardware (Sezione 2).

## Tabella segnale → pin

I nomi `TODO_PIN_...` sono usati da `shared/generate_pins.py` per generare `firmware/include/pins.h`. Solo le righe con certezza `certo` ricevono un numero di pin; le altre restano `UNASSIGNED_PIN = -1`.

| Segnale | Componente/pin | Pin Mega | Note | Certezza |
|---|---|---:|---|---|
| `M1PWM` | U3 pin 1 (`M1PWM`) | `TODO_PIN_M1_PWM = 12` | U11 pin 80 (`12`, Timer1 `OC1B`) → U3 pin 1 | certo |
| `M1DIR` | U3 pin 2 (`M1DIR`) | `TODO_PIN_M1_DIR = 10` | U11 pin 78 (`10`) → U3 pin 2 | certo |
| `M2PWM` | U3 pin 11 (`M2PWM`) | `TODO_PIN_M2_PWM = 9` | U11 pin 77 (`9`, Timer2 `OC2B`) → U3 pin 11 | certo |
| `M2DIR` | U3 pin 10 (`M2DIR`) | `TODO_PIN_M2_DIR = 8` | U11 pin 76 (`8`) → U3 pin 10 | certo |
| `M1FB` | U3 pin 3 (`M1FB`) | `TODO_PIN_M1_FB` | Non connesso sullo schema; richiede cablaggio analogico se usato | TODO |
| `M2FB` | U3 (assente) | Non presente | Il carrier U3 a 17 pin non espone `M2FB`: stallo M2 rilevabile solo indirettamente (yaw/ToF/odometria) | certo |
| `SF` | U3 pin 6 (`SF`) | `TODO_PIN_MOTOR_SF` | Non connesso sullo schema; se cablato, attivo basso (`INPUT_PULLUP`) | TODO |
| `D2` | U3 pin 5 (`D2`) | **Nessuna assegnazione** | Non connesso sullo schema; richiede filo volante e istruzione esplicita prima di ogni assegnazione firmware | TODO |
| `VDD` (U3) | U3 pin 4, pin 9 | Non connesso sullo schema | **Attenzione:** entrambi i `VDD` di U3 risultano non collegati su `Schematic_Kirby_2026-11-13.pdf` — verificare sul carrier/PCB prima di alimentare | TODO |
| `SDA` | U11 pin 62 → U2 pin 3 (`SDA-A`) | 20 | Bus I2C principale del Mega verso TCA9548A (`U2`) | certo |
| `SCL` | U11 pin 61 → U2 pin 4 (`SCL-A`) | 21 | Bus I2C principale del Mega verso TCA9548A (`U2`) | certo |
| `SD0`/`SC0` | U2 pin 9/10 → `CN1` pin 3/4 (`SDA`/`SCL`) | Canale mux 0 | `CN1`: 1=`GND`, 2=`+5V`, 3=`SDA`, 4=`SCL`, 5=NC, 6=`GND`. Quale sensore è collegato resta `TODO` | certo |
| `SD1`/`SC1` | U2 pin 11/12 → `CN3` pin 3/4 (`SDA1`/`SCL1`) | Canale mux 1 | Nota: il canale 1 va a **CN3**, non CN2. Quale sensore è collegato resta `TODO` | certo |
| `SD2`/`SC2` | U2 pin 24/23 → `CN2` pin 3/4 (`SDA2`/`SCL2`) | Canale mux 2 | Nota: il canale 2 va a **CN2**, non CN3. Quale sensore è collegato resta `TODO` | certo |
| `SD3`/`SC3` | U2 pin 22/21 → `CN5` pin 3/4 (`SDA3`/`SCL3`) | Canale mux 3 | Nota: il canale 3 va a **CN5**. Quale sensore è collegato resta `TODO` | certo |
| `SD4`/`SC4` | U2 pin 20/19 → `CN6` pin 3/4 (`SDA4`/`SCL4`) | Canale mux 4 | Nota: il canale 4 va a **CN6**. Quale sensore è collegato resta `TODO` | certo |
| `SD5`/`SC5` | U2 pin 18/17 → `CN4` pin 3/4 (`SDA5`/`SCL5`) | Canale mux 5 | Nota: il canale 5 va a **CN4**. Quale sensore è collegato resta `TODO` | certo |
| `SD6`/`SC6` | U2 pin 16/15 → `U1` pin 4/3 (`SDA6`/`SCL6`) | Canale mux 6 | `U1` (`MOD-MPU-6050`) è dietro il mux sul canale **6** (`TODO_IMU_BUS_CHANNEL = 6`) | certo |
| `SD7`/`SC7` | U2 pin 14/13 | Canale mux 7 | Non connesso sullo schema | certo |
| `A0`, `A1`, `A2` | U2 pin 6, 7, 8 | Non connessi sullo schema | Tipicamente `0x70` se il modulo ha pull-down interni; verificare con `i2c_scan` | dedotto |
| `RST` | U2 pin 5 | `TODO_PIN_TCA9548A_RST` | Non connesso sullo schema; verificare se il modulo TCA9548A ha pull-up su `RST` | TODO |
| `AD0`, `INT`, `XDA`, `XCL` | U1 pin 7, 8, 5, 6 | Non connessi sullo schema | Con `AD0` flottante/pull-down su MOD-MPU-6050 l'indirizzo tipico è `0x68`; verificare con `i2c_scan` | dedotto |
| `RN1`, `RN2` | Reti resistori I2C | `+5V` pull-up | `RN1` tira a `+5V` `SDA/SCL/SDA1/SCL1`; `RN2` tira a `+5V` `SDA2..SCL4`. Verificare compatibilità 5 V dei moduli sensore collegati a CN1–CN6 | certo |
| `SW1`, `U12` | Interruttore e connettore 2 pin | Alimentazione `12V` | `U12` pin 1 → `SW1` pin 2; `SW1` pin 1 → `12V`. Presenti pad `12V-S`, `5V-S`, `GND-S1`, `GND-S2` | certo |
| Servo dispenser | Non presente sullo schema | `TODO_PIN_SERVO` | Cablaggio esterno alla PCB; modello, pin e alimentazione da confermare | TODO |
| Identification Light | Non presente sullo schema | `TODO_PIN_IDENTIFICATION_LIGHT` | Cablaggio esterno alla PCB; pin da confermare | TODO |
| Pulsante start | Non presente sullo schema | `TODO_PIN_START_BUTTON` | Cablaggio esterno alla PCB; pin da confermare | TODO |
| Interruttore taglio | Non presente sullo schema | `TODO_PIN_POWER_CUT_SENSE` | Telemetria opzionale; separazione Pi da verificare elettricamente | TODO |
| Encoder | Non presenti sullo schema | `TODO_PIN_ENCODER_LEFT_A`, `TODO_PIN_ENCODER_LEFT_B`, `TODO_PIN_ENCODER_RIGHT_A`, `TODO_PIN_ENCODER_RIGHT_B` | Assenti sullo schema; da confermare nella Sezione 2 | TODO |
| Seriale Pi ↔ Mega | Mega `Serial` / Pi `/dev/ttyACM0` | USB | Assunzione di lavoro USB; nessun pin UART assegnato | dedotto |

## Verifica specifica di `D2`, PWM, livelli logici e `RST`

1. **`D2` (MC33926):** Confermato non connesso su `Schematic_Kirby_2026-11-13.pdf` (U3 pin 5 flottante). Da datasheet NXP (p. 5), `D2` è attivo basso: con filo staccato o flottante le uscite vanno in alta impedenza (fail-safe passivo, salvo pull-up interno del carrier). Rimane fuori dal firmware fino a istruzione esplicita.
2. **Timer PWM:** `M1PWM = 12` usa **Timer1** (`OC1B`), `M2PWM = 9` usa **Timer2** (`OC2B`). `Servo.h` su Arduino Mega usa prima Timer5, quindi non entra in conflitto con un solo servo. La frequenza PWM di default `analogWrite()` è ~490 Hz su Timer1 e Timer2; il carrier MC33926 accetta fino a 20 kHz (un prescaler=1 darebbe ~31,4 kHz, oltre specifica; prescaler=8 darebbe ~3,92 kHz — da valutare solo dopo test su banco).
3. **Livelli logici 3,3 V / 5 V:** I connettori CN1–CN6 e U1 sono alimentati a `+5V` con pull-up `RN1/RN2` verso `+5V`. I moduli breakout (VL53L1X, APDS9960, MOD-MPU-6050) devono integrare regolatore e level shifter 5 V ↔ 3,3 V; chip nudi a 3,3 V si danneggerebbero.
4. **`RST` del TCA9548A:** Sullo schema è flottante; verificare che il breakout U2 abbia pull-up integrato su `RST`, altrimenti il mux può resettarsi casualmente.
5. **Alimentazione servo:** Non è presente su questa PCB; dovrà essere prelevata da un regolatore 5 V dedicato (non dal regolatore lineare del Mega) per evitare brown-out durante il rilascio kit.

## Confronto delle due revisioni dello schema

`Schematic_Kirby_2026-11-13__1_.pdf` **non è stato fornito**: non è possibile eseguire il confronto hash/testo/rendering fra le due revisioni. Appena disponibile verrà confrontato senza sovrascrivere i risultati di `Schematic_Kirby_2026-11-13.pdf`.
