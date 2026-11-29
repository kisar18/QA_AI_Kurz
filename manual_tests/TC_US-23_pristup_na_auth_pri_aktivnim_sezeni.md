# Test Casy: US-23 Přístup na přihlášení a registraci při aktivním přihlášení

**Zdrojová User Story:** US-23  
**Datum vytvoření:** 2026-11-29  
**Autor návrhu:** AI Agent + QA Reviewer  

---

### [TC-US23-01] Přímý přístup přihlášeného zákazníka na stránku přihlášení (/login)
- **Pokrývá kritérium:** AC-2
- **Typ testu:** Pozitivní
- **Priorita:** High
- **Předpoklady:**
  - Uživatel je již přihlášen do aplikace v roli zákazníka.
- **Testovací data:**
  - Přímá URL: `/login`.
- **Kroky:**
  1. Přihlas se do aplikace platným zákaznickým účtem.
  2. Zadej přímo do adresního řádku prohlížeče adresu `/login` a stiskni `Enter`.
  3. Zkontroluj výslednou URL, zobrazený obsah a stav horní navigace.
- **Očekávaný výsledek:**
  - Přihlášený zákazník je jednoznačně přesměrován zpět do aplikace na `/courses` (přihlašovací formulář se mu nezobrazí).
  - Aktivní přihlášení zůstává zachováno – v horní navigaci je nadále viditelné tlačítko „Odhlásit se“ a sekce „Moje kurzy“.

---

### [TC-US23-02] Přímý přístup přihlášeného zákazníka na stránku registrace (/register) a obnovy hesla (/forgot-password)
- **Pokrývá kritérium:** AC-2
- **Typ testu:** Pozitivní
- **Priorita:** Medium
- **Předpoklady:**
  - Uživatel je již přihlášen do aplikace v roli zákazníka.
- **Testovací data:**
  - Přímé URL: `/register`, `/forgot-password`.
- **Kroky:**
  1. Přihlas se do aplikace platným účtem zákazníka.
  2. Zadej do adresního řádku prohlížeče `/register` a potvrď klávesou `Enter`.
  3. Zkontroluj výslednou URL, obsah stránky a stav přihlášení v horní navigaci.
  4. Zadej do adresního řádku prohlížeče `/forgot-password` a potvrď klávesou `Enter`.
  5. Zkontroluj výslednou URL, obsah stránky a stav přihlášení v horní navigaci.
- **Očekávaný výsledek:**
  - Z obou adres (`/register` i `/forgot-password`) je již přihlášený uživatel jednoznačně přesměrován zpět do aplikace na `/courses` bez zobrazení chyby.
  - Aktivní sezení přihlášeného zákazníka zůstává neporušené.

---

### [TC-US23-03] Odeslání formuláře přihlášení, registrace nebo obnovy hesla během aktivního přihlášení
- **Pokrývá kritérium:** AC-1
- **Typ testu:** Negativní
- **Priorita:** High
- **Předpoklady:**
  - Dvě záložky prohlížeče sdílející stejnou relaci (Záložka A a Záložka B).
  - Před přihlášením je v Záložce B otevřen formulář `/login` (následně se postup zopakuje pro `/register` a `/forgot-password`).
- **Testovací data:**
  - Přihlášený uživatel v Záložce A: Zákazník č. 1.
  - Údaje odesílané v Záložce B: platné přihlašovací údaje Zákazníka č. 2 (pro `/login`), nový unikátní e-mail `duplicitni.test@example.com` (pro `/register`), e-mail Zákazníka č. 1 (pro `/forgot-password`).
- **Kroky:**
  1. Jako nepřihlášený uživatel otevři v Záložce B stránku `/login`.
  2. V Záložce A se úspěšně přihlas jako Zákazník č. 1.
  3. Přepni do Záložky B, vyplň údaje Zákazníka č. 2 a klikni na tlačítko „Přihlásit se“.
  4. Ověř přesměrování zpět do aplikace a na `/profile` zkontroluj, že přihlášeným uživatelem zůstal Zákazník č. 1.
  5. Zopakuj kroky 1–4 pro formulář `/register` (s novým e-mailem `duplicitni.test@example.com`): po přesměrování zpět do aplikace se odhlas a zkus se přihlásit e-mailem `duplicitni.test@example.com`.
  6. Zopakuj kroky 1–4 pro formulář `/forgot-password` a ověř, že systém reset neprovedl a vrátil uživatele zpět do aplikace.
- **Očekávaný výsledek:**
  - U všech tří formulářů systém požadovanou akci neprovede a vrátí přihlášeného uživatele zpět do aplikace (`/courses`).
  - Identita přihlášeného uživatele na `/profile` zůstává beze změny (Zákazník č. 1).
  - Pokus o přihlášení nově odeslaným e-mailem `duplicitni.test@example.com` selže, což prokazuje, že duplicitní účet nevznikl.

---

### [TC-US23-04] Přímý přístup lektora na stránky autentizace při aktivním přihlášení
- **Pokrývá kritérium:** AC-2
- **Typ testu:** Hraniční
- **Priorita:** Medium
- **Předpoklady:**
  - Uživatel je přihlášen v roli lektora.
- **Testovací data:**
  - Přihlašovací údaje lektora.
  - Cílové URL: `/login`, `/register`, `/forgot-password`.
- **Kroky:**
  1. Přihlas se do aplikace jako lektor.
  2. Postupně zadej do adresního řádku `/login`, `/register` a `/forgot-password`.
  3. Po každém přesměrování ověř cílovou URL a zachování lektorských prvků (např. tlačítko pro vytvoření nového kurzu na `/courses`).
- **Očekávaný výsledek:**
  - Lektor je ze všech tří adres jednoznačně přesměrován zpět na `/courses`.
  - Jeho přihlášení i lektorská oprávnění zůstávají plně zachována.

---

### [TC-US23-05] Návrat na přihlašovací stránku tlačítkem Zpět (Back) v prohlížeči po přihlášení
- **Pokrývá kritérium:** AC-1, AC-2
- **Typ testu:** Hraniční
- **Priorita:** Medium
- **Předpoklady:**
  - Uživatel začíná jako nepřihlášený na stránce `/login`.
- **Testovací data:**
  - Platné přihlašovací údaje zákazníka.
- **Kroky:**
  1. Otevři `/login`, zadej platné údaje zákazníka a úspěšně se přihlas do aplikace.
  2. Stiskni v prohlížeči tlačítko **Zpět (Back)** směrem k předchozí stránce `/login`.
  3. Pokud se formulář načte z historie prohlížeče (bfcache), pokus se jej znovu odeslat; jinak ověř okamžité přesměrování.
- **Očekávaný výsledek:**
  - Aplikace buď okamžitě přesměruje přihlášeného uživatele zpět do aplikace (`/courses`), nebo při pokusu o opětovné odeslání akci neprovede a vrátí jej zpět do aplikace bez narušení aktivního sezení.
