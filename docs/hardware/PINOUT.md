# Pinout e ricostruzione della PCB

## Stato dell'analisi

**Milestone M0 — analisi parziale per allegati mancanti.** Nei materiali disponibili è presente il solo regolamento. I file `Schematic_Kirby_2026-11-13.pdf` e `Schematic_Kirby_2026-11-13__1_.pdf` non sono stati trovati; non è quindi stato possibile estrarne il testo, renderizzare le pagine, seguire i collegamenti o confrontare le due revisioni.

Di conseguenza:

- nessun collegamento della PCB è classificato come verificato visivamente;
- le informazioni riportate nel prompt sono trattate come **ipotesi da verificare**, non come netlist;
- non viene assegnato alcun pin numerico non supportato dagli allegati;
- `D2` non viene assegnato ad alcun pin del Mega.

### Fonti

| Fonte | Stato | Uso |
|---|---|---|
| `docs/inputs/RCJRescueMaze2027-draft.pdf` | Disponibile, 32 pagine, aggiornato al 2026-09-08 | Regolamento |
| `Schematic_Kirby_2026-11-13.pdf` | **Mancante** | Netlist e pinout non verificabili |
| `Schematic_Kirby_2026-11-13__1_.pdf` | **Mancante** | Confronto revisioni non eseguibile |
| Prompt di progetto | Disponibile | Elenco preliminare di componenti e net |
| [NXP MC33926 datasheet](https://www.nxp.com/docs/en/data-sheet/MC33926.pdf) | Verificato | Polarità elettrica di `D1`/`D2` |

Impronta SHA-256 del regolamento analizzato: `064cdfb33c52b6dbae14b4855583cc3dcb25d0a502b3d9fd6bcc02beaf7a6972`.

## Criterio di certezza

- **certo**: dato verificato direttamente su una fonte tecnica disponibile; per la PCB richiederà anche la verifica sullo schema o sulla scheda.
- **dedotto**: informazione fornita dal prompt o conseguenza dell'architettura, ancora da verificare sullo schema.
- **TODO**: dato assente, ambiguo o non determinabile; richiede una risposta o una misura.

## Tabella preliminare segnale → pin

I nomi `TODO_PIN_...` sono segnaposto per la successiva generazione di `firmware/include/pins.h`; non rappresentano assegnazioni elettriche.

| Segnale | Componente/pin | Pin Mega | Note | Certezza |
|---|---|---:|---|---|
| `M1PWM` | U3, ingresso PWM canale 1 | `TODO_PIN_M1_PWM` | Net indicata nel prompt; piedino U3 e routing da seguire sullo schema | TODO |
| `M1DIR` | U3, direzione canale 1 | `TODO_PIN_M1_DIR` | Verificare associazione al canale motore sinistro/destro | TODO |
| `M2PWM` | U3, ingresso PWM canale 2 | `TODO_PIN_M2_PWM` | Net indicata nel prompt; piedino U3 e routing da seguire sullo schema | TODO |
| `M2DIR` | U3, direzione canale 2 | `TODO_PIN_M2_DIR` | Verificare associazione al canale motore sinistro/destro | TODO |
| `M1FB` | U3, current sense canale 1 | `TODO_PIN_M1_FB` | Ingresso analogico; verificare fattore di conversione e presenza di `M2FB` | TODO |
| `SF` | U3, status flag | `TODO_PIN_MOTOR_SF` | Verificare se i flag dei due driver sono separati o collegati | TODO |
| `D2` | U3/carrier MC33926 | **Nessuna assegnazione** | Secondo il prompt non è connesso sulla PCB e sarà cablato con filo volante; destinazione da definire | TODO |
| `SDA` | U11 e U2, bus I2C principale | 20 | Funzione standard del Mega e valore indicato nel prompt; connessione PCB non verificata | dedotto |
| `SCL` | U11 e U2, bus I2C principale | 21 | Funzione standard del Mega e valore indicato nel prompt; connessione PCB non verificata | dedotto |
| `SDA1`/`SCL1` | CN1 tramite U2, canale 1 | Tramite mux | Un solo sensore con indirizzo fisso per canale; piedinatura CN1 da verificare | dedotto |
| `SDA2`/`SCL2` | CN2 tramite U2, canale 2 | Tramite mux | Numerazione logica del canale TCA da verificare: il nome net potrebbe non coincidere con l'indice 0–7 | dedotto |
| `SDA3`/`SCL3` | CN3 tramite U2, canale 3 | Tramite mux | Sensore e orientamento sconosciuti | dedotto |
| `SDA4`/`SCL4` | CN4 tramite U2, canale 4 | Tramite mux | Sensore e orientamento sconosciuti | dedotto |
| `SDA5`/`SCL5` | CN5 tramite U2, canale 5 | Tramite mux | Sensore e orientamento sconosciuti | dedotto |
| `SDA6`/`SCL6` | CN6 e possibilmente U1 | Tramite mux oppure bus principale | La ripetizione delle net è ambigua senza schema; verificare se MPU-6050 è dietro il mux | TODO |
| `A0`, `A1`, `A2` | U2, selezione indirizzo | Non necessariamente al Mega | Determinano l'indirizzo del mux, tipicamente nella famiglia `0x70`–`0x77`; valore non assunto | TODO |
| `RST` | U2, reset | `TODO_PIN_TCA9548A_RST` se pilotato | Verificare pull-up, collegamento a reset del Mega o GPIO | TODO |
| `XDA`, `XCL` | U1, bus ausiliario MPU-6050 | Non assegnato | Verificare se non connessi, usati o collegati ad altro | TODO |
| `AD0` | U1, selezione indirizzo MPU-6050 | Non necessariamente al Mega | Determina `0x68`/`0x69`; livello e routing sconosciuti | TODO |
| `INT` | U1, interrupt MPU-6050 | `TODO_PIN_IMU_INT` se collegato | Il polling resta possibile, ma il collegamento va verificato | TODO |
| `RN1`, `RN2` | Resistor network | Non applicabile | Probabili pull-up I2C secondo il prompt; valore, lati e tensione da verificare | dedotto |
| `12V`, `12V-S`, `15V-S` | Alimentazione | Non applicabile | Relazioni, regolatori e carichi non ricostruibili senza schema | TODO |
| `GND-S1`, `GND-S2` | SW1/alimentazione | Non applicabile | Verificare comune di massa e funzione dell'interruttore | TODO |
| `+5V` | Alimentazione logica | Non applicabile | Verificare sorgente, carico e compatibilità dei moduli | TODO |
| `TCA9548A INTERNAL` | U12, connettore 2 pin | Non assegnato | Funzione ignota; non collegare fino alla verifica | TODO |
| Servo dispenser | Connettore non presente nel prompt | `TODO_PIN_SERVO` | Modello servo, alimentazione e numero lati da definire | TODO |
| Identification Light | LED/display non presente nel prompt | `TODO_PIN_IDENTIFICATION_LIGHT` | Un solo dispositivo dedicato a vittime ed exit bonus | TODO |
| Pulsante start | Non presente nel prompt | `TODO_PIN_START_BUTTON` | Un solo pulsante fisico binario visibile all'arbitro | TODO |
| Interruttore taglio | Non presente nel prompt | `TODO_PIN_POWER_CUT_SENSE` se serve telemetria | Deve agire elettricamente su Mega e motori, non sul Pi; non richiede necessariamente un GPIO | TODO |
| Encoder sinistro | Non presente nel prompt | `TODO_PIN_ENCODER_LEFT_A`, `TODO_PIN_ENCODER_LEFT_B` | Numero canali e interrupt da definire solo se gli encoder esistono | TODO |
| Encoder destro | Non presente nel prompt | `TODO_PIN_ENCODER_RIGHT_A`, `TODO_PIN_ENCODER_RIGHT_B` | Numero canali e interrupt da definire solo se gli encoder esistono | TODO |
| Seriale Pi ↔ Mega | Mega `Serial` / Pi `/dev/ttyACM0` | USB, nessun GPIO aggiunto | Assunzione di lavoro USB; se UART su pin serve adattamento 5 V ↔ 3,3 V | dedotto |
| Camera | Raspberry Pi | Non applicabile | Modello, CSI/USB, numero e posizione da definire | TODO |

## Verifica specifica di `D2`

Il datasheet NXP MC33926, tabella delle funzioni dei pin a pagina 5, definisce `D2` come **Disable input 2 (active-low)**:

- `D2 = LOW`: `OUT1` e `OUT2` sono in alta impedenza;
- per non disabilitare le uscite tramite `D2`, il segnale deve essere portato a `HIGH`;
- il datasheet indica un ingresso Schmitt trigger con circa 80 µA di sink e condizione predefinita disabilitata: il segnale non deve essere lasciato flottante.

Questa verifica riguarda **solo la polarità del chip**. Non stabilisce il circuito presente sul carrier Pololu, il livello logico ammesso dal cablaggio né il pin Mega da usare. Il collegamento volante sarà progettato dopo aver verificato schema, carrier e alimentazione; fino ad allora il firmware non conterrà alcuna assegnazione per `D2`.

## Confronto delle due revisioni dello schema

Non è possibile affermare che i due schemi siano identici o diversi. Quando saranno disponibili, la verifica comprenderà:

1. hash e metadati dei due file;
2. confronto del testo estratto per componenti, net e valori;
3. rendering delle pagine alla stessa risoluzione e confronto visivo;
4. controllo specifico di U1, U2, U3, U11, U12, CN1–CN6, RN1/RN2 e SW1;
5. registrazione di ogni differenza in questa tabella, senza sovrascrivere silenziosamente una revisione con l'altra.

## Output per la milestone successiva

`firmware/include/pins.h` è generato da questa tabella. Tutti i pin ignoti restano `UNASSIGNED_PIN=-1`. Solo dopo conferma esplicita, nella colonna Pin Mega mantenere il simbolo nella forma `SIMBOLO = numero` e impostare la certezza della riga a `certo`: il generatore accetta soltanto pin Mega 0–69 su righe verificate e rifiuta assegnazioni conflittuali. Non sostituire il simbolo con il solo numero. Non introdurre una voce D2: richiede istruzioni separate. I test del generatore usano esclusivamente numeri sintetici di fixture, non assegnazioni reali.
