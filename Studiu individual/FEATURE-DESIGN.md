CineBook: Feature Design

**Funcționalitate:** rezervarea atomică a locurilor | **Nivel:** Medium-Level Design | **Stare:** RFC propus

Document asociat: [SYSTEM-DESIGN.md](SYSTEM-DESIGN.md).

## 1. Problema și limitele

Doi spectatori pot vedea același loc disponibil și pot încerca simultan să îl rezerve. CineBook trebuie să confirme cel mult o rezervare pentru acel loc la aceeași proiecție, inclusiv când răspunsul HTTP se pierde. Funcționalitatea necesită proiectare de nivel mediu deoarece implică API, autentificare, DB, tranzacții concurente și recuperare după defectări. Nu include plata online, anularea, notificările sau expirarea rezervărilor confirmate.

## 2. Cerințe funcționale

### MUST
- Verifică tokenul, proiecția deschisă rezervărilor și 1–6 locuri distincte din sala proiecției.
- Confirmă toate locurile într-o tranzacție sau niciunul.
- Salvează rezervarea cu proprietarul derivat din token.
- Repetarea aceleiași cereri cu aceeași cheie returnează rezultatul confirmat, fără o nouă rezervare.
- Verifică apartenența la fiecare citire privată.

### SHOULD
- Returnează locurile aflate în conflict și permite actualizarea hărții.
- Afișează clar starea de rezultat neconfirmat după timeout.

### MUST NOT
- Confirmarea dublă a unui loc la aceeași proiecție.
- Folosirea cache-ului pentru decizia finală.
- Confirmarea înainte de commit sau expunerea proprietarului unei alte rezervări.

## 3. Calitate și volum

| ID | Țintă | Condiție |
|---|---|---|
| FQ-1 | P95 ≤ 2 secunde | 30 rezervări/s, dependențe sănătoase |
| FQ-2 | Zero confirmări duble | Concurență, restart, răspuns pierdut |
| FQ-3 | Recuperarea rezultatului confirmat la repetare | După restabilirea DB, cu aceeași cheie și identitate |
| FQ-4 | Snapshot ≤ 5 secunde sau indisponibil | Citire lider, ceasuri sincronizate |

Cu marja de 20%: 36 cereri/s × maximum 6 locuri = 216 verificări de locuri/s, cel mult 216 actualizări/s dacă toate reușesc, plus 36 rezervări și 36 înregistrări idempotente/s. Acestea sunt estimări logice, nu număr de operații fizice pe disc. Testarea trebuie să includă conflicte pe aceleași locuri, nu doar locuri distincte.

## 4. Arhitectură și contracte

```mermaid
flowchart LR
    U[Browser] --> LB[Load Balancer]
    subgraph CB[CineBook]
        LB --> API[Dashboard API - instante stateless]
        API -->|Citiri si tranzactii| DB[(DB lider)]
        API -->|Catalog necritic| R[(Redis)]
    end
    API --> I[Identity Provider]
```

API-ul validează identitatea și intrările. DB lider păstrează starea autoritativă. Redis nu participă la alocarea locurilor. Replicile catalogului nu sunt utilizate pentru confirmare sau citirea imediată a rezervării.

### 4.1 Modelul logic

```mermaid
erDiagram
    SCREENING ||--|{ SCREENING_SEAT : contains
    SEAT ||--o{ SCREENING_SEAT : identifies
    SCREENING ||--o{ BOOKING : receives
    BOOKING o|--|{ SCREENING_SEAT : reserves
    BOOKING ||--|| BOOKING_REQUEST : confirmed_by
```

| Înregistrare | Câmpuri relevante | Reguli |
|---|---|---|
| Screening | screening_id, hall_id, starts_at, status | Rezervabilă doar dacă este deschisă și nu a început |
| ScreeningSeat | screening_id, seat_id, booking_id | Cheie compusă unică; booking_id null înseamnă disponibil |
| Booking | booking_id, owner_id, screening_id, status, created_at | Proprietar extern; status confirmed după commit |
| BookingRequest | owner_id, idempotency_key, request_hash, booking_id | Pereche unică; hash al cererii normalizate; rezultat păstrat cel puțin cât rezervarea |

Invariante: fiecare loc aparține sălii proiecției; un loc are cel mult un booking_id; toate locurile unei rezervări aparțin aceleiași proiecții; rezervarea și cheia sa sunt salvate atomic. Nu există rezervări parțiale. În această versiune, tranziția locului este disponibil → rezervat; eliberarea ulterioară necesită o politică separată. Identificatorul extern al utilizatorului nu necesită tabel User local.

### 4.2 API

`GET /v1/screenings/{screeningId}/seats` returnează un snapshot, nu o promisiune de disponibilitate.

```json
{"screeningId":"sc-101","observedAt":"2026-12-02T14:00:00Z","seats":[{"seatId":"A1","available":true},{"seatId":"A2","available":false}]}
```

`POST /v1/bookings` necesită `Authorization: Bearer <token>` și `Idempotency-Key: 8a5d4c20-8d0a-4c60-9f31-111111111111`.

```json
{"screeningId":"sc-101","seatIds":["A1","A3"]}
```

Răspuns 201 Created, Location: /v1/bookings/b-501:

```json
{"bookingId":"b-501","screeningId":"sc-101","seatIds":["A1","A3"],"status":"confirmed","createdAt":"2026-12-02T14:00:03Z"}
```

Repetarea aceleiași cereri confirmate returnează 200 cu aceeași reprezentare. `GET /v1/bookings/b-501` returnează aceeași rezervare doar proprietarului. `GET /v1/bookings` listează rezervările proprii cu limit implicit 20, maxim 100, cursor și ordine descendentă după createdAt, departajată prin ID.

| Cod | Situație |
|---|---|
| 400 | JSON invalid, cheie absentă/invalidă, locuri duplicate sau număr invalid |
| 401 | Token absent sau invalid |
| 404 | Proiecție inexistentă sau rezervare invizibilă |
| 409 | Loc ocupat, proiecție închisă sau cheie refolosită cu alt conținut |
| 429 | Limită de frecvență depășită; respectă Retry-After |
| 503 | DB indisponibilă sau rezultat neconfirmat |

```json
{"error":{"code":"seat_unavailable","message":"Cel putin un loc nu mai este disponibil"}}
```

Propunere: maximum 10 încercări POST/minut/utilizator, aplicat distribuit; retry cu backoff și aceeași cheie. Limita trebuie validată cu produsul. Cheia este UUID, iar hash-ul folosește proiecția și lista de locuri sortată. Câmpurile ownerId, status și bookingId nu sunt acceptate în cerere.

## 5. Flux normal și concurență

### 5.1 Algoritm tranzacțional

1. Validează tokenul și intrările. Începe tranzacția pe lider.
2. Revendică perechea unică owner_id + idempotency_key. Dacă există o cerere confirmată, verifică hash-ul și returnează rezultatul existent; alt hash produce 409. Cererile simultane cu aceeași cheie așteaptă rezolvarea tranzacției inițiale.
3. Blochează proiecția pentru citire compatibilă între rezervări, dar incompatibilă cu închiderea ei; verifică starea și ora.
4. Blochează rândurile ScreeningSeat în ordine stabilă după seat_id; verifică existența și disponibilitatea tuturor. La conflict, rollback integral.
5. Creează Booking, asociază toate locurile și salvează rezultatul BookingRequest.
6. Commit durabil. Doar apoi trimite 201. La timeout cu rezultat necunoscut, returnează 503 dacă este posibil; clientul repetă aceeași cheie.

```mermaid
sequenceDiagram
    actor U as Spectator
    participant A as Dashboard API
    participant D as DB lider
    U->>A: POST bookings + token + key
    A->>A: Valideaza identitate si intrari
    A->>D: Begin si revendica cheia
    A->>D: Verifica proiectia si blocheaza locurile
    alt Toate disponibile
        A->>D: Salveaza booking, locuri si rezultat
        A->>D: Commit
        D-->>A: Commit confirmat
        A-->>U: 201 Confirmed
    else Cel putin un loc ocupat
        A->>D: Rollback
        A-->>U: 409 Conflict
    end
```

### 5.2 Răspuns pierdut și recuperare

```mermaid
sequenceDiagram
    actor U as Spectator
    participant A as API instanta 1
    participant D as DB lider
    participant B as API instanta 2
    U->>A: POST cu cheia K
    A->>D: Commit rezervare si rezultat K
    D-->>A: Commit confirmat
    Note over A,U: Raspuns pierdut sau proces oprit
    U->>B: Repeta POST cu aceeasi cheie K
    B->>D: Citeste rezultatul pentru proprietar si K
    D-->>B: Rezervarea existenta
    B-->>U: 200 Aceeasi rezervare
```

Dacă procesul cade înainte de commit, tranzacția este anulată și repetarea poate încerca din nou. Dacă DB nu poate confirma rezultatul, nu se creează o cheie nouă automat. După un 409 definitiv, clientul actualizează locurile și folosește o cheie nouă pentru o selecție nouă. Două chei diferite pentru același loc concurează pe același rând; a doua tranzacție vede locul ocupat după commit-ul primei. Deadlock-urile sau timeout-urile de blocare produc rollback și retry limitat, nu confirmare falsă.

## 6. Alternative și ADR

| Criteriu | A. Blocare pesimistă a rândurilor | B. Actualizare optimistă condiționată |
|---|---|---|
| Mecanism | Blochează locurile, verifică, actualizează atomic | Actualizează doar rândurile cu booking_id null; verifică numărul afectat, rollback dacă diferă |
| FQ-1 | Așteptare la concurență ridicată; timeout limitat | Mai puține citiri de blocare explicite, dar scrierile tot pot aștepta |
| FQ-2 | Blocări și tranzacție atomică | Condiție atomică și tranzacție pentru toate locurile |
| FQ-3 | Rezultat idempotent în aceeași tranzacție | Aceeași protecție idempotentă |
| FQ-4 | Snapshot citit de pe lider | Aceeași citire autoritativă |
| Cost | Blocări ținute până la commit | Verificare atentă a numărului de rânduri, rollback și retry |

Ambele opțiuni verifică proiecția și protejează închiderea ei concurentă; ambele necesită testare la sarcină.

### ADR-002 — Rezervarea locurilor

**Stare:** propus. **Context:** rezervări de maximum șase locuri, fără confirmări parțiale. **Decizie:** A, blocare pesimistă în ordine stabilă și tranzacție atomică. **Alternativă:** B, actualizări condiționate. **Motiv decisiv:** verificarea explicită a tuturor locurilor și explicarea clară a conflictelor. **Consecință negativă:** așteptări și posibile deadlock-uri la proiecții populare; se limitează durata tranzacției și se monitorizează blocările.

## 7. Implementare și verificare

1. Creează modelul logic și migrațiile cu unicitatea locurilor și cheilor.
2. Implementează autentificarea, validarea și tranzacția de rezervare.
3. Implementează repetarea sigură și citirea rezervărilor proprii.
4. Adaugă metrici pentru latență, conflicte, timeout, retry și durata blocărilor.
5. Lansează gradual; la defectări dezactivează rezervările noi, păstrând citirea celor confirmate dacă DB este disponibilă.

| Test planificat | Rezultat așteptat |
|---|---|
| Două cereri simultane pentru A1 | O confirmare, un conflict |
| A1 liber, A2 ocupat în aceeași cerere | Niciun loc nou rezervat |
| Aceeași cheie, același corp, simultan | O singură rezervare logică |
| Aceeași cheie, alt corp după commit | 409 |
| Proces oprit înainte de commit | Nicio rezervare parțială |
| Răspuns pierdut după commit | Retry returnează aceeași rezervare |
| Alt utilizator citește bookingId | 404 |
| Proiecție închisă concurent | Rezervarea este serializată față de închidere |
| Redis indisponibil | Rezervarea rămâne independentă de cache |
| Failover DB | Nicio confirmare pierdută sau dublată; altfel lansarea este blocată |
| 36 rezervări/s și proiecții populare | Măsurarea P95 și a conflictelor, verificarea invariantelor |

## 8. Riscuri și întrebări deschise

| Risc | Efect | Responsabil | Acțiune și termen |
|---|---|---|---|
| Blocări lungi | P95 depășit | Backend | Test de concurență înainte de acceptare |
| Pierdere rezultat la failover | Duplicare sau confirmare pierdută | Platformă | Test replicare durabilă și fencing înainte de lansare |
| Cheie ștearsă prea devreme | Retry nesigur | Backend | Păstrează cheia cât rezervarea; definește retenția înainte de implementare |
| Token fals sau acces străin | Date expuse | Security/QA | Teste de autorizare înainte de lansare |

| Întrebare | Responsabil | Acțiune | Termen |
|---|---|---|---|
| Când expiră rezervarea neachitată? | Product owner și cinema | Definește politica de eliberare | Înainte de implementare |
| Ce timeout și limită retry sunt potrivite? | Backend | Măsoară blocările și stabilește bugetul | Înainte de lansare |
| Cât timp se păstrează datele după proiecție? | Product owner | Definește retenția și perioada de retry | Înainte de implementare |


