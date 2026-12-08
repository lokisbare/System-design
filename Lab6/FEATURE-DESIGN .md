# Personal Investment Dashboard — Stock Price Feature Design

Document părinte: [SYSTEM-DESIGN.md](SYSTEM-DESIGN.md).

## 1. Problema și limitele

Citirile repetate ale prețurilor pot supraîncărca Market Data Store. Funcționalitatea trebuie să returneze un preț acceptat, cu timestamp și actualitate corectă, chiar dacă instanțele Dashboard se schimbă. Este necesară proiectarea la nivel mediu deoarece există două niveluri de cache, replicare asincronă, validare și căi de recuperare. Domeniul include numai citirea Stock Price; colectarea, istoricul și Watchlist sunt contracte adiacente, nu sunt reproiectate.

Funcționalitatea acoperă partea de citire a prețului din DASH-2 și identificarea datelor indisponibile din DASH-5 (Lab 1). Calculul portofoliului și gruparea investițiilor nu fac parte din acest RFC.

## 2. Cerințe

### MUST

- Verifică tokenul și formatul stockId înainte de accesarea cache-ului.
- Citește L1, Redis, apoi o replică eligibilă; folosește numai date acceptate.
- Calculează freshness la fiecare răspuns din provider_time; păstrează cached_at la copiere.
- Limitează accesul la replici și răspunde explicit când nu există date utilizabile.

### SHOULD

- Reunește citirile concurente pentru aceeași cheie și preîncarcă simboluri populare în limitele capacității.

### MUST NOT

- Nu prelungi valabilitatea prin GET, nu servi valori expirate, nu transforma lipsa în zero.
- Nu folosi liderul de scriere sau furnizorul ca fallback public obișnuit.
- Nu include identitatea utilizatorului sau Watchlist în cache-ul comun.

## 3. Calitate și capacitate

| Măsură | Țintă | Condiție |
|---|---|---|
| P95 răspuns | ≤ 2 s | 600 RPS Stock Price nominal, verificare la 720 RPS cu marjă |
| Vechime preț | ≤ 15 min | La orice răspuns 200 |
| Disponibilitate | 99,9% în sesiune / 99,5% în rest | Ținte lunare ale sistemului, nu rezultate măsurate |
| Capacitate API | 750 RPS după pierderea unei instanțe | 4 instanțe, 250 RPS fiecare, ipoteză Lab 4 |
| Admitere către DB | 360 RPS per replică eligibilă | 720 RPS cu două; 360 RPS cu una |

La cache rece sau Redis indisponibil, două replici oferă bugetul de 720 RPS pentru Stock Price, dar sarcina mixtă poate reduce capacitatea. Nu se presupune o rată de hit. Pragul de lag propus în Lab 4 este 30 s; limita de concurență inițială este 50 citiri/replică. Ambele trebuie testate.

## 4. Arhitectură și contracte

```mermaid
flowchart LR
    U[Browser] --> B[Load Balancer]
    I[Identitate externă]
    subgraph S[Dashboard - traseu Stock Price]
        B --> A[Dashboard Application x4 cu L1]
        A --> R[(Redis L2)]
        A -->|Citire limitată| D[(Read Replicas x2)]
        C[Collector] --> L[(Write Leader)]
        L -->|Replicare asincronă| D
    end
    A --> I
    C --> P[Furnizor date]
```

### Date și invariante

| Înregistrare | Câmpuri importante | Regulă |
|---|---|---|
| Stock | stock_id, exchange, symbol, currency | Identitate și monedă verificate |
| PricePoint | stock_id, provider_time, price, received_at | Cheie compusă; numai valori validate și commit-uite |
| Copie cache | simbol, piață, monedă, price, provider_time, cached_at | Copie temporară a unui PricePoint acceptat |

Cheie: `price:v1:NASDAQ:AAPL:USD`. Moneda provine din metadatele Stock, nu din input arbitrar. Prețul este zecimal exact, serializat ca șir. Ultimul preț se selectează după provider_time, nu received_at. Cache-ul poate reflecta o versiune acceptată anterioară, în limitele TTL și lag; nu promite citire strict liniarizabilă.

L1: maximum 5 s; Redis: maximum 30 s. Expirarea efectivă este minimul dintre TTL local, timpul rămas până la cached_at + 30 s și provider_time + 15 min. La copiere Redis → L1 se păstrează timestampurile și expirarea originală. La citire se verifică din nou limitele, inclusiv timestampuri viitoare invalide. `current` înseamnă vechime ≤ 5 min, `delayed` peste 5 și până la 15 min. Peste 15 min nu se returnează preț utilizabil. Cache-ul nu prelungește actualitatea sursei.

### Contract HTTP (Lab 5)

`GET /v1/stocks/NASDAQ:AAPL/price`, antet `Authorization: Bearer <access-token>`. stockId obligatoriu, format EXCHANGE:SYMBOL, fiecare parte 1–20 caractere majuscule, cifre, punct sau cratimă. Datele de piață sunt comune utilizatorilor autentificați. Nu există endpoint public pentru Redis sau Collector.

Exemplu 200, la 15:07 UTC:

```json
{"stockId":"NASDAQ:AAPL","price":"189.35","currency":"USD","providerTime":"2026-11-30T15:00:00Z","freshness":"delayed"}
```

| Status | Sens |
|---|---|
| 400 | stockId invalid |
| 401 | Token absent sau invalid |
| 404 | Stock inexistent sau niciun preț acceptat, confirmat din stocare |
| 429 | Limita de frecvență a clientului depășită; respectă Retry-After dacă este prezent |
| 503 | Date prea vechi, stocare indisponibilă sau capacitate epuizată |

```json
{"error":{"code":"service_unavailable","message":"Stock price is temporarily unavailable"}}
```

Un timeout nu dovedește inexistența datelor și nu produce 404. UI arată încărcare, preț și timestamp la succes, mesaj de autentificare la 401 și indisponibilitate la 503. Clientul nu repetă agresiv cererile.

## 5. Flux normal și recuperare

```mermaid
sequenceDiagram
    actor U as Utilizator
    participant A as Dashboard Application
    participant L as L1 local
    participant R as Redis L2
    participant D as Replica eligibilă
    U->>A: GET price + token
    A->>A: Verifică identitate și stockId
    A->>L: GET key
    alt L1 valid
        L-->>A: Copie acceptată
    else L1 miss sau expirat
        A->>R: GET key
        alt Redis valid
            R-->>A: Copie și expirare
            A->>L: Copiază fără prelungirea expirării
        else Redis miss, expirat sau timeout
            A->>A: Verifică buget și lag
            alt Capacitate disponibilă
                A->>D: Citește ultimul PricePoint acceptat
                D-->>A: Rezultat sau eroare
                opt Rezultat valid și utilizabil
                    A->>R: SET cu TTL limitat (best effort)
                    A->>L: SET cu TTL limitat
                end
            else Capacitate epuizată
                Note over A: Pregătește 503
            end
        end
    end
    A->>A: Recalculează actualitatea
    alt Preț utilizabil
        A-->>U: 200 cu price și freshness
    else Lipsă confirmată
        A-->>U: 404
    else Eșec sau preț expirat
        A-->>U: 503
    end
```

Tokenul invalid și inputul invalid se resping înaintea traseului din diagramă. Punctul de succes este emiterea răspunsului 200 după validarea finală a unei cotații acceptate; un SET reușit în Redis nu este punct de succes al datelor.

```mermaid
sequenceDiagram
    participant A as Dashboard Application
    participant R as Redis
    participant D as Read Replica
    participant C as Collector
    participant W as Write Leader
    A->>R: GET după L1 miss
    R--xA: Timeout
    A->>A: Admitere limitată
    A->>D: Citește preț acceptat
    alt Preț încă utilizabil
        D-->>A: PricePoint
        Note over A: 200 și L1 temporar
    else Replică indisponibilă sau preț expirat
        Note over A: 503, fără fallback la furnizor
    end
    C->>W: Commit date noi validate
    W-->>D: Replicare
    Note over R: Redis revine
    A->>R: GET la o cerere ulterioară
    R-->>A: Miss sau copie de verificat
    A->>D: Citire dacă este necesară și admisă
    D-->>A: Preț acceptat utilizabil
    A->>R: Reumple cu TTL limitat
```

La pierderea unei replici, se reduce bugetul la 360 RPS; dacă ambele cad, se servesc doar copii încă valabile. Recuperarea Redis folosește preîncărcare de maximum 100 simboluri populare, cu maximum 10 RPS din bugetul comun și numai când există capacitate liberă. Scrierile cache eșuate nu invalidează un rezultat DB valid. Reîncercările sunt limitate de bugetul de timp; o cerere nu trebuie să aștepte nelimitat.

## 6. Alternative și ADR

| Criteriu | A — Redis cache-aside fără L1 | B — L1 + Redis cache-aside |
|---|---|---|
| Rezultat | Redis hit sau replică eligibilă | L1 hit, Redis hit sau replică eligibilă |
| P95 | Un apel de rețea la Redis pentru fiecare citire; posibil cu dimensionare | L1 elimină o parte din apeluri; necesită măsurare |
| Actualitate | TTL 30 s și verificare provider_time | Aceleași reguli plus TTL L1 5 s și expirare moștenită |
| Defectare Redis | Toate miss-urile ajung la admitere DB | L1 absoarbe temporar o parte; apoi fallback limitat |
| Cost | Mai simplu, mai puține copii | Memorie per instanță, copii divergente temporar |

**ADR-002 — Cache pe două niveluri**

- Stare: propus; continuă alegerea din Lab 4.
- Context: 600 RPS Stock Price și simboluri citite repetat.
- Decizie: B, pentru reducerea apelurilor Redis și a dependenței de rețea pe traseul frecvent.
- Alternativă: A, viabilă dacă Redis și replicile sunt dimensionate corespunzător.
- Consecință negativă: complexitate suplimentară a expirării și diferențe temporare între instanțe. Niciuna dintre soluții nu garantează SLO fără teste.

## 7. Implementare și verificări

| Etapă | Verificare de acceptare |
|---|---|
| Contract și autentificare | 400 pentru ID invalid, 401 fără token, 404 pentru lipsă confirmată |
| Citire DB și actualitate | Preț de 5 min current; 5 min + 1 s delayed; peste 15 min 503 |
| Redis și L1 | Hit/miss; copierea nu resetează cached_at; expirare corectă |
| Admitere și replicare | Replică cu lag excesiv exclusă; buget redus la defectare |
| Test de încărcare | 600 și 720 RPS, cache rece/cald, pierdere instanță, P95 și rata de erori |
| Recuperare | Redis timeout și revenire; preîncărcare limitată; niciun apel direct la furnizor |

Monitorizare: P95, hit rate L1/L2, lag replici, RPS admis/refuzat, vechimea cotațiilor, 503 și timeout-uri. Lansare graduală; dacă L1 produce erori, dezactivează L1 și păstrează alternativa A cu aceleași limite. Nu dezactiva verificările de actualitate sau acces.

## 8. Riscuri și întrebări

| Risc | Efect | Responsabil | Acțiune |
|---|---|---|---|
| Resetarea accidentală a TTL | Date prea vechi | Backend | Teste cu ceas controlat și copiere Redis-L1 |
| Cache stampede | Saturare DB | Backend | Single-flight local și admitere globală independentă de Redis |
| Lag sau failover | Versiuni vechi | DBA | Excludere replici, teste de recuperare |
| Cotații întârziate de furnizor | 503 frecvent | Collector | Măsoară întârzierea și respectă cotele |

| Întrebare | Responsabil | Acțiune | Termen |
|---|---|---|---|
| Care este hit rate real? | QA + backend | Test cu distribuție realistă de simboluri | Înainte de acceptarea capacității |
| Ce timeout-uri per dependență încap în 2 s? | Backend | Măsoară și stabilește bugetul end-to-end | Înainte de implementarea retry |
| Cum se aplică admiterea globală fără Redis? | Platformă + DBA | Alege și testează un mecanism independent | Înainte de lansare |

Surse: Lab 1 (DASH-2 și DASH-5), Lab 4 (contract cache, capacitate și defectări), Lab 5 (API și freshness), Lecția 10 (RFC, ADR, alternative și riscuri), README Lab 10. Toate verificările sunt planificate, nu executate.
