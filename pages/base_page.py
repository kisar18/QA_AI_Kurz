"""
Abstraktní bázová třída pro všechny Page Object Models.
Zajišťuje jednotnou inicializaci a sdílené metody navigace i přístup k navigační liště.
"""

import re
from playwright.sync_api import Page, Locator
from config.settings import BASE_URL
from pages.components.navbar import Navbar


class BasePage:
    """Bázová třída, od které dědí všechny Page Objects.

    Attributes:
        page: Instance Playwright Page.
        base_url: Základní URL aplikace (z konfigurace).
        navbar: Sdílená komponenta navigace (Navbar).
    """

    PATH: str = ""  # relativní cesta – přepsat v podtřídě
    LOADING_TEXT: str = "Loading..."

    def __init__(self, page: Page):
        self.page = page
        self.base_url = BASE_URL
        self.navbar = Navbar(page)
        # TODO(testid): indikátor načítání postrádá data-testid; fallback přes statický text
        self.loading_indicator: Locator = page.get_by_text(self.LOADING_TEXT, exact=True)
        # TODO(testid): chybové stavy (404 / selhání API) postrádají data-testid; fallback přes text
        self.not_found_message: Locator = page.get_by_text(
            re.compile(r"404|nenalezen|not found|neexistuje", re.IGNORECASE)
        )
        self.error_feedback: Locator = page.get_by_text(
            re.compile(r"chyb|nepodařilo|error|failed|nedostupn", re.IGNORECASE)
        )

    @property
    def url(self) -> str:
        """Sestaví absolutní URL z BASE_URL a PATH."""
        return f"{self.base_url}{self.PATH}"

    def navigate(self, path: str | None = None):
        """Otevře přímo URL dané stránky (nebo volitelné specifikované cesty) a počká na síťový klid."""
        target_url = f"{self.base_url}{path}" if path else self.url
        response = self.page.goto(target_url)
        self.page.wait_for_load_state("networkidle")
        return response

    def navigate_domcontentloaded(self, path: str | None = None):
        """Otevře URL bez čekání na networkidle (vhodné pro kontrolu indikátoru načítání při zadrženém API)."""
        target_url = f"{self.base_url}{path}" if path else self.url
        return self.page.goto(target_url, wait_until="domcontentloaded")

    def reload_and_wait(self):
        """Obnoví aktuální stránku (ekvivalent F5) a počká na síťový klid."""
        response = self.page.reload()
        self.page.wait_for_load_state("networkidle")
        return response

    def get_viewport_dimensions(self) -> dict:
        """Vrátí rozměry dokumentu a viewportu (scrollWidth, clientWidth)."""
        return self.page.evaluate(
            "() => ({scrollWidth: document.documentElement.scrollWidth, clientWidth: document.documentElement.clientWidth})"
        )

    def get_body_text(self) -> str:
        """Vrátí viditelný text těla stránky pro ověření absence bílé obrazovky či stack trace."""
        return self.page.evaluate("() => (document.body ? document.body.innerText : '').trim()")
