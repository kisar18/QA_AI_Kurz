"""Automatizované testy pro US-21: Doplňkové navigační a UI prvky aplikace.

Pokrývá test casy:
- [TC-US21-01] Přítomnost a funkčnost externího odkazu „Kitner“ v horní navigaci pro všechny stavy uživatele
- [TC-US21-02] Křížové odkazy na přihlašovací stránce (registrace a obnova hesla)
- [TC-US21-03] Zobrazení náhledového a výchozího zástupného obrázku u kurzů v přehledu „Moje kurzy“
- [TC-US21-04] Výběr dne v týdnu a zadávání data a času při vypsání nového běhu kurzu
- [TC-US21-05] Jednotný titulek stránky „Testování“ a responzivní přizpůsobení horní navigace
- [TC-US21-06] Odmítnutí neplatného nebo nevybraného dne v týdnu při vypsání běhu kurzu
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


class TestUiNavigation:
    """Testovací sada pro doplňkové navigační a UI prvky dle US-21."""

    KITNER_URL = "https://kitner.cz/"
    EXPECTED_DAYS = [
        "Pondělí",
        "Úterý",
        "Středa",
        "Čtvrtek",
        "Pátek",
        "Sobota",
        "Neděle",
    ]

    @pytest.fixture(autouse=True)
    def setup(self, page: Page):
        self.courses_page = CoursesPage(page)
        self.login_page = LoginPage(page)
        self.register_page = RegisterPage(page)
        self.forgot_password_page = ForgotPasswordPage(page)
        self.my_courses_page = MyCoursesPage(page)
        self.home_page = HomePage(page)
        self.profile_page = ProfilePage(page)
        self.course_create_page = CourseCreatePage(page)
        self.iteration_create_page = CourseIterationCreatePage(page)

    def test_tc_us21_01_external_kitner_link_in_navbar_for_all_roles(
        self, page: Page, registered_user: dict, lector_user: dict
    ):
        """[TC-US21-01] Přítomnost a funkčnost externího odkazu „Kitner“ v horní navigaci pro všechny stavy uživatele."""
        # 1. Nepřihlášený návštěvník na /courses
        self.courses_page.navigate()
        expect(self.courses_page.navbar.kitner_link).to_be_visible()
        expect(self.courses_page.navbar.kitner_link).to_have_text("Kitner")
        expect(self.courses_page.navbar.kitner_link).to_have_attribute("href", self.KITNER_URL)
        step("Ověřen odkaz 'Kitner' a atribut href pro nepřihlášeného návštěvníka")

        # 2. Přihlášený zákazník na /courses i /my-courses
        login_user(page, registered_user["email"], registered_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)
        expect(self.courses_page.navbar.kitner_link).to_be_visible()
        expect(self.courses_page.navbar.kitner_link).to_have_attribute("href", self.KITNER_URL)

        self.my_courses_page.navigate()
        expect(self.my_courses_page.navbar.kitner_link).to_be_visible()
        expect(self.my_courses_page.navbar.kitner_link).to_have_attribute("href", self.KITNER_URL)
        step("Ověřen odkaz 'Kitner' na /courses i /my-courses pro přihlášeného zákazníka")

        # 3. Odhlášení a přihlášení jako lektor
        self.my_courses_page.navbar.logout()
        login_user(page, lector_user["email"], lector_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)
        expect(self.courses_page.navbar.kitner_link).to_be_visible()
        expect(self.courses_page.navbar.kitner_link).to_have_attribute("href", self.KITNER_URL)
        step("Ověřen odkaz 'Kitner' v horní navigaci pro lektora")

        # 4. Kliknutí na odkaz 'Kitner' vede na externí web kitner.cz
        def _fulfill_external(route):
            route.fulfill(status=200, content_type="text/html", body="<html><body>Kitner</body></html>")

        page.route("https://kitner.cz/**", _fulfill_external)
        try:
            self.courses_page.navbar.kitner_link.click()
            expect(page).to_have_url(re.compile(r"^https://kitner\.cz/?"), timeout=10000)
        finally:
            page.unroute("https://kitner.cz/**", _fulfill_external)
        step("Ověřeno přesměrování po kliknutí na odkaz 'Kitner' na https://kitner.cz/")

    def test_tc_us21_02_login_page_cross_links_register_and_forgot_password(self, page: Page):
        """[TC-US21-02] Křížové odkazy na přihlašovací stránce (registrace a obnova hesla)."""
        self.login_page.navigate()
        expect(self.login_page.login_title).to_be_visible()

        # 1. Odkaz 'Zaregistrujte se zde' -> /register
        expect(self.login_page.register_link).to_be_visible()
        expect(self.login_page.register_link).to_contain_text("Zaregistrujte se zde")
        self.login_page.register_link.click()
        expect(page).to_have_url(self.register_page.url, timeout=10000)
        expect(self.register_page.register_button).to_be_visible()
        step("Ověřen přechod z /login na /register přes odkaz 'Zaregistrujte se zde'")

        # 2. Návrat na /login a odkaz 'Zapomněli jste heslo?' -> /forgot-password
        self.login_page.navigate()
        expect(self.login_page.forgot_password_link).to_be_visible()
        expect(self.login_page.forgot_password_link).to_contain_text("Zapomněli jste heslo?")
        self.login_page.forgot_password_link.click()
        expect(page).to_have_url(self.forgot_password_page.url, timeout=10000)
        expect(self.forgot_password_page.email_input).to_be_visible()
        expect(self.forgot_password_page.submit_button).to_be_visible()
        step("Ověřen přechod z /login na /forgot-password přes odkaz 'Zapomněli jste heslo?'")

    def test_tc_us21_03_my_courses_custom_and_placeholder_images(self, page: Page, registered_user: dict):
        """[TC-US21-03] Zobrazení náhledového a výchozího zástupného obrázku u kurzů v přehledu „Moje kurzy“."""
        login_user(page, registered_user["email"], registered_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)

        self.my_courses_page.navigate()
        expect(page).to_have_url(self.my_courses_page.url)
        expect(self.my_courses_page.courses_section).to_be_visible()
        # Výběr prvního obrázku slouží k ověření, že se karty kurzů s obrázky vykreslily před načtením metadat
        expect(self.my_courses_page.course_images.first).to_be_visible()

        images_info = self.my_courses_page.get_images_load_info()
        assert len(images_info) >= 2, (
            f"V přehledu 'Moje kurzy' se očekávají alespoň 2 kurzy s obrázky, nalezeno: {len(images_info)}"
        )

        custom_images = [img for img in images_info if "/storage/" in img["src"]]
        placeholder_images = [img for img in images_info if "placeholder" in img["src"]]

        assert len(custom_images) >= 1, f"Nebyl nalezen žádný kurz s vlastním nahraným obrázkem: {images_info}"
        assert len(placeholder_images) >= 1, f"Nebyl nalezen žádný kurz s výchozím zástupným obrázkem: {images_info}"

        # Kontrola všech obrázků v přehledu (aby žádný rozbitý obrázek mimo filtr neproklouzl)
        for img in images_info:
            assert img["src"] and img["complete"] is True and img["naturalWidth"] > 0, (
                f"Obrázek se nenačetl korektně (complete={img['complete']}, naturalWidth={img['naturalWidth']}): {img['src']}"
            )
        step("Ověřeno korektní načtení vlastního náhledového i výchozího zástupného obrázku v 'Moje kurzy'")

    def test_tc_us21_04_iteration_day_select_and_date_time_inputs(self, page: Page, lector_user: dict):
        """[TC-US21-04] Výběr dne v týdnu a zadávání data a času při vypsání nového běhu kurzu."""
        login_user(page, lector_user["email"], lector_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)

        self.iteration_create_page.open_for_course(1)
        expect(self.iteration_create_page.container).to_be_visible()

        # 1. Ověření tagu <select> a všech 7 dnů v týdnu
        assert self.iteration_create_page.get_day_select_tag() == "select", "Pole pro den konání musí být <select>"
        options = self.iteration_create_page.get_day_options()
        day_values = [opt["value"] for opt in options if opt["value"]]
        assert day_values == self.EXPECTED_DAYS, (
            f"Očekáváno přesně 7 dnů v týdnu {self.EXPECTED_DAYS}, nalezeno: {day_values}"
        )
        step("Ověřeno, že pole dne v týdnu obsahuje přesně 7 dnů (Pondělí až Neděle)")

        # 2. Ověření typů vstupních polí (date / date / time)
        expect(self.iteration_create_page.start_input).to_have_attribute("type", "date")
        expect(self.iteration_create_page.end_input).to_have_attribute("type", "date")
        expect(self.iteration_create_page.time_input).to_have_attribute("type", "time")
        step("Ověřeny typy polí pro datum zahájení (date), ukončení (date) a čas (time)")

        # 3. Vyplnění a uložení nového běhu
        self.iteration_create_page.fill_and_submit(
            start_date="2027-03-03",
            end_date="2027-04-28",
            day_of_week="Středa",
            time_str="18:00",
            location="Online",
        )
        expect(page).to_have_url(re.compile(r".*/courses/1$"), timeout=10000)
        expect(self.courses_page.course_detail).to_be_visible()

        # Ověření perzistence po obnovení stránky a zobrazení uložených údajů na detailu kurzu
        self.courses_page.reload_and_wait()
        expect(self.courses_page.course_detail).to_contain_text("3. 3. 2027")
        expect(self.courses_page.course_detail).to_contain_text("28. 4. 2027")
        expect(self.courses_page.course_detail).to_contain_text("Středa")
        expect(self.courses_page.course_detail).to_contain_text("18:00")
        expect(self.courses_page.course_detail).to_contain_text("Online")
        step("Ověřeno uložení a perzistence nového běhu s daty, dnem Středa, časem 18:00 a místem Online")

    def test_tc_us21_05_unified_page_title_and_responsive_navbar(
        self, page: Page, registered_user: dict, lector_user: dict
    ):
        """[TC-US21-05] Jednotný titulek stránky „Testování“ a responzivní přizpůsobení horní navigace."""
        # 1. Desktop (1440x900) – kontrola titulku na veřejných stránkách přes jejich Page Objecty
        page.set_viewport_size({"width": 1440, "height": 900})
        self.courses_page.navigate()
        expect(page).to_have_title(re.compile(r"^Testování(\s*-\s*[^5].*)?$"))
        self.courses_page.navigate_to_detail(1)
        expect(page).to_have_title(re.compile(r"^Testování(\s*-\s*[^5].*)?$"))
        self.login_page.navigate()
        expect(page).to_have_title(re.compile(r"^Testování(\s*-\s*[^5].*)?$"))
        self.register_page.navigate()
        expect(page).to_have_title(re.compile(r"^Testování(\s*-\s*[^5].*)?$"))
        self.forgot_password_page.navigate()
        expect(page).to_have_title(re.compile(r"^Testování(\s*-\s*[^5].*)?$"))
        step("Ověřen jednotný titulek 'Testování' na všech veřejných stránkách")

        # 2. Privátní stránky zákazníka
        login_user(page, registered_user["email"], registered_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)
        for customer_page in (self.home_page, self.my_courses_page, self.profile_page):
            customer_page.navigate()
            expect(page).to_have_title(re.compile(r"^Testování(\s*-\s*[^5].*)?$"))
        step("Ověřen jednotný titulek 'Testování' na privátních stránkách zákazníka")

        # 3. Privátní stránky lektora
        self.profile_page.navbar.logout()
        login_user(page, lector_user["email"], lector_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)
        self.course_create_page.navigate()
        expect(page).to_have_title(re.compile(r"^Testování(\s*-\s*[^5].*)?$"))
        self.iteration_create_page.open_for_course(1)
        expect(page).to_have_title(re.compile(r"^Testování(\s*-\s*[^5].*)?$"))
        self.iteration_create_page.navbar.logout()
        step("Ověřen jednotný titulek 'Testování' na lektorských stránkách")

        # 4. Responzivita: Tablet (768x1024) a Mobil (375x812) bez horizontálního přetečení
        for width, height in [(768, 1024), (375, 812)]:
            page.set_viewport_size({"width": width, "height": height})
            self.courses_page.navigate()
            dims = self.courses_page.get_viewport_dimensions()
            assert dims["scrollWidth"] <= dims["clientWidth"], (
                f"Horizontální přetečení na viewportu {width}x{height}: "
                f"scrollWidth={dims['scrollWidth']} > clientWidth={dims['clientWidth']}"
            )

        # 5. Mobilní menu (hamburger) – rozbalení a proklik na Přihlásit se
        expect(self.courses_page.navbar.hamburger_menu).to_be_visible()
        self.courses_page.navbar.open_mobile_menu()
        expect(self.courses_page.navbar.login_link).to_be_visible()
        self.courses_page.navbar.login_link.click()
        expect(page).to_have_url(self.login_page.url, timeout=10000)
        step("Ověřeno rozbalení mobilního menu a funkční proklik na /login")

    def test_tc_us21_06_reject_unselected_day_of_week_on_iteration_create(
        self, page: Page, lector_user: dict
    ):
        """[TC-US21-06] Odmítnutí neplatného nebo nevybraného dne v týdnu při vypsání běhu kurzu."""
        login_user(page, lector_user["email"], lector_user["password"])
        expect(page).to_have_url(self.courses_page.url, timeout=10000)

        self.iteration_create_page.open_for_course(1)
        expect(self.iteration_create_page.container).to_be_visible()

        # Vyplnění platných dat, ale ponechání dne v týdnu nevybraného
        self.iteration_create_page.fill_and_submit(
            start_date="2027-05-01",
            end_date="2027-06-01",
            day_of_week="",
            time_str="17:00",
            location="Praha",
        )

        # Formulář nesmí dovolit uložení – uživatel zůstane na formuláři a musí zabrat validace
        expect(page).to_have_url(re.compile(r".*/courses/1/create-iteration$"))
        expect(self.iteration_create_page.container).to_be_visible()
        assert not self.iteration_create_page.is_day_select_valid() or self.iteration_create_page.error_message.count() > 0, (
            "Formulář nezobrazil validační chybu ani neaktivoval HTML5 validaci pro nevybraný den v týdnu"
        )
        step("Ověřeno, že formulář odmítne uložení běhu s nevybraným dnem v týdnu")
