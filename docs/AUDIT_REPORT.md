# AUDIT_REPORT — Kirbyborg RCJ Rescue Maze 2027

**Data:** 2026-11-27  
**Revisore:** Antigravity (Claude Sonnet 4.6 Thinking)  
**Ref. regolamento:** `docs/inputs/RCJRescueMaze2027-draft.pdf`, agg. 2026-09-08  
**Branch:** `audit/finalize`  
**Commit base:** `e6f9a36` ("first commit")

> **FERMATI QUI.** Questo è il documento Fase A. Nessun codice è stato modificato.
> Le correzioni partono solo dopo il tuo OK al piano F0–F6 alla fine del documento.

---

## Legenda gravità

| Livello | Significato |
|---|---|
| **BLOCCANTE** | Il robot non può gareggiare o viola una sicurezza fondamentale |
| **ALTO** | Riduce significativamente il punteggio o viola una regola di gara |
| **MEDIO** | Rischio reale in gara ma non immediato o raramente attivato |
| **BASSO** | Qualità, leggibilità, manutenibilità |

---

## A1 — Schemi PCB → netlist → pinout

### A1-1 — BLOCCANTE — Schemi mancanti, tutti i pin sono `UNASSIGNED_PIN = -1`

**Dove:** `firmware/include/pins.h`, tutte le 15 righe; `docs/hardware/PINOUT.md` §"Tabella preliminare"

**Fatto:** I due file `Schematic_Kirby_2026-11-13.pdf` e `Schematic_Kirby_2026-11-13__1_.pdf` non sono presenti nel repo (né in `docs/inputs/`). Di conseguenza tutti i pin critici — `M1PWM`, `M1DIR`, `M2PWM`, `M2DIR`, `M1FB`, `SF`, `SERVO`, `LED`, `BUTTON`, `POWER_CUT_SENSE`, encoder, `TCA9548A_RST` — restano a `UNASSIGNED_PIN = -1`. Con questi valori:

- `MotorDriver::begin()` imposta `enabled_ = false` (`config.h:7` `HARDWARE_CONFIRMED=false` + `hardware.h:80`).
- `MotionController::prerequisites()` ritorna `false` alla riga `motion.h:112` perché `!motor_.enabled()`.
- **Il robot non può muoversi.** Nessun comportamento fisico e' mai stato esercitato.

**Impatto in gara:** corsa azzerata.

**Correzione proposta:** Copia gli schemi in `docs/inputs/`, rispondi alla Sezione 2 del prompt, poi esegui F1.

---

### A1-2 — ALTO (rettificato) — `M2FB` assente sullo schema `U3`, stallo M2 solo indiretto

**Dove:** `firmware/include/drivers/hardware.h:93`

```cpp
m.current = valid(TODO_PIN_M1_FB) ? analogRead(TODO_PIN_M1_FB) * c_.currentAmpsPerAdc : 0;
```

Non esiste `M2FB`. Se M1 e il motore destro e M2 il sinistro (o viceversa), meta dei problemi di corrente/stallo non vengono rilevati.

**Verifica necessaria:** conferma se U3 ha un secondo pin `M2FB` sullo schema.

---

### A1-3 — ALTO — Frequenza PWM Mega vs MC33926 non verificata

**Dove:** `hardware.h:105-106`, `config.h:69` (`maxPwm = 80`)

`analogWrite()` su Mega produce ~490 Hz (Timer1/Timer3/Timer4 su pin diversi, 980 Hz su Timer0). Il datasheet MC33926 specifica 20 kHz PWM tipico. Va controllato: (a) quali pin Mega espone U3 per PWM (timer Mega compatibile), (b) se il driver accetta 490 Hz senza problemi di risposta (lo accetta, ma e subottimale).

**Correzione proposta:** Dopo aver visto lo schema e i pin, valutare se impostare il prescaler del timer a 1 (31 kHz) tramite `TCCR{n}B`. Documentare la scelta.

---

### A1-4 — MEDIO — `D2` flottante: comportamento in caso di guasto al filo volante

**Dove:** `docs/hardware/PINOUT.md:74-80`, `firmware/include/pins.h` (assente)

Il datasheet MC33926 richiede `D2 = HIGH` per abilitare le uscite. Il pin non e nel firmware. `PINOUT.md` documenta correttamente la polarita e il rischio di float. Se il filo volante si stacca in gara, le uscite vanno in alta impedenza: il robot si ferma. Questo e **fail-safe** (buono) ma deve essere dichiarato all'arbitro. Verificare se il carrier Pololu include gia un pull-up su D2: se si, nessun rischio aggiuntivo.

---

### A1-5 — MEDIO — Indirizzo TCA9548A e canale IMU come costanti TODO

**Dove:** `config.h:32-34`

```cpp
constexpr uint8_t TODO_TCA9548A_ADDRESS = 0x70;
constexpr uint8_t TODO_MPU6050_ADDRESS = 0x68;
constexpr int8_t TODO_IMU_BUS_CHANNEL = -1;
```

`0x70` e il valore di default quando A0=A1=A2=GND (non verificato). `TODO_IMU_BUS_CHANNEL = -1` significa che il firmware tenta `mux_.select(-1)` (ossia `channel < 0`), che nella `WireMux::select()` scrive il byte `0x00` al TCA (tutti i canali spenti): **l'IMU non viene mai raggiunta**. Il sensore risulta `imuReady_ = false`, blocca il movimento via `Failure::SensorLost`.

**Correzione:** assegnare il canale corretto dopo verifica schema.

---

### A1-6 — BASSO — `SensorArray` alloca 6xVL53L1X e 6xAPDS9960 nello SRAM AVR

**Dove:** `hardware.h:220`

```cpp
Adafruit_VL53L1X tof_[config::MAX_SENSOR_COUNT];   // 6 istanze
Adafruit_APDS9960 floor_[config::MAX_SENSOR_COUNT]; // 6 istanze
```

Con `MAX_SENSOR_COUNT = 6` e hardware disabilitato la build attuale misura 4.178 B statici (di 8.192). Con tutti i sensori abilitati si stimano circa 300-600 B in piu. Il margine reale va ricalcolato con `avr-size` dopo F1.

---

## A2 — Regolamento vs implementazione

### A2-1 — ALTO (rettificato) — `misidentifications` non incrementato e guardie da esplicitare

**Dove:** `run_state.py:35` (ledger), `scoring.py:84` (usato nel totale), nessun chiamante

```python
"misidentifications": 0,  # run_state.py:35
# scoring.py:84
"total": max(0, base + reliability + exit_bonus - ledger["misidentifications"] * 5),
```

Il campo esiste ma **nessun codice lo incrementa mai**. La penalita di -5 punti per misidentificazione (PDF §5.6, p.26) non viene mai applicata. Il `Scoring.identify()` in `scoring.py:31-38` non verifica se il rilevamento e plausibile o fuori soglia: si fida della confidence gia filtrata da `mission.py:21`.

**Correzione proposta:** Definire quando contare una misidentificazione (vittima identificata fuori dai 15 cm, o fuori dai requisiti fisici). Aggiungere il contatore e un test che lo esercita.

---

### A2-2 — ALTO — `SBV`: semantica di "visita blu riuscita" non conforme al regolamento

**Dove:** `scoring.py:78`

```python
sbv = sum(visits == 1 for visits in ledger["blue"].values())
```

Il codice conta solo le blue visitate **esattamente una volta**. Se la stessa tile blu viene rivisitata (es. durante il rientro), smette di contare come SBV nel reliability bonus e nell'exit bonus.

**PDF §5.6.6–7, 12, pp. 25–26:** il PDF non contiene la definizione esplicita "SBV = number of successfully visited blue tiles"; definisce il punteggio blu (30 pt prima visita, −10 per rivisita, min 0) e usa `SBV × 10` nei bonus. L'interpretazione più naturale (`len(ledger["blue"])`, tile blu distinte visitate almeno una volta) è resa configurabile tramite `sbv_counts_revisited_tiles=True` e segnalata in `OPEN_QUESTIONS.md`.

**Correzione:** `sbv = len(ledger["blue"])` — il numero di chiavi (tile distinte visitate almeno una volta).

**Nota:** `blue_points()` applica gia la penalita per le rivisite correttamente: `scoring.py:17`, `max(0, 30 - 10*(visits-1))`.

---

### A2-3 — ALTO — Margine `LIGHT_DURATION_MS` insufficiente per 5 s completi

**Dove:** `config.h:16`, `hardware.h:136`

```cpp
constexpr uint16_t LIGHT_DURATION_MS = 5000;
// hardware.h:136
if (mode_ && elapsed >= config::LIGHT_DURATION_MS) { off(); return true; }
```

Il regolamento (PDF **§5.6.1, p. 24**) richiede **5 secondi completi** di lampeggio (`500 ms ON / 500 ms OFF`). Con `LIGHT_DURATION_MS = 5000`, il LED si spegne non appena `elapsed >= 5000 ms`. Il `tick()` viene chiamato ogni `CONTROL_PERIOD_MS = 10 ms`: con jitter di 1-2 ms, solo 4990 ms possono essere effettivamente visibili all'arbitro.

**Correzione proposta:** `LIGHT_DURATION_MS = 5200` (da rendere configurabile con una costante `LIGHT_MARGIN_MS`).

---

### A2-4 — ALTO — Exit bonus: sosta LED solo 5000 ms, non "almeno 5 s"

**Dove:** `mission.py:63`, `config.yaml:16`

```python
await self.action(MessageType.LED, bytes([1]), 8)   # mode=1 = on fisso
```

La modalita 1 accende il LED fisso per `LIGHT_DURATION_MS = 5000 ms`. Il PDF **§5.6.12, p. 26** richiede "turn on the Identification Light for at least 5 seconds". Stesso problema di A2-3.

---

### A2-5 — MEDIO — SVI nel reliability bonus: da verificare vs regolamento

**Dove:** `scoring.py:81`

```python
reliability = max(0, svi * 10 + srd * 10 + sbv * 10 - self.run.lop_count * 15)
```

`SVI` conta tutte le identificazioni, sia su tile lineari che flottanti. Il PDF §5.6 p.25 definisce "SVI = number of victims successfully identified" senza distinzione. **Probabilmente corretto**, ma annotato per conferma esplicita sul PDF.

---

### A2-6 — MEDIO — Timer di gara usa `time.time()` soggetto a salti NTP/RTC assente

**Dove:** `run_state.py:38-41`

```python
@property
def elapsed(self) -> float:
    if self.game_started_at is None:
        return self.elapsed_saved
    return max(self.elapsed_saved, time.time() - self.game_started_at)
```

Il Pi non ha RTC (confermato). Se systemd sincronizza NTP dopo l'arm, `time.time()` puo saltare avanti di minuti, terminando la run prematuramente.

**Correzione:**
```python
# in arm():  self.game_started_at = time.monotonic()
# in elapsed: return max(self.elapsed_saved, time.monotonic() - self.game_started_at)
```

---

### A2-7 — MEDIO — `mission.py:25`: `remaining < 7` non basta per garantire 5 s di LED + kit

**Dove:** `mission.py:25`

```python
if self.run.remaining < 7:
    return False
```

Il rescue compie: `STOP` + `LED mode=2` (5000 ms) + possibili kit (ogni kit: 450+450=900 ms). Con 7 s rimasti e un victim harmed con 2 kit: 5000 + 900x2 = 6800 ms > 7000 ms (con overhead seriale). La soglia minima sicura e circa `5.2 + 0.9 * max_kits + margine_seriale ~= 10-12 s`. Va resa parametrica e dipendente da `KIT_REQUIREMENTS[victim.health]`.

---

### A2-8 — BASSO — `kit_points()` manca test caso `count > KIT_REQUIREMENTS[health]`

**Dove:** `scoring.py:23`

Logica corretta (`allowed = min(KIT_REQUIREMENTS[health], max(0, count))`), ma manca un test esplicito del caso `count > KIT_REQUIREMENTS[health]`.

---

### A2-9 — BASSO — `TILE_MM` costante, tolleranza ±10% non modellata

`config.h:21`: `TILE_MM = 280` conforme al PDF §3.1. La tolleranza ±10% (PDF §3.8) non e rappresentata nel codice come range. Il margine di fusione odometria/ToF in `motion.h:92` (`< TILE_MM/3`) compensa parzialmente.

---

## A3 — Firmware Mega

### A3-1 — BLOCCANTE — `reverseSpeedMmPerSecond = 0`: riflesso nero non funziona con default

**Dove:** `config.h:61`, `motion.h:69-73`

```cpp
float reverseSpeedMmPerSecond = 0;   // config.h:61
// motion.h:71
if (c_.reverseSpeedMmPerSecond <= 0 || ...) {
    event_(Event::BlackAvoided, 0); fail(Failure::Black); return true;
}
```

Con il default a 0 il robot **non arretra mai**: quando rileva il nero si ferma immediatamente con `Failure::Black`. Il Pi ricevera l'evento `BlackAvoided` e marchera la tile come nera, ma il robot non sara tornato al centro della tile precedente.

**Analisi parametrica:** i valori `70 mm/s`, `30 ms` e `2,1 mm` riportati in Fase A erano ipotesi non misurate. L'analisi corretta è parametrica (`CALIBRATION.md`): $d_{\text{ingresso}} = d_{\text{bordo}\to\text{sensore}} + v \cdot (t_{\text{loop}} + t_{\text{integrazione}} + t_{\text{latenza}}) + d_{\text{frenata}} < L_{\text{robot}} / 2$.

**Rischio in gara:** il robot supera la soglia "piu di meta del robot dentro la tile nera" -> LoP automatico (PDF **§5.4.4, §5.5.1.b, pp. 23–24**). Inoltre `reverseSpeedMmPerSecond = 0` deve bloccare la partenza nel controllo pre-run (`validate_for_hardware()`).

**Correzione:** Calibrare `reverseSpeedMmPerSecond` con misure reali e abilitare il retreat. Verificare che `m.tof[2]` (retro) sia disponibile prima di usarlo in `motion.h:66`.

---

### A3-2 — BLOCCANTE — Yaw drift: nessun riallineamento ai multipli di 90 gradi tramite muri

**Dove:** `motion.h`, tutto il file; mancante

Il prompt originale richiedeva il riallineamento dello yaw usando le misure dei muri laterali per correggere il drift del giroscopio. Il firmware non implementa nulla di simile. L'unica correzione yaw e il PID sull'errore `heading_ - m.yaw` in `motion.h:99`, ma `heading_` stesso deriva col tempo.

**Impatto:** Dopo 5-10 tile (60-70 s a 70 mm/s), un drift di 1-2 gradi/s del MPU-6050 produce errori di navigazione di 5-10 gradi, rendendo le svolte inaccurate e la stima di posizione errata.

**Correzione proposta:** Quando i ToF laterali (`tof[1]`, `tof[3]`) rilevano entrambi un muro (entrambi < `TILE_MM`) e il robot e in rettilineo stabile (pitch ~0, assenza di bump), calcolare la direzione delle pareti e correggere lo yaw con un filtro passa-basso. Aggiungere soglie e guardie (non applicare su rampe, non quando manca un lato).

---

### A3-3 — ALTO — Timing worst-case del loop 10 ms con tre bus I2C bloccanti

**Dove:** `main.cpp:122-134`, `hardware.h:184-212`, `config.h:11-19`

Il loop di controllo e 10 ms. Con `I2C_TIMEOUT_US = 3000` µs per singola operazione e 6 canali possibili, il caso peggiore di un mux bloccato + recovery (`Wire.end()/begin()` a `hardware.h:185`) puo richiedere 3000+3000 µs = 6 ms solo per il timeout. Va misurato con oscilloscopio sul Mega fisico.

**Mancante:** un test WCET reale con tutti i sensori abilitati sul Mega fisico. Va eseguito in F0/F1.

---

### A3-4 — ALTO — SRAM con sensori abilitati non calcolata

**Dove:** `docs/TESTING.md:16`

La build attuale misura 4.178 B statici con `HARDWARE_CONFIRMED=false`. Con 6 istanze VL53L1X e APDS9960 attive, stima grezza: +1.200 B + 240 B + 300-500 B stack = ~1.700-2.000 B aggiuntivi. Totale stimato: ~5.878 B -> margine stack/heap ~2.300 B. Stretto. Ricalcolare con `avr-size` dopo F1.

---

### A3-5 — ALTO — Odometria senza encoder: robustezza insufficiente su rampe e muri mancanti

**Dove:** `motion.h:88-97`

Problemi:
1. Se il ToF frontale e fuori portata (muro mancante), l'odometria non viene corretta e si basa solo sul tempo. Con variazioni di velocita reale (batteria scarica, attrito) l'errore puo essere >10 cm per tile.
2. Su rampe (`ramp = true`), la fusione ToF viene disabilitata (`motion.h:90`: `!ramp`). La velocita lineare stimata su rampa ignora l'angolo di inclinazione.
3. Nessun rilevamento "fine muro laterale" che potrebbe segnalare l'ingresso in un incrocio.

**Correzione:** Se gli encoder esistono (da definire in sez.2), integrare `EncoderOdometry`. Altrimenti documentare il limite e aggiungere un margine di tempo extra su rampe.

---

### A3-6 — MEDIO — `BlueGuard` resetta la sosta se il robot si muove sul blu

**Dove:** `behaviors/blue_guard.h:12`

```cpp
if (!stopped) { waiting_ = true; since_ = now; }
```

Se il robot si muove leggermente mentre e sulla tile blu (es. slittamento, correzione yaw), `since_` viene resettato e il contatore riparte da zero. Il regolamento (PDF §3.2) richiede "fermi per 5 secondi consecutivi", quindi resettare su movimento e corretto ma va documentato e testato.

---

### A3-7 — MEDIO — `captureReset()`: distinzione watchdog vs power-on non propagata al Pi

**Dove:** `main.cpp:29-31`, `main.cpp:108-110`

Il `resetCause` viene inviato nel payload `MSG_BOOT`. Il Pi in `application.py:102-114` legge il payload ma ignora `resetCause` (legge solo `version` e `counter`):

```python
_, version, counter = struct.unpack("<BHI", frame.payload)
```

Il Pi non distingue un reboot da watchdog (durante una run, = LoP) da un power-cycle (atteso dopo LoP fisico).

**Correzione:** Leggere e loggare `resetCause` nel Pi; considerare il flag `WDRF` (watchdog reset flag) come indicatore di anomalia.

---

### A3-8 — MEDIO — `command()` unica funzione da ~56 righe dense, zero commenti

**Dove:** `main.cpp:46-102`

La funzione `command()` gestisce 10+ tipi di messaggi distinti in un unico blocco di `if/else if` senza commenti. Classi critiche come `MotorDriver`, `SensorArray`, `MotionController` sono definite integralmente negli header con righe fino a 180+ caratteri e zero commenti di modulo.

---

### A3-9 — BASSO — Telemetria non include RGB/clear del pavimento

**Dove:** `main.cpp:136-144`

La telemetria invia solo `floor` come enum (1 byte) ma non i valori grezzi RGB/clear dell'APDS9960. Per calibrazione sul campo (soglie nero/argento/blu) il Pi non ha accesso ai valori grezzi senza modificare il protocollo.

---

## A4 — Software Pi

### A4-1 — BLOCCANTE — Priorita "tile flottante" e codice morto durante l'esplorazione

**Dove:** `exploration.py:80`

```python
priority = 3 if self.classification(start).get(target) is True else 1
```

`classification()` restituisce `True` (flottante confermata) solo quando la mappa e completa (`complete = True`, riga `exploration.py:127-132`) **e** la cella e visitata. I target di frontiera non sono visitati -> `classification(start).get(target)` ritorna `None` (non in `cells`) o `False` -> la priorita e sempre 1.

**Prova:** Costruire una WorldMap con 1 cella flottante confermata (mappa completa, cella visitata): `classification` ritorna `True`. Costruire con 1 frontiera: `True` non viene mai assegnato a frontiere. -> **La priorita 3 non e mai applicata durante l'esplorazione.**

**Impatto in gara:** grave perdita di punteggio (vittima smiley lineare 5 pt, flottante 15 pt; cognitive lineare 10 pt, flottante 30 pt).

**Correzione proposta:** Usare una classificazione provvisoria per frontiere, aggiornata a ogni modifica della mappa.

---

### A4-2 — ALTO — `classification()` ricalcolata per ogni candidato nel ciclo di esplorazione

**Dove:** `exploration.py:72-93`

```python
for target, (cost, path) in self.routes(position, heading).items():
    priority = 3 if self.classification(start).get(target) is True else 1
```

`classification(start)` esegue due wall-following completi sul grafo (O(N)) per ogni candidato dell'iterazione. Con N=100 tile e 50 candidati: 100 chiamate O(N) = O(N^2).

**Correzione:** Calcolare `classification(start)` una volta prima del ciclo e riutilizzare il dict.

---

### A4-3 — ALTO — Rientro impossibile non gestito

**Dove:** `application.py:267-270`

```python
route = self.planner.shortest_path(position, self.run.start.position, self.run.pose.heading, True)
if route is None:
    await asyncio.sleep(0.1)
    return
```

Se il percorso di rientro e `None`, il robot aspetta 0.1 s e riprova indefinitamente senza mai dichiarare fallimento o tentare una strada alternativa.

**Correzione proposta:** Loggare l'impossibilita del rientro come evento critico; tentare `visited_only=False` come fallback; dopo N tentativi falliti, fermarsi e loggare esplicitamente.

---

### A4-4 — ALTO — Procedura di disambiguazione post-LoP non collegata al controller

**Dove:** `localization.py:23-38` (`safe_disambiguation`), `application.py:154-156`

```python
if self.run.pose.heading is None:
    self.log.write("heading_ambiguous", durable=True)
    return   # <-- il controller non chiama safe_disambiguation
```

`safe_disambiguation` esiste e seleziona correttamente una direzione sicura in tutte le ipotesi, ma il controller quando l'heading e ambiguo **si ferma e non completa il restore**. `self._restored` rimane `False`, il robot aspetta il pulsante ma non si muove mai.

`unknown_heading_policy: stop` in `config.yaml:25` documenta questo comportamento deliberato ma rende inutilizzabile la run in checkpoint simmetrici.

**Vedi A5-1 per la correzione completa.**

---

### A4-5 — MEDIO — `serial_link.py` mai testato su canale byte-stream reale

**Dove:** `docs/TESTING.md:6`

Il simulatore usa una pipe asyncio interna, non una pty POSIX. La classe `PySerialTransport` esiste ma non ha test: timeout seriale, latenza USB, disallineamento di frame COBS e framing su byte-stream reale non sono coperti.

---

### A4-6 — MEDIO — `persistence.py`: `os.replace` non atomico su Windows

**Dove:** `persistence.py:33`

Su Windows, `os.replace()` e atomico solo se sorgente e destinazione sono sullo stesso filesystem. Sul Pi (Linux) e POSIX-atomico. Non e un problema in gara, ma va documentato.

---

### A4-7 — MEDIO — Limite 2.048 celle hard-coded nel `MapMirror`

**Dove:** `firmware/include/link/map_mirror.h:76`, `config.h:30`

```cpp
constexpr uint16_t MIRROR_CAPACITY = 512;  // 512 byte x 4 bit/cella = 2048 celle
```

Il limite di 2.048 celle e determinato dalla SRAM del Mega (`512 B * 4 celle/B`). Con dimensioni reali del campo (da specificare in sez. 2), verificare che non venga superato. Il regolamento PDF **non** fissa un limite massimo "12×10×3": il default prudente `16×16×3 = 768` celle resta entro la capacità di 2.048 celle.

---

### A4-8 — BASSO — `pyproject.toml`: versioni non pinnate per riproducibilita

**Dove:** `raspberry/pyproject.toml:11-14`

Nessun upper bound ne hash lock. Per riproducibilita sul Pi, aggiungere un `requirements-lock.txt` generato con `pip freeze`.

---

### A4-9 — BASSO — `picamera2` non dichiarata in `pyproject.toml`

**Dove:** `application.py:237` (import lazy), `pyproject.toml`

La camera reale usa `picamera2` (non dichiarata). Va aggiunta come `camera = ["picamera2>=0.3"]` nei `[project.optional-dependencies]`.

---

## A5 — Ripartenza dopo LoP

### A5-1 — BLOCCANTE — Heading ambiguo -> robot fermo per sempre in checkpoint simmetrico

**Dove:** `application.py:154-156`, `localization.py:23-38`

Come descritto in A4-4, quando l'heading e ambiguo dopo un LoP:
1. `_restore()` logga `heading_ambiguous` e ritorna senza impostare `self._restored = True`.
2. Il loop principale in `run_loop()` vede `not self._restored` e dorme 20 ms ripetutamente.
3. Il pulsante fisico e gia ricevuto (`_button_pending = True`) ma `button()` non viene chiamato perche `_restored` e False.
4. **Il robot aspetta il pulsante, il pulsante e gia arrivato, ma nulla succede.** La run e praticamente finita.

Secondo il regolamento (PDF §4.3), dopo LoP la squadra puo usare solo il pulsante + interruttore: non e possibile un intervento SSH per sbloccare il robot.

**Sequenza attesa corretta** (proposta):
1. Dopo `restore_ready()`, se heading ambiguo: chiamare `safe_disambiguation()` per trovare una direzione sicura.
2. Se trovata (relativa 0-3): inviare `MSG_MOVE_TILE` di un passo corto, osservare le letture ToF risultanti, confrontare con le 4 rotazioni del checkpoint, selezionare l'heading univoco, tornare al checkpoint.
3. Se non trovata: aspettare il pulsante, loggare il problema, applicare policy di last resort.
4. Solo dopo heading risolto: `self._restored = True`, il pulsante sblocca la run.

**Vincolo:** l'intera procedura deve richiedere solo pulsante + interruttore.

---

### A5-2 — ALTO — Reboot del Pi durante la run: timer non monotonic

**Dove:** `docs/LOP_RESTORE.md:33`, `run_state.py`

`systemd Restart=always` fa ripartire il processo Pi. `run_state.py:134-149` al caricamento imposta `phase = LOP_WAIT` se `active_intent is not None`. Questo e corretto. Tuttavia il timer usa `time.time()` - `game_started_at` (UTC): se il Pi si riavvia e NTP sincronizza, il tempo puo saltare. `elapsed_saved` viene persistito ogni `periodic_save_s = 2.0 s`: nel caso peggiore si perdono 2 s di run.

**Correzione:** Vedi A2-6 (monotonic timer) e salvare `elapsed_saved` anche su ogni evento durable.

---

### A5-3 — MEDIO — LED e servo non garantiti fermi dopo reboot Mega

**Dove:** `main.cpp:104-113` (`setup()`)

In `setup()`, `light.begin()` chiama `off()` e `dispenser.begin()` inizializza il servo a `SERVO_HOME_DEG`. **Corretto**: dopo il reboot il LED e spento e il servo e a home.

**Rischio residuo:** se il reboot avviene durante un rilascio kit (servo a meta corsa), il servo torna a `SERVO_HOME_DEG` ma il kit potrebbe essere gia caduto parzialmente. Il `deployment_uncertain = True` in `mission.py:44` gestisce questo lato Pi.

---

## A6 — Visione

### A6-1 — ALTO — Distanza vittima: il detector usa solo `tof_distance_mm` passato dall'esterno

**Dove:** `application.py:241`, `detector.py:102`

```python
distance = self.telemetry["tof"][camera.side]
for detection in await camera.detections(detector, distance):
```

La distanza viene presa dal ToF corrispondente al lato della camera. Se la camera non e sul lato frontale (es. laterale), il ToF corrispondente non misura la distanza dalla vittima ma la distanza dal muro.

**Positivo:** `_scan_victims()` verifica `telemetry["stopped"]` prima di scansionare -> il robot e fermo. Corretto.

---

### A6-2 — ALTO — Smiley: confidence fissa a 0.9, non calcolata

**Dove:** `detector.py:99`

```python
confidence = 0.9
return Detection("smiley", health, confidence, center, radius)
```

La confidence per smiley e sempre 0.9 indipendentemente dalla qualita del rilevamento. Con `confidence_threshold = 0.75` passera sempre. Se la condizione di curvatura della bocca e marginale, non c'e segnale di incertezza.

**Correzione proposta:** Calcolare la confidence come funzione di `abs(curvature - threshold)` o del numero di bin della bocca usati per il fit.

---

### A6-3 — MEDIO — Test visione su immagini sintetiche, nessuna misura su stampe reali

**Dove:** `docs/TESTING.md:52-56`

Le 53 immagini sono generate con OpenCV: sfondo uniforme, forma perfetta, colori esatti. Non misurano variazioni di illuminazione reali, distorsione prospettica di stampe inclinate, colori stampati su carta, flash della camera Pi.

**Mancante:** procedura di validazione con vittime stampate reali.

---

### A6-4 — MEDIO — Anelli adiacenti dello stesso colore non testati

**Dove:** `scoring.py:10-13`, `detector.py:33-51`

Il regolamento (PDF §3.6, p.17) specifica che anelli adiacenti dello stesso colore vanno contati **separatamente**. L'implementazione e corretta (5 zone separate al 10/30/50/70/90% del raggio). Ma il test di coverage non copre esplicitamente `[blue, blue, yellow, yellow, yellow]` = 2+2+0+0+0=4 -> falso bersaglio (non in HEALTH_BY_SUM). Va aggiunto.

---

## A7 — Qualita e consegna

### A7-1 — MEDIO — Zero commenti nelle classi principali

**Dove:** `main.cpp`, `motion.h`, `hardware.h`, `application.py`, `exploration.py`

Nessun commento di modulo, nessuna spiegazione del "perche" in nessuna delle classi principali. La stima su `firmware/include/drivers/hardware.h` conta ~20 righe > 160 caratteri. Il firmware va consegnato agli organizzatori.

---

### A7-2 — MEDIO — `Credits.md` cita un documento non presente nel repo

**Dove:** `Credits.md`

Il file cita `prompt_antigravity_robot_maze_v2.md` non presente nel repo. Il regolamento (PDF **§1.4.3–1.4.4, p. 10; §4.4.7, p. 22**) richiede di dichiarare lavoro/codice esterno e consegnare i sorgenti. Il file deve essere aggiornato con un'attribuzione onesta e completa (includendo Qoder e Antigravity).

---

### A7-3 — BASSO — File con terminatori CRLF e nessun `.gitattributes`

**Dove:** Tutti i file Python e C++ (verificato: ogni riga termina con `\r\n`)

Senza `.gitattributes`, un clone su Linux produrra file con `\r` nei sorgenti Python.

**Correzione:** Aggiungere `.gitattributes` con `* text=auto` e `.editorconfig` con `end_of_line = lf`.

---

### A7-4 — BASSO — Nessun `tools/check_all.sh` / `check_all.ps1`

**Dove:** mancante

Non esiste uno script che esegua in sequenza: `generate_protocol.py`, `generate_pins.py`, pytest, `pio test -e native`, `pio run` per tutti gli env.

---

## Riepilogo problemi per livello

| ID | Livello | Area | Titolo breve |
|---|---|---|---|
| A1-1 | BLOCCANTE | Pinout | Tutti i pin `-1`, robot non si muove |
| A1-2 | BLOCCANTE | Pinout | `M2FB` non letto |
| A2-1 | BLOCCANTE | Scoring | `misidentifications` mai incrementato |
| A3-1 | BLOCCANTE | Firmware | Reverse speed = 0, riflesso nero inoperante |
| A3-2 | BLOCCANTE | Firmware | Nessun riallineamento yaw ai muri |
| A4-1 | BLOCCANTE | Pi | Priorita tile flottanti codice morto |
| A5-1 | BLOCCANTE | LoP | Heading ambiguo -> robot fermo per sempre |
| A1-3 | ALTO | Pinout | Frequenza PWM non verificata |
| A2-2 | ALTO | Scoring | `SBV` semantica errata (visits==1) |
| A2-3 | ALTO | Regolamento | `LIGHT_DURATION_MS = 5000`: margine assente |
| A2-4 | ALTO | Regolamento | Exit LED margine assente |
| A2-7 | ALTO | Missione | `remaining < 7` troppo corto |
| A3-3 | ALTO | Firmware | WCET loop 10 ms non misurato |
| A3-4 | ALTO | Firmware | SRAM con sensori abilitati non calcolata |
| A3-5 | ALTO | Firmware | Odometria fragile senza encoder |
| A4-2 | ALTO | Pi | `classification()` O(N^2) nel ciclo |
| A4-3 | ALTO | Pi | Rientro impossibile non gestito |
| A4-4 | ALTO | Pi | Disambiguazione heading non collegata |
| A5-2 | ALTO | LoP | Reboot Pi: timer non monotonic |
| A6-1 | ALTO | Visione | Distanza vittima: ToF laterale non affidabile |
| A6-2 | ALTO | Visione | Smiley confidence fissa a 0.9 |
| A1-4 | MEDIO | Pinout | D2 flottante: rischio filo volante |
| A1-5 | MEDIO | Pinout | IMU inaccessibile (canale = -1) |
| A2-5 | MEDIO | Scoring | SVI nel reliability bonus (da verificare) |
| A2-6 | MEDIO | Pi | Timer `time.time()` soggetto a salti NTP |
| A3-6 | MEDIO | Firmware | BlueGuard resetta sosta su micro-movimento |
| A3-7 | MEDIO | Firmware | `resetCause` ignorato dal Pi |
| A3-8 | MEDIO | Firmware | `command()` monoblocco, zero commenti |
| A4-5 | MEDIO | Pi | `serial_link` mai testato su pty reale |
| A4-6 | MEDIO | Pi | `os.replace` non atomico su Windows |
| A4-7 | MEDIO | Pi | Limite 2048 celle da verificare con dimensioni reali |
| A5-3 | MEDIO | LoP | Servo/LED non garantiti fermi dopo reboot |
| A6-3 | MEDIO | Visione | Nessun test su stampe reali |
| A6-4 | MEDIO | Visione | Anelli adiacenti stesso colore non testati |
| A7-1 | MEDIO | Qualita | Zero commenti nel codice principale |
| A7-2 | MEDIO | Qualita | Credits: documento mancante |
| A1-6 | BASSO | Firmware | SRAM istanze sensori non ottimizzate |
| A2-8 | BASSO | Scoring | `kit_points` manca test count > max |
| A2-9 | BASSO | Regolamento | TILE_MM costante, tolleranza +-10% non modellata |
| A3-9 | BASSO | Firmware | Telemetria senza RGB/clear pavimento |
| A4-8 | BASSO | Pi | Versioni non pinnate in `pyproject.toml` |
| A4-9 | BASSO | Pi | `picamera2` non dichiarata |
| A7-3 | BASSO | Qualita | Terminatori CRLF, nessun `.gitattributes` |
| A7-4 | BASSO | Qualita | Nessun `check_all.sh/ps1` |

---

## Piano di correzione Fase B: milestone F0–F6

> **FERMATI: aspetto il tuo OK prima di toccare qualsiasi file di codice.**
> Le sezioni 2 (risposte hardware) devono essere compilate prima di F1.

---

### F0 — Ambiente e baseline

**Obiettivo:** Ambiente riproducibile, tutti i test eseguiti da zero, risultati reali documentati.

**Attivita:**
1. Verificare Python >= 3.11 disponibile (se non installato: dichiararlo come bloccante).
2. Creare venv: `python -m venv .venv`.
3. Installare dipendenze: `pip install -e "raspberry/[dev]"`.
4. Verificare PlatformIO: `pio --version`.
5. Eseguire in sequenza e riportare esiti reali:
   - `python shared/generate_protocol.py`
   - `python shared/generate_pins.py`
   - `python -m pytest raspberry/tests -v --tb=short`
   - `python -m platformio test -d firmware -e native`
   - `python -m platformio run -d firmware -e megaatmega2560 ...`
6. Confrontare con `docs/TESTING.md` e segnalare ogni differenza.
7. Creare `tools/check_all.ps1` (Windows) e `tools/check_all.sh` (Linux/Pi).
8. Aggiungere `.gitattributes` e `.editorconfig`.
9. Commit: `"F0: reproducible baseline, check_all scripts, gitattributes"`.

**Riepilogo milestone:** esito test reale, confronto con TESTING.md, lista differenze.

---

### F1 — Verita hardware (dipende da: schemi PCB + risposte sez.2)

**Obiettivo:** `PINOUT.md` -> `pins.h` generato, flag granulari per sottosistema, nessun pin inventato.

**Attivita:**
1. Leggere i PDF degli schemi e aggiornare `PINOUT.md` (solo righe `certo`).
2. Eseguire `python shared/generate_pins.py` -> verificare `pins.h` generato.
3. Sostituire `HARDWARE_CONFIRMED` con flag granulari in `config.h`:
   `HW_MOTORS_CONFIRMED`, `HW_SENSORS_CONFIRMED`, `HW_IMU_CONFIRMED`, `HW_SERVO_CONFIRMED`, `HW_LED_CONFIRMED`, `HW_BUTTON_CONFIRMED`.
4. Compilare `TODO_SENSOR_CHANNEL_MAP` con i dati degli schemi.
5. Assegnare `TODO_IMU_BUS_CHANNEL` con il canale reale del mux.
6. Verificare conflitti di pin, timer PWM, livelli logici 3.3V/5V.
7. Se `M2FB` esiste: aggiungerlo a `pins.h` e leggerlo in `MotorDriver::tick()`.
8. Aggiornare `docs/OPEN_QUESTIONS.md` con i TODO rimasti.
9. Commit: `"F1: verified pinout, granular HW flags, M2FB"`.

**Riepilogo milestone:** `avr-size` output con sensori abilitati, lista TODO rimasti.

---

### F2 — Correzioni di correttezza (dipende da: F0, F1 parziale)

**Obiettivo:** Tutti i bug BLOCCANTE/ALTO risolti; ogni fix preceduto da un test che fallisce.

**Ordine consigliato:**

1. **SBV fix** (A2-2): `sbv = len(ledger["blue"])`.
2. **LIGHT_DURATION_MS margin** (A2-3, A2-4): aggiungere `LIGHT_MARGIN_MS = 200`.
3. **`misidentifications` counter** (A2-1): definire quando contare + test.
4. **`time.monotonic()` timer** (A2-6): sostituire `time.time()` in `run_state.py`.
5. **`classification()` caching** (A4-2): calcolare una volta prima del ciclo.
6. **Priorita flottanti** (A4-1): implementare classificazione provvisoria per frontiere.
7. **Rientro impossibile** (A4-3): loggare esplicitamente e tentare fallback.
8. **`reverseSpeedMmPerSecond` default** (A3-1): aggiungere test che verifica retreat con reverse > 0 e con = 0.
9. **Riallineamento yaw** (A3-2): implementare correzione yaw da muri laterali con soglie e guardie.
10. **`mission.py` remaining check** (A2-7): calcolare soglia dinamica basata su `KIT_REQUIREMENTS[victim.health]`.
11. **`resetCause` letto dal Pi** (A3-7): aggiornare `application.py`.
12. Commit per ogni fix: `"F2: fix SBV semantics (test: test_sbv_revisit)"`, ecc.

**Riepilogo milestone:** lista commit, esito pytest con/senza fix, lista prove da fare sul robot.

---

### F3 — Heading ambiguo dopo LoP (dipende da: F2)

**Obiettivo:** Procedura di disambiguazione sicura collegata al controller; testata con LoP iniettati.

**Attivita:**
1. Implementare `_disambiguate()` in `application.py`:
   - Chiamare `safe_disambiguation()` dopo `restore_ready()`.
   - Se trovata una direzione sicura: muovere il robot di mezzo passo, leggere i 4 ToF, confrontare con le 4 rotazioni del checkpoint.
   - Se una sola rotazione e compatibile: impostare heading e procedere.
   - Se ancora ambiguo: riprovare fino a N tentativi, poi applicare policy di last resort.
   - Solo dopo heading risolto: `self._restored = True`.
2. Testare nel simulatore: LoP in checkpoint simmetrici con 4 rotazioni diverse.
3. Testare LoP durante `RESTORE_CHUNK`.
4. Verificare che nessuna azione parta prima del pulsante.
5. Commit: `"F3: safe heading disambiguation integrated and tested"`.

**Riepilogo milestone:** procedura documentata, test eseguiti, casi residui ambigui documentati in OPEN_QUESTIONS.

---

### F4 — Leggibilita e struttura (dipende da: F2, F3)

**Obiettivo:** Codice leggibile dalla squadra; nessuna modifica di comportamento.

**Attivita:**
1. Aggiungere commento di modulo in testa a ogni file C++ e Python.
2. Suddividere `command()` in `main.cpp` per tipo di messaggio (`handleRestore()`, `handleMotion()`, `handleCalibration()`).
3. Spostare le classi di `hardware.h` in file separati: `drivers/motor.h`, `drivers/sensor_array.h`, ecc.
4. Aggiungere commenti "perche" (non "cosa") alle sezioni non ovvie.
5. Accorciare le righe > 120 caratteri.
6. Verificare che tutti i test passino dopo ogni refactoring.
7. Commit: `"F4: readable code, split command(), module headers"`.

---

### F5 — Test mancanti (dipende da: F2, F3, F4)

**Obiettivo:** Coverage significativa dei casi non coperti.

**Attivita (minimo richiesto):**
1. Test `serial_link.py` su pty (Linux/Pi: `pty.openpty()`) contro il Mega virtuale.
2. Fuzz del parser COBS/CRC: frame corrotti, troncati, concatenati.
3. Test proprieta esplorazione su campi casuali: mai nero, rientro entro 480 s, nessun premio duplicato.
4. Test LoP casuali con heading ambigui.
5. Test classificazione lineare/flottante con le figure del PDF.
6. Test cognitive target:
   - `0+2-1-2+1 = 0` -> unharmed
   - `1+1-1+0+0 = 1` -> stable
   - `2+2-1-1+0 = 2` -> harmed
   - `1+1+1+1+1 = 5` -> falso bersaglio
   - `[blue, blue, yellow, yellow, yellow]` = 4 -> falso
7. Test `sbv` con tile blu rivisitata.
8. Test `LIGHT_DURATION_MS` con jitter di 10 ms.
9. Riportare coverage con `pytest --cov`.
10. Commit: `"F5: missing tests, coverage report"`.

---

### F6 — Documentazione e consegna (dipende da: F0–F5)

**Obiettivo:** Repo consegnabile agli organizzatori; checklist fisica aggiornata.

**Attivita:**
1. Aggiornare `docs/TESTING.md` con ambiente reale, comandi reali, data, esito.
2. Pulire `docs/OPEN_QUESTIONS.md`: tenere solo i TODO genuini.
3. Aggiornare `docs/hardware/CALIBRATION.md` con tabelle da compilare in loco:
   - Soglie nero/argento/blu/rosso (clear APDS9960)
   - Bias giroscopio
   - Velocita lineare reale (mm/s a `maxPwm`)
   - Tempo di percorrenza di una tile
   - Distanza di frenata
   - Angolo rampe reali
4. Aggiornare `README.md`: build/avvio, limiti noti, Python >= 3.11.
5. Aggiornare `Credits.md`: aggiungere riferimento a questo audit (Antigravity, 2026-11-27).
6. Creare `docs/FINAL_REPORT.md` con matrice di prontezza (per ogni funzione -> stato: verificato in sim / compilato / da misurare sul robot / non implementato / rischio residuo).
7. Commit: `"F6: final documentation and delivery checklist"`.

---

## Lista prove fisiche obbligatorie (da fare tu sul robot, in ordine)

1. **Alimentazione e continuita:** verificare tensioni (+5V, 12V, 15V-S), separazione Pi dall'interruttore, filo volante D2 con pull-up o cablaggio a +5V, assenza di retroalimentazione USB.
2. **Bring-up sensori con mux:** eseguire `i2c_scan` e `sensor_test`, verificare che ogni VL53L1X, APDS9960 e MPU-6050 risponda sull'indirizzo e sul canale attesi.
3. **Motori a ruote sollevate:** eseguire `motor_test`, verificare direzione, corrente, SF e frenata.
4. **WCET loop 10 ms:** misurare il caso peggiore con oscilloscopio su un GPIO di debug; verificare watchdog 1 s non scatta.
5. **Calibrazioni geometria:** misurare velocita reale, distanza di una tile, tempo di percorrenza, angolo di frenata nera.
6. **Una tile:** avanzamento di 28 cm con robot in aria poi su pavimento, verifica encoder/odometria.
7. **Riflesso nero:** verificare che il sensore veda il nero e il robot si fermi **prima che più di metà robot entri nella tile nera** (§5.4.4, §5.5.1.b, pp. 23–24); misurare margine.
8. **Rampe/scale:** testare rilevamento pitch, cambio livello, evento ramp/stair.
9. **LoP completo:** power-cycle Mega con Pi acceso, 4 orientamenti al checkpoint, verifica restore completo, pulsante sblocca.
10. **Checkpoint simmetrico:** corridoio simmetrico, verifica procedura di disambiguazione.
11. **Visione con stampe reali:** acquisire immagini, calibrare LAB, misurare recall e falsi positivi su smiley e cognitive.
12. **Run complete da 8 minuti:** almeno 3 run complete, confronto score con arbitro.

---

## Errata

Rettifiche applicate nella Fase B dopo verifica diretta su `docs/inputs/RCJRescueMaze2027-draft.pdf` e `docs/inputs/Schematic_Kirby_2026-11-13.pdf`:

1. **Citazioni PDF corrette:** `A2-3` usa `§5.6.1, p. 24` (era erron. `§3.7, p. 19`); `A2-4` usa `§5.6.12, p. 26` (era erron. `§8`); `A2-9` usa `§3.8.6, p. 20` (era p. 19); `A7-2` usa `§1.4.3–1.4.4, p. 10` e `§4.4.7, p. 22` (era `§4.4, p. 21`). Verifica completa riga per riga in `docs/RULES_CHECK.md`.
2. **`A2-2` (`SBV`):** il PDF non contiene la citazione letterale attribuita in Fase A; `len(ledger["blue"])` è l'interpretazione naturale ma resta una domanda aperta per l'arbitro (`sbv_counts_revisited_tiles` configurabile).
3. **`A2-1` (`misidentifications`):** declassato da BLOCCANTE ad ALTO (il difetto era nella stima punteggio; implementate sia guardie preventive che contabilità `Scoring.misidentify()`).
4. **`A1-2` (`M2FB`):** declassato da BLOCCANTE ad ALTO dopo lettura di `Schematic_Kirby_2026-11-13.pdf` (il carrier U3 non espone `M2FB`; aggiunta rilevazione indiretta tramite deriva yaw in `MotionController`).
5. **`A3-1` (riflesso nero):** rimossi i valori ipotetici `70 mm/s`, `30 ms`, `2,1 mm` e corretto il criterio fisico della prova 7 da "entro 15 cm" a "prima di più di metà robot dentro la tile nera". Aggiunto blocco pre-run su `reverse_speed_mm_s == 0`.
6. **`A4-7` (limite 2.048 celle):** rimossa l'affermazione non supportata "massimo teorico 12×10×3" (assente nel PDF); adottato default prudente `16×16×3 = 768` celle.
7. **`A5-1` (heading ambiguo):** aggiunte le due debolezze in `heading_candidates()` e `_restore()` (wildcards su muri `UNKNOWN` e soglia/attesa fisse a 200 mm / ~1 s) e integrata la disambiguazione post-pulsante in `Controller._disambiguate()`.
8. **`A1-3`, `A3-3`, `A3-4`:** evidenziato che PWM, WCET e SRAM abilitati restano stime non misurabili senza hardware/toolchain AVR locale.
9. **Baseline test Fase A:** `TESTING.md` riportava risultati pre-esistenti non rieseguiti in Fase A; tutti i test Python eseguiti e verificati da zero nella Fase B (vedi `docs/TESTING.md`).

