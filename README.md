# Rescue Maze 2027

Progetto Arduino Mega 2560 + Raspberry Pi per Rescue Maze: firmware cooperativo, protocollo COBS/CRC, mappa multilivello, esplorazione, persistenza LoP, scoring, visione OpenCV e simulazione sullo stesso collegamento binario.

**Per montare il robot seguire [`docs/GUIDA_MONTAGGIO.md`](docs/GUIDA_MONTAGGIO.md)**: connettori dei sensori, fili da aggiungere alla PCB, motori, alimentazione con due batterie, ordine delle prove al banco e calibrazione. Tutti i pin sono assegnati (`docs/hardware/PINOUT.md` → `firmware/include/pins.h`). Il firmware di gara non muove il robot finché la calibrazione al banco (`calibration`, tasto `v`) non ha misurato le velocità.

## Struttura

- `firmware/`: PlatformIO Mega, driver, controllo, protocollo e test Unity native.
- `raspberry/`: pacchetto Python `rescue`, configurazione e servizio systemd.
- `shared/`: specifica del protocollo e generatori riproducibili.
- `sim/`: ingresso alternativo al simulatore e 53 fixture di visione sintetiche con manifest.
- `tools/`: firmware di banco separati e procedure di calibrazione.
- `state/`: destinazione prevista per stato/log; non contiene una mappa preimpostata.
- `docs/`: architettura, regole, sicurezza, test e checklist in italiano.

## Installazione sul Raspberry Pi

Python **3.11 o superiore**, ambiente virtuale; eseguire dalla radice del progetto:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e './raspberry[dev]'
python -m pip install platformio
python shared/generate_protocol.py
python shared/generate_pins.py
python -m pytest raspberry/tests
python -m platformio run -d firmware -e megaatmega2560
python -m platformio test -d firmware -e native
```

PlatformIO richiede inoltre `python -m pip install platformio`; l'ambiente native richiede un compilatore C++17, normalmente GCC/Clang. Le versioni AVR/librerie verificate sono fissate nel file PlatformIO. Su Windows usare `py -3` e impostare `PYTHONPATH=raspberry/src` se il pacchetto non è installato. La macchina di sviluppo aveva Python 3.9: la suite è compatibile, ma questa non sostituisce la verifica del sistema Pi target.

## Simulazione

```sh
rescue simulate --seed 3 --width 4 --height 4
rescue simulate --seed 8 --width 6 --height 6 --levels 2
```

La topologia casuale resta privata al Mega virtuale; il controller apprende muri e pavimenti dalle osservazioni. L'iniezione delle vittime nel controller è un **sensore virtuale**, non una camera reale. Le camere/classificatori sono testati separatamente con immagini sintetiche, scala, ellissi moderate e tre frame coerenti; questo non misura accuratezza su una camera reale. Trasporto in memoria asincrono, frammentazione, CRC/COBS, ACK, retry e restore identici al collegamento reale. Non è un simulatore dinamico dei motori né un PTY.

`--time-scale 0.01` accelera solo le durate del Mega virtuale: una sosta blu vale 5,2 secondi logici, il LED 5 secondi logici. Il timer della run usa tempo reale e non viene accelerato. Ogni simulazione usa una directory nuova; una run esistente non è sovrascritta.

## Preparazione della run reale

1. Montare e cablare seguendo `docs/GUIDA_MONTAGGIO.md` (sezioni 1–7).
2. Prove al banco in ordine: `i2c_scan`, `sensor_test` (assi IMU), `motor_test`, `servo_test`, `led_test`, `calibration` (guida, sezione 8).
3. Scrivere le misure della guida (sezione 9) in `firmware/include/config.h` e `raspberry/config.yaml`, compresi i percorsi `/dev/v4l/by-path` delle telecamere.
4. Caricare il firmware operativo (`pio run -d firmware -e megaatmega2560 -t upload`) e chiudere `docs/PRE_GARA_CHECKLIST.md`.
6. Preparare un nuovo stato, quindi armare all'istante effettivo di inizio gioco/calibrazione:

```sh
rescue --config raspberry/config.yaml --state-dir state/run-01 new_run
rescue --config raspberry/config.yaml --state-dir state/run-01 arm
rescue --config raspberry/config.yaml --state-dir state/run-01 run
```

`arm --game-start-utc SECONDI_UNIX` permette di registrare l'istante ufficiale. `new_run` non avvia il timer. Il pulsante fisico avvia il movimento, non azzera il tempo. Nessun comando CLI, SSH, cambio configurazione o calibrazione durante la scoring run. `status` e `replay` sono strumenti di analisi; `end_run` rifiuta di modificare una run in movimento. Il timer scaduto arresta il controller.

Il servizio di esempio è in `raspberry/systemd/rescue.service`; adattare account `rescue`, installazione `/opt/rescue-maze-2027`, permessi seriale/video e stato `/var/lib/rescue-maze-2027` prima di abilitarlo. Non installa o modifica automaticamente servizi sul sistema.

## Stato e limiti della consegna

La build Mega e le suite Python/native sono state eseguite. Consultare `docs/TESTING.md` per risultati e prove ancora da fare. **Non è dichiarato un robot pronto gara né un test hardware-in-the-loop completato.** Restano necessarie verifiche degli schemi, calibrazione, prove fisiche, affidabilità elettrica/meccanica e validazione delle camere su stampe reali.

Il ri-orientamento post-LoP usa la mediana ToF su `wall_threshold_mm` configurabile (preferendo match senza muri `UNKNOWN`). In checkpoint simmetrici, dopo `BUTTON_PRESSED` (mai prima), `Controller._disambiguate()` esegue automaticamente un passo sicuro verso una tile visitata aperta in tutte le ipotesi con ritorno al checkpoint; se l'ambiguità permane si ferma in sicurezza. I segnali rampa/scale/dosso restano euristiche da calibrare sul robot fisico.

Il mirror Mega conserva 2 bit per cella, non il JSON completo in SRAM; tutto il JSON è trasferito e verificato da CRC32. Limiti: 2.048 celle e 60.000 byte per restore. Al superamento si resta fermi: non vengono troncate silenziosamente mappa o premi. Vedere `docs/ARCHITECTURE.md` e `docs/LOP_RESTORE.md`.

## Documentazione

- [Architettura](docs/ARCHITECTURE.md)
- [Protocollo](docs/PROTOCOL.md)
- [Ripartenza LoP](docs/LOP_RESTORE.md)
- [Test e risultati](docs/TESTING.md)
- [Calibrazione e banco](docs/hardware/CALIBRATION.md)
- [Checklist pre-gara](docs/PRE_GARA_CHECKLIST.md)
- [Verifica regole PDF](docs/RULES_CHECK.md)
- [Report finale e matrice prontezza](docs/FINAL_REPORT.md)
- [Audit report + Errata](docs/AUDIT_REPORT.md)
- [Regole](docs/RULES_SUMMARY.md)
- [Guida di montaggio](docs/GUIDA_MONTAGGIO.md)
- [Pinout](docs/hardware/PINOUT.md)
- [Domande hardware](docs/OPEN_QUESTIONS.md)
- [Crediti](Credits.md)
