# Calibrazione e prove di banco

## Condizioni obbligatorie

Queste prove sono esclusivamente pre-run, con supervisione e alimentazione motori scollegabile. Non modificare codice, EEPROM o configurazione durante la scoring run. Non assegnare né pilotare D2: il cablaggio resta in attesa di istruzioni esplicite.

I due schemi Kirby mancano. `pins.h` contiene placeholder `-1`; `HARDWARE_CONFIRMED`, `TODO_SENSOR_MAP_CONFIRMED`, `TODO_GEOMETRY_CALIBRATED` e `TODO_RAMP_CALIBRATED` restano falsi. I numeri iniziali in `Calibration` sono valori di sviluppo, non misure. Il flag hardware non sostituisce la verifica degli schemi.

1. Ricostruire i collegamenti usando `PINOUT.md`, schemi, continuità e datasheet dei moduli effettivi.
2. Verificare tensioni, masse, pull-up, level shifting e linea Pi separata.
3. Registrare la tabella pin e i canali sensore realmente verificati; rigenerare `shared/generate_pins.py`.
4. Verificare pin PWM compatibili, verso motori, protezioni SF/corrente e stop elettrico. Lasciare D2 invariato.
5. Abilitare soltanto i percorsi verificati, a motori inizialmente scollegati.

## Firmware di banco separati

Dalla radice del progetto, con PlatformIO installato:

```sh
python tools/run_bringup.py i2c_scan
python tools/run_bringup.py sensor_test
python tools/run_bringup.py motor_test
python tools/run_bringup.py servo_test
python tools/run_bringup.py led_test
python tools/run_bringup.py calibration
```

Sono compilazioni, non caricamenti automatici. Solo dopo verifica elettrica, sul banco, `--upload` richiede esplicitamente il caricamento. Il firmware operativo usa `main.cpp`; i sei ambienti di banco usano `bringup.cpp` e stampano testo sulla seriale. Non usare contemporaneamente il controller binario Pi e un firmware di banco.

| Ambiente | Azione | Verifica richiesta |
|---|---|---|
| i2c_scan | Scan cooperativo degli otto canali; `r` ripete | Indirizzi reali, nessun dispositivo duplicato contemporaneamente collegato |
| sensor_test | Letture ToF, yaw/pitch, floor/Clear e corrente | Orientamenti 0 avanti, 1 destra, 2 dietro, 3 sinistra; offset e freschezza |
| motor_test | Pulsante: PWM di banco basso per 600 ms; `x` arresta | Ruote sollevate; verso, PWM/DIR, corrente, SF, stop |
| servo_test | Pulsante: un rilascio lato 0; `x` annulla | Nessun inceppamento, kit visibile e vicino al bersaglio |
| led_test | Pulsante: blink per 5 s; `x` spegne | Una luce dedicata, 500 ms ON/500 ms OFF |
| calibration | `g` gyro, `b` nero, `s` argento, `w` salva EEPROM | Campioni validi e robot immobile; `x` arresta gli attuatori |

I comandi di calibrazione sul banco vanno eseguiti solo dopo aver verificato che le letture siano valide. Il firmware operativo rifiuta gyro senza IMU valida e campioni pavimento non freschi. La calibrazione gyro raccoglie 150 campioni: attendere il completamento prima di salvare.

Il dispenser implementato serve soltanto il lato 0. Un dispenser bilaterale, un secondo feedback motore o encoder richiedono dati reali e relativo backend, non soltanto un flag impostato a vero.

## Grandezze da misurare

| Grandezza | Destinazione | Metodo e criterio |
|---|---|---|
| Pin/connettori/indirizzi/canali | PINOUT, pins.h, config.h | Schema e continuità; scan separato per canale |
| Footprint, ruote, carreggiata, offset sensori | config.yaml e geometria di controllo | Misura fisica; altezza robot ≤25 cm e sensori sotto i muri |
| Gyro bias | Calibration.gyroBias, EEPROM | Robot fermo, superfici e temperature rappresentative |
| Velocità avanti | speedMmPerSecond | Più tile da 280 mm a PWM verificato, con errori e dispersione registrati |
| Velocità di retreat | reverseSpeedMmPerSecond | Misura alla potenza di retreat, con spazio posteriore verificato; zero disabilita retreat automatico |
| Frenata e offset nero | blackBrakeMarginMm, obstacleStopMm | Arresto prima di oltre metà footprint sulla nera, anche alla velocità massima autorizzata |
| PID e tolleranza svolta | headingKp/Ki/Kd, wallKp, turnToleranceDegrees | Svolte ±90/±180, ripetute su pavimenti diversi |
| Corrente | currentAmpsPerAdc, maxCurrentAmps | Strumento esterno; soglia sotto il limite effettivo del motore/driver |
| Colore pavimento | soglie Clear e classificatore | Nero/argento/blu/rosso/normale con luce variabile; isteresi e falsi rigetti |
| Rampe/scale/dossi | rampPitchDegrees, bumpAcceleration, levelTransitionHeightMm | Geometrie note di banco, confronto eventi e livello reale; non dedurre un piano da ogni variazione pitch |
| Servo | SERVO_HOME/RELEASE_DEG e tempi | Numero kit per ciclo, magazzino, arresto e rilascio visibile |
| Durate strategiche | seconds_per_tile, seconds_per_turn | Casi peggiori comprensivi di assestamento, ritardi e terreno; non solo media |

EEPROM conserva la struttura `Calibration` con magic e CRC16; boot counter separato a indirizzo 256. Al boot i dati validi EEPROM prevalgono sui valori iniziali di `config.h`: cambiare i default e ricompilare non aggiorna una calibrazione già salvata. La CLI non fornisce scrittura arbitraria dei coefficienti: impostarli con una procedura di banco verificata e registrarne il contenuto effettivo. Non cancellare EEPROM indiscriminatamente.

## Visione e distanza

Configurare `vision.cameras` come lista di descrittori con `device`, `side` relativo e `backend` (`usb` oppure `csi`). CSI richiede Picamera2 sul sistema Pi. Configurare `dispenser.camera_sides` con il lato erogatore fisico realmente raggiungibile da ogni camera; non copiare il mapping sintetico.

Raccogliere campioni BGR reali per tutti e cinque i colori: `black`, `red`, `yellow`, `green`, `blue`. `ColorClassifier.calibrate(samples)` produce riferimenti mediani LAB, da inserire in `vision.color_calibration`; una calibrazione incompleta è rifiutata. Confermare ordine colore delle camere, esposizione, bilanciamento e stampa reale prima di congelare i parametri.

Il detector rettifica ellissi moderate e richiede tre frame coerenti nel percorso camera. I test sintetici non misurano falsi positivi su pareti, ombre o poster reali. La distanza ToF è quella del muro nel relativo lato: calibrare offset e relazione con la vittima. Il solo valore ≤150 mm non dimostra geometricamente che robot e kit siano entro il raggio regolamentare.

Generazione dataset riproducibile, in una cartella nuova:

```sh
PYTHONPATH=raspberry/src python tools/generate_vision_dataset.py --output sim/vision-fixtures-new
```

La consegna include 53 PNG sintetici e `sim/vision-fixtures/manifest.json`, con seed, classe, rotazione e luminosità. Non contiene immagini di un campo di gara né un modello addestrato su quel campo.

## Registro di accettazione

Per ogni prova registrare data, operatore, revisione software, cablaggio, condizioni, strumenti, campioni, errore massimo e decisione. Ripetere nero/blu, watchdog, fault e LoP dopo qualsiasi modifica elettrica o meccanica. Le caselle della checklist rimangono vuote finché non esistono misure fisiche verificabili.

## Formula parametrica del riflesso nero (Rettifica 5)

Il criterio regolamentare (§5.4.4, §5.5.1.b, pp. 23–24) è che il robot **non entri con più di metà della propria impronta** nella tile nera. Indicando:
- $L_{\text{robot}}$: lunghezza totale del robot vista dall'alto [mm] (`TODO_ROBOT_FOOTPRINT_MM`)
- $d_{\text{bordo}\to\text{sensore}}$: distanza longitudinale dal bordo anteriore del robot al sensore pavimento anteriore [mm] (`TODO`)
- $v$: velocità di avanzamento reale a `maxPwm` [mm/s] (`speedMmPerSecond`)
- $t_{\text{loop}}$: periodo di polling sensore pavimento [s] (`SENSOR_PERIOD_MS = 0.020`)
- $t_{\text{integrazione}}$: tempo di integrazione APDS9960 [s] (`TODO`, misurato su registro/banco)
- $t_{\text{latenza}}$: eventuale ritardo di isteresi/controllo (`CONTROL_PERIOD_MS = 0.010`)
- $d_{\text{frenata}}$: spazio di arresto da velocità $v$ a fermo [mm] (`TODO`, misurato su pista)

La penetrazione massima nella tile nera all'arresto è:

$$d_{\text{ingresso}} = d_{\text{bordo}\to\text{sensore}} + v \cdot (t_{\text{loop}} + t_{\text{integrazione}} + t_{\text{latenza}}) + d_{\text{frenata}}$$

**Condizione di accettazione fisica:** $d_{\text{ingresso}} < \frac{L_{\text{robot}}}{2}$ (con margine di sicurezza per tolleranze ±10% e slittamento).
**Nota pre-run:** con `reverseSpeedMmPerSecond = 0` il controllo pre-gara `validate_for_hardware()` **blocca la partenza**; il fallback sicuro in emergenza resta arresto + evento `BlackAvoided`.

## Tabelle di calibrazione da compilare in loco

| Parametro | Valore misurato | Unità | Strumento / Note | Stato |
|---|---|---|---|---|
| Soglia `floorBlackClear` (APDS9960 Clear) | `TODO` | counts | Letture su tile nera vs normale | [ ] Da misurare |
| Soglia `floorSilverClear` (APDS9960 Clear) | `TODO` | counts | Letture su tile argento vs normale | [ ] Da misurare |
| Rapporti RGB blu (`floor` Blue) | `TODO` | R, G, B, Clear | Leggibili in telemetria v2 byte 24..31 | [ ] Da misurare |
| Rapporti RGB rosso (`floor` Red) | `TODO` | R, G, B, Clear | Leggibili in telemetria v2 byte 24..31 | [ ] Da misurare |
| Bias giroscopio (`gyroBias`) | `TODO` | deg/s | 150 campioni a robot fermo | [ ] Da misurare |
| Velocità lineare reale (`speedMmPerSecond`) | `TODO` | mm/s | Media su 5 × 280 mm a `maxPwm` | [ ] Da misurare |
| Velocità retromarcia (`reverseSpeedMmPerSecond` / `reverse_speed_mm_s`) | `TODO` | mm/s | Spazio posteriore libero verificato | [ ] Da misurare |
| Tempo e spazio di frenata ($t_{\text{frenata}}, d_{\text{frenata}}$) | `TODO` | ms / mm | Arresto da `speedMmPerSecond` su pista | [ ] Da misurare |
| Distanza reale di 1 tile (`TILE_MM`) | 280 ±10% | mm | Misura effettiva sul campo gara | [ ] Da verificare |
| Pitch rampe reali (`rampPitchDegrees`) | `TODO` | gradi | Pendenza rampa campo gara (≤ 25°) | [ ] Da misurare |
| Distanza sensore pavimento → bordo anteriore | `TODO` | mm | Metro / calibro sul telaio | [ ] Da misurare |

## Validazione visione con vittime stampate reali

1. Stampare smiley (harmed/stable/unharmed) e cognitive target in scala reale (4 cm e 5 cm) su carta opaca e fissarli su parete di prova a ~7 cm da terra.
2. Acquisire almeno 30 foto reali da ogni camera montata sul robot (varie angolazioni, distanze 8–15 cm, luce ambiente e flash).
3. Acquisire i 5 campioni colore (`black.png`, `red.png`, `yellow.png`, `green.png`, `blue.png`) e preparare `manifest.json` con le etichette reali (inclusi falsi positivi di muro vuoto / anelli identici adiacenti).
4. Eseguire lo script di validazione:
   ```sh
   python tools/validate_vision_prints.py --dataset <cartella_foto> --swatches <cartella_colori>
   ```
5. Inserire i riferimenti LAB generati in `raspberry/config.yaml` (`vision.color_calibration`) e scegliere `confidence_threshold` che garantisca `fpr = 0` e massimo recall.

