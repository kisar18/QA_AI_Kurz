"""Automatizované testy pro US-23: Přístup na přihlášení a registraci při aktivním přihlášení.

Pokrývá test casy:
- [TC-US23-01] Přímý přístup přihlášeného zákazníka na stránku přihlášení (/login)
- [TC-US23-02] Přímý přístup přihlášeného zákazníka na stránku registrace (/register) a obnovy hesla (/forgot-password)
- [TC-US23-03] Odeslání formuláře přihlášení, registrace nebo obnovy hesla během aktivního přihlášení
- [TC-US23-04] Přímý přístup lektora na stránky autentizace při aktivním přihlášení
- [TC-US23-05] Návrat na přihlašovací stránku tlačítkem Zpět (Back) v prohlížeči po přihlášení
"""

import uuid
import pytest
from playwright.sync_api import BrowserContext, Page, expect

from helpers.auth_helpers import login_user
from helpers.step_helpers import step
from pages.courses_page import CoursesPage
from pages.forgot_password_page import ForgotPasswordPage
from pages.login_page import LoginPage
from pages.profile_page import ProfilePage
from pages.register_page import RegisterPage


@pytest.mark.auth
class TestAuthenticatedAuthAccess:
    """Testovací sada pro přístup na autentizační stránky při aktivním přihlášení (US-23)."""

    @pytest.fixture(autouse=True)
    def setup(self, page: Page):
        self.login_page = LoginPage(page)
        self.register_page = RegisterPage(page)
        self.forgot_password_page = ForgotPasswordPage(page)
        self.courses_page = CoursesPage(page)
        self.profile_page = ProfilePage(page)

    def test_tc_us23_01_logged_in_customer_redirected_from_login(
        self, page: Page, registered_user: dict
    ):
        """[TC-US23-01] Přímý přístup přihlášeného zákazníka na stránku přihlášení (/login)."""
        login_user(page, registered_user["email"], registered_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)

        self.login_page.navigate()
        expect(page).to_have_url(self.courses_page.url, timeout=10000)
        expect(self.login_page.login_button).not_to_be_visible()
        expect(self.courses_page.navbar.logout_button).to_be_visible()
        expect(self.courses_page.navbar.my_courses_link).to_be_visible()
        step("Ověřeno přesměrování přihlášeného zákazníka z /login na /courses se zachováním relace")

    def test_tc_us23_02_logged_in_customer_redirected_from_register_and_forgot_password(
        self, page: Page, registered_user: dict
    ):
        """[TC-US23-02] Přímý přístup přihlášeného zákazníka na stránku registrace (/register) a obnovy hesla (/forgot-password)."""
        login_user(page, registered_user["email"], registered_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)

        # 1. /register
        self.register_page.navigate()
        expect(page).to_have_url(self.courses_page.url, timeout=10000)
        expect(self.register_page.register_button).not_to_be_visible()
        expect(self.courses_page.navbar.logout_button).to_be_visible()
        step("Ověřeno přesměrování přihlášeného zákazníka z /register na /courses")

        # 2. /forgot-password
        self.forgot_password_page.navigate()
        expect(page).to_have_url(self.courses_page.url, timeout=10000)
        expect(self.forgot_password_page.submit_button).not_to_be_visible()
        expect(self.courses_page.navbar.logout_button).to_be_visible()
        step("Ověřeno přesměrování přihlášeného zákazníka z /forgot-password na /courses")

    def test_tc_us23_03_submit_auth_forms_in_second_tab_while_logged_in(
        self, context: BrowserContext, page: Page, registered_user: dict, lector_user: dict
    ):
        """[TC-US23-03] Odeslání formuláře přihlášení, registrace nebo obnovy hesla během aktivního přihlášení."""
        # 1. Příprava přednačtených formulářů v druhých záložkách před přihlášením
        tab_login = context.new_page()
        tab_register = context.new_page()
        tab_forgot = context.new_page()

        tab_login_po = LoginPage(tab_login)
        tab_register_po = RegisterPage(tab_register)
        tab_forgot_po = ForgotPasswordPage(tab_forgot)

        tab_login_po.navigate()
        tab_register_po.navigate()
        tab_forgot_po.navigate()

        # 2. Přihlášení jako Zákazník č. 1 v hlavní záložce
        login_user(page, registered_user["email"], registered_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)

        # 3. Odeslání /login v Záložce B s údaji jiného účtu
        tab_login_po.login(lector_user["email"], lector_user["password"])
        expect(tab_login).to_have_url(self.courses_page.url, timeout=10000)
        self.profile_page.navigate()
        expect(self.profile_page.email_input).to_have_value(registered_user["email"])
        step("Ověřeno, že odeslání /login v druhé záložce nezměnilo identitu přihlášeného uživatele")

        # 4. Odeslání /register v druhé záložce s novým unikátním e-mailem
        dup_email = f"duplicitni_{uuid.uuid4().hex[:8]}@example.com"
        tab_register_po.register("Duplicitni Test", dup_email, "Heslo123!", "Heslo123!")
        expect(tab_register).to_have_url(self.courses_page.url, timeout=10000)
        self.profile_page.navigate()
        expect(self.profile_page.email_input).to_have_value(registered_user["email"])

        # 5. Odeslání /forgot-password v druhé záložce
        tab_forgot_po.request_password_reset(registered_user["email"])
        expect(tab_forgot).to_have_url(self.courses_page.url, timeout=10000)
        expect(tab_forgot_po.status_message).not_to_be_visible()
        self.profile_page.navigate()
        expect(self.profile_page.email_input).to_have_value(registered_user["email"])

        # 6. Odhlášení a ověření, že účet z /register nevznikl
        self.courses_page.navigate()
        self.courses_page.navbar.logout()
        self.login_page.navigate()
        self.login_page.login(dup_email, "Heslo123!")
        expect(page).to_have_url(self.login_page.url)
        expect(self.login_page.error_message).to_be_visible()
        step("Ověřeno, že registrace ani reset hesla během aktivní relace nebyly provedeny")

    def test_tc_us23_04_logged_in_lector_redirected_from_auth_pages(
        self, page: Page, lector_user: dict
    ):
        """[TC-US23-04] Přímý přístup lektora na stránky autentizace při aktivním přihlášení."""
        login_user(page, lector_user["email"], lector_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)

        for auth_page in (self.login_page, self.register_page, self.forgot_password_page):
            auth_page.navigate()
            expect(page).to_have_url(self.courses_page.url, timeout=10000)
            expect(self.courses_page.add_course_button).to_be_visible()
            expect(self.courses_page.navbar.logout_button).to_be_visible()
        step("Ověřeno přesměrování lektora z /login, /register a /forgot-password na /courses se zachováním oprávnění")

    def test_tc_us23_05_browser_back_to_login_after_successful_login(
        self, page: Page, registered_user: dict
    ):
        """[TC-US23-05] Návrat na přihlašovací stránku tlačítkem Zpět (Back) v prohlížeči po přihlášení."""
        login_user(page, registered_user["email"], registered_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)

        # Návrat tlačítkem Zpět v prohlížeči
        page.go_back()
        page.wait_for_load_state("networkidle")

        # Přihlášený uživatel musí být přesměrován zpět na /courses a relace musí zůstat aktivní
        expect(page).to_have_url(self.courses_page.url, timeout=10000)
        expect(self.courses_page.navbar.logout_button).to_be_visible()
        step("Ověřeno přesměrování zpět do aplikace po stisku tlačítka Zpět po přihlášení")
