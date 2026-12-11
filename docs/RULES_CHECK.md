# Verifica riga per riga: `RULES_SUMMARY.md` ↔ `RCJRescueMaze2027-draft.pdf`

**Documento sorgente:** `docs/inputs/RCJRescueMaze2027-draft.pdf` (32 pagine, agg. 2026-09-08).
Ogni voce riporta sezione, pagina esatta del PDF, riferimento nel codice e stato reale di verifica.

| Argomento | `RULES_SUMMARY.md` | Regolamento PDF (Sez., Pag.) | Implementazione | Esito |
|---|---|---|---|---|
| Dimensioni tile (28 × 28 cm) | §1, r. 13 | §3.1.2, p. 13 | `config.h:TILE_MM = 280` | **Conforme** (nominale) |
| Muri (≥ 12,5 cm, lunghezza tile) e pilastri | §1, r. 13-14 | §3.1.3-4, p. 13; §3.3.3, p. 15 | Soglia ToF `wall_threshold_mm = 200` | **Conforme** |
| Tolleranza misure ±10% | §1, r. 24 | §3.8.6, p. 20 (nota: in PDF è p. 20, non p. 19) | Margine fusione `< TILE_MM/3` in `motion.h`; soglia ToF configurabile | **Parziale** (range ±10% non esplicito in `config.h`) |
| Rampe diritte max 25°, no picco immediato | §1, r. 16 | §3.1.5-6, p. 14 | `rampPitchDegrees`, `levelTransitionHeightMm` | **Non verificabile in sim** (da tarare sul campo) |
| Dossi (≤ 1 cm / ≤ 2 cm in DZ) e scale (< 25° / < 30° DZ) | §1, r. 17, 19, 22 | §3.4.1,6,7 pp. 15-16; §3.5.4-7 p. 16 | `bumpAcceleration`, eventi `SpeedBump`/`Stairs` | **Non verificabile in sim** (euristica da calibrare) |
| Ostacoli (≥ 15 cm, riposizionabili) | §1, r. 18 | §3.4.3-5, p. 15 | `obstacleStopMm = 65` | **Parziale** (fisico non testato) |
| Ponti (altezza libera ≥ 25 cm), multilivello `(x,y,z)` | §1, r. 20 | §3.2.7, p. 14 | `Position(x,y,z)`, `WorldMap.transitions` | **Conforme** (verificato in sim) |
| Dangerous Zone (ingresso rosso, opzionale, start fuori) | §1, r. 21 | §3.5.1-8, p. 16 | `Floor.RED`, `dangerous_zone_cost = 50` | **Conforme** |
| Nero = buco; riflesso prima di > 50% robot | §2, tab. | §3.2.3, p. 14; §5.5.1.b, p. 24 | `Floor.BLACK`, `reverseSpeedMmPerSecond` (blocca pre-run se 0) | **Bloccato da calibrazione** (prova fisica obbligatoria) |
| Argento = checkpoint persistente | §2, tab. | §3.2.4, p. 14 | `Floor.SILVER`, `RunState.visit()` + `checkpoint.json` | **Conforme** |
| Blu = sosta 5 s consecutivi prima di altra tile | §2, tab. | §3.2.5.b, p. 14; §5.5.1.c, p. 24 | `BlueGuard` (`BLUE_WAIT_MS = 5200`, reset su `!stopped`) | **Conforme** |
| Nessun pre-mapping / posizioni randomizzate | §2, r. 37; §6, r. 118 | §3.3.6, p. 15; §4.1.3, p. 20; §5.2.5, p. 22; §5.3.7, p. 23 | Nessun layout nel codice; mappa appresa a runtime | **Conforme** |
| Tile lineari vs flottanti + nere muri virtuali | §3, r. 43-47 | §3.3.1-2, pp. 14-15 | `Planner.classification()` con `Floor.BLACK` bloccante | **Conforme** |
| Vittime ~7 cm, mai su muri verso tile speciali/rampe | §4, r. 53 | §3.6.2-3, p. 17 | `Mission.rescue()` esclude BLACK/SILVER/BLUE/RED/ramp/stairs/bump/obstacle | **Conforme** |
| Smiley 4 cm, colore distinto, rotazioni | §4, r. 57-60 | §3.6.4, pp. 17-18 | `VictimDetector.smiley()` + rettifica ellissi | **Verificato su PNG sintetiche** (stampe reali da validare) |
| Cognitive 5 anelli (1..5 cm), anelli adiacenti separati | §4, r. 64-81 | §3.6.5-6, pp. 18-19 | `VictimDetector.cognitive()`, `cognitive_health()` | **Conforme** (stampe reali da validare) |
| Falsi bersagli rifiutati (somme ≠ 0,1,2 o colori/simboli ignoti) | §4, r. 79, 83 | §3.6.7, p. 19 | `HEALTH_BY_SUM.get(...)` → `None`; soglia confidenza | **Conforme** |
| Identificazione: fermo, ≤ 15 cm, 500/500 ms per 5 s completi | §5, r. 91-96 | §5.6.1, p. 24 (nota: audit citava erron. §3.7 p.19) | `stopped`, `0 < distance_mm <= 150`, `LIGHT_DURATION_MS + LIGHT_MARGIN_MS = 5200` | **Conforme** (distanza reale camera/ToF da tarare) |
| Kit ≥ 1,5 cm / ≥ 3,375 cm³, entro 15 cm, nessun kit senza ID | §5, r. 100-105 | §3.7.2-3, p. 19; §5.6.3-5, pp. 24-25 | `Mission.rescue()` identifica prima di `DEPLOY_KIT`; `KIT_REQUIREMENTS` | **Parziale** (caduta fisica kit da verificare) |
| Robot autonomo, altezza ≤ 25 cm, maniglia, no vista oltre muri | §6, r. 117-120 | §4.1.1-5, p. 20; §4.2.7,9,10, p. 21 | Vincoli meccanici/costruttivi | **Non verificabile via software** (ispezione fisica) |
| Laser solo classe 1 o 2 (con datasheet) | §6, r. 121 | §4.2.4, p. 20 | VL53L1X (Classe 1 da datasheet ST, allegare PDF) | **Da allegare datasheet** |
| Un solo pulsante + max 1 interruttore taglio (dichiarato prima) | §6, r. 122-123 | §4.2.8, p. 21 | `Button` + `SW1` (separazione alimentazione Pi da verificare) | **Parziale** (cablaggio Pi/SW1 da verificare) |
| Una sola Identification Light dedicata | §6, r. 124 | §4.2.11, p. 21 | `IdentificationLight` | **Conforme** |
| Consegna codice sorgente e crediti lavoro esterno/licenze | §6, r. 125 | §1.4.3-4, p. 10; §4.4.7, p. 22 | `Credits.md`, `README.md` | **Conforme** (da aggiornare in F6) |
| Durata massima 8 min (incl. calibrazione), no modifiche in run | §7, r. 133-134 | §5.3.1-9, p. 23 | `duration = 480`, `runLocked` in `main.cpp`, timer monotonic | **Conforme** |
| Definizione tile visitata (> 50% robot dentro la tile) | §7, r. 135 | §5.4.4, p. 23 | Odometria + ToF in `motion.h` | **Non verificabile in sim** (prova su pista) |
| LoP: ritorno ultimo checkpoint/start in qualsiasi orientamento | §7, r. 137 | §5.5.2, p. 24 | `RunState.boot()`, `_restore()` + `_disambiguate()` | **Conforme** |
| Punteggi vittime, blu (−10 rivisite, min 0), checkpoint, dossi, rampe, scale | §8, tab. | §5.6.2,6,8-11, pp. 24-26 | `Scoring.estimate()`, `blue_points()`, `unique()` | **Conforme** |
| Reliability bonus (`SVI×10 + SRD×10 + SBV×10 − LoP×15`, ≥ 0) | §8, r. 162 | §5.6.7, p. 25 | `Scoring.estimate()` | **Conforme** (vedi ambiguità SBV sotto) |
| Semantica `SBV` su tile blu rivisitate | §8, r. 166 | §5.6.6-7,12, pp. 25-26 | `sbv_counts_revisited_tiles=True` (default) + test di entrambe le varianti | **Ambiguo nel PDF** (voce in `OPEN_QUESTIONS.md`) |
| Exit bonus: ritorno start, fermo, luce accesa ≥ 5 s | §8, r. 171-176 | §5.6.12, p. 26 (nota: audit citava erron. §8) | `Mission.exit()` + `pose.position == start.position` | **Conforme** |
| Nessun premio duplicato | §8, r. 178 | §5.6.13, p. 26 | `Scoring.identify/deployed/unique` | **Conforme** |
| Misidentificazione (−5 pt: ID > 15 cm o exit fuori start, min 0) | §8, tab. | §5.6.14, p. 26 | Guardie preventive + `Scoring.misidentify()` | **Conforme** |
| Fine gioco (8 min, chiamata capitano, exit bonus) | §9, r. 184 | §5.7.1-2, p. 26 | `run_loop()`, `cli.py`, `Mission.exit()` | **Conforme** |
