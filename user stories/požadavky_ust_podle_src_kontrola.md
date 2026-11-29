# Specifikace požadavků (User Stories)

Tento dokument obsahuje ucelenou specifikaci požadavků z pohledu koncových uživatelů portálu. Akceptační kritéria jsou formulována ve standardním agilním byznysovém formátu zaměřeném výhradně na uživatelské chování, byznys pravidla a podmínky převzetí bez technických detailů implementace.

---

## 1. Uživatelské role v aplikaci

Aplikace funguje jako webový portál pro vzdělávání a správu kurzů s rozdělením uživatelů do tří rolí:
- **Návštěvník (Guest):** Nepřihlášený uživatel. Má přístup k úvodnímu rozcestníku, katalogu kurzů, detailu kurzu a formulářům pro registraci, přihlášení a obnovu hesla.
- **Zákazník (Customer):** Běžný uživatel se zákaznickým účtem. Může se nezávazně zapisovat na volné běhy kurzů, prohlížet přehled svých zapsaných kurzů a spravovat svůj profil.
- **Lektor (Lector):** Uživatel s lektorským oprávněním. Může vytvářet nové kurzy, vypisovat k nim nové termíny (běhy) a prohlížet seznam zapsaných studentů u jednotlivých běhů.

---

## 2. Přehledová mapa User Stories

```mermaid
mindmap
  root((Portál Kitner - Požadavky))
    Modul 0: Rozcestník
      US-01 Úvodní navigační rozcestník testovacích aplikací
    Modul 1: Autentizace a sezení
      US-02 Registrace zákaznického účtu
      US-03 Přihlášení do aplikace
      US-04 Bezpečné odhlášení ze systému
      US-05 Žádost o obnovu hesla
      US-06 Nastavení nového hesla přes odkaz
      US-07 Ověření e-mailové adresy
      US-08 Ochrana proti opakovaným chybným přihlášením
    Modul 2: Katalog a detail kurzů
      US-09 Prohlížení katalogu kurzů
      US-10 Detail kurzu a vypsané termíny
      US-11 Indikace a zamezení zápisu při naplněné kapacitě
    Modul 3: Zápis a Moje kurzy (Zákazník)
      US-12 Nezávazná registrace na běh kurzu
      US-13 Přehled mých zapsaných kurzů
    Modul 4: Správa kurzů a běhů (Lektor)
      US-14 Vytvoření nového kurzu lektorem
      US-15 Vypsání nového termínu kurzu
      US-16 Zobrazení seznamu přihlášených účastníků
    Modul 5: Profil a domovská nástěnka
      US-17 Domovská uvítací nástěnka po přihlášení
      US-18 Správa a editace uživatelského profilu
    Modul 6: Bezpečnost a oprávnění
      US-19 Přístup a oprávnění podle uživatelské role
      US-20 Ochrana formulářů a integrity přihlášení
    Modul 7: Navigace, rozhraní a chování sezení
      US-21 Doplňkové navigační a UI prvky aplikace
      US-22 Přímé otevírání stránek, načítání a chybové stavy
      US-23 Přístup na přihlášení a registraci při aktivním přihlášení
      US-24 Doba platnosti přihlášení
      US-25 Zrušení registrace na běh kurzu
```

---

## 3. Detailní specifikace User Stories

---

### Modul 0: Úvodní navigační rozcestník

#### US-01: Úvodní navigační rozcestník testovacích aplikací
- **Jako:** Návštěvník portálu
- **Chci:** Mít na úvodní stránce portálu k dispozici přehledný rozcestník s odkazy na jednotlivé testovací aplikace a kurzy
- **Abych:** Se mohl snadno zorientovat a přejít do požadované sekce
- **Akceptační kritéria:**
  - Úvodní stránka přehledně zobrazuje seznam dostupných testovacích nástrojů a aplikací portálu.
  - Seznam obsahuje funkční odkazy na testovací moduly: Kalkulačka, Testovací login, NextDate a Registrace na kurz (včetně výpisu).
  - Stránka obsahuje výrazný odkaz pro vstup do aplikace kurzů (*„Demo-login“*), který návštěvníka nasměruje přímo do katalogu kurzů.

---

### Modul 1: Autentizace a správa uživatelského sezení

#### US-02: Registrace zákaznického účtu s automatickým přihlášením
- **Jako:** Nový zájemce o vzdělávání
- **Chci:** Zaregistrovat si nový uživatelský účet zadáním svého jména, e-mailu a hesla s potvrzením
- **Abych:** Získal zákaznický přístup a mohl se přihlašovat na vypsané kurzy
- **Akceptační kritéria:**
  - Registrační formulář obsahuje pole pro jméno, e-mail, heslo a potvrzení hesla.
  - Všechna formulářová pole jsou povinná.
  - E-mailová adresa musí být v platném formátu a v systému unikátní (nelze registrovat již existující e-mail).
  - Systém automaticky odstraní mezery před a za zadaným e-mailem a při ověřování unikátnosti nerozlišuje velikost písmen.
  - Heslo musí splňovat definovaná pravidla a musí se přesně shodovat s potvrzovacím polem.
  - V případě neplatně vyplněných údajů zůstává uživatel na formuláři a pod příslušnými poli se zobrazí srozumitelná chybová hlášení.
  - Po úspěšné registraci je uživateli automaticky přiřazena role zákazníka, je rovnou přihlášen do systému a přesměrován na domovskou stránku.
  - Na stránce registrace je k dispozici přímý odkaz pro přihlášení již existujících uživatelů a odkaz pro obnovu zapomenutého hesla.

#### US-03: Přihlášení do aplikace
- **Jako:** Registrovaný uživatel (zákazník nebo lektor)
- **Chci:** Zadat svůj e-mail a heslo na přihlašovací stránce
- **Abych:** Získal přístup ke všem funkcím a oprávněním příslušejícím mé roli
- **Akceptační kritéria:**
  - Přihlašovací formulář obsahuje pole pro e-mail a heslo.
  - Obě pole jsou povinná – při odeslání prázdného formuláře je uživatel upozorněn na chybějící údaje.
  - U zadaného e-mailu nezáleží na velikosti písmen a systém automaticky odstraní mezery před a za adresou.
  - Při zadání neexistujícího e-mailu nebo chybného hesla systém přístup odmítne a zobrazí jednotnou chybovou zprávu o neplatných údajích (aby nešlo odhadnout, zda je e-mail v systému registrován).
  - Po úspěšném ověření údajů je uživatel přihlášen a přesměrován do systému na domovskou stránku.
  - Horní navigace se okamžitě přizpůsobí přihlášenému stavu: skryje se volba pro přihlášení a zpřístupní se privátní sekce (přehled kurzů, moje kurzy, domovská stránka, profil, odhlášení).
  - Formulář podporuje ovládání z klávesnice: přechod mezi prvky klávesou `Tab` (E-mail ➔ Heslo ➔ Přihlásit) a odeslání stiskem klávesy `Enter`.

#### US-04: Bezpečné odhlášení ze systému
- **Jako:** Přihlášený uživatel
- **Chci:** Mít v horní navigaci trvale dostupnou možnost se odhlásit
- **Abych:** Bezpečně ukončil své přihlášení a zabránil neoprávněnému přístupu k mému účtu
- **Akceptační kritéria:**
  - Tlačítko pro odhlášení je pro přihlášeného uživatele trvale viditelné v horní navigační liště.
  - Kliknutím na odhlášení dojde k okamžitému ukončení uživatelského přihlášení.
  - Uživatel je přesměrován na výchozí veřejnou stránku a v navigaci se opět zobrazí volba pro přihlášení.
  - Po odhlášení již nelze přistupovat k privátním funkcím ani k profilu uživatele.

#### US-05: Žádost o obnovu zapomenutého hesla
- **Jako:** Uživatel, který zapomněl své heslo
- **Chci:** Zadat svůj e-mail na stránce obnovy hesla a požádat o resetovací odkaz
- **Abych:** Mohl bezpečně nastavit nové heslo ke svému účtu
- **Akceptační kritéria:**
  - Formulář obsahuje pole pro e-mail a odesílací tlačítko.
  - Pole je povinné a ověřuje se platný formát e-mailové adresy.
  - Pokud e-mail není zadán nebo má chybný formát, formulář zobrazí chybové hlášení.
  - Po odeslání platné žádosti systém vygeneruje časově omezený odkaz pro obnovu hesla a v rozhraní zobrazí potvrzení o odeslání požadavku.

#### US-06: Dokončení změny hesla pomocí odkazu
- **Jako:** Uživatel s platným odkazem pro obnovu hesla
- **Chci:** Zadat nové heslo a jeho potvrzení
- **Abych:** Nahradil zapomenuté heslo novým a mohl se přihlásit
- **Akceptační kritéria:**
  - Stránka ověří platnost odkazu pro obnovu hesla.
  - Formulář vyžaduje zadání nového hesla a jeho kontrolní potvrzení.
  - Heslo musí splňovat bezpečnostní pravidla a obě zadaná pole se musí shodovat.
  - Po úspěšném uložení nového hesla systém zobrazí potvrzovací zprávu a nabídne přímý odkaz pro přihlášení novými údaji.
  - V případě neplatného nebo vypršeného odkazu je uživatel informován o neplatnosti požadavku.

#### US-07: Ověření e-mailové adresy
- **Jako:** Registrovaný uživatel
- **Chci:** Ověřit vlastnictví své e-mailové adresy potvrzovacím odkazem a mít možnost si odkaz vyžádat znovu
- **Abych:** Měl potvrzený účet svázaný se svou skutečnou e-mailovou schránkou
- **Akceptační kritéria:**
  - Po registraci systém odešle na uživatelův e-mail časově omezený ověřovací odkaz.
  - Otevření platného odkazu označí e-mail uživatele za ověřený a uživatel je informován o úspěšném dokončení ověření.
  - Pokus o ověření s pozměněným nebo vypršeným odkazem je systémem zamítnut.
  - Uživatel má možnost z aplikace požádat o opětovné zaslání nového ověřovacího odkazu, pokud původní neobdržel nebo vypršel.
  - Opakované zasílání ověřovacího e-mailu je omezeno časovým intervalem, aby nedocházelo ke zneužití.

#### US-08: Ochrana účtu proti opakovaným chybným pokusům o přihlášení
- **Jako:** Uživatel portálu
- **Chci:** Aby systém po několika neúspěšných pokusech o přihlášení dočasně zablokoval další pokusy
- **Abych:** Měl svůj účet chráněný před hádáním hesla cizí osobou
- **Akceptační kritéria:**
  - Systém sleduje počet po sobě jdoucích neúspěšných pokusů o přihlášení k danému účtu.
  - Uživatel má povolen limit maximálně 5 neúspěšných pokusů.
  - Při překročení tohoto limitu dojde k dočasnému zablokování dalších pokusů a systém uživateli oznámí, jak dlouho musí vyčkat.
  - Po úspěšném přihlášení se počítadlo neúspěšných pokusů automaticky vynuluje.

---

### Modul 2: Katalog a detail kurzů

#### US-09: Prohlížení katalogu kurzů
- **Jako:** Návštěvník nebo registrovaný uživatel
- **Chci:** Zobrazit přehledný katalog všech nabízených kurzů
- **Abych:** Měl přehled o dostupných vzdělávacích tématech, cenách a kapacitách
- **Akceptační kritéria:**
  - Stránka katalogu přehledně zobrazuje seznam všech aktuálně nabízených kurzů.
  - U každého kurzu je zobrazen název, stručný popis, maximální kapacita účastníků a cena zaokrouhlená na celé koruny.
  - Má-li kurz nahrán grafický náhled, zobrazí se u karty kurzu; v opačném případě se zobrazí výchozí zástupný obrázek.
  - Z každé karty kurzu je možné přejít na podrobný detail vybraného kurzu.
  - Pokud si katalog prohlíží nepřihlášený návštěvník, pod nabídkou kurzů se zobrazí výzva k registraci s přímým odkazem.

#### US-10: Zobrazení detailu kurzu a vypsaných termínů
- **Jako:** Zájemce o konkrétní kurz
- **Chci:** Zobrazit podrobné informace o vybraném kurzu a seznam všech jeho vypsaných termínů
- **Abych:** Zjistil přesná data konání a aktuální obsazenost jednotlivých běhů
- **Akceptační kritéria:**
  - Detail kurzu zobrazuje kompletní název kurzu, podrobný obsahový popis, náhledový obrázek a cenu kurzu.
  - Stránka obsahuje sekci se seznamem všech vypsaných termínů (běhů) daného kurzu.
  - U každého termínu je zobrazeno datum zahájení, datum ukončení a aktuální poměr obsazenosti vůči celkové kapacitě (např. *3/12*).
  - Nepřihlášeným návštěvníkům se na konci stránky zobrazí výzva k vytvoření účtu.

#### US-11: Vizuální indikace a zamezení zápisu při naplněné kapacitě
- **Jako:** Zákazník vybírající si termín kurzu
- **Chci:** Mít možnost se přihlásit pouze na termíny, které mají volná místa
- **Abych:** Se nepokoušel registrovat na již plně obsazené běhy
- **Akceptační kritéria:**
  - Tlačítko pro nezávaznou registraci se přihlášenému zákazníkovi zobrazuje pouze u běhů, které mají volnou kapacitu.
  - Kliknutí na registraci přesměruje zákazníka do přihlašovacího formuláře daného běhu.
  - Pokud je kapacita běhu zcela naplněna, možnost registrace se nenabízí a termín je označen jako plně obsazený.

---

### Modul 3: Zápis na kurz a Moje kurzy (Role: Zákazník)

#### US-12: Nezávazná registrace na běh kurzu
- **Jako:** Přihlášený zákazník
- **Chci:** Dokončit nezávaznou registraci na zvolený termín kurzu zadáním svého IČO a telefonního čísla
- **Abych:** Si zarezervoval místo a předal organizátorovi kontaktní a fakturační údaje
- **Akceptační kritéria:**
  - Registrační formulář obsahuje pole pro IČO, telefonní číslo a potvrzovací tlačítko.
  - Telefonní číslo je povinné a musí obsahovat alespoň 9 číslic.
  - Pokud uživatel zadá IČO, systém ověří jeho platnost (platné 8místné IČO).
  - V případě neplatného telefonu nebo IČO je uživatel upozorněn chybovou hláškou u daného pole a formulář se neodešle.
  - Zápis na kurz je povolen výhradně uživatelům v roli zákazníka.
  - Zadané IČO a telefon se automaticky uloží do profilu uživatele a uživatel je přihlášen na vybraný běh kurzu.
  - Po úspěšném zápisu obdrží zákazník potvrzení o registraci a je přesměrován do sekce svých zapsaných kurzů.

#### US-13: Přehled mých zapsaných kurzů
- **Jako:** Přihlášený zákazník
- **Chci:** Mít k dispozici přehled všech kurzů a termínů, na které jsem se zapsal
- **Abych:** Měl stálou kontrolu nad svými termíny a místem konání výuky
- **Akceptační kritéria:**
  - Sekce *„Moje kurzy“* je přístupná z navigace pro přihlášeného zákazníka.
  - Přehled zobrazuje všechny kurzy, na které je uživatel zapsán.
  - U každého zapsaného kurzu se zobrazují klíčové organizační informace:
    - Název, popis, náhledový obrázek a cena kurzu
    - Datum první a poslední lekce
    - Den v týdnu a čas konání lekcí
    - Místo konání nebo forma výuky (např. prezenční adresa či online)
  - Z každého kurzu v přehledu je možné přejít na detail daného kurzu.

---

### Modul 4: Správa kurzů a výuky (Role: Lektor)

#### US-14: Vytvoření nového kurzu
- **Jako:** Přihlášený lektor
- **Chci:** Zadat do systému nový kurz včetně parametrů a náhledového obrázku
- **Abych:** Zveřejnil novou vzdělávací nabídku v katalogu pro studenty
- **Akceptační kritéria:**
  - Možnost vytvořit nový kurz je dostupná výhradně uživatelům s rolí lektora.
  - Formulář vyžaduje vyplnění názvu kurzu, popisu, celkové kapacity a ceny.
  - Kapacita musí být kladné celé číslo a cena číselná hodnota.
  - Formulář umožňuje nahrát grafický soubor náhledu.
  - Systém kontroluje správný širokoúhlý poměr stran nahrávaného obrázku (přibližně 16:9); nevyhovující obrázek je odmítnut s výzvou k výběru vhodného obrázku.
  - Po úspěšném uložení je nový kurz zařazen do katalogu a lektor je přesměrován do přehledu kurzů.

#### US-15: Vypsání nového běhu (termínu) kurzu
- **Jako:** Přihlášený lektor
- **Chci:** K existujícímu kurzu otevřít nový termín konání s přesným rozvrhem
- **Abych:** Umožnil zájemcům hlásit se na konkrétní termín
- **Akceptační kritéria:**
  - Volba pro vypsání nového termínu je dostupná pouze lektorům u jednotlivých karet kurzů.
  - Formulář vyžaduje zadání data zahájení, data ukončení, dne konání v týdnu, času lekce a místa či formy výuky.
  - Všechna pole termínu jsou povinná.
  - Nový termín se automaticky přiřadí k danému kurzu a propojí se s lektorem, který jej vypsal.
  - Po uložení je lektor přesměrován na detail kurzu, kde je nový termín ihned viditelný.

#### US-16: Zobrazení seznamu přihlášených účastníků pro lektora
- **Jako:** Přihlášený lektor
- **Chci:** Zobrazit přehled všech studentů přihlášených na konkrétní běh kurzu
- **Abych:** Měl k dispozici jejich kontaktní a fakturační údaje pro organizaci docházky a komunikaci
- **Akceptační kritéria:**
  - Možnost zobrazit účastníky běhu je dostupná pouze přihlášeným lektorům z detailu kurzu.
  - Seznam přehledně v tabulce zobrazuje: jméno a příjmení, e-mail, telefon a IČO každého zapsaného studenta.
  - Pokud student IČO nevyplnil, zobrazí se zástupná hodnota *„Neuvedeno“*.
  - Běžní zákazníci ani nepřihlášení návštěvníci nemají k seznamu účastníků přístup.

---

### Modul 5: Uživatelský profil a domovská nástěnka

#### US-17: Domovská uvítací nástěnka po přihlášení
- **Jako:** Přihlášený uživatel
- **Chci:** Být po úspěšném přihlášení přesměrován na domovskou nástěnku
- **Abych:** Obdržel personalizované uvítání potvrzující mou identitu v systému
- **Akceptační kritéria:**
  - Po přihlášení se uživateli zobrazí uvítací zpráva obsahující jeho jméno.
  - Domovská stránka je přihlášenému uživateli trvale dostupná z horní navigace pod volbou *„Domů“*.

#### US-18: Zobrazení a aktualizace uživatelského profilu
- **Jako:** Přihlášený uživatel
- **Chci:** Prohlížet a upravovat své osobní, kontaktní a fakturační údaje
- **Abych:** Udržoval své kontakty a firemní údaje aktuální
- **Akceptační kritéria:**
  - Formulář profilu předvyplní stávající data uživatele: jméno, e-mail, IČO a telefon.
  - Jméno a e-mail jsou povinná pole; e-mail musí mít platný formát a nesmí být obsazen jiným uživatelem.
  - IČO a telefon slouží jako doplňkové fakturační údaje.
  - Pokud je IČO vyplněno, systém ověří jeho platnost.
  - Pokud je telefon vyplněn, ověřuje se platný formát telefonního čísla.
  - Po úspěšném uložení formuláře je uživatel informován o provedené aktualizaci a přesměrován na domovskou stránku.

---

### Modul 6: Bezpečnost a oprávnění

#### US-19: Přístup a oprávnění podle uživatelské role
- **Jako:** Uživatel portálu
- **Chci:** Aby byly jednotlivé sekce a akce přístupné výhradně podle mé role a stavu přihlášení
- **Abych:** Měl jistotu, že k mým údajům ani ke správě kurzů nemají přístup neoprávněné osoby
- **Akceptační kritéria:**
  - Nepřihlášenému návštěvníkovi je přístupný pouze úvodní rozcestník, katalog kurzů, detail kurzu a formuláře pro přihlášení, registraci a obnovu hesla.
  - Privátní akce (zápis na termín, přehled mých kurzů, úprava profilu, správa kurzů) vyžadují přihlášení; nepřihlášený uživatel je na privátních stránkách přesměrován na katalog kurzů.
  - Lektorské akce (vytvoření kurzu, vypsání termínu, zobrazení seznamu účastníků) jsou dostupné výhradně lektorům; zákazníkům je přístup odmítnut.
  - Zápis na běhy kurzů je vyhrazen pouze zákazníkům; lektor se na kurz zapisovat nemůže.
  - Interní údržbové funkce systému nesmí být běžným uživatelům ani návštěvníkům přístupné.

#### US-20: Ochrana formulářů a integrity přihlášení
- **Jako:** Uživatel aplikace
- **Chci:** Aby bylo odesílání mých formulářů a moje přihlášení chráněno proti zneužití z cizích stránek
- **Abych:** Měl jistotu, že nikdo nemůže mým jménem provádět nechtěné akce v aplikaci
- **Akceptační kritéria:**
  - Veškeré formuláře odesílané uživatelem jsou chráněny proti podvržení z jiných webových stránek.
  - Neautorizované nebo podvržené pokusy o odeslání formuláře jsou systémem automaticky odmítnuty.
  - Při každém přihlášení a odhlášení systém zahájí nové bezpečné přihlášení, aby nebylo možné zneužít předchozí relaci.

---

### Modul 7: Navigace, rozhraní a chování sezení

#### US-21: Doplňkové navigační a UI prvky aplikace
- **Jako:** Uživatel portálu (návštěvník, zákazník i lektor)
- **Chci:** Mít v celé aplikaci přehlednou navigaci, křížové odkazy a srozumitelné vstupní prvky formulářů
- **Abych:** Se snadno orientoval a rychle se dostal na potřebné stránky
- **Akceptační kritéria:**
  - Horní navigační lišta obsahuje pro nepřihlášeného i přihlášeného uživatele odkaz *„Kitner“* vedoucí na externí web `https://kitner.cz/`.
  - Přihlašovací stránka nabízí přímý odkaz na registraci nového účtu (*„Zaregistrujte se zde“*) a odkaz na obnovu zapomenutého hesla (*„Zapomněli jste heslo?“*).
  - V přehledu *„Moje kurzy“* se u každého kurzu zobrazuje jeho náhledový obrázek (případně výchozí zástupný obrázek).
  - Při vypsání nového běhu kurzu vybírá lektor den konání z pevného seznamu dnů v týdnu (*Pondělí* až *Neděle*) a datum i čas zadává přes výběr data a času.
  - Stránky aplikace zobrazují v záložce prohlížeče jednotný titulek *„Testování“* a přizpůsobují zobrazení horní navigace šířce obrazovky.

#### US-22: Přímé otevírání stránek, indikace načítání a chybové stavy
- **Jako:** Uživatel webové aplikace
- **Chci:** Mít možnost otevřít nebo obnovit jakoukoli stránku přímo přes její adresu, vidět stav načítání a dostat jasnou odezvu při chybě
- **Abych:** Věděl, co se v aplikaci děje, a nezůstával na prázdné nebo rozbité obrazovce
- **Akceptační kritéria:**
  - Přímé otevření odkazu nebo obnovení libovolné podstránky v prohlížeči načte aplikaci korektně bez chyby.
  - Během načítání dat (katalog kurzů, detail kurzu, moje kurzy, seznam účastníků, uživatelský profil) aplikace uživateli zobrazuje indikátor načítání (*„Loading...“*).
  - Při zadání neexistující adresy, otevření neexistujícího kurzu nebo při dočasném selhání načtení dat se aplikace nerozbije a poskytne uživateli srozumitelný stav.

#### US-23: Přístup na přihlášení a registraci při aktivním přihlášení
- **Jako:** Již přihlášený uživatel
- **Chci:** Aby systém rozumně reagoval, pokud otevřu stránku pro přihlášení, registraci nebo obnovu hesla během aktivního přihlášení
- **Abych:** Nemohl omylem provést duplicitní přihlášení nebo registraci, když už jsem přihlášený
- **Akceptační kritéria:**
  - Pokud již přihlášený uživatel odešle formulář přihlášení, registrace nebo obnovy hesla, systém akci neprovede a vrátí jej zpět do aplikace.
  - Chování stránek přihlášení, registrace a obnovy hesla je pro již přihlášeného uživatele jednoznačně definované.

#### US-24: Doba platnosti přihlášení
- **Jako:** Přihlášený uživatel
- **Chci:** Aby moje přihlášení zůstalo aktivní po rozumnou dobu používání a po delší nečinnosti bylo ukončeno
- **Abych:** Nemusel se při běžné práci opakovaně přihlašovat, ale zároveň zůstal můj účet chráněný při delší neaktivitě
- **Akceptační kritéria:**
  - Přihlášení uživatele zůstává aktivní po výchozí dobu 120 minut.
  - Po vypršení platnosti přihlášení je uživatel odhlášen a pro pokračování v privátních sekcích se musí znovu přihlásit.

US-25: Zrušení registrace na běh kurzu
- **Jako:**: Přihlášený uživatel
- **Chci:**: Mít možnost zrušit svou registraci na běh kurzu
- **Abych:**: Mohl svou účast zrušit, pokud se kurzu nemohu zúčastnit, a uvolnit tak místo pro další zájemce
- **Akceptační kritéria:**:
  - Uživatel může zrušit svou registraci na běh kurzu, na který je aktuálně přihlášen.
  - Po potvrzení zrušení registrace je uživatel odebrán ze seznamu přihlášených účastníků.
  - Uvolněné místo je dostupné pro další zájemce o kurz.
  - Zrušení registrace je uživateli potvrzeno zobrazením odpovídající zprávy.