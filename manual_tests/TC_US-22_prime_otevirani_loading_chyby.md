# Test Casy: US-22 Přímé otevírání stránek, indikace načítání a chybové stavy

**Zdrojová User Story:** US-22  
**Datum vytvoření:** 2026-11-29  
**Autor návrhu:** AI Agent + QA Reviewer  

---

### [TC-US22-01] Přímé otevření URL a obnovení podstránek prohlížečem (F5) bez chyby
- **Pokrývá kritérium:** AC-1
- **Typ testu:** Pozitivní
- **Priorita:** High
- **Předpoklady:**
  - Aplikace běží na testovacím prostředí (`http://testovani.kitner.cz`).
  - K dispozici je existující ID kurzu (`/courses/1`), platný účet zákazníka a platný účet lektora.
- **Testovací data:**
  - Veřejné cesty: `/courses`, `/courses/1`, `/login`, `/register`, `/forgot-password`.
  - Privátní cesty zákazníka: `/home`, `/my-courses`, `/profile`.
  - Lektorské cesty: `/courses/create`, `/courses/1/create-iteration` a stránka seznamu účastníků vybraného běhu.
- **Kroky:**
  1. Otevři novou záložku prohlížeče a zadej přímo do adresního řádku postupně každou z veřejných cest; na každé stránce stiskni `F5`.
  2. Přihlas se jako zákazník a zopakuj přímé zadání URL i obnovení (`F5`) pro `/home`, `/my-courses`, `/profile`.
  3. Přihlas se jako lektor a zopakuj přímé zadání URL i obnovení (`F5`) pro `/courses/create`, `/courses/1/create-iteration` a otevřený seznam účastníků běhu.
  4. Zkontroluj konzoli prohlížeče a zobrazený obsah všech stránek.
- **Očekávaný výsledek:**
  - Každá veřejná, zákaznická i lektorská podstránka se při přímém otevření i po obnovení (`F5`) načte korektně (HTTP 200, bez bílé obrazovky a bez nečekané chyby 404/500).
  - Po obnovení privátních stránek zůstává uživatel přihlášen a vidí správná data své role.

---

### [TC-US22-02] Zobrazení indikátoru načítání „Loading...“ při pomalém načítání dat
- **Pokrývá kritérium:** AC-2
- **Typ testu:** Pozitivní
- **Priorita:** Medium
- **Předpoklady:**
  - Aplikace běží na testovacím prostředí.
  - V DevTools (Network) je nastaveno deterministické pozdržení datového API požadavku nebo zpomalení sítě (*Slow 3G*).
- **Testovací data:**
  - Datové stránky: katalog kurzů (`/courses`), detail kurzu (`/courses/1`), moje kurzy (`/my-courses`), uživatelský profil (`/profile`), seznam účastníků běhu (otevřený z detailu kurzu `/courses/1` jako lektor).
- **Kroky:**
  1. Aktivuj v DevTools zpomalení sítě (*Slow 3G*) nebo pozdržení odpovědi datových API požadavků.
  2. Přejdi na katalog kurzů (`/courses`) a následně na detail kurzu (`/courses/1`) a sleduj obsah během načítání.
  3. Přihlas se jako zákazník a zopakuj kontrolu při otevření `/my-courses` a `/profile`.
  4. Přihlas se jako lektor, otevři detail kurzu `/courses/1`, klikni na tlačítko pro zobrazení účastníků běhu a sleduj stav načítání seznamu účastníků.
- **Očekávaný výsledek:**
  - Během načítání dat na všech pěti uvedených stránkách aplikace viditelně zobrazí indikátor načítání s textem „Loading...“.
  - Po doručení dat indikátor „Loading...“ zmizí a nahradí jej skutečný obsah stránky.

---

### [TC-US22-03] Chování aplikace při zadání neexistující URL adresy (návštěvník i přihlášený uživatel)
- **Pokrývá kritérium:** AC-3
- **Typ testu:** Negativní
- **Priorita:** Medium
- **Předpoklady:**
  - Aplikace běží na testovacím prostředí.
- **Testovací data:**
  - Neexistující URL: `/neexistujici-stranka-xyz`, `/courses/neplatna/cesta/999`.
- **Kroky:**
  1. Jako nepřihlášený návštěvník zadej do adresního řádku `/neexistujici-stranka-xyz` a potvrď klávesou `Enter`.
  2. Zkontroluj zobrazený obsah, přítomnost horní navigace a absenci neošetřených chyb v konzoli.
  3. Přihlas se jako zákazník, zadej adresu `/courses/neplatna/cesta/999` a ověř zobrazený stav i zachování přihlášení.
- **Očekávaný výsledek:**
  - Aplikace se nerozbije, nezůstane na prázdné obrazovce ani na trvale zamrzlém „Loading...“ a nezobrazí technický stack trace.
  - Zobrazí srozumitelnou informaci o nenalezené stránce (nebo korektně přesměruje na platnou výchozí stránku) se zachovanou navigací a aktivním sezením přihlášeného uživatele.

---

### [TC-US22-04] Otevření detailu neexistujícího nebo neplatného ID kurzu
- **Pokrývá kritérium:** AC-3
- **Typ testu:** Negativní
- **Priorita:** Medium
- **Předpoklady:**
  - Aplikace běží na testovacím prostředí.
- **Testovací data:**
  - Neexistující a hraniční ID kurzu: `/courses/999999`, `/courses/0`, `/courses/-1`, `/courses/abc`.
- **Kroky:**
  1. Postupně otevři přímo v prohlížeči adresy `/courses/999999`, `/courses/0`, `/courses/-1` a `/courses/abc`.
  2. U každé adresy vyčkej na dokončení načítání a zkontroluj zobrazený obsah i horní navigaci.
- **Očekávaný výsledek:**
  - U žádného z neplatných či neexistujících ID aplikace nespadne a nezůstane viset na „Loading...“.
  - Uživatel dostane srozumitelný stav o nenalezeném kurzu (případně bezpečný návrat na katalog kurzů) a horní navigace zůstává plně funkční.

---

### [TC-US22-05] Srozumitelná odezva aplikace při dočasném selhání načtení dat (výpadek API / HTTP 500)
- **Pokrývá kritérium:** AC-2, AC-3
- **Typ testu:** Hraniční
- **Priorita:** Medium
- **Předpoklady:**
  - V DevTools (Network) nebo přes zachycení síťových požadavků lze pro datový endpoint simulovat chybu (HTTP 500 nebo zablokovaný požadavek).
- **Testovací data:**
  - Testované stránky: `/courses`, `/courses/1`, `/my-courses`, `/profile`.
  - Simulovaná chyba: HTTP 500 / selhání síťového požadavku pro načtení dat.
- **Kroky:**
  1. Nastav v DevTools selhání (blokování / HTTP 500) pro datový endpoint katalogu kurzů a otevři `/courses`.
  2. Zopakuj simulaci selhání načtení dat pro detail kurzu (`/courses/1`), a po přihlášení zákazníka také pro `/my-courses` a `/profile`.
  3. Na každé stránce ověř, že indikátor „Loading...“ nezůstane nekonečně viset a že aplikace zobrazí uživateli jasnou chybovou odezvu (ne pouze mlčky prázdný seznam k nerozeznání od prázdných dat).
  4. Zruš blokování sítě, obnov stránku (`F5`) a ověř korektní zotavení.
- **Očekávaný výsledek:**
  - Při výpadku dat indikátor „Loading...“ skončí, aplikace se nerozbije a zobrazí uživateli jasnou, srozumitelnou odezvu o chybě načtení dat.
  - Po obnovení dostupnosti API a stisku `F5` se data korektně načtou a zobrazí.

---

### [TC-US22-06] Přímé otevření privátní URL nepřihlášeným návštěvníkem bez chyby aplikace
- **Pokrývá kritérium:** AC-1, AC-3
- **Typ testu:** Hraniční
- **Priorita:** High
- **Předpoklady:**
  - Uživatel je nepřihlášený (anonymní okno bez session cookie).
- **Testovací data:**
  - Privátní cesty: `/home`, `/my-courses`, `/profile`.
- **Kroky:**
  1. V anonymním okně prohlížeče postupně zadej do adresního řádku `/home`, `/my-courses` a `/profile`.
  2. Ověř výslednou URL, zobrazený obsah a absenci HTTP 500 či bílé obrazovky.
- **Očekávaný výsledek:**
  - Nepřihlášený uživatel je bez chyby a bez zamrzlého „Loading...“ přesměrován na veřejnou stránku katalogu kurzů (`/courses`) s viditelnou horní navigací pro nepřihlášeného návštěvníka.
