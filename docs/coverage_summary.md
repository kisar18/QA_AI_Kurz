# Závěr: Porovnání pokrytí požadavků před a po doplnění testů

Tento dokument shrnuje změnu pokrytí akceptačních kritérií ze specifikace `user stories/požadavky_ust_podle_src_kontrola.md` (**US-01 až US-25**, celkem **117 kritérií**) před doplněním chybějících automatizovaných testů (`docs/coverage_overview_with_trap_before.html`) a po něm (`docs/coverage_overview_after.html`).

---

## 1. Souhrnné porovnání (Před vs. Po)

| Metrika | Před doplněním | Po doplnění | Změna |
| :--- | :---: | :---: | :---: |
| **Celkem akceptačních kritérií** | 117 | 117 | — |
| **Plně pokryto (`pokryto`)** | **78** | **89** | **+11** |
| **Částečně pokryto (`částečně`)** | 27 | 21 | -6 |
| **Bez testu (`chybí test`)** | 12 | **7** | **-5** |
| **Procento plného pokrytí** | **66,7 %** | **76,1 %** | **+9,4 p.b.** |

### Co bylo doplněno
- Bylo implementováno **21 nových automatizovaných testů** ve 4 souborech pro **US-21 až US-24**, čímž bylo dosaženo **100 % pokrytí všech schválených manuálních Test Casů (131/131 TC)**:
  - `tests/navigation/test_ui_navigation.py` (**US-21** – 6 testů; zároveň doplnil pokrytí náhledových obrázků v `Moje kurzy` u **US-13**)
  - `tests/portal/test_direct_urls_loading_errors.py` (**US-22** – 6 testů, včetně deterministického ověření indikátoru `Loading...` a simulace HTTP 500 přes `page.route`)
  - `tests/auth/test_authenticated_auth_access.py` (**US-23** – 5 testů)
  - `tests/auth/test_session_lifetime.py` (**US-24** – 4 testy: 2 aktivní + 2 skipnuté s důvodem `BLOKOVÁNO`)

---

## 2. Co zůstalo bez testu (`chybí test` – 7 kritérií) a proč

Po doplnění zůstalo bez automatizovaného testu přesně **7 ze 117 kritérií** ve 3 User Stories:

| User Story | Nepokryté kritérium | Důvod, proč zůstalo bez testu |
| :--- | :--- | :--- |
| **US-02** *(Registrace)* | E-mailová adresa musí být v platném formátu (validace formátu při registraci) | V `tests/auth/test_register.py` ani ve schválených manuálních TC pro US-02 (`manual_tests/TC_US-02_registrace.md`) tento scénář nebyl specifikován; nebyl proto součástí dávky chybějících TC (US-21 až US-24). |
| **US-02** *(Registrace)* | Heslo musí splňovat definovaná pravidla (min. délka / síla hesla při registraci) | Stejně jako výše – pro slabé/krátké heslo při registraci neexistuje odpovídající manuální TC v `TC_US-02_registrace.md` (pravidlo projektu vyžaduje striktní 1:1 vazbu na schválené manuální TC). |
| **US-07** *(Ověření e-mailu)* | Po registraci systém odešle na uživatelův e-mail časově omezený ověřovací odkaz | **Technický limit prostředí (mimo rozsah E2E):** Testovací sada nemá napojení na testovací mail server (SMTP / Mailpit / Mailhog) ani přístup do databáze; nelze proto automatizovaně ověřit skutečné odeslání a doručení ověřovacího e-mailu. |
| **US-25** *(Zrušení registrace na kurz)* | Uživatel může zrušit svou registraci na běh kurzu, na který je aktuálně přihlášen | **Funkce v aplikaci neexistuje („past“ ve specifikaci):** Aplikace `testovani.kitner.cz` neobsahuje žádný UI prvek ani backendový endpoint pro zrušení registrace na kurz a pro US-25 neexistují ani schválené manuální TC. |
| **US-25** *(Zrušení registrace na kurz)* | Po potvrzení zrušení registrace je uživatel odebrán ze seznamu přihlášených účastníků | Stejný důvod – neexistující funkce v aplikaci (mimo rozsah). |
| **US-25** *(Zrušení registrace na kurz)* | Uvolněné místo je dostupné pro další zájemce o kurz | Stejný důvod – neexistující funkce v aplikaci (mimo rozsah). |
| **US-25** *(Zrušení registrace na kurz)* | Zrušení registrace je uživateli potvrzeno zobrazením odpovídající zprávy | Stejný důvod – neexistující funkce v aplikaci (mimo rozsah). |

---

## 3. Technické blokace a částečně pokrytá kritéria (doplňující kontext)

- **US-24 (Automatické odhlášení po vypršení 120min platnosti – stav `částečně` / `BLOKOVÁNO`):** Testy `TC-US24-02` a `TC-US24-03` jsou v `tests/auth/test_session_lifetime.py` implementovány, ale označeny `@pytest.mark.skip`. Sdílený server má napevno nastaveno `SESSION_LIFETIME=120 minut` a manuální TC zakazuje umělé mazání cookie – bez testovacího prostředí se zkrácenou serverovou TTL nelze přirozenou expiraci v E2E běhu ověřit.
- **Další částečně pokrytá kritéria (celkem 21):** Většina zbývajících částečně pokrytých kritérií souvisí s chybějícím mail serverem (US-05, US-06, US-07), absencí resetu sdílené DB a jediným lektorským účtem, případně s jemnějšími detaily stávajících testů (US-02, US-03, US-09, US-11, US-12, US-14, US-15, US-17, US-18).
- **Kvalita nových testů (bez oslabení assertů):** Nově doplněné testy pro US-21 až US-23 přísně ověřují specifikaci a na živé aplikaci odhalují reálné defekty (horizontální přetečení na `375×812` a chybějící validaci dne v týdnu v US-21, prázdnou bílou obrazovku na 404/neplatných ID a tichý stav při HTTP 500 v US-22, nepřesměrování přihlášeného uživatele z `/login`, `/register` a `/forgot-password` v US-23).
