# Crediti e responsabilità

## Materiali di riferimento

- RoboCupJunior Rescue Maze 2027 draft, aggiornamento 2026-09-08, copia ricevuta in `docs/inputs/RCJRescueMaze2027-draft.pdf`. SHA256: `064cdfb33c52b6dbae14b4855583cc3dcb25d0a502b3d9fd6bcc02beaf7a6972`.
- NXP MC33926 datasheet, definizione D2 disable active-low: https://www.nxp.com/docs/en/data-sheet/MC33926.pdf.
- Specifica di progetto fornita dall'utente nel documento `prompt_antigravity_robot_maze_v2.md`.

## Componenti di terze parti

Arduino core e Servo; PlatformIO e toolchain AVR; Adafruit MPU6050, APDS9960, VL53L1X, BusIO e Unified Sensor; TCA9548 di Rob Tillaart; Unity; Python, PyYAML, pyserial, NumPy, OpenCV e pytest. Picamera2 è opzionale e richiesto soltanto dal backend CSI.

Le librerie conservano le proprie licenze e attribuzioni; le versioni AVR verificate sono fissate nel progetto. Prima della consegna gara includere licenze effettive delle versioni distribuite e verificare eventuali modifiche locali. Il progetto non attribuisce al proprio autore le librerie di terzi e non dichiara una licenza complessiva senza scelta del titolare.

## Assistenza e ownership

Implementazione/documentazione sviluppate con assistenza AI Qoder sulla richiesta dell'utente. Dataset di visione generato sinteticamente con OpenCV; non è una raccolta di prestazioni sul robot reale. Gli schemi elettronici Kirby non erano disponibili durante lo sviluppo e nessuna netlist è stata inventata.

La squadra deve leggere, comprendere, provare e assumersi la responsabilità del software e dell'hardware, dichiarare l'assistenza ricevuta e rispettare i requisiti di ownership/valutazione del regolamento. Completare nomi della squadra, studenti, contributi individuali, BOM, TDP, poster e video prima dell'iscrizione/consegna. Non sono inventati nominativi o approvazioni di gara.
