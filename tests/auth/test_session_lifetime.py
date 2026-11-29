"""Automatizované testy pro US-24: Doba platnosti přihlášení.

Pokrývá test casy:
- [TC-US24-01] Zachování aktivního přihlášení po výchozí dobu platnosti 120 minut
- [TC-US24-02] Automatické odhlášení po vypršení platnosti přihlášení a úspěšné opětovné přihlášení (BLOKOVÁNO – vyžaduje serverovou TTL < 120 min)
- [TC-US24-03] Odeslání formuláře a lektorská akce v privátní sekci po vypršení platnosti přihlášení (BLOKOVÁNO – vyžaduje serverovou TTL < 120 min)
- [TC-US24-04] Prodloužení platnosti přihlášení při běžné aktivitě uživatele před vypršením limitu
"""

import re
import time
import uuid
import pytest
from playwright.sync_api import BrowserContext, Page, expect

from helpers.auth_helpers import login_user, register_user
from helpers.step_helpers import step
from pages.course_create_page import CourseCreatePage
from pages.courses_page import CoursesPage
from pages.home_page import HomePage
from pages.login_page import LoginPage
from pages.my_courses_page import MyCoursesPage
from pages.profile_page import ProfilePage
from pages.students_list_page import StudentsListPage


@pytest.mark.auth
class TestSessionLifetime:
    """Testovací sada pro dobu platnosti přihlášení a obnovování session cookie (US-24)."""

    EXPECTED_TTL_MINUTES = 120
    TTL_TOLERANCE_MINUTES = 2.0

    @pytest.fixture(autouse=True)
    def setup(self, page: Page):
        self.login_page = LoginPage(page)
        self.courses_page = CoursesPage(page)
        self.profile_page = ProfilePage(page)
        self.my_courses_page = MyCoursesPage(page)
        self.home_page = HomePage(page)
        self.course_create_page = CourseCreatePage(page)
        self.students_page = StudentsListPage(page)

    @staticmethod
    def _get_cookie_map(context: BrowserContext) -> dict:
        """Vrátí mapu názvů cookies na jejich objekty z aktuálního kontextu."""
        return {cookie["name"]: cookie for cookie in context.cookies()}

    def _register_and_login_fresh_user(self, page: Page) -> dict:
        """Vytvoří izolovaný testovací účet a přihlásí jej (prevence rate-limitu při opakovaných bězích)."""
        suffix = uuid.uuid4().hex[:8]
        user = {
            "name": f"Session Tester {suffix}",
            "email": f"session_{suffix}@example.com",
            "password": "Password123!",
        }
        register_user(page, user["name"], user["email"], user["password"])
        expect(page).to_have_url(re.compile(r".*/home|.*/courses"), timeout=10000)
        self.home_page.navbar.logout()
        login_user(page, user["email"], user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)
        return user

    def test_tc_us24_01_session_cookie_default_lifetime_120_minutes(
        self, context: BrowserContext, page: Page
    ):
        """[TC-US24-01] Zachování aktivního přihlášení po výchozí dobu platnosti 120 minut."""
        self._register_and_login_fresh_user(page)
        now_ts = time.time()

        cookies = self._get_cookie_map(context)
        assert "laravel_session" in cookies, f"Chybí session cookie 'laravel_session': {list(cookies.keys())}"
        assert "XSRF-TOKEN" in cookies, f"Chybí cookie 'XSRF-TOKEN': {list(cookies.keys())}"

        session_ttl_min = (cookies["laravel_session"]["expires"] - now_ts) / 60.0
        xsrf_ttl_min = (cookies["XSRF-TOKEN"]["expires"] - now_ts) / 60.0

        assert abs(session_ttl_min - self.EXPECTED_TTL_MINUTES) <= self.TTL_TOLERANCE_MINUTES, (
            f"Očekávaná platnost laravel_session je {self.EXPECTED_TTL_MINUTES} min "
            f"(±{self.TTL_TOLERANCE_MINUTES} min), ale zjištěno: {session_ttl_min:.2f} min"
        )
        assert abs(xsrf_ttl_min - self.EXPECTED_TTL_MINUTES) <= self.TTL_TOLERANCE_MINUTES, (
            f"Očekávaná platnost XSRF-TOKEN je {self.EXPECTED_TTL_MINUTES} min "
            f"(±{self.TTL_TOLERANCE_MINUTES} min), ale zjištěno: {xsrf_ttl_min:.2f} min"
        )
        assert cookies["laravel_session"]["httpOnly"] is True, "Session cookie musí mít příznak HttpOnly"
        step(f"Ověřena výchozí platnost session cookie: {session_ttl_min:.2f} minut (HttpOnly=True)")

        # Ověření přístupu do privátních sekcí v rámci platného přihlášení
        self.profile_page.navigate()
        expect(page).to_have_url(self.profile_page.url)
        expect(self.profile_page.heading).to_be_visible()

        self.my_courses_page.navigate()
        expect(page).to_have_url(self.my_courses_page.url)
        expect(self.my_courses_page.courses_section).to_be_visible()

        self.home_page.navigate()
        expect(page).to_have_url(self.home_page.url)
        expect(self.home_page.welcome_section).to_be_visible()
        step("Ověřen plný přístup do privátních sekcí /profile, /my-courses a /home v rámci aktivní relace")

    @pytest.mark.skip(
        reason=(
            "BLOKOVÁNO: Vyžaduje testovací prostředí se zkrácenou serverovou TTL relace "
            "(produkční/testovací server má napevno SESSION_LIFETIME=120 minut a TC zakazuje mazání cookie)."
        )
    )
    def test_tc_us24_02_auto_logout_after_session_expiration_and_relogin(
        self, page: Page, registered_user: dict
    ):
        """[TC-US24-02] Automatické odhlášení po vypršení platnosti přihlášení a úspěšné opětovné přihlášení."""
        login_user(page, registered_user["email"], registered_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)
        self.profile_page.navigate()
        expect(self.profile_page.heading).to_be_visible()

        # Po serverové expiraci relace (> 120 min) musí obnova /profile i /my-courses přesměrovat na /courses
        self.profile_page.reload_and_wait()
        expect(page).to_have_url(self.courses_page.url)
        expect(self.courses_page.navbar.login_link).to_be_visible()

        self.my_courses_page.navigate()
        expect(page).to_have_url(self.courses_page.url)
        expect(self.courses_page.navbar.login_link).to_be_visible()

        # Opětovné čisté přihlášení a obnovení přístupu na /profile i /my-courses
        login_user(page, registered_user["email"], registered_user["password"])
        self.profile_page.navigate()
        expect(self.profile_page.heading).to_be_visible()
        self.my_courses_page.navigate()
        expect(self.my_courses_page.courses_section).to_be_visible()
        step("Ověřeno odhlášení po expiraci relace a čisté opětovné přihlášení")

    @pytest.mark.skip(
        reason=(
            "BLOKOVÁNO: Vyžaduje testovací prostředí se zkrácenou serverovou TTL relace "
            "(server má napevno SESSION_LIFETIME=120 minut bez možnosti přirozené expirace v E2E běhu)."
        )
    )
    def test_tc_us24_03_private_form_submission_rejected_after_session_expiration(
        self, page: Page, registered_user: dict, lector_user: dict
    ):
        """[TC-US24-03] Odeslání formuláře a lektorská akce v privátní sekci po vypršení platnosti přihlášení."""
        login_user(page, registered_user["email"], registered_user["password"])
        self.profile_page.navigate()
        expect(self.profile_page.heading).to_be_visible()
        original_phone = self.profile_page.phone_input.input_value()

        # Po expiraci musí být uložení profilu odmítnuto a původní telefon zachován
        self.profile_page.update_profile(phone="+420777123456")
        expect(page).to_have_url(self.courses_page.url)
        expect(self.courses_page.navbar.login_link).to_be_visible()

        login_user(page, registered_user["email"], registered_user["password"])
        self.profile_page.navigate()
        expect(self.profile_page.phone_input).to_have_value(original_phone)
        self.profile_page.navbar.logout()

        # Lektor po expiraci nesmí vytvořit kurz ani otevřít seznam účastníků
        login_user(page, lector_user["email"], lector_user["password"])
        self.course_create_page.navigate()
        self.course_create_page.create_course(name="Expirovaný kurz", description="Test", capacity=10, price=100)
        expect(page).to_have_url(self.courses_page.url)
        self.students_page.open_for_iteration(1)
        expect(self.students_page.participants_table).not_to_be_visible()
        step("Ověřeno odmítnutí uložení profilu i lektorských akcí po vypršení platnosti přihlášení")

    def test_tc_us24_04_session_lifetime_extended_by_user_activity(
        self, context: BrowserContext, page: Page
    ):
        """[TC-US24-04] Prodloužení platnosti přihlášení při běžné aktivitě uživatele před vypršením limitu."""
        self._register_and_login_fresh_user(page)

        initial_cookies = self._get_cookie_map(context)
        initial_expires = initial_cookies["laravel_session"]["expires"]
        step(f"Zaznamenán počáteční čas expirace laravel_session: {initial_expires:.2f}")

        # Běžná aktivita uživatele napříč aplikací (přechody mezi stránkami přirozeně přesáhnou 1 s)
        self.home_page.navigate()
        expect(self.home_page.welcome_section).to_be_visible()
        self.my_courses_page.navigate()
        expect(self.my_courses_page.courses_section).to_be_visible()
        self.courses_page.navigate()
        expect(self.courses_page.courses_section).to_be_visible()
        self.profile_page.navigate()
        expect(self.profile_page.heading).to_be_visible()
        self.profile_page.reload_and_wait()
        expect(self.profile_page.heading).to_be_visible()

        updated_cookies = self._get_cookie_map(context)
        updated_expires = updated_cookies["laravel_session"]["expires"]
        assert updated_expires > initial_expires, (
            f"Aktivita uživatele neprodloužila platnost session cookie: "
            f"původní={initial_expires:.2f}, po aktivitě={updated_expires:.2f}"
        )
        expect(self.profile_page.navbar.logout_button).to_be_visible()
        step(
            f"Ověřeno prodloužení expirace session cookie aktivitou uživatele "
            f"(+{updated_expires - initial_expires:.2f} s) a zachování přístupu na /profile"
        )
