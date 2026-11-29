"""Automatizované testy pro US-22: Přímé otevírání stránek, indikace načítání a chybové stavy.

Pokrývá test casy:
- [TC-US22-01] Přímé otevření URL a obnovení podstránek prohlížečem (F5) bez chyby
- [TC-US22-02] Zobrazení indikátoru načítání „Loading...“ při pomalém načítání dat
- [TC-US22-03] Chování aplikace při zadání neexistující URL adresy (návštěvník i přihlášený uživatel)
- [TC-US22-04] Otevření detailu neexistujícího nebo neplatného ID kurzu
- [TC-US22-05] Srozumitelná odezva aplikace při dočasném selhání načtení dat (výpadek API / HTTP 500)
- [TC-US22-06] Přímé otevření privátní URL nepřihlášeným návštěvníkem bez chyby aplikace
"""

import re
import pytest
from playwright.sync_api import Page, expect

from helpers.auth_helpers import login_user
from helpers.step_helpers import step
from pages.course_create_page import CourseCreatePage
from pages.course_iteration_create_page import CourseIterationCreatePage
from pages.courses_page import CoursesPage
from pages.forgot_password_page import ForgotPasswordPage
from pages.home_page import HomePage
from pages.login_page import LoginPage
from pages.my_courses_page import MyCoursesPage
from pages.profile_page import ProfilePage
from pages.register_page import RegisterPage
from pages.students_list_page import StudentsListPage


class TestDirectUrlsLoadingErrors:
    """Testovací sada pro přímé URL, loading indikátor a chybové stavy dle US-22."""

    @pytest.fixture(autouse=True)
    def setup(self, page: Page):
        self.courses_page = CoursesPage(page)
        self.login_page = LoginPage(page)
        self.register_page = RegisterPage(page)
        self.forgot_password_page = ForgotPasswordPage(page)
        self.home_page = HomePage(page)
        self.my_courses_page = MyCoursesPage(page)
        self.profile_page = ProfilePage(page)
        self.course_create_page = CourseCreatePage(page)
        self.iteration_create_page = CourseIterationCreatePage(page)
        self.students_page = StudentsListPage(page)

    def test_tc_us22_01_direct_url_open_and_reload_f5_without_error(
        self, page: Page, registered_user: dict, lector_user: dict
    ):
        """[TC-US22-01] Přímé otevření URL a obnovení podstránek prohlížečem (F5) bez chyby."""
        page_errors: list[str] = []
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        # 1. Veřejné cesty přes jejich Page Objecty
        public_checks = [
            (self.courses_page.navigate, self.courses_page.courses_section, "/courses"),
            (lambda: self.courses_page.navigate_to_detail(1), self.courses_page.course_detail, "/courses/1"),
            (self.login_page.navigate, self.login_page.login_button, "/login"),
            (self.register_page.navigate, self.register_page.register_button, "/register"),
            (self.forgot_password_page.navigate, self.forgot_password_page.submit_button, "/forgot-password"),
        ]
        for nav_fn, key_element, label in public_checks:
            resp = nav_fn()
            assert resp is not None and resp.status == 200, (
                f"Přímé otevření {label} vrátilo HTTP {resp.status if resp else None}"
            )
            expect(key_element).to_be_visible()

            reload_resp = self.courses_page.reload_and_wait()
            assert reload_resp is not None and reload_resp.status == 200, (
                f"Obnovení F5 na {label} vrátilo HTTP {reload_resp.status if reload_resp else None}"
            )
            expect(key_element).to_be_visible()
        step("Ověřeno přímé otevření i F5 obnovení všech veřejných podstránek")

        # 2. Privátní cesty zákazníka
        login_user(page, registered_user["email"], registered_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)
        customer_checks = [
            (self.home_page, self.home_page.welcome_section),
            (self.my_courses_page, self.my_courses_page.courses_section),
            (self.profile_page, self.profile_page.heading),
        ]
        for po, key_element in customer_checks:
            resp = po.navigate()
            assert resp is not None and resp.status == 200
            expect(key_element).to_be_visible()

            reload_resp = po.reload_and_wait()
            assert reload_resp is not None and reload_resp.status == 200
            expect(key_element).to_be_visible()
            expect(po.navbar.logout_button).to_be_visible()
        step("Ověřeno přímé otevření i F5 obnovení zákaznických podstránek se zachováním relace")

        # 3. Lektorské cesty
        self.profile_page.navbar.logout()
        login_user(page, lector_user["email"], lector_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)

        resp = self.course_create_page.navigate()
        assert resp is not None and resp.status == 200
        expect(self.course_create_page.heading).to_be_visible()
        reload_resp = self.course_create_page.reload_and_wait()
        assert reload_resp is not None and reload_resp.status == 200
        expect(self.course_create_page.heading).to_be_visible()

        self.iteration_create_page.open_for_course(1)
        expect(self.iteration_create_page.container).to_be_visible()
        reload_resp = self.iteration_create_page.reload_and_wait()
        assert reload_resp is not None and reload_resp.status == 200
        expect(self.iteration_create_page.container).to_be_visible()

        # Seznam účastníků vybraného běhu kurzu
        self.courses_page.navigate_to_detail(1)
        # Výběr prvního běhu slouží k otevření libovolného existujícího seznamu účastníků pro test F5
        self.courses_page.participants_buttons.first.click()
        expect(page).to_have_url(re.compile(r".*/courses/\d+/participants$"), timeout=10000)
        expect(self.students_page.heading).to_be_visible()
        reload_resp = self.students_page.reload_and_wait()
        assert reload_resp is not None and reload_resp.status == 200
        expect(self.students_page.heading).to_be_visible()
        expect(self.students_page.navbar.logout_button).to_be_visible()

        assert len(page_errors) == 0, f"Nalezeny neošetřené chyby v konzoli prohlížeče: {page_errors}"
        step("Ověřeno přímé otevření i F5 obnovení lektorských podstránek bez chyb v konzoli")

    def test_tc_us22_02_loading_indicator_displayed_during_slow_api(
        self, page: Page, registered_user: dict, lector_user: dict
    ):
        """[TC-US22-02] Zobrazení indikátoru načítání „Loading...“ při pomalém načítání dat."""
        def _verify_loading_state(path: str, api_pattern: str, loaded_locator):
            held_routes = []

            def _hold(route):
                held_routes.append(route)

            page.route(api_pattern, _hold)
            try:
                self.courses_page.navigate_domcontentloaded(path)
                expect(self.courses_page.loading_indicator).to_be_visible(timeout=10000)
            finally:
                for r in held_routes:
                    r.continue_()
                page.unroute(api_pattern, _hold)
            expect(self.courses_page.loading_indicator).not_to_be_visible(timeout=15000)
            expect(loaded_locator).to_be_visible(timeout=15000)

        # 1. Katalog kurzů (/courses) a detail kurzu (/courses/1)
        _verify_loading_state("/courses", "**/api/courses", self.courses_page.courses_section)
        _verify_loading_state("/courses/1", "**/api/courses/1", self.courses_page.course_detail)
        step("Ověřen indikátor 'Loading...' na /courses a /courses/1")

        # 2. Zákaznické datové stránky (/my-courses a /profile)
        login_user(page, registered_user["email"], registered_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)
        _verify_loading_state("/my-courses", "**/api/my-courses*", self.my_courses_page.courses_section)
        _verify_loading_state("/profile", "**/api/user*", self.profile_page.heading)
        step("Ověřen indikátor 'Loading...' na /my-courses a /profile")

        # 3. Seznam účastníků běhu kurzu (lektor)
        self.profile_page.navbar.logout()
        login_user(page, lector_user["email"], lector_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)
        self.courses_page.navigate_to_detail(1)
        # Výběr prvního běhu pro zjištění platného URL seznamu účastníků
        self.courses_page.participants_buttons.first.click()
        expect(page).to_have_url(re.compile(r".*/courses/\d+/participants$"), timeout=10000)
        participants_path = page.url.replace(self.courses_page.base_url, "")
        _verify_loading_state(participants_path, "**/api/courses/**", self.students_page.heading)
        step("Ověřen indikátor 'Loading...' na seznamu účastníků běhu kurzu")

    def test_tc_us22_03_nonexistent_url_behavior_for_guest_and_logged_in(
        self, page: Page, registered_user: dict
    ):
        """[TC-US22-03] Chování aplikace při zadání neexistující URL adresy (návštěvník i přihlášený uživatel)."""
        page_errors: list[str] = []
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        # 1. Nepřihlášený návštěvník
        self.courses_page.navigate("/neexistujici-stranka-xyz")
        expect(self.courses_page.loading_indicator).not_to_be_visible()
        expect(self.courses_page.navbar.courses_link).to_be_visible()
        expect(self.courses_page.not_found_message).to_be_visible()
        body_text = self.courses_page.get_body_text()
        assert "stack trace" not in body_text.lower() and "exception" not in body_text.lower()
        assert len(page_errors) == 0, f"Neošetřené JS chyby na neexistující URL: {page_errors}"
        step("Ověřeno zobrazení srozumitelného stavu a navigace pro nepřihlášeného na neexistující URL")

        # 2. Přihlášený zákazník
        login_user(page, registered_user["email"], registered_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)
        self.courses_page.navigate("/courses/neplatna/cesta/999")
        expect(self.courses_page.loading_indicator).not_to_be_visible()
        expect(self.courses_page.navbar.logout_button).to_be_visible()
        expect(self.courses_page.not_found_message).to_be_visible()
        body_text_auth = self.courses_page.get_body_text()
        assert "stack trace" not in body_text_auth.lower() and "exception" not in body_text_auth.lower()
        step("Ověřeno zachování relace a srozumitelný chybový stav pro přihlášeného na neexistující URL")

    def test_tc_us22_04_invalid_or_nonexistent_course_id_detail(self, page: Page):
        """[TC-US22-04] Otevření detailu neexistujícího nebo neplatného ID kurzu."""
        invalid_ids = ["999999", "0", "-1", "abc"]
        for course_id in invalid_ids:
            self.courses_page.navigate_to_detail(course_id)
            expect(self.courses_page.loading_indicator).not_to_be_visible()
            expect(self.courses_page.navbar.courses_link).to_be_visible()
            expect(self.courses_page.not_found_message).to_be_visible()
            body_text = self.courses_page.get_body_text()
            assert "stack trace" not in body_text.lower() and "exception" not in body_text.lower()
        step("Ověřeno korektní ošetření všech neexistujících a neplatných ID kurzů")

    def test_tc_us22_05_clear_error_feedback_on_api_500_and_recovery(
        self, page: Page, registered_user: dict
    ):
        """[TC-US22-05] Srozumitelná odezva aplikace při dočasném selhání načtení dat (výpadek API / HTTP 500)."""
        def _return_500(route):
            route.fulfill(
                status=500,
                content_type="application/json",
                body='{"message": "Internal Server Error"}',
            )

        # 1. Výpadek API na katalogu kurzů (/courses)
        page.route("**/api/courses", _return_500)
        try:
            self.courses_page.navigate()
            expect(self.courses_page.loading_indicator).not_to_be_visible()
            expect(self.courses_page.error_feedback).to_be_visible()
        finally:
            page.unroute("**/api/courses", _return_500)
        self.courses_page.reload_and_wait()
        expect(self.courses_page.error_feedback).not_to_be_visible()
        expect(self.courses_page.courses_section).to_be_visible()
        # Výběr prvního kurzu ověřuje, že se po zotavení skutečně načetla data z API
        expect(self.courses_page.course_names.first).to_be_visible()
        step("Ověřena chybová odezva při HTTP 500 na /courses i zotavení po F5")

        # 2. Výpadek API na detailu kurzu (/courses/1)
        page.route("**/api/courses/1", _return_500)
        try:
            self.courses_page.navigate_to_detail(1)
            expect(self.courses_page.loading_indicator).not_to_be_visible()
            expect(self.courses_page.error_feedback).to_be_visible()
        finally:
            page.unroute("**/api/courses/1", _return_500)
        self.courses_page.reload_and_wait()
        expect(self.courses_page.error_feedback).not_to_be_visible()
        expect(self.courses_page.course_detail).to_be_visible()
        step("Ověřena chybová odezva při HTTP 500 na /courses/1 i zotavení po F5")

        # 3. Výpadek API na /my-courses a /profile pro přihlášeného zákazníka
        login_user(page, registered_user["email"], registered_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)

        page.route("**/api/my-courses*", _return_500)
        try:
            self.my_courses_page.navigate()
            expect(self.my_courses_page.loading_indicator).not_to_be_visible()
            expect(self.my_courses_page.error_feedback).to_be_visible()
        finally:
            page.unroute("**/api/my-courses*", _return_500)
        self.my_courses_page.reload_and_wait()
        expect(self.my_courses_page.error_feedback).not_to_be_visible()
        expect(self.my_courses_page.courses_section).to_be_visible()

        page.route("**/api/user*", _return_500)
        try:
            self.profile_page.navigate()
            expect(self.profile_page.loading_indicator).not_to_be_visible()
            expect(self.profile_page.error_feedback).to_be_visible()
        finally:
            page.unroute("**/api/user*", _return_500)
        self.profile_page.reload_and_wait()
        expect(self.profile_page.error_feedback).not_to_be_visible()
        expect(self.profile_page.email_input).to_have_value(registered_user["email"])
        step("Ověřena chybová odezva při HTTP 500 na /my-courses a /profile i zotavení po F5")

    def test_tc_us22_06_direct_private_urls_redirect_guest_to_courses(self, page: Page):
        """[TC-US22-06] Přímé otevření privátní URL nepřihlášeným návštěvníkem bez chyby aplikace."""
        for private_page in (self.home_page, self.my_courses_page, self.profile_page):
            private_page.navigate()
            expect(private_page.loading_indicator).not_to_be_visible()
            expect(page).to_have_url(self.courses_page.url, timeout=10000)
            expect(self.courses_page.navbar.login_link).to_be_visible()
            expect(self.courses_page.courses_section).to_be_visible()
        step("Ověřeno čisté přesměrování nepřihlášeného návštěvníka z /home, /my-courses a /profile na /courses")
