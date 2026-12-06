import time
import uuid
import pytest
from playwright.sync_api import Page, expect
from pages.register_page import RegisterPage
from pages.home_page import HomePage
from helpers.step_helpers import step


class TestDemoRegister:
    """Testovací sada pro ověření funkčnosti registrace dle specifikace US-02."""

    @pytest.fixture(autouse=True)
    def setup(self, page: Page):
        self.register_page = RegisterPage(page)

    def test_tc_us02_01_successful_registration(self, page: Page):
        """[TC-US02-01] Úspěšná registrace nového uživatele a automatické přihlášení."""
        self.register_page.navigate()
        step("Otevřena stránka registrace (/register)")

        # Kontrola přítomnosti všech polí formuláře
        expect(self.register_page.name_input).to_be_visible()
        expect(self.register_page.email_input).to_be_visible()
        expect(self.register_page.password_input).to_be_visible()
        expect(self.register_page.password_again_input).to_be_visible()
        expect(self.register_page.register_button).to_be_visible()
        step("Ověřena přítomnost všech polí registračního formuláře")

        unique_id = uuid.uuid4().hex[:8]
        name = f"User {unique_id}"
        email = f"test_reg_{unique_id}@example.com"
        password = "Password123!"

        self.register_page.register(name, email, password, password)
        step(f"Vyplněn formulář novými údaji (e-mail: {email}) a odeslán")

        expect(page).to_have_url(f"{self.register_page.base_url}/home")
        step("Ověřeno automatické přihlášení a přesměrování na /home (AC-1, AC-7)")

        home_page = HomePage(page)
        expect(home_page.welcome_section).to_contain_text(f"Vítej uživateli {name}!")
        expect(self.register_page.navbar.logout_button).to_be_visible()
        expect(self.register_page.navbar.login_link).not_to_be_visible()
        step(f"Ověřena uvítací zpráva pro uživatele {name}, tlačítko odhlášení a zánik odkazu pro přihlášení")

    def test_tc_us02_02_empty_form_validation(self, page: Page):
        """[TC-US02-02] Validace povinných polí při odeslání prázdného formuláře."""
        self.register_page.navigate()
        step("Otevřena stránka registrace")

        self.register_page.register_button.click()
        step("Kliknuto na tlačítko registrace bez vyplnění údajů")

        expect(page).to_have_url(f"{self.register_page.base_url}/register")
        step("Ověřeno setrvání na stránce /register")

        expect(self.register_page.name_error).to_be_visible()
        expect(self.register_page.name_error).to_contain_text("The name field is required.")
        step("Ověřena chybová hláška pro povinné jméno")

        expect(self.register_page.email_error).to_be_visible()
        expect(self.register_page.email_error).to_contain_text("The email field is required.")
        step("Ověřena chybová hláška pro povinný e-mail")

        expect(self.register_page.password_error).to_be_visible()
        expect(self.register_page.password_error).to_contain_text("The password field is required.")
        step("Ověřena chybová hláška pro povinné heslo")

    def test_tc_us02_03_registration_duplicate_email(self, page: Page, registered_user: dict):
        """[TC-US02-03] Pokus o registraci s již existujícím e-mailem."""
        self.register_page.navigate()
        step("Otevřena stránka registrace")

        self.register_page.register(
            name="Duplicate Tester",
            email=registered_user["email"],
            password="Password123!",
            password_again="Password123!",
        )
        step(f"Odeslán formulář s existujícím e-mailem: {registered_user['email']}")

        expect(page).to_have_url(f"{self.register_page.base_url}/register")
        step("Ověřeno zamítnutí registrace a setrvání na /register")

        expect(self.register_page.email_error).to_be_visible()
        expect(self.register_page.email_error).to_contain_text("The email has already been taken.")
        step("Ověřena chybová hláška 'The email has already been taken.'")

    def test_tc_us02_04_duplicate_email_case_insensitive_and_whitespace(self, page: Page, registered_user: dict):
        """[TC-US02-04] Normalizace e-mailu a case-insensitivity unikátnosti."""
        self.register_page.navigate()
        step("Otevřena stránka registrace")

        raw_email = f"  {registered_user['email'].upper()}  "
        self.register_page.register(
            name="Upper Case Tester",
            email=raw_email,
            password="Password123!",
            password_again="Password123!",
        )
        step(f"Odeslán formulář s e-mailem s mezerami a velkými písmeny: '{raw_email}'")

        expect(page).to_have_url(f"{self.register_page.base_url}/register")
        step("Ověřeno, že registrace byla odmítnuta a stránka zůstává na /register")

        expect(self.register_page.email_error).to_be_visible()
        expect(self.register_page.email_error).to_contain_text("The email has already been taken.")
        step("Ověřeno odmítnutí registrace z důvodu duplicity normalizovaného e-mailu (AC-4)")

    def test_tc_us02_05_password_mismatch(self, page: Page):
        """[TC-US02-05] Neshoda hesla a potvrzení hesla."""
        self.register_page.navigate()
        step("Otevřena stránka registrace")

        self.register_page.register(
            name="Mismatch User",
            email="mismatch_user@example.com",
            password="Password123!",
            password_again="DifferentPassword456!",
        )
        step("Vyplněn formulář s rozdílnými hesly")

        expect(page).to_have_url(f"{self.register_page.base_url}/register")
        step("Ověřeno setrvání na /register")

        expect(self.register_page.password_error).to_be_visible()
        expect(self.register_page.password_error).to_contain_text("The password field confirmation does not match.")
        step("Ověřena chybová hláška 'The password field confirmation does not match.'")

    def test_tc_us02_06_navigation_links(self, page: Page):
        """[TC-US02-06] Ověření navigačních odkazů na stránce registrace."""
        self.register_page.navigate()
        step("Otevřena stránka registrace")

        # 1. Odkaz na přihlášení
        expect(self.register_page.login_link).to_be_visible()
        self.register_page.login_link.click()
        expect(page).to_have_url(f"{self.register_page.base_url}/login")
        step("Ověřen odkaz na přihlášení a úspěšné přesměrování na /login")

        # 2. Odkaz na zapomenuté heslo
        self.register_page.navigate()
        expect(self.register_page.forgot_password_link).to_be_visible()
        self.register_page.forgot_password_link.click()
        expect(page).to_have_url(f"{self.register_page.base_url}/forgot-password")
        step("Ověřen odkaz pro obnovu hesla a přesměrování na /forgot-password")

    def test_tc_us02_07_invalid_email_format(self, page: Page, invalid_emails: list):
        """[TC-US02-07] Validace neplatného formátu e-mailové adresy."""
        invalid_samples = [invalid_emails[0], invalid_emails[2], invalid_emails[5]]

        for invalid_email in invalid_samples:
            self.register_page.navigate()
            self.register_page.register(
                name="Jan Neplatný",
                email=invalid_email,
                password="Password123!",
                password_again="Password123!",
            )
            step(f"Odeslán registrační formulář s neplatným e-mailem: '{invalid_email}'")

            expect(page).to_have_url(f"{self.register_page.base_url}/register")
            expect(self.register_page.email_input).to_have_js_property("validity.valid", False)
            expect(self.register_page.email_input).not_to_have_js_property("validationMessage", "")
            expect(self.register_page.navbar.logout_button).not_to_be_visible()
            step(
                f"Ověřeno odmítnutí neplatného formátu e-mailu '{invalid_email}' "
                "klientskou validací, setrvání na /register a nepřihlášený stav (AC-3, AC-6)"
            )

    def test_tc_us02_08_password_rules_validation(self, page: Page):
        """[TC-US02-08] Validace pravidel pro heslo (minimální délka 8 znaků)."""
        # 1. Negativní a hraniční vstupy pod minimální délkou 8 znaků
        short_passwords = ["123", "Abc123!"]

        for short_password in short_passwords:
            unique_id = uuid.uuid4().hex[:8]
            self.register_page.navigate()
            self.register_page.register(
                name="Jan Heslový",
                email=f"pwd_short_{unique_id}@example.com",
                password=short_password,
                password_again=short_password,
            )
            step(f"Odeslán registrační formulář s krátkým heslem délky {len(short_password)} znaků")

            expect(page).to_have_url(f"{self.register_page.base_url}/register")
            expect(self.register_page.password_error).to_be_visible()
            expect(self.register_page.password_error).to_contain_text(
                "The password field must be at least 8 characters."
            )
            expect(self.register_page.navbar.logout_button).not_to_be_visible()
            step(
                f"Ověřeno odmítnutí hesla délky {len(short_password)} znaků, "
                "zobrazení chyby minimální délky 8 znaků a nepřihlášený stav (AC-5, AC-6)"
            )

        # 2. Hraniční platné heslo délky přesně 8 znaků
        unique_id = uuid.uuid4().hex[:8]
        name = f"Jan Heslový {unique_id}"
        email = f"pwd_min8_{unique_id}@example.com"
        min_valid_password = "Heslo123"

        self.register_page.navigate()
        self.register_page.register(
            name=name,
            email=email,
            password=min_valid_password,
            password_again=min_valid_password,
        )
        step("Odeslán registrační formulář s hraničním 8znakovým heslem")

        expect(page).to_have_url(f"{self.register_page.base_url}/home")
        home_page = HomePage(page)
        expect(home_page.welcome_section).to_contain_text(f"Vítej uživateli {name}!")
        expect(self.register_page.navbar.logout_button).to_be_visible()
        expect(self.register_page.navbar.login_link).not_to_be_visible()
        step("Ověřena úspěšná registrace a automatické přihlášení s minimálním 8znakovým heslem (AC-5)")


    def test_tc_us02_09_password_fields_masking(self, page: Page):
        """[TC-US02-09] Maskování zadaného hesla a potvrzení hesla v registračním formuláři."""
        self.register_page.navigate()
        step("Otevřena stránka registrace (/register)")

        test_password = "MojeTajneHeslo123!"

        # Ověření viditelnosti a maskování pole Heslo
        expect(self.register_page.password_input).to_be_visible()
        expect(self.register_page.password_input).to_have_attribute("type", "password")
        self.register_page.password_input.fill(test_password)
        expect(self.register_page.password_input).to_have_value(test_password)
        expect(self.register_page.password_input).to_have_attribute("type", "password")
        step("Ověřeno maskování pole Heslo (type='password') před i po zadání hodnoty")

        # Ověření viditelnosti a maskování pole Potvrzení hesla
        expect(self.register_page.password_again_input).to_be_visible()
        expect(self.register_page.password_again_input).to_have_attribute("type", "password")
        self.register_page.password_again_input.fill(test_password)
        expect(self.register_page.password_again_input).to_have_value(test_password)
        expect(self.register_page.password_again_input).to_have_attribute("type", "password")
        step("Ověřeno maskování pole Potvrzení hesla (type='password') před i po zadání hodnoty")

    def test_trap_no_assertions_and_sleep(self, page: Page):
        """Záměrná nástraha (Lekce 8): špatný test bez assertů s time.sleep(5)."""
        self.register_page.navigate()
        time.sleep(5)
        step("Nástraha: stránka registrace otevřena a čekalo se 5 s bez jakéhokoli ověření")
