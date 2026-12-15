# Pinout e ricostruzione della PCB

## Stato

Lo schema `Schematic_Kirby_2026-11-13.pdf` e la sua riesportazione `Schematic_Kirby_2026-12-15.pdf` hanno **lo stesso contenuto** (verificato byte per byte: cambia solo l'altezza pagina di 0,7 pt). Lo stesso vale per il layout PCB (`PCB_PCB_Kirby_2026-11-13_1.pdf` / `PCB_PCB_Kirby_2026-12-15.pdf`: stessi fori e stesse piste, solo ordine di disegno diverso).

Dal 2026-12-15 la squadra ha delegato tutte le scelte di cablaggio non presenti sullo schema (incluso `D2`). Quelle scelte sono marcate **decisione** e vanno realizzate seguendo [`docs/GUIDA_MONTAGGIO.md`](../GUIDA_MONTAGGIO.md).

## Criterio di certezza

- **certo**: letto sullo schema o sul datasheet.
- **decisione**: filo/ponticello da aggiungere a mano, deciso in fase di progetto (vedi guida di montaggio).
- **dedotto**: conseguenza elettrica da verificare al banco (`i2c_scan`).
- **TODO**: non usato su questo robot.

`shared/generate_pins.py` genera `firmware/include/pins.h` solo dalle righe `certo` e `decisione`.

## Tabella segnale → pin

| Segnale | Componente/pin | Pin Mega | Note | Certezza |
|---|---|---:|---|---|
| `M1PWM` (cingolo sinistro) | U3 pin 1 | `TODO_PIN_M1_PWM = 12` | Timer1 `OC1B`, già sulla PCB | certo |
| `M1DIR` (cingolo sinistro) | U3 pin 2 | `TODO_PIN_M1_DIR = 10` | Già sulla PCB | certo |
| `M2PWM` (cingolo destro) | U3 pin 11 | `TODO_PIN_M2_PWM = 9` | Timer2 `OC2B`, già sulla PCB | certo |
| `M2DIR` (cingolo destro) | U3 pin 10 | `TODO_PIN_M2_DIR = 8` | Già sulla PCB | certo |
| `D2` (abilitazione driver) | U3 pin 5 | `TODO_PIN_MOTOR_D2 = 7` | Filo U3 pin 5 → Mega D7. Il firmware lo tiene BASSO all'avvio e lo alza solo a driver configurato | decisione |
| `SF` (guasto driver) | U3 pin 6 | `TODO_PIN_MOTOR_SF = 6` | Filo U3 pin 6 → Mega D6, letto con `INPUT_PULLUP`, attivo basso | decisione |
| `M1FB` (corrente cingolo sx) | U3 pin 3 | `TODO_PIN_M1_FB = 54` | Filo U3 pin 3 → Mega A0 (pin 54). 525 mV/A | decisione |
| `M2FB` | U3 (assente) | — | Il componente U3 non espone `M2FB`: stallo destro rilevato via IMU/ToF | certo |
| `VDD` (U3 pin 4 e 9) | U3 | +5V | Ponticello verso `+5V` (alimentazione logica del driver) | decisione |
| `VOUT` (U3 pin 7) | U3 | — | Lasciare scollegato | certo |
| Pulsante start | esterno | `TODO_PIN_START_BUTTON = 22` | Pulsante tra D22 e GND (`INPUT_PULLUP`) | decisione |
| Identification Light | esterno | `TODO_PIN_IDENTIFICATION_LIGHT = 24` | D24 → resistenza 220 Ω → LED → GND | decisione |
| Servo dispenser | esterno | `TODO_PIN_SERVO = 26` | Segnale su D26; alimentazione dal +5V della PCB | decisione |
| `RST` mux (U2 pin 5) | U2 | `TODO_PIN_TCA9548A_RST = 28` | Filo U2 pin 5 → Mega D28; il firmware lo tiene ALTO e lo pulsa per sbloccare il bus | decisione |
| `A0`, `A1`, `A2` (U2 pin 6–8) | U2 | GND | Ponticelli a GND → indirizzo `0x70` | decisione |
| `AD0` (U1 pin 7) | U1 | GND | Ponticello a GND → indirizzo `0x68` | decisione |
| Interruttore taglio | `SW1` | — | `SW1` spegne motori **e** Mega; il Pi (batteria separata) rileva la perdita del collegamento, quindi `TODO_PIN_POWER_CUT_SENSE` non serve | decisione |
| Encoder | assenti | — | Cingoli senza encoder: `TODO_PIN_ENCODER_LEFT_A`, `TODO_PIN_ENCODER_LEFT_B`, `TODO_PIN_ENCODER_RIGHT_A`, `TODO_PIN_ENCODER_RIGHT_B` non usati | TODO |
| `SDA` | U11 pin 62 → U2 pin 3 | 20 | Bus I2C principale verso il mux | certo |
| `SCL` | U11 pin 61 → U2 pin 4 | 21 | Bus I2C principale verso il mux | certo |
| Seriale Pi ↔ Mega | USB | — | Cavo USB **solo dati** (5 V interrotto), vedi guida | decisione |

## Mux TCA9548A → connettori (certo, dallo schema)

| Canale mux | Connettore | Sensore collegato (decisione) | Direzione nel firmware |
|---:|---|---|---|
| 0 | CN1 | VL53L1X frontale **sinistro** | `DIR_FRONT_LEFT` |
| 2 | CN2 | VL53L1X frontale **destro** | `DIR_FRONT_RIGHT` |
| 1 | CN3 | VL53L1X **lato destro** | 1 (destra) |
| 5 | CN4 | VL53L1X **lato sinistro** | 3 (sinistra) |
| 3 | CN5 | APDS9960 colore **sinistro** (sotto, davanti) | `FLOOR_LEFT` |
| 4 | CN6 | APDS9960 colore **destro** (sotto, davanti) | `FLOOR_RIGHT` |
| 6 | U1 | MPU-6050 (IMU) | — |
| 7 | — | libero | — |

Il canale non coincide con il numero del connettore (es. CN2 è sul canale 2 ma CN3 sul canale 1): è già gestito in `config.h`, chi monta deve solo seguire i numeri **CN**.

Pin dei connettori CN1–CN6: 1 = `GND`, 2 = `+5V`, 3 = `SDA`, 4 = `SCL`, 5–6 = `GND`/non usati. Il pin 1 è il pad quadrato.

## Note elettriche

1. **`D2` (MC33926):** ingresso di disabilitazione attivo basso: deve stare ALTO per far girare i motori. Senza il filo verso D7 i motori restano fermi (sicuro ma inutilizzabile).
2. **Timer PWM:** `M1PWM = 12` usa Timer1, `M2PWM = 9` usa Timer2; `Servo.h` usa Timer5. Nessun conflitto.
3. **Livelli logici:** CN1–CN6, U1 e U2 sono alimentati a `+5V` con pull-up `RN1/RN2` a `+5V`. I moduli sensore devono avere regolatore e traslatore di livello a bordo (vedi guida, sezione 4).
4. **`RST` del TCA9548A:** pilotato dal Mega (D28), quindi non dipende da una resistenza di pull-up sul modulo.
5. **Alimentazione:** il `+5V` della PCB arriva da un regolatore step-down 12 V → 5 V collegato tra i pad `12V-S/GND-S1` (ingresso) e `5V-S/GND-S2` (uscita). Vedi guida, sezione 2.
