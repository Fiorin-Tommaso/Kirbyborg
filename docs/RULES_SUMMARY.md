# Sintesi operativa del regolamento 2027

## Fonte e precedenza

Fonte analizzata: `docs/inputs/RCJRescueMaze2027-draft.pdf`, **RoboCupJunior Rescue Maze Rules 2027**, 32 pagine, ultimo aggiornamento **2026-09-08**.

Questa sintesi guida il software, ma il PDF inglese e i chiarimenti ufficiali pubblicati prima della gara hanno sempre precedenza. Prima della competizione occorre verificare anche le regole generali, eventuali adattamenti regionali e il forum ufficiale.

## 1. Campo e navigazione

Riferimenti: sezioni 3.1–3.5, pagine 13–16.

- Una tile misura **28 × 28 cm**. I muri sono alti almeno **12,5 cm**, lunghi una tile e posti sui bordi; supporti e pilastri fanno parte della definizione di muro.
- Il corridoio libero tra muri opposti è nominalmente **28 cm**: il controllo non può assumere muri infinitamente sottili.
- Il pavimento può essere liscio o tessuto, con dislivelli fino a **3 mm** e piccoli fori di fissaggio.
- Rampe diritte con inclinazione massima **25°**, senza un dislivello improvviso subito dopo la salita/discesa.
- Dossi fissi fino a **1 cm**, non su rampe o scale fuori dalla Dangerous Zone.
- Ostacoli alti almeno **15 cm**, di forma qualsiasi; se spostati restano nella nuova posizione.
- Scale con alzata massima **2 cm**, gradino superiore lungo almeno **15 cm**, inclinazione complessiva inferiore a **25°** fuori dalla Dangerous Zone.
- Le tile possono formare ponti sopra altre tile con altezza libera minima **25 cm**: la rappresentazione deve essere multilivello e non può identificare una cella soltanto con `(x,y)`.
- Una sola start tile, fuori dalla Dangerous Zone. La Dangerous Zone è circondata da muri, ha ingresso rosso e non è necessaria per completare il resto del campo.
- Nella Dangerous Zone: detriti non fissi fino a **1 cm**, dossi fino a **2 cm** anche su rampe, scale con inclinazione inferiore a **30°**.

Tutte le misure del regolamento hanno tolleranza **±10%** (sezione 3.8). I margini di sicurezza devono quindi essere calibrabili e non basati sul solo valore nominale.

## 2. Colori del pavimento

Riferimento: sezione 3.2, pagina 14.

| Colore | Significato | Comportamento richiesto |
|---|---|---|
| Nero | Buco | Evitarlo; visitarlo causa LoP. Il riflesso locale deve intervenire prima che più di metà robot entri nella tile |
| Argento | Checkpoint | Salvare stato completo e posizione in modo persistente; il punteggio non è duplicabile |
| Blu | Pozza/terreno difficile | Dopo la visita, restare fermi per **5 secondi consecutivi** prima di visitare un'altra tile |
| Rosso | Ingresso Dangerous Zone | Valutare rischio e utilità; l'ingresso è opzionale |

Le tile colorate sono fissate dagli organizzatori ma possono spostarsi leggermente. La loro posizione viene randomizzata prima della run e rivelata soltanto quando il robot inizia a muoversi: è vietata qualsiasi pre-mappatura (sezione 5.3).

## 3. Tile lineari e flottanti

Riferimento: sezione 3.3, pagine 14–15.

- Una tile è **lineare** se conduce alla start tile seguendo costantemente il muro più a sinistra oppure il muro più a destra.
- Tutte le altre sono **flottanti**.
- Le tile nere agiscono come **muri virtuali** nella classificazione.

Il classificatore deve quindi simulare entrambi i wall-follower sul grafo noto, includere le nere come ostacoli virtuali e aggiornare la classificazione quando cambia la conoscenza del campo. Una tile non sufficientemente verificata non deve essere presentata come classificata con certezza.

## 4. Vittime e falsi bersagli

Riferimenti: sezioni 3.6 e 5.6, pagine 17–19 e 24–26.

Le vittime si trovano a circa **7 cm** dal pavimento. Non sono poste su muri rivolti verso tile nere, argento, blu o rosse, né su tile con ostacoli, dossi o scale, né su rampe.

### Smiley

- Emoji del diametro di **4 cm**, con colore distinguibile dal muro e possibile rotazione.
- Faccina triste: **harmed**.
- Faccina neutra: **stable**.
- Faccina felice: **unharmed**.

### Cognitive target

Cinque zone concentriche considerate separatamente, con diametri nominali 1, 2, 3, 4 e 5 cm. Anche anelli adiacenti dello stesso colore vanno contati singolarmente.

| Colore | Valore |
|---|---:|
| Nero | −2 |
| Rosso | −1 |
| Giallo | 0 |
| Verde | +1 |
| Blu | +2 |

| Somma | Stato |
|---:|---|
| 2 | harmed |
| 1 | stable |
| 0 | unharmed |
| Qualsiasi altro valore | Falso bersaglio: non identificare |

Esempio di test dal centro verso l'esterno: giallo, blu, rosso, nero, verde = `0 + 2 − 1 − 2 + 1 = 0`, quindi **unharmed**.

Simboli, colori o combinazioni non previsti possono essere falsi e non devono essere identificati. La visione deve avere soglie di confidenza e un esplicito esito `unknown/rejected`, senza forzare ogni candidato in una classe valida.

## 5. Identificazione e kit

Riferimenti: sezioni 3.7 e 5.6, pagine 19 e 24–26.

### Identificazione valida

Il robot deve:

1. essere fermo entro **15 cm** dalla vittima;
2. usare esclusivamente l'Identification Light dedicata;
3. lampeggiare **ON 500 ms / OFF 500 ms**;
4. continuare per **5 secondi completi**, restando fermo.

### Kit

- Ogni kit deve misurare almeno **1,5 cm** in ciascuna dimensione e avere volume minimo **3,375 cm³** dopo il rilascio.
- Deve restare vicino alla vittima, senza rotolare o rimbalzare via.
- Il rilascio deve essere interamente entro **15 cm** dalla vittima; la posizione conta quando il robot è uscito completamente da tale raggio.
- Il rilascio deve essere chiaramente visibile all'arbitro.
- Nessun punto kit se la vittima non è stata identificata prima.
- Non esiste più il limite regolamentare di 8 kit, ma resta il limite fisico del magazzino.

| Stato | Kit premiati | Punti kit massimi |
|---|---:|---:|
| harmed | 2 | 10 con un kit, **30 totali** con due |
| stable | 1 | **10** |
| unharmed | 0 | 0 |

## 6. Robot e procedura LoP

Riferimenti: sezioni 4.1–4.4, pagine 20–22.

- Robot completamente autonomo, avviato manualmente dal capitano; nessun telecomando o dato esterno sul campo.
- Vietato dead reckoning pre-programmato basato su posizioni note.
- Un solo robot in campo, altezza massima **25 cm**, maniglia per sollevarlo.
- Vietati sensori o dispositivi che vedano oltre i muri e qualsiasi marcatura intenzionale del campo.
- Laser soltanto classe 1 o 2; alimentazione massima secondo le regole generali: **48 V DC** o **25 V AC RMS**.
- Un solo pulsante/interruttore fisico binario visibile per avviare il robot all'inizio e dopo un LoP.
- La procedura post-LoP può comprendere solo quel pulsante e al massimo **un ulteriore interruttore di taglio alimentazione**; va comunicata all'arbitro prima di ogni run.
- Una sola Identification Light, dedicata esclusivamente a vittime ed exit bonus e ben visibile.
- Il codice sorgente va consegnato prima della gara; lavoro esterno e licenze devono essere citati.

Conseguenza elettrica del progetto: per il ripristino progettato, il taglio deve spegnere Mega e motori ma lasciare alimentato il Raspberry Pi.

## 7. Tempo, visita e Lack of Progress

Riferimenti: sezioni 5.3–5.5, pagine 23–24.

- Il gioco dura al massimo **8 minuti**, includendo calibrazione e scoring run; inizia all'orario programmato, anche se la squadra non è pronta.
- Durante la calibrazione il robot non può muoversi autonomamente. Dopo l'inizio della scoring run non sono ammesse calibrazioni, modifiche di codice o selezione di programmi.
- Una tile è **visitata** quando più di metà del robot vi è dentro, vista dall'alto.
- LoP se: il capitano lo dichiara; il robot visita una nera; visita un'altra tile senza la sosta blu; danneggia il campo; una persona tocca campo o robot senza permesso.
- Dopo LoP il robot torna all'ultimo checkpoint visitato, oppure alla start se non ne ha visitati, in **qualsiasi orientamento**. Il tempo non si ferma.

Il timer del progetto deve quindi partire con il gioco/calibrazione, non essere riattivato dal pulsante di inizio movimento né da un ripristino LoP.

## 8. Punteggio della run

Riferimento: sezione 5.6, pagine 24–26.

| Voce | Punti |
|---|---:|
| Smiley identificata su tile lineare | 5 |
| Cognitive target identificato su tile lineare | 10 |
| Smiley identificata su tile flottante | 15 |
| Cognitive target identificato su tile flottante | 30 |
| Blu | 30 alla prima visita; −10 per ogni rivisita della stessa tile, minimo 0 per tile |
| Checkpoint | 10 |
| Tile con dossi attraversata | 5, una sola volta per tile |
| Rampa completata in salita o discesa | 10, massimo una volta per rampa |
| Scala completata in salita o discesa | 10, massimo una volta per scala |
| Misidentificazione | −5; il totale non scende sotto zero |

Una rampa o scala è completata quando il robot passa dal fondo alla cima, o viceversa, ed è interamente sulla tile orizzontale senza ribaltarsi.

### Reliability bonus

`max(0, SVI×10 + SRD×10 + SBV×10 − LoP×15)`

- `SVI`: identificazioni vittima riuscite.
- `SRD`: rilasci kit riusciti.
- `SBV`: visite blu riuscite secondo il regolamento.
- `LoP`: numero totale di Lack of Progress.

### Exit bonus

`SVI×10 + SBV×10 + SSN×5 + SRN×5`

- `SSN`: navigazioni di scale riuscite.
- `SRN`: navigazioni di rampe riuscite.

Per ottenerlo il robot torna sulla start tile, resta fermo e accende l'Identification Light per almeno **5 secondi**. La stessa segnalazione su una tile diversa è una misidentificazione. La strategia deve mirare a completare l'esplorazione e riservare comunque tempo sufficiente al rientro.

Nessun premio è duplicabile, salvo la specifica riduzione del punteggio blu alla rivisita. Contatori e identità degli elementi devono quindi sopravvivere ai LoP.

## 9. Fine gioco e implicazioni di strategia

Riferimenti: sezioni 5.7 e 6.1, pagine 26–27.

Il gioco termina per scadenza degli 8 minuti, chiamata del capitano oppure exit bonus sulla start. Il capitano può terminare anticipatamente conservando i punti ottenuti.

Per il punteggio di campionato, il field score di ogni round è normalizzato sul miglior team del round; la classifica finale include anche rubriche e Technical Challenge secondo i pesi del PDF.

Il planner dovrà:

- esplorare anche le tile flottanti, che triplicano il valore di identificazione;
- evitare rischi sproporzionati, poiché ogni LoP riduce la reliability di 15 punti;
- non rivisitare una blu senza necessità;
- trattare la Dangerous Zone come opzione costo/rischio;
- calcolare dinamicamente una deadline di rientro comprendente percorso, margini e 5 secondi di segnalazione;
- conservare in modo atomico mappa, contatori e checkpoint dopo ogni evento rilevante.
