# Calibrazione e prove di banco

## Condizioni obbligatorie

Queste prove sono solo pre-run, con supervisione e batteria motori scollegabile. Non modificare codice, EEPROM o configurazione durante la scoring run. La procedura passo passo per chi monta il robot è in [`../GUIDA_MONTAGGIO.md`](../GUIDA_MONTAGGIO.md), sezione 8: questo file ne è il riferimento tecnico.

Pin, connettori e cablaggio sono decisi (vedi [`PINOUT.md`](PINOUT.md)). I valori iniziali in `config::Calibration` sono stime: il firmware di gara **rifiuta ogni movimento** finché la calibrazione `v` non ha misurato le velocità (`motionCalibrated`, bit1 di `status_flags` in telemetria).

## Firmware di banco separati

Dalla radice del progetto, con PlatformIO installato (`--upload --port <porta>` per caricare, `--monitor` per leggere):

```sh
python tools/i2c_scan/run.py --upload --monitor --port COM5 --log-dir logs
python tools/run_bringup.py sensor_test --upload --port COM5
python tools/run_bringup.py motor_test --upload --port COM5
python tools/run_bringup.py servo_test --upload --port COM5
python tools/run_bringup.py led_test --upload --port COM5
python tools/run_bringup.py calibration --upload --port COM5
```

Il firmware operativo usa `main.cpp`; i sei ambienti di banco usano `bringup.cpp` e stampano testo sulla seriale. Non usare contemporaneamente il controller binario Pi e un firmware di banco. In ogni ambiente `x` ferma tutto.

| Ambiente | Comandi | Verifica |
|---|---|---|
| i2c_scan | `r` ripete a 100 kHz, `h` a 400 kHz | `tools/i2c_scan/run.py --analyze-log` confronta con il cablaggio atteso e stampa la mappa canali |
| sensor_test | `a` asse SU (robot in piano), `n` asse AVANTI (muso alzato) | ToF frontali/laterali, entrambi i sensori colore, yaw/pitch/roll, `up_g`, maschera sensori, corrente |
| motor_test | `1`/`2` sinistro avanti/indietro, `3`/`4` destro, `f`/`b` entrambi | Cingoli sollevati; verso, M1=sinistro, SF, corrente |
| servo_test | `l` rilascio sinistra, `r` rilascio destra | Un kit per ciclo, lato corretto |
| led_test | `l` lampeggio 5 s, `c` fisso 5 s | Luce ben visibile |
| calibration | `g` gyro, `t` PWM minimo rotazione + verifica segno, `v` velocità avanti/indietro con ToF frontale, `b` nero, `s` argento, `w` salva | Stampa la calibrazione corrente dopo ogni comando |

Il firmware operativo ricalibra il gyro a ogni accensione (circa 3 s, robot fermo; se il robot si muove la raccolta riparte) e rifiuta i movimenti con `BUSY` finché non ha finito. La calibrazione nero/argento usa **entrambi** i sensori colore: soglia nero = massimo dei due Clear + 10; soglia "sensore cieco" = un terzo del minimo; soglia argento = 90% del minimo.

Il dispenser è bilaterale (servo unico, 30° sinistra / 150° destra). Encoder assenti: odometria da velocità calibrata, corretta da muri laterali e muro frontale.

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
**Nota pre-run:** senza `reverseSpeedMmPerSecond` misurato (calibrazione `v`) il Mega non dichiara `motionCalibrated` e il Pi non avvia movimenti. Senza ToF posteriore, la retromarcia dopo una nera dura `(distanza percorsa + blackBrakeMarginMm) / reverseSpeedMmPerSecond`.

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

