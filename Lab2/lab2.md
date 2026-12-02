# Laboratorul 2 – Cerințe de calitate și estimarea încărcării sistemului

## 1. Cerințe de calitate (Quality Attributes)

Pentru sistemul Personal Investment Dashboard au fost stabilite următoarele cerințe de calitate:

| Cerință                                   | Valoare           | Explicație                                                                                    |
| ----------------------------------------- | ----------------- | --------------------------------------------------------------------------------------------- |
| Latență                                   | P95 ≤ 2 secunde   | 95% dintre solicitări trebuie să primească răspuns în maximum 2 secunde.                      |
| Disponibilitate în timpul tranzacționării | 99,9%             | Sistemul trebuie să fie foarte disponibil în timpul programului de tranzacționare.            |
| Disponibilitate în restul zilei           | 99,5%             | În afara programului de tranzacționare poate fi acceptată o indisponibilitate puțin mai mare. |
| Actualitatea datelor                      | Maximum 15 minute | Datele financiare pot avea o întârziere de aproximativ 15 minute.                             |
| Securitate                                | Acces privat      | Utilizatorii pot accesa și modifica doar propriile Watchlist-uri.                             |
| Corectitudinea datelor                    | Date validate     | Datele lipsă sau invalide nu trebuie interpretate ca fiind egale cu zero.                     |

### Calculul disponibilității

Se consideră că o zi are 24 de ore, adică 1.440 de minute.

Programul de tranzacționare este de 6,5 ore pe zi, timp de 21 de zile pe lună.

În timpul programului de tranzacționare:

21 × 6,5 = 136,5 ore

136,5 × 60 × 0,001 = 8,19 minute

În restul zilei:

720 − 136,5 = 583,5 ore

583,5 × 60 × 0,005 = 175,05 minute

Rezultatul total:

8,19 + 175,05 = 183,24 minute

Așadar, pentru o zi de 24 de ore, indisponibilitatea permisă este de aproximativ 3 ore și 3 minute, folosind aceste ipoteze de calcul.

## 2. Estimarea încărcării sistemului (RPS)

RPS (Requests Per Second) reprezintă numărul de solicitări pe care sistemul trebuie să le proceseze într-o secundă.

Pentru calcul se folosesc următoarele valori:

| Operație    | Procent utilizatori | Frecvență             |
| ----------- | ------------------- | --------------------- |
| Overview    | 70%                 | O dată la 30 secunde  |
| Filter      | 50%                 | 3 solicitări pe minut |
| Stock Price | 20%                 | O dată pe secundă     |
| History     | 20%                 | O dată la 5 minute    |
| Watchlist   | 60%                 | O dată pe minut       |
| Search      | 10%                 | 3 solicitări pe minut |

### Calcul pentru 300 utilizatori concurenți

Overview:

300 × 0,7 ÷ 30 = 7 RPS

Filter:

300 × 0,5 × 3 ÷ 60 = 7,5 RPS

Stock Price:

300 × 0,2 = 60 RPS

History:

300 × 0,2 ÷ 300 = 0,2 RPS

Watchlist:

300 × 0,6 ÷ 60 = 3 RPS

Search:

300 × 0,1 × 3 ÷ 60 = 1,5 RPS

Total:

7 + 7,5 + 60 + 0,2 + 3 + 1,5 = 79,2 RPS

### Calcul pentru diferite niveluri de utilizatori

Pentru estimarea încărcării se folosesc trei scenarii: 300, 3.000 și 30.000 de utilizatori concurenți.

| Utilizatori concurenți | RPS stabil |
| ---------------------- | ---------- |
| 300                    | 79,2       |
| 3.000                  | 792        |
| 30.000                 | 7.920      |

Valorile cresc proporțional cu numărul utilizatorilor.

## 3. Încărcarea sistemului la deschiderea pieței

La deschiderea pieței financiare, activitatea utilizatorilor crește. Pentru acest scenariu se ia în considerare o creștere de 30% a încărcării, care include activitatea suplimentară pentru Overview și Watchlist.

Se adaugă și o marjă de siguranță de 10% pentru a permite sistemului să facă față variațiilor de trafic.

Calcul pentru 300 utilizatori:

79,2 × 1,3 = 102,96 RPS

102,96 ≈ 103 RPS

Calcul pentru 3.000 utilizatori:

792 × 1,3 = 1.029,6 RPS

1.029,6 ≈ 1.030 RPS

Calcul pentru 30.000 utilizatori:

7.920 × 1,3 = 10.296 RPS

### Rezultatele încărcării la deschiderea pieței

| Utilizatori concurenți | RPS stabil | RPS la deschiderea pieței |
| ---------------------- | ---------- | ------------------------- |
| 300                    | 79,2       | 103                       |
| 3.000                  | 792        | 1.030                     |
| 30.000                 | 7.920      | 10.296                    |

Aceste valori reprezintă capacitatea estimată pe care sistemul trebuie să o poată susține în perioadele de activitate intensă.

## 4. Estimarea stocării datelor

Pentru sistemul Personal Investment Dashboard trebuie păstrate informații despre acțiuni (Stocks), inclusiv istoricul prețurilor.

Se folosesc următoarele ipoteze:

| Element                           | Valoare  |
| --------------------------------- | -------- |
| Număr de Stocks                   | 6.100    |
| Interval de timp                  | 1 minut  |
| Intervale pe zi de tranzacționare | 390      |
| Zile de tranzacționare pe an      | 252      |
| Dimensiunea unei înregistrări     | 48 bytes |

### Calculul numărului de înregistrări pe an

6.100 × 390 × 252 = 599.508.000 înregistrări

### Calculul spațiului necesar

599.508.000 × 48 = 28.776.384.000 bytes

28.776.384.000 ÷ 1.000.000.000 = 28,78 GB

Prin urmare, sistemul va necesita aproximativ 28,80 GB de spațiu brut pe an pentru stocarea istoricului prețurilor.

Această estimare nu include copiile de rezervă, indexurile, replicarea sau alte date suplimentare ale bazei de date.

## 5. Posibile blocaje ale sistemului (Bottlenecks)

În timpul utilizării sistemului pot apărea mai multe probleme care afectează performanța.

| Posibil blocaj                | Explicație                                                                             | Soluție posibilă                                                   |
| ----------------------------- | -------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| Furnizorul de date financiare | Poate răspunde lent, poate limita numărul solicitărilor sau poate deveni indisponibil. | Cache și sincronizarea datelor în fundal.                          |
| Solicitările Stock Price      | Pot genera un număr mare de solicitări, mai ales la deschiderea pieței.                | Cache și optimizarea accesului la date.                            |
| Baza de date                  | Un număr mare de utilizatori poate produce multe operații de citire și scriere.        | Indexuri, optimizarea interogărilor și scalare.                    |
| Istoricul prețurilor          | Cantitatea de date crește în timp și poate încetini interogările.                      | Arhivarea datelor și optimizarea stocării.                         |
| Watchlist                     | Mulți utilizatori pot accesa sau modifica simultan listele personale.                  | Verificarea drepturilor de acces și optimizarea operațiilor.       |
| Autentificarea                | Un număr mare de autentificări simultane poate încărca sistemul.                       | Optimizarea procesului de autentificare și gestionarea sesiunilor. |

Un aspect important este dependența de furnizorul extern de date financiare. Dacă acesta nu este disponibil, sistemul trebuie să păstreze ultimele date valide și să nu înlocuiască valorile lipsă cu zero.

Datele financiare trebuie validate înainte de salvare, iar utilizatorii trebuie să poată accesa doar propriile Watchlist-uri.

