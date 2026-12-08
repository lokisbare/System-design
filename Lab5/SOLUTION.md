# Laboratorul 5 – Modelează Dashboard-ul și definește-i API-ul

## 1. Modelul logic al datelor

Personal Investment Dashboard permite consultarea pieței, căutarea, filtrarea, consultarea detaliilor și administrarea unui Watchlist privat. Nu include tranzacții, portofolii, profit/pierdere, SSE sau partajare publică.

Se păstrează P95 ≤ 2 secunde, disponibilitatea 99,9% în timpul tranzacționării și 99,5% în rest, actualitatea maximă de 15 minute, sincronizarea în fundal la 5 minute în limitele furnizorului și cache-urile L1/Redis din Laboratorul 4. Identitatea este acum externă conform README; nu se modelează tabelul User. Market Data Store și Private Database rămân separate. Istoricul zilnic este derivat din istoricul brut de un minut din laboratorul anterior; cheia cache trebuie să includă granularitatea zilnică și parametrii paginii.

### Entități și câmpuri

În tabel, „obligatoriu” înseamnă că lipsa câmpului invalidează înregistrarea, nu că se completează cu zero.

| Entitate | Câmp stocat | Sens | Exemplu | Regulă pentru lipsă |
|---|---|---|---|---|
| Stock | stock_id | Identitate unică piață:simbol | NASDAQ:AAPL | Obligatoriu |
| Stock | symbol | Simbol | AAPL | Obligatoriu |
| Stock | exchange | Piață | NASDAQ | Obligatoriu |
| Stock | name | Nume companie | Apple Inc. | Obligatoriu |
| Stock | sector | Sector economic | Technology | null dacă necunoscut |
| Stock | currency | Moneda cotației | USD | Obligatoriu |
| Stock | active | Disponibil pentru consultare activă | true | Obligatoriu |
| PricePoint | stock_id | Acțiunea asociată | NASDAQ:AAPL | Obligatoriu |
| PricePoint | provider_time | Momentul cotației sursă | 2026-11-30T15:00:00Z | Obligatoriu |
| PricePoint | price | Preț zecimal acceptat | 189.35 | Respinge lipsa sau valoarea invalidă |
| PricePoint | received_at | Momentul recepției | 2026-11-30T15:04:00Z | Obligatoriu |
| SyncRun | run_id | Identitatea execuției Collector | run-001 | Obligatoriu |
| SyncRun | started_at | Început | 2026-11-30T15:04:00Z | Obligatoriu |
| SyncRun | finished_at | Sfârșit | 2026-11-30T15:04:30Z | null în curs |
| SyncRun | status | running/succeeded/partial/failed | succeeded | Obligatoriu |
| SyncRun | error_code | Motivul eșecului | rate_limited | null dacă nu există eroare |
| Watchlist | owner_id | Identitate externă, un Watchlist per utilizator | auth:123 | Obligatoriu |
| WatchlistItem | owner_id | Proprietarul listei | auth:123 | Obligatoriu |
| WatchlistItem | stock_id | Acțiunea urmărită | NASDAQ:AAPL | Obligatoriu |
| WatchlistItem | added_at | Momentul adăugării | 2026-11-30T15:05:00Z | Obligatoriu |

Stock identifică instrumentul; PricePoint păstrează istoricul, cu identitate compusă (stock_id, provider_time). SyncRun urmărește execuția sincronizării, nu este expus clientului. Watchlist are identitatea owner_id, iar WatchlistItem are identitatea compusă (owner_id, stock_id), fără duplicate. Lista poate fi goală și este creată la prima adăugare. Referința către Stock este logică între cele două stocări.

```mermaid
erDiagram
    EXTERNAL_IDENTITY ||--o| WATCHLIST : owns
    WATCHLIST ||--o{ WATCHLIST_ITEM : contains
    STOCK ||--o{ WATCHLIST_ITEM : references
    STOCK ||--o{ PRICE_POINT : has
    STOCK {
        string stock_id PK
        string symbol
        string exchange
        string name
        string sector
        string currency
        boolean active
    }
    PRICE_POINT {
        string stock_id PK,FK
        datetime provider_time PK
        decimal price
        datetime received_at
    }
    WATCHLIST {
        string owner_id PK
    }
    WATCHLIST_ITEM {
        string owner_id PK,FK
        string stock_id PK,FK
        datetime added_at
    }
    EXTERNAL_IDENTITY {
        string subject
    }
    SYNC_RUN {
        string run_id PK
        datetime started_at
        datetime finished_at
        string status
        string error_code
    }
```

EXTERNAL_IDENTITY reprezintă o identitate externă, nu un tabel. SyncRun este independent, deoarece urmărește loturi de sincronizare, nu o singură acțiune.

### Valori derivate

| Valoare API | Calcul |
|---|---|
| activeStockCount | Numărul acțiunilor active |
| price | Ultimul PricePoint acceptat, ordonat după provider_time |
| freshness | current dacă vechimea ≤ 5 minute, delayed dacă > 5 și ≤ 15 minute; peste 15 minute nu se returnează preț utilizabil |
| changePercent | (preț curent − închiderea sesiunii precedente) / închiderea precedentă × 100; exclude lipsa sau numitorul zero |
| close | Ultima cotație acceptată din sesiunea de tranzacționare încheiată, numai dacă acoperirea permite calculul; zilele fără date nu primesc zero |
| sourceAsOf | Marcajul sursei care confirmă acoperirea datelor, nu momentul citirii cache-ului |

Trending: acțiuni active cu date valide, ordonate descrescător după changePercent, apoi stockId crescător. Calculele monetare folosesc aritmetică zecimală; JSON reprezintă prețurile ca șiruri. Exemplele sunt didactice, nu cotații reale.

## 2. Inventarul API REST

Toate operațiile necesită Bearer token valid. Citirile pieței au rezultate comune; Watchlist este privat. Serverul extrage owner_id din identitatea verificată, niciodată din corpul cererii.

| Acțiune | Metodă și cale | Intrare | Succes | Acces |
|---|---|---|---|---|
| Overview | GET /v1/market/overview | — | 200 Overview | Autentificat |
| Trending | GET /v1/stocks/trending | limit, cursor | 200 TrendingPage | Autentificat |
| Filter/Search | GET /v1/stocks | q, sector, exchange, active, limit, cursor | 200 StockPage | Autentificat |
| Detalii | GET /v1/stocks/{stockId} | stockId | 200 Stock | Autentificat |
| Stock Price | GET /v1/stocks/{stockId}/price | stockId | 200 Price | Autentificat |
| History | GET /v1/stocks/{stockId}/history | stockId, start, end, limit, cursor | 200 HistoryPage | Autentificat |
| Citire Watchlist | GET /v1/watchlist | limit, cursor | 200 WatchPage | Proprietar |
| Adăugare | POST /v1/watchlist/items | stockId în JSON | 201 WatchItem | Proprietar |
| Eliminare | DELETE /v1/watchlist/items/{stockId} | stockId | 204 fără corp | Proprietar |

### Validare și politici de listare

- stockId: obligatoriu în cale sau corp, format EXCHANGE:SYMBOL, fiecare parte 1–20 caractere majuscule, cifre, punct sau cratimă.
- q: opțional, 1–100 caractere, căutare fără diferențiere de majuscule după nume sau simbol; sector: opțional 1–80 caractere; exchange: opțional cod valid; active: implicit true. Filtrele se combină prin AND. Ordine: symbol, apoi stockId crescător.
- History: start și end obligatorii, date ISO, interval inclusiv, start ≤ end, maximum 366 zile calendaristice, fără zile viitoare; ordine day crescător. Numai sesiuni încheiate, prețuri raw. Pentru ferestre recente se verifică acoperirea sursei; dacă nu este suficientă, 503.
- Toate listele: limit implicit 20, între 1 și 100; cursor opac opțional, 1–512 caractere, asociat filtrelor și ordinii (și proprietarului pentru Watchlist). Cursor invalid sau modificarea filtrelor: 400. Filtrarea precedă paginarea. nextCursor null indică finalul. Trending folosește un snapshot de clasament identificat prin cursor; dacă expiră, clientul reia lista.
- Watchlist: ordine addedAt descrescător, apoi stockId crescător. POST acceptă numai stockId; verifică existența și activitatea acțiunii, proprietarul și duplicatele. DELETE verifică apartenența și confirmă succesul numai după commit. Citirea ulterioară folosește stocarea consistentă. Nu se acceptă ownerId sau addedAt din client.

### Erori

| Cod | Semnificație |
|---|---|
| 400 | Parametri, corp, cursor sau interval invalid |
| 401 | Token absent sau invalid |
| 404 | Stock inexistent, preț niciodată acceptat sau element Watchlist absent pentru proprietarul curent (nu se dezvăluie listele altora) |
| 409 | POST duplicat |
| 429 | Limită de frecvență depășită |
| 503 | Sursă indisponibilă, date curente prea vechi, capacitate epuizată sau rezultat al scrierii neconfirmat |

```json
{"error":{"code":"invalid_request","message":"Invalid input"}}
```

400, 401, 429 și 503 se aplică tuturor operațiilor; 404 operațiilor individuale și modificărilor, 409 doar adăugării. Nu se înlocuiește un preț lipsă cu zero.

## 3. Exemple JSON și fluxul clientului

URL de bază: `http://localhost:8000` (dezvoltare), HTTPS în producție. Fiecare cerere include `Authorization: Bearer <access-token>`. Exemplele sunt contractuale; prototipul nu implementează accesul real la date.

### 3.1 Overview

`GET /v1/market/overview` → 200

```json
{"activeStockCount":6100,"sourceAsOf":"2026-11-30T15:00:00Z"}
```

### 3.2 Pagină filtrată și rezultat gol

`GET /v1/stocks?q=apple&sector=Technology&exchange=NASDAQ&limit=20` → 200

```json
{"items":[{"stockId":"NASDAQ:AAPL","symbol":"AAPL","exchange":"NASDAQ","name":"Apple Inc.","sector":"Technology","currency":"USD","active":true}],"nextCursor":null}
```

`GET /v1/stocks?q=nonexistent` → 200

```json
{"items":[],"nextCursor":null}
```

### 3.3 Flux: Trending → detalii → Watchlist

1. `GET /v1/stocks/trending?limit=20` → 200

```json
{"items":[{"stockId":"NASDAQ:AAPL","symbol":"AAPL","exchange":"NASDAQ","name":"Apple Inc.","sector":"Technology","currency":"USD","active":true,"changePercent":"2.15"}],"nextCursor":null}
```

2. `GET /v1/stocks/NASDAQ:AAPL` → 200

```json
{"stockId":"NASDAQ:AAPL","symbol":"AAPL","exchange":"NASDAQ","name":"Apple Inc.","sector":"Technology","currency":"USD","active":true}
```

3. `GET /v1/stocks/NASDAQ:AAPL/price` → 200 (exemplu la 15:05 UTC)

```json
{"stockId":"NASDAQ:AAPL","price":"189.35","currency":"USD","providerTime":"2026-11-30T15:00:00Z","freshness":"current"}
```

4. `GET /v1/stocks/NASDAQ:AAPL/history?start=2026-11-30&end=2026-11-30` → 200 (exemplu separat după închiderea sesiunii)

```json
{"stockId":"NASDAQ:AAPL","currency":"USD","sourceAsOf":"2026-11-30T21:00:00Z","items":[{"day":"2026-11-30","close":"189.35","providerTime":"2026-11-30T21:00:00Z"}],"nextCursor":null}
```

În fluxul de la 15:05, clientul cere în schimb o fereastră până la sesiunea anterioară încheiată.

5. `GET /v1/watchlist` → 200 (verifică dacă acțiunea este deja urmărită; urmează paginile dacă este necesar)

```json
{"items":[],"nextCursor":null}
```

6. `POST /v1/watchlist/items`, Content-Type: application/json

```json
{"stockId":"NASDAQ:AAPL"}
```

Răspuns 201:

```json
{"stockId":"NASDAQ:AAPL","addedAt":"2026-11-30T15:05:00Z"}
```

7. `GET /v1/watchlist` → 200, confirmă starea actualizată:

```json
{"items":[{"stockId":"NASDAQ:AAPL","addedAt":"2026-11-30T15:05:00Z"}],"nextCursor":null}
```

Operație suplimentară: `DELETE /v1/watchlist/items/NASDAQ:AAPL` → 204 fără corp. O citire ulterioară returnează lista fără element.

| Stare UI | Comportament |
|---|---|
| Încărcare | Indicator, dezactivează temporar butonul de adăugare |
| 200 | Afișează datele, moneda, timpul sursei și indicatorul delayed când este cazul |
| Listă goală | Mesaj explicit: nu există rezultate / Watchlist gol |
| 201/204 | Confirmă modificarea și recitește lista |
| 400 | Indică intrarea invalidă |
| 401 | Solicită autentificarea |
| 404 | Resursă indisponibilă |
| 409 | Acțiunea există deja; recitește lista |
| 429 | Așteaptă Retry-After înainte de reîncercare |
| 503/rețea | Mesaj temporar indisponibil; la scriere incertă recitește înainte de repetare |

## 4. Politici comune

Versiunea majoră apare în cale (/v1). Adăugarea unui câmp opțional de răspuns este compatibilă dacă clientul ignoră câmpurile necunoscute. Redenumirea stockId necesită /v2 și migrare. Autentificarea folosește token Bearer verificat de server (semnătură, emitent, audiență, expirare); autorizarea verifică proprietarul la fiecare operație privată. Răspunsurile private folosesc Cache-Control: no-store. Limite propuse: 120 cereri de citire/minut/utilizator și 30 modificări/minut/utilizator, cu limitare comună între instanțe și Retry-After la 429. Aceste valori sunt decizii inițiale, necesită testare cu sarcina din Lab 2. Capacitatea globală rămâne limitată conform Lab 4.

Collector comunică server-to-server cu furnizorul și Market Data Store, validează și salvează datele înainte de a deveni vizibile. Nu există endpoint client pentru sincronizare sau cache. Redis și L1 nu sunt surse durabile. TTL-ul nu dovedește actualitatea sursei; se verifică providerTime/sourceAsOf. Datele private nu intră în cache comun.

## 5. Generarea OpenAPI

Fișiere: main.py (rute, modele, exemple, erori și Bearer), requirements.txt, openapi.json generat din cod. Funcțiile sunt intenționat neimplementate conform README și returnează 503; validarea structurală este activă, dar validarea semantică, autentificarea reală, autorizarea și stocarea rămân de implementat. Nu este un API de producție.

În terminalul VS Code, din folderul laboratorului:

```powershell
python -m pip install -r requirements.txt
python main.py
python -m uvicorn main:app --reload
```

Deschide `http://localhost:8000/docs` pentru Swagger UI sau `http://localhost:8000/openapi.json` pentru schema generată. Verifică cele nouă operații, butonul Authorize, exemplele de succes, lista goală și erorile 400/401/503. Pentru predare, realizează o captură de ecran din Swagger UI. Exemplele din documentație nu sunt răspunsuri executate ale unui backend real.

## Concluzie

Modelul separă datele publice de Watchlist, păstrează marcajele sursei și definește un contract REST versionat. OpenAPI este generat din definițiile FastAPI, nu redactat manual. Verificarea vizuală Swagger și randarea Mermaid rămân de efectuat local.

Surse: README Laboratorul 5, Lecția 6, Laboratoarele 2–4; https://fastapi.tiangolo.com/tutorial/first-steps/ ; https://spec.openapis.org/oas/v3.1.1.html.
