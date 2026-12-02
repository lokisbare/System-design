# Laboratorul 3: Desenează limita Dashboard-ului

## Scop

Proiectarea arhitecturii sistemului Dashboard folosind modelul C4 și verificarea acesteia prin trei diagrame de secvență. Sistemul permite utilizatorilor autentificați să răsfoiască și să filtreze Stocks, să consulte prețurile și istoricul acestora și să administreze un Watchlist privat.

## Ipoteze de proiectare

- Ca decizie de proiectare, sincronizarea este programată la fiecare 5 minute, dacă limita furnizorului permite, iar vârsta maximă acceptată a unui preț este de 15 de minute, calculată de la momentul observației furnizorului.
- Se utilizează sincronizare în fundal, fără cereri către furnizor la fiecare citire. Datele sunt întârziate, nu în timp real.
- Dashboard Application este o aplicație web cu interfață generată pe server. Market Data Collector este o aplicație separată, cu o singură instanță activă. Database este o singură stocare persistentă, cu separare logică între datele de piață și datele private.

## Cerințe preluate din Laboratorul 2

| Cerință | Țintă |
| --- | --- |
| Latență | P95 ≤ 2 secunde |
| Disponibilitate în timpul tranzacționării | 99,9% |
| Disponibilitate în restul zilei | 99,5% |
| Actualitatea prețurilor | Maximum 15 minute |
| Securitate | Acces exclusiv la propriul Watchlist |
| Corectitudine | Date validate; valori lipsă diferite de zero |

| Utilizatori concurenți | RPS stabil | RPS la deschiderea pieței | RPS cu marjă suplimentară de 10% |
| ---: | ---: | ---: | ---: |
| 300 | 79,2 | 103 | 114 |
| 3.000 | 792 | 1.030 | 1.133 |
| 30.000 | 7.920 | 10.296 | 11.326 |

Laboratorul 2 menționează marja de 10%, dar nu o include în rezultatele sale finale. Ultima coloană aplică această marjă și rotunjește în sus, folosind valorile nerotunjite înainte de calcul.

Pentru 6.100 Stocks, 390 intervale pe zi și 252 zile de tranzacționare pe an, istoricul la interval de un minut conține 599.508.000 înregistrări anual, adică 28,78 GB brut la 48 bytes pe înregistrare, fără indexuri, replicare și backup.

Pentru atingerea țintelor se propun indexuri pe simbol și timestamp, partiționarea istoricului după timp, cache intern pentru prețurile acceptate (cu verificarea timestampului la fiecare citire), scalarea instanțelor Dashboard Application și replicarea stocării cu failover. Citirile Watchlist după o scriere confirmată folosesc starea consistentă, nu un cache vechi. Aceste măsuri sunt propuneri, nu rezultate ale unor teste de încărcare. Capacitatea furnizorului de a acoperi toate simbolurile și istoricul trebuie verificată separat. Dacă întârzierea furnizorului plus intervalul de sincronizare depășește 15 minute, prețul nu este prezentat ca actual; intervalul de sincronizare trebuie ajustat în limitele cotei. Ținta P95 și disponibilitatea necesită teste și monitorizare.

## 1. Diagrama System Context

```mermaid
flowchart LR
    user["Utilizator autentificat"]
    dashboard["Dashboard System"]
    provider["Market Data Provider"]
    user -->|"Răsfoiește Stocks, consultă prețuri și istoric, gestionează Watchlist"| dashboard
    dashboard -->|"Solicită date de piață întârziate"| provider
    provider -->|"Returnează date de piață sau erori"| dashboard
```

Dashboard System reprezintă limita sistemului analizat. Utilizatorul și Market Data Provider sunt în exteriorul acesteia. Părțile interne nu sunt prezentate la acest nivel.

## 2. Diagrama Container

```mermaid
flowchart LR
    user["Utilizator autentificat"]
    provider["Market Data Provider"]
    subgraph dashboard["Dashboard System"]
        app["Dashboard Application"]
        collector["Market Data Collector"]
        db[("Database")]
        app -->|"Citește date de piață și citește sau modifică date private"| db
        collector -->|"Citește progresul și salvează datele validate"| db
    end
    user -->|"Trimite cereri prin interfața web"| app
    app -->|"Afișează rezultate sau erori"| user
    collector -->|"Solicită date cu credențiale păstrate pe server"| provider
    provider -->|"Returnează date sau erori"| collector
```

| Container | Responsabilitate |
| --- | --- |
| Dashboard Application | Oferă interfața web, verifică identitatea, permite filtrarea Stocks, citirea prețurilor și istoricului și administrarea Watchlist. |
| Market Data Collector | Execută sincronizări programate, respectă limitele furnizorului, validează datele și le salvează. |
| Database | Păstrează conturi, sesiuni, Stocks, prețuri, istoric, Watchlists și progresul sincronizării. |

Separarea colectorului permite citirea datelor deja acceptate chiar dacă furnizorul este indisponibil. Nu sunt necesare un API Gateway sau microservicii suplimentare pentru această proiectare de bază. Capacitatea trebuie verificată prin teste la 7.920 RPS stabil și 10.296 RPS la deschiderea pieței (11.326 RPS cu marjă).

## 3. Diagrama Component

```mermaid
flowchart LR
    user["Utilizator autentificat"]
    db[("Database")]
    subgraph app["Dashboard Application"]
        web["Web Interface"]
        identity["UserService"]
        stock["StockService"]
        watch["WatchlistService"]
        web -->|"Verifică identitatea pentru fiecare cerere"| identity
        web -->|"Transmite cereri Stocks cu identitate verificată"| stock
        web -->|"Transmite cereri Watchlist cu identitate verificată"| watch
    end
    user -->|"Trimite cereri web"| web
    web -->|"Afișează rezultatul"| user
    identity -->|"Verifică sesiuni și conturi"| db
    stock -->|"Citește Stocks, prețuri și istoric acceptat"| db
    watch -->|"Verifică proprietarul și citește sau modifică Watchlist"| db
```

| Componentă | Responsabilitate |
| --- | --- |
| Web Interface | Primește cereri, coordonează verificarea identității și afișează rezultatele. |
| UserService | Verifică sesiunea și identifică utilizatorul. |
| StockService | Validează simbolurile și filtrele, citește prețurile și istoricul, verifică prospețimea datelor. |
| WatchlistService | Validează modificările și verifică permisiunile înainte de accesarea sau modificarea listei private. |

Toate componentele aparțin Dashboard Application și nu sunt aplicații lansate separat. Market Data Collector nu apare în această diagramă deoarece nu comunică direct cu aceste componente; schimbul de date are loc prin Database.

## 4. Diagrame de secvență

### A. Sincronizează datele de piață

```mermaid
sequenceDiagram
    participant C as Market Data Collector
    participant P as Market Data Provider
    participant D as Database
    Note over C: Declanșare periodică, la 5 minute
    C->>C: Verifică sincronizarea activă, cota și timpul de reîncercare
    alt Sincronizarea este permisă
        C->>D: Citește progresul salvat
        alt Stocarea este disponibilă
            D-->>C: Poziția salvată sau inițială
            C->>P: Solicită lotul cu credențiale de server
            alt Furnizorul răspunde cu date
                P-->>C: Date, timestamp și poziția următoare
                C->>C: Validează simboluri, câmpuri, valori, unități și timestamp
                alt Lot valid
                    C->>D: Salvează atomic datele și progresul
                    alt Commit confirmat
                        D-->>C: Date și progres salvate
                        Note over C,D: Datele acceptate sunt disponibile pentru citiri
                    else Commit neconfirmat sau stocare indisponibilă
                        D-->>C: Eroare sau rezultat necunoscut
                        Note over C: Oprește rularea și verifică progresul la reluare
                    end
                else Lot invalid
                    Note over C: Respinge lotul și înregistrează eroarea
                end
            else Limitare cereri
                P-->>C: 429 și Retry-After dacă există
                Note over C: Amână următoarea încercare
            else Timeout sau furnizor indisponibil
                Note over C,P: Nu există răspuns utilizabil
                Note over C: Înregistrează eroarea și aplică backoff
            end
        else Stocare indisponibilă
            D-->>C: Eroare la citirea progresului
            Note over C: Oprește sincronizarea
        end
        C->>C: Eliberează cheia sincronizării active
    else Sincronizarea nu este permisă
        Note over C: Nu pornește o cerere suplimentară
    end
```

**Ipoteze inițiale:** colectorul rulează pe server, credențialele nu sunt expuse utilizatorului, iar declanșatorul periodic respectă cota și timpul de reîncercare. Diagrama prezintă un lot; pentru mai multe loturi, procesul se repetă până la finalizarea scanării.

Un lot invalid este respins integral. Prețurile negative, câmpurile obligatorii lipsă și timestampurile invalide sunt respinse. Un preț mai vechi nu suprascrie unul mai nou; istoricul folosește o cheie unică bazată pe Stock, interval și timestamp. Conflictele la același timestamp necesită o regulă de corecție a furnizorului. Datele acceptate anterior rămân disponibile dacă sincronizarea eșuează, în limita de prospețime. Un commit incert se verifică prin progresul persistent înainte de reluare. Reîncercările sunt limitate și respectă Retry-After, dacă este prezent.

### B. Citește prețul unui Stock

```mermaid
sequenceDiagram
    actor U as Utilizator autentificat
    participant W as Web Interface
    participant I as UserService
    participant S as StockService
    participant D as Database
    U->>W: Solicită prețul unui Stock
    W->>I: Verifică sesiunea
    I->>D: Citește sesiunea și contul
    D-->>I: Identitate validă, invalidă sau eroare
    I-->>W: Rezultatul autentificării
    alt Identitate invalidă
        W-->>U: 401 Autentificare necesară
    else Verificarea identității indisponibilă
        W-->>U: 503 Serviciu indisponibil
    else Identitate validă
        W->>S: Solicită prețul pentru simbolul transmis
        S->>S: Validează simbolul
        alt Simbol invalid
            S-->>W: 400 Date de intrare invalide
        else Simbol valid
            S->>D: Citește prețul acceptat și timestampul furnizorului
            alt Stocare indisponibilă
                D-->>S: Eroare de citire
                S-->>W: 503 Date indisponibile
            else Stock inexistent
                D-->>S: Stock negăsit
                S-->>W: 404 Stock inexistent
            else Preț lipsă
                D-->>S: Stock fără preț acceptat
                S-->>W: Preț indisponibil
            else Preț disponibil
                D-->>S: Preț și timestamp
                S->>S: Calculează vârsta observației
                alt Vârsta depășește 15 de minute
                    S-->>W: Date expirate, preț indisponibil
                else Vârsta este acceptabilă
                    S-->>W: Preț, timestamp și marcaj de date întârziate
                end
            end
        end
        W-->>U: Afișează rezultatul sau eroarea
    end
```

**Ipoteze inițiale:** utilizatorul trimite o sesiune și un simbol Stock. Limita de prospețime stabilită în Laboratorul 2 este de 15 de minute, măsurată de la timestampul furnizorului, nu de la ultima sincronizare.

Citirea nu necesită o cerere nouă către Market Data Provider. Un preț lipsă nu este interpretat ca zero. Datele expirate nu sunt afișate drept preț actual. Istoricul se citește din aceeași stocare, cu validarea intervalului solicitat.

### C. Modifică un Watchlist privat

```mermaid
sequenceDiagram
    actor U as Utilizator autentificat
    participant W as Web Interface
    participant I as UserService
    participant L as WatchlistService
    participant D as Database
    U->>W: Adaugă sau elimină un Stock din Watchlist
    W->>I: Verifică sesiunea
    I->>D: Citește sesiunea și contul
    D-->>I: Identitate validă, invalidă sau eroare
    I-->>W: Rezultatul autentificării
    alt Identitate invalidă
        W-->>U: 401 Autentificare necesară
    else Verificarea identității indisponibilă
        W-->>U: 503 Serviciu indisponibil
    else Identitate validă
        W->>L: Transmite identitatea verificată și modificarea
        L->>L: Validează identificatorul, simbolul și acțiunea
        alt Date invalide
            L-->>W: 400 Cerere invalidă
        else Date valide
            L->>D: Verifică proprietarul listei și existența Stock
            alt Stocare indisponibilă
                D-->>L: Eroare de citire
                L-->>W: 503 Modificare indisponibilă
            else Utilizator fără permisiune
                D-->>L: Lista nu aparține utilizatorului
                L-->>W: 403 Acces interzis
            else Stock sau listă inexistentă
                D-->>L: Resursă negăsită
                L-->>W: 404 Resursă inexistentă
            else Modificare permisă
                D-->>L: Proprietar confirmat și Stock existent
                L->>D: Modifică atomic lista cu verificarea proprietarului
                alt Commit confirmat
                    D-->>L: Modificare salvată
                    Note over L,D: Punctul în care succesul poate fi raportat
                    L-->>W: 200 Modificare reușită
                else Permisiunea nu mai este valabilă
                    D-->>L: Modificare respinsă
                    L-->>W: 403 Acces interzis
                else Eroare de scriere sau commit incert
                    D-->>L: Modificare neconfirmată
                    L-->>W: 503 Succesul nu poate fi confirmat
                end
            end
        end
        W-->>U: Afișează rezultatul modificării
    end
```

**Ipoteze inițiale:** fiecare Watchlist are un proprietar identificat prin contul autentificat. Identitatea nu este preluată dintr-un identificator de utilizator furnizat de client. Adăugarea și eliminarea sunt operații idempotente: același Stock nu poate fi adăugat de două ori, iar eliminarea repetată nu schimbă suplimentar lista.

Succesul este raportat numai după confirmarea commitului. Următoarea citire autorizată a aceluiași utilizator trebuie să reflecte modificarea confirmată, în absența unei modificări ulterioare. Citirea folosește datele persistente confirmate. În cazul unui commit incert, aplicația nu pretinde că modificarea a eșuat definitiv; starea trebuie verificată printr-o citire ulterioară.


