# Laboratorul 4: Scalează traseul de citire al Dashboard-ului

## Scop

Scalarea orizontală a Personal Investment Dashboard, distribuirea cererilor, replicarea Market Data Store și proiectarea cache-ului L1 și Redis L2 pentru citirile publice Stock Price și History.

## 1. Scalează serviciul și rutează cererile

### 1.1. Calculul capacității

Se păstrează cerințele din Laboratorul 2: P95 ≤ 2 secunde, disponibilitate 99,9% în timpul tranzacționării și 99,5% în rest, prețuri cu vechime maximă de 15 minute, date validate și Watchlist privat. Limita sistemului din Laboratorul 3 rămâne neschimbată; se adaugă distribuirea traficului, replicarea și cache-ul comun. Database este separată fizic în Market Data Store și Private Database. Market Data Collector continuă sincronizarea în fundal la 5 minute, în limitele furnizorului.

Pentru 3.000 de utilizatori, 20% solicită prețul o dată pe secundă:

- 3.000 × 0,2 = 600 RPS.
- 600 × 1,20 = 720 RPS (marja specifică Laboratorului 4).
- ceil(720 / 250) = 3 instanțe pentru trafic fără defectări.
- N = ceil(720 / 250) + 1 = 4 instanțe pregătite.

| Situație | Instanțe active | Capacitate | Rezultat |
|---|---:|---:|---|
| Funcționare normală | 4 | 1.000 RPS | Suficient |
| O instanță oprită | 3 | 750 RPS | Suficient |
| Două instanțe oprite | 2 | 500 RPS | Insuficient |

Calculul nu presupune nicio rată de hit în cache. Se referă exclusiv la Stock Price; celelalte operații din Laboratorul 2 necesită teste de capacitate mixtă. La 3.000 de utilizatori, încărcarea stabilă totală este 792 RPS, nu 600 RPS.

### 1.2. Distribuirea traficului

Aleg L7 (HTTP/HTTPS) cu round robin. Load Balancer distribuie fiecare cerere HTTP pe rând către instanțele pregătite, deoarece cererile Stock Price au costuri similare. L7 permite rutarea după cale și aplicarea limitelor de trafic. Limita principală: un număr egal de cereri nu garantează un consum egal de CPU, mai ales când se amestecă History și Stock Price. L7 necesită de regulă terminarea TLS; conexiunile interne pot fi criptate din nou.

Readiness exclude instanțele nepregătite; liveness permite repornirea proceselor blocate. O cerere în curs poate eșua la oprirea neașteptată a unei instanțe. Citirile pot fi reîncercate în limita termenului, dar scrierile cu rezultat necunoscut nu se repetă orbește. Load Balancer trebuie implementat redundant pentru a evita un punct unic de defectare.

Setările de resurse din Lecția 5: CPU request 500m, limit 1 CPU, memorie request 512Mi, limit 1Gi. Se poate utiliza HPA cu minReplicas 4, maxReplicas 10 (alegere inițială), țintă CPU 60% din request, adică 300m. Scalarea nu este instantanee; numai instanțele pregătite contribuie la capacitate. Limita maximă trebuie revizuită pentru scenariile mai mari din Laboratorul 2.

### 1.3. Starea sistemului

| Date | Loc de păstrare | După pierderea instanței |
|---|---|---|
| Conturi, sesiuni, permisiuni | Private Database durabilă | Altă instanță verifică identitatea |
| Watchlist și modificări confirmate | Private Database durabilă | Altă instanță citește ultima stare confirmată |
| Prețuri, istoric, timestamp furnizor, progres sincronizare | Market Data Store | Datele rămân disponibile conform stării stocării |
| Cache public L2 | Redis comun | Poate fi reconstruit din sursa durabilă |
| Cache L1, variabile și rezultate intermediare | Memoria instanței | Pot fi pierdute fără pierdere de date confirmate |

Dashboard Application este stateless între cereri. Identitatea și autorizarea sunt verificate la fiecare cerere protejată. Watchlist nu intră în cache-ul public; citirile după scriere folosesc stocarea consistentă.

## 2. Scalează Market Data Store

O replică suportă 400 RPS. Numărul minim de replici de citire este ceil(720 / 400) = 2. Capacitatea lor totală este 800 RPS, fără a include liderul. Sunt necesare trei noduri: un lider și două replici. Dacă se pierde o replică, rămân doar 400 RPS; pentru a păstra 720 RPS și după pierderea unei replici ar fi necesare trei replici de citire, cerință suplimentară față de minimul ales.

### Container View actualizat

```mermaid
flowchart LR
    user["Utilizator autentificat / Browser"]
    provider["Market Data Provider"]
    subgraph dashboard["Dashboard System"]
        lb["Load Balancer L7"]
        a1["Dashboard Application 1 - L1"]
        a2["Dashboard Application 2 - L1"]
        a3["Dashboard Application 3 - L1"]
        a4["Dashboard Application 4 - L1"]
        redis[("Redis L2")]
        private[("Private Database")]
        collector["Market Data Collector"]
        subgraph market["Market Data Store"]
            leader[("Write Leader")]
            r1[("Read Replica 1")]
            r2[("Read Replica 2")]
            leader -->|Replică jurnalul| r1
            leader -->|Replică jurnalul| r2
        end
        lb -->|Round robin| a1 & a2 & a3 & a4
        a1 & a2 & a3 & a4 -->|GET și SET public| redis
        a1 & a2 & a3 & a4 -->|Conturi și Watchlist| private
        a1 & a2 & a3 & a4 -->|Citiri publice eligibile| r1 & r2
        a1 & a2 & a3 & a4 -->|Citiri strict actuale| leader
        collector -->|Scrie date validate și progres| leader
    end
    user -->|HTTPS| lb
    collector -->|Solicită date cu credențiale server| provider
    provider -->|Date sau erori| collector
```

Replicarea este asincronă, pe baza jurnalului de tranzacții (de exemplu PostgreSQL WAL). Liderul confirmă commit-ul local; replicile aplică jurnalul în ordine. O replică întârziată poate returna o versiune mai veche; se verifică timestampul furnizorului și eligibilitatea replicii. Se exclud replicile nefuncționale sau cu lag excesiv (prag inițial 30 secunde). Liderul este rezervat scrierilor și citirilor strict actuale, nu fallback-ului public obișnuit. Dacă liderul cade, promovarea controlată a unei replici necesită prevenirea existenței a doi lideri și verificarea progresului; replicarea asincronă poate pierde ultimele scrieri confirmate. Backup-urile rămân necesare. Private Database necesită propria strategie de disponibilitate și recuperare; nu este dimensionată de calculul pentru prețuri.

## 3. Pune în cache două citiri publice

Se folosește cache-aside cu TTL simplu, fără stale-while-revalidate. Citirile publice sunt accesibile utilizatorilor autentificați, dar rezultatul este identic pentru toți. Nu se stochează identificatori de utilizator, sesiuni sau Watchlist în cache-ul comun.

### 3.1. Stock Price

| Decizie | Contract |
|---|---|
| Munca eliminată | Citirea repetată a aceluiași preț acceptat și serializarea rezultatului |
| Cheie | `price:v1:NASDAQ:AAPL:USD` (piață, simbol, monedă; preț neajustat fix) |
| Valoare | Simbol, piață, monedă, preț, provider_time, cached_at |
| Sursă | Ultimul preț valid din Market Data Store, citit dintr-o replică eligibilă |
| TTL L1 | Maximum 5 secunde |
| TTL Redis | Maximum 30 secunde |
| Actualitate | Copie utilizabilă maximum 30 secunde de la cached_at și preț maximum 15 minute de la provider_time |
| Date învechite | Nu se servesc după depășirea oricărei limite; prețul acceptat este etichetat ca întârziat, cu timestamp |
| Defectare | L1 miss → Redis; Redis miss/eroare → sursă în limita capacității; fără rezultat valid → indisponibil, niciodată zero |

TTL efectiv se reduce la timpul rămas până la expirarea politicii de actualitate. La copierea Redis → L1 se păstrează cached_at și provider_time; un GET nu prelungește valabilitatea.

### 3.2. History

| Decizie | Contract |
|---|---|
| Munca eliminată | Interogarea, ordonarea și serializarea repetată a punctelor istorice |
| Cheie | `history:v1:NASDAQ:AAPL:USD:1m:2026-11-30T14:30Z:2026-11-30T14:32Z:raw` |
| Valoare | Piață, simbol, monedă, interval, început și sfârșit exclusiv, tip ajustare, puncte cu provider_time, source_as_of, cached_at |
| Sursă | Înregistrări istorice validate și metadate de acoperire din Market Data Store |
| TTL L1 | Maximum 15 secunde |
| TTL Redis | Maximum 60 secunde |
| Actualitate | Copie maximum 60 secunde; pentru ferestre recente se verifică actualitatea acoperirii sursei (maximum 15 minute în timpul tranzacționării) |
| Date învechite | Copiile expirate nu se servesc; punctele istorice vechi sunt normale, nu prețuri curente |
| Defectare | L1 miss → Redis; Redis miss/eroare → sursă; dacă sursa nu poate furniza acoperirea cerută, se afișează indisponibilitate explicită |

Se folosesc ferestre UTC normalizate și limitate la 390 puncte per cerere. `source_as_of` indică momentul până la care sursa a verificat acoperirea, nu momentul copierii. Pentru ferestre închise se verifică acoperirea completă, inclusiv calendarul de tranzacționare; lipsurile nu sunt completate cu zero. Corecțiile istorice devin vizibile după expirarea cache-ului. Pentru ferestre recente se limitează TTL și la timpul rămas din politica de actualitate. Niciun cache nu poate demonstra că furnizorul a transmis toate datele.

### 3.3. Diagrama de secvență – Stock Price

```mermaid
sequenceDiagram
    actor U as Utilizator
    participant LB as Load Balancer
    participant A as Dashboard Application
    participant L as L1 local
    participant R as Redis L2
    participant D as Read Replica eligibilă
    U->>LB: Solicită Stock Price
    LB->>A: Rutează către instanță pregătită
    A->>A: Verifică identitatea și intrările
    alt Cerere nevalidă sau neautorizată
        A-->>LB: 400 sau 401
    else Cerere validă
        A->>L: Caută cheia normalizată
        alt L1 hit utilizabil conform contractului
            L-->>A: Valoare și timestampuri
            A-->>LB: 200 rezultat valid
        else L1 miss sau expirat
            L-->>A: Nicio valoare utilizabilă
            A->>R: GET cheie
            alt Redis hit utilizabil
                R-->>A: JSON și timestampuri
                A->>L: Copiază cu TTL max 5s și limitele originale
                A-->>LB: 200 rezultat valid
            else Redis miss, expirat sau indisponibil
                R-->>A: Miss sau eroare
                A->>A: Verifică bugetul global de fallback
                alt Buget disponibil
                    A->>D: Citește datele acceptate
                    alt Sursa returnează rezultat valid și suficient de actual
                        D-->>A: Date și timestampuri sursă
                        A->>R: SET cheie JSON EX max 30s
                        R-->>A: OK sau eroare cache
                        A->>L: Completează L1 max 5s
                        A-->>LB: 200 rezultat valid
                    else Sursă indisponibilă sau date prea vechi
                        D-->>A: Eroare sau rezultat inutilizabil
                        A-->>LB: 503 Date indisponibile
                    else Date inexistente confirmate
                        D-->>A: Nicio înregistrare
                        A-->>LB: 404 Date lipsă
                    end
                else Buget epuizat
                    A-->>LB: 503 Încearcă mai târziu
                end
            end
        end
    end
    LB-->>U: Afișează rezultatul sau eroarea
```

Ipoteză: cheia este `price:v1:NASDAQ:AAPL:USD`. Verificarea valabilității se aplică la fiecare nivel și înainte de răspuns. Eroarea SET nu anulează un rezultat durabil valid. Nicio citire nu declanșează o cerere nouă către Market Data Provider.

### 3.4. Diagrama de secvență – History

```mermaid
sequenceDiagram
    actor U as Utilizator
    participant LB as Load Balancer
    participant A as Dashboard Application
    participant L as L1 local
    participant R as Redis L2
    participant D as Read Replica eligibilă
    U->>LB: Solicită History
    LB->>A: Rutează către instanță pregătită
    A->>A: Verifică identitatea și intrările
    alt Cerere nevalidă sau neautorizată
        A-->>LB: 400 sau 401
    else Cerere validă
        A->>L: Caută cheia normalizată
        alt L1 hit utilizabil conform contractului
            L-->>A: Valoare și timestampuri
            A-->>LB: 200 rezultat valid
        else L1 miss sau expirat
            L-->>A: Nicio valoare utilizabilă
            A->>R: GET cheie
            alt Redis hit utilizabil
                R-->>A: JSON și timestampuri
                A->>L: Copiază cu TTL max 15s și limitele originale
                A-->>LB: 200 rezultat valid
            else Redis miss, expirat sau indisponibil
                R-->>A: Miss sau eroare
                A->>A: Verifică bugetul global de fallback
                alt Buget disponibil
                    A->>D: Citește datele acceptate
                    alt Sursa returnează rezultat valid și suficient de actual
                        D-->>A: Date și timestampuri sursă
                        A->>R: SET cheie JSON EX max 60s
                        R-->>A: OK sau eroare cache
                        A->>L: Completează L1 max 15s
                        A-->>LB: 200 rezultat valid
                    else Sursă indisponibilă sau date prea vechi
                        D-->>A: Eroare sau rezultat inutilizabil
                        A-->>LB: 503 Date indisponibile
                    else Date inexistente confirmate
                        D-->>A: Nicio înregistrare
                        A-->>LB: 404 Date lipsă
                    end
                else Buget epuizat
                    A-->>LB: 503 Încearcă mai târziu
                end
            end
        end
    end
    LB-->>U: Afișează rezultatul sau eroarea
```

Ipoteză: cheia este `history:v1:NASDAQ:AAPL:USD:1m:2026-11-30T14:30Z:2026-11-30T14:32Z:raw`. Verificarea valabilității se aplică la fiecare nivel și înainte de răspuns. Eroarea SET nu anulează un rezultat durabil valid. Nicio citire nu declanșează o cerere nouă către Market Data Provider.

### 3.5. Încărcarea în avans și accesul de rezervă

Înainte de deschiderea pieței și după recuperarea Redis se preîncarcă maximum 100 chei Stock Price pentru simbolurile cu cele mai multe citiri agregate și maximum 20 chei History pentru ferestrele închise populare. Nu se folosesc date private pentru chei. Preîncărcarea începe aproape de vârf, se repetă numai pentru intrările expirate și se oprește dacă sursa este saturată. TTL-urile normale rămân valabile.

- Buget global pentru Stock Price: maximum 360 RPS pe fiecare replică eligibilă (720 RPS cu două replici). Preîncărcarea consumă din același buget, maximum 10 RPS total și numai când există capacitate liberă; se suspendă în timpul vârfului.
- History: buget provizoriu separat de maximum 5 interogări/s și 2 simultane, numai dacă testele de trafic mixt confirmă capacitate disponibilă; altfel se limitează sau se suspendă. Nu se echivalează o interogare History cu o citire de preț.
- Limitele se aplică global, prin controlul admisiei la traseul către replici, independent de Redis; se limitează și concurența, cu prag inițial 50 citiri Stock Price simultane per replică, de validat prin teste. Cererile simultane pentru aceeași cheie sunt reunite unde este posibil. Timeout-urile și cozile sunt limitate astfel încât răspunsul să rămână în bugetul de 2 secunde.
- Dacă o replică se pierde, bugetul Stock Price scade la 360 RPS. Dacă ambele sunt indisponibile, nu se mută traficul public pe lider.
- Dacă preîncărcarea este incompletă, cheile lipsă urmează traseul normal L1 → Redis → sursă. Când bugetul este epuizat, utilizatorul primește HTTP 503 și mesajul „Date temporar indisponibile. Încearcă mai târziu”. Un hit încă valid poate fi servit fără acces la sursă.

## 4. Implementează traseul cache-ului Redis prin comenzi

Transcrierile de mai jos sunt exemple de comenzi și rezultate așteptate, nu rezultate ale unei execuții reale. Redis CLI și Redis Server nu sunt instalate în mediul de redactare. Pentru predare, se rulează local și se înlocuiesc rezultatele cu cele observate. Pe Windows se poate utiliza Redis în WSL și comenzile în terminalul Linux. Se pornește Redis și se verifică:

```text
$ redis-cli PING
PONG
```

Exemplele presupun chei inițial inexistente și un moment didactic de citire 2026-12-01T15:00:00Z. La execuția reală se folosesc timestampurile efective ale sursei și copierii; valorile de mai jos sunt fictive, nu cotații reale.

### 4.1. Stock Price

```json
{"symbol":"AAPL","exchange":"NASDAQ","currency":"USD","price":190.25,"provider_time":"2026-12-01T14:50:00Z","cached_at":"2026-12-01T15:00:00Z"}
```

```text
$ redis-cli GET price:v1:NASDAQ:AAPL:USD
(nil)
$ redis-cli SET price:v1:NASDAQ:AAPL:USD '{"symbol":"AAPL","exchange":"NASDAQ","currency":"USD","price":190.25,"provider_time":"2026-12-01T14:50:00Z","cached_at":"2026-12-01T15:00:00Z"}' EX 30
OK
$ redis-cli --raw GET price:v1:NASDAQ:AAPL:USD
{"symbol":"AAPL","exchange":"NASDAQ","currency":"USD","price":190.25,"provider_time":"2026-12-01T14:50:00Z","cached_at":"2026-12-01T15:00:00Z"}
$ redis-cli TTL price:v1:NASDAQ:AAPL:USD
(integer) 29
```

Între GET miss și SET, aplicația citește sursa durabilă conform diagramei 3.3. Exemplul CLI simulează valoarea obținută de acolo.

### 4.2. History

```json
{"symbol":"AAPL","exchange":"NASDAQ","currency":"USD","interval":"1m","from":"2026-11-30T14:30:00Z","to":"2026-11-30T14:32:00Z","adjustment":"raw","points":[{"provider_time":"2026-11-30T14:30:00Z","price":189.10},{"provider_time":"2026-11-30T14:31:00Z","price":189.35}],"source_as_of":"2026-12-01T14:55:00Z","cached_at":"2026-12-01T15:00:00Z"}
```

```text
$ redis-cli GET history:v1:NASDAQ:AAPL:USD:1m:2026-11-30T14:30Z:2026-11-30T14:32Z:raw
(nil)
$ redis-cli SET history:v1:NASDAQ:AAPL:USD:1m:2026-11-30T14:30Z:2026-11-30T14:32Z:raw '{"symbol":"AAPL","exchange":"NASDAQ","currency":"USD","interval":"1m","from":"2026-11-30T14:30:00Z","to":"2026-11-30T14:32:00Z","adjustment":"raw","points":[{"provider_time":"2026-11-30T14:30:00Z","price":189.10},{"provider_time":"2026-11-30T14:31:00Z","price":189.35}],"source_as_of":"2026-12-01T14:55:00Z","cached_at":"2026-12-01T15:00:00Z"}' EX 60
OK
$ redis-cli --raw GET history:v1:NASDAQ:AAPL:USD:1m:2026-11-30T14:30Z:2026-11-30T14:32Z:raw
{"symbol":"AAPL","exchange":"NASDAQ","currency":"USD","interval":"1m","from":"2026-11-30T14:30:00Z","to":"2026-11-30T14:32:00Z","adjustment":"raw","points":[{"provider_time":"2026-11-30T14:30:00Z","price":189.10},{"provider_time":"2026-11-30T14:31:00Z","price":189.35}],"source_as_of":"2026-12-01T14:55:00Z","cached_at":"2026-12-01T15:00:00Z"}
$ redis-cli TTL history:v1:NASDAQ:AAPL:USD:1m:2026-11-30T14:30Z:2026-11-30T14:32Z:raw
(integer) 59
```

Între GET miss și SET se citește sursa durabilă conform diagramei 3.4. TTL-ul observat poate varia în funcție de timpul dintre comenzi. După expirare GET returnează nil, iar TTL returnează -2.

### 4.3. TTL și persistență

TTL măsoară timpul rămas până la eliminarea cheii, nu vechimea prețului. Un preț observat acum 20 minute rămâne prea vechi chiar dacă a fost copiat în Redis acum o secundă. `cached_at` este momentul copierii; `provider_time` este momentul observației; `source_as_of` descrie acoperirea verificată a istoricului.

Aleg Redis fără persistență pe disc, deoarece toate valorile sunt reconstruibile. Configurație propusă în redis.conf:

```conf
save ""
appendonly no
maxmemory 256mb
maxmemory-policy allkeys-lru
```

Limita de memorie este o alegere inițială, de verificat prin măsurători. După restart, Redis poate fi gol; aplicațiile folosesc L1 valid, apoi sursa durabilă cu limitele stabilite. Preîncărcarea este graduală. Nu se pierd conturi, Watchlist sau prețuri acceptate prin golirea Redis.

## 5. Verificarea proiectării

| Test propus | Rezultat așteptat |
|---|---|
| 720 RPS Stock Price, cache gol, o instanță Dashboard oprită | Trei instanțe pregătite, P95 ≤ 2 secunde |
| Redis indisponibil | Fallback limitat, fără suprasolicitarea replicilor |
| Preț cu provider_time mai vechi de 15 minute | Nu se afișează drept preț utilizabil |
| Replică întârziată sau oprită | Excludere din rutare, buget redus |
| Watchlist modificat și următoarea cerere ajunge la altă instanță | Se citește modificarea confirmată |
| Sursă indisponibilă și cache gol | HTTP 503, fără valori inventate |

Se măsoară P95, RPS, hit rate L1/L2, lag, erori, vechimea prețurilor și disponibilitatea la nivel de operație (încercări valide cu rezultat acceptabil în timpul țintă / toate încercările valide). Țintele de disponibilitate nu sunt demonstrate doar prin numărul de instanțe.

