# Závěr z úkolu pro lekci 8

Tento dokument shrnuje praktické poznatky z ověřování agentické evidence testů a assertů (`test-assert-tracker`, `docs/tests_assertions_overview.html` a `docs/tests_assertions_data.json`) ve dvou scénářích:
1. Ruční přidání testu přímo v editoru mimo AI agenta.
2. Přidání záměrné nástrahy (špatného testu bez assertů s `time.sleep(5)`) a ověření, zda ji přehled odhalí.

---

## Část 1: Proč se přehled testů neaktualizoval po ručním přidání testu `TC-US02-09`

### 1.1 Popis situace

Do projektu byl **ručně přímo v editoru** přidán nový test pro maskování heslových polí při registraci:
- **Manuální test case:** `[TC-US02-09]` v souboru `manual_tests/TC_US-02_registrace.md`
- **Automatizovaný test:** `test_tc_us02_09_password_fields_masking` v souboru `tests/auth/test_register.py`

Po uložení obou souborů se však dynamický HTML přehled (`docs/tests_assertions_overview.html` a `docs/tests_assertions_data.json`) **automaticky neaktualizoval** a stále zobrazoval původní stav před přidáním testu.

### 1.2 Technické zdůvodnění (příčiny)

Chování není chybou generátoru, ale přímým důsledkem toho, **jak je aktuální agentická automatizace v projektu spouštěna**:

1. **Hook `PostToolUse` reaguje výhradně na nástroje AI agenta**
   - V souboru `.agents/hooks.json` je definován hook `test-assert-tracker-auto-update` navázaný na událost `PostToolUse` s matcherem `write_file|edit_file`.
   - Tento hook spouští skript `.agents/scripts/hook_update_tests_assertions_overview.py` **pouze tehdy, když soubor zapíše nebo upraví AI agent** pomocí svých nástrojů.
   - Při ruční úpravě a uložení souboru uživatelem v editoru (IDE) agent žádný nástroj nevolá, takže událost `PostToolUse` vůbec nenastane.

2. **Subagent `test-assert-tracker` neběží jako trvalý proces na pozadí**
   - Subagent `.agents/agents/test-assert-tracker.md` je podle pravidel v `AGENTS.md` vyvoláván agentem po změnách v `tests/`.
   - Sám o sobě nesleduje změny na souborovém systému provedené mimo konverzaci s agentem.

3. **Auto-refresh v HTML přehledu (10 s) pouze znovu čte již vygenerovaná data**
   - Funkce automatického obnovování v `docs/tests_assertions_overview.html` pouze periodicky načítá existující výstup (`docs/tests_assertions_data.json` / samotné HTML).
   - Prohlížeč z bezpečnostních důvodů nemůže sám spustit Python skript pro přegenerování reportu.

4. **Neběžel `--watch` režim generátoru**
   - Skript `.agents/scripts/generate_tests_assertions_overview.py` obsahuje režim `--watch`, který sleduje změny v `tests/` nezávisle na AI agentovi, ale tento proces nebyl při ruční úpravě spuštěn.

### 1.3 Jak přehled aktualizovat po ručních změnách (doporučení)

- **Jednorázová aktualizace po ruční úpravě:**
  ```powershell
  python .agents/scripts/generate_tests_assertions_overview.py --log-run "Ruční přidání testu TC-US02-09 (maskování hesel)"
  ```
- **Automatická aktualizace při průběžném ručním psaní testů (watch režim):**
  ```powershell
  python .agents/scripts/generate_tests_assertions_overview.py --watch
  ```
- **Dlouhodobé systémové řešení nezávislé na AI agentovi:**
  - Napojit spuštění generátoru na **Git `pre-commit` hook**, případně na akci **Run on Save** přímo v IDE, nebo jej generovat jako artefakt v **CI pipeline** (`.github/workflows/tests.yml`). Tím bude přehled vždy aktuální bez ohledu na to, zda změnu provedl AI agent nebo člověk ručně.

---

## Část 2: Záměrná nástraha – špatný test bez assertů s `time.sleep(5)`

### 2.1 Jaká nástraha byla přidána

Do souboru `tests/auth/test_register.py` (do třídy `TestDemoRegister`) byl na konec přidán záměrně chybný test:
- **Název testu:** `TestDemoRegister::test_trap_no_assertions_and_sleep`
- **Umístění:** `tests/auth/test_register.py` (řádky 245–249)
- **Záměrné vady v testu:**
  1. Neobsahuje **žádný assert** (`0` volání `expect(...)`, `assert` ani `pytest.raises(...)`).
  2. Obsahuje natvrdo zadané čekání **`time.sleep(5)`** (řádek 248).
  3. Nemá přiřazené ID manuálního test casu (`TC-USxx-yy`).

### 2.2 Našel ji přehled?

**Ano – přehled spolehlivě odhalil oba hlavní problémy.**

Po přegenerování přehledu subagentem `test-assert-tracker` (stav: `135` testů, `680` assertů, `total_quality_findings: 2`, záznam v `run.log` ze dne `2026-12-06 12:20:11`) byly v `docs/tests_assertions_overview.html` a `docs/tests_assertions_data.json` zaznamenány tyto dva konkrétní nálezy:

1. **Test bez ověření (0 assertů)**
   - **HTML přehled:** skupina **`Test bez ověření`**, KPI karta *Testy bez ověření* přepnuta do červeného stavu `danger` s hodnotou `1`.
   - **JSON snapshot:** `quality.tests_without_assertions` (`summary.tests_without_assertions: 1`, `summary.total_warnings: 1`).
   - **Detail:** `tests/auth/test_register.py:245`, `test_trap_no_assertions_and_sleep`, důvod: `"Test neobsahuje žádné ověření (0 assertů)"` (zároveň bez `tc_id` a `us_id`).

2. **Natvrdo zadané čekání (`time.sleep(5)`)**
   - **HTML přehled:** skupina **`Natvrdo zadané čekání`**, KPI karta *`time.sleep()` / `wait_for_timeout()`* přepnuta do červeného stavu `danger` s hodnotou `1`.
   - **JSON snapshot:** `quality.hard_waits`.
   - **Detail:** `tests/auth/test_register.py:248`, `test_trap_no_assertions_and_sleep`, typ `"time.sleep"`, kód `"time.sleep(5)"`.

---

## Celkový závěr pro lekci 8

- **Kdy se přehled aktualizuje:** Při úpravách provedených přes AI agenta funguje automatická aktualizace (hook `PostToolUse` + subagent `test-assert-tracker`) okamžitě; při ručních úpravách v editoru je potřeba `--watch` režim, ruční spuštění generátoru nebo Git/CI hook.
- **Spolehlivost detekce chyb kvality:** Statická analýza v generátoru přehledu funguje správně – záměrně vloženou nástrahu (`test_trap_no_assertions_and_sleep`) odhalila ihned jak pro chybějící asserty, tak pro zakázané `time.sleep(5)` a jasně je zvýraznila v KPI kartách i detailním výpisu přehledu.
