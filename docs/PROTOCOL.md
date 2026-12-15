# Protocollo seriale v2

La sorgente è `shared/protocol.yaml`; `shared/generate_protocol.py` genera identificatori C++/Python, layout Python e riconoscimento tipi C++. Il prefisso C++ `MSG_` evita la collisione con il registro AVR `PING`. Non editare a mano i file generati.

## Frame

Prima del COBS:

| Offset | Tipo | Campo |
|---|---|---|
| 0 | u8 | versione, 2 |
| 1 | u8 | message ID |
| 2 | u8 | flags, 0 oppure 1 (richiede ACK) |
| 3 | u8 | sequenza |
| 4 | u16 LE | numero byte payload |
| 6 | byte[] | payload |
| 6+n | u16 LE | CRC16 sui primi 6+n byte |

CRC16-CCITT-FALSE: polinomio 0x1021, iniziale 0xFFFF, nessuna riflessione, xor finale 0; `123456789` dà 0x29B1. Pacchetto massimo 192 byte, payload massimo 180. Il frame sul filo è COBS + delimitatore 0. Il parser scarta frame tronchi, overflow fino al prossimo delimitatore, versione/tipo/flags/CRC non validi. Il controllo semantico dei payload è nel ricevitore del comando.

Sequenze host 1–255, nessun riuso con comando ancora in volo. Sequenze dei due mittenti indipendenti. ACK payload di un byte è la sequenza del frame ricevuto, non una nuova azione. ACK non richiede ACK.

## Messaggi e payload

Tutti i numeri multibyte sono little-endian. Le stringhe sono UTF-8 senza terminatore.

| ID | Messaggio | Payload |
|---|---|---|
| 01 | PING | vuoto |
| 02 | RESTORE_BEGIN | session u32, total u32, CRC32 u32 |
| 03 | RESTORE_CHUNK | session u32, offset u32, fino a 172 byte |
| 04 | RESTORE_END | session u32, CRC32 u32 |
| 05 | MOVE_TILE | count u8=1, target x/y/z i16; adiacenza e limiti verificati |
| 06 | TURN | gradi i16, ±90 o ±180 |
| 07 | STOP | vuoto |
| 08 | DEPLOY_KIT | count u8, side u8 verificato nella cinematica |
| 09 | LED | u8: 0 off, 1 fisso, 2 blink |
| 0A | CALIBRATE | u8: 0 gyro, 1 nero, 2 argento, 3 EEPROM |
| 0B | CONFIG_SET | key u8, value u8; key 0 = heading 0–3 da fermo |
| 0C | HEARTBEAT | vuoto |
| 81 | BOOT | reset cause u8, firmware version u16 (low byte protocol=2, high byte minor=0), boot counter u32 |
| 82 | BUTTON_PRESSED | vuoto |
| 83 | TELEMETRY | 32 byte, tabella seguente |
| 84 | EVENT | event u8, data u8 |
| 85 | CMD_DONE | command sequence u8 |
| 86 | CMD_FAIL | command sequence u8, reason u8 |
| 87 | ACK | received sequence u8, bidirezionale |
| 88 | LOG | testo UTF-8 |
| 89 | READY | vuoto |
| 8A | HEARTBEAT_ACK | vuoto |

### Telemetria

| Offset | Campo |
|---|---|
| 0,2,4,6 | ToF front/right/rear/left, i16 mm; −1 non valido o scaduto |
| 8,10,12 | yaw/pitch/roll, i16 centesimi di grado |
| 14 | floor u8: normal0, black1, silver2, blue3, red4, unknown5 |
| 15 | corrente u16 mA |
| 17 | validità u8: bit0 IMU, bit1 pavimento, bit2..7 sensori CN1..CN6 che hanno risposto negli ultimi 300 ms |
| 18 | free SRAM u16 byte |
| 20 | heading u8: N0 E1 S2 W3, 255 ignoto |
| 21 | started u8 |
| 22 | motori stopped u8 |
| 23 | status_flags u8: bit0 flag hardware attivi, bit1 movimento calibrato (velocità misurate), bit2 IMU con assi plausibili, bit3 calibrazione gyro in corso, bit4 tutti e 6 i sensori del mux presenti all'avvio, bit5 guasto driver (SF), bit6 sovracorrente prolungata. Il Pi non comanda movimenti finché bit1 e bit2 non sono a 1 e bit3 a 0 |
| 24,26,28,30 | floor R/G/B/Clear grezzi APDS9960, u16 ciascuno |

Eventi 1 tile_entered (data=floor), 2 ramp_up, 3 ramp_down, 4 stairs, 5 speedbump, 6 black_avoided, 7 blue_wait_done, 8 stall, 9 kit_released (data=count). Le features sono candidati da calibrare/validare sul campo. Per ramp_up/down, data=1 indica cambio livello confermato dalla stima di altezza calibrata; data=0 non cambia z.

Reason: 1 unsafe, 2 hardware_missing, 3 busy, 4 timeout, 5 sensor_lost, 6 fault, 7 invalid_payload, 8 restore_error, 9 run_locked, 10 black, 11 heading_unknown.

## Affidabilità

ACK timeout 250 ms, al massimo quattro ritrasmissioni oltre all'invio iniziale. Il Pi ritrasmette lo stesso comando e la stessa sequenza fino all'ACK. Il Mega riconosce la stessa sequenza/tipo/fingerprint, reinvia ACK e, se già concluso, la completion memorizzata: non esegue di nuovo il kit.

BOOT, BUTTON, EVENT, CMD_DONE/FAIL e READY hanno flag affidabile. Il Mega li mantiene in una coda ordinata, attende ACK e ripete lo stesso frame. Il Pi invia ACK prima del callback e deduplica. TELEMETRY, LOG e heartbeat sono best effort. L'ordine degli eventi critici precede la completion dell'azione.

Heartbeat ogni 250 ms, timeout 1.000 ms. Perdita heartbeat, retry critico esaurito, coda critica piena, fault motore o power-cut sense fermano il Mega. La ripresa richiede restore valido e pulsante; non si ripete una primitiva fisica dall'esito incerto.

## Restore

Session u32 nuovo per ogni trasferimento. Il Mega è fermo e `ready=false` dal BEGIN; accetta soltanto offset contigui della sessione attiva. CRC32 IEEE riflesso 0xEDB88320, iniziale/finale XOR 0xFFFFFFFF, uguale a `zlib.crc32`. END valido committa atomico e produce DONE + READY. Chunk di vecchie sessioni, fuori ordine o stream incompleti non abilitano movimento.

Lo stream contiene header di 20 byte (`<4sHHBBhhhHH`): `RSM1`, width, height, levels, heading, x/y/z, kits, bitmap bytes. Segue bitmap due bit per tile nell'ordine `((z*height)+y)*width+x`, poi JSON canonico dello stato completo. Bitmap: unknown0, visited1, black2, blue3. Il Mega verifica tutto lo stream ma mantiene solo bitmap/header; il Pi conserva mappa, ledger, timer e confidenza.

## Messaggi LOG del Mega (diagnostica)

Il Mega manda un frame `LOG` (testo) solo quando qualcosa cambia; il Pi li salva come `firmware_log` nel registro eventi.

| Testo | Significato |
|---|---|
| `AVVIO sensori=0x3F imu=1 motori=1` | All'accensione: sensori del mux che hanno risposto (bit0 = CN1 … bit5 = CN6), IMU, driver motori abilitato |
| `NON_CALIBRATO: ...` | Manca la calibrazione velocità (`v` nel firmware calibration): il robot non si muoverà |
| `GYRO_PRONTO bias_cdps=N` | Calibrazione gyro finita (bias in centesimi di grado/s) |
| `SENSORE_PERSO CNx` / `SENSORE_OK CNx` | Il sensore sul connettore CNx ha smesso di rispondere / è tornato |
| `IMU_PERSA` / `IMU_OK` | IMU muta / tornata |
| `GUASTO_DRIVER SF` | Il driver MC33926 segnala corto o surriscaldamento |
| `SOVRACORRENTE mA=N` | Corrente del cingolo sinistro sopra `maxCurrentAmps` per più di 200 ms |
| `I2C_SBLOCCATO volte=N` | Il bus I2C si era bloccato ed è stato sbloccato (N volte dall'avvio) |
