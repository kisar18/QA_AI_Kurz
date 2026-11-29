# Test Casy: US-21 Doplňkové navigační a UI prvky aplikace

**Zdrojová User Story:** US-21  
**Datum vytvoření:** 2026-11-29  
**Autor návrhu:** AI Agent + QA Reviewer  

---

### [TC-US21-01] Přítomnost a funkčnost externího odkazu „Kitner“ v horní navigaci pro všechny stavy uživatele
- **Pokrývá kritérium:** AC-1
- **Typ testu:** Pozitivní
- **Priorita:** Medium
- **Předpoklady:**
  - Aplikace běží na testovacím prostředí (`http://testovani.kitner.cz`).
  - Uživatel je nejprve nepřihlášený (návštěvník) a má k dispozici platný účet zákazníka i lektora.
- **Testovací data:**
  - Cílová URL externího odkazu: `https://kitner.cz/`
  - Role: Návštěvník, Zákazník, Lektor.
- **Kroky:**
  1. Otevři stránku katalogu kurzů (`/courses`) jako nepřihlášený návštěvník.
  2. V horní navigační liště vyhledej odkaz „Kitner“ a zkontroluj jeho atribut `href`.
  3. Klikni na odkaz „Kitner“ a ověř cílovou adresu.
  4. Přihlas se jako zákazník a na stránce `/courses` i `/my-courses` ověř přítomnost a `href` odkazu „Kitner“.
  5. Odhlas se, přihlas se jako lektor a ověř přítomnost a `href` odkazu „Kitner“ v horní navigaci.
- **Očekávaný výsledek:**
  - Odkaz „Kitner“ je viditelný v horní navigační liště pro nepřihlášeného návštěvníka, přihlášeného zákazníka i lektora.
  - Atribut `href` odkazu vede přesně na `https://kitner.cz/` a po kliknutí se otevře externí web Kitner.

---

### [TC-US21-02] Křížové odkazy na přihlašovací stránce (registrace a obnova hesla)
- **Pokrývá kritérium:** AC-2
- **Typ testu:** Pozitivní
- **Priorita:** High
- **Předpoklady:**
  - Uživatel je nepřihlášený (návštěvník).
  - Otevřena je přihlašovací stránka (`/login`).
- **Testovací data:**
  - Texty odkazů: „Zaregistrujte se zde“, „Zapomněli jste heslo?“.
- **Kroky:**
  1. Otevři přihlašovací stránku `/login`.
  2. Ověř viditelnost odkazu „Zaregistrujte se zde“ a klikni na něj.
  3. Ověř, že se načetla registrační stránka (`/register`) s registračním formulářem.
  4. Vrať se zpět na `/login`.
  5. Ověř viditelnost odkazu „Zapomněli jste heslo?“ a klikni na něj.
  6. Ověř, že se načetla stránka pro obnovu hesla (`/forgot-password`) s formulářem pro zadání e-mailu.
- **Očekávaný výsledek:**
  - Oba křížové odkazy jsou na přihlašovací stránce viditelné a funkční.
  - Odkaz „Zaregistrujte se zde“ přesměruje uživatele na `/register`.
  - Odkaz „Zapomněli jste heslo?“ přesměruje uživatele na `/forgot-password`.

---

### [TC-US21-03] Zobrazení náhledového a výchozího zástupného obrázku u kurzů v přehledu „Moje kurzy“
- **Pokrývá kritérium:** AC-3
- **Typ testu:** Pozitivní
- **Priorita:** Medium
- **Předpoklady:**
  - V testovacích datech existuje kurz s vlastním nahraným náhledovým obrázkem a kurz bez nahraného obrázku.
  - Zákazník je přihlášen a je zapsán na oba tyto kurzy.
- **Testovací data:**
  - Kurz A (s vlastním nahraným obrázkem) a Kurz B (bez nahraného obrázku) zobrazené v přehledu `/my-courses`.
- **Kroky:**
  1. Přihlas se jako zákazník a přejdi v horní navigaci na sekci „Moje kurzy“ (`/my-courses`).
  2. U karty Kurzu A zkontroluj prvek `<img>`, jeho atribut `src` a v DevTools ověř `img.complete === true && img.naturalWidth > 0`.
  3. U karty Kurzu B (bez nahraného obrázku) zkontroluj prvek `<img>`, jeho výchozí zástupný atribut `src` a ověř `img.complete === true && img.naturalWidth > 0`.
- **Očekávaný výsledek:**
  - Karta Kurzu A zobrazuje korektně načtený vlastní náhledový obrázek (`complete === true`, `naturalWidth > 0`).
  - Karta Kurzu B zobrazuje korektně načtený výchozí zástupný obrázek (ne prázdnou plochu ani ikonu rozbitého obrázku).

---

### [TC-US21-04] Výběr dne v týdnu a zadávání data a času při vypsání nového běhu kurzu
- **Pokrývá kritérium:** AC-4
- **Typ testu:** Pozitivní
- **Priorita:** Medium
- **Předpoklady:**
  - Uživatel je přihlášen v roli lektora.
  - V katalogu existuje alespoň jeden kurz s možností vypsat nový termín.
- **Testovací data:**
  - Očekávané možnosti dnů v týdnu: Pondělí, Úterý, Středa, Čtvrtek, Pátek, Sobota, Neděle.
  - Vybrané hodnoty: den `Středa`, datum zahájení `2027-03-03`, datum ukončení `2027-04-28`, čas `18:00`, místo `Online`.
- **Kroky:**
  1. Přihlas se jako lektor a otevři formulář pro vypsání nového běhu existujícího kurzu (`/courses/<id>/create-iteration`).
  2. Zkontroluj ovládací prvek pro výběr dne v týdnu (`<select>`) a projdi všechny jeho položky.
  3. Zkontroluj vstupní prvky pro datum zahájení (`type="date"`), datum ukončení (`type="date"`) a čas lekce (`type="time"`).
  4. Vyber ze seznamu den `Středa`, zadej datum zahájení `2027-03-03`, datum ukončení `2027-04-28`, čas `18:00`, místo `Online` a formulář odešli.
  5. Na detailu kurzu ověř, že se nový termín uložil s vybraným dnem, daty a časem.
- **Očekávaný výsledek:**
  - Pole pro den konání je pevný výběrový seznam obsahující přesně 7 dnů v týdnu (*Pondělí* až *Neděle*).
  - Pole pro datum zahájení a ukončení jsou typu výběru data (`type="date"`) a pole pro čas lekce typu výběru času (`type="time"`).
  - Po odeslání se termín úspěšně uloží a zadané hodnoty se zobrazí v detailu kurzu.

---

### [TC-US21-05] Jednotný titulek stránky „Testování“ a responzivní přizpůsobení horní navigace
- **Pokrývá kritérium:** AC-5
- **Typ testu:** Hraniční
- **Priorita:** Medium
- **Předpoklady:**
  - Aplikace běží na testovacím prostředí.
  - Prohlížeč umožňuje měnit rozlišení okna (DevTools – Device Toolbar).
- **Testovací data:**
  - Veřejné stránky: `/courses`, `/courses/1`, `/login`, `/register`, `/forgot-password`.
  - Privátní stránky (zákazník/lektor): `/home`, `/my-courses`, `/profile`, `/courses/create`, `/courses/1/create-iteration`.
  - Rozlišení: Desktop (`1440×900`), Tablet (`768×1024`), Mobil (`375×812`).
- **Kroky:**
  1. Postupně otevři všechny uvedené veřejné i privátní stránky v desktopovém rozlišení `1440×900` a na každé zkontroluj titulek záložky (`document.title`).
  2. Přepni viewport na šířku tabletu (`768×1024`) a následně mobilu (`375×812`).
  3. Na mobilním viewportu (`375×812`) zkontroluj v DevTools, zda stránka nemá horizontální přetečení (`document.documentElement.scrollWidth <= document.documentElement.clientWidth`).
  4. Otevři mobilní menu (pokud je navigace sbalena do hamburger tlačítka), ověř viditelnost odkazů a klikni na položku navigace (např. „Kurzy“ nebo „Přihlásit se“).
- **Očekávaný výsledek:**
  - Všechny kontrolované stránky aplikace zobrazují v záložce prohlížeče jednotný titulek „Testování“.
  - Na rozlišení `768×1024` i `375×812` nedochází k horizontálnímu přetečení (`scrollWidth <= clientWidth`), položky horní navigace se nepřekrývají a po rozbalení mobilního menu jsou plně klikatelné.

---

### [TC-US21-06] Odmítnutí neplatného nebo nevybraného dne v týdnu při vypsání běhu kurzu
- **Pokrývá kritérium:** AC-4
- **Typ testu:** Negativní
- **Priorita:** Low
- **Předpoklady:**
  - Uživatel je přihlášen v roli lektora na formuláři pro vypsání nového běhu (`/courses/<id>/create-iteration`).
- **Testovací data:**
  - Den konání: nevybraná hodnota (prázdná) nebo podvržená hodnota mimo rozsah Pondělí–Neděle (`NeplatnyDen`).
  - Ostatní pole vyplněna platně.
- **Kroky:**
  1. Otevři formulář `/courses/<id>/create-iteration` jako lektor.
  2. Vyplň platné datum zahájení, datum ukončení, čas i místo konání, ale ponech výběr dne v týdnu nevybraný (případně v DevTools uprav hodnotu `<option>` na `NeplatnyDen`).
  3. Odešli formulář.
- **Očekávaný výsledek:**
  - Formulář nedovolí uložit běh s nevybraným nebo neplatným dnem v týdnu.
  - Uživatel zůstane na formuláři `/courses/<id>/create-iteration` a zobrazí se validační upozornění (případně HTML5 validace zablokuje odeslání).
