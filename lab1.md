# Laboratorul 1

# Scop

**Cum sa definesc un Personal Investment Dashboard restrâns fără să proiectez arhitectura sa internă sau să selectezi tehnologia.**

Pentru cercetare au fost analizate trei produse existente:

* Google Finance — produs de urmărire a informațiilor de piață;
* Yahoo Finance — produs de urmărire a pieței și portofoliilor;
* TradingView — produs orientat spre analiză și monitorizarea pieței.

### Tabel de cercetare

| Produs             | Utilizator probabil și obiectivul său                                                                         | Model reutilizabil                                                                                                  |
| ------------------ | --------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| **Google Finance** | Utilizatorul urmărește anumite acțiuni   |Listă de investiții urmărite |                          |
| **TradingView**    | Utilizatorul poate urmări modificările prețului | Urmărirea variației prețului                    |

## Dovezi din cercetarea produselor

### Google Finance

![Google Finance](images/google-finance.png)

### TradingView

![TradingView](images/trading-view.png)

---

# 2. Părți interesate și actori

| Parte interesată                              | Motivație | Influență | Motiv                                                                                                |
| ---------------------------------------- | --------- | --------- | ------------------------------------------------------------------------------------------------------ |
| **Investitor individual**                | Ridicată  | Ridicată  | Este utilizatorul principal și depinde direct de informațiile oferite de produs                        |
| **Broker / platformă de tranzacționare** | Scăzută   | Ridicată  | Poate furniza informații despre dețineri sau tranzacții dacă produsul va fi extins                     |
| **Investitor potențial**                 | Ridicată  | Scăzută   | Poate folosi produsul în viitor, dar nu influențează direct versiunea inițială                         |


| Motivație | Influență scăzută    | Influență ridicată                                                |
| --------------------- | -------------------- | ----------------------------------------------------------------- |
| **Ridicată**          | Investitor potențial | Investitor individual          |
| **Scăzută**           | —                    |  Broker |

### Interpretarea matricei

**Motivație ridicată + influență ridicată**

* Investitor individual
* Echipa / proprietarul produsului

Acești stakeholderi trebuie implicați și luați în considerare în mod constant deoarece au un interes direct și pot influența produsul.

**Motivație scăzută + influență ridicată**

* Furnizor de date financiare
* Broker / platformă de tranzacționare

Aceștia pot influența disponibilitatea informațiilor, chiar dacă nu sunt utilizatorii principali ai Dashboard-ului.

**Motivație ridicată + influență scăzută**

* Investitor potențial

Poate fi interesat de produs, dar nu are un rol direct în versiunea inițială.

---

## Clasificarea stakeholderilor

| Entitate                             | Clasificare       |
| ------------------------------------ | ----------------- |
| Investitor individual                | Actor uman direct |
| Furnizor de date financiare          | Sistem extern     |
| Broker / platformă de tranzacționare | Sistem extern     |
| Echipa / proprietarul produsului     | Alt stakeholder   |
| Investitor potențial                 | Alt stakeholder   |

În System Context vor fi incluse doar entitățile care interacționează direct cu Dashboard-ul:

* **Investitor individual**
* **Furnizor de date financiare**

În versiunea inițială, brokerul nu este conectat direct deoarece Dashboard-ul nu execută tranzacții și nu sincronizează automat conturi de broker.

---

# 3. Product promise and scope

## Product promise

> **Personal Investment Dashboard îl ajută pe investitorul individual să își urmărească investițiile și informațiile importante despre acestea, astfel încât să poată vedea într-un singur loc evoluția portofoliului său.**

---

## Obiective

### Goal 1

Utilizatorul poate adăuga investițiile pe care dorește să le urmărească, astfel încât să le poată monitoriza într-un singur loc.

### Goal 2

Utilizatorul poate vedea prețul și variația recentă a investițiilor urmărite, astfel încât să înțeleagă rapid evoluția lor.

### Goal 3

Utilizatorul poate vedea valoarea totală și evoluția portofoliului, astfel încât să înțeleagă situația generală a investițiilor sale.

### Goal 4

Utilizatorul poate organiza investițiile urmărite, astfel încât să poată găsi mai ușor instrumentele importante pentru el.

### Goal 5

Utilizatorul este informat atunci când o informație despre o investiție lipsește, este învechită sau nu este disponibilă, astfel încât să nu confunde lipsa datelor cu o valoare actuală.

---

## Non-goals

### Non-goal 1

Prima versiune nu va permite executarea de cumpărări sau vânzări de instrumente financiare.

### Non-goal 2

Prima versiune nu va oferi recomandări personalizate de investiții și nu va lua decizii de investiții în locul utilizatorului.

### Non-goal 3

Prima versiune nu va include analiză tehnică avansată sau instrumente complexe pentru traderi profesioniști.

---

# 4. Functional requirements

## DASH-1 — Adăugarea unei investiții

### Actor goal

Investitorul dorește să adauge un instrument financiar pe care vrea să îl urmărească.

### User story

> **Ca investitor individual, vreau să adaug o investiție în lista mea, astfel încât să o pot urmări împreună cu celelalte investiții.**

### Definitions of done

* Investiția introdusă este adăugată în lista utilizatorului.
* Utilizatorul poate identifica investiția adăugată prin numele sau simbolul ei.
* Dacă instrumentul nu este suportat, utilizatorul primește un mesaj clar și investiția nu este adăugată.

---

## DASH-2 — Vizualizarea informațiilor despre investiție

### Actor goal

Investitorul dorește să afle prețul și variația unei investiții urmărite.

### User story

> **Ca investitor individual, vreau să văd prețul și variația unei investiții, astfel încât să pot urmări evoluția acesteia.**

### Definitions of done

* Pentru o investiție suportată sunt afișate prețul și variația disponibilă.
* Utilizatorul poate identifica momentul sau perioada la care se referă datele.
* Dacă datele sunt învechite, utilizatorul este informat că informația nu este actuală.
* Dacă datele nu sunt disponibile, utilizatorul primește un mesaj clar în locul unei valori inventate.

---

## DASH-3 — Vizualizarea portofoliului

### Actor goal

Investitorul dorește să cunoască valoarea totală și evoluția investițiilor sale.

### User story

> **Ca investitor individual, vreau să văd valoarea totală și evoluția portofoliului meu, astfel încât să înțeleg situația generală a investițiilor mele.**

### Definitions of done

* Valoarea portofoliului este calculată pe baza investițiilor și informațiilor disponibile.
* Utilizatorul poate vedea evoluția generală a portofoliului.
* Investițiile pentru care lipsesc date sunt identificate clar.
* Dacă datele necesare pentru calcul sunt indisponibile, rezultatul nu este prezentat ca fiind complet și actual.

---

## DASH-4 — Organizarea investițiilor

### Actor goal

Investitorul dorește să organizeze investițiile urmărite pentru a le găsi mai ușor.

### User story

> **Ca investitor individual, vreau să îmi organizez investițiile urmărite, astfel încât să pot găsi rapid grupurile de investiții care mă interesează.**

### Definitions of done

* Utilizatorul poate grupa investițiile urmărite.
* O investiție poate fi identificată în grupul în care a fost organizată.
* Modificările de organizare sunt păstrate pentru utilizator.
* Dacă o investiție nu mai este suportată, utilizatorul este informat și nu primește informații prezentate ca fiind actuale.

---

## DASH-5 — Identificarea datelor indisponibile

### Actor goal

Investitorul dorește să știe dacă informațiile afișate despre investițiile sale sunt complete și actuale.

### User story

> **Ca investitor individual, vreau să fiu informat când datele unei investiții lipsesc sau sunt învechite, astfel încât să pot interpreta corect informațiile afișate.**

### Definitions of done

* Datele marcate ca învechite sunt identificate clar.
* Lipsa datelor este prezentată utilizatorului fără a fi înlocuită cu o valoare inventată.
* Instrumentele nesuportate sunt identificate clar.
* Utilizatorul poate distinge între date actuale, date învechite și date indisponibile.

---

# Acoperirea principalelor fluxuri

Cele cinci user stories acoperă următoarele fluxuri:

| Flux                                | User story |
| ----------------------------------- | ---------- |
| Adăugarea unei investiții           | DASH-1     |
| Urmărirea prețului și variației     | DASH-2     |
| Urmărirea portofoliului             | DASH-3     |
| Organizarea investițiilor           | DASH-4     |
| Verificarea calității informațiilor | DASH-5     |

---

# 5. C4 System Context

## Descrierea sistemului

**Personal Investment Dashboard** este sistemul analizat.

Actorul principal este **Investitorul individual**, care utilizează Dashboard-ul pentru a urmări investițiile și portofoliul.

Sistemul extern principal este **Furnizorul de date financiare**, care furnizează informații despre instrumentele urmărite.

Dashboard-ul nu deține sursa originală a datelor financiare. Furnizorul extern este responsabil pentru datele furnizate, iar Dashboard-ul este responsabil pentru prezentarea lor clară către utilizator și pentru indicarea situațiilor în care datele lipsesc, sunt învechite sau nu sunt suportate.

---

## Relațiile dintre sisteme și actori

### Investitor individual → Personal Investment Dashboard

Scop:

* adaugă investiții;
* urmărește prețuri și variații;
* consultă portofoliul;
* organizează investițiile;
* verifică dacă informațiile sunt disponibile și actuale.

### Personal Investment Dashboard → Furnizor de date financiare

Scop:

* solicită informații despre instrumentele urmărite;
* primește prețuri și variații;
* primește informații despre disponibilitatea datelor.

### Comportamentul în cazul problemelor cu datele

Dacă furnizorul nu oferă date:

> Dashboard-ul informează utilizatorul că datele nu sunt disponibile.

Dacă datele sunt învechite:

> Dashboard-ul indică faptul că informația nu este actuală.

Dacă instrumentul nu este suportat:

> Dashboard-ul informează utilizatorul că instrumentul nu poate fi urmărit.

Dashboard-ul nu inventează valori și nu prezintă date indisponibile ca fiind actuale.

---

## Diagrama C4 System Context

```mermaid
C4Context

title Personal Investment Dashboard - System Context

Person(investor, "Investitor individual", "Urmărește investițiile și evoluția portofoliului")

System(dashboard, "Personal Investment Dashboard", "Ajută utilizatorul să urmărească investițiile, portofoliul și disponibilitatea datelor")

System_Ext(marketData, "Furnizor de date financiare", "Furnizează prețuri, variații și informații despre instrumentele financiare")

Rel(investor, dashboard, "Adaugă și urmărește investiții; consultă portofoliul")
Rel(dashboard, marketData, "Solicită și primește date despre investiții")
```

---

## Interpretarea diagramei

Diagrama conține doar elementele necesare pentru nivelul **C4 System Context**:

* **Investitor individual** — actorul uman principal;
* **Personal Investment Dashboard** — sistemul aflat în centrul proiectului;
* **Furnizor de date financiare** — sistem extern cu care Dashboard-ul interacționează.

Nu sunt prezentate:

* baze de date;
* API-uri;
* servere;
* cache-uri;
* servicii interne;
* tehnologii;
* limbaje de programare;
* framework-uri;
* componente interne.

Aceste elemente nu fac parte din System Context deoarece diagrama trebuie să prezinte imaginea de ansamblu a sistemului și interacțiunile sale directe cu utilizatorii și sistemele externe.

---

# Concluzie

Personal Investment Dashboard este definit ca un produs inițial simplu pentru investitorii individuali.

Produsul se concentrează pe urmărirea investițiilor, vizualizarea informațiilor despre acestea, urmărirea portofoliului și identificarea datelor lipsă sau învechite.

Prima versiune nu include tranzacționare, recomandări de investiții sau analiză tehnică avansată. Astfel, domeniul produsului rămâne suficient de restrâns pentru a putea fi dezvoltat și extins ulterior.
