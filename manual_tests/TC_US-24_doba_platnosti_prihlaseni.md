# Test Casy: US-24 Doba platnosti přihlášení

**Zdrojová User Story:** US-24  
**Datum vytvoření:** 2026-11-29  
**Autor návrhu:** AI Agent + QA Reviewer  

---

### [TC-US24-01] Zachování aktivního přihlášení po výchozí dobu platnosti 120 minut
- **Pokrývá kritérium:** AC-1
- **Typ testu:** Pozitivní
- **Priorita:** High
- **Předpoklady:**
  - Aplikace běží na testovacím prostředí s výchozí dobou platnosti relace 120 minut.
  - Uživatel má platný zákaznický účet.
- **Testovací data:**
  - Výchozí doba platnosti relace: 120 minut (7200 sekund).
  - Privátní stránky: `/profile`, `/my-courses`, `/home`.
- **Kroky:**
  1. Přihlas se do aplikace platným zákaznickým účtem a zaznamenej přesný čas přihlášení (`T0`).
  2. Otevři DevTools (Application → Cookies) a ověř atribut `Expires` / `Max-Age` session cookie – hodnota musí odpovídat `T0 + 120 minut`.
  3. Ponech aplikaci otevřenou v nečinnosti po dobu 115 minut (těsně před vypršením 120minutového limitu).
  4. Přejdi na privátní stránku `/profile` a následně na `/my-courses`.
- **Očekávaný výsledek:**
  - Session cookie má při přihlášení nastavenou dobu platnosti 120 minut.
  - Po 115 minutách nečinnosti (před uplynutím limitu 120 minut) zůstává uživatel přihlášen a má plný přístup na `/profile` i `/my-courses` bez nutnosti opětovného přihlášení.

---

### [TC-US24-02] Automatické odhlášení po vypršení platnosti přihlášení a úspěšné opětovné přihlášení
- **Pokrývá kritérium:** AC-2
- **Typ testu:** Negativní
- **Priorita:** High
- **Předpoklady:**
  - Uživatel je přihlášen do aplikace jako zákazník (nebo na testovacím prostředí se zkrácenou TTL relace pro zrychlené ověření serverové expirace).
- **Testovací data:**
  - Doba nečinnosti delší než 120 minut (121 minut) od poslední aktivity (nebo překročení nakonfigurované serverové TTL relace).
  - Cílové privátní stránky: `/profile`, `/my-courses`.
- **Kroky:**
  1. Přihlas se do aplikace jako zákazník a ověř přístup na `/profile`.
  2. Ponech prohlížeč zcela bez aktivity po dobu 121 minut (bez mazání cookie – nech relaci přirozeně expirovat na serveru).
  3. Obnov stránku `/profile` (`F5`) a zkus otevřít `/my-courses`.
  4. Ověř výslednou URL a stav horní navigace.
  5. Klikni na „Přihlásit se“, zadej platné údaje zákazníka a po přihlášení znovu otevři `/profile` a `/my-courses`.
- **Očekávaný výsledek:**
  - Po vypršení 120minutové platnosti je uživatel odhlášen, přístup na `/profile` i `/my-courses` je zamítnut a uživatel je přesměrován na `/courses` s viditelnou volbou „Přihlásit se“.
  - Následné opětovné přihlášení proběhne čistě bez chyby CSRF/relace a plně obnoví přístup do privátních sekcí `/profile` a `/my-courses`.

---

### [TC-US24-03] Odeslání formuláře a lektorská akce v privátní sekci po vypršení platnosti přihlášení
- **Pokrývá kritérium:** AC-2
- **Typ testu:** Hraniční
- **Priorita:** Medium
- **Předpoklady:**
  - Zákazník má otevřený formulář pro úpravu profilu (`/profile`).
  - Lektor má otevřený formulář pro vytvoření nového kurzu (`/courses/create`).
- **Testovací data:**
  - Změněné telefonní číslo v profilu zákazníka: `+420777123456`.
  - Relace expirovaná po 121 minutách nečinnosti.
- **Kroky:**
  1. Přihlas se jako zákazník, otevři `/profile` a vyčkej 121 minut do vypršení platnosti přihlášení.
  2. Uprav pole Telefon na `+420777123456` a klikni na tlačítko pro uložení profilu.
  3. Zkontroluj odpověď aplikace (HTTP stav / přesměrování), poté se znovu přihlas a na `/profile` ověř původní hodnotu telefonu.
  4. Zopakuj postup v roli lektora: po vypršení 120minutové relace se pokus odeslat formulář `/courses/create` a otevřít seznam účastníků běhu.
- **Očekávaný výsledek:**
  - Odeslání formuláře s expirovanou relací je odmítnuto (HTTP 401/419 nebo přesměrování na `/courses` s výzvou k přihlášení).
  - Úprava profilu zákazníka ani vytvoření kurzu lektorem se neuloží a seznam účastníků zůstane po expiraci nedostupný.

---

### [TC-US24-04] Prodloužení platnosti přihlášení při běžné aktivitě uživatele před vypršením limitu
- **Pokrývá kritérium:** AC-1
- **Typ testu:** Hraniční
- **Priorita:** Medium
- **Předpoklady:**
  - Uživatel je přihlášen jako zákazník s výchozí 120minutovou dobou platnosti relace.
- **Testovací data:**
  - Čas přihlášení `T0`, aktivita v čase `T0 + 60 minut` (přechod mezi `/courses` a `/profile`), následná kontrola v čase `T0 + 130 minut` (tj. 70 minut od poslední aktivity).
- **Kroky:**
  1. Přihlas se jako zákazník v čase `T0` a v DevTools (Application → Cookies) poznamenej původní čas expirace `Expires` session cookie (`T0 + 120 min`).
  2. V čase `T0 + 60 minut` proveď běžnou aktivitu v aplikaci (přejdi na `/my-courses` a `/profile`).
  3. Zkontroluj aktualizovaný atribut `Expires` session cookie v DevTools.
  4. V čase `T0 + 130 minut` (stále v rámci 120 minut od aktivity v kroku 2) obnov stránku `/profile` (`F5`).
- **Očekávaný výsledek:**
  - Aktivita uživatele před vypršením limitu prodlouží platnost přihlášení (aktualizuje čas expirace session cookie o dalších 120 minut od poslední aktivity).
  - V čase `T0 + 130 minut` je uživatel stále přihlášen a má přístup na `/profile` bez nutnosti se znovu přihlašovat.
