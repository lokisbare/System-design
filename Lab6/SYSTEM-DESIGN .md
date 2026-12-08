# Personal Investment Dashboard — System Design


Document asociat: [FEATURE-DESIGN.md](FEATURE-DESIGN.md).

## 1. Problema și domeniul de aplicare

Utilizatorul are nevoie de o imagine coerentă a pieței și de o listă privată de acțiuni urmărite. Dashboard-ul oferă informații validate, cu momentul observației și indicarea întârzierii, fără a promite cotații în timp real. Actorul principal este utilizatorul autentificat; furnizorul de date și serviciul extern de identitate sunt dependențe. Obiectivele sunt consultarea rapidă, protejarea datelor private și recuperarea după defectări. Nu sunt incluse ordinele de tranzacționare, deținerile, profitul/pierderea, SSE sau partajarea publică. Cotele furnizorului, întârzierile acestuia și capacitatea stocării limitează proiectarea.

### 1.1. Trasabilitate față de Laboratorul 1

Promisiunea inițială din Lab 1 este urmărirea investițiilor și a evoluției portofoliului într-un singur loc. Cercetarea a identificat lista de investiții urmărite din Google Finance și urmărirea variației prețului din TradingView. Investitorul individual rămâne actorul principal, furnizorul financiar rămâne sistem extern, iar brokerul nu este integrat. Echipa produsului și investitorii potențiali sunt stakeholderi, nu actori direcți. Serviciul extern de identitate este o completare din proiectarea ulterioară.

| Cerință inițială | Acoperire în domeniul actual Lab 10 |
|---|---|
| DASH-1 — Adăugarea unei investiții | FR-4: adăugarea unei acțiuni suportate în Watchlist privat |
| DASH-2 — Preț și variație | FR-1/FR-2: consultarea pieței, prețului, variației disponibile și istoricului |
| DASH-3 — Valoarea și evoluția portofoliului | Amânată: deținerile și calculul valorii portofoliului sunt în afara domeniului actual |
| DASH-4 — Organizarea investițiilor | Acoperire parțială prin Watchlist; grupurile personalizate sunt amânate |
| DASH-5 — Date indisponibile | FR-3/FR-5: validare, timestamp și marcarea datelor lipsă sau învechite |

Se păstrează excluderile inițiale: tranzacționarea, recomandările personalizate și analiza tehnică avansată. Domeniul mai restrâns din README Lab 10 și Lab 5 prevalează pentru această propunere; amânarea DASH-3 și a grupurilor DASH-4 trebuie confirmată de responsabilul de produs înainte de acceptarea proiectării.

## 2. Cerințe funcționale

### MUST

- FR-1: Afișează imaginea pieței, acțiunile în tendințe, căutarea după nume/simbol și filtrarea, cu paginare limitată.
- FR-2: Afișează detaliile acțiunii, ultimul preț acceptat și istoricul zilnic al sesiunilor încheiate.
- FR-3: Validează datele furnizorului înainte de commit și păstrează marcajele temporale originale.
- FR-4: Permite citirea, adăugarea și eliminarea elementelor din Watchlist doar proprietarului autentificat; confirmă modificările după commit.
- FR-5: Afișează explicit lipsa datelor, întârzierea și indisponibilitatea; păstrează ultima înregistrare acceptată la eșecul sincronizării.

### SHOULD

- Reia sincronizarea după întrerupere și limitează reîncercările conform cotei furnizorului.
- Folosește cache pentru datele comune și limitează traficul către stocare în caz de defectare.

### MUST NOT

- Nu afișa date invalide, prețuri lipsă ca zero sau prețuri mai vechi de 15 minute ca utilizabile.
- Nu dezvălui Watchlist-ul altui utilizator și nu păstra date private în cache-ul comun.
- Nu solicita furnizorul la fiecare citire a utilizatorului.

## 3. Calitate și volum de lucru

| ID | Măsură și țintă | Condiție |
|---|---|---|
| QR-1 | P95 al timpului de răspuns ≤ 2 s | Sarcină nominală, dependențe sănătoase; măsurare end-to-end |
| QR-2 | Disponibilitate ≥ 99,9% | În timpul tranzacționării, măsurată lunar |
| QR-3 | Disponibilitate ≥ 99,5% | În afara tranzacționării, măsurată lunar |
| QR-4 | Vechimea prețului utilizabil ≤ 15 min | Calculată din provider_time la răspuns; inclusiv cache |
| QR-5 | Zero acces neautorizat la Watchlist | Orice citire sau modificare privată |

Ipotezele de capacitate din Lab 2: 300/3.000/30.000 utilizatori concurenți, 79,2/792/7.920 RPS în regim stabil și aproximativ 103/1.030/10.296 RPS la deschidere. Lab 4 dimensionează separat Stock Price pentru 3.000 utilizatori: 600 RPS × 1,20 = 720 RPS. La 250 RPS/instanță sunt necesare patru instanțe pentru a păstra 750 RPS după pierderea uneia. Două replici de 400 RPS oferă 800 RPS brut, dar numai 400 RPS după pierderea uneia; bugetul de admitere este 360 RPS/replică. Acestea sunt ipoteze, nu benchmark-uri. Traficul mixt și scenariul de 30.000 utilizatori necesită dimensionare suplimentară.

Istoricul brut estimat: 6.100 acțiuni × 390 observații/zi × 252 zile = 599.508.000 înregistrări/an, aproximativ 28,78 GB la 48 bytes/înregistrare, fără indexuri, replici și backup. Sincronizarea la 5 minute este o alegere de proiectare, condiționată de cota furnizorului; nu garantează singură QR-4.

## 4. Arhitectură

### 4.1 System View

```mermaid
flowchart LR
    U[Utilizator autentificat] -->|Consultare și Watchlist| S[Personal Investment Dashboard]
    S -->|Validare identitate| I[Serviciu extern de identitate]
    S -->|Sincronizare în fundal| P[Furnizor date de piață]
    P -->|Cotații și istoric| S
```

### 4.2 Container View

```mermaid
flowchart TB
    U[Browser utilizator] --> LB
    I[Identitate externă]
    P[Furnizor date de piață]
    subgraph S[Personal Investment Dashboard]
        LB[Load Balancer L7] --> A[Dashboard Application x4 cu L1 local]
        A --> R[(Redis L2)]
        A --> RR[(Market Data Read Replicas x2)]
        A --> W[(Private Database)]
        C[Market Data Collector] --> L[(Market Data Write Leader)]
        L -->|Replicare asincronă| RR
    end
    A --> I
    C --> P
```

| Container | Responsabilitate |
|---|---|
| Load Balancer | Round robin între instanțe pregătite; elimină instanțele nesănătoase |
| Dashboard Application | UI și API v1, autentificare, validare, autorizare, citiri și modificări private |
| Collector | Sincronizare periodică, validare, progres durabil, retry/backoff |
| Market Data Store | Stock, PricePoint, SyncRun; lider pentru scrieri și replici eligibile pentru citiri |
| Private Database | Watchlist și WatchlistItem; citiri consistente după scriere |
| L1 / Redis | Copii temporare comune, nu surse de adevăr |

Identitatea externă determină owner_id. PricePoint identificat prin (stock_id, provider_time) stabilește prețul acceptat; SyncRun păstrează starea execuției, iar progresul confirmat se păstrează durabil împreună cu datele aferente. WatchlistItem identificat prin (owner_id, stock_id) stabilește apartenența. Istoricul zilnic și freshness sunt derivate. Replicile pot întârzia; se exclud cele neeligibile. API-ul păstrează cele nouă operații din Lab 5, inclusiv GET /v1/stocks/{stockId}/price și POST /v1/watchlist/items.

## 5. Flux principal și defectări

```mermaid
sequenceDiagram
    actor U as Utilizator
    participant S as Dashboard System
    participant I as Identitate externă
    U->>S: Deschide Trending cu token
    S->>I: Verifică identitatea (dacă necesar)
    I-->>S: Identitate validă
    S-->>U: 200 listă paginată
    U->>S: Deschide detalii, preț și istoric
    alt Date acceptate disponibile
        S-->>U: 200 detalii, timestamp și istoric
        U->>S: Adaugă acțiunea în Watchlist
        S-->>U: 201 după commit
        U->>S: Citește Watchlist
        S-->>U: 200 lista actualizată
    else Date de piață indisponibile
        S-->>U: 503 pentru datele afectate
        Note over U,S: UI arată indisponibil, nu zero
    end
```

Punctul de succes al adăugării este commit-ul durabil al elementului privat, nu afișarea butonului. Dacă răspunsul se pierde, clientul recitește Watchlist; un POST repetat poate returna 409 conform Lab 5. Dacă furnizorul cade, citirile continuă din date acceptate cât timp respectă politica de actualitate; ulterior prețul este indisponibil. Un eșec de autentificare nu permite acces privat. Redis indisponibil declanșează fallback limitat, nu apeluri la furnizor.

## 6. Soluții și decizie

| Criteriu | A — aplicație unificată cu job de colectare coordonat | B — Dashboard și Collector separate |
|---|---|---|
| Rezultat | Aceleași API-uri și stocări; job ales prin lease durabil | Aceleași API-uri și stocări; Collector independent |
| QR-1 | Scalare orizontală, cache, bugete separate în proces | Scalare independentă, cache și bugete de citire |
| QR-2/3 | Redundanță API; jobul poate concura cu cererile | Repornirea Collector nu oprește API; dependențele comune rămân riscuri |
| QR-4 | Job periodic și validare, progres durabil | Aceleași reguli, resurse dedicate sincronizării |
| QR-5 | Autorizare server și stocare privată separată | Aceleași reguli; Collector fără acces la Watchlist |
| Cost | Mai puține deployări; izolare dificilă a sarcinii | Mai multe deployări și monitorizare |

### ADR-001 — Separarea Collector

- **Stare:** propus.
- **Context:** cererile interactive și sincronizarea au profiluri de încărcare diferite.
- **Decizie:** B, deoarece sincronizarea și retry-urile nu trebuie să consume direct capacitatea proceselor API.
- **Alternativă:** A, viabilă cu lease și limite stricte.
- **Consecințe:** izolare și scalare independentă; cost negativ: operarea unui serviciu suplimentar și coordonarea recuperării. Ambele opțiuni necesită validarea țintelor prin teste.

## 7. Riscuri și întrebări deschise

| Risc | Efect | Responsabil | Acțiune următoare |
|---|---|---|---|
| Cota furnizorului insuficientă | Prețuri expirate | Inginer Collector | Măsoară întârzierea și validează loturile |
| Redis indisponibil / cache rece | Suprasarcină replici | Inginer backend | Testează admiterea și preîncărcarea limitată |
| Replicare întârziată sau failover | Date vechi sau pierdere de scrieri recente | DBA | Testează lag, fencing și recuperare |
| Acces privat greșit | Expunere Watchlist | Inginer securitate | Teste negative între două identități |

| Întrebare | Responsabil | Acțiune | Termen |
|---|---|---|---|
| Este acceptată amânarea DASH-3 și a grupurilor DASH-4? | Responsabil produs | Confirmă domeniul revizuit | Înainte de acceptarea proiectării |
| Capacitatea reală la trafic mixt? | Backend + QA | Test la vârf și defectare | Înainte de acceptarea proiectării |
| Ce cote și acoperire oferă furnizorul? | Produs + Collector | Confirmă contractul și calendarul | Înainte de integrare |
| Ce RPO/RTO sunt acceptabile pentru stocări? | DBA + produs | Definește backup, promovare și recuperare | Înainte de lansare |
| Cum se interpretează disponibilitatea în perioade fără cotații noi? | Produs | Definește SLI și calendarul pieței | Înainte de acceptarea SLO |

## 8. Pregătirea implementării

1. Confirmă contractul API și identitatea externă.
2. Implementează stocările, Collector și validarea; verifică restartul și datele invalide.
3. Adaugă API, replici, cache și admitere; vezi documentul funcțional asociat.
4. Verifică Watchlist, sarcina mixtă, defectările și recuperarea înainte de lansare.

Surse: Laboratoarele 1–5 și README Lab 10; Lecția 10, secțiunile 2–6. Trasabilitatea Lab 1 este prezentată în secțiunea 1.1. Documentul descrie o propunere, nu un sistem implementat.
