CineBook: System Design

**Nivel:** High-Level Design 

## 1. Problema și domeniul de aplicare

CineBook permite spectatorilor să consulte filmele și proiecțiile disponibile, să aleagă locurile și să rezerve bilete online fără riscul ca același loc să fie confirmat pentru două persoane la aceeași proiecție.

Actorul principal este spectatorul autentificat. Administratorul cinematografului gestionează programul și sălile. Furnizorul extern de identitate autentifică utilizatorii. Echipa produsului și operatorii cinematografului sunt stakeholderi.

Obiective: căutarea filmelor, filtrarea după dată și cinematograf, vizualizarea locurilor, rezervarea și consultarea rezervărilor proprii. Confirmarea reprezintă o rezervare fără plată online, cu achitare la casierie. Nu sunt incluse plățile online, rambursările, recomandările personalizate, alegerea dinamică a tarifelor sau anularea de către client. Politica de expirare a rezervărilor confirmate înainte de proiecție trebuie stabilită înainte de lansare.

Constrângeri: locurile sunt resurse finite; disponibilitatea afișată poate deveni veche; identitatea și apartenența sunt verificate pe server. Toate ipotezele numerice sunt propuneri pentru CineBook, nu măsurători sau rezultate ale laboratoarelor Dashboard.

## 2. Cerințe funcționale

### MUST
- FR-1: Spectatorul poate consulta filmele și proiecțiile, cu filtre și paginare.
- FR-2: Spectatorul poate vedea locurile disponibile și ocupate pentru o proiecție.
- FR-3: Un spectator autentificat poate rezerva între 1 și 6 locuri pentru aceeași proiecție; toate sunt confirmate împreună sau niciunul.
- FR-4: Confirmarea include identificatorul rezervării și locurile rezervate.
- FR-5: Spectatorul poate consulta doar rezervările proprii.
- FR-6: Administratorul autorizat poate publica programul și configura sălile; nu poate elimina locuri deja rezervate.
- FR-7: În cazul unui răspuns pierdut, repetarea cererii cu aceeași cheie de idempotency permite recuperarea rezultatului confirmat.

### SHOULD
- Afișarea alternativelor disponibile după un conflict de rezervare.
- Afișarea momentului ultimei actualizări a disponibilității.

### MUST NOT
- Confirmarea aceluiași loc de două ori pentru aceeași proiecție.
- Afișarea rezervărilor altui utilizator.
- Confirmarea rezervării înainte de commit-ul durabil.
- Tratarea cache-ului drept autoritate pentru disponibilitatea finală.

## 3. Calitate și volum de lucru

| ID | Măsură și țintă | Condiție |
|---|---|---|
| QR-1 | P95 citiri ≤ 2 s | 3000 utilizatori concurenți, dependențe sănătoase |
| QR-2 | P95 rezervări ≤ 2 s | 30 cereri de rezervare/s, inclusiv conflicte normale |
| QR-3 | Disponibilitate lunară ≥ 99,9% | Cereri valide în perioada de funcționare; conflictele corect returnate nu sunt defectări |
| QR-4 | Zero confirmări duble | Inclusiv cereri concurente, timeout și restart |
| QR-5 | Vechimea snapshotului de locuri ≤ 5 s sau marcarea ca indisponibil | În condiții normale; verificare finală pe lider |

Ipoteză: 3000 utilizatori, fiecare efectuează o citire la 5 secunde; 5% din acest debit reprezintă suplimentar rezervări.

- Citiri: 3000 / 5 = 600 RPS.
- Rezervări: 600 × 0,05 = 30 RPS.
- Total: 630 RPS; cu marjă de 20%: 756 RPS.
- Dacă o instanță API susține 260 RPS la mixul dat, sunt necesare ceil(756/260)+1 = 4 instanțe pentru tolerarea pierderii uneia. Cele trei rămase oferă 780 RPS.
- Dacă o replică susține 400 citiri/s, două replici acoperă 720 citiri/s cu marjă; trei sunt necesare pentru tolerarea pierderii uneia. Citirile critice rămân pe lider și necesită dimensionare separată.
- Buget de indisponibilitate într-o lună de 30 zile: 43,2 minute.

Capacitățile sunt ipoteze de dimensionare, de verificat prin teste cu distribuția reală a traficului și concurență pe proiecții populare.

## 4. Arhitectură

### 4.1 System View (C4 Context)

```mermaid
flowchart LR
    U[ Spectator ] -->|Consulta si rezerva| S[CineBook System]
    A[ Administrator cinema ] -->|Gestioneaza programul| S
    S -->|Valideaza identitatea| I[Identity Provider]
```

### 4.2 Container View

```mermaid
flowchart TB
    U[Spectator] --> LB
    A[Administrator] --> LB
    subgraph CB[CineBook System]
        LB[Load Balancer L7] --> API[Web Dashboard si API - 4 instante]
        API --> C[(Redis - cache catalog)]
        API --> R[(Replici DB - catalog)]
        API --> P[(DB lider - rezervari si locuri)]
        P -->|Replicare| R
    end
    API --> I[Identity Provider]
```

Dashboard-ul gestionează UI și contractul REST, autentificarea, autorizarea și rezervările. Load balancer-ul distribuie cererile între instanțele sănătoase. Redis și memoria locală pot păstra catalogul, nu decid rezervările. Liderul DB gestionează tranzacțiile; replicile deservesc catalogul. Citirea rezervărilor proprii și a locurilor folosește liderul pentru a evita întârzierile de replicare. Failover-ul liderului necesită fencing și replicare durabilă pentru a evita pierderea rezervărilor confirmate.

### 4.3 Date autoritative

| Entitate | Identitate și rol |
|---|---|
| Movie | movie_id; titlu, durată |
| Cinema / Hall / Seat | cinema_id, hall_id, seat_id; configurația fizică |
| Screening | screening_id; film, sală, ora de început, stare |
| ScreeningSeat | screening_id + seat_id; disponibilitate și rezervare asociată |
| Booking | booking_id; owner_id extern, screening_id, created_at, status |
| BookingRequest | owner_id + idempotency_key; amprenta cererii și rezultatul durabil |

Disponibilitatea este derivată din locurile proiecției; Booking și ScreeningSeat sunt actualizate atomic. Numărul locurilor disponibile este derivat. Identitatea utilizatorului provine din token, nu din corpul cererii.

### 4.4 Contracte principale

| Metodă și cale | Rezultat |
|---|---|
| GET /v1/movies | 200, catalog filtrat, limit 20 implicit, maxim 100, cursor |
| GET /v1/screenings | 200, proiecții filtrate după film, cinema și dată; paginare identică |
| GET /v1/screenings/{screeningId}/seats | 200, snapshot cu observedAt |
| POST /v1/bookings | 201, rezervare confirmată; 200 la repetarea confirmată |
| GET /v1/bookings | 200, lista proprie, paginată |
| GET /v1/bookings/{bookingId} | 200, rezervarea proprie; 404 dacă lipsește sau nu aparține apelantului |
| POST /v1/admin/screenings | 201, proiecție publicată; rol administrator |

Listele folosesc ordine stabilă (ID pentru filme, ora și ID pentru proiecții, createdAt descendent și ID pentru rezervări). Erori comune: 400 intrare invalidă, 401 token invalid, 403 rol insuficient, 404 resursă invizibilă, 409 conflict, 429 limită depășită, 503 indisponibilitate. Corp comun: `{"error":{"code":"seat_unavailable","message":"Locul nu mai este disponibil"}}`.

## 5. Flux principal și defectări

```mermaid
sequenceDiagram
    actor U as Spectator
    participant S as CineBook System
    participant I as Identity Provider
    U->>S: Consulta filme si proiectii
    S-->>U: Catalog si program
    U->>S: Consulta locuri
    S-->>U: Snapshot disponibilitate
    U->>S: Rezerva locuri cu token si cheie
    S->>I: Verifica identitatea daca este necesar
    alt Identitate valida si locuri disponibile
        S->>S: Commit atomic al rezervarii
        S-->>U: 201 Confirmare
    else Loc deja rezervat
        S-->>U: 409 Alege alte locuri
    else Dependenta indisponibila
        S-->>U: 503 Rezultat neconfirmat, reincearca aceeasi cheie
    end
```

Punctul de succes este commit-ul durabil al rezervării și al rezultatului idempotent. Dacă răspunsul se pierde, clientul nu presupune eșecul și repetă aceeași cerere. Dacă Redis cade, catalogul poate fi citit din DB cu limitare de trafic. Dacă liderul cade, rezervările nu sunt confirmate până la recuperarea sigură. Dacă autentificarea nu poate fi verificată, accesul privat este refuzat temporar.

## 6. Soluții și decizie

| Criteriu | A. Monolit modular scalat | B. Servicii Catalog și Booking separate |
|---|---|---|
| Funcționalitate | Module într-un API, DB tranzacțională | API gateway, servicii independente, Booking deține locurile |
| QR-1 și QR-2 | Scalare orizontală și cache; testare mix | Scalare independentă; cost de rețea și testare |
| QR-3 | Instanțe redundante, failover DB | Redundanță pe fiecare serviciu; mai multe dependențe |
| QR-4 | Tranzacție locală unică | Tranzacție locală în Booking; catalogul nu decide disponibilitatea |
| QR-5 | Citire lider pentru locuri | Booking furnizează snapshotul direct |
| Cost și risc | Deploy comun, concurență pentru resurse | Contracte între servicii, operare și observabilitate mai complexe |

### ADR-001 — Arhitectura CineBook

**Stare:** propus. **Context:** volum moderat, rezervări cu consistență strictă. **Decizie:** A, monolit modular cu instanțe stateless. **Alternativă:** B, servicii separate. **Motiv decisiv:** tranzacții locale și operare mai simplă fără a împiedica scalarea orizontală. **Consecință negativă:** catalogul și rezervările împart capacitatea și ciclul de deploy; se impun limite de concurență și monitorizare separată.

## 7. Riscuri și întrebări deschise

| Risc | Efect | Responsabil | Acțiune și termen |
|---|---|---|---|
| Proiecție populară | Blocaje DB și latență | Backend | Test concurență înainte de acceptare |
| Failover cu date pierdute | Rezervări duble | Platformă | Replicare durabilă, fencing și test failover înainte de lansare |
| Cache vechi | Catalog neactualizat | Backend | TTL, invalidare și fallback înainte de lansare |
| Acces neautorizat | Expunere date | QA/Security | Teste de apartenență înainte de lansare |

| Întrebare | Responsabil | Acțiune | Termen |
|---|---|---|---|
| Este realist traficul estimat? | Product owner | Confirmă cererea și mixul | Înainte de acceptarea designului |
| Când expiră rezervările neachitate? | Operator cinema | Definește politica și eliberarea atomică | Înainte de implementare |
| Ce garanții oferă furnizorul de identitate? | Platformă | Confirmă validarea și rotația cheilor | Înainte de integrare |

## 8. Pregătirea implementării

1. Modelează catalogul, proiecțiile și locurile; implementează contractele REST.
2. Implementează rezervarea atomică conform [FEATURE-DESIGN.md](FEATURE-DESIGN.md).
3. Adaugă cache catalog, replici, load balancer și metrici.
4. Verifică accesul privat, concurența, timeout-urile și failover-ul.
5. Lansează gradual după validarea QR-urilor; la regresii oprește rezervările noi fără a pierde cele confirmate.

