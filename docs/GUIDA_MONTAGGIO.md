# Guida di montaggio Kirbyborg

Questa guida va tenuta aperta mentre montate il robot. Dice **dove va ogni filo e ogni sensore** e **in che ordine provare il robot**. Elenca anche **cosa misurare e scrivere nel codice**.

Le scelte di elettronica sono già prese: seguite le tabelle così come sono. Se qualcosa sul pezzo vero non corrisponde a quello che è scritto qui, fermatevi e annotatelo nella sezione 10. Non improvvisate.

Riferimenti: schema `docs/inputs/Schematic_Kirby_2026-11-13.pdf` (identico a quello del 2026-12-15), PCB `docs/inputs/PCB_PCB_Kirby_2026-11-13_1.pdf`, tabella pin [`hardware/PINOUT.md`](hardware/PINOUT.md).

---

## 0. Regole d'oro

1. **Mai collegare o scollegare fili con le batterie attaccate.** Prima staccate entrambe le batterie, poi toccate i fili.
2. **Prima di ogni prima accensione** misurate con il tester le uscite dei regolatori: devono dare **5,0 V ± 0,2 V**. Solo dopo collegate la PCB, il Mega o il Pi.
3. **Il cavo USB tra Raspberry e Arduino deve essere "solo dati"** (vedi sezione 2.3). Se dimenticate questo passaggio, due alimentazioni da 5 V finiscono collegate tra loro.
4. **Prove dei motori con i cingoli sollevati** dal tavolo (robot su un supporto) finché la sezione 8 non dice altrimenti.
5. Un solo programma alla volta sul Mega: o un firmware di banco (`tools/run_bringup.py`) o il firmware di gara (`main.cpp`).

---

## 1. Lista della spesa (oltre a quello che avete già)

| Quantità | Componente | Esempio | Note |
|---:|---|---|---|
| 1 | Regolatore step-down 12 V → 5 V, **≥ 3 A** | Pololu D24V30F5, oppure modulo LM2596 regolabile | Alimenta PCB, Mega, sensori, servo e LED |
| 1 | Regolatore step-down 12 V → 5 V, **≥ 5 A** | Pololu D24V50F5, oppure modulo XL4015 regolabile | Solo per il Raspberry Pi |
| 1 | Cavo USB-A → USB-B **solo dati**, oppure "USB power blocker" | Adattatore "USB 5V blocker", oppure cavo con il filo rosso tagliato | Sezione 2.3 |
| 2 | Fusibile 5 A con portafusibile (uno per batteria) | Fusibile lamellare auto 5 A | Subito dopo il connettore della batteria |
| 2 | LED bianchi ad alta luminosità + 2 resistenze 150 Ω | LED 5 mm bianchi | Illuminano il pavimento sotto i sensori di colore |
| 1 | LED (rosso o bianco, ben visibile) + resistenza 220 Ω | — | Luce di identificazione vittime |
| 1 | Pulsante normalmente aperto | — | Start / ripartenza dopo LoP |
| 1 | Servo micro, coppia metallica | MG90S | Distributore dei kit |
| — | Cavetti dupont maschio-femmina, guaina termorestringente, connettori per batterie (XT30/XT60) | — | — |

**Moduli sensore:** usate moduli **con regolatore e traslatore di livello a bordo**, perché la PCB porta 5 V ai connettori CN1–CN6.

| Sensore | Modulo da usare |
|---|---|
| VL53L1X | Pololu #3415, Adafruit #3967, o equivalenti con "VIN 2,6–5,5 V" scritto sulla scheda |
| APDS9960 | Adafruit #3595, o modulo con regolatore 3,3 V e traslatori sulle linee I2C. **No** ai moduli viola economici solo-3,3 V |

Se avete già un modulo e non sapete se regge 5 V, fotografatelo davanti e dietro e annotatelo nella sezione 10 prima di collegarlo.

---

## 2. Alimentazione: due batterie separate

```
BATTERIA A (12 V) ──fusibile 5A──► U12 (connettore batteria PCB) ──► SW1 (interruttore) ──► rete 12V
                                                                                    │
                                     ┌──────────────────────────────────────────────┤
                                     │                                              │
                              driver motori U3 (VIN)                   pad 12V-S / GND-S1
                                                                                    │
                                                                   REGOLATORE 1 (12→5 V, ≥3 A)
                                                                                    │
                                                                    pad 5V-S / GND-S2 = rete +5V
                                                                    (Mega pin 5V, CN1–CN6, mux, IMU,
                                                                     servo, LED, pulsante)

BATTERIA B (12 V) ──fusibile 5A──► REGOLATORE 2 (12→5 V, ≥5 A) ──► Raspberry Pi (USB-C o pin 5V/GND)

Raspberry Pi ◄── USB SOLO DATI (5 V interrotto) ──► Arduino Mega (porta USB-B)
```

### 2.1 Regolatore 1 (logica del robot)

1. **Prima di collegarlo alla PCB**, se è regolabile (LM2596), attaccatelo alla batteria e girate la vite finché il tester legge **5,0 V** in uscita. Poi staccate la batteria.
2. Collegate l'**ingresso** (IN+ / IN−) ai pad **`12V-S`** e **`GND-S1`** della PCB.
3. Collegate l'**uscita** (OUT+ / OUT−) ai pad **`5V-S`** e **`GND-S2`** della PCB.
4. Così la rete `+5V` della PCB alimenta il **pin 5V del Mega** (dal connettore doppio della PCB), i sensori, il mux, l'IMU, il servo e i LED.
5. **Non** collegate nulla al jack nero (barrel jack) del Mega e **non** usate il pin VIN del Mega.

### 2.2 Regolatore 2 (Raspberry Pi)

1. Regolatelo a **5,1 V** (il Pi tollera 4,75–5,25 V; meglio stare leggermente alti).
2. Ingresso alla batteria B (con fusibile e un interruttore separato se possibile).
3. Uscita al Pi tramite cavo USB-C (consigliato), oppure ai pin GPIO **2 (5V)** e **6 (GND)**.
4. Il Pi non dipende da SW1. Quando spegnete SW1 (motori + Mega), il Pi resta acceso. Si accorge che il Mega è sparito, lo tratta come una LoP e attende la ripartenza. È voluto.

### 2.3 Cavo USB solo dati (obbligatorio)

Il Mega è già alimentato dal regolatore 1. Se anche il Pi gli manda 5 V via USB, le due alimentazioni si collegano tra loro attraverso il Mega e una delle due rischia di danneggiarsi. Avete tre soluzioni, in ordine di preferenza:

- **Opzione A:** un adattatore "USB power blocker" tra il cavo e il Pi.
- **Opzione B:** aprire la guaina di un cavo USB, **tagliare solo il filo rosso** (5 V) e isolarlo. Bianco, verde, nero e schermo restano intatti.
- **Opzione C:** coprire con un pezzetto di nastro Kapton il **pin 1** (quello più esterno) del connettore USB-A.

La massa (GND) passa comunque nel cavo USB, ed è giusto così: Pi e Mega devono avere la massa in comune.

**Prova:** con la batteria A staccata e solo il Pi acceso, il LED "ON" del Mega deve restare **spento**.

### 2.4 Motori

| Uscita driver U3 | Motore |
|---|---|
| **M1A / M1B** | **Cingolo SINISTRO** (guardando il robot da dietro, col muso in avanti) |
| **M2A / M2B** | **Cingolo DESTRO** |

L'ordine dei due fili di ogni motore lo sistemiamo in prova (sezione 8.3): non serve indovinarlo ora.

**Tensione dei motori:** i motori ricevono 12 V, limitati dal software. Con `maxPwm = 110` su 255, ricevono in media circa 5 V. Se i motori sono da 6 V **non alzate `maxPwm` oltre 130**. Se sono da 12 V potete salire fino a 200. Annotate la tensione nominale dei motori nella sezione 10.

---

## 3. Fili da aggiungere a mano sulla PCB

Sono collegamenti che lo schema non prevede. Fateli con cavetto sottile (AWG 26–28) saldato, oppure con dupont se i pin sono accessibili.

| # | Da | A | A cosa serve |
|---:|---|---|---|
| 1 | U3 pin **5** (`D2`) | Mega **D7** | Abilita il driver motori. Senza questo filo i motori non si muovono mai |
| 2 | U3 pin **6** (`SF`) | Mega **D6** | Segnala un guasto del driver (corto o surriscaldamento) |
| 3 | U3 pin **3** (`M1FB`) | Mega **A0** | Misura la corrente del cingolo sinistro |
| 4 | U3 pin **4** e pin **9** (`VDD`) | rete **+5V** | Alimentazione logica del driver |
| 5 | U2 pin **5** (`RST` del mux) | Mega **D28** | Il Mega può resettare il mux se il bus I2C si blocca |
| 6 | U2 pin **6, 7, 8** (`A0, A1, A2`) | **GND** | Fissa l'indirizzo del mux a 0x70 |
| 7 | U1 pin **7** (`AD0` dell'IMU) | **GND** | Fissa l'indirizzo dell'IMU a 0x68 |
| 8 | Se il modulo driver ha un pin **`EN`** | rete **+5V** | Alcuni moduli MC33926 hanno EN: deve stare alto |

**Per i punti 4, 6, 7 e 8:** se usate moduli (non chip saldati) e il modulo ha già il ponticello o la resistenza giusta, la scansione della sezione 8.1 lo confermerà. In caso di dubbio fate comunque il filo: non fa danni.

**Pin 1 di ogni componente** = pad quadrato sulla PCB.

---

## 4. Sensori: quale connettore per quale sensore

**Seguite i numeri CN stampati sulla PCB.** Il firmware sa già quale canale del mux corrisponde a ogni CN: i canali non sono in ordine, ma è già gestito nel codice.

| Connettore | Sensore | Posizione sul robot | Direzione |
|---|---|---|---|
| **CN1** | VL53L1X (distanza) | **Davanti, a SINISTRA** | Punta in avanti |
| **CN2** | VL53L1X (distanza) | **Davanti, a DESTRA** | Punta in avanti |
| **CN3** | VL53L1X (distanza) | **Lato DESTRO** | Punta a destra, perpendicolare al robot |
| **CN4** | VL53L1X (distanza) | **Lato SINISTRO** | Punta a sinistra, perpendicolare al robot |
| **CN5** | APDS9960 (colore) | **Sotto, davanti a SINISTRA** | Guarda il pavimento |
| **CN6** | APDS9960 (colore) | **Sotto, davanti a DESTRA** | Guarda il pavimento |
| U1 | MPU-6050 (IMU) | Già sulla PCB | — |

Pin dei connettori CN1–CN6 (pin 1 = pad quadrato):

| Pin CN | Segnale | Filo del modulo |
|---:|---|---|
| 1 | GND | GND |
| 2 | +5V | VIN (o VCC) |
| 3 | SDA | SDA |
| 4 | SCL | SCL |

Gli altri pin del modulo (XSHUT, GPIO1, INT, ecc.) **restano scollegati**.

### 4.1 Come montare i sensori di distanza (VL53L1X)

- **Altezza:** tra **3 e 8 cm** dal pavimento, così vedono i muri (alti almeno 12,5 cm) e non il pavimento.
- **Perpendicolari:** quelli laterali a 90° esatti rispetto alla direzione di marcia; quelli frontali paralleli alla direzione di marcia. Un sensore storto di 5° sbaglia l'allineamento.
- **I due frontali:** il più possibile **distanti tra loro** (almeno 6 cm), alla stessa altezza e alla stessa distanza dal muso. Il robot li usa per raddrizzarsi davanti a un muro: se uno legge più dell'altro, il robot è storto.
- **I due laterali:** possibilmente **a metà lunghezza del robot**, cioè allineati con il centro di rotazione dei cingoli.
- **Niente davanti alla finestrella del sensore:** né plastica, né cavi, né bordi del telaio nel cono di circa 27°.
- Togliete la pellicola protettiva arancione/gialla dalla finestrella, se c'è.

### 4.2 Come montare i sensori di colore (APDS9960)

- **Davanti**, il più vicino possibile al muso: devono vedere la tile nera **prima** che metà robot ci sia sopra.
- **Distanza dal pavimento:** **5–10 mm**, la stessa per entrambi.
- **Distanza tra loro:** almeno 5 cm (uno a sinistra, uno a destra).
- **Accanto a ciascun sensore, un LED bianco** acceso sempre, che illumina il pavimento sotto il sensore.
  - Collegamento: `+5V → resistenza 150 Ω → LED (gamba lunga) → LED (gamba corta) → GND`. Prendete +5V e GND dal pin 2 e dal pin 1 dello stesso connettore CN.
  - Il LED deve illuminare il pavimento **non direttamente il sensore**: mettetelo di fianco, inclinato verso il basso.
- Se possibile, schermate i lati con una piccola "gonna" di cartoncino nero, per ridurre l'effetto della luce ambiente.

### 4.3 IMU (MPU-6050, U1 sulla PCB)

È già sulla PCB. Il firmware deve sapere quale asse del chip punta in alto e quale in avanti: lo scoprite con la procedura della sezione 8.2. Non dovete calcolare niente a mano.

**Unica regola:** la PCB deve essere fissata **rigida** al telaio (niente gommini morbidi), in piano o in verticale, con il chip allineato al robot (non ruotato di 45°).

---

## 5. Pin del Mega per i dispositivi esterni

| Dispositivo | Pin Mega | Collegamento |
|---|---|---|
| **Pulsante start** | **D22** | Un capo a D22, l'altro a GND. Nessuna resistenza: il firmware usa il pull-up interno |
| **Luce di identificazione** | **D24** | `D24 → resistenza 220 Ω → LED (gamba lunga) → LED (gamba corta) → GND` |
| **Servo distributore** | **D26** | Filo **segnale** (arancione o giallo) a D26. Filo **rosso** a 5V e filo **marrone/nero** a GND, presi dai pin 5V/GND in fondo al connettore doppio del Mega (accanto a D22/D23) |

Il servo prende corrente dal regolatore 1, che regge 3 A.

### 5.1 Distributore dei kit

Il firmware usa **un servo che ruota a sinistra o a destra**:

| Posizione | Angolo |
|---|---|
| Riposo | **90°** |
| Rilascio a sinistra | **30°** |
| Rilascio a destra | **150°** |

Progettate la meccanica in modo che, ruotando verso un lato, un kit cada da quel lato. Il serbatoio è previsto per **12 kit**. Se ne contiene un numero diverso, cambiate `TODO_KIT_CAPACITY` in `firmware/include/config.h` e `capacity` in `raspberry/config.yaml`. Gli angoli si cambiano in `config.h` (`SERVO_*_DEG`) dopo la prova della sezione 8.4.

---

## 6. Telecamere (Raspberry Pi)

| Telecamera | Posizione | `side` in `config.yaml` |
|---|---|---|
| USB sinistra | Lato sinistro, puntata perpendicolare al muro | **3** |
| USB destra | Lato destro, puntata perpendicolare al muro | **1** |

- **Altezza dell'obiettivo:** circa **7 cm**, la stessa altezza a cui sono le vittime sui muri.
- Collegatele **sempre alle stesse porte USB** del Pi. Poi sul Pi lanciate:

  ```
  ls -l /dev/v4l/by-path/
  ```

  Per ciascuna telecamera copiate il percorso che finisce con **`-video-index0`** in `raspberry/config.yaml`, al posto di `TODO_CAMERA_LEFT_BY_PATH` e `TODO_CAMERA_RIGHT_BY_PATH`. Per capire quale è quale, staccatene una e ripetete il comando.
- Finché questi due valori contengono `TODO_`, il Pi **si rifiuta di partire in gara**. È una protezione voluta.

---

## 7. Ordine di montaggio consigliato

1. Telaio, cingoli e motori, **senza** elettronica.
2. Fili a mano sulla PCB (sezione 3), poi controllo di continuità con il tester.
3. Regolatori: taratura a vuoto (sezione 2), poi collegamento alla PCB **senza il Mega**. Misurate 5 V su CN1 tra pin 2 e pin 1.
4. Mega sulla PCB. Primo caricamento: `i2c_scan` (sezione 8.1).
5. Sensori uno alla volta. Dopo ognuno, ripetete `i2c_scan`.
6. Motori (sezione 8.3), servo (8.4), LED (8.5), pulsante.
7. Raspberry Pi con la sua batteria, cavo USB solo dati, telecamere.
8. Calibrazione (sezione 8.6), poi firmware di gara.

---

## 8. Prove al banco (da fare in quest'ordine)

Tutti i comandi si lanciano dal PC, dalla cartella del progetto, con il Mega collegato via USB.

- Su **Windows** la porta è del tipo `COM5`: la trovate in Gestione dispositivi → Porte.
- Su **Linux/Raspberry** la porta è `/dev/ttyACM0`.

Durante queste prove il Mega può restare alimentato dalla USB del PC, ma **i motori funzionano solo con la batteria A collegata e SW1 acceso**.

Per mandare i comandi a una lettera usate il monitor seriale di PlatformIO:

```
python -m platformio device monitor -b 115200 -p COM5
```

Scrivete la lettera e premete Invio. In qualunque momento, **`x` = ferma tutto**.

### 8.1 Scansione I2C: controlla che ogni sensore sia nel connettore giusto

```
python tools/i2c_scan/run.py --upload --monitor --port COM5 --timeout 15 --log-dir logs
python tools/i2c_scan/run.py --analyze-log logs/<file appena creato>.log
```

Il report deve dire **"Cablaggio I2C conforme alla guida di montaggio"**. Se dice per esempio `CN5: atteso APDS9960, trovato VL53L1X`, avete scambiato due sensori.

| Problema nel report | Cosa controllare |
|---|---|
| `MAIN_BUS_EMPTY` | +5V sulla PCB, fili SDA/SCL del mux, resistenze RN1/RN2 |
| Manca il TCA9548A | Ponticelli A0–A2 a GND, filo RST verso D28 |
| Manca l'MPU6050 | Ponticello AD0 a GND |
| Manca un sensore | Il suo cavetto o il suo connettore |

### 8.2 Sensori e assi dell'IMU

```
python tools/run_bringup.py sensor_test --upload --port COM5
```

Aprite il monitor seriale. Ogni 0,3 secondi viene stampata una riga con le letture.

1. Mettete una mano davanti a ogni sensore di distanza, uno alla volta. Deve cambiare **il valore giusto**: `avanti sx`, `avanti dx`, `destro`, `sinistro`.
2. Appoggiate il robot **in piano** e scrivete **`a`**. Il robot risponde `IMU_UP_AXIS = <numero>`. Annotatelo.
3. **Alzate il muso del robot** di circa 30° (la parte davanti in alto) e, tenendolo fermo, scrivete **`n`**. Il robot risponde `IMU_FORWARD_AXIS = <numero>`. Annotatelo.
4. Scrivete i due numeri in `firmware/include/config.h` (`IMU_UP_AXIS`, `IMU_FORWARD_AXIS`). Ricaricate `sensor_test` e controllate:
   - inclinando il muso verso l'alto, `pitch` diventa **positivo**;
   - ruotando il robot in senso orario (visto dall'alto), `yaw` **aumenta**.
5. Mettete il robot su una tile bianca, poi su una nera. Il valore `colore sx`/`dx` deve essere **molto più basso** sulla nera. Un `(!)` accanto al valore significa che il sensore non risponde.

### 8.3 Motori (cingoli sollevati!)

```
python tools/run_bringup.py motor_test --upload --port COM5
```

Comandi: `1` sinistro avanti, `2` sinistro indietro, `3` destro avanti, `4` destro indietro, `f` tutti e due avanti, `b` tutti e due indietro. Ogni impulso dura 0,8 s.

| Cosa succede | Cosa fare |
|---|---|
| Con `1` si muove il cingolo **destro** | Scambiate i motori: quello su M1A/M1B va su M2A/M2B e viceversa |
| Con `1` il cingolo sinistro va **indietro** | Scambiate tra loro i due fili M1A e M1B, oppure mettete `MOTOR_LEFT_INVERTED = true` in `config.h` |
| Con `3` il cingolo destro va **indietro** | Scambiate tra loro i due fili M2A e M2B, oppure mettete `MOTOR_RIGHT_INVERTED = true` |
| Nessun cingolo si muove | Filo D2 → D7 (sezione 3, filo 1), pin EN, batteria A, SW1 |
| Stampa `fault=1` | Filo SF, corto sui motori, driver troppo caldo |

### 8.4 Servo e 8.5 LED

```
python tools/run_bringup.py servo_test --upload --port COM5
python tools/run_bringup.py led_test --upload --port COM5
```

- Servo: `l` = rilascio a sinistra, `r` = rilascio a destra. Verificate che cada **un solo kit** per volta e dal lato giusto. Se serve, correggete gli angoli in `config.h`.
- LED: `l` = lampeggio per 5 s, `c` = acceso fisso per 5 s.
- In entrambi i firmware il pulsante start fa una prova: così verificate anche il pulsante.

### 8.6 Calibrazione (robot a terra, su una tile del campo)

```
python tools/run_bringup.py calibration --upload --port COM5
```

| Tasto | Cosa fa | Come prepararsi |
|---|---|---|
| `g` | Calibra il giroscopio (3 s) | Robot **fermo**, nessuno lo tocca |
| `t` | Trova la potenza minima per ruotare | Robot a terra, spazio libero intorno. Deve stampare `SEGNO_OK` |
| `v` | Misura le velocità avanti e indietro | Robot **dritto davanti a un muro a 60–110 cm**, con spazio dietro. Va avanti, si ferma e torna indietro |
| `b` | Soglia del nero | **Tutti e due** i sensori di colore sopra la tile nera |
| `s` | Soglia dell'argento | Tutti e due i sensori sopra la tile argento (checkpoint) |
| `w` | **Salva** tutto nella memoria EEPROM | Dopo che tutto il resto è andato bene |

Se `t` stampa `ERRORE_SEGNO`, gli assi dell'IMU o il verso dei motori sono sbagliati: tornate alle sezioni 8.2 e 8.3.

**Senza `v` riuscito e salvato con `w`**, il firmware di gara rifiuta di muovere il robot. Il Pi scrive nel log `waiting_for_mega reason=mega_motion_not_calibrated`.

### 8.7 Firmware di gara

```
python -m platformio run -d firmware -e megaatmega2560 --target upload --upload-port COM5
```

Ad ogni accensione il Mega ricalibra il giroscopio per 3 secondi: **tenete il robot fermo** appena acceso. Poi collegate il Pi e seguite [`PRE_GARA_CHECKLIST.md`](PRE_GARA_CHECKLIST.md).

### 8.8 Registro errori durante le prove con il Raspberry

Quando il Raspberry comanda il robot (`rescue ... run`), tutto finisce nel file `events.jsonl` della cartella della run. Per seguirlo dal vivo in italiano, da un secondo terminale (SSH) sul Raspberry:

```
rescue --state-dir /var/lib/rescue-maze-2027/current log --follow
```

| Opzione | Effetto |
|---|---|
| `--solo errori` | Mostra solo gli errori (in rosso) |
| `--solo avvisi` | Mostra errori e avvisi (in giallo) |
| `--senza-stato` | Nasconde la riga di stato che arriva ogni secondo |

La riga **stato** mostra ogni secondo:
- le distanze dei 4 ToF (avanti, destra, dietro = -1, sinistra);
- il pavimento;
- la corrente;
- i sensori che **mancano** (per esempio `MANCANO: CN5 colore sx`).

Gli errori più utili da riconoscere:

| Nel registro | Cosa controllare |
|---|---|
| `Mega dice: SENSORE_PERSO CN3` | Cavetto o connettore di CN3 |
| `Mega dice: GUASTO_DRIVER SF` | Motori in corto o driver troppo caldo |
| `Mega dice: SOVRACORRENTE` | Cingolo sinistro bloccato o frenato |
| `Mega dice: I2C_SBLOCCATO` | Se succede spesso: cavetti I2C troppo lunghi o disturbi dai motori |
| `comando FALLITO: ... sensor_lost` | Il Mega ha fermato un movimento perché un sensore non rispondeva |
| `Mega riavviato per CALO DI TENSIONE` | Batteria A scarica o regolatore 1 sottodimensionato |
| `Mega riavviato dal WATCHDOG` | Il programma del Mega si è bloccato: segnalatecelo con il file di log |
| `collegamento col Mega PERSO` | Cavo USB, oppure SW1 spento |
| `in attesa del Mega: mega_motion_not_calibrated` | Fare la calibrazione `v` (sezione 8.6) |

Se il programma del Raspberry si chiude per un errore, il dettaglio è nel journal di sistema: `journalctl -u rescue -n 100`.

---

## 9. Valori da aggiornare nel codice dopo il montaggio

Le misure sono in millimetri, prese con il righello sul robot finito. Il **centro del robot** è il punto attorno a cui ruota quando gira sul posto: con i cingoli, è circa a metà della loro lunghezza.

| Cosa misurare | Dove scriverlo | Valore attuale (stimato) |
|---|---|---|
| Distanza dal **centro del robot** alla **faccia dei ToF frontali** | `FRONT_TOF_OFFSET_MM` in `config.h` **e** `front_tof_offset_mm` in `raspberry/config.yaml` | 85 |
| Distanza tra la faccia del ToF **sinistro** e quella del ToF **destro** (attraverso il robot) | `SIDE_TOF_SPAN_MM` in `config.h` **e** `side_tof_span_mm` in `config.yaml` | 150 |
| Quanto i ToF laterali sono **davanti** al centro (negativo se dietro) | `SIDE_TOF_FORWARD_OFFSET_MM` in `config.h` | 0 |
| Assi IMU (sezione 8.2) | `IMU_UP_AXIS`, `IMU_FORWARD_AXIS` in `config.h` | 3 e 1 |
| Verso dei motori (sezione 8.3) | `MOTOR_LEFT_INVERTED`, `MOTOR_RIGHT_INVERTED` | false |
| Numero di kit nel serbatoio | `TODO_KIT_CAPACITY` **e** `dispenser.capacity` | 12 |
| Tempo medio per una tile e per una rotazione (dopo le prime prove) | `seconds_per_tile`, `seconds_per_turn` in `config.yaml` | 3,0 e 2,0 |

**Controllo:** con il robot centrato in una tile chiusa, `sensor_test` deve leggere circa:

- **55 mm** sui ToF frontali (cioè 140 − `FRONT_TOF_OFFSET_MM`);
- **65 mm** su quelli laterali (cioè (280 − `SIDE_TOF_SPAN_MM`) / 2).

Se leggete valori molto diversi, ricontrollate le misure.

Dopo ogni modifica a `config.h` ricaricate il firmware. I test automatici (`tools/check_all.ps1`) controllano che i valori siano coerenti tra loro.

---

## 10. Da riportarci (compilate durante il montaggio)

- [ ] Modello esatto dei moduli VL53L1X e APDS9960 (foto)
- [ ] Modello del driver motori (modulo Pololu? chip saldato?) e presenza del pin EN
- [ ] Tensione nominale dei motori: ____ V
- [ ] Lunghezza × larghezza × altezza del robot finito: ____ × ____ × ____ mm (massimo 25 cm di altezza)
- [ ] Misure della sezione 9
- [ ] Report di `i2c_scan` (file in `logs/`)
- [ ] Valori stampati da `calibration` dopo `w`
- [ ] Qualunque cosa che non corrispondeva a questa guida
